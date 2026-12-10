import asyncio
import httpx
from apify import Actor

from .registries import SOURCES, fetch_source

EVENT = "license-record"
DEFAULT_SOURCES = ["ny_contractors", "nyc_businesses", "chicago_licenses"]


def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(value if value is not None else default), hi))
    except (TypeError, ValueError):
        return default


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        selected = actor_input.get("sources") or DEFAULT_SOURCES
        valid_sources = [s for s in selected if s in SOURCES]
        if not valid_sources:
            Actor.log.warning(f"No valid registry sources selected. Choose from: {', '.join(SOURCES)}")
            return

        search_query = (actor_input.get("searchQuery") or "").strip() or None
        city = (actor_input.get("city") or "").strip() or None
        zip_code = (actor_input.get("zipCode") or "").strip() or None
        only_active = actor_input.get("onlyActive")
        only_active = True if only_active is None else bool(only_active)
        max_results = _int(actor_input.get("maxResultsPerSource"), 50, 1, 5000)
        app_token = (actor_input.get("appToken") or "").strip() or None

        # Never fetch more rows than the user's max charge allows.
        budget_cap = Actor.get_charging_manager().calculate_max_event_charge_count_within_limit(EVENT)
        if budget_cap is not None:
            if budget_cap <= 0:
                Actor.log.warning("Maximum charge limit is already reached - nothing fetched.")
                return
            max_results = min(max_results, budget_cap)

        headers = {"User-Agent": "Mozilla/5.0 (compatible; NY-IL-License-Lookup/1.1; +https://apify.com)"}
        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
            batches = await asyncio.gather(
                *[
                    fetch_source(
                        client,
                        src_key,
                        search_query=search_query,
                        city=city,
                        zip_code=zip_code,
                        only_active=only_active,
                        max_results=max_results,
                        app_token=app_token,
                        log=Actor.log,
                    )
                    for src_key in valid_sources
                ],
                return_exceptions=True,
            )

        all_rows: list[dict] = []
        for src_key, batch in zip(valid_sources, batches):
            if isinstance(batch, Exception):
                Actor.log.warning(f"[{src_key}] failed: {batch!r}")
                continue
            Actor.log.info(f"[{src_key}] {len(batch)} records")
            all_rows.extend(batch)

        if not all_rows:
            Actor.log.info("No records matched your filters (nothing charged).")
            return

        result = await Actor.push_data(all_rows, charged_event_name=EVENT)
        if result.event_charge_limit_reached:
            Actor.log.warning("Maximum charge limit reached - output was truncated to your budget.")
        Actor.log.info(f"Pushed {len(all_rows)} normalized license records.")
