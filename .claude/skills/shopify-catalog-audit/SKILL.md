---
name: shopify-catalog-audit
id: agency.shopify.catalog
version: 1.0.0
blueprint: ./blueprint.yaml
description: "Audit a Shopify product catalog: product and variant integrity, images, descriptions, pricing, tags, collections, taxonomy and PDP structured data. Use when asked to review a Shopify catalog, product feed, PDP content, collection structure, or why products are not selling or indexing."
---

# Shopify Catalog Audit

Judge the catalog as a shopper and as a crawler: is every published product complete, findable,
priced, and describable by an AI engine?

## Deterministic Toolkit

```bash
python3 scripts/dshop catalog <url> --json    # products.json + collections.json statistics
python3 scripts/dseo schema <pdp-url> --json  # Product/Offer/Breadcrumb JSON-LD
```

Read `signals[]` for the counts and `findings[]` for the ranked issues. `/products.json` exposes
**published products only** - drafts and archived products are not visible, and orders, customers
or theme data are never in it.

## Live catalog (optional)

| Tool | Use |
|------|-----|
| `doddle.tool.v1.shopify.searchCatalog` | Search the storefront catalog as an AI agent sees it |
| `doddle.tool.v1.shopify.lookupCatalog` | Resolve product/variant IDs in bulk |
| `doddle.tool.v1.shopify.getProduct` | Full product detail with option availability |

These need an agent profile on `https://{storedomain}/api/ucp/mcp`. If they are not configured,
say `⚠️ NOT AVAILABLE - Storefront Catalog MCP not configured` and continue with the public feed.
Never call cart or checkout tools here.

## Workflow

1. **Feed integrity.** Run `dshop catalog`. If `catalog_feed` is missing, say the store blocks
   `/products.json` and stop - do not guess product counts.
2. **Product completeness.** Work through `findings[]`: missing images, empty descriptions,
   missing prices, duplicate titles, fully out-of-stock products, missing SKUs, untagged products,
   missing `product_type`.
3. **Variants and pricing.** Check `catalog.variants_avg`: many variants with no SKU or no price is
   an inventory/feed problem, not a design problem. Compare-at prices only where the business
   confirms a real former price - never infer a discount.
4. **Collections.** A product should be reachable from at least one collection with a clear
   intent. Smart collections built on tags fail silently when tags are missing.
5. **Taxonomy.** Prefer Shopify's product taxonomy category over free-text `product_type`; report
   uncategorised products.
6. **PDP structured data.** Run `dseo schema` on a representative PDP. Report missing
   `aggregateRating`/`review` as *recommended*, and duplicate `Product` nodes as a real bug (theme
   and app both emitting it).
7. **Prioritise.** Broken price/image > thin description > duplicate titles > tags/type > SKU.
8. **State the gaps.** Admin-only fields (cost, inventory levels, metafields) are `not available`
   without an export.

## Outputs

| Output | Path |
|--------|------|
| report | markdown |
| envelope | `dshop catalog` JSON |

## Related Skills

- `shopify-project-audit` - the full engagement this feeds
- `shopify-theme-audit` - template, canonical and performance issues
- `ecommerce-pdp`, `ecommerce-plp` - conversion-side page review
- `seo-schema`, `seo-ecommerce` - structured data and e-commerce organic
