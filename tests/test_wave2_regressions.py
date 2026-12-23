"""Regression tests for all 9 systemic Wave 1 bugs uncovered by Wave 2 red-team & verifier."""

from datetime import date

from ct_verify.invariants.inv_ae import check_inv_ae
from ct_verify.invariants.inv_base import check_inv_base
from ct_verify.invariants.inv_dup import outcome_table_fingerprint
from ct_verify.invariants.inv_stat import check_inv_stat
from ct_verify.invariants.inv_temp import check_inv_temp_and_schema
from ct_verify.logic.intervals import is_probable_dropped_decimal_point
from ct_verify.logic.smt_flow import check_study_flow_smt
from ct_verify.xref.pubmed_audit import extract_abstract_sample_sizes, has_scoped_primary_p_contradiction


def _idgen():
    c = {"n": 0}
    def fn(inv):
        c["n"] += 1
        return f"{inv}-{c['n']:04d}"
    return fn


def test_bug1_pubmed_select_sample_size_and_hr_parenthetical():
    """DK-04: 'of 35,533 men' extracted; HR parenthetical '; n = 473' ignored."""
    abstract = (
        "Design: Randomized placebo-controlled trial of 35,533 men from 427 sites. "
        "Results: Hazard ratios were 1.13 (99% CI, 0.95-1.35; n = 473) for vitamin E, "
        "1.04 (99% CI, 0.87-1.24; n = 432) for selenium, and 1.05 (99% CI, 0.88-1.25; n = 437)."
    )
    ns = extract_abstract_sample_sizes(abstract)
    assert 35533 in ns
    assert 473 not in ns and 432 not in ns and 437 not in ns


def test_bug2_pubmed_primary_p_scoping():
    """DK-09: Abstract matching registry P=0.45 with secondary hypokalemia P<0.001 must NOT trigger."""
    abstract = (
        "A primary-outcome event occurred in 702 patients in the chlorthalidone group (10.4%) "
        "and 675 in the hydrochlorothiazide group (10.0%) (hazard ratio, 1.04; 95% CI, 0.94 to 1.16; P=0.45). "
        "The incidence of hypokalemia was higher in the chlorthalidone group (6.0% vs. 4.4%, P<0.001)."
    )
    assert has_scoped_primary_p_contradiction(abstract, 0.45) == []

    # True primary-sentence contradiction without 0.45 present MUST still trigger
    contradictory = "The primary outcome strongly favored treatment (P<0.001)."
    assert has_scoped_primary_p_contradiction(contradictory, 0.45) == ["<0.001"]


def test_bug4_total_row_and_sibling_dyad_sex_guard():
    """DK-07: Total row BG004 summing sibling Infant arms in maternal RSV study must NOT flag."""
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT05705440", "briefTitle": "RSV MAT Study"},
            "eligibilityModule": {"sex": "FEMALE", "eligibilityCriteria": "Pregnant women and their infants"},
        },
        "resultsSection": {"baselineCharacteristicsModule": {
            "groups": [
                {"id": "BG000", "title": "RSV MAT Maternal"},
                {"id": "BG002", "title": "RSV MAT Infant"},
                {"id": "BG004", "title": "Total"},
            ],
            "denoms": [{"units": "Participants", "counts": [{"groupId": "BG004", "value": "500"}]}],
            "measures": [{
                "title": "Sex: Female, Male",
                "paramType": "COUNT_OF_PARTICIPANTS",
                "unitOfMeasure": "Participants",
                "classes": [{"categories": [
                    {"title": "Female", "measurements": [{"groupId": "BG004", "value": "298"}]},
                    {"title": "Male", "measurements": [{"groupId": "BG004", "value": "202"}]},
                ]}],
            }],
        }},
    }
    assert check_inv_base(study, "2026-12-22T10:00:05", _idgen()) == []


def test_bug5_outcome_fingerprint_rejects_low_entropy_small_ints():
    """DK-25 & DK-26: Pure small-integer multisets ['1|||']*7 or {1,2,3} must return None."""
    s_ones = {
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "DLT Count", "paramType": "COUNT_OF_PARTICIPANTS", "unitOfMeasure": "Participants",
            "classes": [{"categories": [{"measurements": [{"groupId": f"OG{i}", "value": "1"} for i in range(7)]}]}],
        }]}}
    }
    assert outcome_table_fingerprint(s_ones) is None


def test_bug6_mixed_case_qc_date_detected():
    """DK-20: CT.gov API v2 uses mixed-case studyFirstSubmitQcDate & resultsFirstSubmitQcDate."""
    study = {
        "hasResults": True,
        "protocolSection": {
            "identificationModule": {"nctId": "NCT00521339"},
            "statusModule": {
                "overallStatus": "COMPLETED",
                "studyFirstSubmitDate": "2006-06-19",
                "studyFirstSubmitQcDate": "2003-12-12",
                "resultsFirstSubmitDate": "2014-10-14",
                "resultsFirstSubmitQcDate": "2010-04-30",
                "resultsFirstPostDateStruct": {"date": "2010-05-27", "type": "ESTIMATED"},
            },
        },
    }
    ws = check_inv_temp_and_schema(study, "2026-12-22T10:00:05", date(2026, 12, 22), _idgen())
    rules = {w.sub_rule for w in ws}
    assert "study_qc_before_submit" in rules
    assert "results_qc_before_submit" in rules
    assert "results_post_before_submit" in rules


