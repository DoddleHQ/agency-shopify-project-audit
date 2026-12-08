#!/usr/bin/env python3
"""shopify-audit - deterministic Shopify store evidence for the agency audit.

Stdlib only. Every number comes from something fetched or read; anything that
cannot be measured is reported as missing, never as zero.

Commands::

    shopify_audit detect   <url>                # Shopify fingerprint, host, storefront type
    shopify_audit catalog  <url>                # /products.json + /collections.json
    shopify_audit storefront <url>              # robots, sitemaps, canonicals, JSON-LD
    shopify_audit check    <workspace>          # Admin/analytics exports + GSC row cap
    shopify_audit report   <envelope.json>      # envelope -> markdown

The public endpoints (``/products.json``, ``/collections.json``, ``/robots.txt``,
``/sitemap.xml``) are storefront-public: they expose published products only, never
orders, customers or unpublished data. Admin-only fields stay NOT AVAILABLE unless
the user supplies an export.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

TOOLKIT_VERSION = "0.1.0"
ENVELOPE_VERSION = "doddle-shopify-envelope-v1"
USER_AGENT = "Mozilla/5.0 (compatible; doddle-shopify-audit/0.1; +https://github.com/DoddleHQ)"

AI_CRAWLERS = (
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot",
    "PerplexityBot", "Google-Extended", "CCBot", "Bytespider", "Amazonbot",
    "Applebot-Extended", "meta-externalagent",
)
SHOPIFY_HTML_MARKERS = ("cdn.shopify.com", "shopify-section", "myshopify.com", "shopify.theme")
GSC_PAT = re.compile(r"(search console|gsc|sas_2026)", re.I)
GSC_DIR_PAT = re.compile(r"(performance-on-search)", re.I)
GBP_PAT = re.compile(r"(gmb|gbp|google business)", re.I)

Response = Dict[str, Any]
Fetch = Callable[[str], Response]


class FetchError(Exception):
    """The request could not be made at all (DNS, TLS, timeout)."""


# --------------------------------------------------------------------------- io

def fetch(url: str, timeout: float = 20.0) -> Response:
    """GET a URL. HTTP errors are returned, not raised; transport errors raise FetchError."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT,
                 "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(5_000_000).decode("utf-8", "replace")
            return {"url": resp.geturl(), "status": resp.status,
                    "headers": {k.lower(): v for k, v in resp.headers.items()}, "body": body}
    except urllib.error.HTTPError as exc:
        body = exc.read(2_000_000).decode("utf-8", "replace") if exc.fp else ""
        return {"url": url, "status": exc.code,
                "headers": {k.lower(): v for k, v in (exc.headers or {}).items()}, "body": body}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(str(exc)) from exc


def _base(url: str) -> str:
    if not re.match(r"https?://", url):
        url = "https://" + url
    parts = urllib.parse.urlsplit(url) if hasattr(urllib, "parse") else None
    if parts is None:  # pragma: no cover - urllib.parse is imported below
        from urllib.parse import urlsplit
        parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- envelope

def _signal(sid: str, value: Any, cls: str = "deterministic", **detail: Any) -> Dict[str, Any]:
    out = {"id": sid, "value": value, "class": cls}
    if detail:
        out["detail"] = detail
    return out


def _finding(fid: str, severity: str, title: str, detail: str, pages: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"id": fid, "severity": severity, "title": title, "detail": detail, "pages": pages or []}


