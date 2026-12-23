"""Regression tests for _ADJUSTED_RE stem matching and PubMed regex parsers."""

from ct_verify.invariants.inv_stat import _is_multiplicity_or_adjusted
from ct_verify.xref.pubmed_audit import _ERRATUM_RE, _N_RE, _P_RE, _RETRACT_RE


def test_adjusted_stem_guards():
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Adjusted logistic regression"})
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Stratified CMH"})
    assert _is_multiplicity_or_adjusted({"groupDescription": "Clustered by site"})
    assert _is_multiplicity_or_adjusted({"statisticalComment": "Hierarchical gatekeeping"})
    assert _is_multiplicity_or_adjusted({"statisticalMethod": "Bayesian posterior"})
    assert _is_multiplicity_or_adjusted({"pValueComment": "Adjusted for covariates"})
    assert not _is_multiplicity_or_adjusted({"statisticalMethod": "Fisher Exact", "pValueComment": "Two-sided"})


def test_pubmed_regexes():
    assert _RETRACT_RE.search("RETRACTED: Efficacy of Drug X in Heart Failure")
    assert _RETRACT_RE.search("Expression of Concern: Trial Y")
    assert _ERRATUM_RE.search("Corrigendum to: Phase 3 results")
    ns = [int(m.group(1).replace(",", "")) for m in _N_RE.finditer("We randomized 1,240 patients across 12 centers.")]
    assert ns == [1240]
    ps = [f"{m.group(1)}{m.group(2)}" for m in _P_RE.finditer("Primary outcome favored control (p<0.001) while safety p = 0.42.")]
    assert ps == ["<0.001", "=0.42"]