def test_bug7_inv_stat_dropped_decimal_inverted_ci_and_wald_rd_guards():
    """DK-18, DK-22, DK-32: dropped decimal detected alongside comma; inverted CI doesn't emit dup; clamped RD Wald skipped."""
    assert is_probable_dropped_decimal_point("-0141")
    assert not is_probable_dropped_decimal_point("-0.141")
    assert not is_probable_dropped_decimal_point("0")

    # DK-32: BOTH locale comma '-0,083' AND dropped decimal '-0141' detected in same row
    s_dk32 = {
        "protocolSection": {"identificationModule": {"nctId": "NCT02717507"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "LVEDD",
            "analyses": [{"paramType": "Mean Difference", "paramValue": "-0,083", "ciLowerLimit": "-0141", "ciUpperLimit": "-0.024"}],
        }]}},
    }
    rules_32 = {w.sub_rule for w in check_inv_stat(s_dk32, "2026-12-22T10:00:05", _idgen())}
    assert rules_32 == {"locale_decimal_comma_in_numeric", "dropped_decimal_point_in_numeric"}

    # DK-22: inverted CI emits ONLY ci_inverted_bounds (no duplicate ci_excludes_null_but_nonsig_p)
    s_dk22 = {
        "protocolSection": {"identificationModule": {"nctId": "NCT00690326"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "HbA1c",
            "analyses": [{
                "paramType": "Mean Difference (Final Values)", "paramValue": "-0.0416",
                "ciPctValue": "95", "ciNumSides": "TWO_SIDED",
                "ciLowerLimit": "0.3049", "ciUpperLimit": "-0.3881", "pValue": "0.811",
            }],
        }]}},
    }
    rules_22 = [w.sub_rule for w in check_inv_stat(s_dk22, "2026-12-22T10:00:05", _idgen())]
    assert rules_22 == ["ci_inverted_bounds"]

    # DK-18: clamped SAS PROC FREQ Wald RD CI [13.3, 100.0] + Fisher fallback does NOT trigger
    s_dk18 = {
        "protocolSection": {"identificationModule": {"nctId": "NCT02365649"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "Non-responders",
            "analyses": [{
                "paramType": "Risk Difference (RD)", "paramValue": "66.7",
                "ciPctValue": "95", "ciNumSides": "TWO_SIDED",
                "ciLowerLimit": "13.3", "ciUpperLimit": "100.0", "pValue": "1.000",
                "estimateComment": "95% CI using normal approximation (PROC FREQ)",
                "pValueComment": "Fisher's exact test if >=20% cells have expected count <5",
            }],
        }]}},
    }
    assert check_inv_stat(s_dk18, "2026-12-22T10:00:05", _idgen()) == []


def test_bug8_ae_missing_at_risk_and_sequential_epoch_guard():
    """DK-01 & DK-10: sequential dosing epochs skipped; numAffected still summed when numAtRisk omitted."""
    s_wyeth = {
        "protocolSection": {"identificationModule": {"nctId": "NCT00500357"}, "designModule": {"enrollmentInfo": {"count": 105, "type": "ACTUAL"}}},
        "resultsSection": {"adverseEventsModule": {"eventGroups": [
            {"id": "EG0", "title": "Vax 3 Follow-up Study", "seriousNumAtRisk": 105},
            {"id": "EG1", "title": "After Vax 1 Core Study", "seriousNumAtRisk": 308},
            {"id": "EG2", "title": "After Vax 2 Core Study", "seriousNumAtRisk": 304},
        ]}},
    }
    assert check_inv_ae(s_wyeth, "2026-12-22T10:00:05", _idgen()) == []

    # Frechet upper bound still fires even if a term omits numAtRisk
    s_missing_risk = {
        "protocolSection": {"identificationModule": {"nctId": "NCT99999901"}},
        "resultsSection": {"adverseEventsModule": {
            "eventGroups": [{"id": "EG0", "title": "Drug", "seriousNumAffected": 10, "seriousNumAtRisk": 50}],
            "seriousEvents": [{"term": "Sepsis", "stats": [{"groupId": "EG0", "numAffected": 6}]}],
        }},
    }
    rules = {w.sub_rule for w in check_inv_ae(s_missing_risk, "2026-12-22T10:00:05", _idgen())}
    assert "frechet_upper_bound_violated" in rules


def test_bug9_historical_control_arm_excluded_from_enrollment_bridge():
    """DK-03: External 'Historical Control' arm in Flow excluded from Period[0].STARTED <= ACTUAL EnrollmentCount."""
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT02100631"},
            "designModule": {"designInfo": {"interventionModel": "PARALLEL"}, "enrollmentInfo": {"count": 398, "type": "ACTUAL"}},
        },
        "resultsSection": {"participantFlowModule": {
            "groups": [
                {"id": "FG000", "title": "Adults Aged >=46"},
                {"id": "FG001", "title": "Placebo"},
                {"id": "FG002", "title": "Historical Control: Adults Aged 18-45"},
            ],
            "periods": [{"title": "Overall", "milestones": [{"type": "STARTED", "achievements": [
                {"groupId": "FG000", "numSubjects": "299"},
                {"groupId": "FG001", "numSubjects": "99"},
                {"groupId": "FG002", "numSubjects": "2688"},
            ]}]}],
        }},
    }
    assert check_study_flow_smt(study) == []
