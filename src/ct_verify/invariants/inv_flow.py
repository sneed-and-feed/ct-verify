"""INV-FLOW: Witness wrapper around Z3 QF_LIA participant-flow conservation checks."""

from __future__ import annotations

from typing import Any

from ct_verify.logic.smt_flow import FlowCheckResult, check_study_flow_smt
from ct_verify.schemas import Witness


def _study_meta(study: dict[str, Any]) -> dict[str, Any]:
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


def check_inv_flow(study: dict[str, Any], data_timestamp: str, next_id_fn) -> tuple[list[Witness], dict[str, str]]:
    """Return (witnesses, smtlib2_map[witness_id -> smt2_text])."""
    meta = _study_meta(study)
    results: list[FlowCheckResult] = check_study_flow_smt(study)
    witnesses: list[Witness] = []
    smt_map: dict[str, str] = {}

    for r in results:
        wid = next_id_fn("INV-FLOW")
        tier = "HARD_UNSAT" if r.status == "HARD_UNSAT" else "SOFT_ANOMALY"
        rel = float(r.magnitude.get("rel_diff", 0.0))
        abs_d = float(r.magnitude.get("abs_diff", 0.0))
        base = 80.0 if tier == "HARD_UNSAT" else 55.0
        score = min(100.0, base + min(15.0, rel * 20.0) + min(5.0, abs_d / 20.0))
        smt_ref = f"witnesses/{wid}.smt2" if r.smtlib2 else None
        if r.smtlib2:
            smt_map[wid] = r.smtlib2
        witnesses.append(Witness(
            witness_id=wid,
            invariant_id="INV-FLOW",
            sub_rule=r.sub_rule or "flow_unsat",
            severity_tier=tier,
            severity_score=round(score, 2),
            data_timestamp=data_timestamp,
            preconditions_verified=r.preconditions,
            json_paths=r.json_paths,
            observed_values=r.observed_values,
            predicate_violated=r.predicate_violated,
            explanation=r.explanation,
            magnitude=r.magnitude,
            smtlib2_ref=smt_ref,
            unsat_core=r.unsat_core,
            **meta,
        ))
    return witnesses, smt_map
