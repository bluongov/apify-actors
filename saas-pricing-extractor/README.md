# SaaS Pricing Page Scraper & Extractor: Domain to Pricing Tiers

Give this Actor SaaS or B2B domains; it finds each pricing page and extracts plan tiers, prices, billing intervals, currencies, and packaging signals (free tier, trial, enterprise plan, annual discount) into one row per domain.

## What data you get

| Field | Description |
|---|---|
| `input` / `domain` | Your input and the normalized domain |
| `pricingUrl` | The pricing page that was parsed |
| `discoveryMethod` | How it was found: direct URL, path probe (e.g. `path_probe:/pricing`), or homepage link |
| `httpStatus` / `pageTitle` | HTTP status and title of the pricing page |
| `currenciesDetected` | Currencies seen on the page, e.g. `["USD"]` |
| `detectedTierNames` | Plan names, e.g. Free, Pro, Team, Enterprise |
| `tiers` | One object per plan: `name`, `price`, `currency`, `interval` (e.g. `month`, `per-seat/month`), `rawPrice`, `isCustom` |
| `tierSummary` | One-line summary, e.g. `Free ($0) \| Basic ($10/seat/mo) \| Business ($16/seat/mo) \| Enterprise (Custom)` |
| `lowestPrice` / `highestPrice` | Lowest and highest **paid** tier price |
| `priceExtractionSource` | `tier_cards` (prices read from plan cards) or `page_heuristic` (prices from page text; less reliable) |
| `hasFreeTier` / `hasFreeTrial` | Free plan and free trial flags |
| `hasEnterpriseTier` / `hasAnnualDiscount` | Enterprise/contact-sales plan and annual discount flags |
| `billingModels` | e.g. `per-seat`, `usage-based`, `freemium`, `custom-enterprise`, `flat-rate` |
| `pricesFound` | All price mentions; usage/add-on prices are flagged `isUsage: true` |
| `evidenceSnippet` | Optional page text excerpt for review or LLM workflows |
| `error` | Reason when no pricing was found |

## Use cases

- **Competitive intelligence:** track competitors' plans and prices on a schedule and spot packaging changes.
- **Sales and RevOps segmentation:** filter account lists by `hasFreeTier`, `hasEnterpriseTier`, or `lowestPrice`.
- **Market research:** compare pricing models across a SaaS category.

## How to use

1. In Apify Console, paste domains (e.g. `supabase.com`) or direct pricing URLs.
2. Optionally enable the evidence snippet.
3. Click **Start** and export the dataset as CSV, Excel, or JSON.
4. Or call the Apify API:

```bash
curl -X POST "https://api.apify.com/v2/acts/bluongov~saas-pricing-extractor/run-sync-get-dataset-items?token=YOUR_APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"domains": ["supabase.com", "linear.app"]}'
```

The Actor tries `/pricing`, `/plans`, `/prices`, and `/packages`, then falls back to the pricing link on the homepage. It only accepts pages whose URL is a pricing or plans page.

## Input example

```json
{
  "domains": ["supabase.com", "linear.app", "https://supabase.com/pricing"],
  "includeEvidenceSnippet": false,
  "concurrency": 5,
  "timeoutSeconds": 15
}
```

## Output example

```json
{
  "input": "supabase.com",
  "domain": "supabase.com",
  "pricingUrl": "https://supabase.com/pricing",
  "discoveryMethod": "path_probe:/pricing",
  "httpStatus": 200,
  "pageTitle": "Pricing & Fees | Supabase",
  "currenciesDetected": ["USD"],
  "detectedTierNames": ["Free", "Pro", "Team", "Enterprise"],
  "tiers": [
    { "name": "Free", "price": 0, "currency": "USD", "interval": "month", "rawPrice": "$ 0 / month", "isCustom": false },
    { "name": "Pro", "price": 25, "currency": "USD", "interval": "month", "rawPrice": "$ 25 / month", "isCustom": false },
    { "name": "Team", "price": 599, "currency": "USD", "interval": "month", "rawPrice": "$ 599 / month", "isCustom": false },
    { "name": "Enterprise", "price": null, "currency": null, "interval": null, "rawPrice": "Custom", "isCustom": true }
  ],
  "tierSummary": "Free ($0/mo) | Pro ($25/mo) | Team ($599/mo) | Enterprise (Custom)",
  "lowestPrice": 25,
  "highestPrice": 599,
  "priceExtractionSource": "tier_cards",
  "hasFreeTier": true,
  "hasFreeTrial": false,
  "hasEnterpriseTier": true,
  "hasAnnualDiscount": false,
  "billingModels": ["per-seat", "usage-based", "freemium", "custom-enterprise"],
  "pricesFound": [
    { "amount": 25, "currency": "USD", "interval": "month", "raw": "$ 25 / month", "source": "html_text", "isUsage": false },
    { "amount": 10, "currency": "USD", "interval": "month", "raw": "$10/mo", "source": "html_text", "isUsage": true }
  ],
  "evidenceSnippet": null,
  "error": null
}
```

The `$10/mo` entry is a compute add-on, not a plan. Use `tiers` for plan prices.

## Pricing

Pay per event: **$0.005 per priced domain** (`domain-priced`), i.e. **$5 per 1,000 domains**.

A domain is charged only when at least one tier or price is extracted. Domains with no pricing page, or with a page that yields no pricing data, return an `error` and are **not charged**.

- 200 domains, 170 with pricing extracted: 170 × $0.005 = **$0.85**.
- 5,000 domains, 3,600 with pricing extracted: 3,600 × $0.005 = **$18.00**.

## Limitations

- Uses plain HTTP requests, not a browser. Pricing pages rendered entirely by JavaScript, or protected by bot challenges, may return no data (not charged).
- Some sites show location-based currencies, which may differ from what you see.
- `lowestPrice`/`highestPrice` compare headline tier prices and can mix monthly and yearly intervals; check `tiers[].interval`.
- Extraction is heuristic. `tier_cards` prices are the most reliable; treat `page_heuristic` and `pricesFound` with care and verify before critical decisions.

## Integrations

- **Apify API** and JavaScript/Python clients, plus schedules.
- **Clay**, **n8n**, **Make**, and **Zapier** via their Apify integrations or HTTP modules.
- **Apify MCP server**: AI agents can call this Actor as a tool; dataset and output schemas describe every field.

## FAQ

**Do I need proxies or an LLM API key?**
No. Extraction is deterministic HTML and JSON-LD parsing.

**Can I pass the exact pricing URL?**
Yes. Put the full URL (e.g. `https://example.com/plans`) in `domains`; it is parsed directly.

**Why did a domain return an error?**
No pricing page was found, it needs JavaScript, or the site blocked the request. Not charged.

**What is `priceExtractionSource`?**
`tier_cards`: prices read from plan cards. `page_heuristic`: no card prices found, so the range comes from page text; treat it as approximate.

**Does it capture usage-based prices?**
Yes, in `pricesFound` with `isUsage: true`; they are excluded from the `page_heuristic` range. Shorthand such as `$15k` is read as 15000.

## Legal / data source

The Actor reads publicly accessible pricing pages, the same content any visitor sees. You are responsible for complying with each website's terms and applicable law when using the results. Prices change often; always confirm on the vendor's site. If evidence snippets contain personal data, GDPR may apply.
