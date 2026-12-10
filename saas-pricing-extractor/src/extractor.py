import asyncio
import json
import re
from urllib.parse import urljoin, urlparse
import httpx
from bs4 import BeautifulSoup

PRICING_PATHS = ["/pricing", "/plans", "/prices", "/packages"]

CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
}

PRICE_RE = re.compile(
    r"(?P<sym>[$€£])\s*(?P<amount>\d{1,5}(?:,\d{3})*(?:\.\d{1,2})?)"
    r"(?:\s*(?:/|per\s+)?(?P<unit>mo(?:nth)?|yr|year|annual(?:ly)?|seat|user|member|org|workspace|week|day|project|1k|1,?000|million|m))?",
    re.IGNORECASE,
)

KNOWN_TIER_NAMES = [
    "Free",
    "Hobby",
    "Starter",
    "Basic",
    "Lite",
    "Personal",
    "Individual",
    "Standard",
    "Core",
    "Essential",
    "Essentials",
    "Plus",
    "Pro",
    "Professional",
    "Growth",
    "Startup",
    "Team",
    "Teams",
    "Business",
    "Scale",
    "Advanced",
    "Premium",
    "Organization",
    "Company",
    "Enterprise",
    "Custom",
]
KNOWN_TIER_LOOKUP = {t.lower(): t for t in KNOWN_TIER_NAMES}


def normalize_input_url(raw: str) -> tuple[str, str, bool]:
    """Return (domain, url, is_direct_pricing_url)."""
    text = (raw or "").strip()
    if not text:
        return "", "", False
    if not re.match(r"^https?://", text, re.IGNORECASE):
        text = f"https://{text}"
    parsed = urlparse(text)
    domain = (parsed.netloc or "").lower().removeprefix("www.")
    path = (parsed.path or "").lower()
    is_pricing = any(tok in path for tok in ("pricing", "plans", "prices", "billing", "packages"))
    return domain, text, is_pricing


def _extract_visible_text(soup: BeautifulSoup) -> str:
    clone = BeautifulSoup(str(soup), "lxml")
    for tag in clone(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    return " ".join(clone.get_text(" ", strip=True).split())


def _extract_json_ld_prices(soup: BeautifulSoup) -> list[dict]:
    found: list[dict] = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or "")
        except Exception:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for obj in items:
            if not isinstance(obj, dict):
                continue
            offers = obj.get("offers")
            if isinstance(offers, dict):
                offers = [offers]
            if not isinstance(offers, list):
                continue
            for offer in offers:
                if not isinstance(offer, dict):
                    continue
                price_raw = offer.get("price") or offer.get("lowPrice")
                if price_raw is None:
                    continue
                try:
                    amount = float(str(price_raw).replace(",", ""))
                except ValueError:
                    continue
                currency = str(offer.get("priceCurrency") or "USD").upper()
                found.append(
                    {
                        "amount": amount,
                        "currency": currency,
                        "interval": None,
                        "raw": f"{currency} {amount:g}",
                        "source": "json_ld",
                    }
                )
    return found


def _clean_heading_tier(text: str) -> str | None:
    txt = " ".join((text or "").split())
    if not txt or len(txt) > 35:
        return None
    cleaned = re.sub(
        r"\b(most\s+popular|popular|recommended|best\s+value|new)\b", "", txt, flags=re.I
    ).strip(" -:|•")
    return KNOWN_TIER_LOOKUP.get(cleaned.lower())


USAGE_AFTER_RE = re.compile(
    r"^.{0,30}?\b(credits?|events?|overage|requests?|gb|tb|mb|per\s+1|/\s*1k|1,000|million|additional|extra|each|add-?on|usage|compute|hours?|minutes?|emails?|contacts?|sessions?|recordings?|api\s+calls?|rows?|tokens?)\b",
    re.IGNORECASE,
)
USAGE_BEFORE_RE = re.compile(
    r"\b(additional|extra|includes?|included|credits?|add-?ons?|overage|then|plus|over)\s*(?:\w+\s*){0,3}$",
    re.IGNORECASE,
)
SEAT_RE = re.compile(r"^\s*(?:/|per|a|each)?\s*(?:active\s+)?(?:user|seat|member|editor|agent|person)s?\b", re.IGNORECASE)
MONTH_RE = re.compile(r"(/\s*mo(?:nth)?\b|\bper\s+month\b|\ba\s+month\b|\bmonthly\b|\bmo\b)", re.IGNORECASE)
YEAR_RE = re.compile(r"(/\s*(?:yr|year)\b|\bper\s+year\b|\bannually\b|\byearly\b|\ba\s+year\b)", re.IGNORECASE)


