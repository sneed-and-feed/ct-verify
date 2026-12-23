"""INV-TEMP and INV-SCHEMA: Temporal interval partial-order & NLM pipeline checks across all ~617K studies."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ct_verify.logic.dates import parse_date_interval
from ct_verify.schemas import Witness


def _proto_meta(study: dict[str, Any]) -> dict[str, Any]:
    proto = study.get("protocolSection") or {}
    ident = proto.get("identificationModule") or {}
    status = proto.get("statusModule") or {}
    sponsor = (proto.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}
    design = proto.get("designModule") or {}
    enr = (design.get("enrollmentInfo") or {}).get("count")
    phases = design.get("phases") or []
    refs = (proto.get("referencesModule") or {}).get("references") or []
    pmids = [str(r["pmid"]) for r in refs if r.get("type") == "RESULT" and r.get("pmid")]
    return {
        "nct_id": ident.get("nctId", "UNKNOWN"),
        "lead_sponsor": sponsor.get("name"),
        "phase": ",".join(phases) if phases else None,
        "enrollment_count": enr if isinstance(enr, int) else None,
        "overall_status": status.get("overallStatus"),
        "results_first_post_date": (status.get("resultsFirstPostDateStruct") or {}).get("date"),
        "linked_pmids_result": pmids,
    }


def check_inv_temp_and_schema(
    study: dict[str, Any],
    data_timestamp: str,
    snapshot_date: date,
    next_id_fn,
) -> list[Witness]:
    """Run temporal DAG interval checks (INV-TEMP) and submission pipeline checks (INV-SCHEMA)."""
    proto = study.get("protocolSection") or {}
    status = proto.get("statusModule") or {}
    design = proto.get("designModule") or {}
    enr_info = design.get("enrollmentInfo") or {}
    has_results = bool(study.get("hasResults"))
    overall_status = (status.get("overallStatus") or "").upper()
    meta = _proto_meta(study)

    sd_struct = status.get("startDateStruct") or {}
    pcd_struct = status.get("primaryCompletionDateStruct") or {}
    cd_struct = status.get("completionDateStruct") or {}
    sd = parse_date_interval(sd_struct.get("date"))
    pcd = parse_date_interval(pcd_struct.get("date"))
    cd = parse_date_interval(cd_struct.get("date"))

    sf_sub = parse_date_interval(status.get("studyFirstSubmitDate"))
    sf_qc = parse_date_interval(status.get("studyFirstSubmitQcDate") or status.get("studyFirstSubmitQCDate"))
    sf_post = parse_date_interval((status.get("studyFirstPostDateStruct") or {}).get("date"))
    rf_sub = parse_date_interval(status.get("resultsFirstSubmitDate"))
    rf_qc = parse_date_interval(status.get("resultsFirstSubmitQcDate") or status.get("resultsFirstSubmitQCDate"))
    rf_post = parse_date_interval((status.get("resultsFirstPostDateStruct") or {}).get("date"))

    out: list[Witness] = []

    def _emit(inv_id: str, sub: str, tier: str, score: float, jps: list[str], obs: dict[str, Any], pred: str, expl: str, mag: dict[str, Any], pre: list[str]):
        wid = next_id_fn(inv_id)
        out.append(Witness(
            witness_id=wid, invariant_id=inv_id, sub_rule=sub,
            severity_tier=tier, severity_score=round(score, 2), data_timestamp=data_timestamp,
            preconditions_verified=pre, json_paths=jps, observed_values=obs,
            predicate_violated=pred, explanation=expl, magnitude=mag, **meta,
        ))

    # --- INV-TEMP: strictly disjoint interval inversions ---
    if sd and pcd and sd.strictly_after(pcd):
        gap = sd.min_gap_days(pcd)
        _emit("INV-TEMP", "start_after_primary_completion", "HARD_UNSAT", min(95.0, 72.0 + min(23.0, gap / 30.0)),
              ["protocolSection.statusModule.startDateStruct", "protocolSection.statusModule.primaryCompletionDateStruct"],
              {"startDate": sd_struct, "primaryCompletionDate": pcd_struct},
              "StartDate <= PrimaryCompletionDate (interval)",
              f"StartDate ({sd.raw}) is strictly after PrimaryCompletionDate ({pcd.raw}) by >= {gap} days.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if pcd and cd and pcd.strictly_after(cd):
        gap = pcd.min_gap_days(cd)
        _emit("INV-TEMP", "primary_completion_after_completion", "HARD_UNSAT", min(95.0, 72.0 + min(23.0, gap / 30.0)),
              ["protocolSection.statusModule.primaryCompletionDateStruct", "protocolSection.statusModule.completionDateStruct"],
              {"primaryCompletionDate": pcd_struct, "completionDate": cd_struct},
              "PrimaryCompletionDate <= CompletionDate (interval)",
              f"PrimaryCompletionDate ({pcd.raw}) is strictly after CompletionDate ({cd.raw}) by >= {gap} days.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if sd and cd and sd.strictly_after(cd) and not (sd and pcd and sd.strictly_after(pcd)):
        gap = sd.min_gap_days(cd)
        _emit("INV-TEMP", "start_after_completion", "HARD_UNSAT", min(95.0, 74.0 + min(21.0, gap / 30.0)),
              ["protocolSection.statusModule.startDateStruct", "protocolSection.statusModule.completionDateStruct"],
              {"startDate": sd_struct, "completionDate": cd_struct},
              "StartDate <= CompletionDate (interval)",
              f"StartDate ({sd.raw}) is strictly after CompletionDate ({cd.raw}) by >= {gap} days.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if sd and rf_sub and sd.strictly_after(rf_sub):
        gap = sd.min_gap_days(rf_sub)
        _emit("INV-TEMP", "results_submitted_before_start", "HARD_UNSAT", min(97.0, 82.0 + min(15.0, gap / 30.0)),
              ["protocolSection.statusModule.startDateStruct", "protocolSection.statusModule.resultsFirstSubmitDate"],
              {"startDate": sd_struct, "resultsFirstSubmitDate": rf_sub.raw},
              "StartDate <= ResultsFirstSubmitDate (interval)",
              f"Results submitted ({rf_sub.raw}) strictly BEFORE StartDate ({sd.raw}) by >= {gap} days.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    # Future ACTUAL dates (> snapshot_date + 7 days) or ancient dates (< 1950)
    future_cut = snapshot_date + timedelta(days=7)
    for label, st_obj, iv in [("startDate", sd_struct, sd), ("primaryCompletionDate", pcd_struct, pcd), ("completionDate", cd_struct, cd)]:
        if iv and st_obj.get("type") == "ACTUAL" and iv.lo > future_cut:
            gap = (iv.lo - snapshot_date).days
            _emit("INV-TEMP", "actual_date_in_future", "HARD_UNSAT", min(96.0, 78.0 + min(18.0, gap / 60.0)),
                  [f"protocolSection.statusModule.{label}Struct"],
                  {label: st_obj, "snapshot_date": snapshot_date.isoformat()},
                  f"ACTUAL {label} <= snapshot_date",
                  f"{label} marked ACTUAL is in the future ({iv.raw}, +{gap}d beyond snapshot {snapshot_date}).",
                  {"days_in_future": gap}, ["type_ACTUAL"])
        elif iv and iv.hi < date(1950, 1, 1):
            _emit("INV-TEMP", "date_before_1950", "SOFT_ANOMALY", 80.0,
                  [f"protocolSection.statusModule.{label}Struct"],
                  {label: st_obj},
                  f"{label} >= 1950-01-01",
                  f"Implausibly early {label}={iv.raw} (<1950).",
                  {"year": iv.hi.year}, ["epoch_sanity"])

    # Status vs Enrollment / Results contradictions (ONLY ACTUAL enrollment > 0 on WITHDRAWN; leftover ESTIMATED is planned target!)
    enr_cnt = enr_info.get("count")
    if overall_status == "WITHDRAWN" and enr_info.get("type") == "ACTUAL" and isinstance(enr_cnt, int) and enr_cnt > 0:
        _emit("INV-TEMP", "withdrawn_with_nonzero_enrollment", "HARD_UNSAT", 86.0,
              ["protocolSection.statusModule.overallStatus", "protocolSection.designModule.enrollmentInfo"],
              {"overallStatus": overall_status, "enrollmentInfo": enr_info},
              "overallStatus == 'WITHDRAWN' => ACTUAL enrollmentInfo.count == 0",
              f"Study is WITHDRAWN (defined as 0 enrolled) yet lists ACTUAL enrollmentInfo={enr_info}.",
              {"enrollment": enr_cnt, "type": "ACTUAL"}, ["status_definition", "type_ACTUAL"])

    if overall_status in ("RECRUITING", "NOT_YET_RECRUITING") and has_results:
        _emit("INV-TEMP", "recruiting_with_posted_results", "SOFT_ANOMALY", 88.0,
              ["protocolSection.statusModule.overallStatus", "hasResults"],
              {"overallStatus": overall_status, "hasResults": True, "resultsFirstPostDate": meta["results_first_post_date"], "completionDate": cd_struct},
              "overallStatus not in {RECRUITING, NOT_YET_RECRUITING} when hasResults=true",
              f"Study reports overallStatus={overall_status} yet already has posted results (resultsFirstPostDate={meta['results_first_post_date']}).",
              {"hasResults": True}, ["status_results_state_machine"])

    # --- INV-SCHEMA: NLM submission pipeline monotonicity ---
    if sf_sub and sf_qc and sf_sub.strictly_after(sf_qc):
        gap = sf_sub.min_gap_days(sf_qc)
        _emit("INV-SCHEMA", "study_qc_before_submit", "HARD_UNSAT", 88.0,
              ["protocolSection.statusModule.studyFirstSubmitDate", "protocolSection.statusModule.studyFirstSubmitQCDate"],
              {"studyFirstSubmitDate": sf_sub.raw, "studyFirstSubmitQCDate": sf_qc.raw},
              "StudyFirstSubmitDate <= StudyFirstSubmitQCDate",
              f"NLM pipeline anomaly: StudyFirstSubmitQCDate ({sf_qc.raw}) < StudyFirstSubmitDate ({sf_sub.raw}) by {gap}d.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if sf_sub and sf_post and sf_sub.strictly_after(sf_post):
        gap = sf_sub.min_gap_days(sf_post)
        _emit("INV-SCHEMA", "study_post_before_submit", "HARD_UNSAT", 90.0,
              ["protocolSection.statusModule.studyFirstSubmitDate", "protocolSection.statusModule.studyFirstPostDateStruct"],
              {"studyFirstSubmitDate": sf_sub.raw, "studyFirstPostDate": sf_post.raw},
              "StudyFirstSubmitDate <= StudyFirstPostDate",
              f"NLM pipeline anomaly: StudyFirstPostDate ({sf_post.raw}) < StudyFirstSubmitDate ({sf_sub.raw}) by {gap}d.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if rf_sub and rf_qc and rf_sub.strictly_after(rf_qc):
        gap = rf_sub.min_gap_days(rf_qc)
        _emit("INV-SCHEMA", "results_qc_before_submit", "HARD_UNSAT", 88.0,
              ["protocolSection.statusModule.resultsFirstSubmitDate", "protocolSection.statusModule.resultsFirstSubmitQCDate"],
              {"resultsFirstSubmitDate": rf_sub.raw, "resultsFirstSubmitQCDate": rf_qc.raw},
              "ResultsFirstSubmitDate <= ResultsFirstSubmitQCDate",
              f"NLM pipeline anomaly: ResultsFirstSubmitQCDate ({rf_qc.raw}) < ResultsFirstSubmitDate ({rf_sub.raw}) by {gap}d.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if rf_sub and rf_post and rf_sub.strictly_after(rf_post):
        gap = rf_sub.min_gap_days(rf_post)
        _emit("INV-SCHEMA", "results_post_before_submit", "HARD_UNSAT", 90.0,
              ["protocolSection.statusModule.resultsFirstSubmitDate", "protocolSection.statusModule.resultsFirstPostDateStruct"],
              {"resultsFirstSubmitDate": rf_sub.raw, "resultsFirstPostDate": rf_post.raw},
              "ResultsFirstSubmitDate <= ResultsFirstPostDate",
              f"NLM pipeline anomaly: ResultsFirstPostDate ({rf_post.raw}) < ResultsFirstSubmitDate ({rf_sub.raw}) by {gap}d.",
              {"min_gap_days": gap}, ["disjoint_date_intervals"])

    if isinstance(enr_cnt, int) and enr_cnt >= 10_000_000:
        _emit("INV-SCHEMA", "implausible_enrollment_gt_10m", "SOFT_ANOMALY", 84.0 if enr_info.get("type") == "ACTUAL" else 68.0,
              ["protocolSection.designModule.enrollmentInfo"],
              {"enrollmentInfo": enr_info},
              "EnrollmentCount < 10,000,000",
              f"Implausibly large enrollmentInfo={enr_info}.",
              {"enrollment": enr_cnt}, ["sanity_upper_bound"])

    return out
