# Shopify MCP and agent-commerce surfaces

Verified against Shopify's documentation, December 2026. This repo uses **read-only catalog and
location** tools; it never calls cart or checkout tools during an audit.

## 1. Shop MCP (buyer-facing, cross-merchant)

Shopify's hosted server at **`https://mcp.shop.com/`** (connect to the root, no `/mcp` path). It is
the recommended way to build *shopping* into an agent: find products from Shopify merchants, build
carts, check out, and use the buyer's Shop account.

- No API key and no UCP profile needed for search.
- The MCP client must support the **2026-07-28** MCP specification; older clients use the Shop CLI
  (`npm install --global @shopify/shop@latest`, `shop skill --install`) or plain HTTP.

| Capability | Tools | Audit use |
|---|---|---|
| Search / view products | `search_catalog`, `lookup_catalog`, `get_product` | **Yes** — how the store appears to AI shopping agents |
| Find physical stores | `search_locations`, `lookup_locations` | **Yes** — location presence |
| Carts | `create_cart`, `get_cart`, `update_cart` | **No** — mutates a buyer session |
| Checkouts | `create_checkout`, `get_checkout`, `update_checkout`, `complete_checkout` | **No** — never during an audit |
| Account / orders / spend | `get_account`, spend-request tools, `search_orders` | **No** — needs buyer sign-in and is not audit data |

## 2. Storefront Catalog MCP (one merchant - the audit's live catalog source)

Endpoint: **`POST https://{storedomain}/api/ucp/mcp`**. It implements the UCP catalog and location
capabilities (UCP **2026-08-25**).

- Every request must carry **`meta.ucp-agent.profile`** — a URL pointing at the agent's UCP profile.
- The tools returned depend on the capabilities the profile advertises.

| Tool | What it returns |
|---|---|
| `search_catalog` | Products matching a query: title, description, price range, media, options, variants, cursor pagination |
| `lookup_catalog` | Products/variants by ID (up to 10) |
| `get_product` | One product with option availability and variant selection |
| `search_locations` | The merchant's physical locations (only if the store sells in person and the profile declares location capabilities) |
| `lookup_locations` | Locations by ID |

## 3. Other Shopify paths

| Surface | Use | Notes |
|---|---|---|
| **Global Catalog MCP** | Cross-merchant product discovery | Not for a single-store audit |
| **Catalog API** (`shop.dev/docs/catalog-api`) | Direct product search over the Global Catalog | No accounts/carts/checkout |
| **Admin API / Admin exports** | Orders, customers, inventory, theme code, analytics | Store-owner scoped. Use a read-only custom app token or an Admin CSV export supplied by the client |
| **Shopify Analytics / GA4 / Search Console** | Performance, conversion, search queries | User-supplied exports unless an MCP is configured |

## How the audit uses this

| Source available | Behaviour |
|---|---|
| Storefront Catalog MCP configured | `shopify-catalog-audit` may call `search_catalog` / `get_product` / `search_locations` for live catalog and location truth |
| Not configured | Fall back to `/products.json` + `/collections.json`; mark MCP-only fields `⚠️ NOT AVAILABLE` |
| Admin data not supplied | Orders, customers, inventory and theme code are `not available` — say so, never estimate |
| Shop MCP configured | Read-only product/location tools may be used to see how the store appears to AI shopping agents |

Tool IDs in the blueprints are logical (`doddle.tool.v1.shopify.searchCatalog`); map them to whatever
the host exposes (`shopify_search_catalog` in opencode, `mcp_shopify_search_catalog` in Gemini CLI).
