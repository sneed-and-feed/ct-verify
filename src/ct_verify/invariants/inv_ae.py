"""INV-AE: Adverse Events conservation, Frechet union bounds, mortality consistency, and exposure anomalies."""

from __future__ import annotations

from typing import Any

from ct_verify.invariants.inv_flow import _study_meta
from ct_verify.logic.intervals import parse_int_strict, parse_numeric_interval
from ct_verify.logic.smt_flow import TOTAL_GROUP_RE
from ct_verify.schemas import Witness


def _check_event_list(
    events: list[dict[str, Any]],
    kind: str,  # "seriousEvents" or "otherEvents"
    summary_key_aff: str,
    summary_key_risk: str,
    freq_threshold_pct: float | None,
    ev_groups: dict[str, dict[str, Any]],
    data_timestamp: str,
    meta: dict[str, Any],
    next_id_fn,
) -> list[Witness]:
    out: list[Witness] = []
    max_aff_by_g: dict[str, int] = {}
    sum_aff_by_g: dict[str, int] = {}

    for e_idx, ev in enumerate(events):
        term = ev.get("term") or ""
        for st in ev.get("stats") or []:
            gid = st.get("groupId")
            if not gid:
                continue
            n_aff = st.get("numAffected")
            n_risk = st.get("numAtRisk")
            n_ev = st.get("numEvents")

            if isinstance(n_aff, int):
                max_aff_by_g[gid] = max(max_aff_by_g.get(gid, 0), n_aff)
                sum_aff_by_g[gid] = sum_aff_by_g.get(gid, 0) + n_aff
                if isinstance(n_ev, int) and n_ev < n_aff:
                    wid = next_id_fn("INV-AE")
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-AE", sub_rule="num_events_less_than_affected",
                        severity_tier="HARD_UNSAT", severity_score=86.0,
                        data_timestamp=data_timestamp,
                        preconditions_verified=["exact_integer_fields"],
                        json_paths=[f"resultsSection.adverseEventsModule.{kind}[{e_idx}].stats"],
                        observed_values={"term": term, "group_id": gid, "numAffected": n_aff, "numEvents": n_ev},
                        predicate_violated="numEvents >= numAffected",
                        explanation=f"{kind} '{term}' arm {gid}: numEvents={n_ev} < numAffected={n_aff}.",
                        magnitude={"abs_diff": n_aff - n_ev, "rel_diff": (n_aff - n_ev) / max(n_aff, 1)},
                        **meta,
                    ))
                if isinstance(n_risk, int) and n_aff > n_risk:
                    wid = next_id_fn("INV-AE")
                    out.append(Witness(
                        witness_id=wid, invariant_id="INV-AE", sub_rule="num_affected_exceeds_at_risk",
                        severity_tier="HARD_UNSAT",
                        severity_score=round(min(100.0, 88.0 + min(12.0, (n_aff - n_risk) / max(n_risk, 1) * 20.0)), 2),
                        data_timestamp=data_timestamp,
                        preconditions_verified=["exact_integer_fields"],
                        json_paths=[f"resultsSection.adverseEventsModule.{kind}[{e_idx}].stats"],
                        observed_values={"term": term, "group_id": gid, "numAffected": n_aff, "numAtRisk": n_risk, "numEvents": n_ev},
                        predicate_violated="0 <= numAffected <= numAtRisk",
                        explanation=f"{kind} '{term}' arm {gid}: numAffected={n_aff} > numAtRisk={n_risk}.",
                        magnitude={"abs_diff": n_aff - n_risk, "rel_diff": (n_aff - n_risk) / max(n_risk, 1)},
                        **meta,
                    ))

    # Frechet union bounds: max_i(term_i.numAffected) <= groupTotal <= sum_i(term_i.numAffected)
    for gid, g in ev_groups.items():
        tot_aff = g.get(summary_key_aff)
        tot_risk = g.get(summary_key_risk)
        if not isinstance(tot_aff, int):
            continue
        if isinstance(tot_risk, int) and tot_aff > tot_risk:
            wid = next_id_fn("INV-AE")
            out.append(Witness(
                witness_id=wid, invariant_id="INV-AE", sub_rule="event_group_affected_exceeds_at_risk",
                severity_tier="HARD_UNSAT", severity_score=96.0,
                data_timestamp=data_timestamp,
                preconditions_verified=["event_group_summary_int"],
                json_paths=["resultsSection.adverseEventsModule.eventGroups"],
                observed_values={"group_id": gid, "field": summary_key_aff, "numAffected": tot_aff, "numAtRisk": tot_risk},
                predicate_violated=f"{summary_key_aff} <= {summary_key_risk}",
                explanation=f"AE summary arm {gid}: {summary_key_aff}={tot_aff} > {summary_key_risk}={tot_risk}.",
                magnitude={"abs_diff": tot_aff - tot_risk},
                **meta,
            ))
        if gid in max_aff_by_g and max_aff_by_g[gid] > tot_aff:
            wid = next_id_fn("INV-AE")
            out.append(Witness(
                witness_id=wid, invariant_id="INV-AE", sub_rule="frechet_lower_bound_violated",
                severity_tier="HARD_UNSAT",
                severity_score=round(min(99.0, 86.0 + min(13.0, (max_aff_by_g[gid] - tot_aff) / max(tot_aff, 1) * 10.0)), 2),
                data_timestamp=data_timestamp,
                preconditions_verified=["single_term_exceeds_reported_union_total"],
                json_paths=[f"resultsSection.adverseEventsModule.{kind}", "resultsSection.adverseEventsModule.eventGroups"],
                observed_values={"group_id": gid, "max_single_term_affected": max_aff_by_g[gid], summary_key_aff: tot_aff},
                predicate_violated=f"max_term(numAffected) <= {summary_key_aff}",
                explanation=(
                    f"Frechet lower-bound violation in arm {gid}: a single {kind} term affects "
                    f"{max_aff_by_g[gid]} subjects, exceeding total {summary_key_aff}={tot_aff}."
                ),
                magnitude={"abs_diff": max_aff_by_g[gid] - tot_aff, "rel_diff": (max_aff_by_g[gid] - tot_aff) / max(tot_aff, 1)},
                **meta,
            ))
        # Upper Frechet bound ONLY for seriousEvents (because otherEvents may be truncated; seriousEvents are ALL reported!)
        if kind == "seriousEvents" and gid in sum_aff_by_g and tot_aff > sum_aff_by_g[gid]:
            wid = next_id_fn("INV-AE")
            out.append(Witness(
                witness_id=wid, invariant_id="INV-AE", sub_rule="frechet_upper_bound_violated",
                severity_tier="HARD_UNSAT", severity_score=90.0,
                data_timestamp=data_timestamp,
                preconditions_verified=["seriousEvents_complete_reporting"],
                json_paths=[f"resultsSection.adverseEventsModule.{kind}", "resultsSection.adverseEventsModule.eventGroups"],
                observed_values={"group_id": gid, "sum_term_affected": sum_aff_by_g[gid], summary_key_aff: tot_aff},
                predicate_violated=f"{summary_key_aff} <= sum_term(numAffected)",
                explanation=(
                    f"Frechet upper-bound violation in arm {gid}: {summary_key_aff}={tot_aff} exceeds "
                    f"the sum of all listed seriousEvent terms ({sum_aff_by_g[gid]})."
                ),
                magnitude={"abs_diff": tot_aff - sum_aff_by_g[gid], "rel_diff": (tot_aff - sum_aff_by_g[gid]) / max(tot_aff, 1)},
                **meta,
            ))
    return out


