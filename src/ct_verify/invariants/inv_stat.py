"""INV-STAT: Statistical soundness checks and exact unadjusted re-derivation.

Checks:
  1. Domain impossibilities: pValue outside [0,1], ciLower > ciUpper, non-positive OR/RR/HR,
     paramValue outside [ciLower, ciUpper] (exact rounding interval aware).
  2. CI vs p-value null-crossing contradiction (strictly guarded: TWO_SIDED, 95% CI,
     SUPERIORITY only, no multiplicity-adjustment keywords).
  3. Unadjusted 2-arm binary re-derivation (OR/RR/RD + Fisher/Chi2) and
     continuous Mean+SD+N re-derivation (including explicit SE-entered-as-SD detection!).
"""

from __future__ import annotations

import math
import re
from fractions import Fraction
from typing import Any

from scipy import stats

from ct_verify.invariants.inv_flow import _study_meta
from ct_verify.logic.intervals import (
    is_probable_dropped_decimal_point,
    is_probable_locale_decimal_comma,
    parse_int_strict,
    parse_numeric_interval,
)
from ct_verify.schemas import Witness

_RATIO_PARAM_RE = re.compile(r"\b(odds\s*ratio|risk\s*ratio|relative\s*risk|hazard\s*ratio|rate\s*ratio|incidence\s*rate\s*ratio|geometric\s*mean\s*ratio)\b", re.I)
_RATIO_EXCLUDE_RE = re.compile(r"\b(reduction|difference|change|log|ln\b|minus|percent|%|interaction)\b", re.I)
_DIFF_PARAM_RE = re.compile(r"\b(mean\s*difference|difference\s*of\s*means|risk\s*difference|proportion\s*difference|rate\s*difference)\b", re.I)
_ADJUSTED_RE = re.compile(
    r"\b(adjust\w*|stratif\w*|cmh|mantel|cochran|cluster\w*|ancova|anova|mmrm|mixed|gee|logistic|regress\w*|cox|proportional|kaplan|log[- ]?rank|bonferroni|holm|hochberg|dunnett|tukey|benjamini|fdr|gatekeep\w*|hierarch\w*|step[- ]?down|multiplicity|interim|alpha\s*spend\w*|o'?brien|lan[- ]?demets|covariate\w*|bayes\w*|marginal|wilcoxon|mann[- ]?whitney|kruskal|friedman|mcnemar|cross[- ]?over|paired|exact\s+unconditional|firth|permut\w*|bootstrap\w*|non[- ]?inferior\w*|equivalen\w*|van\s+elteren|jonckheere|spearman|kendall|binomial|one[- ]?sample|single[- ]?arm|multivariat\w*|linear\s+model|longitudinal|historic\w*|normal\s+approx\w*|proc\s+freq|wald|fisher'?s?\s+exact\s+test\s+if)\b",
    re.I,
)
_UNADJ_BINARY_RE = re.compile(r"^\s*(fisher'?s?\s*exact|chi[- ]?squared?|pearson'?s?\s*chi[- ]?squared?|wald|z[- ]?test|two[- ]?proportion)\b", re.I)
_UNADJ_CONT_RE = re.compile(r"^\s*(t[- ]?test|student'?s?\s*t|welch'?s?\s*t|two[- ]?sample\s*t|independent\s*t)\b", re.I)


def _is_multiplicity_or_adjusted(an: dict[str, Any]) -> bool:
    blob = " ".join(str(an.get(k) or "") for k in ("statisticalMethod", "statisticalComment", "pValueComment", "groupDescription", "estimateComment"))
    return bool(_ADJUSTED_RE.search(blob))


def _extract_group_value_map(measure: dict[str, Any]) -> tuple[dict[str, int], dict[str, tuple[float, float | None]]]:
    """Extract per-group denominator N and single-row (value, spread) when measure has 1 class & 1 category."""
    denoms: dict[str, int] = {}
    for d in (measure.get("denoms") or []):
        if (d.get("units") or "").lower() == "participants":
            for c in d.get("counts") or []:
                gid = c.get("groupId")
                v = parse_int_strict(c.get("value"))
                if gid and v is not None:
                    denoms[gid] = v
    classes = measure.get("classes") or []
    if len(classes) != 1:
        return denoms, {}
    cats = classes[0].get("categories") or []
    if len(cats) != 1:
        return denoms, {}
    vals: dict[str, tuple[float, float | None]] = {}
    for m in cats[0].get("measurements") or []:
        gid = m.get("groupId")
        iv = parse_numeric_interval(m.get("value"))
        sp_iv = parse_numeric_interval(m.get("spread"))
        if gid and iv is not None and iv.censored == "none":
            vals[gid] = (iv.midpoint_float(), sp_iv.midpoint_float() if (sp_iv and sp_iv.censored == "none") else None)
    return denoms, vals