def _is_usage_price(text: str, match: re.Match) -> bool:
    after = text[match.end(): match.end() + 40]
    before = text[max(0, match.start() - 30): match.start()]
    unit = (match.group("unit") or "").lower()
    if unit in ("1k", "1000", "1,000", "million", "m"):
        return True
    return bool(USAGE_AFTER_RE.search(after) or USAGE_BEFORE_RE.search(before))


def _parse_single_price(match: re.Match, text: str | None = None) -> dict | None:
    sym = match.group("sym")
    currency = CURRENCY_SYMBOLS.get(sym, "USD")
    try:
        amount = float(match.group("amount").replace(",", ""))
    except ValueError:
        return None
    after = (text[match.end(): match.end() + 40] if text else "")
    if after[:1] in ("k", "K") and not after[1:2].isalpha():
        amount *= 1000
        after = after[1:]
    if amount > 500000:
        return None
    unit_raw = (match.group("unit") or "").lower()
    scope = f"{unit_raw} {after}"
    per_seat = unit_raw in ("seat", "user", "member") or bool(SEAT_RE.search(after))
    if unit_raw.startswith("mo") or MONTH_RE.search(scope):
        period = "month"
    elif unit_raw in ("yr", "year", "annual", "annually") or YEAR_RE.search(scope):
        period = "year"
    else:
        period = None
    if unit_raw in ("1k", "1000", "1,000", "million", "m"):
        interval = "usage"
    elif per_seat and period:
        interval = f"per-seat/{period}"
    elif per_seat:
        interval = "per-seat"
    else:
        interval = period
    return {
        "amount": amount,
        "currency": currency,
        "interval": interval,
        "raw": match.group(0).strip(),
    }


def _extract_tiers_from_cards(soup: BeautifulSoup) -> list[dict]:
    """Locate tier headings and extract the headline price from each tier's own card container."""
    tiers_by_name: dict[str, dict] = {}
    order: list[str] = []

    for tag in soup.find_all(["h1", "h2", "h3", "h4", "th"]):
        if tag.find_parent(["footer", "nav"]):
            continue
        tier_name = _clean_heading_tier(tag.get_text(" ", strip=True))
        if not tier_name:
            continue

        found_price: dict | None = None
        is_custom = False
        cur = tag
        for _ in range(4):
            parent = cur.parent
            if parent is None or getattr(parent, "name", None) in ("body", "main", "html", "[document]"):
                break
            # Stop if this ancestor spans multiple distinct tier headings (grid container)
            sibling_tiers = {
                _clean_heading_tier(h.get_text(" ", strip=True))
                for h in parent.find_all(["h1", "h2", "h3", "h4", "th"])
            }
            sibling_tiers.discard(None)
            if len(sibling_tiers) > 1:
                break

            cur = parent
            txt = " ".join(cur.get_text(" ", strip=True).split())
            if len(txt) > 1500:
                break

            for m in PRICE_RE.finditer(txt):
                if _is_usage_price(txt, m):
                    continue
                parsed = _parse_single_price(m, txt)
                if parsed is not None:
                    found_price = parsed
                    break
            if found_price is not None:
                break
            if re.search(r"\b(custom|contact\s+(?:sales|us)|talk\s+to\s+sales|request\s+a?\s*demo)\b", txt, re.I):
                is_custom = True
                break

        entry = {
            "name": tier_name,
            "price": found_price["amount"] if found_price else None,
            "currency": found_price["currency"] if found_price else None,
            "interval": found_price["interval"] if found_price else None,
            "rawPrice": found_price["raw"] if found_price else ("Custom" if is_custom else None),
            "isCustom": is_custom and found_price is None,
        }

        if tier_name not in tiers_by_name:
            tiers_by_name[tier_name] = entry
            order.append(tier_name)
        else:
            existing = tiers_by_name[tier_name]
            # Upgrade existing entry if we found a concrete price or custom label where previously missing
            if existing["price"] is None and entry["price"] is not None:
                tiers_by_name[tier_name] = entry
            elif not existing["isCustom"] and existing["price"] is None and entry["isCustom"]:
                tiers_by_name[tier_name] = entry

    ordered = [tiers_by_name[name] for name in order[:10]]
    priced_or_custom = [t for t in ordered if t["price"] is not None or t["isCustom"]]
    return priced_or_custom if priced_or_custom else ordered


