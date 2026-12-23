# ct-verify: Formal-Verification-Driven Forensic Audit of ClinicalTrials.gov (N = 617,293)

- **Snapshot (`dataTimestamp`)**: `2026-12-22T10:00:05` (ClinicalTrials.gov API `v2.0.5`, `snapshot_consistent = true`)
- **Corpus Audited**: `617,293` protocol records (Pass A, `3,384` NCT aliases) + `81,585` full `resultsSection` records (Pass B) + `786` studies (`1,171` `RESULT` PMIDs: `486` candidate + `300` random controls) cross-audited against PubMed, Europe PMC, and arXiv
- **Wave 2 Adjudication Gate**: `32/32` stratified docket cases independently investigated, adversarially red-teamed, literature-audited, and independently verified (`APPROVED = 32/32`, `scripts/validate_verdicts.py --require-complete --require-verified` exit `0`)
- **Repository & Reproducible Explorer**: `https://github.com/sneed-and-feed/ct-verify`

---

## Attribution & Data Terms

- **Primary Registry Source**: **ClinicalTrials.gov** (U.S. National Library of Medicine) — Terms at https://clinicaltrials.gov/ and Study Data Structure at https://clinicaltrials.gov/data-api/about-api/study-data-structure.
- **Snapshot Pinning**: Exact API version (`2.0.5`) and pre/post harvest `dataTimestamp` (`2026-12-22T10:00:05`, `consistent=true`) are recorded in [`data/manifest.json`](data/manifest.json).
- **Explicit Data Transformations**: During Pass B harvest, verbose narrative fields (`DetailedDescription`, `ContactsLocationsModule`) were trimmed for corpus storage (and re-fetched verbatim live from `https://clinicaltrials.gov/api/v2/studies/{nctId}` during Wave 2 adjudication); partial ISO-8601 dates were lifted to closed calendar intervals; numeric and censored strings were parsed to exact `fractions.Fraction` rounding intervals; and automated invariant checks (`INV-FLOW`/Z3, `INV-BASE`, `INV-AE`, `INV-STAT`, `INV-TEMP`, `INV-SCHEMA`, `INV-DUP`, `INV-XREF-PUB`) were executed.
- **Literature & Regulatory Cross-Sources**: **PubMed** (https://pubmed.ncbi.nlm.nih.gov/disclaimer/), **Europe PMC** (https://europepmc.org/), **arXiv** (https://info.arxiv.org/help/api/index.html), **FDA** (`fda.gov`), and primary publisher/dataset sources cited individually below. Always consult individual article licenses before redistribution.

---

## Executive Summary

We executed a three-wave forensic audit of the entire public ClinicalTrials.gov registry (`617,293` studies; `81,585` with posted results) combining SMT formal verification (Z3 `QF_LIA`), exact rational/interval arithmetic, numerical statistical re-derivation (SciPy), and adversarial multi-agent cross-checking against PubMed, Europe PMC, arXiv, primary publisher PDFs, regulatory letters, and public ML benchmarks.

Across a stratified 32-case Investigation Docket (`DK-01`–`DK-32`) spanning every invariant family, **20 cases survived adversarial red-teaming and independent verification** (**1** `LITERATURE_CONTAMINATION` and **19** `CONFIRMED_CORRUPTION`), while **7** were transparently downgraded as `DOWNGRADED_PROTOCOL_EXPLAINED` and **5** were killed as `KILLED_ARTIFACT` (resulting in 9 concrete bug fixes locked into `tests/test_wave2_regressions.py`).

### Headline Verified Findings

1. **Retracted Falsified Trial Contaminating Peer-Reviewed Meta-Analyses & Public ML Benchmarks (`DK-02`, `NCT00149227`)**: The KYOTO HEART Study (`PMID 19723695`, retracted in 2013 for data falsification, `doi:10.1093/eurheartj/eht030`) retains an unamended `resultsSection` (last updated `2012-12-12`) with zero warning in `limitationsAndCaveats` and severe internal corruption (`0` serious AEs, `0` other AEs, and `0` `NOT COMPLETED` across `3,031` patients despite `54` all-cause deaths and `71` strokes; bogus Cox `HR = 0.8`, 95% CI `[-0.975, 0.975]`). We verify **6 unflagged downstream contamination hits** — including a 2020 45-RCT (`170,794`-patient) meta-analysis (`PMC7175553` / `PMID 32316917`, Table 1), three additional peer-reviewed post-retraction citations (`PMC10267569`, `PMC7114815`, `PMC4039330`, all with `0` mentions of `"retract"` across full text), and two major ML/NLP benchmarks (`ncbi/TrialGPT-Criterion-Annotations` from *Nat Commun* 2024 `PMID 39557832`, and `mteb/BIRCO-ClinicalTrial-Test` from `arXiv:2402.14151`, graded `score = 1` relevant).
2. **Z3 `unsat` Participant-Flow Column-Shift & Probable Aug–Oct 2025 PRS Validation Regression (`DK-15`, `NCT04347239`)**: Standalone proof [`witnesses/INV-FLOW-001483.smt2`](witnesses/INV-FLOW-001483.smt2) proves `unsat` (core size `3`) for CytoDyn's Phase 2 COVID-19 leronlimab trial, where Period 0 `dropWithdraws` are cyclically left-shifted (`[6, 0, 4]` vs `NOT COMPLETED = [4, 6, 0]`) and Period 1 is identically shifted (`[1, 0, 0]` vs `[0, 0, 1]`). Results were posted `2025-08-27` — six months after FDA Pre-Notice Letter `CDER-2025-122` (`2025-02-20`) — and **all 3/3 records** failing `dropwithdraw_exceeds_not_completed` across all `81,585` results studies (`NCT04347239`, `NCT02882282`, `NCT07018999`) were first posted in Aug–Oct 2025.
3. **Active NLM Submission-Pipeline Date Inversions (`DK-20`, `DK-12`)**: Across `17` records spanning academic, NIH, and industry sponsors (`DK-20`, `NCT00521339` and 4 verified siblings including NCI's `NCT02314169` updated `2026-01-21`), NLM's public API and web UI display `resultsFirstSubmitQcDate < resultsFirstPostDate < resultsFirstSubmitDate` (inversions of `114` to `3,829` days), silently corrupting FDAAA timeliness audits. A separate historical migration cluster (`DK-12`, `NCT00074490`, `50` corpus-wide `study_post_before_submit` records) decomposes cleanly into `27/27` NIH intramural records whose `studyFirstSubmitDate` was overwritten during June–July 2006 / July 2007 batch migrations (`14` records hit a `2006-04-27`/`2006-04-28` 1-day glitch; `9` pre-2003 records; `0` failures after `2006-04-27`).
4. **Live Statistical, Numeric-Separator & Baseline/AE Corruptions Across Major Sponsors**: Confirmed decision-flipping `p`-value corruptions (`DK-16` NIAID `NCT01436357`: `0/274` vs `0/272` reports `pValue = "0.00"` vs exact Fisher `1.0`, disproved by *NEJM* `PMC8367093` Table 3; `DK-11` `NCT03652688`: Yates `χ² = 4.436, p = .035` vs exact `2.1826, p = 0.1396`), mathematically impossible OR/CI triplets (`DK-17` `NCT01683331`: `3/18` vs `1/18`, `OR = 1.03 [1.01, 1.06]` requiring `N ≥ 105,311`, `p = 0.87`), `paramValue` copy-pasted into `pValue` (`DK-05` AbbVie Elaris EM-I `NCT01620528`: `-30.79` and `-0.96`), continuous DBP mis-coded as `Odds Ratio` (`DK-06` Merck VERTIS MONO `NCT01958671`), inverted CI + flipped `>0.001` (`DK-22` `NCT00690326`), `1,000x` decimal-comma and dropped-dot typos (`DK-31` `NCT02831998` `"-0,052"`; `DK-32` COG PREVENT-HF `NCT02717507` `"-0,083"` and `"-0141"`), Fréchet AE union-bound violations (`DK-10` `NCT00444600`, `DK-14` VA CARDS `NCT00326196`), `>100%` AE summaries plus shared AstraZeneca legacy XML SOC miscoding (`DK-19` COSMOS `588/214 = 274.8%`, `DK-21` `NCT00264004`), summed baseline arm percentages (`DK-24` Mount Sinai PTSD ketamine RCT `NCT00749203`: `123.7%` unemployed, `92.1%` psychotropic hx), `36/36` GRIM numerator-as-denominator baseline cells (`DK-29` Takeda `NCT03092791`), pre-start results posting (`DK-28` `NCT04701814`), and `WITHDRAWN` with `ACTUAL = 20` / `10` treated patients (`DK-30` `NCT01202513`).

---

## Provenance Tier Breakdown (Never Blended)

Wave 1 emitted `14,472` automated candidate witnesses across `8,140` unique NCTs. **We never blend heuristic screening flags with formal SMT solver proofs.** Every rule in [`src/ct_verify/docket.py`](src/ct_verify/docket.py) carries an explicit `proof_backing` tier:

| Provenance Tier | Wave 1 Witnesses | Standalone Artifacts | Method & Epistemic Scope |
| --- | ---: | --- | --- |
| **`Z3_SMT_UNSAT`** | **1,739** | `301` `.smt2` files in `witnesses/` | Z3 `QF_LIA` solver proves `unsat` with minimal unsat core under modeled participant-flow conservation axioms (`period_conservation`, `dropwithdraw_exceeds_not_completed`, `started_exceeds_actual_enrollment`, `cross_period_resurrection`). *Still requires Wave 2 protocol red-teaming* — as `DK-03` demonstrates, an `unsat` proof can expose an unmodeled protocol convention (external historical comparator arm) rather than data corruption. |
| **`EXACT_ARITHMETIC`** | **1,322** | Deterministic Python / `Fraction` checks | Exact integer, rational (`fractions.Fraction`), GRIM feasibility, Fréchet union bound, domain bound, and separator checks (no `.smt2`). |
| **`INTERVAL_ORDER`** | **104** | Deterministic `DateInterval` / state checks | Closed calendar interval partial orders (`start`, `completion`, `submit`, `QC`, `post`) and `overallStatus` state invariants. |
| **`STAT_REDERIVATION`** | **91** | SciPy statistical re-derivations | Exact Fisher, Pearson/Yates `χ²`, and CI-vs-`p` null-crossing consistency checks with rounding-interval sensitivity. |
| **Subtotal: Deterministic Rules (Non-SMT)** | **1,517** | `EXACT_ARITHMETIC` + `INTERVAL_ORDER` + `STAT_REDERIVATION` | Mathematically deterministic checks without SMT serialization. |
| **`HEURISTIC_SCREEN`** | **11,216** | Soft screening flags (incl. `10,365` `deaths_exceed_serious_affected`) | High-volume anomaly screens (cross-table death ratios, exposure multipliers, table-clone SHA-256 hashes, PubMed abstract regexes). Useful for triage only; high protocol-explained / parser-artifact rate unless adjudicated. |
| **Total Wave 1 Candidates** | **14,472** | `8,140` unique NCTs | Stratified into 32 Wave 2 docket cases (`DK-01`–`DK-32`). |

---

## Wave 2 Forensic Adjudication Scorecard (`32/32 APPROVED`)

All 32 docket cases underwent three-stage adversarial review: (1) forensic investigation against live ClinicalTrials.gov API v2 JSON, (2) adversarial red-teaming attempting to falsify the finding via protocol design, comments, rounding bounds, or Wave 1 parser bugs, and (3) literature/benchmark contamination auditing across PubMed, Europe PMC, arXiv, FDA, and Hugging Face — followed by an independent verifier subagent (`gemini-4-neon-high`) that independently re-fetched `41/41` live ClinicalTrials.gov API v2 JSONs, verified `49/49` cited PMIDs (`0` fabricated/missing) and `41/41` Europe PMC/PMC IDs, replayed `2/2` docket Z3 `.smt2` witnesses (`unsat_verified`), and directly inspected primary publisher PDFs and Hugging Face dataset viewers.

| Verdict | Count | Docket IDs |
| --- | ---: | --- |
| **`LITERATURE_CONTAMINATION`** | **1** | `DK-02` |
| **`CONFIRMED_CORRUPTION`** | **19** | `DK-05`, `DK-06`, `DK-10`, `DK-11`, `DK-12`, `DK-14`, `DK-15`, `DK-16`, `DK-17`, `DK-19`, `DK-20`, `DK-21`, `DK-22`, `DK-24`, `DK-28`, `DK-29`, `DK-30`, `DK-31`, `DK-32` |
| **`DOWNGRADED_PROTOCOL_EXPLAINED`** | **7** | `DK-01`, `DK-03`, `DK-08`, `DK-13`, `DK-18`, `DK-23`, `DK-27` |
| **`KILLED_ARTIFACT`** | **5** | `DK-04`, `DK-07`, `DK-09`, `DK-25`, `DK-26` |
| **Total (`APPROVED`)** | **32** | **`32/32` (`100%`) validated against [`schemas/verdict.schema.json`](schemas/verdict.schema.json)** |

### Master Docket Summary Table

| ID | Verdict | Proof Backing | Invariant / Sub-Rule | Primary NCT(s) | Adjudicated Outcome |
| --- | --- | --- | --- | --- | --- |
| `DK-01` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `HEURISTIC_SCREEN` | `INV-AE:ae_at_risk_far_exceeds_enrollment` | `NCT00500357` (+14 Wyeth) | 15/15 sampled Wyeth trials stratify AEs by sequential dosing/follow-up epochs (`NCT00500357` includes parent `NCT00269672` Vax 1/2). |
| `DK-02` | **`LITERATURE_CONTAMINATION`** | `HEURISTIC_SCREEN` | `INV-XREF-PUB:retracted_result_publication` | `NCT00149227` | Retracted KYOTO HEART (`PMID 19723695`); unamended corrupt `resultsSection`; **6 verified contamination hits** (incl. 45-RCT meta-analysis & 2 ML benchmarks). |
| `DK-03` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `Z3_SMT_UNSAT` (`.smt2`) | `INV-FLOW:started_exceeds_actual_enrollment` | `NCT02100631` | Z3 `unsat` valid (`299+99+2688 > 398`), but `FG002=2688` is explicitly declared external Historical Control from `NCT02094586`. |
| `DK-04` | `KILLED_ARTIFACT` | `HEURISTIC_SCREEN` | `INV-XREF-PUB:sample_size_2x_mismatch` | `NCT00006392` | `_N_RE` missed `"of 35,533 men"` and grabbed event counts (`n=473/432/437/416`). *Incidental finding*: `OM[0]` `pValue="< .01"` alpha paste. |
| `DK-05` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-STAT:pvalue_out_of_domain` | `NCT01620528` | AbbVie Elaris EM-I: `paramValue` copy-pasted into `pValue` twice (`-30.79`, `-0.96`; true `p≈1.74e-21`, `9.65e-12`) + wrong `groupIds`. |
| `DK-06` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-STAT:negative_ratio_estimate` | `NCT01958671` | Merck VERTIS MONO: continuous DBP `-1.80 mmHg` (`[-3.51, -0.09]`) dropdown-miscoded as `Odds Ratio (OR)`. |
| `DK-07` | `KILLED_ARTIFACT` | `EXACT_ARITHMETIC` | `INV-BASE:sex_eligibility_contradiction` | `NCT05705440` | GSK maternal-infant dyad: `202` males in `BG004` (`Total`) are live-born infants from `BG002`/`BG003`; parser missed sibling titles. |
| `DK-08` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `HEURISTIC_SCREEN` | `INV-DUP:ae_table_exact_clone` | `NCT00567398`, `NCT00567489`, `NCT01219959` | Vantive/Baxter intentionally posted disclosed a priori pooled `N=251` IMPENDIA/EDEN results across 3 protocols (`PMID 23949801`). |
| `DK-09` | `KILLED_ARTIFACT` | `HEURISTIC_SCREEN` | `INV-XREF-PUB:primary_p_vs_abstract_sig` | `NCT02185417` | VA Diuretic Comparison: primary `P=0.45` matches *NEJM* `PMID 36516076` verbatim; `P<0.001` refers to hypokalemia AE. |
| `DK-10` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-AE:frechet_upper_bound_violated` | `NCT00444600` | DRCR.net Protocol I: `EG001` `seriousNumAffected=46` exceeds sum of all `112` serious event terms (`45`). |
| `DK-11` | **`CONFIRMED_CORRUPTION`** | `STAT_REDERIVATION` | `INV-STAT:binary_2x2_pvalue_mismatch` | `NCT03652688` | Decision flip on `OM[3]` (`151/390` vs `189/429`): reports Yates `χ²=4.436, p=.035` vs exact `χ²=2.1826, p=0.1396` (3 sibling OMs match exact Yates). |
| `DK-12` | **`CONFIRMED_CORRUPTION`** | `INTERVAL_ORDER` | `INV-SCHEMA:study_post_before_submit` | `NCT00074490` (+26 NIH) | Legacy NIH intramural migration (`27/27` records): `studyFirstSubmitDate='2006-06-19'` overwritten `917d` after `studyFirstPostDate='2003-12-15'`. |
| `DK-13` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `HEURISTIC_SCREEN` | `INV-DUP:ae_table_exact_clone` | `NCT00255151`, `NCT00255164` | Takeda disclosed combined `N=451` (`214+237`) analysis (`PMID 19681809`); scraper hazard verified on `arca.inc`. |
| `DK-14` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-AE:frechet_upper_bound_violated` | `NCT00326196` | VA CARDS: `EG000` `seriousNumAffected=23` > sum of `45` serious terms (`21`), plus `0` Death/`0` MI in AEs vs `21%` mortality in `PMID 23428214`. |
| `DK-15` | **`CONFIRMED_CORRUPTION`** | **`Z3_SMT_UNSAT` (`.smt2`)** | `INV-FLOW:dropwithdraw_exceeds_not_completed` | `NCT04347239` | CytoDyn leronlimab: Z3 `unsat` (core=3); Period 0 & Period 1 `dropWithdraws` cyclically left-shifted; uploaded 6 mo after FDA `CDER-2025-122`. |
| `DK-16` | **`CONFIRMED_CORRUPTION`** | `STAT_REDERIVATION` | `INV-STAT:binary_2x2_pvalue_mismatch` | `NCT01436357` | NIAID HCV vaccine: `OM[3]` `0/274` vs `0/272` reports Fisher `pValue='0.00'` vs exact `1.0` (*NEJM* `PMC8367093` Table 3 confirms no `p=0.00`). |
| `DK-17` | **`CONFIRMED_CORRUPTION`** | `STAT_REDERIVATION` | `INV-STAT:ci_excludes_null_but_nonsig_p` | `NCT01683331` | ITP-NODAT US site (`3/18` vs `1/18`): `OR=1.03 [1.01, 1.06]` (requires `N≥105,311`), `p=0.87`; `OM[1]` (`1/18` vs `0/18`) fails identically. |
| `DK-18` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `STAT_REDERIVATION` | `INV-STAT:ci_excludes_null_but_nonsig_p` | `NCT02365649` | AbbVie CELEST (`1/3` vs `1/1`): exact SAS PROC FREQ Wald CI `[13.3, 100.0]` clamped + Fisher fallback `p=1.000` per verbatim comments. |
| `DK-19` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-AE:event_group_affected_exceeds_at_risk` | `NCT00329160` | AstraZeneca COSMOS: `otherNumAffected=588 / 214` (`274.8%`) = exact sum of 27 terms; `seriousNumAffected=98` hidden sum + 15 SOC miscodes. |
| `DK-20` | **`CONFIRMED_CORRUPTION`** | `INTERVAL_ORDER` | `INV-SCHEMA:results_post_before_submit` | `NCT00521339` (+16 active) | Active NLM PRS bug: `resultsFirstSubmitQcDate < resultsFirstPostDate < resultsFirstSubmitDate` (`114d–3,829d`, active `2026-01-21`). |
| `DK-21` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-AE:event_group_affected_exceeds_at_risk` | `NCT00264004` | AstraZeneca cediranib: 3/4 arms `>100%` (`31/28`, `34/31`, `27/26`), unique 4-cycle permutation + same AstraZeneca SOC miscoding. |
| `DK-22` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-STAT:ci_inverted_bounds` | `NCT00690326` | Inverted 95% CI `[0.3049, -0.3881]` (Chakkola 2025 prints `[-0.3881, 0.3047]`) + flipped `OM[3]` `pValue='>0.001'` + 18 mis-tagged `RESULT` PMIDs. |
| `DK-23` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `INTERVAL_ORDER` | `INV-TEMP:recruiting_with_posted_results` | `NCT03096418` | UW-Madison: initial 24-pt phase completed/posted Oct 2023, then reopened May 2024 under NIH R01 (`1R01CA284747-01A1`) to `N=50`. |
| `DK-24` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-BASE:percentage_out_of_domain` | `NCT00749203` | Mount Sinai PTSD ketamine RCT: `BG002` summed arm %s (`50%+73.7%=123.7%` unemployed; `50%+42.1%=92.1%` psychotropic hx) vs *JAMA Psychiatry* 2014. |
| `DK-25` | `KILLED_ARTIFACT` | `HEURISTIC_SCREEN` | `INV-DUP:outcome_table_exact_clone` | `NCT01833520`, `NCT03983668`, `NCT04631029` | Low-entropy hash collision: 3 unrelated trials collapsed to `['1|||','1|||','2|||','2|||','2|||','3|||','3|||']`. |
| `DK-26` | `KILLED_ARTIFACT` | `HEURISTIC_SCREEN` | `INV-DUP:outcome_table_exact_clone` | `NCT01275664` (+3 unrelated) | Low-entropy hash collision: 4 unrelated terminated trials collapsed to seven `'1|||'` cells. |
| `DK-27` | `DOWNGRADED_PROTOCOL_EXPLAINED` | `HEURISTIC_SCREEN` | `INV-DUP:ae_table_exact_clone` | `NCT03074643`, `NCT03819478` | Wake Forest disclosed parent-ancillary UPLIFT pair (`IRB00038668` / `-A`) sharing `N=187` participants with distinct outcomes. |
| `DK-28` | **`CONFIRMED_CORRUPTION`** | `INTERVAL_ORDER` | `INV-TEMP:results_submitted_before_start` | `NCT04701814` | Pharos Univ: results submitted `117d` & posted `21d` before `ACTUAL` start `2021-05-05` (confirmed by `PMC12200015`) + 4 other corruptions. |
| `DK-29` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-BASE:grim_percentage_infeasible` | `NCT03092791` | Takeda IPV-102: `36/36` cells put seropositive numerator in `class.denoms` (`33/36` GRIM-infeasible) + unweighted `BG008` Total avg (+3.6–9.5 pp). |
| `DK-30` | **`CONFIRMED_CORRUPTION`** | `INTERVAL_ORDER` | `INV-TEMP:withdrawn_with_nonzero_enrollment` | `NCT01202513` | Gian Sagar Medical College: `WITHDRAWN` contradicts `ACTUAL=20` and May 2011 WCD report confirming `10` enrolled/treated vitiligo patients. |
| `DK-31` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-STAT:locale_decimal_comma_in_numeric` | `NCT02831998` | Zurex Pharma (US): primary `paramValue='-0,052'` (`1,000x` comma typo vs dot CI `[-0.188, 0.083]`) + SE-as-SD mislabeling vs `PMC7282856`. |
| `DK-32` | **`CONFIRMED_CORRUPTION`** | `EXACT_ARITHMETIC` | `INV-STAT:locale_decimal_comma_in_numeric` | `NCT02717507` | COG PREVENT-HF: simultaneous `'-0,083'` comma and dropped-dot `'-0141'` in `OM[4]`. *Incidental*: *Lancet Oncol* `PMID 38215764` typo `'NCT027175073'` copied into *J Cardio-Oncol* 2026. |

---

## Verified Forensic Case Dossiers

### 1. Retracted Clinical Trial & Downstream Literature / ML Benchmark Contamination (`DK-02`)

#### `DK-02` — `NCT00149227` (KYOTO HEART Study, Kyoto Prefectural University of Medicine, Phase 4, `N = 3,031`) — `LITERATURE_CONTAMINATION`
- **Live Registry Evidence**: `protocolSection.referencesModule.references[1]` links `PMID 19723695` (*Eur Heart J* 2009; `doi:10.1093/eurheartj/ehp363`) as `type = "RESULT"`. While ClinicalTrials.gov API v2 auto-synced `references[1].retractions = [{"pmid": "23376450", "source": "Eur Heart J. 2013 Apr;34(14):1023"}]` (retraction notice `doi:10.1093/eurheartj/eht030`, *"Critical problems existed with some of the data reported in the above paper"*; part of the Japanese valsartan data-falsification scandal documented in *JAMA Netw Open* 2019 `PMID 31099864`), **`resultsSection` has never been amended since `2012-12-12`** and `moreInfoModule.limitationsAndCaveats` contains zero retraction warning.
- **Internal Corruption Inside Posted Results**: Across `3,031` high-cardiovascular-risk patients (`1,517` Valsartan, `1,514` Non-ARB), `adverseEventsModule` reports `seriousNumAffected = 0`, `otherNumAffected = 0`, `seriousEvents = []`, `otherEvents = []`, and `participantFlow` reports `NOT COMPLETED = 0` — directly contradicting `OM[9]` All-Cause Mortality (`22 + 32 = 54` deaths) and `OM[0]` Stroke (`25 + 46 = 71` strokes). Meanwhile, `OM[0]`'s Cox Proportional Hazard analysis enters the sample-size assumption `0.8` as `paramValue`, paired with a nonsensical symmetric 95% CI `[-0.975, 0.975]` and `dispersionType = "STANDARD_DEVIATION", dispersionValue = "2"`.
- **Six Verified Downstream Contamination Hits**:
  1. **`PMC7175553` / `PMID 32316917`** (*BMC Cardiovasc Disord* 2020;20:188, **high impact**): 45-RCT (`170,794`-participant) systematic review & meta-analysis published **7 years post-retraction**; includes `KYOTO HEART (2009) [37]` verbatim in Table 1 with `0` mentions of `"retract"` across its `32,721`-char BioC full text.
  2. **`PMC10267569` / `PMID 37325253`** (*Int J Cardiol Cardiovasc Risk Prev* 2023, **medium impact**): Cites `PMID 19723695` **10 years post-retraction** unflagged (`0` `"retract"` hits across `39,924` chars).
  3. **`PMC7114815` / `PMID 32238168`** (*J Transl Med* 2020, **medium impact**): Unflagged post-retraction citation (`0` `"retract"` hits across `40,224` chars).
  4. **`PMC4039330` / `PMID 24886542`** (*Cardiovasc Diabetol* 2014, **low impact**): Unflagged post-retraction citation (`0` `"retract"` hits across `31,293` chars).
  5. **`ncbi/TrialGPT-Criterion-Annotations`** (Hugging Face; companion to *Nat Commun* 2024 `PMID 39557832`, **medium impact**): Rows `21–30` ingest `NCT00149227` unflagged for criterion-level patient-to-trial eligibility matching (`sigir-20141`).
  6. **`mteb/BIRCO-ClinicalTrial-Test`** (Hugging Face; `arXiv:2402.14151`, redistributed in MTEB `arXiv:2210.07316` & MMTEB `arXiv:2502.13595`, **medium impact**): Labels `(query-id = 20141, corpus-id = NCT00149227, score = 1)` as a positive retrieval target without flagging retraction.

---

### 2. Z3 `QF_LIA` Conservation Proofs & Probable Aug–Oct 2025 PRS Regression (`DK-15` vs `DK-03`)

#### `DK-15` — `NCT04347239` (CytoDyn, Inc., Phase 2 COVID-19 Leronlimab, `N = 484`) — `CONFIRMED_CORRUPTION` (`Z3_SMT_UNSAT`)
- **Formal Proof Replay**: [`witnesses/INV-FLOW-001483.smt2`](witnesses/INV-FLOW-001483.smt2) replays `unsat` under Z3 (`QF_LIA`, minimal unsat core size `3`: `obs_max_reason_p0_FG002`, `bnd_drop_le_nc_p0_FG002`, `obs_nc_p0_FG002`):
  ```smt2
  (assert (! (<= rmax_p0_FG002 nc_p0_FG002) :named bnd_drop_le_nc_p0_FG002))
  (assert (! (= nc_p0_FG002 0) :named obs_nc_p0_FG002))
  (assert (! (= rmax_p0_FG002 4) :named obs_max_reason_p0_FG002))
  ```
- **Mechanism**: Across `FG000` (Placebo), `FG001` (Leronlimab), and `FG002` (Open Label), Period 0 (`Blinded Portion`) `dropWithdraws` are **cyclically left-shifted** relative to `NOT COMPLETED`: `[6, 0, 4]` vs `[4, 6, 0]`, assigning `4` withdrawals to Open Label (`0` started, `0` not completed) and `6` withdrawals to Placebo (only `4` not completed). Period 1 (`Open Label`) repeats the exact same shift: `NOT COMPLETED = [0, 0, 1]` becomes `dropWithdraws = [1, 0, 0]`, placing Open Label's sole dropout under Placebo.
- **Regulatory & Corpus-Wide Context**: Results were posted `2025-08-27` — six months after FDA issued Pre-Notice Letter [`CDER-2025-122`](https://www.fda.gov/media/186197/download) (`2025-02-20`) for overdue results. Strikingly, **all `3/3` NCTs** (`5/5` witnesses) failing `dropwithdraw_exceeds_not_completed` across all `81,585` results records (`NCT04347239`, `NCT02882282`, `NCT07018999`) were first posted in **August–October 2025**, pointing to a probable PRS validation gap during that window.
- **Methodological Contrast with `DK-03` (`NCT02100631`)**: `DK-03` also produced a valid Z3 `unsat` proof ([`witnesses/INV-FLOW-000890.smt2`](witnesses/INV-FLOW-000890.smt2), core size `5`: `299 + 99 + 2688 > 398`), yet Wave 2 red-teaming confirmed `FG002 = 2,688` is a verbatim-declared external Historical Control arm bridged from `NCT02094586` (`892 + 887 + 909 = 2,688`, `PMID 29317118` / `PMID 30772070`), properly downgraded to `DOWNGRADED_PROTOCOL_EXPLAINED`. Pairing formal SMT proofs with adversarial protocol verification is essential to separate genuine corruption from unmodeled conventions.

---

### 3. Systemic NLM Submission-Pipeline Date-Inversion Bugs (`DK-20`, `DK-12`)

#### `DK-20` — `NCT00521339` (Amgen, apremilast, Phase 2, `N = 31`; `17` records corpus-wide) — `CONFIRMED_CORRUPTION`
- **Live Pipeline Anomaly**: Live API v2 `statusModule` shows `resultsFirstSubmitQcDate = "2010-04-30"` and `resultsFirstPostDate = "2010-05-27"` (a normal 27-day QC-to-post delay), yet `resultsFirstSubmitDate = "2014-10-14"` — **1,601 days after public posting** and **1,628 days after QC acceptance**.
- **Active Cross-Sponsor Pattern (`5/5` Verified Siblings)**: Independent live fetches of 4 additional records from the `17`-study Wave 1 cohort confirm the identical broken ordering `resultsFirstSubmitQcDate < resultsFirstPostDate < resultsFirstSubmitDate` across academic, NIH, and industry sponsors — including `NCT00258427` (University of Minnesota: `3,829`-day inversion), `NCT00345579` (GSK: `1,100`-day inversion), `NCT00144963` (Acrotech: `114`-day inversion), and **`NCT02314169` (National Cancer Institute: `ACTUAL` post `2018-08-07`, `resultsFirstSubmitDate` overwritten to `2026-01-21`, `2,724`-day inversion)** — publicly displayed verbatim on the ClinicalTrials.gov web UI. Any FDAAA 801 timeliness analysis measuring `resultsFirstSubmitDate - primaryCompletionDate` is silently corrupted on affected trials. No prior CT.gov audit (`PMC6591874`, `PMC4617780`) or NLM release note documents this bug.

#### `DK-12` — `NCT00074490` (National Cancer Institute, Phase 2, `N = 442`; `50` records corpus-wide) — `CONFIRMED_CORRUPTION`
- **Legacy NIH Batch-Migration Overwrite**: `NCT00074490` (alias `NCT00077480`) stores `studyFirstSubmitDate = "2006-06-19"`, `917` days after `studyFirstPostDate = "2003-12-15"` and `920` days after `studyFirstSubmitQcDate = "2003-12-12"`. Across all `617,293` studies, all `50` `study_post_before_submit` failures decompose completely into:
  - `27/27` records with `post ≤ 2005` and `submit ≥ 2006` — **100% NIH intramural institutes** (`11` NCI, `4` NHLBI, `4` NINDS, `3` NIH CC, `2` NIDDK, `1` NIDCR, `1` NIAID, `1` NICHD), clustered on June–July 2006 (`25`, incl. `7` on `2006-06-19`) and `2007-07-31` (`2`), `13/27` carrying `nctIdAliases`;
  - `14` international records hit by a 1-day `2006-04-27`/`2006-04-28` clock glitch;
  - `9` pre-2003 records (`0` failures after `2006-04-27`).

---

### 4. Statistical Re-Derivation & Numeric-Separator Corruptions (`DK-05`, `DK-06`, `DK-11`, `DK-16`, `DK-17`, `DK-22`, `DK-31`, `DK-32`)

- **`DK-05` (`NCT01620528`, AbbVie Elaris EM-I, Phase 3, `N = 872`)**: Secondary `OM[30].analyses[0]` pastes `paramValue = "-30.79"` directly into `pValue = "-30.79"` (recomputed two-sided `t = -9.9099`, `p ≈ 1.74e-21`). A full-record scan uncovered a second identical corruption in `OM[62].analyses[1]` (`pValue = "-0.96"` copied from `paramValue = "-0.96"`, true `p ≈ 9.65e-12`), which simultaneously mis-labels `groupIds` as `[OG000, OG001]` instead of `[OG000, OG002]`. Neither error appears in *NEJM* `PMID 28525302` or OA pooled analyses (`PMC8210385`, `PMC7438813`).
- **`DK-06` (`NCT01958671`, Merck VERTIS MONO, Phase 3, `N = 461`)**: Continuous DBP outcome `Change From Baseline in DBP at Week 26` (`mmHg`) sets `paramType = "Odds Ratio (OR)"` with `paramValue = "-1.80"`, 95% CI `[-3.51, -0.09]`, `p = 0.039`. Exact arithmetic (`-2.52 - (-0.72) = -1.80 mmHg`, `z = -2.063`, `p = 0.0391`) and sibling `analyses[1]` (`Difference in least squares means`, `-0.37`) prove a dropdown mis-coding of a linear LS mean difference.
- **`DK-11` (`NCT03652688`, Pacific Institute for Research and Evaluation, `N = 959`)**: Severe decision-flipping `p`-value corruption on `OM[3]` (`Legally Intoxicated`): raw counts `151/390` (`38.72%`) vs `189/429` (`44.06%`) report `Chi-squared, Corrected`, `χ² = 4.436`, `p = .035` with zero adjustment comments. Exact recomputation yields Yates `χ² = 2.1826` (`p = 0.1396`), Pearson `χ² = 2.3974` (`p = 0.1215`), and Fisher exact `p = 0.1360`. Three sibling binary outcomes (`OM[2]`, `OM[4]`, `OM[5]`) match SciPy's exact unadjusted Yates `χ²` to 3 decimals (`p = 0.954`, `χ² = 2.615 / p = .106`, `χ² = 11.636 / p < 0.001`), proving `OM[3]`'s significant `p = .035` is corrupted (`OM[1]` also mismatches: `p = .08` vs exact Yates `0.2920`).
- **`DK-16` (`NCT01436357`, NIAID HCV Vaccine Trial, Phase 1/2, `N = 548`)**: Primary safety endpoint `OM[3]` (severe solicited reactogenicity after Dose 1) reports `0/274` vs `0/272`, `RD = 0.0`, `statisticalMethod = "Fisher Exact"`, yet enters `pValue = "0.00"` (exact Fisher `p = 1.0`). Every other Fisher Exact safety endpoint (`OM[1]`, `OM[2]`, `OM[5]`) matches `scipy.stats.fisher_exact` to 3 decimals (`0.029`, `0.015`, `0.499`). Direct full-text verification of the *NEJM* 2021 NIHPA manuscript (`PMC8367093` / `PMID 33567193`, Table 3) confirms `0/274 (0%, 95% CI 0–1)` vs `0/272 (0%, 95% CI 0–1)` with no `p = 0.00`, localizing the bug to PRS entry/export.
- **`DK-17` (`NCT01683331`, University of Michigan ITP-NODAT US site, Phase 4, `N = 251` enrolled / `36` analyzed)**: Primary 12-month binary outcome (`3/18` vs `1/18`) reports `OR = 1.03`, 95% CI `[1.01, 1.06]`, `Chi-squared pValue = 0.87`. Internally, `log-SE = 0.012326` implies `p = 0.0165` (widest rounding bound `p = 0.0951`) and requires `Var(log OR) ≥ 16/N ⇒ N ≥ 105,311` participants — mathematically impossible for `n = 36` analyzed (raw `[[3, 15], [1, 17]]` gives `OR = 3.40`, Wald CI `[0.32, 36.27]`, Fisher `p = 0.6026`). Secondary `OM[1]` (`1/18` vs `0/18`) fails identically (`OR = 1.3 [1.2, 2.8]`, `p = 0.92`, exact Fisher `p = 1.0`). Neither matches sister Austrian registration `NCT03507829` / `PMID 34330770` (`12m OR = 0.82 [0.39, 1.76]`, `24m OR = 0.71 [0.34, 1.49]`).
- **`DK-22` (`NCT00690326`, Thiruvananthapuram Medical College, `N = 86`, results posted `2026-04-15`)**: `OM[2]` (HbA1c) stores inverted 95% CI bounds `ciLowerLimit = "0.3049" > ciUpperLimit = "-0.3881"` (`paramValue = "-0.0416"`, `p = 0.811`). Direct inspection of the published PDF (Chakkola et al., *Int J Med Pub Health* Dec 2025, `doi:10.70034/ijmedph.2025.4.496`, p. 2780) confirms non-inverted `CI [-0.3881, 0.3047]`. Co-occurring errors include flipped `OM[3]` `pValue = ">0.001"` (paper: `P < 0.001`; Fisher `p = 9.98e-6`) and `18` unrelated bibliography PMIDs mis-tagged `type = "RESULT"`.
- **`DK-31` (`NCT02831998`, Zurex Pharma, Phase 3, `N = 440`)**: Primary `OM[0].analyses[0]` stores `paramValue = "-0,052"` (comma instead of period) next to dot-formatted 95% CI `[-0.188, 0.083]`, causing thousands-stripping parsers to read `-52` (`1,000x` error). Cross-checking `PMC7282856` / `PMID 32131912` also reveals likely SE-as-SD mislabeling (`spread = 0.1` vs implied `SD ≈ 1.07–1.11`).
- **`DK-32` (`NCT02717507`, Children's Oncology Group PREVENT-HF, Phase 2, `N = 196`)**: `OM[4].analyses[0]` contains **two simultaneous `1,000x` separator typos in the same row** — `paramValue = "-0,083"` (comma) and `ciLowerLimit = "-0141"` (dropped decimal point, parsed as `-141` by every numeric parser) — verified against `SE = 0.03`, `ciUpperLimit = "-0.024"`, and `p = 0.01` (intended `-0.083 [-0.141, -0.024]`). *Incidental journal-to-journal contamination*: the unlinked *Lancet Oncology* 2024 primary paper (`PMID 38215764` / `PMC10872217`) prints a malformed 9-digit trial ID (`"NCT027175073"`) and a `1,000x` dose typo (`"3·125 g per day to 12·5 mg per day"`) in its abstract; Li et al. (*J Cardio-Oncol* 2026;2(3):107–125, `doi:10.1097/CO9.0000000000000027`, Table 1) verbatim copied `"PREVENT-HF (NCT027175073)"`. Because the CT.gov separator typos (`-0,083`/`-0141`) were not ingested downstream, `DK-32` is graded `CONFIRMED_CORRUPTION` rather than `LITERATURE_CONTAMINATION`.

> **Additional Incidental Registry Findings Surfaced During Red-Teaming**: (1) On killed `DK-04` (`NCT00006392`, SELECT, `N = 35,533`), all 3 primary Cox HR analyses in `OM[0]` enter `pValue = "< .01"` (the two-sided `α = 0.01` threshold) despite 99% CIs all spanning `1.0` and *JAMA* `PMID 19066370` reporting `P = .06` and `P > .15`; (2) on downgraded `DK-18` (`NCT02365649`, AbbVie CELEST), two unrelated secondary analyses contain negative out-of-domain p-values (`OM[18].analyses[2]` `pValue = "-0.157"`, `OM[29].analyses[33]` `pValue = "-10.0"`).

---

### 5. Adverse Event Union-Bound, `>100%` Arm & Legacy XML SOC Corruptions (`DK-10`, `DK-14`, `DK-19`, `DK-21`)

- **`DK-10` (`NCT00444600`, Jaeb Center / DRCR.net Protocol I, Phase 3, `N = 691`)**: Hard Fréchet upper-bound violation in `EG001` (`Ranibizumab + Prompt Laser`): `seriousNumAffected = 46` exceeds the exact sum of `numAffected` across all `112` serious event terms (`45`, with zero missing rows and no frequency threshold on serious events).
- **`DK-14` (`NCT00326196`, US Dept of Veterans Affairs VA CARDS, Phase 4, `N = 198`)**: Hard Fréchet violation in `EG000` (PCI, `n = 101`): `seriousNumAffected = 23` exceeds the sum across all `45` serious event terms (`21`), alongside duplicate MedDRA rows and `0` Death / `0` MI entries in `seriousEvents` (contrasting with `21` composite death/MI events in `OM[0]` and `21%` all-cause mortality in `PMID 23428214`).
- **`DK-19` (`NCT00329160`, AstraZeneca COSMOS, Phase 4 single-arm, `N = 214`, posted `2011-07-15`)**: `EG000` reports `otherNumAffected = 588` out of `214` at risk (`274.8%`). Exact summation reveals the upload bug mechanism: `588` equals the **exact naive sum** of `numAffected` across all `27` `otherEvents` terms, and `seriousNumAffected = 98` likewise equals the exact naive sum across all `61` `seriousEvents` terms (masked only because `98 ≤ 213`). Simultaneously, `15/16` terms under `organSystem = "Infections and infestations"` are laboratory/vital-sign `Investigations` terms (`ALT Increased`, `CPK Increased`, `Haemoglobin Decreased`).
- **`DK-21` (`NCT00264004`, AstraZeneca cediranib, Phase 2 factorial, `N = 119`, posted `2012-08-29`)**: `3/4` arms report `otherNumAffected > otherNumAtRisk` (`31/28 = 110.7%`, `34/31 = 109.7%`, `27/26 = 103.8%`; `EG003 = 26/34`), mirrored verbatim on `drugtrials.org/trials/nct00264004/`. Exhaustive `4! = 24` bijection search finds **exactly one** permutation mapping `[31, 34, 27, 26]` within `[28, 31, 26, 34]` — a single 4-cycle (`EG000→EG001`, `EG001→EG003`, `EG002→EG000`, `EG003→EG002`) — accompanied by the exact same AstraZeneca 2011–2012 XML SOC miscoding (`9/18` other terms and `2/9` serious terms filed under `Infections and infestations`). Only `3` trials total across all `81,382` AE-reporting studies (`NCT00329160`, `NCT00264004`, `NCT00452361` — all legacy 2011–2012 uploads) fail `event_group_affected_exceeds_at_risk`.

---

### 6. Baseline Percentage/GRIM & Temporal/Status Corruptions (`DK-24`, `DK-28`, `DK-29`, `DK-30`)

- **`DK-24` (`NCT00749203`, Mount Sinai PTSD Ketamine Crossover RCT, Phase 2, `N = 41`)**: Results posted `2018-02-14` (4 years after *JAMA Psychiatry* 2014 `PMID 24740528`) systematically **summed the two arm percentages** into Total (`BG002`): `Percentage Unemployed = 50% + 73.7% = 123.7%` (true pooled `25/41 = 60.98%`) and `History of treatment with psychotropic medication = 50% + 42.1% = 92.1%` (evading `>100%` bounds; true pooled `19/41 = 46.34%`). *JAMA Psychiatry* 2014 reports correct arm values (`11 [50.0%]`, `14 [73.7%]`).
- **`DK-28` (`NCT04701814`, Pharos University in Alexandria, `N = 38`)**: `resultsFirstSubmitDate = "2021-01-08"` precedes `ACTUAL` `startDate = "2021-05-05"` by `117` days, and `resultsFirstPostDate = "2021-04-14"` publicly posted `21` days before trial start — confirmed as a real May–Nov 2021 trial by the 2025 OA publication (`PMC12200015` / `PMID 40575530`). Pervasive co-occurring corruption: wrong 2009 `RESULT` `PMID 20108851`, `10` males in a `FEMALE`-only trial, age reported in `weeks` (`35.2`), and `AE numAtRisk = 2/1`.
- **`DK-29` (`NCT03092791`, Takeda IPV-102, Phase 1/2, `N = 340`)**: Dual baseline corruption in `measures[9]` (`Baseline Seropositivity`). First, across **`36/36` active arm-by-strain cells**, Takeda placed the seropositive **numerator** `k` into `class.denoms` (`Number Analyzed`) instead of the randomized arm denominator `N` (`30` or `60`), causing `33/36` cells to fail exact GRIM feasibility (`90.0%` impossible for `N = 27`). Second, across all `6/6` strains, `BG008` (`Total`) computes the **unweighted average** of unequal-size arm percentages truncated to 2 decimals, inflating Total baseline seropositivity by `+3.59` to `+9.49` percentage points (`59.16%` vs `53.33%` for Sabin Type 1; `44.16%` vs `34.67%` for Salk Type 3). Primary paper `PMC7347011` / `PMID 32563609` is unlinked on CT.gov.
- **`DK-30` (`NCT01202513`, Gian Sagar Medical College and Hospital, Phase 4, `N = 20`)**: Declares `overallStatus = "WITHDRAWN"` (defined strictly by NLM as halted *prior to enrollment of first participant*) alongside `enrollmentInfo = {count: 20, type: "ACTUAL"}` and `ACTUAL` completion `2010-11`. External World Congress of Dermatology coverage (MDedge Dermatology News, June 29, 2011) confirms PI Dr. Tarun Narang enrolled and treated `10` vitiligo patients (4 months dosing + 6 months follow-up), refuting both `WITHDRAWN` and leftover-`ESTIMATED` explanations.

---

## Adversarial Red-Team Transparency & Wave 1 Regression Fixes

### Protocol-Explained Downgrades (`7/32` — `DOWNGRADED_PROTOCOL_EXPLAINED`)
- **`DK-01` (`NCT00500357` + 14 Wyeth trials)**: Sequential multi-epoch AE stratification (`Infant Series`, `Post-Infant Series`, `Toddler Dose`, `6-Month Follow-up`, plus parent `NCT00269672` Vax 1/2). *Scraper caveat*: naive summing of `eventGroups.numAtRisk` still inflates exposure `2.5x–14.85x`.
- **`DK-03` (`NCT02100631`, Bavarian Nordic)**: External Historical Control comparator arm (`FG002 = 2,688` bridged from `NCT02094586`), explicitly documented in `preAssignmentDetails`.
- **`DK-08` (`NCT00567398`, `NCT00567489`, `NCT01219959`, Vantive/Baxter)**, **`DK-13` (`NCT00255151`, `NCT00255164`, Takeda)**, **`DK-27` (`NCT03074643`, `NCT03819478`, Wake Forest)**: Intentionally disclosed pooled or parent-ancillary AE reporting. *Scraper caveat*: commercial aggregator `arca.inc` was verified displaying `Enrolled: 451` separately on both `NCT00255151` and `NCT00255164` while stripping `detailedDescription`, creating a `451 + 451 = 902` double-counting hazard.
- **`DK-18` (`NCT02365649`, AbbVie CELEST)**: Exact SAS PROC FREQ normal-approximation Wald CI (`1/3` vs `1/1`, zero variance in `1/1` arm, clamped to `[13.3, 100.0]`) paired with exact Fisher fallback (`p = 1.000`), verbatim per `estimateComment` and `pValueComment`.
- **`DK-23` (`NCT03096418`, UW-Madison)**: Initial `24`-pt phase completed and posted Oct 2023, then reopened May 2024 under NIH R01 (`1R01CA284747-01A1`) to enroll `50` participants.

### Killed Wave 1 Artifacts (`5/32` — `KILLED_ARTIFACT`) & 9 Regression Fixes Locked in Wave 3

Every Wave 1 parser blind spot exposed by Wave 2 red-teaming and verification has been patched in `src/ct_verify/` and locked with regression tests in [`tests/test_wave2_regressions.py`](tests/test_wave2_regressions.py) (`28/28` `pytest` passing):

| # | Originating Case | Wave 1 Defect | Wave 3 Fix (`src/ct_verify/`) |
| --- | --- | --- | --- |
| 1 | `DK-04` (`KILLED`) | `_N_RE` missed `"of 35,533 men"` and matched inline HR/CI event counts (`; n = 473`) | [`xref/pubmed_audit.py`](src/ct_verify/xref/pubmed_audit.py): `extract_abstract_sample_sizes()` matches `"of N men"` and strips HR/CI parentheticals |
| 2 | `DK-09` (`KILLED`) | Unscoped abstract `P<0.001` matcher flagged safety AE p-values against null primary endpoints | [`xref/pubmed_audit.py`](src/ct_verify/xref/pubmed_audit.py): `has_scoped_primary_p_contradiction()` scopes to `"primary"` sentences & suppresses verbatim registry matches |
| 3 | `DK-02` | `pubmed_audit.py` ignored API v2 `ref.retractions` auto-sync field | [`xref/pubmed_audit.py`](src/ct_verify/xref/pubmed_audit.py): records `ctgov_ref_retractions_synced` separately from unamended `resultsSection` |
| 4 | `DK-07` (`KILLED`) | `_check_sex_partition` tested `dyad_re` only on single group title (`Total`) | [`invariants/inv_base.py`](src/ct_verify/invariants/inv_base.py): skips `TOTAL_GROUP_RE` rows and checks all sibling group titles + `eligibilityCriteria` |
| 5 | `DK-25`, `DK-26` (`KILLED`) | `outcome_table_fingerprint` stripped labels/zeros, colliding `['1|||']*7` across unrelated trials | [`invariants/inv_dup.py`](src/ct_verify/invariants/inv_dup.py): hashes `paramType` + `unitOfMeasure` + title prefix, requiring `≥8` rows and `≥4` high-entropy values |
| 6 | `DK-12`, `DK-20` | `inv_temp.py` read uppercase `studyFirstSubmitQCDate` / `resultsFirstSubmitQCDate` (missing API v2 mixed-case `Qc`) | [`invariants/inv_temp.py`](src/ct_verify/invariants/inv_temp.py): reads `studyFirstSubmitQcDate` / `resultsFirstSubmitQcDate` with fallback |
| 7 | `DK-18`, `DK-22`, `DK-32` | `inv_stat.py` missed dropped decimal points (`'-0141'`), emitted duplicate null-crossing on inverted CIs, hardcoded `'positive_ratio_scale'` on RD, and lacked Wald/PROC FREQ guards | [`logic/intervals.py`](src/ct_verify/logic/intervals.py) & [`invariants/inv_stat.py`](src/ct_verify/invariants/inv_stat.py): `is_probable_dropped_decimal_point()`, `dropped_decimal_point_in_numeric`, `else:` gating, `'difference_scale'`, Wald/clamped-RD guards |
| 8 | `DK-01`, `DK-10` | `inv_ae.py` omitted sequential epoch suffixes & tied `numAffected` sum to `numAtRisk` presence | [`invariants/inv_ae.py`](src/ct_verify/invariants/inv_ae.py): decoupled `numAffected` summation from `numAtRisk`; expanded `_ae_skip_group_re` with sequential dosing/follow-up epochs |
| 9 | `DK-03` | `smt_flow.py` summed external Historical Control arms into `STARTED ≤ EnrollmentCount` | [`logic/smt_flow.py`](src/ct_verify/logic/smt_flow.py): added `EXTERNAL_CONTROL_RE` excluding explicitly labeled historical/external control comparator arms |

---

## Corpus-Wide Prevalence Summary (Wave 1 Snapshot `2026-12-22T10:00:05`)

Exact counts from [`data/prevalence_summary.json`](data/prevalence_summary.json) across `617,293` protocol records, `81,585` results records (`81,382` with AE modules), and `786` PubMed-audited studies:

| Invariant | Sub-Rule | Proof Backing | Witnesses | Unique NCTs | Denominator | Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `INV-FLOW` | `started_exceeds_actual_enrollment` | `Z3_SMT_UNSAT` | 889 | 889 | 81,585 | 1.090% |
| `INV-FLOW` | `cross_period_resurrection` | `Z3_SMT_UNSAT` | 845 | 607 | 81,585 | 0.744% |
| `INV-FLOW` | `dropwithdraw_exceeds_not_completed` | `Z3_SMT_UNSAT` | 5 | 3 | 81,585 | 0.004% |
| `INV-BASE` | `age_above_eligibility_max` | `EXACT_ARITHMETIC` | 512 | 267 | 81,585 | 0.327% |
| `INV-BASE` | `sex_eligibility_contradiction` | `EXACT_ARITHMETIC` | 354 | 152 | 81,585 | 0.186% |
| `INV-BASE` | `age_below_eligibility_min` | `EXACT_ARITHMETIC` | 197 | 98 | 81,585 | 0.120% |
| `INV-STAT` | `negative_ratio_estimate` | `EXACT_ARITHMETIC` | 102 | 47 | 81,585 | 0.058% |
| `INV-STAT` | `pvalue_out_of_domain` | `EXACT_ARITHMETIC` | 75 | 53 | 81,585 | 0.065% |
| `INV-AE` | `frechet_upper_bound_violated` | `EXACT_ARITHMETIC` | 28 | 26 | 81,382 | 0.032% |
| `INV-BASE` | `sex_partition_sum_exceeds_denom` | `EXACT_ARITHMETIC` | 21 | 21 | 81,585 | 0.026% |
| `INV-BASE` | `grim_percentage_infeasible` | `EXACT_ARITHMETIC` | 19 | 9 | 81,585 | 0.011% |
| `INV-AE` | `event_group_affected_exceeds_at_risk` | `EXACT_ARITHMETIC` | 6 | 3 | 81,382 | 0.004% |
| `INV-BASE` | `sex_partition_sum_below_denom` | `EXACT_ARITHMETIC` | 3 | 3 | 81,585 | 0.004% |
| `INV-STAT` | `locale_decimal_comma_in_numeric` | `EXACT_ARITHMETIC` | 3 | 3 | 81,585 | 0.004% |
| `INV-BASE` | `percentage_out_of_domain` | `EXACT_ARITHMETIC` | 1 | 1 | 81,585 | 0.001% |
| `INV-STAT` | `ci_inverted_bounds` | `EXACT_ARITHMETIC` | 1 | 1 | 81,585 | 0.001% |
| `INV-SCHEMA` | `study_post_before_submit` | `INTERVAL_ORDER` | 50 | 50 | 617,293 | 0.008% |
| `INV-SCHEMA` | `results_post_before_submit` | `INTERVAL_ORDER` | 17 | 17 | 617,293 | 0.003% |
| `INV-TEMP` | `recruiting_with_posted_results` | `INTERVAL_ORDER` | 10 | 10 | 617,293 | 0.002% |
| `INV-TEMP` | `date_before_1950` | `INTERVAL_ORDER` | 9 | 5 | 617,293 | 0.001% |
| `INV-TEMP` | `primary_completion_after_completion` | `INTERVAL_ORDER` | 9 | 9 | 617,293 | 0.001% |
| `INV-TEMP` | `results_submitted_before_start` | `INTERVAL_ORDER` | 4 | 4 | 617,293 | 0.001% |
| `INV-TEMP` | `withdrawn_with_nonzero_enrollment` | `INTERVAL_ORDER` | 4 | 4 | 617,293 | 0.001% |
| `INV-TEMP` | `start_after_primary_completion` | `INTERVAL_ORDER` | 1 | 1 | 617,293 | <0.001% |
| `INV-STAT` | `binary_2x2_pvalue_mismatch` | `STAT_REDERIVATION` | 48 | 32 | 81,585 | 0.039% |
| `INV-STAT` | `ci_excludes_null_but_nonsig_p` | `STAT_REDERIVATION` | 34 | 25 | 81,585 | 0.031% |
| `INV-STAT` | `ci_spans_null_but_sig_p` | `STAT_REDERIVATION` | 9 | 4 | 81,585 | 0.005% |
| `INV-AE` | `deaths_exceed_serious_affected` | `HEURISTIC_SCREEN` | 10,365 | 5,331 | 81,382 | 6.551% |
| `INV-AE` | `ae_at_risk_far_exceeds_enrollment` | `HEURISTIC_SCREEN` | 584 | 584 | 81,382 | 0.718% |
| `INV-XREF-PUB` | `sample_size_2x_mismatch` | `HEURISTIC_SCREEN` | 127 | 114 | 786 | 14.504% |
| `INV-SCHEMA` | `implausible_enrollment_gt_10m` | `HEURISTIC_SCREEN` | 63 | 63 | 617,293 | 0.010% |
| `INV-DUP` | `outcome_table_exact_clone` | `HEURISTIC_SCREEN` | 56 | 56 | 81,585 | 0.069% |
| `INV-DUP` | `ae_table_exact_clone` | `HEURISTIC_SCREEN` | 15 | 15 | 81,585 | 0.018% |
| `INV-XREF-PUB` | `primary_p_vs_abstract_sig` | `HEURISTIC_SCREEN` | 5 | 5 | 786 | 0.636% |
| `INV-XREF-PUB` | `retracted_result_publication` | `HEURISTIC_SCREEN` | 1 | 1 | 786 | 0.127% |

---

## Reproducibility & Independent Verification

```bash
# 1. Run full unit + Wave 2 regression test suite (28 tests)
uv run pytest -v

# 2. Validate all 32 machine-checked Wave 2 verdicts against schemas/verdict.schema.json
uv run python scripts/validate_verdicts.py --require-complete --require-verified

# 3. Replay standalone Z3 SMT-LIB2 proofs (witnesses/INV-FLOW-000890.smt2 & INV-FLOW-001483.smt2)
uv run python scripts/verify_witness.py --docket data/docket.json --limit 32

# 4. Optional: replay against live ClinicalTrials.gov API v2
uv run python scripts/verify_witness.py --docket data/docket.json --limit 32 --live

# 5. Rebuild static explorer data bundle & deploy to Cloudflare Workers Static Assets
uv run python scripts/build_site_data.py
npx wrangler deploy
```

---

## Verified Key References & Sources

- **ClinicalTrials.gov API v2 & Definitions**: https://clinicaltrials.gov/data-api/about-api/study-data-structure | https://clinicaltrials.gov/policy/protocol-definitions | https://clinicaltrials.gov/policy/results-definitions | https://clinicaltrials.gov/submit-studies/prs-help/results-quality-control-review-criteria
- **DK-02 (KYOTO HEART Contamination)**: `PMID 19723695` (https://pubmed.ncbi.nlm.nih.gov/19723695/) | Retraction `PMID 23376450` (`doi:10.1093/eurheartj/eht030`, https://academic.oup.com/eurheartj/article/34/14/1023/473163) | `PMID 31099864` (https://pubmed.ncbi.nlm.nih.gov/31099864/) | `PMC7175553` (https://pmc.ncbi.nlm.nih.gov/articles/PMC7175553/) | `PMC10267569` (https://pmc.ncbi.nlm.nih.gov/articles/PMC10267569/) | `PMC7114815` (https://pmc.ncbi.nlm.nih.gov/articles/PMC7114815/) | `PMC4039330` (https://pmc.ncbi.nlm.nih.gov/articles/PMC4039330/) | `PMID 39557832` (https://pubmed.ncbi.nlm.nih.gov/39557832/) | `ncbi/TrialGPT-Criterion-Annotations` (https://huggingface.co/datasets/ncbi/TrialGPT-Criterion-Annotations) | `arXiv:2402.14151` (https://arxiv.org/abs/2402.14151) | `mteb/BIRCO-ClinicalTrial-Test` (https://huggingface.co/datasets/mteb/BIRCO-ClinicalTrial-Test)
- **DK-15 (CytoDyn FDA Pre-Notice)**: FDA `CDER-2025-122` (https://www.fda.gov/media/186197/download)
- **Primary Trial & Audit Publications Verified**: `PMID 30772070` / `29317118` (`DK-03`), `PMID 19066370` / `21990298` (`DK-04`), `PMID 28525302` / `PMC8210385` / `PMC7438813` (`DK-05`), `PMID 28116776` / `PMC6503446` (`DK-06`), `PMID 23949801` / `PMC3810077` (`DK-08`), `PMID 36516076` (`DK-09`), `PMID 20427088` (`DK-10`), `PMC6739647` (`DK-11`), `PMC6591874` (`DK-12`/`DK-20`), `PMID 19681809` (`DK-13`), `PMID 23428214` (`DK-14`), `PMID 33567193` / `PMC8367093` (`DK-16`), `PMID 34330770` (`DK-17`), `PMID 32044319` (`DK-18`), `PMC3444370` / `PMID 19801853` (`DK-19`), `PMID 23986162` / `PMC4617780` (`DK-20`), `PMID 19901116` (`DK-21`), Chakkola et al. `doi:10.70034/ijmedph.2025.4.496` (`DK-22`), `PMID 34516829` / `PMC8612166` (`DK-23`), `PMID 24740528` (`DK-24`), `PMC12956928` (`DK-27`), `PMC12200015` / `PMID 20108851` (`DK-28`), `PMC7347011` (`DK-29`), MDedge `36218` (`DK-30`), `PMC7282856` (`DK-31`), `PMC10872217` / `doi:10.1097/CO9.0000000000000027` (`DK-32`). Full structured citations and verbatim evidence live in [`verdicts/DK-01.json`](verdicts/DK-01.json)–[`verdicts/DK-32.json`](verdicts/DK-32.json).
