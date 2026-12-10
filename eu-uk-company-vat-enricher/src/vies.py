import asyncio
import re
import httpx

VIES_URL = "https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number"

TRANSIENT_VIES_ERRORS = {
    "MS_UNAVAILABLE",
    "MS_MAX_CONCURRENT_REQ",
    "GLOBAL_MAX_CONCURRENT_REQ",
    "TIMEOUT",
    "SERVICE_UNAVAILABLE",
    "SERVER_BUSY",
}

# VIES allows only a few parallel requests per member state.
_country_semaphores: dict[str, asyncio.Semaphore] = {}


def _country_sem(country_code: str) -> asyncio.Semaphore:
    sem = _country_semaphores.get(country_code)
    if sem is None:
        sem = asyncio.Semaphore(2)
        _country_semaphores[country_code] = sem
    return sem


def parse_vat_number(raw: str) -> tuple[str, str] | None:
    """Split a raw VAT string like 'ES-A28015865' into ('ES', 'A28015865')."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", raw or "").upper()
    if len(cleaned) < 4:
        return None
    country_code = cleaned[:2]
    vat_number = cleaned[2:]
    if not country_code.isalpha():
        return None
    if country_code == "GR":  # VIES uses EL for Greece
        country_code = "EL"
    return country_code, vat_number


def _row(raw_vat, country_code=None, vat_number=None, is_valid=None, name=None, address=None, request_date=None, error=None) -> dict:
    return {
        "source": "eu_vies",
        "query": raw_vat,
        "countryCode": country_code,
        "vatNumber": vat_number,
        "isValid": is_valid,
        "companyName": name,
        "registeredAddress": address,
        "requestDate": request_date,
        "error": error,
    }


def _clean(val) -> str | None:
    s = re.sub(r"\s+", " ", (val or "")).strip()
    return None if s in ("", "---") else s


async def check_eu_vat(client: httpx.AsyncClient, raw_vat: str, retries: int = 3) -> dict:
    """Validate an EU VAT number via the official European Commission VIES REST API.

    Never raises. `error` is None only when VIES gave a definitive valid/invalid answer.
    """
    parsed = parse_vat_number(raw_vat)
    if not parsed:
        return _row(raw_vat, error="Invalid VAT format. Expected 2-letter country prefix + number (e.g. ESA28015865).")

    country_code, vat_number = parsed
    if country_code == "GB":
        return _row(
            raw_vat, country_code, vat_number,
            error="GB VAT numbers are not in VIES since Brexit. Use XI prefix for Northern Ireland, or the UK company lookup.",
        )

    payload = {"countryCode": country_code, "vatNumber": vat_number}
    last_err = None
    for attempt in range(retries + 1):
        try:
            async with _country_sem(country_code):
                resp = await client.post(VIES_URL, json=payload, timeout=20.0)
            if resp.status_code == 200:
                data = resp.json()
                wrappers = data.get("errorWrappers") or []
                if data.get("actionSucceed") is False or wrappers:
                    code = (wrappers[0].get("error") if wrappers and isinstance(wrappers[0], dict) else None) or "VIES_ERROR"
                    last_err = f"VIES error: {code}"
                    if code not in TRANSIENT_VIES_ERRORS:
                        return _row(raw_vat, country_code, vat_number, error=last_err)
                elif "valid" in data:
                    return _row(
                        raw_vat,
                        data.get("countryCode", country_code),
                        data.get("vatNumber", vat_number),
                        bool(data["valid"]),
                        _clean(data.get("name")),
                        _clean(data.get("address")),
                        data.get("requestDate"),
                        None,
                    )
                else:
                    last_err = "Unexpected VIES response."
            else:
                last_err = f"VIES HTTP {resp.status_code}"
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"

        if attempt < retries:
            await asyncio.sleep(1.5 * (attempt + 1))

    return _row(raw_vat, country_code, vat_number, error=last_err)