def check_inv_ae(study: dict[str, Any], data_timestamp: str, next_id_fn) -> list[Witness]:
    ae = (study.get("resultsSection") or {}).get("adverseEventsModule") or {}
    ev_group_list = ae.get("eventGroups") or []
    if not ev_group_list:
        return []
    meta = _study_meta(study)
    ev_groups = {g["id"]: g for g in ev_group_list if g.get("id")}
    freq_iv = parse_numeric_interval(ae.get("frequencyThreshold"))
    freq_pct = freq_iv.midpoint_float() if freq_iv else None

    out: list[Witness] = []
    out.extend(_check_event_list(
        ae.get("seriousEvents") or [], "seriousEvents", "seriousNumAffected", "seriousNumAtRisk",
        None, ev_groups, data_timestamp, meta, next_id_fn,
    ))
    out.extend(_check_event_list(
        ae.get("otherEvents") or [], "otherEvents", "otherNumAffected", "otherNumAtRisk",
        freq_pct, ev_groups, data_timestamp, meta, next_id_fn,
    ))

    # Deaths-vs-Serious consistency and Enrollment-vs-AE-AtRisk massive jump
    enr = meta.get("enrollment_count")
    enr_type = ((study.get("protocolSection") or {}).get("designModule") or {}).get("enrollmentInfo", {}).get("type")
    total_risk = 0
    for gid, g in ev_groups.items():
        d_aff, d_risk = g.get("deathsNumAffected"), g.get("deathsNumAtRisk")
        s_aff = g.get("seriousNumAffected")
        if isinstance(d_aff, int) and isinstance(d_risk, int) and d_aff > d_risk:
            wid = next_id_fn("INV-AE")
            out.append(Witness(
                witness_id=wid, invariant_id="INV-AE", sub_rule="deaths_exceed_at_risk",
                severity_tier="HARD_UNSAT", severity_score=99.0, data_timestamp=data_timestamp,
                preconditions_verified=["exact_integer_fields"],
                json_paths=["resultsSection.adverseEventsModule.eventGroups"],
                observed_values={"group_id": gid, "deathsNumAffected": d_aff, "deathsNumAtRisk": d_risk},
                predicate_violated="deathsNumAffected <= deathsNumAtRisk",
                explanation=f"AE summary arm {gid}: deathsNumAffected={d_aff} > deathsNumAtRisk={d_risk}.",
                magnitude={"abs_diff": d_aff - d_risk},
                **meta,
            ))
        # Check deaths > serious (NOTE: non-treatment-emergent deaths can occasionally sit outside SAE in CT.gov;
        # mark as SOFT_ANOMALY for Wave 2 inspection unless deathsNumAtRisk == seriousNumAtRisk and huge gap!)
        if isinstance(d_aff, int) and isinstance(s_aff, int) and d_aff > s_aff and d_aff >= 3:
            # Keep soft because CT.gov allows all-cause mortality outside serious AEs (e.g. disease progression)!
            wid = next_id_fn("INV-AE")
            out.append(Witness(
                witness_id=wid, invariant_id="INV-AE", sub_rule="deaths_exceed_serious_affected",
                severity_tier="SOFT_ANOMALY",
                severity_score=round(min(82.0, 52.0 + min(25.0, (d_aff - s_aff) * 2.0)), 2),
                data_timestamp=data_timestamp,
                preconditions_verified=["deaths_ge_3", "note_all_cause_may_differ_from_sae"],
                json_paths=["resultsSection.adverseEventsModule.eventGroups"],
                observed_values={"group_id": gid, "deathsNumAffected": d_aff, "seriousNumAffected": s_aff, "group_title": g.get("title")},
                predicate_violated="deathsNumAffected <= seriousNumAffected (audit check)",
                explanation=f"Arm {gid} reports {d_aff} all-cause deaths vs only {s_aff} seriousNumAffected (check if progression/off-period deaths explain gap).",
                magnitude={"abs_diff": d_aff - s_aff},
                **meta,
            ))
        if not TOTAL_GROUP_RE.match(g.get("title") or ""):
            r_max = max((v for v in (g.get("seriousNumAtRisk"), g.get("otherNumAtRisk"), g.get("deathsNumAtRisk")) if isinstance(v, int)), default=0)
            total_risk += r_max

    # Check massive AE at-risk vs ACTUAL enrollment (> 2.5x + > 50 subjects to skip crossover/2-period/multi-unit/multi-epoch!)
    import re as _re
    _ae_skip_group_re = _re.compile(
        r"\b(total|overall|all\s+subjects|all\s+patients|all\s+participants|combined|pooled|pretreatment|pre-treatment|run-in|screening|ocular|nonocular|eye|eyes|teeth|tooth|lesion|lesions|site|sites|cycle|cycles|infant\s+series|post[- ]?infant|toddler|after\s+vax|vax\s*\d+|core\s+study|follow[- ]?up|open[- ]?label\s+phase|double[- ]?blind\s+phase|extension\s+phase|booster)\b",
        _re.I,
    )
    _ae_unit_blob = " ".join([str(ae.get("timeFrame") or ""), str(ae.get("description") or ""), " ".join(str(g.get("title") or "") for g in ev_groups.values())])
    non_summary_risk = 0
    has_non_person_unit = bool(_re.search(r"\b(ocular|nonocular|eye|eyes|tooth|teeth|lesions|implants|joints|injections|doses|cycles|hands|feet|ears|nostrils)\b", _ae_unit_blob, _re.I))
    for g in ev_groups.values():
        if not _ae_skip_group_re.search(g.get("title") or "") and not TOTAL_GROUP_RE.match(g.get("title") or ""):
            r_max = max((v for v in (g.get("seriousNumAtRisk"), g.get("otherNumAtRisk"), g.get("deathsNumAtRisk")) if isinstance(v, int)), default=0)
            non_summary_risk += r_max
    model = ((study.get("protocolSection") or {}).get("designModule") or {}).get("designInfo", {}).get("interventionModel", "")
    if enr_type == "ACTUAL" and isinstance(enr, int) and enr >= 20 and model not in ("CROSSOVER", "SEQUENTIAL") and not has_non_person_unit and non_summary_risk > int(2.5 * enr) and (non_summary_risk - enr) >= 50:
        wid = next_id_fn("INV-AE")
        ratio = non_summary_risk / enr
        out.append(Witness(
            witness_id=wid, invariant_id="INV-AE", sub_rule="ae_at_risk_far_exceeds_enrollment",
            severity_tier="SOFT_ANOMALY",
            severity_score=round(min(92.0, 62.0 + min(30.0, ratio * 3.0)), 2),
            data_timestamp=data_timestamp,
            preconditions_verified=["actual_enrollment", "non_crossover_non_sequential", "excluded_summary_and_non_person_units", "ratio_gt_2.5x"],
            json_paths=["protocolSection.designModule.enrollmentInfo", "resultsSection.adverseEventsModule.eventGroups"],
            observed_values={"actual_enrollment": enr, "sum_ae_numAtRisk": non_summary_risk, "ratio": round(ratio, 2), "n_event_groups": len(ev_groups)},
            predicate_violated="sum(AE.numAtRisk) <= 2.5 * EnrollmentCount (non-crossover)",
            explanation=f"Sum of AE numAtRisk across non-summary groups is {non_summary_risk} vs ACTUAL EnrollmentCount={enr} ({ratio:.2f}x — check duplicate arm/pooled/exposure-unit bug).",
            magnitude={"abs_diff": non_summary_risk - enr, "ratio": round(ratio, 2)},
            **meta,
        ))

    if len(out) > 6:
        out.sort(key=lambda w: w.severity_score, reverse=True)
        out = out[:6]
    return out
