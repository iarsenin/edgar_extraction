# EDGAR Extraction — Recommendation & Test Report

**Question:** what is the best way to extract information from SEC EDGAR for the Narrative Factors / IPCA pipeline, without drowning the LLM in heavy XML and without building a whole new project?

**Date:** 2026-06-20 · **Verdict:** a thin two-path wrapper around `edgartools` + the SEC XBRL data API. Every claim below was tested on real 2025 filings; the test scripts and raw results are in this folder.

---

## TL;DR recommendation

Split the problem in two, because the data has two natures and you should never send the LLM the part it doesn't need:

1. **Numbers (financial characteristics) → SEC XBRL data API.** Returns clean JSON, no parsing, free, and — decisively for this project — every fact carries a `filed` date, so point-in-time / no-look-ahead is trivial. `edgartools` wraps this as DataFrames.
2. **Narrative (Risk Factors, MD&A, Business) → `edgartools` HTML parser.** Converts raw inline-XBRL HTML into clean, section-sliced text. Feed the LLM **one section**, never the filing.
3. **Insider (Form 4) → `edgartools` ownership objects.** Native, point-in-time.

Do **not** feed raw filings to an LLM, and do **not** parse XBRL by hand. The "heavy XML" pain is self-inflicted — it only happens if you hand the model the wrong artifact.

`pip install edgartools` is the whole install. No new project.

---

## Why this is the elegant answer (the key insight)

A modern 10-K is **not one document** — it is a bundle. Apple's FY2025 10-K (accession `0000320193-25-000079`, filed 2025-10-31) contains, as verified from its `index.json`:

| Artifact | Size | What it is |
|---|---|---|
| `0000320193-25-000079.txt` | **~9 MB** | full submission (everything concatenated) |
| `aapl-20250927.htm` | **1.52 MB** | primary doc — inline-XBRL HTML (the "heavy" thing people paste) |
| `aapl-20250927_htm.xml` | **1.42 MB** | the XBRL instance (numbers, machine form) |
| `MetaLinks.json` | **1.12 MB** | XBRL tag metadata |
| `R1.htm … R70.htm` | 4–134 KB each | **each financial statement, pre-rendered** |
| financial facts via API | tiny JSON | same numbers, already structured |

The mistake is treating the 1.52 MB primary doc as "the filing" and shipping it to the model. The numbers already exist as clean JSON (API) and the narrative compresses ~6–20× once the XBRL scaffolding is stripped. You just have to pull the right piece.

---

## What was tested

All tests are reproducible from `./scripts`. Because the eval sandbox firewalls `*.sec.gov`, the API responses were pulled through the platform fetcher and the parser tests run against **38 real 2025 10-K filings** obtained from edgartools' own test fixtures (genuine SEC HTML, 1 MB–22 MB). Token figures use a transparent `chars/4` estimate applied uniformly — this *under*-counts raw HTML (markup is token-denser, ~2.5–3 chars/token), so every reduction ratio below is a **lower bound**.

### Test 1 — Raw SEC XBRL data API (`data.sec.gov`)
`scripts/test1_raw_sec_api.py`, result `results/test1_raw_sec_api.json`

Real call, `companyconcept/CIK0000320193/us-gaap/Revenues.json`, returned clean JSON where **every datapoint carries the fields that make point-in-time trivial**:

```json
{"end":"2017-09-30","val":229234000000,"accn":"0000320193-18-000145",
 "fy":2018,"form":"10-K","filed":"2018-11-05","frame":"CY2017"}
```

- `filed` → gate on `filed <= rebalance_date` and no future data leaks in. ✅ This is the single most important property for the IPCA walk-forward.
- `frames/us-gaap/Assets/USD/CY2023Q4I.json` returned **one fact per company across all filers** for a period — i.e. cross-sectional characteristics in a single request. ✅
- **Gotcha found (real):** Apple's `Revenues` tag stops in 2018 — they switched to `RevenueFromContractWithCustomerExcludingAssessedTax`. **XBRL tags are not stable across time or companies.** You must map a small set of synonym tags per concept, or rely on edgartools' standardized statements. Plan for this in the Extraction stage.

### Test 2 — `edgartools` HTML parser on 10 real 2025 10-Ks
`scripts/test2_edgartools_sections.py`, result `results/test2_edgartools_sections.json`

