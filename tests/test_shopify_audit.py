"""shopify_audit tests - a fake fetcher, so nothing touches the network."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import shopify_audit as sa  # noqa: E402


def resp(url, status=200, body="", headers=None):
    return {"url": url, "status": status, "headers": headers or {}, "body": body}


class Fake:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, timeout=20.0):
        self.calls.append(url)
        if url in self.routes:
            r = self.routes[url]
            return resp(url, r[0], r[1], r[2] if len(r) > 2 else {}) if isinstance(r, tuple) else r
        return resp(url, 404, "")


def product(pid, title="Mug", handle=None, images=True, desc="A mug", variants=None, tags=None, ptype="Home"):
    return {
        "id": pid, "title": title, "handle": handle or f"p{pid}",
        "body_html": desc, "images": [{"src": "x"}] if images else [],
        "variants": variants or [{"id": pid * 10, "price": "12.00", "available": True, "sku": "S1"}],
        "tags": tags if tags is not None else ["home"], "product_type": ptype,
    }


# --------------------------------------------------------------------------- detect

def test_detect_liquid_store():
    html = "<html><div class='shopify-section'><link rel='canonical' href='https://shop.example/'></div></html>"
    fake = Fake({"https://shop.example/": resp("https://shop.example/", 200, html, {"powered-by": "Shopify"})})
    env = sa.detect("shop.example", fetch_fn=fake)
    assert env["ok"] is True
    sig = {s["id"]: s["value"] for s in env["signals"]}
    assert sig["shopify.detected"] == 1
    assert sig["shopify.storefront"] == "online-store (Liquid)"
    assert sig["shopify.canonical_host"] == "https://shop.example"


def test_detect_non_shopify():
    fake = Fake({"https://plain.example/": resp("https://plain.example/", 200, "<html>hello</html>")})
    env = sa.detect("https://plain.example", fetch_fn=fake)
    sig = {s["id"]: s["value"] for s in env["signals"]}
    assert sig["shopify.detected"] == 0
    assert env["findings"][0]["id"] == "shopify.not_detected"


def test_detect_unreachable_is_an_error_envelope():
    def boom(url, timeout=20.0):
        raise sa.FetchError("dns failure")
    env = sa.detect("https://nope.invalid", fetch_fn=boom)
    assert env["ok"] is False
    assert "dns failure" in env["error"]["message"]
    assert env["error"]["hint"]


# --------------------------------------------------------------------------- catalog

def test_catalog_counts_and_findings():
    page1 = {"products": [
        product(1, title="Mug", images=False),
        product(2, title="Mug", desc=""),
    ]}
    fake = Fake({
        "https://shop.example/products.json?limit=250&page=1": resp("", 200, json.dumps(page1)),
        "https://shop.example/products.json?limit=250&page=2": resp("", 200, json.dumps({"products": []})),
        "https://shop.example/collections.json?limit=250": resp("", 200, json.dumps({"collections": [{"id": 1}]})),
    })
    env = sa.catalog("https://shop.example", fetch_fn=fake)
    sig = {s["id"]: s["value"] for s in env["signals"]}
    assert sig["catalog.products"] == 2
    assert sig["catalog.collections"] == 1
    assert sig["catalog.products_without_description"] == 1
    assert sig["catalog.duplicate_titles"] == 1
    ids = {f["id"] for f in env["findings"]}
    assert {"catalog.missing_images", "catalog.missing_description", "catalog.duplicate_titles"} <= ids


def test_catalog_feed_unavailable():
    fake = Fake({})
    env = sa.catalog("https://shop.example", fetch_fn=fake)
    assert env["ok"] is True
    assert "catalog_feed" in env["completeness"]["missing"]
    assert env["findings"][0]["id"] == "catalog.feed_unavailable"
    assert env["summary"]["products"] is None


def test_catalog_paginates_past_a_full_page():
    full = {"products": [product(i) for i in range(250)]}
    fake = Fake({
        "https://shop.example/products.json?limit=250&page=1": resp("", 200, json.dumps(full)),
        "https://shop.example/products.json?limit=250&page=2": resp("", 200, json.dumps({"products": [product(999)]})),
        "https://shop.example/collections.json?limit=250": resp("", 200, json.dumps({"collections": []})),
    })
    env = sa.catalog("https://shop.example", fetch_fn=fake)
    assert env["summary"]["products"] == 251
    assert any("page=2" in c for c in fake.calls)


# --------------------------------------------------------------------------- robots

def test_parse_robots_and_longest_match():
    text = """# comment
User-agent: GPTBot
Disallow: /

