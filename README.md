# ct-verify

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
uv run python scripts/verify_witness.py --docket data/docket.json --live
```

## Wave Structure
1. **Wave 1 (Deterministic Code)**: Full corpus harvest, Z3/Fraction/SciPy invariant suite, PubMed batch cross-audit, stratified top-32 Investigation Docket (`data/docket.md`).
2. **Wave 2 (Adversarial `/swarm`)**: Parallel Forensic Investigators + Red-Team Skeptics + Literature Contamination Auditors (arXiv/PubMed/web), graded against `swarm/KILL_RUBRIC.md`.
3. **Wave 3 (Deliverables)**: Red-team-verified `REPORT.md`, standalone `witnesses/*.smt2` + `*.json`, and Cloudflare Workers/Pages-ready static explorer in `site/`.