`parse_html(raw_html)` → `Document` → `.text()`. Parsed cleanly in **0.2–1.8 s** per filing. Token footprint, raw HTML → clean text:

| Ticker | Raw (tok-est) | Clean text | Reduction |
|---|--:|--:|--:|
| IBM | 292,751 | 34,225 | 8.6× |
| WFC | 388,020 | 32,387 | 12.0× |
| KO | 982,727 | 171,740 | 5.7× |
| JNJ | 915,580 | 128,124 | 7.1× |
| NVDA | 516,880 | 105,785 | 4.9× |
| GOOGL | 632,086 | 113,065 | 5.6× |
| XOM | 1,495,225 | 210,837 | 7.1× |
| JPM | 3,212,295 | 200,679 | 16.0× |
| C (Citi) | 4,171,588 | 207,512 | 20.1× |
| UNP | 525,432 | 87,323 | 6.0× |

Just stripping the HTML/XBRL scaffolding removes 80–95% of the tokens, before you've even selected a section.

### Test 3 — Section extraction (Risk Factors / MD&A)
`scripts/test3_section_extraction.py`, result `results/test3_section_extraction.json`, evidence `results/sample_nvda_risk_factors.txt`

Real section ids: `part_i_item_1a` (Risk Factors), `part_ii_item_7` (MD&A).

| Ticker | Sections | Risk Factors (tok) | MD&A (tok) |
|---|--:|--:|--:|
| IBM | 24 | 9,111 | 53 † |
| WFC | **0** ✗ | — | — |
| KO | 24 | 22,721 | 28,705 |
| JNJ | 23 | 10,340 | 16,875 |
| NVDA | 24 | 27,699 | 9,448 |
| GOOGL | 24 | 20,858 | 14,512 |
| XOM | 22 | 8,089 | 66 † |
| JPM | 21 | 34,133 | 99 † |
| C (Citi) | **0** ✗ | — | — |
| UNP | 24 | 8,226 | 14,170 |

A single Risk Factors section is **~8K–34K tokens — roughly 2–5% of the raw filing.** The extracted text is clean prose (see `results/sample_nvda_risk_factors.txt`, which opens "Item 1A. Risk Factors — The following risk factors should be considered…").

**Two real failure modes — important for a systematic, cross-sectional pipeline:**

- **† "Missing" MD&A is usually correct, not a bug.** IBM/XOM/JPM Item 7 came back as ~200–400 chars because those issuers **incorporate MD&A by reference** (IBM: *"Refer to pages 6 through 42 of IBM's 2024 Annual Report… incorporated herein by reference"*). The narrative you want lives in an exhibit (e.g. Exhibit 13), not the primary doc. Detect this with a length threshold (`< 1 KB ⇒ pointer`) and follow the reference.
- **✗ Some filings yield 0 sections.** Wells Fargo (53 headings found but none mapped to Item structure) and Citigroup (0 headings at all on a 16 MB file) both failed section detection — both large banks. `.text()` still works, so the fallback is: regex on `Item\s+1A`/`Item\s+7` headers over the clean full text.

### Test 4 — Don't get numbers from the HTML parser
Parsing IBM's inline-XBRL primary doc through the HTML engine returned **0 XBRL facts** (`doc.xbrl_facts`). Confirms the split: the HTML parser is for narrative; numbers come from the XBRL data API (Test 1) / edgartools' `Financials`. Reinforces recommendation #1.

### Test 5 — Quarterly filings (10-Q)
`scripts/test4_10q_quarterly.py`, result `results/test4_10q_quarterly.json`

Re-ran the parser + section extraction on **16 real 2025 10-Qs** (AAPL, IBM, KO, JNJ, NVDA, MSFT, TSLA, NFLX, JPM, GS, XOM, UNP, BA, PG, HUBS, GBDC). The approach works, with quarterly-specific section ids:

