import asyncio
import base64
import re
import httpx
from bs4 import BeautifulSoup

CH_WEB_BASE = "https://find-and-update.company-information.service.gov.uk"
CH_API_BASE = "https://api.company-information.service.gov.uk"
UK_NUMBER_RE = re.compile(r"^(?:[A-Z]{2}\d{6}|\d{8})$")


def normalize_uk_company_number(raw: str) -> str | None:
    cleaned = re.sub(r"\s+", "", (raw or "").upper())
    if cleaned.isdigit() and len(cleaned) < 8:
        cleaned = cleaned.zfill(8)
    if UK_NUMBER_RE.match(cleaned):
        return cleaned
    return None


def to_iso_date(value: str | None) -> str | None:
    """'18 February 2015' -> '2015-02-18'; ISO dates pass through."""
    if not value:
        return None
    import datetime as _dt
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            return _dt.datetime.strptime(value.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return value


def _title_status(value: str | None) -> str | None:
    if not value:
        return None
    return value.replace("-", " ").strip().capitalize()


def _clean_text(node) -> str | None:
    if not node:
        return None
    text = " ".join(node.get_text(" ", strip=True).split())
    return text or None


def parse_company_html(html: str, company_number: str) -> dict:
    soup = BeautifulSoup(html, "lxml")
    name = _clean_text(soup.select_one("h1.heading-xlarge")) or _clean_text(soup.select_one("h1"))
    status = _clean_text(soup.select_one("#company-status"))
    company_type = _clean_text(soup.select_one("#company-type-value")) or _clean_text(
        soup.select_one("#company-type")
    )
    incorporated_on = to_iso_date(_clean_text(soup.select_one("#company-creation-date")))

    registered_address = None
    for dt in soup.find_all("dt"):
        if "Registered office" in dt.get_text():
            registered_address = _clean_text(dt.find_next_sibling("dd"))
            break

    sic_codes = []
    for tag in soup.select("[id^='sic']"):
        tid = tag.get("id", "")
        if re.match(r"^sic\d+$", tid):
            txt = _clean_text(tag)
            if txt:
                sic_codes.append(txt)

    accounts_text = ""
    confirmation_text = ""
    for heading in soup.find_all(["h2", "h3"]):
        t = heading.get_text(strip=True)
        if t == "Accounts" and heading.parent:
            accounts_text = _clean_text(heading.parent) or ""
        elif t == "Confirmation statement" and heading.parent:
            confirmation_text = _clean_text(heading.parent) or ""

    return {
        "source": "uk_companies_house",
        "companyNumber": company_number,
        "companyName": name,
        "companyStatus": status,
        "companyType": company_type,
        "incorporatedOn": incorporated_on,
        "registeredAddress": registered_address,
        "sicCodes": sic_codes,
        "sicCodesJoined": " | ".join(sic_codes) if sic_codes else None,
        "accountsOverdue": "overdue" in accounts_text.lower(),
        "confirmationOverdue": "overdue" in confirmation_text.lower(),
        "accountsSummary": accounts_text or None,
        "confirmationSummary": confirmation_text or None,
        "profileUrl": f"{CH_WEB_BASE}/company/{company_number}",
    }


def parse_officers_html(html: str, max_officers: int = 10) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    officers = []
    for idx in range(1, 100):
        name_tag = soup.select_one(f"#officer-name-{idx}")
        if not name_tag:
            break
        status_tag = soup.select_one(f"#officer-status-tag-{idx}")
        status = _clean_text(status_tag) or ""
        if status.lower() != "active":
            continue
        role = _clean_text(soup.select_one(f"#officer-role-{idx}"))
        appointed = to_iso_date(_clean_text(soup.select_one(f"#officer-appointed-on-{idx}")))
        officers.append(
            {
                "name": _clean_text(name_tag),
                "role": role,
                "appointedOn": appointed,
                "status": status,
            }
        )
        if len(officers) >= max_officers:
            break
    return officers


# ---------------------------------------------------------------------------
# HTTP helpers (retry with backoff on timeouts, 429 and 5xx)
# ---------------------------------------------------------------------------

class UpstreamError(Exception):
    pass


async def _get(client: httpx.AsyncClient, url: str, retries: int = 3, **kwargs) -> httpx.Response:
    last_exc: Exception | None = None
    timeout = kwargs.pop("timeout", 20.0)
    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, timeout=timeout, **kwargs)
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After", "")
                delay = float(retry_after) if retry_after.isdigit() else 2.0 * (attempt + 1)
                last_exc = UpstreamError(f"HTTP {resp.status_code} from {url}")
                if attempt < retries:
                    await asyncio.sleep(min(delay, 30.0))
                    continue
                raise last_exc
            return resp
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < retries:
                await asyncio.sleep(2.0 * (attempt + 1))
                continue
    raise UpstreamError(f"{type(last_exc).__name__}: {last_exc}")