def _envelope(command: str, target: str, *, signals: List[Dict[str, Any]],
              findings: Optional[List[Dict[str, Any]]] = None,
              missing: Optional[List[str]] = None,
              notes: Optional[List[str]] = None,
              summary: Optional[Dict[str, Any]] = None,
              ok: bool = True, error: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    missing = missing or []
    total = len(signals) + len(missing)
    return {
        "ok": ok,
        "command": command,
        "target": target,
        "toolkit": "doddle-shopify-audit",
        "toolkit_version": TOOLKIT_VERSION,
        "envelope_version": ENVELOPE_VERSION,
        "generated_at": _now(),
        "evidence": {"stamp": "CURRENT" if ok else "PARTIAL",
                     "source": "public Shopify storefront endpoints",
                     "notes": notes or []},
        "completeness": {"signals": f"{len(signals)}/{total}", "missing": missing},
        "signals": signals,
        "findings": findings or [],
        "summary": summary or {},
        "error": error,
    }


def _error(command: str, target: str, message: str, hint: str) -> Dict[str, Any]:
    return _envelope(command, target, signals=[], ok=False,
                     error={"message": message, "hint": hint})


# --------------------------------------------------------------------------- detect

def _canonical(body: str, final_url: str) -> str:
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]*href=["\']([^"\']+)', body, re.I)
    if not m:
        m = re.search(r'<link[^>]+href=["\']([^"\']+)["\'][^>]*rel=["\']canonical["\']', body, re.I)
    return m.group(1) if m else ""


def _hreflangs(body: str) -> List[str]:
    return sorted(set(re.findall(r'<link[^>]+hreflang=["\']([^"\']+)["\']', body, re.I)))


def _storefront_type(body: str, headers: Dict[str, str]) -> str:
    low = body.lower()
    if "shopify-section" in low or "shopify.theme" in low:
        return "online-store (Liquid)"
    if "hydrogen" in low or "__remixcontext" in low or "powered-by-hydrogen" in low:
        return "hydrogen (headless)"
    if "shopify" in headers.get("powered-by", "").lower():
        return "shopify (storefront type unknown)"
    return "unknown"


def detect(url: str, fetch_fn: Fetch = fetch) -> Dict[str, Any]:
    base = _base(url)
    try:
        r = fetch_fn(base + "/")
    except FetchError as exc:
        return _error("detect", url, f"could not reach {base}: {exc}", "check the URL and network access")
    if r["status"] >= 400:
        return _error("detect", url, f"HTTP {r['status']} from {base}/", "check the store URL is public")
    body, headers = r["body"], r["headers"]
    low = body.lower()
    markers = {m: (m in low) for m in SHOPIFY_HTML_MARKERS}
    powered = "shopify" in headers.get("powered-by", "").lower()
    shopify = powered or any(markers.values())
    canonical = _canonical(body, r["url"])
    hreflangs = _hreflangs(body)
    storefront = _storefront_type(body, headers)
    final_base = _base(r["url"])

    signals = [
        _signal("shopify.detected", 1 if shopify else 0, detail={"powered_by_header": powered, "html_markers": markers}),
        _signal("shopify.canonical_host", final_base),
        _signal("shopify.storefront", storefront),
        _signal("shopify.hreflang_count", len(hreflangs), detail={"languages": hreflangs[:12]}),
    ]
    if canonical:
        signals.append(_signal("shopify.canonical_link", canonical))
    findings: List[Dict[str, Any]] = []
    if not shopify:
        findings.append(_finding("shopify.not_detected", "high", "Not a Shopify storefront",
                                 "No powered-by: Shopify header and no Shopify HTML markers - this audit's Shopify checks do not apply."))
    if hreflangs and not any(h in {"x-default"} or h.startswith(("en", "fr", "de", "es", "it", "ja", "nl", "pt")) for h in hreflangs):
        findings.append(_finding("shopify.hreflang_unusual", "low", "Unusual hreflang set",
                                 f"Found {hreflangs[:8]} - confirm the Markets configuration matches the published languages."))
    return _envelope("detect", url, signals=signals, findings=findings,
                     summary={"shopify": shopify, "storefront": storefront, "canonical_host": final_base})


# --------------------------------------------------------------------------- catalog

