"""
Test 4 — does the recommended approach work on QUARTERLY (10-Q) filings too?
10-Q section layout differs from 10-K: MD&A is Part I Item 2, and Risk Factors
move to Part II Item 1A. Verifies parse, token reduction, section detection, and
extraction of MD&A + Risk Factors across 16 real 2025 10-Qs.
"""
import json, os, glob
from edgar.documents import parse_html

def toks(s): return max(round(len(s)/4), 1)
FIX = "/tmp/ed_repo/tests/fixtures/html"
RESULTS = os.path.join(os.path.dirname(__file__), "..", "results")
SAMPLE = ["aapl","ibm","ko","jnj","nvda","msft","tsla","nflx","jpm","gs","xom","unp","ba","pg","hubs","gbdc"]

# 10-Q section ids (edgartools convention)
MDNA = ["part_i_item_2"]                 # MD&A
RISK = ["part_ii_item_1a", "part_i_item_1a"]  # risk factors (usually Part II in 10-Q)

rows=[]
for tk in SAMPLE:
    hits = glob.glob(f"{FIX}/{tk}/10q/*.html")
    if not hits: continue
    html = open(hits[0], encoding="utf-8", errors="replace").read()
    raw_tok = toks(html)
    try:
        doc = parse_html(html)
    except Exception as e:
        rows.append({"ticker":tk,"parse_error":str(e)[:120]}); continue
    avail = list(doc.get_available_sec_sections() or [])
    text = doc.text()
    rec = {"ticker":tk, "raw_tokens":raw_tok, "clean_tokens":toks(text),
           "reduction_x":round(raw_tok/max(toks(text),1),1),
           "n_sections":len(avail), "sample_sections":avail[:10]}
    def grab(ids):
        for sid in ids:
            if sid in avail:
                sec=doc.get_sec_section(sid)
                t=sec if isinstance(sec,str) else sec.text()
                return {"id":sid,"tokens":toks(t),"chars":len(t),
                        "incorporated_by_reference": len(t)<1000}
        return {"available":False}
    rec["mdna"]=grab(MDNA); rec["risk_factors"]=grab(RISK)
    rows.append(rec)
    md=rec["mdna"]; rf=rec["risk_factors"]
    print(f"{tk:6} sec={rec['n_sections']:2} reduce={rec['reduction_x']:>4}x  "
          f"MD&A={md.get('tokens','NA'):>7}({md.get('id','-')})  "
          f"Risk={rf.get('tokens','NA'):>7}({rf.get('id','-')})")

ok_mdna=sum(1 for r in rows if isinstance(r.get('mdna'),dict) and r['mdna'].get('tokens',0)>1000)
ok_risk=sum(1 for r in rows if isinstance(r.get('risk_factors'),dict) and r['risk_factors'].get('tokens',0)>200)
summary={"n_10q":len(rows),"mdna_extracted_ok":ok_mdna,"risk_extracted_ok":ok_risk,"rows":rows}
json.dump(summary, open(os.path.join(RESULTS,"test4_10q_quarterly.json"),"w"), indent=2)
print(f"\nMD&A extracted on {ok_mdna}/{len(rows)} ; Risk Factors on {ok_risk}/{len(rows)}")
print("wrote test4_10q_quarterly.json")
