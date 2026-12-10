import asyncio
import datetime as dt
from dataclasses import dataclass
import httpx


@dataclass(frozen=True)
class SourceConfig:
    key: str
    registry_state: str
    url: str
    active_where: str
    city_field: str
    zip_field: str
    license_field: str


SOURCES: dict[str, SourceConfig] = {
    "ny_contractors": SourceConfig(
        key="ny_contractors",
        registry_state="NY",
        url="https://data.ny.gov/resource/i4jv-zkey.json",
        active_where="upper(status) = 'ACTIVE'",
        city_field="city",
        zip_field="zip_code",
        license_field="certificate_number",
    ),
    "ny_elevator": SourceConfig(
        key="ny_elevator",
        registry_state="NY",
        url="https://data.ny.gov/resource/jrac-r9vc.json",
        active_where="upper(license_status) = 'ACTIVE'",
        city_field="city",
        zip_field="zip_code",
        license_field="license_number",
    ),
    "ny_mold": SourceConfig(
        key="ny_mold",
        registry_state="NY",
        url="https://data.ny.gov/resource/ikqx-ispy.json",
        active_where="upper(license_status) = 'ACTIVE'",
        city_field="city",
        zip_field="zip_code",
        license_field="license_number",
    ),
    "nyc_businesses": SourceConfig(
        key="nyc_businesses",
        registry_state="NY",
        url="https://data.cityofnewyork.us/resource/w7w3-xahh.json",
        active_where="upper(license_status) = 'ACTIVE'",
        city_field="address_city",
        zip_field="address_zip",
        license_field="license_nbr",
    ),
    # "Business Licenses - Current Active" (only currently active Chicago licenses)
    "chicago_licenses": SourceConfig(
        key="chicago_licenses",
        registry_state="IL",
        url="https://data.cityofchicago.org/resource/uupf-x98q.json",
        active_where="expiration_date >= '{today}'",
        city_field="city",
        zip_field="zip_code",
        license_field="license_number",
    ),
}

CHICAGO_STATUS = {
    "AAI": "Active (issued)",
    "AAC": "Cancelled",
    "REV": "Revoked",
    "REA": "Revocation appealed",
    "INQ": "Inquiry",
}


def _clean_str(val) -> str | None:
    if val is None:
        return None
    s = " ".join(str(val).split())
    return s or None


def _base(source_key: str, registry_state: str) -> dict:
    return {"source": source_key, "registryState": registry_state}


def normalize_record(source_key: str, raw: dict) -> dict:
    if source_key == "ny_contractors":
        addr = ", ".join(p for p in [raw.get("address"), raw.get("address_2")] if p)
        status = _clean_str(raw.get("status"))
        return {
            **_base(source_key, "NY"),
            "state": _clean_str(raw.get("state")),
            "licenseNumber": _clean_str(raw.get("certificate_number")),
            "businessName": _clean_str(raw.get("business_name")),
            "dbaName": _clean_str(raw.get("dba_name")),
            "category": _clean_str(raw.get("business_type")),
            "status": status,
            "statusCode": status,
            "phone": _clean_str(raw.get("phone")),
            "address": _clean_str(addr),
            "city": _clean_str(raw.get("city")),
            "zipCode": _clean_str(raw.get("zip_code")),
            "issuedDate": _clean_str(raw.get("issued_date")),
            "expirationDate": _clean_str(raw.get("expiration_date")),
            "officers": _clean_str(raw.get("business_officers")),
            "mwbeOwned": _clean_str(raw.get("business_is_mwbe_owned")),
        }

    if source_key in ("ny_elevator", "ny_mold"):
        addr = ", ".join(p for p in [raw.get("address"), raw.get("address_2")] if p)
        status = _clean_str(raw.get("license_status"))
        return {
            **_base(source_key, "NY"),
            "state": _clean_str(raw.get("state")),
            "licenseNumber": _clean_str(raw.get("license_number")),
            "businessName": _clean_str(raw.get("business_name")),
            "dbaName": _clean_str(raw.get("dba_name")),
            "category": _clean_str(raw.get("license_type")),
            "status": status,
            "statusCode": status,
            "phone": _clean_str(raw.get("phone")),
            "address": _clean_str(addr),
            "city": _clean_str(raw.get("city")),
            "zipCode": _clean_str(raw.get("zip_code")),
            "issuedDate": _clean_str(raw.get("issued_date")),
            "expirationDate": _clean_str(raw.get("expiration_date")),
            "officers": None,
            "mwbeOwned": None,
        }

    if source_key == "nyc_businesses":
        addr = " ".join(p for p in [raw.get("address_building"), raw.get("address_street_name")] if p)
        status = _clean_str(raw.get("license_status"))
        return {
            **_base(source_key, "NY"),
            "state": _clean_str(raw.get("address_state")),
            "licenseNumber": _clean_str(raw.get("license_nbr")),
            "businessName": _clean_str(raw.get("business_name")),
            "dbaName": _clean_str(raw.get("dba_trade_name")),
            "category": _clean_str(raw.get("business_category")),
            "status": status,
            "statusCode": status,
            "phone": _clean_str(raw.get("contact_phone")),
            "address": _clean_str(addr),
            "city": _clean_str(raw.get("address_city")),
            "zipCode": _clean_str(raw.get("address_zip")),
            "issuedDate": _clean_str(raw.get("license_creation_date")),
            "expirationDate": _clean_str(raw.get("lic_expir_dd")),
            "officers": None,
            "mwbeOwned": None,
        }

    # chicago_licenses
    code = _clean_str(raw.get("license_status"))
    return {
        **_base(source_key, "IL"),
        "state": _clean_str(raw.get("state")),
        "licenseNumber": _clean_str(raw.get("license_number") or raw.get("license_id")),
        "businessName": _clean_str(raw.get("legal_name")),
        "dbaName": _clean_str(raw.get("doing_business_as_name")),
        "category": _clean_str(raw.get("license_description")),
        "status": CHICAGO_STATUS.get((code or "").upper(), code),
        "statusCode": code,
        "phone": None,
        "address": _clean_str(raw.get("address")),
        "city": _clean_str(raw.get("city")),
        "zipCode": _clean_str(raw.get("zip_code")),
        "issuedDate": _clean_str(raw.get("date_issued")),
        "expirationDate": _clean_str(raw.get("expiration_date")),
        "officers": None,
        "mwbeOwned": None,
    }


