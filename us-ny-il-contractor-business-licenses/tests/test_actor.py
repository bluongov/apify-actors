import datetime as dt
import httpx
import pytest

from src.registries import fetch_source, normalize_record


def test_normalize_records():
    ny = normalize_record("ny_contractors", {"certificate_number": "26-123", "business_name": "ACME", "status": "Active", "phone": "2125551234", "state": "NY"})
    assert ny["registryState"] == "NY" and ny["state"] == "NY" and ny["phone"] == "2125551234"
    chi = normalize_record("chicago_licenses", {"license_number": "12345", "legal_name": "WINDY CITY HVAC INC", "license_status": "AAI", "state": "IL"})
    assert chi["status"] == "Active (issued)" and chi["statusCode"] == "AAI"


@pytest.mark.asyncio
async def test_live_registries():
    today = dt.date.today().isoformat()
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for src in ("ny_contractors", "nyc_businesses", "chicago_licenses", "ny_elevator", "ny_mold"):
            rows = await fetch_source(client, src, only_active=True, max_results=60)
            assert rows, f"Expected live rows from {src}"
            nums = [r["licenseNumber"] for r in rows]
            assert len(nums) == len(set(nums)), f"duplicates in {src}"
            if src == "chicago_licenses":
                assert all((r["expirationDate"] or "")[:10] >= today for r in rows)
        plumbing = await fetch_source(client, "nyc_businesses", search_query="plumbing", max_results=5)
        assert isinstance(plumbing, list)
