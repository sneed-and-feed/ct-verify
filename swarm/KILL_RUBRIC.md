# Wave 2 Kill Rubric — ct-verify Forensic Swarm

Every docket entry (`DK-01` .. `DK-XX`) MUST be independently verified by BOTH a **Forensic Investigator** and an **Adversarial Red-Team Skeptic** before receiving a final grade.

## Allowed Final Verdicts
1. `CONFIRMED_CORRUPTION` — Database/ETL/pipeline bug, clone, or impossible record verified via live `clinicaltrials.gov/api/v2/studies/{nctId}` replay (and Z3 `.smt2` replay where present).
2. `LITERATURE_CONTAMINATION` — Confirmed corrupted/contradictory NCT value cited downstream in ≥1 peer-reviewed paper, systematic review, meta-analysis, FDA document, or arXiv preprint / ML benchmark!
3. `CONFIRMED_CONTRADICTION` — Verified irreconcilable contradiction between ClinicalTrials.gov and linked PubMed/PMC `RESULT` publication (checked against full abstract and OA full text when available).
4. `DOWNGRADED_PROTOCOL_EXPLAINED` — Technically violated automated invariant, but explained by crossover/rollover, mITT vs ITT, non-TEAE deaths, multiplicity adjustment, interim cut, or explanatory comment.
5. `KNOWN_ERRATA` — Already explicitly acknowledged in erratum, correction notice, NLM note, or prior published audit.
6. `KILLED_ARTIFACT` — Caused by a bug or blind spot in our Wave 1 parser, rounding logic, or schema assumption. (MUST record exact regression test to add to `tests/`!)

## Evidence Requirements
- Exact live API URL / JSON path / verbatim value.
- Exact PMID / arXiv ID / DOI / URL for every literature claim (never cite unverified IDs).
- Output JSON saved to `swarm/verdicts/<docket_id>.json` containing `docket_id`, `verdict`, `confidence`, `evidence`, `red_team_attempt`, `contamination_hits`, `sources`.
