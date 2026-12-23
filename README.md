# ct-verify

[![CI](https://github.com/sneed-and-feed/ct-verify/actions/workflows/ci.yml/badge.svg)](https://github.com/sneed-and-feed/ct-verify/actions/workflows/ci.yml)

Formal-verification-driven forensic audit of **ClinicalTrials.gov API v2** (all ~617K studies + full `resultsSection` across ~81.5K results-posted studies) cross-linked against **PubMed**, **Europe PMC**, and **arXiv**.

## Attribution & Data Terms

- Data source: **ClinicalTrials.gov** (U.S. National Library of Medicine) — Terms at https://clinicaltrials.gov/
- Exact snapshot timestamp (`dataTimestamp` from `/api/v2/version`) is pinned in `data/manifest.json` and stamped on every witness and report.
- Transformations: trimmed narrative prose fields during Pass B; normalized partial ISO-8601 dates to intervals; parsed numeric/censored values to exact `fractions.Fraction` rounding intervals; executed formal invariant checks (`INV-FLOW`/Z3, `INV-BASE`, `INV-AE`, `INV-STAT`, `INV-TEMP`, `INV-SCHEMA`, `INV-DUP`, `INV-XREF-PUB`).
- Cross-source literature links: **PubMed** (https://pubmed.ncbi.nlm.nih.gov/disclaimer/), **Europe PMC** (https://europepmc.org/), **arXiv** (https://info.arxiv.org/help/api/index.html). Always verify individual article licenses.

## Quickstart & Reproduction

```bash
# Install dependencies
uv sync --extra dev

# Run unit tests (synthetic planted bugs + legitimate edge-case guards)
uv run pytest -v

# Harvest full 617K protocol + 81.5K results snapshot (resumable, polite 1 QPS)
uv run python -m ct_verify.harvest --pass all

# Run Wave 1 formal invariant engine + PubMed cross-audit + ranked Wave 2 docket
uv run python -m ct_verify.run_wave1

# Independently replay Z3 SMT-LIB2 proofs & live API v2 checks
uv run python scripts/verify_witness.py --docket data/docket.json --limit 32 --live

# Validate all 32 adjudicated verdicts against schemas/verdict.schema.json
uv run python scripts/validate_verdicts.py --require-complete --require-verified

# Rebuild static explorer data bundle and deploy to Cloudflare Workers Static Assets
uv run python scripts/build_site_data.py
npx wrangler deploy
```

## Key Deliverables & Findings

- **Full Audit Report**: [`REPORT.md`](REPORT.md) — Executive summary, explicit **3-tier provenance breakdown** (`1,739` `Z3_SMT_UNSAT` / `1,517` deterministic exact/interval/SciPy / `11,216` `HEURISTIC_SCREEN` — never blended), all 32 verified case dossiers (`1` `LITERATURE_CONTAMINATION`, `19` `CONFIRMED_CORRUPTION`, `7` `DOWNGRADED_PROTOCOL_EXPLAINED`, `5` `KILLED_ARTIFACT`), and 9 Wave 1 regression fixes locked in [`tests/test_wave2_regressions.py`](tests/test_wave2_regressions.py).
- **Verified Verdict Records**: [`verdicts/DK-01.json`](verdicts/DK-01.json)–[`verdicts/DK-32.json`](verdicts/DK-32.json) (`32/32 APPROVED`).
- **Standalone Z3 Proofs**: `301` SMT-LIB2 files in [`witnesses/`](witnesses/) (including `DK-15` [`witnesses/INV-FLOW-001483.smt2`](witnesses/INV-FLOW-001483.smt2) and `DK-03` [`witnesses/INV-FLOW-000890.smt2`](witnesses/INV-FLOW-000890.smt2)).
- **Live Interactive Explorer (Cloudflare Workers)**: https://ct-verify.sneed-and-feed.workers.dev — Zero-backend static explorer in [`site/`](site/) configured via [`wrangler.jsonc`](wrangler.jsonc) with live in-browser ClinicalTrials.gov API v2 verification and embedded Z3 `.smt2` viewer.

## Audit Pipeline
1. **Wave 1 (Deterministic Formal Engine)**: Full 617,293 protocol + 81,585 results corpus harvest (`dataTimestamp: 2026-12-22T10:00:05`), Z3/Fraction/SciPy invariant suite, PubMed batch cross-audit, and stratified 32-entry Investigation Docket ([`data/docket.md`](data/docket.md)).
2. **Wave 2 (Adversarial Forensics & Independent Verification)**: Case-level live API v2 replay, red-team falsification, and arXiv/PubMed/Europe PMC contamination tracing graded under [`docs/ADJUDICATION_RUBRIC.md`](docs/ADJUDICATION_RUBRIC.md) into machine-validated JSON records in [`verdicts/`](verdicts/).
3. **Wave 3 (Publishable Artifacts)**: Regression-hardened Wave 1 engine (`28/28` pytest), publication-grade [`REPORT.md`](REPORT.md), standalone `witnesses/*.smt2`, and ready-to-deploy Cloudflare Workers static explorer in [`site/`](site/).
