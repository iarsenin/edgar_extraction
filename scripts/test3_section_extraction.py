"""
Test 3 — targeted section extraction for a narrative-factor pipeline.
Uses the REAL edgartools section ids: part_i_item_1a (Risk Factors),
part_ii_item_7 (MD&A). Quantifies how small a single section is vs the raw
filing, dumps real extracted text as evidence, and probes the filings where
section detection returned 0 (WFC, Citi).
"""
import json, os, glob
from edgar.documents import parse_html

def toks(s): return max(round(len(s)/4), 1)
FIX = "/tmp/ed_repo/tests/fixtures/html"
RESULTS = os.path.join(os.path.dirname(__file__), "..", "results")
SAMPLE = ["ibm","wfc","ko","jnj","nvda","googl","xom","jpm","c","unp"]
TARGETS = {"risk_factors":"part_i_item_1a", "mdna":"part_ii_item_7"}

rows=[]
dumped=False
for tk in SAMPLE:
    hits = glob.glob(f"{FIX}/{tk}/10k/*.html")
    if not hits: continue
    html = open(hits[0], encoding="utf-8", errors="replace").read()
    raw_tok = toks(html)
    doc = parse_html(html)
    avail = list(doc.get_available_sec_sections() or [])
    rec={"ticker":tk, "raw_tokens":raw_tok, "n_sections":len(avail)}
    for label, sid in TARGETS.items():
        if sid in avail:
            sec = doc.get_sec_section(sid)
            t = sec.text() if hasattr(sec,"text") else str(sec)
            rec[label] = {"tokens":toks(t), "chars":len(t),
                          "pct_of_raw_pct": round(100*toks(t)/raw_tok,2)}
            # dump one real Risk Factors example as evidence
            if label=="risk_factors" and tk=="nvda" and not dumped:
                open(os.path.join(RESULTS,"sample_nvda_risk_factors.txt"),"w").write(t)
                dumped=True
        else:
            rec[label] = {"available": False}
    rows.append(rec)
    rf = rec["risk_factors"]; md=rec["mdna"]
    print(f"{tk:6} sections={len(avail):2}  RiskFactors={rf.get('tokens','NA'):>7}  "
          f"MD&A={md.get('tokens','NA'):>7}  (raw {raw_tok:,})")

# Probe the zero-section failures: what headings DO exist?
probe={}
for tk in ["wfc","c"]:
    html = open(glob.glob(f"{FIX}/{tk}/10k/*.html")[0], encoding="utf-8", errors="replace").read()
    doc = parse_html(html)
    heads=[h.text()[:60] if hasattr(h,'text') else str(h)[:60] for h in (doc.headings or [])][:15]
    probe[tk]={"n_headings":len(doc.headings or []), "first_headings":heads,
               "clean_text_tokens":toks(doc.text())}
    print(f"\nPROBE {tk}: {probe[tk]['n_headings']} headings; sample={heads[:5]}")

json.dump({"rows":rows,"zero_section_probe":probe},
          open(os.path.join(RESULTS,"test3_section_extraction.json"),"w"), indent=2)
print("\nwrote test3_section_extraction.json + sample_nvda_risk_factors.txt")