User-agent: *
Allow: /products
Disallow: /products/private
Sitemap: https://shop.example/sitemap.xml
"""
    groups, sitemaps = sa.parse_robots(text)
    assert sitemaps == ["https://shop.example/sitemap.xml"]
    assert sa._blocked(groups, "GPTBot", "/") is True
    assert sa._blocked(groups, "SomeBot", "/products/mug") is False
    assert sa._blocked(groups, "SomeBot", "/products/private/x") is True
    assert sa._blocked(groups, "SomeBot", "/cart") is False


# --------------------------------------------------------------------------- storefront

def _storefront_fake(search_noindex=True):
    pdp = ("<html><head><link rel='canonical' href='https://shop.example/products/mug'></head><body>"
           "<script type='application/ld+json'>{\"@type\":\"Product\",\"name\":\"Mug\"}</script>"
           "<script type='application/ld+json'>{\"@type\":\"Product\",\"name\":\"Mug again\"}</script>"
           "</body></html>")
    return Fake({
        "https://shop.example/": resp("", 200, "<html>shop</html>", {"powered-by": "Shopify"}),
        "https://shop.example/robots.txt": resp("", 200, "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"),
        "https://shop.example/sitemap.xml": resp("", 200,
            "<sitemapindex><sitemap><loc>https://shop.example/sitemap_products_1.xml</loc></sitemap>"
            "<sitemap><loc>https://shop.example/sitemap_pages_1.xml</loc></sitemap></sitemapindex>"),
        "https://shop.example/sitemap_products_1.xml": resp("", 200,
            "<urlset><url><loc>https://shop.example/products/mug</loc></url>"
            "<url><loc>https://shop.example/products/cup</loc></url></urlset>"),
        "https://shop.example/collections/all": resp("", 200, "<html><link rel='canonical' href='https://shop.example/collections/all'></html>"),
        "https://shop.example/products.json?limit=1": resp("", 200, json.dumps({"products": [
            {"handle": "mug", "variants": [{"id": 11}]}]})),
        "https://shop.example/products/mug?variant=11": resp("", 200, pdp),
        "https://shop.example/search?q=shopify-audit": resp("", 200,
            "<html><head>" + ("<meta name='robots' content='noindex'>" if search_noindex else "") + "</head></html>"),
    })


def test_storefront_signals_and_findings():
    env = sa.storefront("https://shop.example", fetch_fn=_storefront_fake())
    sig = {s["id"]: s["value"] for s in env["signals"]}
    assert sig["storefront.ai_crawlers_blocked"] == 1
    assert sig["storefront.sitemap_children"] == 2
    assert sig["storefront.product_sitemaps"] == 1
    assert sig["storefront.sample_product_sitemap_urls"] == 2
    assert sig["storefront.pdp_jsonld_blocks"] == 2
    assert sig["storefront.pdp_jsonld_duplicate_types"] == 1
    assert sig["storefront.search_noindex"] == 1
    ids = {f["id"] for f in env["findings"]}
    assert "storefront.ai_crawlers_blocked" in ids
    assert "storefront.duplicate_jsonld" in ids


def test_storefront_flags_indexable_search_pages():
    env = sa.storefront("https://shop.example", fetch_fn=_storefront_fake(search_noindex=False))
    assert any(f["id"] == "storefront.search_indexable" for f in env["findings"])


# --------------------------------------------------------------------------- check

def _gsc(path, rows=25000, zeros=120):
    lines = ["Query,Clicks,Impressions,CTR,Position"]
    for i in range(rows):
        c = 0 if i >= rows - zeros else max(rows - i, 1)
        lines.append(f"q{i},{c},{c * 20},0.05,8.0")
    path.write_text("\n".join(lines) + "\n")


def test_check_detects_capped_gsc_and_missing_exports(tmp_path):
    (tmp_path / "products.csv").write_text("Handle,Title\nmug,Mug\n")
    _gsc(tmp_path / "gsc-queries.csv")
    env = sa.check(str(tmp_path))
    sig = {s["id"]: s["value"] for s in env["signals"]}
    assert sig["intake.products"] == 1
    assert sig["intake.gsc_exports"] == 1
    assert any(f["id"] == "intake.gsc_capped" for f in env["findings"])
    assert "orders" in env["completeness"]["missing"]
    assert env["summary"]["gsc"][0]["capped"] is True


def test_check_reads_the_standard_gsc_folder_name(tmp_path):
    folder = tmp_path / "example.com-Performance-on-Search-2026-12-01"
    folder.mkdir()
    _gsc(folder / "Queries.csv", rows=500, zeros=0)
    env = sa.check(str(tmp_path))
    assert env["summary"]["gsc"][0]["rows"] == 500
    assert env["summary"]["gsc"][0]["capped"] is False


def test_check_missing_workspace():
    env = sa.check("/definitely/not/here")
    assert env["ok"] is False
    assert env["error"]["hint"]


# --------------------------------------------------------------------------- report

def test_report_renders(tmp_path):
    env = sa.detect("https://plain.example", fetch_fn=Fake(
        {"https://plain.example/": resp("https://plain.example/", 200, "<html>x</html>")}))
    path = tmp_path / "env.json"
    path.write_text(json.dumps(env))
    md = sa.report(str(path))
    assert "# Shopify audit - detect" in md
    assert "shopify.not_detected" in md
    assert "Not measured" not in md  # no missing entries on detect


# --------------------------------------------------------------------------- cli

def test_cli_version(capsys):
    assert sa.main(["--version"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["toolkit"] == "doddle-shopify-audit"
