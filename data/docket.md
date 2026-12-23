# ct-verify — Wave 1 Investigation Docket

- **Snapshot (`dataTimestamp`)**: `2026-12-22T10:00:05` (consistent=True)
- **Pass A (Protocol-level)**: 617,293 studies
- **Pass B (Full `resultsSection`)**: 81,585 studies
- **Total Witnesses Emitted**: 14,990

## Corpus-Wide Prevalence Summary

| Invariant | Sub-Rule | Witnesses | Unique NCTs | Denominator | Rate |
| --- | --- | ---: | ---: | ---: | ---: |
| `INV-AE` | `ae_at_risk_far_exceeds_enrollment` | 584 | 584 | 81,382 | 0.718% |
| `INV-AE` | `deaths_exceed_serious_affected` | 10,365 | 5,331 | 81,382 | 6.551% |
| `INV-AE` | `event_group_affected_exceeds_at_risk` | 6 | 3 | 81,382 | 0.004% |
| `INV-AE` | `frechet_upper_bound_violated` | 28 | 26 | 81,382 | 0.032% |
| `INV-BASE` | `age_above_eligibility_max` | 512 | 267 | 81,585 | 0.327% |
| `INV-BASE` | `age_below_eligibility_min` | 197 | 98 | 81,585 | 0.120% |
| `INV-BASE` | `grim_percentage_infeasible` | 19 | 9 | 81,585 | 0.011% |
| `INV-BASE` | `percentage_out_of_domain` | 1 | 1 | 81,585 | 0.001% |
| `INV-BASE` | `sex_eligibility_contradiction` | 456 | 181 | 81,585 | 0.222% |
| `INV-BASE` | `sex_partition_sum_below_denom` | 3 | 3 | 81,585 | 0.004% |
| `INV-BASE` | `sex_partition_sum_exceeds_denom` | 21 | 21 | 81,585 | 0.026% |
| `INV-DUP` | `ae_table_exact_clone` | 15 | 15 | 81,585 | 0.018% |
| `INV-DUP` | `outcome_table_exact_clone` | 56 | 56 | 81,585 | 0.069% |
| `INV-FLOW` | `cross_period_resurrection` | 900 | 658 | 81,585 | 0.806% |
| `INV-FLOW` | `dropwithdraw_exceeds_not_completed` | 5 | 3 | 81,585 | 0.004% |
| `INV-FLOW` | `started_exceeds_actual_enrollment` | 956 | 956 | 81,585 | 1.172% |
| `INV-SCHEMA` | `implausible_enrollment_gt_10m` | 63 | 63 | 617,293 | 0.010% |
| `INV-SCHEMA` | `results_post_before_submit` | 17 | 17 | 617,293 | 0.003% |
| `INV-SCHEMA` | `study_post_before_submit` | 50 | 50 | 617,293 | 0.008% |
| `INV-STAT` | `binary_2x2_pvalue_mismatch` | 49 | 33 | 81,585 | 0.040% |
| `INV-STAT` | `ci_excludes_null_but_nonsig_p` | 47 | 30 | 81,585 | 0.037% |
| `INV-STAT` | `ci_inverted_bounds` | 1 | 1 | 81,585 | 0.001% |
| `INV-STAT` | `ci_spans_null_but_sig_p` | 9 | 4 | 81,585 | 0.005% |
| `INV-STAT` | `estimate_outside_ci` | 2 | 2 | 81,585 | 0.003% |
| `INV-STAT` | `negative_ratio_estimate` | 159 | 84 | 81,585 | 0.103% |
| `INV-STAT` | `pvalue_out_of_domain` | 76 | 54 | 81,585 | 0.066% |
| `INV-TEMP` | `date_before_1950` | 9 | 5 | 617,293 | 0.001% |
| `INV-TEMP` | `primary_completion_after_completion` | 9 | 9 | 617,293 | 0.002% |
| `INV-TEMP` | `recruiting_with_posted_results` | 10 | 10 | 617,293 | 0.002% |
| `INV-TEMP` | `results_submitted_before_start` | 4 | 4 | 617,293 | 0.001% |
| `INV-TEMP` | `start_after_primary_completion` | 1 | 1 | 617,293 | 0.000% |
| `INV-TEMP` | `withdrawn_with_nonzero_enrollment` | 203 | 203 | 617,293 | 0.033% |
| `INV-XREF-PUB` | `primary_p_vs_abstract_sig` | 5 | 5 | 799 | 0.626% |
| `INV-XREF-PUB` | `retracted_result_publication` | 1 | 1 | 799 | 0.125% |
| `INV-XREF-PUB` | `sample_size_2x_mismatch` | 151 | 134 | 799 | 16.771% |

## Ranked Investigation Docket (32 Entries)