def _get_json(url: str, fetch_fn: Fetch) -> Optional[Any]:
    try:
        r = fetch_fn(url)
    except FetchError:
        return None
    if r["status"] != 200:
        return None
    try:
        return json.loads(r["body"])
    except (json.JSONDecodeError, TypeError):
        return None


def catalog(url: str, fetch_fn: Fetch = fetch, max_products: int = 5000) -> Dict[str, Any]:
    base = _base(url)
    products: List[Dict[str, Any]] = []
    page = 1
    feed_ok = False
    while len(products) < max_products:
        data = _get_json(f"{base}/products.json?limit=250&page={page}", fetch_fn)
        if not data or "products" not in data:
            break
        feed_ok = True
        batch = data["products"] or []
        products.extend(batch)
        if len(batch) < 250:
            break
        page += 1
    collections_data = _get_json(f"{base}/collections.json?limit=250", fetch_fn)
    collections = collections_data.get("collections", []) if isinstance(collections_data, dict) else []

    if not feed_ok:
        return _envelope("catalog", url, signals=[],
                         missing=["catalog_feed"],
                         findings=[_finding("catalog.feed_unavailable", "high", "Catalog feed unavailable",
                                            "/products.json did not return JSON - the store may block it, or it is password-protected.")],
                         summary={"products": None, "collections": None})

    variants = [v for p in products for v in (p.get("variants") or [])]
    with_images = sum(1 for p in products if p.get("images"))
    missing_desc = [p for p in products if not (p.get("body_html") or "").strip()]
    all_oos = [p for p in products if p.get("variants") and all(not v.get("available") for v in p["variants"])]
    no_price = [v for v in variants if str(v.get("price") or "").strip() in {"", "0", "0.0", "0.00", "None"}]
    missing_sku = [v for v in variants if not str(v.get("sku") or "").strip()]
    compare_at = [v for v in variants if v.get("compare_at_price")]
    untagged = [p for p in products if not (p.get("tags") or [])]
    no_type = [p for p in products if not (p.get("product_type") or "").strip()]
    titles: Dict[str, int] = {}
    for p in products:
        key = (p.get("title") or "").strip().lower()
        if key:
            titles[key] = titles.get(key, 0) + 1
    dup_titles = sorted(t for t, n in titles.items() if n > 1)
    multi_variant = [p for p in products if len(p.get("variants") or []) > 1]

    avg_variants = round(len(variants) / len(products), 2) if products else 0
    signals = [
        _signal("catalog.products", len(products)),
        _signal("catalog.collections", len(collections)),
        _signal("catalog.variants", len(variants)),
        _signal("catalog.variants_avg", avg_variants),
        _signal("catalog.products_with_images", with_images),
        _signal("catalog.products_without_description", len(missing_desc)),
        _signal("catalog.products_out_of_stock", len(all_oos)),
        _signal("catalog.variants_without_price", len(no_price)),
        _signal("catalog.variants_without_sku", len(missing_sku)),
        _signal("catalog.variants_with_compare_at", len(compare_at)),
        _signal("catalog.products_without_tags", len(untagged)),
        _signal("catalog.products_without_type", len(no_type)),
        _signal("catalog.duplicate_titles", len(dup_titles)),
        _signal("catalog.multi_variant_products", len(multi_variant)),
    ]
    findings: List[Dict[str, Any]] = []
    if with_images < len(products):
        findings.append(_finding("catalog.missing_images", "high", "Products without images",
                                 f"{len(products) - with_images} of {len(products)} published products have no image.", ))
    if missing_desc:
        findings.append(_finding("catalog.missing_description", "medium", "Products without a description",
                                 f"{len(missing_desc)} products have an empty body_html - thin PDP content AI engines cannot cite."))
    if no_price:
        findings.append(_finding("catalog.missing_price", "high", "Variants without a price",
                                 f"{len(no_price)} variants have no usable price."))
    if dup_titles:
        findings.append(_finding("catalog.duplicate_titles", "medium", "Duplicate product titles",
                                 f"{len(dup_titles)} titles appear more than once (e.g. {dup_titles[:3]})."))
    if all_oos:
        findings.append(_finding("catalog.out_of_stock", "low", "Products fully out of stock",
                                 f"{len(all_oos)} published products have no available variant."))
    if missing_sku:
        findings.append(_finding("catalog.missing_sku", "low", "Variants without a SKU",
                                 f"{len(missing_sku)} of {len(variants)} variants have no SKU - inventory reconciliation is harder."))
    if untagged:
        findings.append(_finding("catalog.untagged", "low", "Products without tags",
                                 f"{len(untagged)} products have no tags - collections and filters rely on them."))
    if no_type:
        findings.append(_finding("catalog.no_product_type", "low", "Products without product_type",
                                 f"{len(no_type)} products have no product_type; the Shopify taxonomy handles this better."))
    notes = ["/products.json exposes published products only - drafts and archived products are not visible."]
    return _envelope("catalog", url, signals=signals, findings=findings,
                     notes=notes, missing=["admin_only_fields"],
                     summary={"products": len(products), "collections": len(collections),
                              "variants": len(variants), "avg_variants": avg_variants})


