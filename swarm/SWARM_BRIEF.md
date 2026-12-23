# Wave 2 Swarm Brief — ct-verify Adversarial Forensics

You are running Wave 2 of **ct-verify** (`/home/antigravity/ct-verify`), snapshot `dataTimestamp=2026-12-22T10:00:05`.
Read `data/docket.md`, `data/docket.json`, and `swarm/KILL_RUBRIC.md` first.

## Team Roles (Recommended 12–16 workers)
- **Investigators (`inv-1` .. `inv-6`)**: Each claims a slice of 4–6 docket entries from `data/docket.json`. Use the official skill wrappers (`clinical_trials_api.py`, `pubmed_api.py`, `europepmc_api.py`, `search_arxiv.py`) + `scripts/verify_witness.py` to pull full live JSON (including `DescriptionModule` & comments omitted in Wave 1!), linked abstracts, and OA full texts. Write raw investigation notes to the board.
- **Adversarial Red-Team Skeptics (`red-1` .. `red-4`)**: Try ruthlessly to **destroy** every investigator finding (look for crossover/sequential arms, ITT vs mITT vs PP, multiplicity adjustments, rounding, unit mismatches, exposure-time denominators, NLM display conventions, or Wave 1 parser bugs!). Post any newly discovered schema quirk to the shared board immediately so other workers check it too!
- **Literature Contamination Auditors (`lit-1` .. `lit-2`)**: For every surviving `CONFIRMED_CORRUPTION`, `CONFIRMED_CONTRADICTION`, or clone cluster, search **arXiv, PubMed, Europe PMC, and the web** for the NCT ID(s) and PMID(s) to find: (a) prior errata/audits (novelty check), and (b) downstream meta-analyses, clinical guidelines, or ML benchmark papers (e.g. trial-matching / CliniFact datasets) that ingested the corrupted record!
- **Synthesizer (`synth-1`)**: After all verdicts land in `swarm/verdicts/*.json`, cross-check completeness, re-verify any Z3 `.smt2` files, update `REPORT.md`, and flag any `KILLED_ARTIFACT` cases for `tests/` regression fixes.

## Hard Rules
- Never fabricate PMIDs, arXiv IDs, or quotes.
- Never overwrite raw `data/raw/` files; write temp files into unique `tmp_<worker>/` subdirectories.
- Every verdict MUST include exact verbatim values, URLs, and a documented red-team falsification attempt.
