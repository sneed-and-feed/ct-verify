"""INV-BASE: Baseline characteristics exhaustiveness, GRIM percentage feasibility, and eligibility support."""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Any

from ct_verify.invariants.inv_flow import _study_meta
from ct_verify.logic.intervals import grim_percentage_feasible, parse_age_years, parse_int_strict, parse_numeric_interval
from ct_verify.logic.smt_flow import TOTAL_GROUP_RE
from ct_verify.schemas import Witness

_TOTAL_CAT_RE = re.compile(r"^\s*(total|overall)\s*$", re.I)


def _check_sex_partition(study: dict[str, Any], data_timestamp: str, meta: dict[str, Any], next_id_fn) -> list[Witness]:
    out: list[Witness] = []
    bc = (study.get("resultsSection") or {}).get("baselineCharacteristicsModule") or {}
    groups = bc.get("groups") or []
    denoms_top = {
        c["groupId"]: parse_int_strict(c.get("value"))
        for d in (bc.get("denoms") or [])
        if (d.get("units") or "").lower() == "participants"
        for c in (d.get("counts") or [])
        if c.get("groupId") is not None
    }
    elig = (study.get("protocolSection") or {}).get("eligibilityModule") or {}
    elig_sex = (elig.get("sex") or "ALL").upper()

    for m_idx, m in enumerate(bc.get("measures") or []):
        title = (m.get("title") or "").lower()
        if "sex" not in title and "gender" not in title:
            continue
        if (m.get("paramType") or "").upper() != "COUNT_OF_PARTICIPANTS":
            continue
        unit = (m.get("unitOfMeasure") or "").lower()
        if "participant" not in unit:
            continue
        # Only strictly check standard binary/ternary Sex measures without custom sub-strata
        classes = m.get("classes") or []
        if len(classes) != 1:
            continue
        cats = classes[0].get("categories") or []
        if len(cats) < 2:
            continue

        # Build measure-level then class-level denominator override if present
        denoms = dict(denoms_top)
        for d in (m.get("denoms") or []):
            if (d.get("units") or "").lower() == "participants":
                for c in d.get("counts") or []:
                    v = parse_int_strict(c.get("value"))
                    if c.get("groupId") and v is not None:
                        denoms[c["groupId"]] = v
        for d in (classes[0].get("denoms") or []):
            if (d.get("units") or "").lower() == "participants":
                for c in d.get("counts") or []:
                    v = parse_int_strict(c.get("value"))
                    if c.get("groupId") and v is not None:
                        denoms[c["groupId"]] = v

        # Check Sex-vs-Eligibility support violation AND categorical sum conservation
        by_group: dict[str, dict[str, int]] = {}
        for cat in cats:
            cname = (cat.get("title") or "").strip().lower()
            if _TOTAL_CAT_RE.match(cname):
                continue
            for meas in cat.get("measurements") or []:
                gid = meas.get("groupId")
                val = parse_int_strict(meas.get("value"))
                if gid is not None and val is not None:
                    by_group.setdefault(gid, {})[cname] = val

        # Sum check (ignore studies with "multiple" / "non-binary" overlap notes)
        group_titles = {g.get("id"): g.get("title", "") for g in groups}
        dyad_re = re.compile(r"\b(infant|infants|neonate|neonates|newborn|baby|babies|offspring|child|children|fetus|dyad|partner|spouse|caregiver|parent|father|husband|family|household|mother[- ]?infant|maternal[- ]?infant)\b", re.I)
        study_title = ((study.get("protocolSection") or {}).get("identificationModule") or {}).get("briefTitle") or ""
        elig_text = str(elig.get("eligibilityCriteria") or "")
        all_group_titles = " ".join(group_titles.values())
        pop_desc = (bc.get("populationDescription") or "") + " " + (m.get("populationDescription") or "")
        study_is_dyad = bool(dyad_re.search(f"{all_group_titles} {pop_desc} {study_title} {elig_text}"))
        for gid, cat_vals in by_group.items():
            # Eligibility-vs-observed sex check (skip Total rows & maternal-infant / partner / dyad studies)
            is_total_group = bool(TOTAL_GROUP_RE.match(group_titles.get(gid, "")))
            is_dyad = study_is_dyad or is_total_group
            female_n = sum(v for k, v in cat_vals.items() if k in ("female", "women", "girls"))
            male_n = sum(v for k, v in cat_vals.items() if k in ("male", "men", "boys"))
            if not is_dyad and elig_sex == "MALE" and female_n > 0:
                wid = next_id_fn("INV-BASE")
                out.append(Witness(
                    witness_id=wid,
                    invariant_id="INV-BASE",
                    sub_rule="sex_eligibility_contradiction",
                    severity_tier="HARD_UNSAT",
                    severity_score=round(min(98.0, 75.0 + min(23.0, female_n / 2.0)), 2),
                    data_timestamp=data_timestamp,
                    preconditions_verified=["eligibility_sex_MALE", "count_of_participants", "non_dyad_arm"],
                    json_paths=[
                        "protocolSection.eligibilityModule.sex",
                        f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}]",
                    ],
                    observed_values={"eligibility_sex": elig_sex, "group_id": gid, "group_title": group_titles.get(gid), "cats": cat_vals},
                    predicate_violated="eligibility.sex == 'MALE' => baseline.female == 0",
                    explanation=f"Trial restricted eligibility.sex='MALE', yet baseline arm {gid} reports {female_n} female participants.",
                    magnitude={"abs_diff": female_n, "rel_diff": female_n / max(denoms.get(gid) or 1, 1)},
                    **meta,
                ))
            elif not is_dyad and elig_sex == "FEMALE" and male_n > 0:
                wid = next_id_fn("INV-BASE")
                out.append(Witness(
                    witness_id=wid,
                    invariant_id="INV-BASE",
                    sub_rule="sex_eligibility_contradiction",
                    severity_tier="HARD_UNSAT",
                    severity_score=round(min(98.0, 75.0 + min(23.0, male_n / 2.0)), 2),
                    data_timestamp=data_timestamp,
                    preconditions_verified=["eligibility_sex_FEMALE", "count_of_participants", "non_dyad_arm"],
                    json_paths=[
                        "protocolSection.eligibilityModule.sex",
                        f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}]",
                    ],
                    observed_values={"eligibility_sex": elig_sex, "group_id": gid, "group_title": group_titles.get(gid), "cats": cat_vals},
                    predicate_violated="eligibility.sex == 'FEMALE' => baseline.male == 0",
                    explanation=f"Trial restricted eligibility.sex='FEMALE', yet baseline arm {gid} reports {male_n} male participants.",
                    magnitude={"abs_diff": male_n, "rel_diff": male_n / max(denoms.get(gid) or 1, 1)},
                    **meta,
                ))

            # Conservation sum check (only standard sex categories)
            std_keys = {"female", "male", "undifferentiated", "unknown", "not reported", "other", "missing", "intersex", "non-binary", "prefer not to answer"}
            if set(cat_vals.keys()).issubset(std_keys) and gid in denoms and denoms[gid] and denoms[gid] > 0:
                d_n = denoms[gid]
                s_val = sum(cat_vals.values())
                if s_val != d_n:
                    diff = s_val - d_n
                    wid = next_id_fn("INV-BASE")
                    tier = "HARD_UNSAT" if diff > 0 else "SOFT_ANOMALY"
                    base_score = 78.0 if diff > 0 else 56.0
                    out.append(Witness(
                        witness_id=wid,
                        invariant_id="INV-BASE",
                        sub_rule="sex_partition_sum_exceeds_denom" if diff > 0 else "sex_partition_sum_below_denom",
                        severity_tier=tier,
                        severity_score=round(min(95.0, base_score + min(15.0, abs(diff) / max(d_n, 1) * 40.0) + min(5.0, abs(diff) / 10.0)), 2),
                        data_timestamp=data_timestamp,
                        preconditions_verified=["count_of_participants", "standard_sex_categories_only", "single_class"],
                        json_paths=[f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}]"],
                        observed_values={"group_id": gid, "group_title": group_titles.get(gid), "denom": d_n, "sum_cats": s_val, "cats": cat_vals},
                        predicate_violated="sum(sex_categories) == denomCount",
                        explanation=f"Baseline sex partition in arm {gid} sums to {s_val}, but denominator is {d_n} (diff={diff:+d}).",
                        magnitude={"abs_diff": abs(diff), "signed_diff": diff, "rel_diff": abs(diff) / d_n},
                        **meta,
                    ))
    return out


