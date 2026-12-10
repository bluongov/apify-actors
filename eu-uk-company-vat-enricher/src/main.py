import asyncio
import httpx
from apify import Actor

from .companies_house import enrich_uk_company
from .vies import check_eu_vat

EVENT = "company-enriched"
SAMPLE_INPUT = {"euVatNumbers": ["EL094014201"], "ukCompanyQueries": ["09446231"]}


def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(value if value is not None else default), hi))
    except (TypeError, ValueError):
        return default


def _str_list(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(v).strip() for v in value if v is not None and str(v).strip()]


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        if "euVatNumbers" not in actor_input and "ukCompanyQueries" not in actor_input:
            Actor.log.info("No input provided - running a small sample (1 EU VAT + 1 UK company).")
            actor_input = {**SAMPLE_INPUT, **actor_input}

        eu_vats = _str_list(actor_input.get("euVatNumbers"))
        uk_queries = _str_list(actor_input.get("ukCompanyQueries"))
        include_officers = actor_input.get("includeOfficers")
        include_officers = True if include_officers is None else bool(include_officers)
        max_officers = _int(actor_input.get("maxOfficersPerCompany"), 10, 1, 50)
        api_key = (actor_input.get("companiesHouseApiKey") or "").strip() or None
        concurrency = _int(actor_input.get("concurrency"), 3, 1, 10)

        if not eu_vats and not uk_queries:
            Actor.log.warning("Both euVatNumbers and ukCompanyQueries are empty - nothing to do.")
            return

        # Be gentle with public GOV.UK pages when no API key is supplied.
        uk_concurrency = concurrency if api_key else min(concurrency, 3)
        vat_sem = asyncio.Semaphore(concurrency)
        uk_sem = asyncio.Semaphore(uk_concurrency)
        budget_reached = asyncio.Event()
        charging = Actor.get_charging_manager()
        stats = {"charged": 0, "errors": 0, "skipped_budget": 0}

        async def emit(row: dict) -> None:
            if row.get("error"):
                stats["errors"] += 1
                await Actor.push_data(row)
                return
            result = await Actor.push_data(row, charged_event_name=EVENT)
            stats["charged"] += 1
            if result.event_charge_limit_reached:
                budget_reached.set()

        headers = {"User-Agent": "Mozilla/5.0 (compatible; EU-UK-Company-Enricher/1.1; +https://apify.com)"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:

            async def run_vat(vat: str) -> None:
                async with vat_sem:
                    if budget_reached.is_set() or charging.is_event_charge_limit_reached(EVENT):
                        stats["skipped_budget"] += 1
                        return
                    await emit(await check_eu_vat(client, vat))

            async def run_uk(query: str) -> None:
                async with uk_sem:
                    if budget_reached.is_set() or charging.is_event_charge_limit_reached(EVENT):
                        stats["skipped_budget"] += 1
                        return
                    row = await enrich_uk_company(
                        client,
                        query,
                        include_officers=include_officers,
                        max_officers=max_officers,
                        api_key=api_key,
                        log=Actor.log,
                    )
                    await emit(row)

            results = await asyncio.gather(
                *([run_vat(v) for v in eu_vats] + [run_uk(q) for q in uk_queries]),
                return_exceptions=True,
            )
            for res in results:
                if isinstance(res, Exception):
                    Actor.log.exception(f"Unexpected item failure: {res!r}")

        if stats["skipped_budget"]:
            Actor.log.warning(
                f"Maximum charge limit reached - {stats['skipped_budget']} inputs were not processed. "
                "Increase the run's max charge to process everything."
            )
        Actor.log.info(
            f"Done. Successful records: {stats['charged']}, rows with errors (not charged): {stats['errors']}."
        )
