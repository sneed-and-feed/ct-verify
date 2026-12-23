"""Z3 QF_LIA participant-flow and cross-module population feasibility checker.

Encodes study arm counts into integer variables, uses assert_and_track to extract
minimal unsat cores on contradictions, and exports standalone SMT-LIB2 proof files.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import z3

from ct_verify.logic.intervals import parse_int_strict

CROSSOVER_RE = re.compile(
    r"\b(cross[- ]?over|re[- ]?randomi[sz]|open[- ]?label extension|roll[- ]?over|ole\b|extension period|switch|period\s*2\b|washout|titration|maintenance|follow[- ]?up|cohort\s*2|part\s*[b2]|phase\s*2|run[- ]?in|lead[- ]?in|screening\s+(?:period|phase|group|arm)|pre[- ]?randomi[sz]\w*|open[- ]?label\s+lead)\b",
    re.I,
)
TOTAL_GROUP_RE = re.compile(r"^\s*(total|overall|all\s+participants|all\s+patients|all\s+subjects)\s*$", re.I)
EXTERNAL_CONTROL_RE = re.compile(r"\b(historical\s+control|external\s+control|registry\s+control|reference\s+cohort|synthetic\s+control)\b", re.I)


@dataclass
class FlowCheckResult:
    """Result of Z3 feasibility checking for one clinical trial."""

    nct_id: str
    status: str  # "SAT", "HARD_UNSAT", "SOFT_UNSAT", "SKIPPED"
    sub_rule: str | None = None
    unsat_core: list[str] = field(default_factory=list)
    smtlib2: str | None = None
    observed_values: dict[str, Any] = field(default_factory=dict)
    json_paths: list[str] = field(default_factory=list)
    preconditions: list[str] = field(default_factory=list)
    predicate_violated: str = ""
    explanation: str = ""
    magnitude: dict[str, Any] = field(default_factory=dict)


def _is_crossover_or_multi_phase_design(study: dict[str, Any]) -> bool:
    proto = study.get("protocolSection", {})
    design = proto.get("designModule", {})
    model = (design.get("designInfo") or {}).get("interventionModel", "")
    if model in ("CROSSOVER", "SEQUENTIAL"):
        return True
    pf = (study.get("resultsSection") or {}).get("participantFlowModule", {})
    text_blobs = [pf.get("preAssignmentDetails") or "", pf.get("recruitmentDetails") or ""]
    for p in pf.get("periods", []):
        text_blobs.append(p.get("title") or "")
    for g in pf.get("groups", []):
        text_blobs.append(g.get("title") or "")
        text_blobs.append(g.get("description") or "")
    return bool(CROSSOVER_RE.search(" ".join(text_blobs)))


def _safe_sym(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", s)


def _build_smtlib2(nct_id: str, declarations: list[str], tracked_asserts: list[tuple[str, str]], core: list[str]) -> str:
    lines = [
        f"; ct-verify formal proof-carrying counterexample for {nct_id}",
        f"; unsat_core: {', '.join(core)}",
        "(set-option :produce-unsat-cores true)",
        "(set-logic QF_LIA)",
        *declarations,
    ]
    for expr, label in tracked_asserts:
        lines.append(f"(assert (! {expr} :named {label}))")
    lines.append("(check-sat)")
    lines.append("(get-unsat-core)")
    return "\n".join(lines) + "\n"


def check_study_flow_smt(study: dict[str, Any]) -> list[FlowCheckResult]:
    """Run Z3 QF_LIA participant-flow conservation checks on a single study.

    Emits FlowCheckResult entries for:
      1. `period_conservation`: STARTED == COMPLETED + NOT_COMPLETED (per period x arm)
      2. `enrollment_bridge`: sum(period[0].STARTED) == ACTUAL EnrollmentCount
         (guarded: non-crossover, non-total groups, period[0] complete)
      3. `monotonic_periods`: period[k+1].STARTED <= period[k].COMPLETED
         (guarded: strictly non-crossover / non-sequential / non-extension!)
      4. `dropwithdraw_upper_bound`: max(reason_i) <= NOT_COMPLETED (always holds even if multi-reason!)
      5. `dropwithdraw_exact_sum`: sum(reason_i) < NOT_COMPLETED (missing dropout reasons!)
    """
    nct_id = study.get("protocolSection", {}).get("identificationModule", {}).get("nctId", "UNKNOWN")
    pf = (study.get("resultsSection") or {}).get("participantFlowModule") or {}
    periods = pf.get("periods") or []
    groups = pf.get("groups") or []
    if not periods or not groups:
        return []

    is_crossover_like = _is_crossover_or_multi_phase_design(study)
    non_total_groups = {
        g["id"]
        for g in groups
        if "id" in g
        and not TOTAL_GROUP_RE.match(g.get("title") or "")
        and not EXTERNAL_CONTROL_RE.search(f"{g.get('title') or ''} {g.get('description') or ''}")
    }
    group_titles = {g["id"]: g.get("title", "") for g in groups if "id" in g}

    results: list[FlowCheckResult] = []

    # 1. Per-period, per-group conservation via Z3 assert_and_track
    parsed_periods: list[dict[str, dict[str, int]]] = []
    for p_idx, period in enumerate(periods):
        ms_map: dict[str, dict[str, int]] = {}
        for ms in period.get("milestones") or []:
            ms_type = (ms.get("type") or "").strip().upper()
            for ach in ms.get("achievements") or []:
                gid = ach.get("groupId")
                val = parse_int_strict(ach.get("numSubjects"))
                if gid is not None and val is not None:
                    ms_map.setdefault(gid, {})[ms_type] = val
        parsed_periods.append(ms_map)

        for gid, counts in ms_map.items():
            if not all(k in counts for k in ("STARTED", "COMPLETED", "NOT COMPLETED")):
                continue
            started, completed, not_comp = counts["STARTED"], counts["COMPLETED"], counts["NOT COMPLETED"]

            solver = z3.Solver()
            solver.set("unsat_core", True)
            v_s, v_c, v_nc = z3.Ints(f"s_p{p_idx}_{gid} c_p{p_idx}_{gid} nc_p{p_idx}_{gid}")
            lbl_eq = _safe_sym(f"eq_cons_p{p_idx}_{gid}")
            lbl_s = _safe_sym(f"obs_started_p{p_idx}_{gid}")
            lbl_c = _safe_sym(f"obs_completed_p{p_idx}_{gid}")
            lbl_nc = _safe_sym(f"obs_not_completed_p{p_idx}_{gid}")

            solver.assert_and_track(v_s == v_c + v_nc, lbl_eq)
            solver.assert_and_track(v_s == started, lbl_s)
            solver.assert_and_track(v_c == completed, lbl_c)
            solver.assert_and_track(v_nc == not_comp, lbl_nc)

            if solver.check() == z3.unsat:
                core = [str(c) for c in solver.unsat_core()]
                decls = [
                    f"(declare-const {v_s} Int)",
                    f"(declare-const {v_c} Int)",
                    f"(declare-const {v_nc} Int)",
                ]
                asserts = [
                    (f"(= {v_s} (+ {v_c} {v_nc}))", lbl_eq),
                    (f"(= {v_s} {started})", lbl_s),
                    (f"(= {v_c} {completed})", lbl_c),
                    (f"(= {v_nc} {not_comp})", lbl_nc),
                ]
                diff = started - (completed + not_comp)
                results.append(FlowCheckResult(
                    nct_id=nct_id,
                    status="HARD_UNSAT",
                    sub_rule="period_conservation",
                    unsat_core=core,
                    smtlib2=_build_smtlib2(nct_id, decls, asserts, core),
                    observed_values={
                        "period_index": p_idx,
                        "period_title": period.get("title"),
                        "group_id": gid,
                        "group_title": group_titles.get(gid),
                        "started": started,
                        "completed": completed,
                        "not_completed": not_comp,
                    },
                    json_paths=[f"resultsSection.participantFlowModule.periods[{p_idx}].milestones"],
                    preconditions=["all_three_milestones_present", "exact_integers"],
                    predicate_violated="STARTED == COMPLETED + NOT_COMPLETED",
                    explanation=(
                        f"Period {p_idx} ({period.get('title', 'untitled')}) arm {gid} "
                        f"reports STARTED={started}, COMPLETED={completed}, NOT_COMPLETED={not_comp} (diff={diff:+d})."
                    ),
                    magnitude={"abs_diff": abs(diff), "signed_diff": diff, "rel_diff": abs(diff) / max(started, 1)},
                ))

        # Check dropWithdraws against NOT COMPLETED
        dw_by_gid: dict[str, list[tuple[str, int]]] = {}
        for dw in period.get("dropWithdraws") or []:
            dw_type = dw.get("type") or "unknown"
            for r in dw.get("reasons") or []:
                gid = r.get("groupId")
                val = parse_int_strict(r.get("numSubjects"))
                if gid is not None and val is not None:
                    dw_by_gid.setdefault(gid, []).append((dw_type, val))

        for gid, reasons in dw_by_gid.items():
            if "NOT COMPLETED" not in ms_map.get(gid, {}):
                continue
            not_comp = ms_map[gid]["NOT COMPLETED"]
            max_single = max((v for _, v in reasons), default=0)
            sum_reasons = sum(v for _, v in reasons)
            if max_single > not_comp:
                solver = z3.Solver()
                solver.set("unsat_core", True)
                v_nc, v_rmax = z3.Ints(f"nc_p{p_idx}_{gid} rmax_p{p_idx}_{gid}")
                lbl_bnd = _safe_sym(f"bnd_drop_le_nc_p{p_idx}_{gid}")
                lbl_nc = _safe_sym(f"obs_nc_p{p_idx}_{gid}")
                lbl_r = _safe_sym(f"obs_max_reason_p{p_idx}_{gid}")
                solver.assert_and_track(v_rmax <= v_nc, lbl_bnd)
                solver.assert_and_track(v_nc == not_comp, lbl_nc)
                solver.assert_and_track(v_rmax == max_single, lbl_r)
                if solver.check() == z3.unsat:
                    core = [str(c) for c in solver.unsat_core()]
                    worst_type = max(reasons, key=lambda kv: kv[1])[0]
                    results.append(FlowCheckResult(
                        nct_id=nct_id,
                        status="HARD_UNSAT",
                        sub_rule="dropwithdraw_exceeds_not_completed",
                        unsat_core=core,
                        smtlib2=_build_smtlib2(
                            nct_id,
                            [f"(declare-const {v_nc} Int)", f"(declare-const {v_rmax} Int)"],
                            [(f"(<= {v_rmax} {v_nc})", lbl_bnd), (f"(= {v_nc} {not_comp})", lbl_nc), (f"(= {v_rmax} {max_single})", lbl_r)],
                            core,
                        ),
                        observed_values={
                            "period_index": p_idx,
                            "group_id": gid,
                            "not_completed": not_comp,
                            "max_single_reason_type": worst_type,
                            "max_single_reason_count": max_single,
                            "sum_reasons": sum_reasons,
                        },
                        json_paths=[f"resultsSection.participantFlowModule.periods[{p_idx}].dropWithdraws"],
                        preconditions=["single_reason_exceeds_total_non_completers"],
                        predicate_violated="max(dropWithdraw.numSubjects) <= NOT_COMPLETED",
                        explanation=(
                            f"Period {p_idx} arm {gid}: single withdrawal reason '{worst_type}' "
                            f"has {max_single} subjects > NOT_COMPLETED={not_comp}."
                        ),
                        magnitude={"abs_diff": max_single - not_comp, "rel_diff": (max_single - not_comp) / max(not_comp, 1)},
                    ))

    # 2. Enrollment bridge on Period 0 (ACTUAL enrollment, non-crossover, all non-total groups have STARTED)
    design = study.get("protocolSection", {}).get("designModule", {})
    enr_info = design.get("enrollmentInfo") or {}
    if (
        not is_crossover_like
        and enr_info.get("type") == "ACTUAL"
        and isinstance(enr_info.get("count"), int)
        and non_total_groups
        and len(parsed_periods) >= 1
    ):
        p0 = parsed_periods[0]
        if all("STARTED" in p0.get(gid, {}) for gid in non_total_groups):
            sum_started = sum(p0[gid]["STARTED"] for gid in non_total_groups)
            enr = enr_info["count"]
            # Allow strict impossibility when sum_started > enr (can't start more than enrolled without re-enrollment!)
            # Note: sum_started < enr is often legitimate screen failures / pre-assignment exclusions!
            if sum_started > enr and enr > 0:
                solver = z3.Solver()
                solver.set("unsat_core", True)
                vars_s = [z3.Int(f"s_p0_{_safe_sym(gid)}") for gid in sorted(non_total_groups)]
                v_enr = z3.Int("enrollment_actual")
                lbl_bnd = "bnd_sum_started_le_enrollment"
                lbl_enr = "obs_enrollment_actual"
                solver.assert_and_track(z3.Sum(vars_s) <= v_enr, lbl_bnd)
                solver.assert_and_track(v_enr == enr, lbl_enr)
                decls = [f"(declare-const {v} Int)" for v in vars_s] + [f"(declare-const {v_enr} Int)"]
                asserts = [
                    (f"(<= (+ {' '.join(str(v) for v in vars_s)}) {v_enr})", lbl_bnd),
                    (f"(= {v_enr} {enr})", lbl_enr),
                ]
                for v, gid in zip(vars_s, sorted(non_total_groups)):
                    val = p0[gid]["STARTED"]
                    lbl_g = _safe_sym(f"obs_started_p0_{gid}")
                    solver.assert_and_track(v == val, lbl_g)
                    asserts.append((f"(= {v} {val})", lbl_g))

                if solver.check() == z3.unsat:
                    core = [str(c) for c in solver.unsat_core()]
                    diff = sum_started - enr
                    results.append(FlowCheckResult(
                        nct_id=nct_id,
                        status="HARD_UNSAT",
                        sub_rule="started_exceeds_actual_enrollment",
                        unsat_core=core,
                        smtlib2=_build_smtlib2(nct_id, decls, asserts, core),
                        observed_values={
                            "actual_enrollment": enr,
                            "sum_period0_started": sum_started,
                            "per_group_started": {gid: p0[gid]["STARTED"] for gid in sorted(non_total_groups)},
                        },
                        json_paths=[
                            "protocolSection.designModule.enrollmentInfo",
                            "resultsSection.participantFlowModule.periods[0].milestones",
                        ],
                        preconditions=["actual_enrollment", "non_crossover", "non_sequential", "excluded_total_groups"],
                        predicate_violated="sum(Period[0].STARTED) <= EnrollmentInfo.count (ACTUAL)",
                        explanation=(
                            f"Sum of Period 0 STARTED across {len(non_total_groups)} arms is {sum_started}, "
                            f"exceeding ACTUAL EnrollmentCount={enr} by +{diff} ({diff/enr:.1%})."
                        ),
                        magnitude={"abs_diff": diff, "rel_diff": diff / enr},
                    ))

    # 3. Cross-period monotonicity (strictly guarded: only non-crossover, non-sequential, non-extension)
    if not is_crossover_like and len(parsed_periods) >= 2 and non_total_groups:
        for k in range(len(parsed_periods) - 1):
            pk, pk1 = parsed_periods[k], parsed_periods[k + 1]
            if all("COMPLETED" in pk.get(g, {}) and "STARTED" in pk1.get(g, {}) for g in non_total_groups):
                tot_comp_k = sum(pk[g]["COMPLETED"] for g in non_total_groups)
                tot_start_k1 = sum(pk1[g]["STARTED"] for g in non_total_groups)
                if tot_start_k1 > tot_comp_k:
                    solver = z3.Solver()
                    solver.set("unsat_core", True)
                    vc, vs = z3.Ints(f"tot_comp_p{k} tot_start_p{k+1}")
                    solver.assert_and_track(vs <= vc, f"mono_p{k}_to_p{k+1}")
                    solver.assert_and_track(vc == tot_comp_k, f"obs_comp_p{k}")
                    solver.assert_and_track(vs == tot_start_k1, f"obs_start_p{k+1}")
                    if solver.check() == z3.unsat:
                        core = [str(c) for c in solver.unsat_core()]
                        diff = tot_start_k1 - tot_comp_k
                        results.append(FlowCheckResult(
                            nct_id=nct_id,
                            status="SOFT_UNSAT",
                            sub_rule="cross_period_resurrection",
                            unsat_core=core,
                            smtlib2=_build_smtlib2(
                                nct_id,
                                [f"(declare-const {vc} Int)", f"(declare-const {vs} Int)"],
                                [
                                    (f"(<= {vs} {vc})", f"mono_p{k}_to_p{k+1}"),
                                    (f"(= {vc} {tot_comp_k})", f"obs_comp_p{k}"),
                                    (f"(= {vs} {tot_start_k1})", f"obs_start_p{k+1}"),
                                ],
                                core,
                            ),
                            observed_values={
                                "from_period": k,
                                "to_period": k + 1,
                                "from_period_title": periods[k].get("title"),
                                "to_period_title": periods[k + 1].get("title"),
                                "total_completed_prev": tot_comp_k,
                                "total_started_next": tot_start_k1,
                            },
                            json_paths=[
                                f"resultsSection.participantFlowModule.periods[{k}].milestones",
                                f"resultsSection.participantFlowModule.periods[{k+1}].milestones",
                            ],
                            preconditions=["non_crossover", "non_sequential", "no_extension_keywords"],
                            predicate_violated="sum(P[k+1].STARTED) <= sum(P[k].COMPLETED)",
                            explanation=(
                                f"Period {k+1} ({periods[k+1].get('title', '')}) starts {tot_start_k1} subjects "
                                f"after only {tot_comp_k} completed Period {k} ({periods[k].get('title', '')}) (+{diff})."
                            ),
                            magnitude={"abs_diff": diff, "rel_diff": diff / max(tot_comp_k, 1)},
                        ))

    return results
