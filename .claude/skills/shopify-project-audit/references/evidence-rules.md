# Evidence rules for a Shopify audit

## Classes (keep them separate)

| Class | Meaning | Example |
|-------|---------|---------|
| `live` | a tool answered in this session | GSC MCP query data, Storefront Catalog MCP product |
| `deterministic` | a toolkit computed it from fetched evidence | `dshop catalog` counts, `dseo` technical signals |
| `third-party` | an export someone else produced | Shopify Analytics CSV, GA4 export, Ahrefs export |
| `stale` | older than the measurement window | last quarter's GSC export |
| `not available` | no source exists | orders, customers, inventory without Admin data |
| `decision` | a human chose it | "we will not pursue paid ads this quarter" |

Never blend a `live` metric into a deterministic score, and never turn `not available` into `0`.

## Shopify-specific traps

- `/products.json` shows **published** products only. A count mismatch with the Admin is expected.
- Admin-only fields (orders, customers, inventory, cost, metafields, theme code) are `not available`
  without a user export or an API token.
- Variant URLs are not separate products. Check the canonical before calling it a duplicate.
- The Storefront Catalog MCP is **read-only** for catalog/location tools; cart and checkout tools
  mutate a buyer session and are out of scope for an audit.
- `www` vs apex is a redirect, not a duplicate - report the canonical host.
- A theme fix is a lab improvement until CrUX confirms it (~28 days). Say which one you measured.
