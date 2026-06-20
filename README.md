# edgar_eval — EDGAR extraction evaluation

Evidence behind **[`RECOMMENDATION.md`](./RECOMMENDATION.md)**: how to pull data from SEC EDGAR
for the Narrative Factors / IPCA pipeline without overwhelming the LLM.

## Verdict (one line)
Numbers → SEC XBRL data API (point-in-time via `filed`). Narrative → `edgartools` HTML parser
(one section, not the filing). Insider → `edgartools` Form 4. Install is just `pip install edgartools`.

## Layout
```
edgar_eval/
├── RECOMMENDATION.md          # main deliverable + full test report
├── edgar_extract.py          # reference extractor (point-in-time, copy-paste-able)
├── scripts/
│   ├── test1_raw_sec_api.py          # raw data.sec.gov XBRL APIs
│   ├── test2_edgartools_sections.py  # parse 10 real 2025 10-Ks, token reduction
│   ├── test3_section_extraction.py   # Risk Factors / MD&A extraction + failure probes
│   └── test4_10q_quarterly.py        # same approach on 16 real 10-Qs (quarterly)
└── results/
    ├── test1_raw_sec_api.json
    ├── test2_edgartools_sections.json
    ├── test3_section_extraction.json
    ├── sample_nvda_risk_factors.txt  # real extracted section (evidence)
    └── sample_nvda_full.md           # full 10-K -> markdown (evidence)
```

## Reproducing
```bash
pip install edgartools
```

**Test 1** (`test1_raw_sec_api.py`) hits `data.sec.gov` directly — run it on a machine with
SEC egress. It confirms the XBRL JSON carries a per-fact `filed` date (the no-look-ahead anchor).

**Tests 2 & 3** parse real raw 10-K HTML. The eval used edgartools' own fixture corpus (genuine
2025 SEC filings, 38 companies, 1–22 MB). To get it:
```bash
git clone --depth 1 https://github.com/dgunning/edgartools.git /tmp/ed_repo
# fixtures land in /tmp/ed_repo/tests/fixtures/html/<ticker>/10k/*.html
```
On a normal machine you'd instead just call `Company("NVDA").get_filings(form="10-K").latest().document`.

## Environment note
These tests were developed in a sandbox that firewalls `*.sec.gov`, so:
- API responses (Test 1) were captured via the platform fetcher;
- parser tests (Tests 2–3) ran against the local fixture corpus above.
Both are real SEC documents — nothing here is synthetic or from documentation alone.

## Token accounting
`tiktoken`'s BPE file couldn't be downloaded in-sandbox, so token counts use a uniform
`chars/4` estimate. Raw HTML is token-denser than prose (~2.5–3 chars/token), so the reported
raw→clean reduction ratios (5–20×) are **lower bounds**.
