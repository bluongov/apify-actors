# NY & IL Contractor and Business License Search API (New York State, NYC, Chicago)

Search five official New York and Illinois license registries (NYS contractors, elevator and mold licenses, NYC DCWP businesses, Chicago business licenses) in one run and get one normalized table with business names, license numbers, status, phones, addresses, and expiration dates.

## What data you get

| Field | Description |
|---|---|
| `source` | Registry key (below) |
| `registryState` | Jurisdiction of the registry: `NY` or `IL` |
| `state` | State of the business address (can differ, e.g. out-of-state mold contractors) |
| `licenseNumber` | License or certificate number |
| `businessName` / `dbaName` | Legal name and "doing business as" name |
| `category` | Business type, license type, or category, depending on the registry |
| `status` | Readable status, e.g. `Active` |
| `statusCode` | Raw status code from the registry, e.g. Chicago `AAI` |
| `phone` | Business phone where the registry publishes one |
| `address` / `city` / `zipCode` | Business address |
| `issuedDate` / `expirationDate` | License dates |
| `officers` | Business officers, where published |
| `mwbeOwned` | Minority/Women-owned Business Enterprise flag (NYS contractor registry) |

### Registries

- `ny_contractors`: NYS Department of Labor Public Work Contractor Registry (phones, MWBE flag, expiration dates).
- `ny_elevator`: NYS DOL elevator contractor licenses.
- `ny_mold`: NYS DOL mold contractor licenses (includes some out-of-state businesses licensed in NY).
- `nyc_businesses`: NYC Department of Consumer and Worker Protection (DCWP) licensed businesses, with contact phone and category.
- `chicago_licenses`: City of Chicago "Business Licenses - Current Active" dataset (no phone numbers).

## Use cases

- **Local B2B lead lists:** licensed contractors and businesses by trade, city, or ZIP, with phone numbers where available.
- **Vendor and subcontractor checks:** confirm a license number, status, and expiration date before signing.
- **Insurance and compliance monitoring:** schedule weekly runs to track licenses nearing expiration.

## How to use

1. In Apify Console, select one or more **registries**.
2. Optionally enter a **keyword** (e.g. `Roofing` or a business name), **city**, or **ZIP code**.
3. Click **Start** and export results as CSV, Excel, or JSON.
4. Or call the Apify API:

```bash
curl -X POST "https://api.apify.com/v2/acts/bluongov~ny-il-contractor-licenses/run-sync-get-dataset-items?token=YOUR_APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"sources": ["ny_contractors", "chicago_licenses"], "searchQuery": "Plumbing", "maxResultsPerSource": 100}'
```

## Input example

```json
{
  "sources": ["ny_contractors", "nyc_businesses", "chicago_licenses"],
  "searchQuery": "Plumbing",
  "onlyActive": true,
  "maxResultsPerSource": 50
}
```

`searchQuery` is full-text; `city` and `zipCode` filter the business address. `onlyActive` (default `true`) keeps active licenses only; for Chicago the expiration date must also be today or later. `maxResultsPerSource` defaults to 50 (max 5,000). `appToken` is an optional, secret Socrata app token for heavy use.

## Output example

```json
[
  {
    "source": "ny_contractors",
    "registryState": "NY",
    "state": "NY",
    "licenseNumber": "25-65LAQ-CR",
    "businessName": "1215 Corp.",
    "dbaName": "KCM Plumbing & Heating",
    "category": "Corporation",
    "status": "Active",
    "statusCode": "Active",
    "phone": "7185560600",
    "address": "198 Pulaski Ave",
    "city": "Staten Island",
    "zipCode": "10303",
    "issuedDate": "2025-05-14T00:00:00.000",
    "expirationDate": "2027-05-14T00:00:00.000",
    "officers": null,
    "mwbeOwned": "No"
  },
  {
    "source": "chicago_licenses",
    "registryState": "IL",
    "state": "IL",
    "licenseNumber": "15196",
    "businessName": "SOUTH SHORE PLUMBING & HEATING SUPPLY COMPANY",
    "dbaName": "SOUTH SHORE PLMBNG & HTNG SUPP",
    "category": "Limited Business License",
    "status": "Active",
    "statusCode": "AAI",
    "phone": null,
    "address": "7256 S EXCHANGE AVE 1ST",
    "city": "CHICAGO",
    "zipCode": "60649",
    "issuedDate": "2026-10-16T00:00:00.000",
    "expirationDate": "2028-12-15T00:00:00.000",
    "officers": null,
    "mwbeOwned": null
  }
]
```

## Pricing

Pay per event: **$0.002 per license record** (`license-record`), i.e. **$2 per 1,000 records**.

- 3 registries × 50 results = up to 150 records: at most **$0.30**.
- 2 registries × 1,000 results = up to 2,000 records: at most **$4.00**.
- A search with no matches returns 0 records and costs **$0**.

Records are deduplicated by license number per registry, so a run does not charge twice for one license. If you set a maximum charge limit for the run, the Actor stops fetching once the budget is reached.

## Limitations

- Coverage is limited to these five registries. It is not a complete list of all NY or IL contractors; many trades are licensed by other agencies or municipalities.
- Field coverage differs by registry: Chicago has no phone numbers; officers and the MWBE flag come from the NYS contractor registry.
- Data is only as current as each publisher's last update.
- Full-text search matches any text field, so `Plumbing` can match a name, DBA, category, or address.
- For legally binding verification, confirm on the issuing agency's official site.

## Integrations

- **Apify API** and JavaScript/Python clients, plus schedules.
- **Clay**, **n8n**, **Make**, and **Zapier** via their Apify integrations or HTTP modules.
- **Apify MCP server**: AI agents can query licenses as a tool; dataset and output schemas describe every field.

## FAQ

**Do I need an API key?**
No. The registries are public Socrata open-data APIs. An optional Socrata app token (`appToken`) helps with heavy or frequent use.

**What does `statusCode` mean?**
The raw registry value; for Chicago, `AAI` means the license was issued. Use `status` for a readable value.

**Why is `state` different from `registryState`?**
`registryState` is the jurisdiction that issued the license; `state` is the business address. Some NY mold licensees are based in other states.

**Can I get more than 5,000 records per registry?**
Not in one run. Split the work by city, ZIP code, or keyword.

## Legal / data source

All data comes from public official open-data portals: data.ny.gov (NYS Department of Labor), NYC Open Data (DCWP), and the City of Chicago Data Portal. You are responsible for using the results lawfully, including telemarketing, anti-spam, and privacy rules. Officer names may be personal data; GDPR and similar laws may apply to how you store and process them. This Actor is not affiliated with any of these agencies.