# --------------------------------------------------------------------------- storefront

def parse_robots(text: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    groups: List[Dict[str, Any]] = []
    sitemaps: List[str] = []
    current: Optional[Dict[str, Any]] = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if current is None or current["rules"]:
                current = {"agents": [], "rules": []}
                groups.append(current)
            current["agents"].append(val.lower())
        elif key in {"allow", "disallow"} and current is not None:
            current["rules"].append((key == "allow", val))
        elif key == "sitemap":
            sitemaps.append(val)
    return groups, sitemaps


def _blocked(groups: List[Dict[str, Any]], agent: str, path: str = "/") -> Optional[bool]:
    """Longest-match robots rule for one crawler at one path. None = no rule applies."""
    wanted = agent.lower()
    group = next((g for g in groups if wanted in g["agents"]), None) or \
            next((g for g in groups if "*" in g["agents"]), None)
    if group is None:
        return None
    best_len, best_allow = -1, True
    for allow, rule in group["rules"]:
        if not rule:
            continue
        if path.startswith(rule):
            if len(rule) > best_len:
                best_len, best_allow = len(rule), allow
    if best_len == -1:
        return False
    return not best_allow


def _jsonld_blocks(body: str) -> List[str]:
    return re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        body, re.S | re.I,
    )


def _jsonld_types(blocks: List[str]) -> Tuple[List[str], List[str]]:
    types: List[str] = []
    errors: List[str] = []
    for raw in blocks:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            errors.append("invalid JSON-LD block")
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                t = node.get("@type")
                if isinstance(t, str):
                    types.append(t)
                elif isinstance(t, list):
                    types.extend(str(x) for x in t)
                if "@graph" in node and isinstance(node["@graph"], list):
                    stack.extend(node["@graph"])
            elif isinstance(node, list):
                stack.extend(node)
    return types, errors


def _noindex(body: str) -> bool:
    for m in re.finditer(r'<meta[^>]+>', body, re.I):
        tag = m.group(0)
        if re.search(r'name=["\']robots["\']', tag, re.I) and re.search(r'noindex', tag, re.I):
            return True
    return False