| ID | Score | Type | Invariant | Sub-Rule | NCT(s) | PMIDs | Summary |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| `DK-01` | 92.6 | cluster | `INV-AE` | `ae_at_risk_far_exceeds_enrollment` | NCT00205803, NCT00365300, NCT00366340 (+7) | — | [lead_sponsor] Wyeth is now a wholly owned subsidiary of Pfi: 19/89 fail ae_at_risk_far_exceeds_enrollment |
| `DK-02` | 87.3 | single_witness | `INV-XREF-PUB` | `retracted_result_publication` | NCT00149227 | 19723695 | NCT00149227 (retracted_result_publication): ClinicalTrials.gov NCT00149227 cites PMID 19723695 as type=RESULT, which is flagged RETRACTED or Expression of Conc |
| `DK-03` | 86.8 | single_witness | `INV-FLOW` | `started_exceeds_actual_enrollment` | NCT00490919 | 21945130 | NCT00490919 (started_exceeds_actual_enrollment): Sum of Period 0 STARTED across 3 arms is 1024, exceeding ACTUAL EnrollmentCount=539 by +485 (90.0%). |
| `DK-04` | 85.8 | single_witness | `INV-STAT` | `negative_ratio_estimate` | NCT00335452 | 20818903, 20818910 | NCT00335452 (negative_ratio_estimate): Outcome 'First Occurrence of CV Death / MI / Stroke - Interaction Clopidogrel Treatment Regimen and ASA Dose Level' |
| `DK-05` | 85.8 | single_witness | `INV-XREF-PUB` | `sample_size_2x_mismatch` | NCT00047385 | 21714641, 21248232 | NCT00047385 (sample_size_2x_mismatch): NCT00047385 lists ACTUAL EnrollmentCount=53454, whereas linked RESULT PMID 21119104 mentions N=[53] (>= 1008.6x div |
| `DK-06` | 84.5 | single_witness | `INV-STAT` | `pvalue_out_of_domain` | NCT01620528 | 28525302 | NCT01620528 (pvalue_out_of_domain): Outcome 'Percent Change From Baseline to Month 2 in Mean Pain Score for DYS' reports impossible pValue='-30.79' out |
| `DK-07` | 84.0 | single_witness | `INV-STAT` | `pvalue_out_of_domain` | NCT00286442 | 19125992, 19793357 | NCT00286442 (pvalue_out_of_domain): Outcome 'Change From Baseline in Fasting Proinsulin (Week 26).' reports impossible pValue='1.6' outside [0, 1]. |
| `DK-08` | 82.6 | single_witness | `INV-BASE` | `sex_eligibility_contradiction` | NCT04424316 | — | NCT04424316 (sex_eligibility_contradiction): Trial restricted eligibility.sex='FEMALE', yet baseline arm BG002 reports 1865 male participants. |
| `DK-09` | 82.1 | single_witness | `INV-STAT` | `binary_2x2_pvalue_mismatch` | NCT03182686 | 29910837 | NCT03182686 (binary_2x2_pvalue_mismatch): 2x2 table [[102, 42], [15, 9]] yields p in [0.4111, 0.5604] (Fisher=0.4734), contradicting reported pValue='<0.0001 |
| `DK-10` | 81.5 | single_witness | `INV-STAT` | `ci_excludes_null_but_nonsig_p` | NCT01818258 | 33464021 | NCT01818258 (ci_excludes_null_but_nonsig_p): 95% CI [-0.4, 0.5] strictly excludes null=1, yet reported pValue=0.89 (>0.08). |
| `DK-11` | 81.0 | cluster | `INV-DUP` | `ae_table_exact_clone` | NCT00567398, NCT00567489, NCT01219959 | — | [fingerprint] e8ea3fbabbc17e500c8449a7: 3/? fail ae_table_exact_clone |
| `DK-12` | 80.6 | cluster | `INV-DUP` | `outcome_table_exact_clone` | NCT00255151, NCT00255164 | 19681809 | [fingerprint] c7834e8b9aebbaa12791f901: 2/? fail outcome_table_exact_clone |
| `DK-13` | 80.2 | single_witness | `INV-XREF-PUB` | `primary_p_vs_abstract_sig` | NCT02185417 | 36516076, 37656456 | NCT02185417 (primary_p_vs_abstract_sig): NCT02185417 single primary outcome reports p=0.45, yet linked RESULT PMID 36516076 cites ['<0.001'] (verify primary |
| `DK-14` | 80.1 | single_witness | `INV-AE` | `frechet_upper_bound_violated` | NCT00444600 | 20427088, 22999634 | NCT00444600 (frechet_upper_bound_violated): Frechet upper-bound violation in arm EG001: seriousNumAffected=46 exceeds the sum of all listed seriousEvent terms  |
| `DK-15` | 80.0 | single_witness | `INV-STAT` | `binary_2x2_pvalue_mismatch` | NCT03652688 | 31495379 | NCT03652688 (binary_2x2_pvalue_mismatch): 2x2 table [[151, 239], [189, 240]] yields p in [0.1215, 0.1396] (Fisher=0.136), contradicting reported pValue='.035 |
| `DK-16` | 79.6 | single_witness | `INV-SCHEMA` | `study_post_before_submit` | NCT00074490 | 23426943 | NCT00074490 (study_post_before_submit): NLM pipeline anomaly: StudyFirstPostDate (2003-12-15) < StudyFirstSubmitDate (2006-06-19) by 917d. |
| `DK-17` | 79.4 | cluster | `INV-DUP` | `ae_table_exact_clone` | NCT00255151, NCT00255164 | 19681809 | [fingerprint] 53672a73be43ecab6582a2c7: 2/? fail ae_table_exact_clone |
| `DK-18` | 78.9 | single_witness | `INV-STAT` | `ci_excludes_null_but_nonsig_p` | NCT03351075 | 36637138, 36594663 | NCT03351075 (ci_excludes_null_but_nonsig_p): 95% CI [0.633, 1.449] strictly excludes null=0, yet reported pValue=0.8375 (>0.08). |
| `DK-19` | 78.7 | single_witness | `INV-AE` | `frechet_upper_bound_violated` | NCT00326196 | 23428214 | NCT00326196 (frechet_upper_bound_violated): Frechet upper-bound violation in arm EG000: seriousNumAffected=23 exceeds the sum of all listed seriousEvent terms  |
| `DK-20` | 78.5 | single_witness | `INV-STAT` | `estimate_outside_ci` | NCT02831998 | — | NCT02831998 (estimate_outside_ci): Outcome 'Bacterial Reduction' point estimate Median Difference (Final Values)=-0,052 falls outside its CI [-0.188,  |
| `DK-21` | 77.3 | single_witness | `INV-FLOW` | `dropwithdraw_exceeds_not_completed` | NCT04347239 | — | NCT04347239 (dropwithdraw_exceeds_not_completed): Period 0 arm FG002: single withdrawal reason 'Pt randomized to study but withdrew consent before treatment with inv |
| `DK-22` | 77.0 | single_witness | `INV-AE` | `event_group_affected_exceeds_at_risk` | NCT00329160 | — | NCT00329160 (event_group_affected_exceeds_at_risk): AE summary arm EG000: otherNumAffected=588 > otherNumAtRisk=214. |
| `DK-23` | 76.7 | single_witness | `INV-SCHEMA` | `results_post_before_submit` | NCT00521339 | 23986162 | NCT00521339 (results_post_before_submit): NLM pipeline anomaly: ResultsFirstPostDate (2010-05-27) < ResultsFirstSubmitDate (2014-10-14) by 1601d. |
| `DK-24` | 76.4 | single_witness | `INV-AE` | `event_group_affected_exceeds_at_risk` | NCT00264004 | — | NCT00264004 (event_group_affected_exceeds_at_risk): AE summary arm EG000: otherNumAffected=31 > otherNumAtRisk=28. |
| `DK-25` | 75.9 | single_witness | `INV-STAT` | `ci_inverted_bounds` | NCT00690326 | 17249253, 16103523 | NCT00690326 (ci_inverted_bounds): Outcome 'Glycosylated Haemoglobin(HbA1c)' has inverted CI [0.3049, -0.3881]. |
| `DK-26` | 75.8 | single_witness | `INV-TEMP` | `recruiting_with_posted_results` | NCT03096418 | 34516829 | NCT03096418 (recruiting_with_posted_results): Study reports overallStatus=RECRUITING yet already has posted results (resultsFirstPostDate=2023-10-13). |
| `DK-27` | 74.5 | single_witness | `INV-BASE` | `percentage_out_of_domain` | NCT00749203 | — | NCT00749203 (percentage_out_of_domain): Baseline 'Percentage Unemployed' reports impossible percentage 123.7% in arm BG002 (N=41). |
| `DK-28` | 70.6 | single_witness | `INV-STAT` | `estimate_outside_ci` | NCT01857362 | — | NCT01857362 (estimate_outside_ci): Outcome 'The Area Under the Serum Concentration vs. Time Profile During 72 Hours After Dose (AUC72h).' point estima |
| `DK-29` | 70.4 | cluster | `INV-DUP` | `ae_table_exact_clone` | NCT03074643, NCT03819478 | — | [fingerprint] af4577b25a4edb46f151832a: 2/? fail ae_table_exact_clone |
| `DK-30` | 70.1 | single_witness | `INV-TEMP` | `results_submitted_before_start` | NCT04701814 | 20108851 | NCT04701814 (results_submitted_before_start): Results submitted (2021-01-08) strictly BEFORE StartDate (2021-05-05) by >= 117 days. |
| `DK-31` | 69.1 | single_witness | `INV-BASE` | `grim_percentage_infeasible` | NCT03092791 | — | NCT03092791 (grim_percentage_infeasible): Baseline 'Baseline Seropositivity' () reports 90.0% for N=27 in arm BG002; no integer k yields this value even with |
| `DK-32` | 64.0 | cluster | `INV-TEMP` | `withdrawn_with_nonzero_enrollment` | NCT00148980, NCT00148993, NCT00149019 (+7) | — | [lead_sponsor] Hadassah Medical Organization: 16/11 fail withdrawn_with_nonzero_enrollment |
