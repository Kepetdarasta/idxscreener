# IDX Screener — Public Data Only Policy

**Status:** Binding project constraint  
**Effective:** 2026-12-28  
**Applies to:** All IDX Screener modules, data pipelines, research, architecture, and roadmap decisions.

## 1. Non-negotiable rule

IDX Screener will use **only data that is publicly available and accessible without purchasing, subscribing, contacting an institution/vendor, requesting special access, or obtaining private credentials**.

The project will not:
- buy, subscribe to, or license data products;
- contact IDX, brokers, redistributors, vendors, or other institutions to request data, samples, credentials, quotes, or special access;
- build dependencies on paid feeds, private APIs, gated portals, or services requiring individual approval;
- incur data acquisition or data licensing costs.

This policy supersedes any earlier source-procurement plan.

## 2. Allowed sources

A source may be considered only when ordinary users can access it publicly without a purchase or special arrangement. Examples to evaluate (not pre-approved):
- official public IDX pages, reports, announcements, and downloadable files;
- public issuer financial statements and disclosures;
- public government or regulator datasets;
- public market-data pages or endpoints, subject to their published terms and technical stability;
- other openly accessible sources with documented provenance.

Publicly reachable does not automatically mean unrestricted reuse. Before implementation, record the source URL, access method, retrieval time, terms/robots/API conditions where applicable, permitted use, attribution requirements, and limitations. Do not bypass authentication, paywalls, rate limits, or access controls.

## 3. Source acceptance checklist

For every source and field:
- [ ] Publicly accessible without payment, subscription, outreach, or special credentials.
- [ ] Source identity and exact URL recorded.
- [ ] Terms of use and reuse/display restrictions reviewed from public documentation.
- [ ] Field definitions, units, currency, scale, date/time semantics, and update cadence evidenced.
- [ ] Historical coverage and missing-data behavior measured.
- [ ] Provenance and retrieval timestamp retained.
- [ ] Reliability and freshness monitored.
- [ ] Fallback behavior is explicit; unknown or changed fields fail closed.

If a required field is unavailable from acceptable public sources, mark it **UNAVAILABLE_FROM_PUBLIC_SOURCES** and document the effect on the feature. Do not replace it with a paid/private source.

## 4. Feature implications

- **Security master / universe:** use public official listings and public company/security disclosures where accessible; validate ordinary-share classification and listing status. Unknown classifications fail closed.
- **OHLCV and screening:** use only acceptable public price/volume sources. Record provenance, unit uncertainty, adjustments, coverage, and freshness. Do not claim exchange-grade accuracy without evidence.
- **Foreign flow:** implement only if public data exposes adequate investor-category/foreign net-flow fields with clear definitions. Otherwise mark unavailable; do not infer exact foreign flow from unrelated proxies.
- **Broker summary:** implement only if public sources expose broker-level buy/sell data and usage is permitted. Otherwise mark unavailable.
- **Fundamentals:** use public issuer financial statements/disclosures and other public official records. Preserve publication timestamps, statement periods, units, consolidation scope, and restatements where public evidence supports them.
- **Financial ratios and valuation:** calculate only from validated public inputs with documented formulas and point-in-time availability. Missing inputs must remain missing, not be silently imputed.
- **Portfolio tracking:** use only user-entered holdings, transactions, cash, and public prices; never seek private broker account access.
- **Signals and derived outputs:** clearly label estimates/proxies and data limitations; do not present inferred or incomplete fields as official facts.

## 5. Roadmap and approval gates

1. Inventory public sources already available; no outreach.
2. Verify access method, public terms, field semantics, coverage, and freshness using publicly accessible documentation/data.
3. Build offline source adapters and tests using public samples only.
4. Implement provenance and data-quality monitoring.
5. Propose schema/migrations only after source contracts are evidenced.
6. Any STAGING database write or ETL run still requires separate explicit approval.
7. Production deployment, ETL activation, or PR merge still requires separate explicit approval.

## 6. Superseded plan

The prior document `fundamental-source-intake-gate-20261228.md` requested IDX Data Reference samples and licensing clarification directly from IDX or a redistributor. That procurement workflow is **cancelled and must not be followed**. The document is retained only as historical context; this policy governs all future work.

## 7. Decision record

The project owner explicitly directed on 2026-12-28 that IDX Screener must not buy data or contact institutions/vendors for data or similar services. Publicly accessible data only is the permanent planning constraint unless the owner explicitly changes it.