def storefront(url: str, fetch_fn: Fetch = fetch) -> Dict[str, Any]:
    base = _base(url)
    signals: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    missing: List[str] = []

    try:
        home = fetch_fn(base + "/")
    except FetchError as exc:
        return _error("storefront", url, f"could not reach {base}: {exc}", "check the URL and network access")

    # robots.txt
    robots = fetch_fn(base + "/robots.txt")
    if robots["status"] == 200:
        groups, sitemaps = parse_robots(robots["body"])
        blocked = [a for a in AI_CRAWLERS if _blocked(groups, a, "/") is True]
        signals.append(_signal("storefront.robots_present", 1))
        signals.append(_signal("storefront.ai_crawlers_blocked", len(blocked), detail={"crawlers": blocked}))
        signals.append(_signal("storefront.robots_sitemaps", len(sitemaps), detail={"sitemaps": sitemaps[:5]}))
        if blocked:
            findings.append(_finding("storefront.ai_crawlers_blocked", "medium", "AI crawlers blocked in robots.txt",
                                     f"Blocked: {', '.join(blocked)} - AI search engines cannot index the store."))
    else:
        missing.append("robots_txt")

    # sitemap index
    sitemap = fetch_fn(base + "/sitemap.xml")
    if sitemap["status"] == 200:
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap["body"])
        product_sitemaps = [l for l in locs if "sitemap_products_" in l]
        signals.append(_signal("storefront.sitemap_children", len(locs)))
        signals.append(_signal("storefront.product_sitemaps", len(product_sitemaps)))
        sample_urls = None
        if product_sitemaps:
            child = fetch_fn(product_sitemaps[0])
            if child["status"] == 200:
                sample_urls = len(re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", child["body"]))
                signals.append(_signal("storefront.sample_product_sitemap_urls", sample_urls,
                                       detail={"sitemap": product_sitemaps[0]}))
    else:
        missing.append("sitemap_xml")

    # /collections/all canonical
    coll = fetch_fn(base + "/collections/all")
    if coll["status"] == 200:
        canonical = _canonical(coll["body"], coll["url"])
        signals.append(_signal("storefront.collections_all_canonical", canonical or "missing"))
        if not canonical:
            findings.append(_finding("storefront.collections_all_no_canonical", "medium", "/collections/all has no canonical",
                                     "The all-products collection should canonicalise to itself or to the shop root."))
        if _noindex(coll["body"]):
            findings.append(_finding("storefront.collections_all_noindex", "high", "/collections/all is noindex",
                                     "The all-products collection is hidden from search - confirm this is intentional."))

    # sample PDP: variant canonical + duplicate JSON-LD
    sample = _get_json(f"{base}/products.json?limit=1", fetch_fn)
    if sample and sample.get("products"):
        prod = sample["products"][0]
        handle = prod.get("handle")
        variant_id = (prod.get("variants") or [{}])[0].get("id")
        pdp_url = f"{base}/products/{handle}" + (f"?variant={variant_id}" if variant_id else "")
        pdp = fetch_fn(pdp_url)
        if pdp["status"] == 200:
            canonical = _canonical(pdp["body"], pdp["url"])
            clean = f"{base}/products/{handle}"
            signals.append(_signal("storefront.pdp_variant_canonical", canonical or "missing",
                                   detail={"requested": pdp_url, "clean": clean}))
            if canonical and canonical.rstrip("/") != clean.rstrip("/"):
                findings.append(_finding("storefront.variant_canonical_unexpected", "low",
                                         "Variant URL canonicalises elsewhere",
                                         f"{pdp_url} -> {canonical} (expected {clean}) - usually fine, confirm intent."))
            blocks = _jsonld_blocks(pdp["body"])
            types, errors = _jsonld_types(blocks)
            dupes = sorted({t for t in types if types.count(t) > 1})
            signals.append(_signal("storefront.pdp_jsonld_blocks", len(blocks)))
            signals.append(_signal("storefront.pdp_jsonld_types", len(set(types)), detail={"types": sorted(set(types))}))
            signals.append(_signal("storefront.pdp_jsonld_duplicate_types", len(dupes), detail={"types": dupes}))
            if dupes:
                findings.append(_finding("storefront.duplicate_jsonld", "medium", "Duplicate JSON-LD on the PDP",
                                         f"{', '.join(dupes)} emitted more than once - the theme and an app both inject it, which splits the entity.",
                                         pages=[pdp_url]))
            if errors:
                findings.append(_finding("storefront.invalid_jsonld", "high", "Invalid JSON-LD on the PDP",
                                         "; ".join(sorted(set(errors))), pages=[pdp_url]))
        else:
            missing.append("pdp_sample")
    else:
        missing.append("pdp_sample")

    # search results page
    search = fetch_fn(base + "/search?q=shopify-audit")
    if search["status"] == 200:
        signals.append(_signal("storefront.search_noindex", 1 if _noindex(search["body"]) else 0))
        if not _noindex(search["body"]):
            findings.append(_finding("storefront.search_indexable", "medium", "Search results pages are indexable",
                                     "/search?q= responds without noindex - thin, infinite URLs can be crawled."))
    else:
        missing.append("search_page")

    return _envelope("storefront", url, signals=signals, findings=findings, missing=missing,
                     notes=["robots.txt and sitemap.xml are Shopify-generated unless the theme overrides robots.txt.liquid."])


# --------------------------------------------------------------------------- check (workspace)

def _num(value: Any) -> float:
    try:
        return float(str(value).replace("%", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return 0.0


def _gsc_file(path: Path) -> Dict[str, Any]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or "Clicks" not in reader.fieldnames:
            return {"file": path.name, "rows": 0, "error": "not a GSC Performance export"}
        rows = list(reader)
    clicks = [_num(r.get("Clicks")) for r in rows]
    dates = [r.get("Date", "") for r in rows if r.get("Date")]
    with_clicks = [1 if c >= 1 else 0 for c in clicks]
    first_zero = with_clicks.index(0) if 0 in with_clicks else len(with_clicks)
    monotone = all(a >= b for a, b in zip(with_clicks, with_clicks[1:]))
    capped = len(rows) >= 25000 and monotone and first_zero < len(rows)
    return {
        "file": path.name, "rows": len(rows),
        "queries": len({r.get("Query", "") for r in rows if r.get("Query")}),
        "pages": len({r.get("Page", "") for r in rows if r.get("Page")}),
        "date_min": min(dates) if dates else None, "date_max": max(dates) if dates else None,
        "clicks_total": round(sum(clicks)), "capped": capped,
        "implication": ("clicks complete; impressions truncated; CTR is an upper bound"
                        if capped else "no row cap detected"),
    }


EXPORTS = {
    "products": ("products", ".csv"),
    "orders": ("orders", ".csv"),
    "customers": ("customers", ".csv"),
    "redirects": ("redirect", ".csv"),
    "theme": ("theme", ".zip"),
    "analytics": ("analytics", ".csv"),
}


def check(workspace: str) -> Dict[str, Any]:
    root = Path(workspace)
    if not root.exists():
        return _error("check", workspace, f"workspace not found: {workspace}", "create the folder and drop the exports in")
    files = [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts]
    found: Dict[str, List[str]] = {}
    for key, (needle, suffix) in EXPORTS.items():
        hits = [str(p.relative_to(root)) for p in files
                if p.suffix.lower() == suffix and needle in p.name.lower()]
        found[key] = hits
    gsc_paths = [p for p in files if p.suffix.lower() == ".csv"
                 and (GSC_PAT.search(p.name) or GSC_DIR_PAT.search(p.parent.name))]
    gsc = [_gsc_file(p) for p in gsc_paths]
    gbp = [str(p.relative_to(root)) for p in files
           if GBP_PAT.search(p.name) and p.suffix.lower() in {".csv", ".xlsx", ".json"}]
    missing = [k for k, v in found.items() if not v] + ([] if gsc else ["gsc_export"]) + ([] if gbp else ["gbp_export"])
    signals = [
        _signal(f"intake.{k}", len(v)) for k, v in found.items()
    ] + [
        _signal("intake.gsc_exports", len(gsc)),
        _signal("intake.gbp_exports", len(gbp)),
        _signal("intake.files_scanned", len(files)),
    ]
    findings: List[Dict[str, Any]] = []
    for g in gsc:
        if g.get("capped"):
            findings.append(_finding("intake.gsc_capped", "high", "GSC export is row-capped",
                                     f"{g['file']}: {g['rows']} rows - {g['implication']}."))
    for key in ("products", "orders", "customers"):
        if not found[key]:
            findings.append(_finding(f"intake.{key}", "medium", f"No {key} export",
                                     f"Drop a Shopify Admin {key} CSV into {workspace}."))
    return _envelope("check", workspace, signals=signals, findings=findings, missing=missing,
                     summary={"gsc": gsc, "gbp": gbp, "found": {k: v[:3] for k, v in found.items()}},
                     notes=["Admin exports are user-supplied; this command reads files, it does not call the Admin API."])


# --------------------------------------------------------------------------- report

def report(envelope_path: str) -> str:
    data = json.loads(Path(envelope_path).read_text(encoding="utf-8"))
    lines = [f"# Shopify audit - {data.get('command', '?')}",
             "", f"**Target:** {data.get('target', '?')}", ""]
    comp = data.get("completeness", {})
    lines.append(f"**Evidence:** {data.get('evidence', {}).get('stamp', '?')} · "
                 f"signals {comp.get('signals', '?')}")
    if comp.get("missing"):
        lines.append(f"**Not measured:** {', '.join(comp['missing'])}")
    lines += ["", "## Signals", "", "| Signal | Value | Class |", "|---|---|---|"]
    for s in data.get("signals", []):
        lines.append(f"| `{s['id']}` | {str(s['value'])[:80]} | {s['class']} |")
    findings = data.get("findings", [])
    lines += ["", "## Findings", ""]
    if findings:
        lines += ["| Severity | Finding | Detail |", "|---|---|---|"]
        for f in findings:
            lines.append(f"| {f['severity']} | `{f['id']}` {f['title']} | {f['detail']} |")
    else:
        lines.append("No findings.")
    if data.get("error"):
        lines += ["", f"**Error:** {data['error']['message']}", f"**Hint:** {data['error']['hint']}"]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- cli

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="shopify_audit", description="Deterministic Shopify store evidence")
    p.add_argument("--version", action="store_true", help="print the toolkit version and exit")
    sub = p.add_subparsers(dest="subcommand")

    sp = sub.add_parser("detect", help="Shopify fingerprint, canonical host, storefront type")
    sp.add_argument("target")
    sp.set_defaults(func=lambda a: detect(a.target))

    sp = sub.add_parser("catalog", help="products.json + collections.json statistics")
    sp.add_argument("target")
    sp.add_argument("--max-products", type=int, default=5000)
    sp.set_defaults(func=lambda a: catalog(a.target, max_products=a.max_products))

    sp = sub.add_parser("storefront", help="robots, sitemaps, canonicals, JSON-LD")
    sp.add_argument("target")
    sp.set_defaults(func=lambda a: storefront(a.target))

    sp = sub.add_parser("check", help="Admin/analytics exports in a workspace + GSC row cap")
    sp.add_argument("target")
    sp.set_defaults(func=lambda a: check(a.target))

    sp = sub.add_parser("report", help="render an envelope as markdown")
    sp.add_argument("target")
    sp.add_argument("--out")
    sp.set_defaults(func=lambda a: _report_cmd(a.target, a.out))
    return p


def _report_cmd(path: str, out: Optional[str]) -> Dict[str, Any]:
    text = report(path)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    return {"ok": True, "command": "report", "target": path, "toolkit_version": TOOLKIT_VERSION,
            "markdown": text, "written": out or "inline"}


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.version:
        print(json.dumps({"toolkit": "doddle-shopify-audit", "toolkit_version": TOOLKIT_VERSION,
                          "envelope_version": ENVELOPE_VERSION, "python": sys.version.split()[0]}, indent=2))
        return 0
    if not getattr(args, "func", None):
        build_parser().print_help()
        return 0
    result = args.func(args)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
