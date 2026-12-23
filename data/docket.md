# ct-verify — Wave 1 Investigation Docket

- **Snapshot (`dataTimestamp`)**: `2026-12-22T10:00:05` (consistent=True)
- **Pass A (Protocol-level)**: 617,293 studies
- **Pass B (Full `resultsSection`)**: 81,585 studies

## Provenance Tier Breakdown (Never Blended)

> **Provenance Note**: Wave 1 emits automated candidates across distinct verification methods. Only `Z3_SMT_UNSAT` rows are backed by an SMT solver (`QF_LIA` `unsat` + minimal core; top 300 + docket entries exported as standalone `witnesses/*.smt2`), and even an SMT `unsat` proves contradiction *under the modeled conservation axioms*, requiring Wave 2 protocol red-teaming.

| Provenance Tier | Witness Count | Description |
| --- | ---: | --- |
| `Z3_SMT_UNSAT` | 1,739 | Z3 `QF_LIA` solver `unsat` + minimal core (top 300 + docket serialized to `witnesses/*.smt2`) |
| `EXACT_ARITHMETIC` + `INTERVAL_ORDER` + `STAT_REDERIVATION` | 1,517 | Deterministic Python / `Fraction` / `DateInterval` / SciPy checks (no `.smt2`) |
| `HEURISTIC_SCREEN` | 11,216 | Soft anomaly screens (`deaths_exceed_serious_affected`, clone hashes, PubMed regex screens) |

## Corpus-Wide Prevalence Summary

| Invariant | Sub-Rule | Proof Backing | Witnesses | Unique NCTs | Denominator | Rate |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| `INV-AE` | `ae_at_risk_far_exceeds_enrollment` | `HEURISTIC_SCREEN` | 584 | 584 | 81,382 | 0.718% |
| `INV-AE` | `deaths_exceed_serious_affected` | `HEURISTIC_SCREEN` | 10,365 | 5,331 | 81,382 | 6.551% |
| `INV-AE` | `event_group_affected_exceeds_at_risk` | `EXACT_ARITHMETIC` | 6 | 3 | 81,382 | 0.004% |
| `INV-AE` | `frechet_upper_bound_violated` | `EXACT_ARITHMETIC` | 28 | 26 | 81,382 | 0.032% |
| `INV-BASE` | `age_above_eligibility_max` | `EXACT_ARITHMETIC` | 512 | 267 | 81,585 | 0.327% |
| `INV-BASE` | `age_below_eligibility_min` | `EXACT_ARITHMETIC` | 197 | 98 | 81,585 | 0.120% |
| `INV-BASE` | `grim_percentage_infeasible` | `EXACT_ARITHMETIC` | 19 | 9 | 81,585 | 0.011% |
| `INV-BASE` | `percentage_out_of_domain` | `EXACT_ARITHMETIC` | 1 | 1 | 81,585 | 0.001% |
| `INV-BASE` | `sex_eligibility_contradiction` | `EXACT_ARITHMETIC` | 354 | 152 | 81,585 | 0.186% |
| `INV-BASE` | `sex_partition_sum_below_denom` | `EXACT_ARITHMETIC` | 3 | 3 | 81,585 | 0.004% |
| `INV-BASE` | `sex_partition_sum_exceeds_denom` | `EXACT_ARITHMETIC` | 21 | 21 | 81,585 | 0.026% |
| `INV-DUP` | `ae_table_exact_clone` | `HEURISTIC_SCREEN` | 15 | 15 | 81,585 | 0.018% |
| `INV-DUP` | `outcome_table_exact_clone` | `HEURISTIC_SCREEN` | 56 | 56 | 81,585 | 0.069% |
| `INV-FLOW` | `cross_period_resurrection` | `Z3_SMT_UNSAT` | 845 | 607 | 81,585 | 0.744% |
| `INV-FLOW` | `dropwithdraw_exceeds_not_completed` | `Z3_SMT_UNSAT` | 5 | 3 | 81,585 | 0.004% |
| `INV-FLOW` | `started_exceeds_actual_enrollment` | `Z3_SMT_UNSAT` | 889 | 889 | 81,585 | 1.090% |
| `INV-SCHEMA` | `implausible_enrollment_gt_10m` | `HEURISTIC_SCREEN` | 63 | 63 | 617,293 | 0.010% |
| `INV-SCHEMA` | `results_post_before_submit` | `INTERVAL_ORDER` | 17 | 17 | 617,293 | 0.003% |
| `INV-SCHEMA` | `study_post_before_submit` | `INTERVAL_ORDER` | 50 | 50 | 617,293 | 0.008% |
| `INV-STAT` | `binary_2x2_pvalue_mismatch` | `STAT_REDERIVATION` | 48 | 32 | 81,585 | 0.039% |
| `INV-STAT` | `ci_excludes_null_but_nonsig_p` | `STAT_REDERIVATION` | 34 | 25 | 81,585 | 0.031% |
| `INV-STAT` | `ci_inverted_bounds` | `EXACT_ARITHMETIC` | 1 | 1 | 81,585 | 0.001% |
| `INV-STAT` | `ci_spans_null_but_sig_p` | `STAT_REDERIVATION` | 9 | 4 | 81,585 | 0.005% |
| `INV-STAT` | `locale_decimal_comma_in_numeric` | `EXACT_ARITHMETIC` | 3 | 3 | 81,585 | 0.004% |
| `INV-STAT` | `negative_ratio_estimate` | `EXACT_ARITHMETIC` | 102 | 47 | 81,585 | 0.058% |
| `INV-STAT` | `pvalue_out_of_domain` | `EXACT_ARITHMETIC` | 75 | 53 | 81,585 | 0.065% |
| `INV-TEMP` | `date_before_1950` | `INTERVAL_ORDER` | 9 | 5 | 617,293 | 0.001% |
| `INV-TEMP` | `primary_completion_after_completion` | `INTERVAL_ORDER` | 9 | 9 | 617,293 | 0.002% |
| `INV-TEMP` | `recruiting_with_posted_results` | `INTERVAL_ORDER` | 10 | 10 | 617,293 | 0.002% |
| `INV-TEMP` | `results_submitted_before_start` | `INTERVAL_ORDER` | 4 | 4 | 617,293 | 0.001% |
| `INV-TEMP` | `start_after_primary_completion` | `INTERVAL_ORDER` | 1 | 1 | 617,293 | 0.000% |
| `INV-TEMP` | `withdrawn_with_nonzero_enrollment` | `INTERVAL_ORDER` | 4 | 4 | 617,293 | 0.001% |
| `INV-XREF-PUB` | `primary_p_vs_abstract_sig` | `HEURISTIC_SCREEN` | 5 | 5 | 786 | 0.636% |
| `INV-XREF-PUB` | `retracted_result_publication` | `HEURISTIC_SCREEN` | 1 | 1 | 786 | 0.127% |
| `INV-XREF-PUB` | `sample_size_2x_mismatch` | `HEURISTIC_SCREEN` | 127 | 114 | 786 | 14.504% |

