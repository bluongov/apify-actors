import json, os, sys, urllib.request
token = os.environ["TOKEN"]
base = "/home/bluongo/wsl_code/personal/apify-actors"
actors = {
  "LL1cWXNodbbwc85RN": dict(
    folder="eu-uk-company-vat-enricher",
    categories=["LEAD_GENERATION", "BUSINESS", "DEVELOPER_TOOLS"],
    seoTitle="EU VAT Validator (VIES) & UK Companies House API",
    seoDescription="Bulk-validate EU VAT numbers via official VIES and enrich UK companies from Companies House: status, SIC, address, directors. Pay per result.",
  ),
  "oMIbROnMzSF81Oawz": dict(
    folder="us-ny-il-contractor-business-licenses",
    categories=["LEAD_GENERATION", "BUSINESS", "REAL_ESTATE"],
    seoTitle="NY & Chicago Contractor and Business License Data",
    seoDescription="Export active contractor and business licenses from official New York State, NYC and Chicago registries with phones, addresses and expiry dates.",
  ),
  "RiCq0ynYkICTWXuWz": dict(
    folder="saas-pricing-extractor",
    categories=["DEVELOPER_TOOLS", "MARKETING", "AI"],
    seoTitle="SaaS Pricing Page Scraper: Plans, Tiers & Prices",
    seoDescription="Turn any list of SaaS domains into structured pricing data: plan names, prices, per-seat billing, free tier, trial and enterprise flags.",
  ),
}
mode = sys.argv[1]
for aid, meta in actors.items():
    body = {k: meta[k] for k in ("categories", "seoTitle", "seoDescription")}
    if mode == "pricing":
        ppe = json.load(open(f"{base}/{meta['folder']}/.actor/pay_per_event.json"))
        body = {"pricingInfos": [{"pricingModel": "PAY_PER_EVENT", "pricingPerEvent": {"actorChargeEvents": ppe}}]}
    req = urllib.request.Request(f"https://api.apify.com/v2/acts/{aid}", data=json.dumps(body).encode(), method="PUT",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            d = json.load(r)["data"]
            print(aid, "OK", d.get("categories"), d.get("seoTitle"), json.dumps(d.get("pricingInfos"))[:200])
    except urllib.error.HTTPError as e:
        print(aid, "ERR", e.code, e.read().decode()[:400])
