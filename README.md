# DoddleOS — Agency Shopify Project Audit

Standalone, agent-agnostic skill pack for running a **full 360° project audit** on a Shopify
store and turning it into an executable work pack.

## What's in this repo

| Path | Contents |
|---|---|
| `.claude/skills/` | **76 skills** — 3 Shopify-specific (`shopify-project-audit`, `shopify-catalog-audit`, `shopify-theme-audit`), 32 SEO/GEO, 5 Local, 30 Social, 5 Ecommerce, 1 Content |
| `.claude/agents/` | **18 agents** (SEO, GEO, Local, Social, Ecommerce roles), de-duplicated across packs |
| `.opencode/commands/` | **22 slash commands** in four groups: `seo` (10), `geo` (6), `ecommerce` (5), `agency` (1) |
| `verticals/` | Optional industry manifests: apparel, beauty, home-goods, food-beverage, b2b-wholesale, subscription, plus `_TEMPLATE` |
| `scripts/` | Four stdlib-only toolkits: `dshop` (new), `dseo`, `dsocial`, and the `check-links.py` dev check |
| `docs/shopify-mcp.md` | Verified Shopify MCP/agent-commerce surfaces and what the audit may use |

**No vertical is assumed.** The audit classifies the store from URL taxonomy, schema, product data,
query language and conversion signals, then loads a vertical manifest. If nothing matches it runs
core-only (`general`).

No client data, exports, drafts or audit reports are included in this repository.

## The product skills

- **`shopify-project-audit`** (`agency.shopify.full-audit`) — the whole engagement: frame and
  classify, intake gate, measure every layer, freeze the evidence record, build the execution pack,
  build the content/social workstream, prioritise, verify.
- **`shopify-catalog-audit`** (`agency.shopify.catalog`) — product/variant integrity, images,
  descriptions, pricing, tags, collections, taxonomy, PDP structured data.
- **`shopify-theme-audit`** (`agency.shopify.theme`) — Liquid vs Hydrogen, canonicals and variant
  URLs, faceted/search indexation, robots and sitemap coverage, hreflang/Markets, duplicate JSON-LD,
  app and script bloat, Core Web Vitals, checkout readiness, accessibility.

## Install

Run this from the folder that contains `your-project`:

```bash
git clone https://github.com/DoddleHQ/agency-shopify-project-audit.git
mkdir -p your-project/.claude/skills your-project/.claude/agents your-project/.opencode/commands your-project/verticals your-project/scripts
rsync -a --ignore-existing agency-shopify-project-audit/.claude/skills/ your-project/.claude/skills/
rsync -a --ignore-existing agency-shopify-project-audit/.claude/agents/ your-project/.claude/agents/
rsync -a --ignore-existing agency-shopify-project-audit/.opencode/commands/ your-project/.opencode/commands/
rsync -a --ignore-existing agency-shopify-project-audit/verticals/ your-project/verticals/
rsync -a --ignore-existing agency-shopify-project-audit/scripts/ your-project/scripts/
```

`--ignore-existing` keeps anything already in your project. Without `rsync`, use
`cp -Rn <source>/. <destination>/` (macOS `cp` exits 1 when it skips a file — harmless).

opencode reads `.claude/skills/` directly. Other hosts: `.agents/skills/` for Codex, Gemini CLI and
Antigravity CLI; `.github/skills/` for GitHub Copilot CLI. See DoddleOS
[`docs/harness-setup.md`](https://github.com/DoddleHQ/DoddleOS/blob/main/docs/harness-setup.md).

Then verify:

```bash
python3 your-project/scripts/dshop --version
python3 your-project/scripts/dseo doctor
python3 your-project/scripts/dsocial doctor
```

## Use

```text
/agency/shopify-audit https://shop.example.com "last 28 days" "previous 28 days" revenue
```

Drill-downs: `/seo/*`, `/geo/*`, `/ecommerce/*`.

## Toolkits

Python ≥3.9, standard library only.

```bash
python3 scripts/dshop detect    https://shop.example.com
python3 scripts/dshop catalog   https://shop.example.com
python3 scripts/dshop storefront https://shop.example.com
python3 scripts/dshop check     ./workspace
python3 scripts/dseo audit      https://shop.example.com --json
python3 scripts/dsocial doctor
```

`dshop` reads only public storefront endpoints (`/products.json`, `/collections.json`,
`/robots.txt`, `/sitemap.xml`, product pages) plus user-supplied Admin/analytics exports. It never
calls a cart or checkout tool.

## Shopify MCP sources

Optional and read-only: the Storefront Catalog MCP (`https://{storedomain}/api/ucp/mcp`) exposes
`search_catalog`, `lookup_catalog`, `get_product`, `search_locations` and `lookup_locations`. If it
is not configured, the audit says so and continues with the public feed. Details, endpoints and
the buyer-facing Shop MCP: [`docs/shopify-mcp.md`](docs/shopify-mcp.md).

## Rules

- Evidence classes stay separate: `live`, `deterministic`, `third-party`, `stale`, `not available`, `decision`.
- No fabricated prices, ratings, rankings, traffic, budgets or platform limits.
- Same window and dimensions for every comparison.
- Agents may move work to `VERIFY`; only QA moves to `DONE`, with a changelog row.
- No live store change without human approval.
- Cart and checkout MCP tools are never called during an audit.

## Sources

- [DoddleHQ/DoddleOS](https://github.com/DoddleHQ/DoddleOS)
- [DoddleHQ/doddle-social-media-skills](https://github.com/DoddleHQ/doddle-social-media-skills)
- [Shopify agentic commerce docs](https://shopify.dev/docs/agents)

License: MIT. Every bundled skill is MIT-licensed (DoddleOS packs and the social pack).