def parse_pricing_html(
    html: str,
    raw_input: str,
    domain: str,
    pricing_url: str,
    discovery_method: str,
    http_status: int,
    include_snippet: bool = False,
) -> dict:
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    visible_text = _extract_visible_text(soup)
    lower_text = visible_text.lower()

    prices: list[dict] = []
    seen_keys: set[tuple] = set()

    for item in _extract_json_ld_prices(soup):
        key = (item["currency"], item["amount"], item["interval"])
        if key not in seen_keys:
            seen_keys.add(key)
            prices.append(item)

    for m in PRICE_RE.finditer(visible_text):
        parsed_price = _parse_single_price(m, visible_text)
        if not parsed_price:
            continue
        key = (parsed_price["currency"], parsed_price["amount"], parsed_price["interval"])
        if key not in seen_keys:
            seen_keys.add(key)
            prices.append({**parsed_price, "source": "html_text", "isUsage": _is_usage_price(visible_text, m)})
        if len(prices) >= 25:
            break

    tier_cards = _extract_tiers_from_cards(soup)
    tier_names = [t["name"] for t in tier_cards]

    card_positive_prices = sorted({t["price"] for t in tier_cards if t["price"] is not None and t["price"] > 0})
    page_positive_prices = sorted({p["amount"] for p in prices if p["amount"] > 0 and not p.get("isUsage")})
    page_plan_prices = [a for a in page_positive_prices if a >= 1.0] or page_positive_prices

    if card_positive_prices:
        lowest_price = card_positive_prices[0]
        highest_price = card_positive_prices[-1]
        price_source = "tier_cards"
    elif page_plan_prices:
        lowest_price = page_plan_prices[0]
        highest_price = page_plan_prices[-1]
        price_source = "page_heuristic"
    else:
        lowest_price = None
        highest_price = None
        price_source = None

    currencies = sorted(
        {p["currency"] for p in prices}
        | {t["currency"] for t in tier_cards if t.get("currency")}
    )

    has_free_tier = bool(
        re.search(r"\b(free\s+plan|free\s+forever|forever\s+free|start\s+for\s+free|free\s+tier)\b", lower_text)
        or any(t["price"] == 0 for t in tier_cards)
        or any(p["amount"] == 0 for p in prices)
        or "Free" in tier_names
        or "Hobby" in tier_names
    )
    has_free_trial = bool(
        re.search(r"\b(\d+-day\s+(?:free\s+)?trial|free\s+trial|try\s+(?:it\s+)?free|start\s+(?:your\s+)?free\s+trial)\b", lower_text)
    )
    has_enterprise = bool(
        re.search(r"\b(enterprise|contact\s+sales|talk\s+to\s+sales|custom\s+pricing|request\s+a?\s*demo)\b", lower_text)
        or "Enterprise" in tier_names
    )
    has_annual_discount = bool(
        re.search(r"\b(billed\s+annually|billed\s+yearly|annual\s+billing|save\s+\d+%|months?\s+free)\b", lower_text)
    )

    billing_models: list[str] = []
    if re.search(r"(?:\bper\s+(?:user|seat|member)|/\s*(?:user|seat|member))\b", lower_text):
        billing_models.append("per-seat")
    if re.search(r"\b(pay[- ]as[- ]you[- ]go|usage[- ]based|per\s+credit|per\s+1,?000|per\s+million|metered|compute\s+hours)\b", lower_text):
        billing_models.append("usage-based")
    if has_free_tier:
        billing_models.append("freemium")
    if has_enterprise:
        billing_models.append("custom-enterprise")
    if not billing_models and (card_positive_prices or page_plan_prices):
        billing_models.append("flat-rate")

    sym_map = {"USD": "$", "EUR": "€", "GBP": "£"}
    summary_items = []
    for t in tier_cards:
        if t["price"] is not None:
            sym = sym_map.get(t["currency"] or "USD", f"{t['currency']} ")
            unit_suffix = INTERVAL_SUFFIX.get(t["interval"] or "", f"/{t['interval']}" if t["interval"] else "")
            summary_items.append(f"{t['name']} ({sym}{t['price']:g}{unit_suffix})")
        elif t["isCustom"]:
            summary_items.append(f"{t['name']} (Custom)")
        else:
            summary_items.append(t["name"])

    if not summary_items and lowest_price is not None:
        sym = sym_map.get(currencies[0] if currencies else "USD", "$")
        summary_items.append(
            f"{sym}{lowest_price:g}" if lowest_price == highest_price else f"{sym}{lowest_price:g}–{sym}{highest_price:g}"
        )

    return {
        "input": raw_input,
        "domain": domain,
        "pricingUrl": pricing_url,
        "discoveryMethod": discovery_method,
        "httpStatus": http_status,
        "pageTitle": title,
        "currenciesDetected": currencies,
        "detectedTierNames": tier_names,
        "tiers": tier_cards,
        "tierSummary": " | ".join(summary_items) if summary_items else None,
        "lowestPrice": lowest_price,
        "highestPrice": highest_price,
        "priceExtractionSource": price_source,
        "hasFreeTier": has_free_tier,
        "hasFreeTrial": has_free_trial,
        "hasEnterpriseTier": has_enterprise,
        "hasAnnualDiscount": has_annual_discount,
        "billingModels": billing_models,
        "billingModelsJoined": ", ".join(billing_models) if billing_models else None,
        "pricesFound": prices,
        "evidenceSnippet": visible_text[:1200] if include_snippet else None,
        "error": None,
    }


