# AGENTS.md — ~/wsl_code/personal/apify-actors

Collection of 3 monetizable Apify Store Actors built for low-maintenance B2B data enrichment and registry lookups (all Python 3.12, pure HTTP, Pay-Per-Event, full input/output/dataset schemas for Apify Store Quality Score & MCP).

## Actors (deployed under `bluongov`)
1. `eu-uk-company-vat-enricher/` (`LL1cWXNodbbwc85RN` → `https://console.apify.com/actors/LL1cWXNodbbwc85RN`) — EU VIES VAT validator + UK Companies House enricher. PPE: `$0.003` (`company-enriched`).
2. `us-ny-il-contractor-business-licenses/` (`ny-il-contractor-licenses` / `oMIbROnMzSF81Oawz` → `https://console.apify.com/actors/oMIbROnMzSF81Oawz`) — 5 official NY State, NYC DCWP, and Chicago (IL) Socrata license registries. PPE: `$0.002` (`license-record`).
3. `saas-pricing-extractor/` (`RiCq0ynYkICTWXuWz` → `https://console.apify.com/actors/RiCq0ynYkICTWXuWz`) — Domain-in → SaaS pricing URL, tier cards, price range, currencies, free tier/trial/enterprise flags, and billing models out. PPE: `$0.005` (`domain-priced`).

## Logos
- 512×512 PNGs in `logos/` (and copied to Windows `Downloads/apify-logos/`).

## Commands (inside any Actor folder)
- Run unit + live tests: `.venv/bin/pytest -v`
- Run Actor locally (default QA input): `rm -rf storage && .venv/bin/python -m src`
- Publish to Apify Store (after `apify login`): `apify push`

## Store metadata & pricing
- `TOKEN=$(npx apify-cli auth token | tail -n1) python3 tools/set_store_metadata.py seo` sets categories + SEO title/description (done 2026-12-10).
- `... python3 tools/set_store_metadata.py pricing` pushes PPE prices from each `.actor/pay_per_event.json` (Apify ignores that file at runtime). Requires payout billing info set in Console first.
- Logos are uploaded manually in Console (API cannot set pictureUrl).