def _escape_soql(val: str) -> str:
    return val.replace("'", "''").strip().upper()


async def _get_json(client: httpx.AsyncClient, url: str, params: dict, headers: dict, retries: int = 3):
    last = None
    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, params=params, headers=headers, timeout=30.0)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    return data
                last = f"unexpected response body: {str(data)[:200]}"
            elif resp.status_code == 429 or resp.status_code >= 500:
                last = f"HTTP {resp.status_code}"
                ra = resp.headers.get("Retry-After", "")
                if attempt < retries:
                    await asyncio.sleep(min(float(ra) if ra.isdigit() else 2.0 * (attempt + 1), 30.0))
                    continue
            else:
                # 4xx other than 429 is not retryable (e.g. bad query)
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        except (httpx.TimeoutException, httpx.TransportError, ValueError) as exc:
            last = f"{type(exc).__name__}: {exc}"
        if attempt < retries:
            await asyncio.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"Failed after retries: {last}")


async def fetch_source(
    client: httpx.AsyncClient,
    source_key: str,
    search_query: str | None = None,
    city: str | None = None,
    zip_code: str | None = None,
    only_active: bool = True,
    max_results: int = 50,
    app_token: str | None = None,
    log=None,
) -> list[dict]:
    """Fetch normalized, de-duplicated license rows. Never raises; logs a warning on failure."""
    cfg = SOURCES.get(source_key)
    if not cfg or max_results <= 0:
        return []

    where_clauses: list[str] = []
    if only_active or source_key == "chicago_licenses":
        where_clauses.append(cfg.active_where.format(today=dt.date.today().isoformat()))
    if city:
        where_clauses.append(f"upper({cfg.city_field}) = '{_escape_soql(city)}'")
    if zip_code:
        where_clauses.append(f"starts_with({cfg.zip_field}, '{_escape_soql(zip_code)[:5]}')")

    headers = {"X-App-Token": app_token} if app_token else {}
    results: list[dict] = []
    seen: set[str] = set()
    offset = 0
    page_size = min(1000, max_results)

    try:
        while len(results) < max_results:
            params: dict[str, str | int] = {"$limit": page_size, "$offset": offset, "$order": ":id"}
            if where_clauses:
                params["$where"] = " AND ".join(where_clauses)
            if search_query:
                params["$q"] = search_query.strip()

            rows = await _get_json(client, cfg.url, params, headers)
            if not rows:
                break
            for row in rows:
                rec = normalize_record(source_key, row)
                key = rec.get("licenseNumber") or f"row-{offset}-{len(seen)}"
                if key in seen:
                    continue
                seen.add(key)
                results.append(rec)
                if len(results) >= max_results:
                    break
            if len(rows) < page_size:
                break
            offset += len(rows)
    except Exception as exc:
        if log:
            log.warning(f"[{source_key}] stopped early ({len(results)} rows kept): {exc}")

    return results[:max_results]
