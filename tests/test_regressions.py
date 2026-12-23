"""Regression tests for all 8 Wave 1 rule & schema edge cases caught in pre-swarm audit."""

from datetime import date

from ct_verify.invariants.inv_base import check_inv_base
from ct_verify.invariants.inv_dup import build_sponsor_and_year_clusters
from ct_verify.invariants.inv_stat import _is_multiplicity_or_adjusted, check_inv_stat
from ct_verify.invariants.inv_temp import check_inv_temp_and_schema
from ct_verify.logic.intervals import is_probable_locale_decimal_comma, parse_numeric_interval
from ct_verify.logic.smt_flow import check_study_flow_smt
from ct_verify.schemas import Verdict, Witness
from ct_verify.xref.pubmed_audit import _ERRATUM_RE, _N_RE, _P_RE, _RETRACT_RE


def _idgen():
    c = {"n": 0}
    def fn(inv):
        c["n"] += 1
        return f"{inv}-{c['n']:04d}"
    return fn


def test_adjusted_stem_and_one_sample_guards():
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Adjusted logistic regression"})
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Stratified CMH"})
    assert _is_multiplicity_or_adjusted({"groupDescription": "Clustered by site"})
    assert _is_multiplicity_or_adjusted({"statisticalComment": "Hierarchical gatekeeping"})
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Bayesian posterior"})
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Multivariate linear model"})
    assert _is_multiplicity_or_adjusted({"groupDescription": "Exact binomial test against H0: pi <= 0.30"})
    assert not _is_multiplicity_or_adjusted({"statisticalMethod": "Fisher Exact", "pValueComment": "Two-sided"})


def test_european_decimal_comma_detected_not_multiplied_1000x():
    assert is_probable_locale_decimal_comma("-0,052", ["-0.188", "0.083"])
    assert is_probable_locale_decimal_comma("1,016", ["0.988", "1.045"])
    assert parse_numeric_interval("-0,052") is None
    assert parse_numeric_interval("12,5") is None
    # Legitimate thousands separator still parses
    iv = parse_numeric_interval("53,454")
    assert iv is not None and iv.midpoint_float() == 53454.0

    # Check inv_stat emits locale_decimal_comma_in_numeric, NOT false estimate_outside_ci
    study = {
        "protocolSection": {"identificationModule": {"nctId": "NCT01857362"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "AUC72h",
            "analyses": [{
                "paramType": "Ratio of geometric means",
                "paramValue": "1,016",
                "ciLowerLimit": "0.988",
                "ciUpperLimit": "1.045",
                "ciNumSides": "TWO_SIDED",
            }],
        }]}},
    }
    ws = check_inv_stat(study, "2026-12-22T10:00:05", _idgen())
    assert [w.sub_rule for w in ws] == ["locale_decimal_comma_in_numeric"]


def test_relative_risk_reduction_and_log_ratio_not_flagged_as_negative_ratio():
    study = {
        "protocolSection": {"identificationModule": {"nctId": "NCT00335452"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [{
            "title": "CV Death",
            "analyses": [{
                "paramType": "Relative Risk Reduction (%)",
                "paramValue": "-6.5",
                "ciLowerLimit": "-26.0",
                "ciUpperLimit": "10.0",
                "ciPctValue": "95",
                "ciNumSides": "TWO_SIDED",
                "pValue": "0.4579",
            }],
        }]}},
    }
    assert check_inv_stat(study, "2026-12-22T10:00:05", _idgen()) == []


def test_run_in_arm_not_flagged_as_enrollment_violation():
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT00490919"},
            "designModule": {
                "designInfo": {"interventionModel": "PARALLEL"},
                "enrollmentInfo": {"count": 539, "type": "ACTUAL"},
            },
        },
        "resultsSection": {"participantFlowModule": {
            "preAssignmentDetails": "The open-label run-in period (N = 1024 started) selected subjects for randomization.",
            "groups": [{"id": "FG000", "title": "Open-label Run-in Period"}, {"id": "FG001", "title": "Drug"}],
            "periods": [{"title": "Run-in", "milestones": [{"type": "STARTED", "achievements": [{"groupId": "FG000", "numSubjects": "1024"}, {"groupId": "FG001", "numSubjects": "0"}]}]}],
        }},
    }
    assert check_study_flow_smt(study) == []