INTERVAL_SUFFIX = {
    "": "",
    "month": "/mo",
    "year": "/yr",
    "per-seat": "/seat",
    "per-seat/month": "/seat/mo",
    "per-seat/year": "/seat/yr",
    "usage": " usage",
}

PRICING_PATH_RE = re.compile(r"(pricing|plans|prices|packages|billing|subscribe|subscription)", re.IGNORECASE)
BAD_LINK_RE = re.compile(r"(contact|sales|support|help|docs|blog|news|careers|legal|licens|partner|login|signin|signup)", re.IGNORECASE)


def _empty_row(raw_input: str, domain: str, error: str, pricing_url=None, method=None, status=None, title=None) -> dict:
    return {
        "input": raw_input,
        "domain": domain,
        "pricingUrl": pricing_url,
        "discoveryMethod": method,
        "httpStatus": status,
        "pageTitle": title,
        "currenciesDetected": [],
        "detectedTierNames": [],
        "tiers": [],
        "tierSummary": None,
        "lowestPrice": None,
        "highestPrice": None,
        "priceExtractionSource": None,
        "hasFreeTier": False,
        "hasFreeTrial": False,
        "hasEnterpriseTier": False,
        "hasAnnualDiscount": False,
        "billingModels": [],
        "billingModelsJoined": None,
        "pricesFound": [],
        "evidenceSnippet": None,
        "error": error,
    }


def _finalize(row: dict) -> dict:
    """Turn a parsed page without any pricing signal into a non-billable error row."""
    if row.get("error"):
        return row
    has_data = bool(row.get("tiers")) or bool(row.get("pricesFound"))
    if not has_data:
        return _empty_row(
            row["input"], row["domain"],
            "Pricing page found but no plans or prices could be extracted (the page may be rendered by JavaScript).",
            row.get("pricingUrl"), row.get("discoveryMethod"), row.get("httpStatus"), row.get("pageTitle"),
        )
    return row