# ---------------------------------------------------------------------------
# Name matching
# ---------------------------------------------------------------------------

_SUFFIXES = {"ltd", "limited", "plc", "llp", "lp", "the", "co", "company", "uk"}


def normalize_company_name(name: str) -> str:
    text = (name or "").lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    tokens = [t for t in text.split() if t not in _SUFFIXES]
    return " ".join(tokens)


def pick_confident_match(query: str, candidates: list[dict]) -> dict | None:
    """Return the candidate whose normalized name equals the normalized query (prefer active)."""
    target = normalize_company_name(query)
    if not target:
        return None
    exact = [c for c in candidates if normalize_company_name(c.get("companyName") or "") == target]
    if not exact:
        return None
    active = [c for c in exact if "dissolved" not in (c.get("status") or "").lower()]
    return (active or exact)[0]


async def _search_web(client: httpx.AsyncClient, query: str) -> list[dict]:
    resp = await _get(client, f"{CH_WEB_BASE}/search/companies", params={"q": query})
    if resp.status_code != 200:
        raise UpstreamError(f"Companies House search returned HTTP {resp.status_code}")
    soup = BeautifulSoup(resp.text, "lxml")
    results = []
    for li in soup.select("ul#results li.type-company"):
        link = li.select_one("a[href*='/company/']")
        if not link:
            continue
        m = re.search(r"/company/([A-Z]{2}\d{6}|\d{8})", link.get("href", ""))
        if not m:
            continue
        meta = " ".join(li.get_text(" ", strip=True).split()).lower()
        results.append(
            {
                "companyNumber": m.group(1),
                "companyName": " ".join(link.get_text(" ", strip=True).split()),
                "status": "dissolved" if "dissolved" in meta else "active/other",
            }
        )
    return results[:20]


async def _search_api(client: httpx.AsyncClient, query: str, headers: dict) -> list[dict]:
    resp = await _get(
        client, f"{CH_API_BASE}/search/companies", params={"q": query, "items_per_page": 20}, headers=headers
    )
    if resp.status_code == 401:
        raise PermissionError("Companies House API key rejected (401).")
    if resp.status_code != 200:
        raise UpstreamError(f"Companies House API search returned HTTP {resp.status_code}")
    return [
        {
            "companyNumber": it.get("company_number"),
            "companyName": it.get("title"),
            "status": it.get("company_status"),
        }
        for it in (resp.json().get("items") or [])
        if it.get("company_number")
    ]


def _error_row(query: str, error: str, company_number: str | None = None, candidates: list[dict] | None = None) -> dict:
    return {
        "source": "uk_companies_house",
        "query": query,
        "matchMethod": None,
        "companyNumber": company_number,
        "companyName": None,
        "companyStatus": None,
        "activeOfficersCount": None,
        "activeOfficers": [],
        "activeOfficersNames": None,
        "candidates": (candidates or [])[:3],
        "error": error,
    }


# ---------------------------------------------------------------------------
# Company fetchers
# ---------------------------------------------------------------------------

