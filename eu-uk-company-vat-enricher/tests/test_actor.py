import httpx
import pytest

from src.companies_house import (
    enrich_uk_company,
    normalize_company_name,
    normalize_uk_company_number,
    parse_company_html,
    parse_officers_html,
    pick_confident_match,
)
from src.vies import check_eu_vat, parse_vat_number

UA = {"User-Agent": "Mozilla/5.0 (compatible; EU-UK-Company-Enricher/1.1)"}


def test_parse_vat_number():
    assert parse_vat_number("ES-A28015865") == ("ES", "A28015865")
    assert parse_vat_number(" de 123456789 ") == ("DE", "123456789")
    assert parse_vat_number("GR094014201") == ("EL", "094014201")
    assert parse_vat_number("12345") is None
    assert parse_vat_number("") is None


def test_normalize_uk_company_number():
    assert normalize_uk_company_number("9446231") == "09446231"
    assert normalize_uk_company_number("sc123456") == "SC123456"
    assert normalize_uk_company_number("Monzo Bank") is None


def test_name_matching():
    assert normalize_company_name("Monzo Bank Ltd.") == normalize_company_name("MONZO BANK LIMITED")
    cands = [
        {"companyNumber": "1", "companyName": "CAPIWISE LTD", "status": "active"},
        {"companyNumber": "2", "companyName": "MONZO BANK LIMITED", "status": "dissolved"},
        {"companyNumber": "3", "companyName": "MONZO BANK LIMITED", "status": "active"},
    ]
    assert pick_confident_match("Monzo Bank", cands)["companyNumber"] == "3"
    assert pick_confident_match("Monzo", cands) is None


def test_parse_company_and_officers_html():
    html = """
    <html><body>
      <h1 class="heading-xlarge">TEST LTD</h1>
      <span id="company-status">Active</span>
      <span id="company-type-value">Private limited Company</span>
      <span id="company-creation-date">1 January 2020</span>
      <dt>Registered office address</dt><dd>10 Downing St, London</dd>
      <span id="sic0">62012 - Business software development</span>
      <div><h2>Accounts</h2><p>Overdue</p></div>
    </body></html>
    """
    parsed = parse_company_html(html, "01234567")
    assert parsed["companyName"] == "TEST LTD"
    assert parsed["accountsOverdue"] is True
    officers_html = """
      <span id="officer-name-1">DOE, Jane</span><span id="officer-status-tag-1">Active</span>
      <span id="officer-role-1">Director</span><span id="officer-appointed-on-1">1 January 2020</span>
      <span id="officer-name-2">OLD, Bob</span><span id="officer-status-tag-2">Resigned</span>
    """
    officers = parse_officers_html(officers_html, max_officers=10)
    assert [o["name"] for o in officers] == ["DOE, Jane"]


@pytest.mark.asyncio
async def test_live_vies():
    async with httpx.AsyncClient(headers=UA, follow_redirects=True) as client:
        ok = await check_eu_vat(client, "GR094014201")  # auto-mapped to EL
        assert ok["error"] is None and ok["isValid"] is True and ok["companyName"]

        gb = await check_eu_vat(client, "GB123456789")
        assert gb["error"] and gb["isValid"] is None

        bad = await check_eu_vat(client, "12")
        assert bad["error"]


@pytest.mark.asyncio
async def test_live_uk():
    async with httpx.AsyncClient(headers=UA, follow_redirects=True) as client:
        by_number = await enrich_uk_company(client, "09446231", include_officers=True, max_officers=3)
        assert by_number["error"] is None
        assert by_number["matchMethod"] == "company_number"
        assert "MONZO" in by_number["companyName"].upper()
        assert 1 <= by_number["activeOfficersCount"] <= 3

        by_name = await enrich_uk_company(client, "Monzo Bank Limited", include_officers=False)
        assert by_name["error"] is None and by_name["companyNumber"] == "09446231"

        vague = await enrich_uk_company(client, "Monzo", include_officers=False)
        assert vague["error"] and vague["candidates"]