def test_maternal_infant_dyad_not_flagged_as_sex_contradiction():
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT04424316", "briefTitle": "Maternal RSV Vaccine Study"},
            "eligibilityModule": {"sex": "FEMALE"},
        },
        "resultsSection": {"baselineCharacteristicsModule": {
            "groups": [{"id": "BG002", "title": "Infant Participants: RSVpreF"}],
            "denoms": [{"units": "Participants", "counts": [{"groupId": "BG002", "value": "3659"}]}],
            "measures": [{
                "title": "Sex: Female, Male",
                "paramType": "COUNT_OF_PARTICIPANTS",
                "unitOfMeasure": "Participants",
                "classes": [{"categories": [
                    {"title": "Female", "measurements": [{"groupId": "BG002", "value": "1794"}]},
                    {"title": "Male", "measurements": [{"groupId": "BG002", "value": "1865"}]},
                ]}],
            }],
        }},
    }
    assert check_inv_base(study, "2026-12-22T10:00:05", _idgen()) == []


def test_withdrawn_estimated_ignored_and_proto_denominator_used():
    est_study = {
        "hasResults": False,
        "protocolSection": {
            "identificationModule": {"nctId": "NCT00148980"},
            "statusModule": {"overallStatus": "WITHDRAWN"},
            "designModule": {"enrollmentInfo": {"count": 24, "type": "ESTIMATED"}},
        },
    }
    assert check_inv_temp_and_schema(est_study, "2026-12-22T10:00:05", date(2026, 12, 22), _idgen()) == []

    # Proto denominator used for INV-TEMP clusters (never > 1.0 failure rate)
    ws = [
        Witness(
            witness_id=f"INV-TEMP-{i}", invariant_id="INV-TEMP", sub_rule="withdrawn_with_nonzero_enrollment",
            severity_tier="HARD_UNSAT", severity_score=86.0, nct_id=f"NCT0000000{i}",
            data_timestamp="2026-12-22T10:00:05", lead_sponsor="Hospital X",
            predicate_violated="p", explanation="e",
        )
        for i in range(4)
    ]
    cls = build_sponsor_and_year_clusters(ws, sponsor_totals={"Hospital X": 2}, year_totals={}, proto_sponsor_totals={"Hospital X": 40})
    assert len(cls) == 1
    assert cls[0].total_tested_for_group == 40
    assert cls[0].failure_rate == 0.1


def test_pubmed_regexes_and_verdict_schema():
    assert _RETRACT_RE.search("RETRACTED: Efficacy of Drug X in Heart Failure")
    assert _ERRATUM_RE.search("Corrigendum to: Phase 3 results")
    # Handles space/comma thousands separators without truncating 53 454 -> 53
    matches = [_N_RE.finditer("Among 53 454 participants across 53 centers, n = 1,240 completed.")]
    ns = [int((m.group(1) or m.group(2)).replace(",", "").replace(" ", "")) for m in matches[0]]
    assert ns == [53454, 1240]
    ps = [f"{m.group(1)}{m.group(2)}" for m in _P_RE.finditer("Primary outcome (p<0.001) vs p = 0.42.")]
    assert ps == ["<0.001", "=0.42"]

    v = Verdict(
        docket_id="DK-02", invariant_id="INV-XREF-PUB", sub_rule="retracted_result_publication",
        nct_ids=["NCT00149227"], verdict="CONFIRMED_CORRUPTION", confidence="high",
        investigator_worker="inv-1", red_team_worker="red-1",
        live_api_checked_utc="2026-12-22T19:00:00Z",
        live_api_urls=["https://clinicaltrials.gov/api/v2/studies/NCT00149227"],
        verbatim_evidence=["referencesModule lists PMID 19723695 as type=RESULT"],
        red_team_falsification_attempts=["Checked whether NLM displays a retraction banner or update note"],
        summary="Confirmed retracted KYOTO HEART trial paper still linked as RESULT.",
    )
    assert v.verifier_status == "PENDING"