async def _fetch_company_api(
    client: httpx.AsyncClient, company_number: str, headers: dict, include_officers: bool, max_officers: int
) -> dict | None:
    c_resp = await _get(client, f"{CH_API_BASE}/company/{company_number}", headers=headers)
    if c_resp.status_code == 401:
        raise PermissionError("Companies House API key rejected (401).")
    if c_resp.status_code == 404:
        return None
    if c_resp.status_code != 200:
        raise UpstreamError(f"Companies House API returned HTTP {c_resp.status_code}")
    data = c_resp.json()
    addr = data.get("registered_office_address") or {}
    parts = [addr.get(k) for k in ("address_line_1", "address_line_2", "locality", "region", "postal_code", "country")]
    sic_codes = data.get("sic_codes") or []

    active_officers: list[dict] = []
    if include_officers:
        o_resp = await _get(
            client, f"{CH_API_BASE}/company/{company_number}/officers", params={"items_per_page": 100}, headers=headers
        )
        if o_resp.status_code == 200:
            for item in o_resp.json().get("items") or []:
                if item.get("resigned_on"):
                    continue
                active_officers.append(
                    {"name": item.get("name"), "role": _title_status(item.get("officer_role")), "appointedOn": to_iso_date(item.get("appointed_on")), "status": "Active"}
                )
                if len(active_officers) >= max_officers:
                    break

    accounts = data.get("accounts") or {}
    conf = data.get("confirmation_statement") or {}
    return {
        "source": "uk_companies_house",
        "companyNumber": company_number,
        "companyName": data.get("company_name"),
        "companyStatus": _title_status(data.get("company_status")),
        "companyType": (data.get("type") or "").replace("-", " ").capitalize() or None,
        "incorporatedOn": data.get("date_of_creation"),
        "registeredAddress": ", ".join(p for p in parts if p) or None,
        "sicCodes": sic_codes,
        "sicCodesJoined": " | ".join(sic_codes) if sic_codes else None,
        "accountsOverdue": bool(accounts.get("overdue", False)),
        "confirmationOverdue": bool(conf.get("overdue", False)),
        "activeOfficers": active_officers,
        "profileUrl": f"{CH_WEB_BASE}/company/{company_number}",
    }


async def _fetch_company_web(
    client: httpx.AsyncClient, company_number: str, include_officers: bool, max_officers: int
) -> dict | None:
    resp = await _get(client, f"{CH_WEB_BASE}/company/{company_number}")
    if resp.status_code == 404:
        return None
    if resp.status_code != 200:
        raise UpstreamError(f"Companies House returned HTTP {resp.status_code}")
    record = parse_company_html(resp.text, company_number)
    active_officers: list[dict] = []
    if include_officers:
        o_resp = await _get(client, f"{CH_WEB_BASE}/company/{company_number}/officers")
        if o_resp.status_code == 200:
            active_officers = parse_officers_html(o_resp.text, max_officers=max_officers)
    record["activeOfficers"] = active_officers
    return record


async def enrich_uk_company(
    client: httpx.AsyncClient,
    query: str,
    include_officers: bool = True,
    max_officers: int = 10,
    api_key: str | None = None,
    log=None,
) -> dict:
    """Enrich a UK company by company number or exact name. Never raises.

    `error` is None only when a company was confidently identified and fetched.
    """
    headers = None
    if api_key:
        token = base64.b64encode(f"{api_key}:".encode("utf-8")).decode("ascii")
        headers = {"Authorization": f"Basic {token}"}

    try:
        company_number = normalize_uk_company_number(query)
        match_method = "company_number"
        candidates: list[dict] = []

        if not company_number:
            if headers:
                try:
                    candidates = await _search_api(client, query, headers)
                except PermissionError as exc:
                    if log:
                        log.warning(f"{exc} Falling back to public Companies House pages.")
                    headers = None
                    candidates = await _search_web(client, query)
            else:
                candidates = await _search_web(client, query)
            match = pick_confident_match(query, candidates)
            if not match:
                return _error_row(
                    query,
                    "No confident match for this name. Use the exact registered name or the 8-character company number (see candidates).",
                    candidates=candidates,
                )
            company_number = match["companyNumber"]
            match_method = "exact_name"

        record = None
        if headers:
            try:
                record = await _fetch_company_api(client, company_number, headers, include_officers, max_officers)
            except PermissionError as exc:
                if log:
                    log.warning(f"{exc} Falling back to public Companies House pages.")
                record = await _fetch_company_web(client, company_number, include_officers, max_officers)
        else:
            record = await _fetch_company_web(client, company_number, include_officers, max_officers)

        if record is None:
            return _error_row(query, f"Company number {company_number} not found on Companies House.", company_number)

        officers = record.get("activeOfficers") or []
        record.update(
            {
                "query": query,
                "matchMethod": match_method,
                "activeOfficersCount": len(officers),
                "activeOfficersNames": " | ".join(o["name"] for o in officers if o.get("name")) or None,
                "candidates": [],
                "error": None,
            }
        )
        return record
    except Exception as exc:
        return _error_row(query, f"Lookup failed after retries: {type(exc).__name__}: {exc}")
