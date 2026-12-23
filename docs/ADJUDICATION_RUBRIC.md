# Forensic Adjudication Rubric — ct-verify

Every docketed anomaly (`DK-01` .. `DK-32`) MUST survive independent **forensic investigation**, **adversarial red-teaming**, and **independent verification** before publication in `REPORT.md`.

## Final Verdict Taxonomy (enforced by `scripts/validate_verdicts.py` & `schemas/verdict.schema.json`)

1. `CONFIRMED_CORRUPTION` — Database/ETL/pipeline bug, impossible number, or cross-trial clone confirmed via live `https://clinicaltrials.gov/api/v2/studies/{nctId}` replay (and Z3 `.smt2` replay where applicable).
2. `LITERATURE_CONTAMINATION` — Confirmed corrupted, contradictory, or retracted NCT record cited downstream in ≥1 peer-reviewed paper, systematic review, meta-analysis, regulatory document, or arXiv preprint / ML benchmark. **Requires ≥1 populated `contamination_hits` entry with verified identifier and URL.**
3. `CONFIRMED_CONTRADICTION` — Verified irreconcilable contradiction between ClinicalTrials.gov and a linked PubMed/PMC `RESULT` publication (checked against full abstract and Europe PMC OA full text where available).
4. `DOWNGRADED_PROTOCOL_EXPLAINED` — Technically triggered an automated invariant, but explained by protocol design (crossover/rollover/run-in, mITT vs ITT, maternal-infant dyad, non-TEAE deaths, multiplicity adjustment, interim cut, or verbatim `comment`/`description` note).
5. `KNOWN_ERRATA` — Already explicitly acknowledged in an erratum, correction notice, NLM release note, or prior published audit.
6. `KILLED_ARTIFACT` — Caused by a bug, parser assumption, or blind spot in our Wave 1 engine. **Requires non-empty `regression_test_needed` specifying the exact test to add to `tests/`.**

## Machine Validation Gate
Every verdict saved in `verdicts/<DK-ID>.json` MUST pass:
```bash
uv run python scripts/validate_verdicts.py --require-complete --require-verified
```

## Epistemic Standards
- Never fabricate PMIDs, PMCIDs, DOIs, arXiv IDs, quotes, or URLs.
- Query external databases strictly through the polite rate-limited wrappers (`clinical_trials_api.py`, `pubmed_api.py`, `europepmc_api.py`, `search_arxiv.py`).
- Always retrieve full live ClinicalTrials.gov JSON including `DescriptionModule`, `preAssignmentDetails`, `populationDescription`, `pValueComment`, `statisticalComment`, and `estimateComment`.