def check_inv_stat(study: dict[str, Any], data_timestamp: str, next_id_fn) -> list[Witness]:
    oms = ((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
    if not oms:
        return []
    meta = _study_meta(study)
    out: list[Witness] = []

    for m_idx, m in enumerate(oms):
        param_m_type = (m.get("paramType") or "").upper()
        disp_m_type = (m.get("dispersionType") or "").upper()
        denoms, gvals = _extract_group_value_map(m)
        m_unit = (m.get("unitOfMeasure") or "").lower()

        for a_idx, an in enumerate(m.get("analyses") or []):
            p_raw = an.get("pValue")
            pv_raw = an.get("paramValue")
            ci_lo_raw = an.get("ciLowerLimit")
            ci_hi_raw = an.get("ciUpperLimit")
            pt = str(an.get("paramType") or "")
            is_ratio = bool(_RATIO_PARAM_RE.search(pt)) and not bool(_RATIO_EXCLUDE_RE.search(pt))
            is_diff = bool(_DIFF_PARAM_RE.search(pt)) and param_m_type != "GEOMETRIC_MEAN"

            jp = [f"resultsSection.outcomeMeasuresModule.outcomeMeasures[{m_idx}].analyses[{a_idx}]"]

            # 0a. Explicit locale decimal-comma contamination check (do NOT early-continue so sibling field defects still trigger!)
            has_comma_err = is_probable_locale_decimal_comma(pv_raw, [ci_lo_raw, ci_hi_raw])
            if has_comma_err:
                wid = next_id_fn("INV-STAT")
                out.append(Witness(
                    witness_id=wid, invariant_id="INV-STAT", sub_rule="locale_decimal_comma_in_numeric",
                    severity_tier="SOFT_ANOMALY", severity_score=74.0, data_timestamp=data_timestamp,
                    preconditions_verified=["comma_decimal_vs_dot_ci"],
                    json_paths=jp,
                    observed_values={"measure_title": m.get("title"), "paramType": pt, "paramValue": pv_raw, "ciLowerLimit": ci_lo_raw, "ciUpperLimit": ci_hi_raw},
                    predicate_violated="numeric fields use '.' decimal separator consistently",
                    explanation=f"Outcome '{m.get('title')}' encodes paramValue='{pv_raw}' with a European decimal comma while CI uses dots [{ci_lo_raw}, {ci_hi_raw}] (causes 1000x misparsing in standard tools).",
                    magnitude={"raw_value": pv_raw},
                    **meta,
                ))

            # 0b. Leading-zero dropped decimal point check (e.g. ciLowerLimit='-0141' alongside ciUpperLimit='-0.024')
            dropped_fields = {
                k: v for k, v in [("paramValue", pv_raw), ("ciLowerLimit", ci_lo_raw), ("ciUpperLimit", ci_hi_raw), ("pValue", p_raw)]
                if is_probable_dropped_decimal_point(v)
            }
            if dropped_fields:
                wid = next_id_fn("INV-STAT")
                out.append(Witness(
                    witness_id=wid, invariant_id="INV-STAT", sub_rule="dropped_decimal_point_in_numeric",
                    severity_tier="HARD_UNSAT", severity_score=86.0, data_timestamp=data_timestamp,
                    preconditions_verified=["leading_zero_integer_ge_3_digits"],
                    json_paths=jp,
                    observed_values={"measure_title": m.get("title"), "paramType": pt, "dropped_fields": dropped_fields, "ci": [ci_lo_raw, ci_hi_raw]},
                    predicate_violated="decimal values must not drop decimal point after leading zero",
                    explanation=f"Outcome '{m.get('title')}' has leading-zero dropped decimal point(s) {dropped_fields} (1000x magnitude corruption).",
                    magnitude={"n_fields": len(dropped_fields)},
                    **meta,
                ))
            if has_comma_err or dropped_fields:
                continue

            p_iv = parse_numeric_interval(p_raw, domain_lo=Fraction(0), domain_hi=Fraction(1)) if p_raw is not None else None
            p_raw_iv = parse_numeric_interval(p_raw) if p_raw is not None else None
            est_iv = parse_numeric_interval(pv_raw) if pv_raw is not None else None
            ci_lo_iv = parse_numeric_interval(ci_lo_raw) if ci_lo_raw is not None else None
            ci_hi_iv = parse_numeric_interval(ci_hi_raw) if ci_hi_raw is not None else None

            # 1a. pValue out of [0, 1]
            if p_raw_iv is not None and (p_raw_iv.is_definitely_gt(1) or p_raw_iv.is_definitely_lt(0)):
                wid = next_id_fn("INV-STAT")
                out.append(Witness(
                    witness_id=wid, invariant_id="INV-STAT", sub_rule="pvalue_out_of_domain",
                    severity_tier="HARD_UNSAT", severity_score=96.0, data_timestamp=data_timestamp,
                    preconditions_verified=["unconstrained_parse"],
                    json_paths=jp,
                    observed_values={"measure_title": m.get("title"), "pValue": p_raw},
                    predicate_violated="0 <= pValue <= 1",
                    explanation=f"Outcome '{m.get('title')}' reports impossible pValue='{p_raw}' outside [0, 1].",
                    magnitude={"observed_p": p_raw_iv.midpoint_float()},
                    **meta,
                ))
                continue

            # 1b. Non-positive ratio estimate (OR/RR/HR < 0; excludes Relative Risk Reduction / log / percentage change!)
            if is_ratio and est_iv is not None and est_iv.censored == "none" and est_iv.is_definitely_lt(0):
                title_unit = f"{m.get('title') or ''} {m_unit} {an.get('estimateComment') or ''}"
                if not re.search(r"\b(log|ln\b|log10|log2|percent(?:age)?\s+change|% change)\b", title_unit, re.I):
                    wid = next_id_fn("INV-STAT")
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-STAT", sub_rule="negative_ratio_estimate",
                        severity_tier="HARD_UNSAT", severity_score=94.0, data_timestamp=data_timestamp,
                        preconditions_verified=["pure_ratio_paramType", "excluded_reduction_and_log_scale"],
                        json_paths=jp,
                        observed_values={"measure_title": m.get("title"), "paramType": pt, "paramValue": pv_raw, "ci": [ci_lo_raw, ci_hi_raw]},
                        predicate_violated="ratio_estimate >= 0",
                        explanation=f"Outcome '{m.get('title')}' reports negative {pt}={pv_raw} (likely mislabeled difference or sign/dropdown corruption).",
                        magnitude={"paramValue": est_iv.midpoint_float()},
                        **meta,
                    ))

            # 1c. Inverted CI bounds (ciLower > ciUpper) — mutually exclusive with 1d and 2 via if/else!
            if ci_lo_iv is not None and ci_hi_iv is not None and ci_lo_iv.censored == "none" and ci_hi_iv.censored == "none":
                if ci_lo_iv.lo > ci_hi_iv.hi:
                    wid = next_id_fn("INV-STAT")
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-STAT", sub_rule="ci_inverted_bounds",
                        severity_tier="HARD_UNSAT", severity_score=93.0, data_timestamp=data_timestamp,
                        preconditions_verified=["exact_rounding_intervals"],
                        json_paths=jp,
                        observed_values={"measure_title": m.get("title"), "paramType": pt, "ciLowerLimit": ci_lo_raw, "ciUpperLimit": ci_hi_raw},
                        predicate_violated="ciLowerLimit <= ciUpperLimit",
                        explanation=f"Outcome '{m.get('title')}' has inverted CI [{ci_lo_raw}, {ci_hi_raw}].",
                        magnitude={"gap": float(ci_lo_iv.lo - ci_hi_iv.hi)},
                        **meta,
                    ))
                else:
                    # 1d. Point estimate outside CI (only two-sided, non-censored!)
                    if (
                        est_iv is not None
                        and est_iv.censored == "none"
                        and (an.get("ciNumSides") or "TWO_SIDED") == "TWO_SIDED"
                        and (est_iv.hi < ci_lo_iv.lo or est_iv.lo > ci_hi_iv.hi)
                    ):
                        gap = float(max(ci_lo_iv.lo - est_iv.hi, est_iv.lo - ci_hi_iv.hi))
                        wid = next_id_fn("INV-STAT")
                        out.append(Witness(
                            witness_id=wid, invariant_id="INV-STAT", sub_rule="estimate_outside_ci",
                            severity_tier="HARD_UNSAT", severity_score=round(min(97.0, 84.0 + min(13.0, gap * 2.0)), 2),
                            data_timestamp=data_timestamp,
                            preconditions_verified=["two_sided_ci", "non_censored", "exact_rounding_intervals", "excluded_locale_comma"],
                            json_paths=jp,
                            observed_values={"measure_title": m.get("title"), "paramType": pt, "paramValue": pv_raw, "ciLowerLimit": ci_lo_raw, "ciUpperLimit": ci_hi_raw},
                            predicate_violated="ciLowerLimit <= paramValue <= ciUpperLimit",
                            explanation=f"Outcome '{m.get('title')}' point estimate {pt}={pv_raw} falls outside its CI [{ci_lo_raw}, {ci_hi_raw}].",
                            magnitude={"abs_diff": round(gap, 4)},
                            **meta,
                        ))

                    # 2. CI vs p-value null-crossing contradiction (strictly guarded!)
                    ci_pct = parse_numeric_interval(an.get("ciPctValue"))
                    ni_type = (an.get("nonInferiorityType") or "").upper()
                    valid_ratio_scale = is_ratio and ci_lo_iv.lo >= Fraction(0)
                    # Guard against clamped 0-variance boundary Wald CIs on Risk Difference (e.g. [13.3, 100.0])
                    rd_boundary_clamped = is_diff and ("risk" in pt.lower() or "proportion" in pt.lower()) and (ci_hi_iv.contains_value(100) or ci_lo_iv.contains_value(-100))
                    if (
                        p_iv is not None
                        and (valid_ratio_scale or is_diff)
                        and not rd_boundary_clamped
                        and ci_pct is not None and ci_pct.contains_value(95)
                        and (an.get("ciNumSides") or "TWO_SIDED") == "TWO_SIDED"
                        and ni_type in ("SUPERIORITY", "")
                        and not an.get("testedNonInferiority")
                        and not _is_multiplicity_or_adjusted(an)
                    ):
                        null_val = Fraction(1) if valid_ratio_scale else Fraction(0)
                        scale_tag = "positive_ratio_scale" if valid_ratio_scale else "difference_scale"
                        ci_excludes_null = ci_lo_iv.lo > null_val or ci_hi_iv.hi < null_val
                        if valid_ratio_scale:
                            ci_spans_null = ci_lo_iv.hi < Fraction(95, 100) and ci_hi_iv.lo > Fraction(105, 100)
                        else:
                            span = float(ci_hi_iv.lo - ci_lo_iv.hi)
                            ci_spans_null = (ci_lo_iv.hi < null_val and ci_hi_iv.lo > null_val) and span > 0 and min(float(null_val - ci_lo_iv.hi), float(ci_hi_iv.lo - null_val)) > 0.05 * span
                        if ci_excludes_null and p_iv.is_definitely_gt(Fraction(8, 100)):
                            wid = next_id_fn("INV-STAT")
                            out.append(Witness(
                                witness_id=wid, invariant_id="INV-STAT", sub_rule="ci_excludes_null_but_nonsig_p",
                                severity_tier="STAT_CONTRADICTION",
                                severity_score=round(min(96.0, 76.0 + min(20.0, p_iv.midpoint_float() * 25.0)), 2),
                                data_timestamp=data_timestamp,
                                preconditions_verified=["two_sided_95_ci", "superiority_only", scale_tag, "no_adjusted_keywords"],
                                json_paths=jp,
                                observed_values={"measure_title": m.get("title"), "paramType": pt, "paramValue": pv_raw, "ci": [ci_lo_raw, ci_hi_raw], "pValue": p_raw, "method": an.get("statisticalMethod")},
                                predicate_violated=f"null({null_val}) not in 95% CI => pValue <= 0.05",
                                explanation=f"95% CI [{ci_lo_raw}, {ci_hi_raw}] strictly excludes null={null_val}, yet reported pValue={p_raw} (>0.08).",
                                magnitude={"reported_p": p_iv.midpoint_float(), "null": float(null_val)},
                                **meta,
                            ))
                        elif ci_spans_null and p_iv.is_definitely_lt(Fraction(2, 100)):
                            wid = next_id_fn("INV-STAT")
                            out.append(Witness(
                                witness_id=wid, invariant_id="INV-STAT", sub_rule="ci_spans_null_but_sig_p",
                                severity_tier="STAT_CONTRADICTION",
                                severity_score=round(min(95.0, 78.0 + max(0.0, 17.0 - p_iv.midpoint_float() * 500.0)), 2),
                                data_timestamp=data_timestamp,
                                preconditions_verified=["two_sided_95_ci", "superiority_only", scale_tag, "no_adjusted_keywords", "margin_gt_5pct"],
                                json_paths=jp,
                                observed_values={"measure_title": m.get("title"), "paramType": pt, "paramValue": pv_raw, "ci": [ci_lo_raw, ci_hi_raw], "pValue": p_raw, "method": an.get("statisticalMethod")},
                                predicate_violated=f"null({null_val}) in 95% CI => pValue >= 0.05",
                                explanation=f"95% CI [{ci_lo_raw}, {ci_hi_raw}] comfortably spans null={null_val}, yet reported pValue={p_raw} (<0.02).",
                                magnitude={"reported_p": p_iv.midpoint_float(), "null": float(null_val)},
                                **meta,
                            ))

            # 3. Exact 2-arm unadjusted re-derivation (only when method explicitly unadjusted & 2 groupIds!)
            gids = an.get("groupIds") or []
            method_s = str(an.get("statisticalMethod") or "")
            if len(gids) != 2 or not all(g in denoms and g in gvals for g in gids):
                continue
            if _is_multiplicity_or_adjusted(an):
                continue
            g1, g2 = gids[0], gids[1]
            n1, n2 = denoms[g1], denoms[g2]
            if n1 < 5 or n2 < 5:
                continue

            # 3a. Binary 2x2 (COUNT_OF_PARTICIPANTS)
            if (
                param_m_type == "COUNT_OF_PARTICIPANTS"
                and "participant" in m_unit
                and _UNADJ_BINARY_RE.search(method_s)
                and p_iv is not None
            ):
                k1_f, _ = gvals[g1]
                k2_f, _ = gvals[g2]
                if not (k1_f.is_integer() and k2_f.is_integer()):
                    continue
                k1, k2 = int(k1_f), int(k2_f)
                if not (0 <= k1 <= n1 and 0 <= k2 <= n2):
                    continue
                table = [[k1, n1 - k1], [k2, n2 - k2]]
                _, p_fisher = stats.fisher_exact(table)
                p_candidates = [float(p_fisher)]
                try:
                    p_candidates.append(float(stats.chi2_contingency(table, correction=False).pvalue))
                    p_candidates.append(float(stats.chi2_contingency(table, correction=True).pvalue))
                except ValueError:
                    pass
                p_min, p_max = min(p_candidates), max(p_candidates)
                p_lo_r, p_hi_r = float(p_iv.lo), float(p_iv.hi)
                decision_flip = (p_hi_r < 0.04 and p_min > 0.08) or (p_lo_r > 0.08 and p_max < 0.04)
                huge_ratio = (p_lo_r > 0 and p_max > 0 and (p_lo_r > 20 * p_max or p_min > 20 * max(p_hi_r, 1e-12)))
                if decision_flip or huge_ratio:
                    wid = next_id_fn("INV-STAT")
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-STAT", sub_rule="binary_2x2_pvalue_mismatch",
                        severity_tier="STAT_CONTRADICTION",
                        severity_score=95.0 if decision_flip else 82.0,
                        data_timestamp=data_timestamp,
                        preconditions_verified=["unadjusted_binary_method", "2_arms", "exact_integer_counts", "no_adjusted_keywords"],
                        json_paths=jp,
                        observed_values={"measure_title": m.get("title"), "method": method_s, "table_2x2": table, "reported_p": p_raw, "recomputed_fisher_p": round(float(p_fisher), 6), "recomputed_range": [round(p_min, 6), round(p_max, 6)]},
                        predicate_violated="pValue_reported consistent with Fisher/Chi2(2x2)",
                        explanation=(
                            f"2x2 table {table} yields p in [{p_min:.4g}, {p_max:.4g}] (Fisher={p_fisher:.4g}), "
                            f"contradicting reported pValue='{p_raw}' (method='{method_s}')."
                        ),
                        magnitude={"decision_flip": decision_flip, "recomputed_fisher_p": float(p_fisher), "reported_p_mid": p_iv.midpoint_float()},
                        **meta,
                    ))

            # 3b. Continuous 2-arm (MEAN + STANDARD_DEVIATION) + explicit SE-entered-as-SD detector!
            if (
                param_m_type == "MEAN"
                and disp_m_type == "STANDARD_DEVIATION"
                and _UNADJ_CONT_RE.search(method_s)
                and p_iv is not None
            ):
                m1, sd1 = gvals[g1]
                m2, sd2 = gvals[g2]
                if sd1 is None or sd2 is None or sd1 <= 0 or sd2 <= 0:
                    continue
                _, p_welch = stats.ttest_ind_from_stats(m1, sd1, n1, m2, sd2, n2, equal_var=False)
                _, p_stud = stats.ttest_ind_from_stats(m1, sd1, n1, m2, sd2, n2, equal_var=True)
                p_min, p_max = min(float(p_welch), float(p_stud)), max(float(p_welch), float(p_stud))
                p_lo_r, p_hi_r = float(p_iv.lo), float(p_iv.hi)
                # Also check SE-as-SD hypothesis: true_sd = reported_sd * sqrt(N)
                _, p_se_as_sd = stats.ttest_ind_from_stats(m1, sd1 * math.sqrt(n1), n1, m2, sd2 * math.sqrt(n2), n2, equal_var=False)
                p_se_f = float(p_se_as_sd)
                is_se_bug = (
                    (p_hi_r < 0.04 and p_min > 0.08 or p_lo_r > 0.08 and p_max < 0.04)
                    and abs(p_se_f - p_iv.midpoint_float()) < 0.03
                    and abs(p_min - p_iv.midpoint_float()) > 0.05
                )
                decision_flip = (p_hi_r < 0.04 and p_min > 0.08) or (p_lo_r > 0.08 and p_max < 0.04)
                if is_se_bug or decision_flip:
                    wid = next_id_fn("INV-STAT")
                    sub = "se_entered_as_sd" if is_se_bug else "continuous_ttest_pvalue_mismatch"
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-STAT", sub_rule=sub,
                        severity_tier="STAT_CONTRADICTION",
                        severity_score=96.0 if is_se_bug else 89.0,
                        data_timestamp=data_timestamp,
                        preconditions_verified=["unadjusted_ttest_method", "2_arms", "mean_and_sd", "no_adjusted_keywords"],
                        json_paths=jp,
                        observed_values={
                            "measure_title": m.get("title"), "method": method_s,
                            "arm1": {"mean": m1, "sd": sd1, "n": n1}, "arm2": {"mean": m2, "sd": sd2, "n": n2},
                            "reported_p": p_raw, "recomputed_welch_p": round(float(p_welch), 6),
                            "recomputed_student_p": round(float(p_stud), 6),
                            "se_as_sd_p": round(p_se_f, 6),
                        },
                        predicate_violated="pValue_reported consistent with two-sample t-test",
                        explanation=(
                            f"Two-sample t-test yields p in [{p_min:.4g}, {p_max:.4g}], contradicting reported pValue='{p_raw}'."
                            + (f" Scaling spread by sqrt(N) reproduces p={p_se_f:.4g} (SE likely mislabeled as SD!)." if is_se_bug else "")
                        ),
                        magnitude={"se_as_sd": is_se_bug, "recomputed_welch_p": float(p_welch), "reported_p_mid": p_iv.midpoint_float()},
                        **meta,
                    ))

    if len(out) > 6:
        out.sort(key=lambda w: w.severity_score, reverse=True)
        out = out[:6]
    return out