def _check_age_and_grim(study: dict[str, Any], data_timestamp: str, meta: dict[str, Any], next_id_fn) -> list[Witness]:
    out: list[Witness] = []
    bc = (study.get("resultsSection") or {}).get("baselineCharacteristicsModule") or {}
    groups = bc.get("groups") or []
    group_titles = {g.get("id"): g.get("title", "") for g in groups}
    denoms_top = {
        c["groupId"]: parse_int_strict(c.get("value"))
        for d in (bc.get("denoms") or [])
        if (d.get("units") or "").lower() == "participants"
        for c in (d.get("counts") or [])
        if c.get("groupId") is not None
    }
    elig = (study.get("protocolSection") or {}).get("eligibilityModule") or {}
    min_elig = parse_age_years(elig.get("minimumAge"))
    max_elig = parse_age_years(elig.get("maximumAge"))

    for m_idx, m in enumerate(bc.get("measures") or []):
        title = (m.get("title") or "").strip().lower()
        param_type = (m.get("paramType") or "").upper()
        disp_type = (m.get("dispersionType") or "").upper()
        unit = (m.get("unitOfMeasure") or "").strip().lower()

        denoms = dict(denoms_top)
        for d in (m.get("denoms") or []):
            if (d.get("units") or "").lower() == "participants":
                for c in d.get("counts") or []:
                    v = parse_int_strict(c.get("value"))
                    if c.get("groupId") and v is not None:
                        denoms[c["groupId"]] = v

        # 1. Age continuous range sanity & eligibility bound (when unit == years and paramType in MEAN/MEDIAN)
        if "age" in title and unit == "years" and param_type in ("MEAN", "MEDIAN"):
            for c_idx, cls in enumerate(m.get("classes") or []):
                cls_denoms = dict(denoms)
                for d in (cls.get("denoms") or []):
                    if (d.get("units") or "").lower() == "participants":
                        for c in d.get("counts") or []:
                            v = parse_int_strict(c.get("value"))
                            if c.get("groupId") and v is not None:
                                cls_denoms[c["groupId"]] = v
                for cat in cls.get("categories") or []:
                    for meas in cat.get("measurements") or []:
                        gid = meas.get("groupId")
                        iv = parse_numeric_interval(meas.get("value"))
                        lo_iv = parse_numeric_interval(meas.get("lowerLimit"))
                        hi_iv = parse_numeric_interval(meas.get("upperLimit"))
                        sp_iv = parse_numeric_interval(meas.get("spread"))
                        if sp_iv is not None and disp_type == "STANDARD_DEVIATION" and sp_iv.is_definitely_lt(0):
                            wid = next_id_fn("INV-BASE")
                            out.append(Witness(
                                witness_id=wid, invariant_id="INV-BASE", sub_rule="negative_sd",
                                severity_tier="HARD_UNSAT", severity_score=92.0, data_timestamp=data_timestamp,
                                preconditions_verified=["dispersion_STANDARD_DEVIATION"],
                                json_paths=[f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}].classes[{c_idx}]"],
                                observed_values={"group_id": gid, "spread": meas.get("spread"), "value": meas.get("value")},
                                predicate_violated="SD >= 0",
                                explanation=f"Baseline age reports negative SD={meas.get('spread')} in arm {gid}.",
                                magnitude={"abs_diff": abs(sp_iv.midpoint_float())},
                                **meta,
                            ))
                        if disp_type == "FULL_RANGE" and lo_iv and hi_iv and iv:
                            if lo_iv.is_definitely_gt(hi_iv.hi) or iv.hi < lo_iv.lo or iv.lo > hi_iv.hi:
                                wid = next_id_fn("INV-BASE")
                                out.append(Witness(
                                    witness_id=wid, invariant_id="INV-BASE", sub_rule="age_outside_full_range",
                                    severity_tier="HARD_UNSAT", severity_score=88.0, data_timestamp=data_timestamp,
                                    preconditions_verified=["dispersion_FULL_RANGE"],
                                    json_paths=[f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}].classes[{c_idx}]"],
                                    observed_values={"group_id": gid, "value": meas.get("value"), "min": meas.get("lowerLimit"), "max": meas.get("upperLimit")},
                                    predicate_violated="min <= mean/median <= max",
                                    explanation=f"Baseline age {meas.get('value')} violates FULL_RANGE [{meas.get('lowerLimit')}, {meas.get('upperLimit')}] in arm {gid}.",
                                    magnitude={"abs_diff": float(max(lo_iv.lo - iv.hi, iv.lo - hi_iv.hi, lo_iv.lo - hi_iv.hi))},
                                    **meta,
                                ))
                            # Eligibility support bound on observed FULL_RANGE (flag > 1 year breach to ignore rounding at birthday!)
                            if min_elig is not None and lo_iv.is_definitely_lt(min_elig - Fraction(1)):
                                wid = next_id_fn("INV-BASE")
                                gap = float(min_elig - lo_iv.hi)
                                out.append(Witness(
                                    witness_id=wid, invariant_id="INV-BASE", sub_rule="age_below_eligibility_min",
                                    severity_tier="SOFT_ANOMALY",
                                    severity_score=round(min(86.0, 55.0 + min(30.0, gap * 2.0)), 2),
                                    data_timestamp=data_timestamp,
                                    preconditions_verified=["dispersion_FULL_RANGE", "unit_years", "gap_gt_1yr"],
                                    json_paths=["protocolSection.eligibilityModule.minimumAge", f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}].classes[{c_idx}]"],
                                    observed_values={"minimumAge": elig.get("minimumAge"), "observed_min": meas.get("lowerLimit"), "group_id": gid, "group_title": group_titles.get(gid)},
                                    predicate_violated="observed_min_age >= eligibility.minimumAge",
                                    explanation=f"Minimum observed age ({meas.get('lowerLimit')} yr) is {gap:.1f} yr below eligibility minimumAge ({elig.get('minimumAge')}).",
                                    magnitude={"abs_diff": round(gap, 2)},
                                    **meta,
                                ))
                            if max_elig is not None and hi_iv.is_definitely_gt(max_elig + Fraction(1)):
                                wid = next_id_fn("INV-BASE")
                                gap = float(hi_iv.lo - max_elig)
                                out.append(Witness(
                                    witness_id=wid, invariant_id="INV-BASE", sub_rule="age_above_eligibility_max",
                                    severity_tier="SOFT_ANOMALY",
                                    severity_score=round(min(86.0, 55.0 + min(30.0, gap * 2.0)), 2),
                                    data_timestamp=data_timestamp,
                                    preconditions_verified=["dispersion_FULL_RANGE", "unit_years", "gap_gt_1yr"],
                                    json_paths=["protocolSection.eligibilityModule.maximumAge", f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}].classes[{c_idx}]"],
                                    observed_values={"maximumAge": elig.get("maximumAge"), "observed_max": meas.get("upperLimit"), "group_id": gid, "group_title": group_titles.get(gid)},
                                    predicate_violated="observed_max_age <= eligibility.maximumAge",
                                    explanation=f"Maximum observed age ({meas.get('upperLimit')} yr) is {gap:.1f} yr above eligibility maximumAge ({elig.get('maximumAge')}).",
                                    magnitude={"abs_diff": round(gap, 2)},
                                    **meta,
                                ))

        # 2. GRIM feasibility on printed percentages (where unit is percentage of participants & denominator N is exact)
        if ("percentage of participants" in unit or unit == "%") and param_type == "NUMBER":
            # Only test small/moderate N (<= 99) with >=1 decimal place — where rounding actually constrains k!
            for c_idx, cls in enumerate(m.get("classes") or []):
                cls_denoms = dict(denoms)
                for d in (cls.get("denoms") or []):
                    if (d.get("units") or "").lower() == "participants":
                        for c in d.get("counts") or []:
                            v = parse_int_strict(c.get("value"))
                            if c.get("groupId") and v is not None:
                                cls_denoms[c["groupId"]] = v
                for cat in cls.get("categories") or []:
                    for meas in cat.get("measurements") or []:
                        gid = meas.get("groupId")
                        n = cls_denoms.get(gid) if gid else None
                        if not n or not (5 <= n <= 99):
                            continue
                        iv = parse_numeric_interval(meas.get("value"), domain_lo=Fraction(0), domain_hi=Fraction(100))
                        if not iv or iv.censored != "none" or (iv.decimals or 0) < 1:
                            continue
                        # Allow extra 0.051 slack when decimals==1? No: strict 0.5*10^-d first, only flag if STILL infeasible with 0.05% slack for d>=1 (beats IEEE rounding & banker's rounding!)
                        if iv.decimals == 1 and n > 95:
                            continue
                        ok, _ = grim_percentage_feasible(iv, n)
                        if not ok:
                            # Guard against >100% or negative percentages handled separately
                            wid = next_id_fn("INV-BASE")
                            if iv.is_definitely_gt(100) or iv.is_definitely_lt(0):
                                sub = "percentage_out_of_domain"
                                pred = "0 <= percentage <= 100"
                                expl = f"Baseline '{m.get('title')}' reports impossible percentage {meas.get('value')}% in arm {gid} (N={n})."
                                tier = "HARD_UNSAT"
                                score = 95.0
                            else:
                                # Also check with 1 ulp slack to ensure not banker's/truncation rounding artifact
                                slack = Fraction(1, 2) * (Fraction(1, 10) ** (iv.decimals or 1))
                                ok_slack, _ = grim_percentage_feasible(iv, n, slack=slack)
                                if ok_slack:
                                    continue
                                sub = "grim_percentage_infeasible"
                                pred = "exists k in [0, N]: 100*k/N in Interval(pct)"
                                expl = f"Baseline '{m.get('title')}' ({cat.get('title','')}) reports {meas.get('value')}% for N={n} in arm {gid}; no integer k yields this value even with truncation tolerance."
                                tier = "HARD_UNSAT"
                                score = 84.0
                            out.append(Witness(
                                witness_id=wid, invariant_id="INV-BASE", sub_rule=sub,
                                severity_tier=tier, severity_score=score, data_timestamp=data_timestamp,
                                preconditions_verified=["denom_participants_5_to_99", "decimals_ge_1", "strict_plus_truncation_slack"],
                                json_paths=[f"resultsSection.baselineCharacteristicsModule.measures[{m_idx}].classes[{c_idx}]"],
                                observed_values={"measure": m.get("title"), "category": cat.get("title"), "group_id": gid, "pct": meas.get("value"), "denom_N": n},
                                predicate_violated=pred,
                                explanation=expl,
                                magnitude={"denom_N": n, "decimals": iv.decimals},
                                **meta,
                            ))
    return out


def check_inv_base(study: dict[str, Any], data_timestamp: str, next_id_fn) -> list[Witness]:
    meta = _study_meta(study)
    out = _check_sex_partition(study, data_timestamp, meta, next_id_fn)
    out.extend(_check_age_and_grim(study, data_timestamp, meta, next_id_fn))
    # Cap duplicate GRIM witnesses per study so one broken table doesn't drown the docket
    if len(out) > 6:
        out.sort(key=lambda w: w.severity_score, reverse=True)
        out = out[:6]
    return out
