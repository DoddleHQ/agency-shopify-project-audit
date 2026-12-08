---
name: shopify-theme-audit
id: agency.shopify.theme
version: 1.0.0
blueprint: ./blueprint.yaml
description: "Audit a Shopify storefront and theme: Liquid vs Hydrogen, canonical and variant URLs, faceted/search indexation, robots and sitemap coverage, hreflang/Markets, duplicate JSON-LD, app and script bloat, Core Web Vitals and checkout readiness. Use when asked why a Shopify store is slow, not indexing, or duplicating pages."
---

# Shopify Theme & Storefront Audit

The theme is the store's front end; most Shopify SEO bugs live there, not in the catalog.

## Deterministic Toolkit

```bash
python3 scripts/dshop detect    <url> --json   # Shopify fingerprint, canonical host, storefront type
python3 scripts/dshop storefront <url> --json  # robots, sitemaps, canonicals, duplicate JSON-LD
python3 scripts/dseo technical  <url> --json   # title, meta, canonical, H1, viewport, HTTPS, alt, length
python3 scripts/dseo audit      <url> --json   # crawl + score, max pages 50
```

## Workflow

1. **Classify the storefront.** `dshop detect` -> `online-store (Liquid)`, `hydrogen (headless)`
   or unknown. The advice differs: Liquid means theme templates; Hydrogen means a custom app
   (Remix/React) and Shopify's own theme advice may not apply.
2. **Crawl control.** From `dshop storefront`: robots rules (including AI crawlers), sitemap
   children and product sitemap coverage, search-page `noindex`.
3. **Duplicate URLs.** Variant URLs (`?variant=`), filtered collections (`?filter.*`), sort
   parameters, `/collections/all`, pagination. Canonical must point at one clean URL per product.
   Faceted URLs should be blocked or canonicalised, not left indexable.
4. **Markets and hreflang.** A Shopify Markets store needs self-referencing hreflang plus
   `x-default`, matching the published markets - report the languages found, do not invent them.
5. **Structured data.** `dshop storefront` counts PDP JSON-LD blocks and duplicate types; the
   theme and an app both emitting `Product` splits the entity. `dseo schema` lists the missing
   required/recommended properties.
6. **Performance.** Report lab vs field separately. Common Shopify causes: too many apps and app
   embeds, render-blocking third-party scripts, unoptimised hero images, font loading, infinite
   scroll without pagination. Do not claim a field-data improvement from a lab fix (CrUX ~28 days).
7. **Checkout.** Confirm the checkout is on Shopify's hosted checkout or Checkout Extensibility;
   `checkout.liquid` is legacy. Never test by placing an order - use a cart/checkout page read.
8. **Accessibility.** Alt text coverage comes from `dseo technical` (`technical.image_alt`); the
   rest (focus order, contrast, labels) is manual and tagged `advisory`.
9. **Prioritise** indexing blockers -> duplicate URLs -> schema -> performance -> accessibility.

## Outputs

| Output | Path |
|--------|------|
| report | markdown |
| envelope | `dshop storefront` JSON |

## Related Skills

- `shopify-project-audit` - the full engagement
- `shopify-catalog-audit` - product data quality
- `seo-technical`, `seo-migration` - crawl and URL changes
- `geo-crawlers` - AI-crawler access
