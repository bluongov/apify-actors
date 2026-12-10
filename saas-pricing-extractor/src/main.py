import asyncio
import httpx
from apify import Actor

from .extractor import extract_domain_pricing

EVENT = "domain-priced"
SAMPLE_DOMAINS = ["linear.app", "supabase.com"]


def _int(value, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(value if value is not None else default), hi))
    except (TypeError, ValueError):
        return default


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        if "domains" not in actor_input:
            Actor.log.info("No domains provided - running a small sample (linear.app, supabase.com).")
            raw_domains = SAMPLE_DOMAINS
        else:
            raw_domains = actor_input.get("domains") or []
        domains = list(dict.fromkeys(str(d).strip() for d in raw_domains if d is not None and str(d).strip()))
        if not domains:
            Actor.log.warning("The domains list is empty - nothing to do.")
            return

        include_snippet = bool(actor_input.get("includeEvidenceSnippet") or False)
        concurrency = _int(actor_input.get("concurrency"), 5, 1, 20)
        timeout_seconds = _int(actor_input.get("timeoutSeconds"), 15, 5, 60)

        sem = asyncio.Semaphore(concurrency)
        budget_reached = asyncio.Event()
        charging = Actor.get_charging_manager()
        stats = {"ok": 0, "errors": 0, "skipped_budget": 0}
        headers = {
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        }

        async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:

            async def process(item: str) -> None:
                async with sem:
                    if budget_reached.is_set() or charging.is_event_charge_limit_reached(EVENT):
                        stats["skipped_budget"] += 1
                        return
                    row = await extract_domain_pricing(
                        client, item, include_snippet=include_snippet, timeout_seconds=timeout_seconds
                    )
                    if row.get("error"):
                        stats["errors"] += 1
                        await Actor.push_data(row)
                        return
                    stats["ok"] += 1
                    result = await Actor.push_data(row, charged_event_name=EVENT)
                    if result.event_charge_limit_reached:
                        budget_reached.set()

            results = await asyncio.gather(*(process(d) for d in domains), return_exceptions=True)
            for res in results:
                if isinstance(res, Exception):
                    Actor.log.exception(f"Unexpected item failure: {res!r}")

        if stats["skipped_budget"]:
            Actor.log.warning(
                f"Maximum charge limit reached - {stats['skipped_budget']} domains were not processed."
            )
        Actor.log.info(f"Done. Extracted: {stats['ok']}, not extracted (not charged): {stats['errors']}.")
