"""Unit tests for Z3 QF_LIA participant-flow conservation checker."""

import z3

from ct_verify.logic.smt_flow import check_study_flow_smt


def _base_study(periods, groups, enrollment=None, enr_type="ACTUAL", model="PARALLEL"):
    return {
        "protocolSection": {
            "identificationModule": {"nctId": "NCT99999999"},
            "designModule": {
                "designInfo": {"interventionModel": model},
                "enrollmentInfo": {"count": enrollment, "type": enr_type} if enrollment is not None else {},
            },
        },
        "resultsSection": {
            "participantFlowModule": {
                "groups": groups,
                "periods": periods,
            }
        },
    }


def test_planted_period_conservation_unsat_and_smt2():
    s = _base_study(
        groups=[{"id": "FG000", "title": "Drug"}],
        periods=[{
            "title": "Overall Study",
            "milestones": [
                {"type": "STARTED", "achievements": [{"groupId": "FG000", "numSubjects": "100"}]},
                {"type": "COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "80"}]},
                {"type": "NOT COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "27"}]},
            ],
        }],
        enrollment=100,
    )
    res = check_study_flow_smt(s)
    assert len(res) == 1
    assert res[0].status == "HARD_UNSAT"
    assert res[0].sub_rule == "period_conservation"
    assert res[0].magnitude["abs_diff"] == 7
    assert res[0].smtlib2 is not None
    # Verify emitted SMT-LIB2 is independently unsat in Z3
    solver = z3.Solver()
    solver.set("unsat_core", True)
    solver.from_string(res[0].smtlib2)
    assert solver.check() == z3.unsat
    assert len(solver.unsat_core()) >= 2


def test_valid_crossover_does_not_false_alarm():
    s = _base_study(
        groups=[{"id": "FG000", "title": "Arm A"}, {"id": "FG001", "title": "Arm B"}],
        periods=[
            {
                "title": "Period 1",
                "milestones": [
                    {"type": "STARTED", "achievements": [{"groupId": "FG000", "numSubjects": "50"}, {"groupId": "FG001", "numSubjects": "50"}]},
                    {"type": "COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "45"}, {"groupId": "FG001", "numSubjects": "45"}]},
                    {"type": "NOT COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "5"}, {"groupId": "FG001", "numSubjects": "5"}]},
                ],
            },
            {
                "title": "Period 2",
                "milestones": [
                    {"type": "STARTED", "achievements": [{"groupId": "FG000", "numSubjects": "48"}, {"groupId": "FG001", "numSubjects": "48"}]},
                    {"type": "COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "48"}, {"groupId": "FG001", "numSubjects": "48"}]},
                    {"type": "NOT COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "0"}, {"groupId": "FG001", "numSubjects": "0"}]},
                ],
            },
        ],
        enrollment=50,
        model="CROSSOVER",
    )
    assert check_study_flow_smt(s) == []


def test_enrollment_bridge_excludes_total_group():
    s = _base_study(
        groups=[{"id": "FG000", "title": "Drug"}, {"id": "FG001", "title": "Placebo"}, {"id": "FG002", "title": "Total"}],
        periods=[{
            "title": "Overall",
            "milestones": [
                {"type": "STARTED", "achievements": [
                    {"groupId": "FG000", "numSubjects": "50"},
                    {"groupId": "FG001", "numSubjects": "50"},
                    {"groupId": "FG002", "numSubjects": "100"},
                ]},
            ],
        }],
        enrollment=100,
    )
    assert check_study_flow_smt(s) == []


def test_dropwithdraw_exceeds_not_completed():
    s = _base_study(
        groups=[{"id": "FG000", "title": "Drug"}],
        periods=[{
            "title": "Overall",
            "milestones": [
                {"type": "STARTED", "achievements": [{"groupId": "FG000", "numSubjects": "50"}]},
                {"type": "COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "45"}]},
                {"type": "NOT COMPLETED", "achievements": [{"groupId": "FG000", "numSubjects": "5"}]},
            ],
            "dropWithdraws": [
                {"type": "Adverse Event", "reasons": [{"groupId": "FG000", "numSubjects": "8"}]},
            ],
        }],
    )
    res = check_study_flow_smt(s)
    assert len(res) == 1
    assert res[0].sub_rule == "dropwithdraw_exceeds_not_completed"
