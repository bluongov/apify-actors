import httpx
import pytest

from src.extractor import extract_domain_pricing, normalize_input_url, parse_pricing_html


def test_normalize_input_url():
    assert normalize_input_url("linear.app") == ("linear.app", "https://linear.app", False)
    assert normalize_input_url("https://www.supabase.com/pricing") == (
        "supabase.com",
        "https://www.supabase.com/pricing",
        True,
    )


def test_parse_pricing_html():
    html = """
    <html><head><title>Pricing — Acme</title></head><body>
      <h1>Simple pricing</h1>
      <div><h2>Free</h2><p>$0 / month forever free</p></div>
      <div><h2>Pro</h2><p>$29 / user / month billed annually (save 20%)</p><p>14-day free trial</p></div>
      <div><h2>Enterprise</h2><p>Custom pricing — Contact sales</p></div>
    </body></html>
    """
    row = parse_pricing_html(html, "acme.io", "acme.io", "https://acme.io/pricing", "path_probe:/pricing", 200)
    assert row["error"] is None
    assert row["detectedTierNames"] == ["Free", "Pro", "Enterprise"]
    assert row["lowestPrice"] == 29.0
    assert row["hasFreeTier"] is True
    assert row["hasFreeTrial"] is True
    assert row["hasEnterpriseTier"] is True
    assert row["hasAnnualDiscount"] is True
    assert "per-seat" in row["billingModels"]


@pytest.mark.asyncio
async def test_live_saas_pricing_pages():
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"}
    async with httpx.AsyncClient(headers=headers, follow_redirects=True) as client:
        supa = await extract_domain_pricing(client, "supabase.com")
        assert supa["error"] is None
        assert supa["priceExtractionSource"] == "tier_cards"
        assert supa["lowestPrice"] == 25.0
        assert supa["highestPrice"] == 599.0
        assert supa["detectedTierNames"] == ["Free", "Pro", "Team", "Enterprise"]

        lin = await extract_domain_pricing(client, "linear.app")
        assert lin["error"] is None
        assert lin["priceExtractionSource"] == "tier_cards"
        assert lin["lowestPrice"] == 10.0
        assert lin["tiers"][1]["interval"] in ("per-seat/month", "per-seat")
        assert lin["highestPrice"] == 16.0
        assert lin["detectedTierNames"] == ["Free", "Basic", "Business", "Enterprise"]
