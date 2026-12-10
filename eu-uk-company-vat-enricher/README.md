# EU VAT Number Validator (VIES) & UK Companies House Bulk Enricher

Validate EU VAT numbers in bulk against the official European Commission VIES service and enrich UK companies from Companies House (status, SIC codes, address, overdue filings, active directors). One flat row per input, ready for spreadsheets and CRMs.

## What data you get

**EU VAT validation** (`source: "eu_vies"`)

| Field | Description |
|---|---|
| `query` | Your input as supplied |
| `countryCode` / `vatNumber` | Normalized country prefix and number |
| `isValid` | `true`/`false` from VIES; `null` if VIES could not answer |
| `companyName` / `registeredAddress` | Name and address as published by the member state (`null` where not published, e.g. Spain, Germany) |
| `requestDate` | Time of the VIES check |
| `error` | Reason if the check failed |

**UK company enrichment** (`source: "uk_companies_house"`)

| Field | Description |
|---|---|
| `query` / `matchMethod` | Your input and how it was matched: `company_number` or `exact_name` |
| `companyNumber` / `companyName` | Official registration number and name |
| `companyStatus` / `companyType` | e.g. Active, Dissolved; Private limited Company |
| `incorporatedOn` | Incorporation date (ISO, YYYY-MM-DD) |
| `registeredAddress` | Registered office address |
| `sicCodes` / `sicCodesJoined` | SIC codes as a list and as one string |
| `accountsOverdue` / `confirmationOverdue` | Filing risk flags |
| `activeOfficersCount` / `activeOfficers` | Active officers with `name`, `role`, `appointedOn` |
| `activeOfficersNames` | Officer names joined with ` \| ` for spreadsheets |
| `profileUrl` | Companies House page |
| `candidates` | Top 3 possible matches (`companyNumber`, `companyName`, `status`) when a name is not matched confidently |
| `error` | Reason for any failed lookup |

## Use cases

- **KYB / supplier onboarding:** confirm a VAT number is valid and a UK company is active with no overdue filings.
- **Accounting:** check customer VAT numbers before applying intra-EU reverse charge.
- **B2B lead enrichment:** add status, SIC codes, and directors to UK account lists.

## How to use

1. In Apify Console, add EU VAT numbers (with country prefix) and/or UK company numbers or names.
2. Optionally add a free Companies House API key.
3. Click **Start**, then export the dataset as CSV, Excel, or JSON.
4. Or call the Apify API:

```bash
curl -X POST "https://api.apify.com/v2/acts/bluongov~eu-uk-company-vat-enricher/run-sync-get-dataset-items?token=YOUR_APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"euVatNumbers": ["IE6388047V"], "ukCompanyQueries": ["09446231"]}'
```

## Input example

```json
{
  "euVatNumbers": ["EL094014201", "IE6388047V", "ESA28015865"],
  "ukCompanyQueries": ["09446231", "Monzo Bank Limited"],
  "includeOfficers": true,
  "maxOfficersPerCompany": 10,
  "concurrency": 3,
  "companiesHouseApiKey": ""
}
```

VAT numbers need the 2-letter prefix. Greek `GR` is converted to `EL` automatically (e.g. `GR094014201` → `EL094014201`). `GB` numbers are rejected with a clear error (post-Brexit, only Northern Ireland, `XI`, is in VIES).

## Output example

```json
[
  {
    "source": "eu_vies",
    "query": "IE6388047V",
    "countryCode": "IE",
    "vatNumber": "6388047V",
    "isValid": true,
    "companyName": "GOOGLE IRELAND LIMITED",
    "registeredAddress": "3RD FLOOR, GORDON HOUSE, BARROW STREET, DUBLIN 4",
    "requestDate": "2026-12-10T13:13:42.202Z",
    "error": null
  },
  {
    "source": "uk_companies_house",
    "query": "09446231",
    "matchMethod": "company_number",
    "companyNumber": "09446231",
    "companyName": "MONZO BANK LIMITED",
    "companyStatus": "Active",
    "companyType": "Private limited Company",
    "incorporatedOn": "2015-02-18",
    "registeredAddress": "Broadwalk House, 5 Appold Street, London, England, EC2A 2AG",
    "sicCodesJoined": "64191 - Banks | 64999 - Financial intermediation not elsewhere classified",
    "accountsOverdue": false,
    "confirmationOverdue": false,
    "activeOfficersCount": 1,
    "activeOfficers": [{ "name": "MCCULLAGH, Paul", "role": "Secretary", "appointedOn": "2023-09-12" }],
    "activeOfficersNames": "MCCULLAGH, Paul",
    "profileUrl": "https://find-and-update.company-information.service.gov.uk/company/09446231",
    "candidates": null,
    "error": null
  }
]
```

## Pricing

Pay per event: **$0.003 per enriched company** (`company-enriched`), i.e. **$3 per 1,000**.

You are charged only for definitive results:
- a VAT number that VIES answered as valid **or** invalid;
- a UK company that was found.

You are **not** charged for malformed input, VIES service errors, UK names without a confident match, or network failures.

Examples:
- 2,000 UK company numbers, 1,950 found: 1,950 × $0.003 = **$5.85**.
- 1,000 VAT numbers, 40 returned VIES outages: 960 × $0.003 = **$2.88**.

The Actor respects the maximum charge limit you set for a run and stops when it is reached.

## Limitations

- VIES relies on national systems. Outages (`MS_UNAVAILABLE`, `MS_MAX_CONCURRENT_REQ`, `TIMEOUT`) are retried; persistent failures return `isValid: null` (not charged).
- Some member states (e.g. Spain, Germany) do not publish name or address through VIES, so those fields are `null` even for valid numbers.
- UK name search accepts only exact normalized matches (ignoring case, punctuation, LTD/LIMITED/PLC); otherwise you get "No confident match" plus `candidates`.
- Without an API key, UK lookups use at most 3 parallel requests to respect GOV.UK services.

## Integrations

- **Apify API** and JavaScript/Python clients, including schedules.
- **Clay**, **n8n**, **Make**, and **Zapier** via their Apify integrations or HTTP modules.
- **Apify MCP server**: AI agents can call this Actor as a tool; the dataset and output schemas describe every field.

## FAQ

**Do I need an API key?**
No. VIES needs no key, and UK lookups work without one. For more than ~200 UK companies, a free Companies House API key is recommended: faster and rate-limit friendly.

**Why is my UK company name not matched?**
Only exact normalized name matches are accepted, to avoid silently returning the wrong company. Pick from `candidates` and re-run with the company number.

**Why is `isValid` null?**
VIES did not answer (national system outage). The row is not charged; re-run it later.

**Can I validate UK VAT numbers?**
No. VIES covers EU member states and Northern Ireland (`XI`) only.

## Legal / data source

Data comes from public official sources: European Commission VIES and UK Companies House. You are responsible for compliant use of the results. Officer names are personal data: storing or processing them requires a lawful basis under GDPR / UK GDPR. This Actor is not affiliated with either authority.