def _find_pricing_link_in_html(html: str, base_url: str, domain: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    candidates: list[tuple[int, str]] = []
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full_url = urljoin(base_url, href)
        parsed = urlparse(full_url)
        host = (parsed.netloc or "").lower().removeprefix("www.")
        if host and host != domain and not host.endswith("." + domain):
            continue
        path = (parsed.path or "").lower().rstrip("/")
        if BAD_LINK_RE.search(path):
            continue
        text = " ".join(a.get_text(" ", strip=True).split()).lower()
        score = 0
        if path.endswith(("/pricing", "/plans", "/prices")):
            score += 10
        elif "pricing" in path or "plans" in path:
            score += 6
        if text in ("pricing", "plans", "plans & pricing", "prices", "plans and pricing"):
            score += 8
        elif "pricing" in text or "plans" in text:
            score += 3
        if score >= 6:
            candidates.append((score, full_url))
    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


async def _fetch(client: httpx.AsyncClient, url: str, timeout_seconds: int, retries: int = 1) -> httpx.Response | None:
    for attempt in range(retries + 1):
        try:
            resp = await client.get(url, timeout=timeout_seconds)
            if resp.status_code in (429, 502, 503, 504) and attempt < retries:
                await asyncio.sleep(2.0 * (attempt + 1))
                continue
            return resp
        except (httpx.TimeoutException, httpx.TransportError):
            if attempt < retries:
                await asyncio.sleep(1.5)
                continue
            return None
    return None


async def extract_domain_pricing(
    client: httpx.AsyncClient,
    raw_input: str,
    include_snippet: bool = False,
    timeout_seconds: int = 15,
) -> dict:
    """Never raises. `error` is None only when at least one plan or price was extracted."""
    domain, url, is_direct = normalize_input_url(raw_input)
    if not domain:
        return _empty_row(raw_input, "", "Invalid domain or URL.")

    base_origin = f"https://{domain}"
    last_status = None
    try:
        if is_direct:
            resp = await _fetch(client, url, timeout_seconds)
            if resp is not None and resp.status_code == 200:
                return _finalize(parse_pricing_html(
                    resp.text, raw_input, domain, str(resp.url), "direct_url", resp.status_code, include_snippet
                ))
            last_status = resp.status_code if resp is not None else None

        # 1. Probe common pricing paths; only accept if we did not get redirected off a pricing URL.
        for path in PRICING_PATHS:
            resp = await _fetch(client, f"{base_origin}{path}", timeout_seconds, retries=0)
            if resp is None:
                continue
            last_status = resp.status_code
            final_path = urlparse(str(resp.url)).path or "/"
            if resp.status_code == 200 and len(resp.text) > 500 and PRICING_PATH_RE.search(final_path):
                row = _finalize(parse_pricing_html(
                    resp.text, raw_input, domain, str(resp.url), f"path_probe:{path}", resp.status_code, include_snippet
                ))
                if not row.get("error"):
                    return row

        # 2. Fall back to homepage link discovery.
        home = await _fetch(client, base_origin, timeout_seconds)
        if home is not None:
            last_status = home.status_code
            if home.status_code == 200:
                discovered = _find_pricing_link_in_html(home.text, str(home.url), domain)
                if discovered:
                    p_resp = await _fetch(client, discovered, timeout_seconds)
                    if p_resp is not None and p_resp.status_code == 200:
                        return _finalize(parse_pricing_html(
                            p_resp.text, raw_input, domain, str(p_resp.url), "homepage_link", p_resp.status_code, include_snippet
                        ))

        return _empty_row(
            raw_input, domain,
            f"Could not locate a public pricing page for {domain} (site may block bots or render pricing with JavaScript).",
            status=last_status,
        )
    except Exception as exc:
        return _empty_row(raw_input, domain, f"{type(exc).__name__}: {exc}", status=last_status)