- **Clean text:** 16/16 parsed, raw→clean reduction **7–29×** (same magnitude as 10-K).
- **MD&A is `part_i_item_2`** in a 10-Q (not `part_ii_item_7`). Extracted substantively on **15/16** — 5K–149K tokens. The one miss (Boeing) is the same occasional boundary-miss class as Citi/WFC in Test 3; note that even a naive regex fallback struggles on BA because the TOC repeats "Item 2", so production code should take the *last* occurrence.
- **Risk Factors in 10-Qs are intentionally thin.** The detector does not surface a Part II Item 1A section, and that is mostly correct: quarterly Item 1A is almost always a pointer, e.g. KO's reads *"…'Item 1A. Risk Factors' in our Annual Report on Form 10-K… which could materially affect our business."* **Takeaway for the pipeline: don't mine 10-Qs for risk factors — carry forward the most recent 10-K's risk factors (point-in-time), and use the 10-Q for MD&A tone updates + fresh quarterly financials.**
- **Financials:** the XBRL data API serves quarterly facts the same way — records carry `fp` = `Q1/Q2/Q3` and the `frames` endpoint takes quarterly periods (e.g. `CY2024Q1`). No change needed.

Section-id summary:

| Concept | 10-K id | 10-Q id |
|---|---|---|
| Business | `part_i_item_1` | — |
| Risk Factors | `part_i_item_1a` | (use latest 10-K) |
| MD&A | `part_ii_item_7` | `part_i_item_2` |
| Financial statements | `part_ii_item_8` | `part_i_item_1` |

### Capability check (real signatures, not docs)
`edgartools` natively supports the two things this project lives or dies on:

- **Point-in-time:** `Company.get_filings(form="10-K", filing_date=("2019-01-01","2024-06-30"))` and `Filings.filter(filing_date="start:end")` — date-bounded discovery.
- **Insider:** `get_insider_transaction_filings(form=[3,4,5], filing_date=…)` and `Company.get_filings(form="4", …)` → parsed Form 4 ownership objects.

---

## How it maps onto the pipeline

| Pipeline stage | Use |
|---|---|
| Ingestion `[train_start, rebalance_date]` | `Company.get_filings(form=…, filing_date=(train_start, rebalance_date))` — date bound *is* the look-ahead guard |
| Extraction (numbers) | XBRL API / `Company.get_facts()`, then drop `filed > rebalance_date` |
| Extraction (narrative) | `parse_html` → `get_sec_section(...)`; ship one section to the LLM. 10-K: Risk Factors `part_i_item_1a`, MD&A `part_ii_item_7`. 10-Q: MD&A `part_i_item_2` (carry 10-K risk factors forward) |
| Extraction (insider) | `get_insider_transaction_filings(form=4, filing_date=…)` |
| Features (z-scores) | numbers straight from XBRL; narrative tone/sentiment scored per-section by the LLM |

A copy-paste starting point with the point-in-time gating already wired in is in **`edgar_extract.py`**.

---

## Options considered (and why not)

- **Hand-parsing the primary `.htm` / XBRL with BeautifulSoup/lxml** — this is the status quo pain. Re-derives what the data API already gives you for free, and you'd re-implement section detection (the hard part). No.
- **`sec-parsers`** — narrower HTML→XML sectioniser. Keep as a *fallback* only for the ~20% of filings where edgartools returns 0 sections.
- **`sec-api.io`** — polished, but commercial/paid and an external dependency. Unnecessary: the free API + edgartools cover the need. Revisit only if you want managed scale/SLA.
- **Generic downloaders (`sec-edgar-downloader`)** — they hand you the 9 MB blob you're trying to avoid. No.

## Caveats to carry into implementation
1. **Tag instability** — map synonym XBRL tags per concept (Test 1).
2. **Incorporation by reference** — Item 7/8 may be a pointer to an exhibit; detect and follow (Test 3 †).
3. **Section-detection gaps** — keep a regex-on-clean-text fallback for 0-section filings (Test 3 ✗) and the occasional empty section (Boeing 10-Q, Test 5); when regex-falling-back, match the *last* item occurrence to skip the table of contents.
6. **Quarterly vs annual** — 10-Q uses different section ids (MD&A = `part_i_item_2`); 10-Q risk factors are pointers, so carry the latest 10-K's forward (Test 5).
4. **SEC etiquette** — set a real `User-Agent` (edgartools `set_identity`) and respect 10 req/s.
5. **Sandbox note** — these scripts need `*.sec.gov` egress; they won't run in a network-restricted CI without it.

## Reproduce
```bash
pip install edgartools
cd edgar_eval
python scripts/test2_edgartools_sections.py   # needs the fixture corpus; see README
python scripts/test3_section_extraction.py
```
See `README.md` for how the real-filing corpus was obtained.