## Ranked Investigation Docket (32 Entries)

| ID | Score | Type | Proof Backing | Invariant | Sub-Rule | NCT(s) | PMIDs | Summary |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |
| `DK-01` | 92.6 | cluster | `HEURISTIC_SCREEN` | `INV-AE` | `ae_at_risk_far_exceeds_enrollment` | NCT00205803, NCT00365300, NCT00366340 (+7) | — | [lead_sponsor] Wyeth is now a wholly owned subsidiary of Pfi: 19/89 fail ae_at_risk_far_exceeds_enrollment |
| `DK-02` | 87.3 | single_witness | `HEURISTIC_SCREEN` | `INV-XREF-PUB` | `retracted_result_publication` | NCT00149227 | 19723695 | NCT00149227 (retracted_result_publication): ClinicalTrials.gov NCT00149227 cites PMID 19723695 as type=RESULT, which is flagged RETRACTED or Expression of Conc |
| `DK-03` | 86.5 | single_witness | `Z3_SMT_UNSAT (.smt2)` | `INV-FLOW` | `started_exceeds_actual_enrollment` | NCT02100631 | 30772070 | NCT02100631 (started_exceeds_actual_enrollment): Sum of Period 0 STARTED across 3 arms is 3086, exceeding ACTUAL EnrollmentCount=398 by +2688 (675.4%). |
| `DK-04` | 85.8 | single_witness | `HEURISTIC_SCREEN` | `INV-XREF-PUB` | `sample_size_2x_mismatch` | NCT00006392 | 19066370, 21990298 | NCT00006392 (sample_size_2x_mismatch): NCT00006392 lists ACTUAL EnrollmentCount=35533, whereas linked RESULT PMID 19066370 mentions N=[416, 432, 437, 473] |
| `DK-05` | 84.5 | single_witness | `EXACT_ARITHMETIC` | `INV-STAT` | `pvalue_out_of_domain` | NCT01620528 | 28525302 | NCT01620528 (pvalue_out_of_domain): Outcome 'Percent Change From Baseline to Month 2 in Mean Pain Score for DYS' reports impossible pValue='-30.79' out |
| `DK-06` | 82.5 | single_witness | `EXACT_ARITHMETIC` | `INV-STAT` | `negative_ratio_estimate` | NCT01958671 | 28116776 | NCT01958671 (negative_ratio_estimate): Outcome 'Change From Baseline in DBP at Week 26' reports negative Odds Ratio (OR)=-1.80 (likely mislabeled differen |
| `DK-07` | 81.6 | single_witness | `EXACT_ARITHMETIC` | `INV-BASE` | `sex_eligibility_contradiction` | NCT05705440 | — | NCT05705440 (sex_eligibility_contradiction): Trial restricted eligibility.sex='FEMALE', yet baseline arm BG004 reports 202 male participants. |
| `DK-08` | 81.0 | cluster | `HEURISTIC_SCREEN` | `INV-DUP` | `ae_table_exact_clone` | NCT00567398, NCT00567489, NCT01219959 | — | [fingerprint] e8ea3fbabbc17e500c8449a7: 3/? fail ae_table_exact_clone |
| `DK-09` | 80.2 | single_witness | `HEURISTIC_SCREEN` | `INV-XREF-PUB` | `primary_p_vs_abstract_sig` | NCT02185417 | 36516076, 37656456 | NCT02185417 (primary_p_vs_abstract_sig): NCT02185417 single primary outcome reports p=0.45, yet linked RESULT PMID 36516076 cites ['<0.001'] (verify primary |
| `DK-10` | 80.1 | single_witness | `EXACT_ARITHMETIC` | `INV-AE` | `frechet_upper_bound_violated` | NCT00444600 | 20427088, 22999634 | NCT00444600 (frechet_upper_bound_violated): Frechet upper-bound violation in arm EG001: seriousNumAffected=46 exceeds the sum of all listed seriousEvent terms  |
| `DK-11` | 80.0 | single_witness | `STAT_REDERIVATION` | `INV-STAT` | `binary_2x2_pvalue_mismatch` | NCT03652688 | 31495379 | NCT03652688 (binary_2x2_pvalue_mismatch): 2x2 table [[151, 239], [189, 240]] yields p in [0.1215, 0.1396] (Fisher=0.136), contradicting reported pValue='.035 |
| `DK-12` | 79.6 | single_witness | `INTERVAL_ORDER` | `INV-SCHEMA` | `study_post_before_submit` | NCT00074490 | 23426943 | NCT00074490 (study_post_before_submit): NLM pipeline anomaly: StudyFirstPostDate (2003-12-15) < StudyFirstSubmitDate (2006-06-19) by 917d. |
| `DK-13` | 79.4 | cluster | `HEURISTIC_SCREEN` | `INV-DUP` | `ae_table_exact_clone` | NCT00255151, NCT00255164 | 19681809 | [fingerprint] 53672a73be43ecab6582a2c7: 2/? fail ae_table_exact_clone |
| `DK-14` | 78.7 | single_witness | `EXACT_ARITHMETIC` | `INV-AE` | `frechet_upper_bound_violated` | NCT00326196 | 23428214 | NCT00326196 (frechet_upper_bound_violated): Frechet upper-bound violation in arm EG000: seriousNumAffected=23 exceeds the sum of all listed seriousEvent terms  |
| `DK-15` | 77.3 | single_witness | `Z3_SMT_UNSAT (.smt2)` | `INV-FLOW` | `dropwithdraw_exceeds_not_completed` | NCT04347239 | — | NCT04347239 (dropwithdraw_exceeds_not_completed): Period 0 arm FG002: single withdrawal reason 'Pt randomized to study but withdrew consent before treatment with inv |
| `DK-16` | 77.3 | single_witness | `STAT_REDERIVATION` | `INV-STAT` | `binary_2x2_pvalue_mismatch` | NCT01436357 | — | NCT01436357 (binary_2x2_pvalue_mismatch): 2x2 table [[0, 274], [0, 272]] yields p in [1, 1] (Fisher=1), contradicting reported pValue='0.00' (method='Fisher  |
| `DK-17` | 77.2 | single_witness | `STAT_REDERIVATION` | `INV-STAT` | `ci_excludes_null_but_nonsig_p` | NCT01683331 | — | NCT01683331 (ci_excludes_null_but_nonsig_p): 95% CI [1.01, 1.06] strictly excludes null=1, yet reported pValue=0.87 (>0.08). |
| `DK-18` | 77.1 | single_witness | `STAT_REDERIVATION` | `INV-STAT` | `ci_excludes_null_but_nonsig_p` | NCT02365649 | — | NCT02365649 (ci_excludes_null_but_nonsig_p): 95% CI [13.3, 100.0] strictly excludes null=0, yet reported pValue=1.000 (>0.08). |
| `DK-19` | 77.0 | single_witness | `EXACT_ARITHMETIC` | `INV-AE` | `event_group_affected_exceeds_at_risk` | NCT00329160 | — | NCT00329160 (event_group_affected_exceeds_at_risk): AE summary arm EG000: otherNumAffected=588 > otherNumAtRisk=214. |
| `DK-20` | 76.7 | single_witness | `INTERVAL_ORDER` | `INV-SCHEMA` | `results_post_before_submit` | NCT00521339 | 23986162 | NCT00521339 (results_post_before_submit): NLM pipeline anomaly: ResultsFirstPostDate (2010-05-27) < ResultsFirstSubmitDate (2014-10-14) by 1601d. |
| `DK-21` | 76.4 | single_witness | `EXACT_ARITHMETIC` | `INV-AE` | `event_group_affected_exceeds_at_risk` | NCT00264004 | — | NCT00264004 (event_group_affected_exceeds_at_risk): AE summary arm EG000: otherNumAffected=31 > otherNumAtRisk=28. |
| `DK-22` | 75.9 | single_witness | `EXACT_ARITHMETIC` | `INV-STAT` | `ci_inverted_bounds` | NCT00690326 | 17249253, 16103523 | NCT00690326 (ci_inverted_bounds): Outcome 'Glycosylated Haemoglobin(HbA1c)' has inverted CI [0.3049, -0.3881]. |
| `DK-23` | 75.8 | single_witness | `INTERVAL_ORDER` | `INV-TEMP` | `recruiting_with_posted_results` | NCT03096418 | 34516829 | NCT03096418 (recruiting_with_posted_results): Study reports overallStatus=RECRUITING yet already has posted results (resultsFirstPostDate=2023-10-13). |
| `DK-24` | 74.5 | single_witness | `EXACT_ARITHMETIC` | `INV-BASE` | `percentage_out_of_domain` | NCT00749203 | — | NCT00749203 (percentage_out_of_domain): Baseline 'Percentage Unemployed' reports impossible percentage 123.7% in arm BG002 (N=41). |
| `DK-25` | 74.0 | cluster | `HEURISTIC_SCREEN` | `INV-DUP` | `outcome_table_exact_clone` | NCT01833520, NCT03983668, NCT04631029 | — | [fingerprint] 6e79dd182014f3e57c5798a3: 3/? fail outcome_table_exact_clone |
| `DK-26` | 73.1 | cluster | `HEURISTIC_SCREEN` | `INV-DUP` | `outcome_table_exact_clone` | NCT01275664, NCT01358331, NCT01570348 (+1) | — | [fingerprint] 4e2f9de681cb58d98e1dea6c: 4/? fail outcome_table_exact_clone |
| `DK-27` | 70.4 | cluster | `HEURISTIC_SCREEN` | `INV-DUP` | `ae_table_exact_clone` | NCT03074643, NCT03819478 | — | [fingerprint] af4577b25a4edb46f151832a: 2/? fail ae_table_exact_clone |
| `DK-28` | 70.1 | single_witness | `INTERVAL_ORDER` | `INV-TEMP` | `results_submitted_before_start` | NCT04701814 | 20108851 | NCT04701814 (results_submitted_before_start): Results submitted (2021-01-08) strictly BEFORE StartDate (2021-05-05) by >= 117 days. |
| `DK-29` | 69.1 | single_witness | `EXACT_ARITHMETIC` | `INV-BASE` | `grim_percentage_infeasible` | NCT03092791 | — | NCT03092791 (grim_percentage_infeasible): Baseline 'Baseline Seropositivity' () reports 90.0% for N=27 in arm BG002; no integer k yields this value even with |
| `DK-30` | 67.5 | single_witness | `INTERVAL_ORDER` | `INV-TEMP` | `withdrawn_with_nonzero_enrollment` | NCT01202513 | — | NCT01202513 (withdrawn_with_nonzero_enrollment): Study is WITHDRAWN (defined as 0 enrolled) yet lists ACTUAL enrollmentInfo={'count': 20, 'type': 'ACTUAL'}. |
| `DK-31` | 62.4 | single_witness | `EXACT_ARITHMETIC` | `INV-STAT` | `locale_decimal_comma_in_numeric` | NCT02831998 | — | NCT02831998 (locale_decimal_comma_in_numeric): Outcome 'Bacterial Reduction' encodes paramValue='-0,052' with a European decimal comma while CI uses dots [-0.188, |
| `DK-32` | 61.5 | single_witness | `EXACT_ARITHMETIC` | `INV-STAT` | `locale_decimal_comma_in_numeric` | NCT02717507 | — | NCT02717507 (locale_decimal_comma_in_numeric): Outcome 'Average Left Ventricular End-diastolic Dimension' encodes paramValue='-0,083' with a European decimal comm |
