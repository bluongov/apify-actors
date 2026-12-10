# B2B Data Enrichment & Official Registry Apify Actors

Lightweight, pure-HTTP **Apify Store Actors** for B2B lead generation, KYB/VAT verification, public contractor/business license lookups, and SaaS pricing intelligence—built for **Clay**, **n8n**, **Make**, **Zapier**, and **AI Agents (Apify MCP)**.

No proxy subscriptions, no headless browser overhead, and **Pay-Per-Event** pricing (failed lookups and empty searches are never charged).

---

## Live Actors on Apify Store

| Actor | What It Does | Pricing | Apify Store |
|---|---|---|---|
| **EU VAT (VIES) & UK Companies House Enricher** | Bulk-validate EU VAT numbers via the official European Commission VIES REST API and enrich UK companies (status, SIC codes, registered address, overdue accounts/confirmation flags, active directors/officers). | $0.003 / record | [Run on Apify](https://apify.com/bluongov/eu-uk-company-vat-enricher) |
| **NY & IL (NYC + Chicago) Contractor & Business Licenses** | Query 5 official New York State (DOL), NYC (DCWP), and Chicago (IL) open-data Socrata registries for active contractor & business licenses with phones, addresses, and expiration dates. | $0.002 / record | [Run on Apify](https://apify.com/bluongov/ny-il-contractor-licenses) |
| **SaaS Pricing & Packaging Extractor** | Pass any list of SaaS domains or pricing URLs to extract plan tier names, monthly/annual prices, currencies, billing models (`per-seat`, `usage-based`, `freemium`), free tier/trial flags, and enterprise gates. | $0.005 / domain | [Run on Apify](https://apify.com/bluongov/saas-pricing-extractor) |

---

## Highlights

- **Clay, n8n, Make & MCP Ready:** Every Actor ships with strict `input_schema.json`, `output_schema.json`, and `dataset_schema.json` definitions for flat table exports and direct AI agent tool calls via Apify MCP.
- **Zero-Friction Testing:** Every Apify account includes **$5/month in free credits**—enough for **1,000–2,500 free lookups** across these Actors.
- **Fair Billing:** Invalid inputs, unmatched company names, JS-only pages with no extracted pricing, and upstream timeouts return clear error rows at **$0**.

---

## Local Development & Testing

Each Actor is self-contained in Python 3.12 (`apify` SDK v4 + `httpx` + `beautifulsoup4` / `lxml`):

```bash
cd eu-uk-company-vat-enricher   # or us-ny-il-contractor-business-licenses / saas-pricing-extractor
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt pytest pytest-asyncio
.venv/bin/pytest -v
```
