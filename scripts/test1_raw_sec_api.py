"""
Test 1 — Raw SEC XBRL REST APIs (data.sec.gov), no third-party library.
Goal: verify these return clean JSON, measure payload size, and CONFIRM the
point-in-time `filed` field exists (critical for no-look-ahead backtesting).
"""
import json, time, urllib.request

UA = "Semantic PCA Research igor.arsenin@gmail.com"   # SEC requires a real UA
AAPL_CIK = "0000320193"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req) as r:
        raw = r.read()
    return raw, json.loads(raw)

out = {}

# --- 1a. companyconcept: one metric's full history ---
url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{AAPL_CIK}/us-gaap/Revenues.json"
raw, j = get(url); time.sleep(0.2)
units = j.get("units", {})
usd = units.get("USD", [])
out["companyconcept_Revenues"] = {
    "url": url,
    "bytes": len(raw),
    "n_datapoints": len(usd),
    "sample_record": usd[0] if usd else None,
    "has_filed_field": bool(usd and "filed" in usd[0]),
    "has_frame_field": bool(usd and "frame" in usd[0]),
}

# --- 1b. companyfacts: every tagged fact for the company ---
url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{AAPL_CIK}.json"
raw, j = get(url); time.sleep(0.2)
gaap = j.get("facts", {}).get("us-gaap", {})
out["companyfacts_full"] = {
    "url": url,
    "bytes": len(raw),
    "mb": round(len(raw)/1e6, 2),
    "n_us_gaap_concepts": len(gaap),
    "example_concepts": list(gaap.keys())[:15],
}

# --- 1c. frames: ONE metric across ALL companies for a period (cross-sectional) ---
url = "https://data.sec.gov/api/xbrl/frames/us-gaap/Revenues/USD/CY2023.json"
raw, j = get(url); time.sleep(0.2)
data = j.get("data", [])
out["frames_cross_sectional"] = {
    "url": url,
    "bytes": len(raw),
    "n_companies_reporting": len(data),
    "sample_record": data[0] if data else None,
}

# --- 1d. submissions: filing index w/ exact dates (point-in-time backbone) ---
url = f"https://data.sec.gov/submissions/CIK{AAPL_CIK}.json"
raw, j = get(url); time.sleep(0.2)
recent = j.get("filings", {}).get("recent", {})
forms = recent.get("form", [])
dates = recent.get("filingDate", [])
acc = recent.get("accessionNumber", [])
# find most recent 10-K
tenk_idx = [i for i,f in enumerate(forms) if f == "10-K"]
out["submissions_index"] = {
    "url": url,
    "bytes": len(raw),
    "n_recent_filings": len(forms),
    "fields_available": list(recent.keys()),
    "most_recent_10K": {
        "filingDate": dates[tenk_idx[0]],
        "accessionNumber": acc[tenk_idx[0]],
    } if tenk_idx else None,
}

print(json.dumps(out, indent=2, default=str))
