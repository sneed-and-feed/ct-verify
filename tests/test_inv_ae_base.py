"""Unit tests for INV-AE, INV-BASE, INV-TEMP, and docket stratification."""

from datetime import date

from ct_verify.docket import build_docket
from ct_verify.invariants.inv_ae import check_inv_ae
from ct_verify.invariants.inv_base import check_inv_base
from ct_verify.invariants.inv_temp import check_inv_temp_and_schema


def _idgen():
    c = {"n": 0}
    def fn(inv):
        c["n"] += 1
        return f"{inv}-{c['n']:04d}"
    return fn


def test_ae_frechet_and_affected_gt_at_risk():
    study = {
        "protocolSection": {"identificationModule": {"nctId": "NCT77777777"}, "designModule": {"enrollmentInfo": {"count": 100, "type": "ACTUAL"}}},
        "resultsSection": {
            "adverseEventsModule": {
                "eventGroups": [{"id": "EG0", "title": "Drug", "seriousNumAffected": 3, "seriousNumAtRisk": 50, "otherNumAffected": 2, "otherNumAtRisk": 50}],
                "seriousEvents": [{"term": "Sepsis", "stats": [{"groupId": "EG0", "numAffected": 6, "numAtRisk": 50, "numEvents": 4}]}],
                "otherEvents": [{"term": "Rash", "stats": [{"groupId": "EG0", "numAffected": 60, "numAtRisk": 50, "numEvents": 60}]}],
            }
        },
    }
    ws = check_inv_ae(study, "2026-12-22T10:00:05", _idgen())
    rules = {w.sub_rule for w in ws}
    assert "num_events_less_than_affected" in rules
    assert "frechet_lower_bound_violated" in rules
    assert "num_affected_exceeds_at_risk" in rules


def test_base_sex_eligibility_and_grim():
    study = {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT66666666"},
            "eligibilityModule": {"sex": "MALE", "minimumAge": "18 Years"},
        },
        "resultsSection": {
            "baselineCharacteristicsModule": {
                "groups": [{"id": "BG0", "title": "Drug"}],
                "denoms": [{"units": "Participants", "counts": [{"groupId": "BG0", "value": "20"}]}],
                "measures": [
                    {
                        "title": "Sex: Female, Male",
                        "paramType": "COUNT_OF_PARTICIPANTS",
                        "unitOfMeasure": "Participants",
                        "classes": [{"categories": [
                            {"title": "Female", "measurements": [{"groupId": "BG0", "value": "3"}]},
                            {"title": "Male", "measurements": [{"groupId": "BG0", "value": "17"}]},
                        ]}],
                    },
                    {
                        "title": "Race",
                        "paramType": "NUMBER",
                        "unitOfMeasure": "Percentage of participants",
                        "classes": [{"categories": [
                            {"title": "Group X", "measurements": [{"groupId": "BG0", "value": "32.5"}]},
                        ]}],
                    },
                ],
            }
        },
    }
    ws = check_inv_base(study, "2026-12-22T10:00:05", _idgen())
    rules = {w.sub_rule for w in ws}
    assert "sex_eligibility_contradiction" in rules
    assert "grim_percentage_infeasible" in rules


def test_temp_withdrawn_and_docket_stratification():
    study = {
        "hasResults": False,
        "protocolSection": {
            "identificationModule": {"nctId": "NCT55555555"},
            "statusModule": {
                "overallStatus": "WITHDRAWN",
                "startDateStruct": {"date": "2025-05-01", "type": "ACTUAL"},
                "completionDateStruct": {"date": "2024-01-01", "type": "ACTUAL"},
            },
            "designModule": {"enrollmentInfo": {"count": 42, "type": "ACTUAL"}},
        },
    }
    ws = check_inv_temp_and_schema(study, "2026-12-22T10:00:05", date(2026, 12, 22), _idgen())
    rules = {w.sub_rule for w in ws}
    assert "withdrawn_with_nonzero_enrollment" in rules
    assert "start_after_completion" in rules
    dk = build_docket(ws, [], target_size=5)
    assert len(dk) == 1
    assert dk[0].docket_id == "DK-01"
