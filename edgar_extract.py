"""
edgar_extract.py — reference EDGAR extractor for the Narrative Factors / IPCA pipeline.

Design (validated by the tests in ./scripts, see ../RECOMMENDATION.md):
  * NUMBERS  -> SEC XBRL data API (clean JSON, every fact carries a `filed` date)
  * NARRATIVE-> edgartools HTML parser (raw inline-XBRL HTML -> clean section text)
  * INSIDER  -> edgartools Form 3/4/5 ownership objects
  * POINT-IN-TIME -> every call is bounded by `as_of`; we keep only facts/filings
                    with filed_date <= as_of, so no future information leaks in.

Runtime note: this needs outbound access to *.sec.gov (available on a normal
machine). It is NOT runnable from the eval sandbox, which firewalls SEC — that is
why the test scripts parse local filing fixtures instead.

    pip install edgartools
    from edgar_extract import financial_facts_asof, narrative_sections_asof, insider_trades_asof
"""
from __future__ import annotations
import datetime as dt
from typing import Optional

# edgartools requires an identity header (SEC rule). Set once at import.
from edgar import set_identity, Company, get_insider_transaction_filings
set_identity("Semantic PCA Research igor.arsenin@gmail.com")


# ----------------------------------------------------------------------------- #
# 1. FINANCIAL CHARACTERISTICS  (numbers, point-in-time)
# ----------------------------------------------------------------------------- #
def financial_facts_asof(ticker_or_cik: str, as_of: str, concepts: Optional[list[str]] = None):
    """Return us-gaap facts known *as of* `as_of` (YYYY-MM-DD).

    Critically filters on each fact's `filed` date: a fact reported in a 10-K
    filed AFTER as_of is dropped, so the value you get is exactly what the market
    could have known on as_of. Returns {concept: [ {end, val, filed, form, accn} ]}.
    """
    as_of_d = dt.date.fromisoformat(as_of)
    co = Company(ticker_or_cik)
    facts = co.get_facts()                      # wraps data.sec.gov companyfacts
    df = facts.to_dataframe() if facts else None
    if df is None or df.empty:
        return {}
    df = df[df["taxonomy"].eq("us-gaap")] if "taxonomy" in df else df
    # point-in-time gate
    df = df[df["filed"].astype(str) <= as_of]
    if concepts:
        df = df[df["concept"].isin(concepts)] if "concept" in df else df
    out = {}
    keys = [c for c in ("end", "val", "filed", "form", "accn") if c in df.columns]
    name_col = "concept" if "concept" in df.columns else df.columns[0]
    for name, g in df.groupby(name_col):
        out[name] = g.sort_values("filed")[keys].to_dict("records")
    return out


# ----------------------------------------------------------------------------- #
# 2. NARRATIVE SECTIONS  (text, point-in-time)
# ----------------------------------------------------------------------------- #
# section ids returned by edgartools differ by form (verified in Test 3 / Test 5):
#   10-K: part_i_item_1 (Business), part_i_item_1a (Risk Factors),
#         part_ii_item_7 (MD&A),    part_ii_item_8 (Financial statements)
#   10-Q: part_i_item_1 (Financials), part_i_item_2 (MD&A)
#         (10-Q risk factors are pointers -> carry the latest 10-K's forward)
DEFAULT_SECTIONS = {
    "10-K": ("part_i_item_1a", "part_ii_item_7"),
    "10-Q": ("part_i_item_2",),
}

def narrative_sections_asof(ticker_or_cik: str, as_of: str,
                            sections=None, form: str = "10-K", lookback_days: int = 400):
    """Return clean text for the requested sections of the latest `form` filed
    on or before `as_of`. If `sections` is None, sensible defaults are chosen for
    the form (see DEFAULT_SECTIONS). Handles 'incorporated by reference': a
    section < 1 KB is flagged as a pointer rather than content. For 10-Q risk
    factors, prefer carrying forward the latest 10-K via this same function.
    """
    if sections is None:
        sections = DEFAULT_SECTIONS.get(form, ("part_i_item_1a", "part_ii_item_7"))
    start = (dt.date.fromisoformat(as_of) - dt.timedelta(days=lookback_days)).isoformat()
    co = Company(ticker_or_cik)
    filings = co.get_filings(form=form, filing_date=(start, as_of))
    if not filings:
        return {"_warning": f"no {form} filed in [{start}, {as_of}]"}
    filing = filings.latest()
    doc = filing.document          # edgartools parsed Document (HTMLParser under the hood)
    avail = set(doc.get_available_sec_sections() or [])
    res = {"accession": filing.accession_no, "filed": str(filing.filing_date),
           "sections_detected": len(avail)}
    if not avail:
        res["_warning"] = "0 sections detected (known failure mode on some banks); "\
                          "fall back to doc.text() + regex on item headers"
    for sid in sections:
        if sid in avail:
            sec = doc.get_sec_section(sid)
            txt = sec if isinstance(sec, str) else sec.text()
            res[sid] = {"chars": len(txt),
                        "incorporated_by_reference": len(txt) < 1000,
                        "text": txt}
        else:
            res[sid] = None
    return res


# ----------------------------------------------------------------------------- #
# 3. INSIDER TRANSACTIONS  (Form 4, point-in-time)
# ----------------------------------------------------------------------------- #
def insider_trades_asof(ticker_or_cik: str, start: str, as_of: str):
    """Return Form 4 insider transactions filed in [start, as_of]."""
    co = Company(ticker_or_cik)
    f4 = co.get_filings(form="4", filing_date=(start, as_of))
    trades = []
    for f in (f4 or []):
        ownership = f.obj()        # parsed ownership document
        trades.append({"accession": f.accession_no, "filed": str(f.filing_date),
                       "insider": getattr(ownership, "reporting_owner", None)})
    return trades


if __name__ == "__main__":
    aod = "2024-06-30"
    print("Financials as of", aod)
    print(financial_facts_asof("AAPL", aod, ["RevenueFromContractWithCustomerExcludingAssessedTax"]))
    print("\nRisk Factors / MD&A as of", aod)
    r = narrative_sections_asof("NVDA", aod)
    for k, v in r.items():
        print(k, (v if not isinstance(v, dict) else {kk: (vv if kk != "text" else vv[:120]+"...") for kk, vv in v.items()}))
