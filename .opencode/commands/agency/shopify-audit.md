---
description: Full 360° Shopify store audit — catalog, storefront, SEO/GEO, Search Console, local, content and social, ending in an executable work pack
---

**Skills**: Activate `shopify-project-audit` (id `agency.shopify.full-audit`) for the engagement,
`shopify-catalog-audit` (`agency.shopify.catalog`) for product data and `shopify-theme-audit`
(`agency.shopify.theme`) for the storefront.

**Toolkit**: `python3 scripts/dshop detect|catalog|storefront|check <target>`, `python3 scripts/dseo audit|schema|robots|gsc-import`, `python3 scripts/dsocial`.
**Live data**: `doddle.tool.v1.shopify.searchCatalog` (Storefront Catalog MCP, optional),
`doddle.tool.v1.gsc.getSearchAnalytics`, `doddle.tool.v1.ga4.getReport`.

## Prerequisites

- The store must be publicly reachable (password-protected stores cannot be audited).
- Search Console is optional: without it, ask for a Performance export and run `dseo gsc-import`;
  if neither exists, the audit is crawl-only and says so in the headline.
- Admin exports (orders, customers, inventory) are optional and always `not available` without them.

## Workflow

1. **Frame.** Store URL, both windows, goal, missing sources. Classify the store archetype from `verticals/`.
2. **Intake.** `python3 scripts/dshop check <workspace>`.
3. **Measure.** `dshop detect`, `dshop catalog`, `dshop storefront`, `dseo audit`, `dseo schema`, GSC live or export, GBP/local if physical, social via `dsocial`. Tag every number with its evidence class.
4. **Evidence record.** One frozen markdown report; never edit it during execution.
5. **Execution pack.** Issue register, decision log, playbooks, baseline, changelog.
6. **Content/social workstream.** Editorial and social calendars, GBP plan.
7. **Prioritise** by impact ÷ effort, then verify like-for-like.

## Output

Headline with evidence classes · scorecard (catalog / storefront / SEO / search / local / social) · findings table · prioritised plan · data sources and what was NOT AVAILABLE · one next command.

Expected arguments: store_url window comparison_window goal
Arguments supplied: $ARGUMENTS
