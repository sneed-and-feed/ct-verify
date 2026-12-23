"""Unit tests for INV-STAT statistical soundness and SE-as-SD detection."""

import math

from scipy import stats

from ct_verify.invariants.inv_stat import check_inv_stat


def _idgen():
    c = {"n": 0}
    def fn(inv):
        c["n"] += 1
        return f"{inv}-{c['n']:04d}"
    return fn


def _wrap_om(om):
    return {
        "protocolSection": {"identificationModule": {"nctId": "NCT88888888"}},
        "resultsSection": {"outcomeMeasuresModule": {"outcomeMeasures": [om]}},
    }


def test_ci_null_crossing_contradiction_and_noninf_guard():
    # Bad: 95% CI [1.2, 2.5] excludes null 1.0 yet p=0.45
    bad = _wrap_om({
        "title": "Primary Mortality",
        "analyses": [{
            "paramType": "Odds Ratio (OR)",
            "paramValue": "1.73",
            "ciPctValue": "95",
            "ciNumSides": "TWO_SIDED",
            "ciLowerLimit": "1.20",
            "ciUpperLimit": "2.50",
            "pValue": "0.45",
            "nonInferiorityType": "SUPERIORITY",
            "statisticalMethod": "Logistic regression" if False else "Unadjusted",
        }],
    })
    ws = check_inv_stat(bad, "2026-12-22T10:00:05", _idgen())
    assert any(w.sub_rule == "ci_excludes_null_but_nonsig_p" for w in ws)

    # Guard: NON_INFERIORITY test must NOT trigger CI-vs-p contradiction
    ni_ok = _wrap_om({
        "title": "NonInf Endpoint",
        "analyses": [{
            "paramType": "Odds Ratio (OR)",
            "paramValue": "1.73",
            "ciPctValue": "95",
            "ciNumSides": "TWO_SIDED",
            "ciLowerLimit": "1.20",
            "ciUpperLimit": "2.50",
            "pValue": "0.45",
            "nonInferiorityType": "NON_INFERIORITY",
        }],
    })
    assert check_inv_stat(ni_ok, "2026-12-22T10:00:05", _idgen()) == []


def test_planted_binary_flip_and_se_as_sd():
    # Binary 2x2: 10/50 vs 11/50 -> Fisher p ~ 1.0, yet trial claims p=0.002!
    s_bin = _wrap_om({
        "title": "Responder",
        "paramType": "COUNT_OF_PARTICIPANTS",
        "unitOfMeasure": "participants",
        "denoms": [{"units": "Participants", "counts": [{"groupId": "OG0", "value": "50"}, {"groupId": "OG1", "value": "50"}]}],
        "classes": [{"categories": [{"measurements": [{"groupId": "OG0", "value": "10"}, {"groupId": "OG1", "value": "11"}]}]}],
        "analyses": [{"groupIds": ["OG0", "OG1"], "statisticalMethod": "Fisher Exact", "pValue": "0.002"}],
    })
    ws = check_inv_stat(s_bin, "2026-12-22T10:00:05", _idgen())
    assert any(w.sub_rule == "binary_2x2_pvalue_mismatch" for w in ws)

    # Planted SE-entered-as-SD: true SD=10, N=64 -> reported "SD" = SE = 10/8 = 1.25; means 10 vs 12
    _, true_p = stats.ttest_ind_from_stats(10.0, 10.0, 64, 12.0, 10.0, 64, equal_var=False)
    assert true_p > 0.2
    s_se = _wrap_om({
        "title": "Pain Score",
        "paramType": "MEAN",
        "dispersionType": "STANDARD_DEVIATION",
        "denoms": [{"units": "Participants", "counts": [{"groupId": "OG0", "value": "64"}, {"groupId": "OG1", "value": "64"}]}],
        "classes": [{"categories": [{"measurements": [{"groupId": "OG0", "value": "10.0", "spread": str(10.0 / math.sqrt(64))}, {"groupId": "OG1", "value": "12.0", "spread": str(10.0 / math.sqrt(64))}]}]}],
        "analyses": [{"groupIds": ["OG0", "OG1"], "statisticalMethod": "t-test", "pValue": f"{true_p:.3f}"}],
    })
    ws_se = check_inv_stat(s_se, "2026-12-22T10:00:05", _idgen())
    assert any(w.sub_rule == "se_entered_as_sd" for w in ws_se)
