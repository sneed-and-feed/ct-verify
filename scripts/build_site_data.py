#!/usr/bin/env python3
"""Compile verified ct-verify artifacts into site/data.json for the zero-backend explorer."""

from __future__ import annotations

import glob
import json
from collections import Counter
from pathlib import Path

from ct_verify.config import DATA_DIR, ROOT_DIR, VERDICTS_DIR
from ct_verify.docket import proof_backing_for


def main() -> int:
    site_dir = ROOT_DIR / "site"
    site_dir.mkdir(parents=True, exist_ok=True)

    manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    prevalence = json.loads((DATA_DIR / "prevalence_summary.json").read_text(encoding="utf-8"))
    docket = json.loads((DATA_DIR / "docket.json").read_text(encoding="utf-8"))
    smt_count = len(glob.glob(str(ROOT_DIR / "witnesses" / "*.smt2")))

    cases = []
    verdict_counts: Counter[str] = Counter()
    backing_counts: Counter[str] = Counter()

    for entry in docket:
        dk_id = entry["docket_id"]
        v_path = VERDICTS_DIR / f"{dk_id}.json"
        verdict = json.loads(v_path.read_text(encoding="utf-8"))
        w = entry["witness"]
        pb = proof_backing_for(entry["sub_rule"])
        smt_ref = w.get("smtlib2_ref")
        smt_content = None
        if smt_ref:
            smt_path = ROOT_DIR / smt_ref
            if smt_path.exists():
                smt_content = smt_path.read_text(encoding="utf-8")

        verdict_counts[verdict["verdict"]] += 1
        backing_counts[pb] += 1

        cases.append({
            "docket_id": dk_id,
            "entry_type": entry["entry_type"],
            "priority_score": entry["priority_score"],
            "invariant_id": entry["invariant_id"],
            "sub_rule": entry["sub_rule"],
            "proof_backing": pb,
            "headline": entry["headline"],
            "nct_ids": verdict.get("nct_ids") or entry["nct_ids"],
            "primary_nct": (verdict.get("nct_ids") or entry["nct_ids"])[0],
            "lead_sponsor": w.get("lead_sponsor"),
            "enrollment_count": w.get("enrollment_count"),
            "phase": w.get("phase"),
            "overall_status": w.get("overall_status"),
            "smtlib2_ref": smt_ref,
            "smtlib2_text": smt_content,
            "smt_replayed": verdict.get("smt_replayed"),
            "verdict": verdict["verdict"],
            "confidence": verdict["confidence"],
            "verifier_status": verdict.get("verifier_status"),
            "live_api_checked_utc": verdict.get("live_api_checked_utc"),
            "summary": verdict["summary"],
            "verbatim_evidence": verdict.get("verbatim_evidence", []),
            "red_team_falsification_attempts": verdict.get("red_team_falsification_attempts", []),
            "contamination_hits": verdict.get("contamination_hits", []),
            "literature_sources": verdict.get("literature_sources", []),
            "regression_test_needed": verdict.get("regression_test_needed"),
        })

    tier_totals = prevalence.get("proof_backing_totals", {})
    payload = {
        "meta": {
            "project": "ct-verify",
            "repo_url": "https://github.com/sneed-and-feed/ct-verify",
            "api_version": manifest.get("api_version"),
            "data_timestamp": manifest.get("data_timestamp_pre"),
            "snapshot_consistent": manifest.get("snapshot_consistent"),
            "total_proto_studies": prevalence.get("total_proto_studies"),
            "total_results_studies": prevalence.get("total_results_studies"),
            "total_aliases": prevalence.get("total_aliases"),
            "total_witnesses": prevalence.get("total_witnesses"),
            "unique_failing_ncts": prevalence.get("unique_failing_ncts"),
            "exported_smt2_files": smt_count,
            "xref_stats": prevalence.get("xref_stats", {}),
            "modifications": manifest.get("modifications"),
        },
        "provenance_tiers": [
            {
                "tier": "Z3_SMT_UNSAT",
                "label": "Z3 QF_LIA SMT Unsat",
                "count": tier_totals.get("Z3_SMT_UNSAT", 0),
                "exported_smt2": smt_count,
                "description": "SMT solver unsat proofs with minimal unsat cores under modeled participant-flow conservation axioms; still red-teamed for unmodeled protocol designs.",
            },
            {
                "tier": "DETERMINISTIC",
                "label": "Deterministic Exact / Interval / SciPy",
                "count": (
                    tier_totals.get("EXACT_ARITHMETIC", 0)
                    + tier_totals.get("INTERVAL_ORDER", 0)
                    + tier_totals.get("STAT_REDERIVATION", 0)
                ),
                "breakdown": {
                    "EXACT_ARITHMETIC": tier_totals.get("EXACT_ARITHMETIC", 0),
                    "INTERVAL_ORDER": tier_totals.get("INTERVAL_ORDER", 0),
                    "STAT_REDERIVATION": tier_totals.get("STAT_REDERIVATION", 0),
                },
                "description": "Exact integer/Fraction arithmetic (GRIM, Fréchet bounds, domain/separator checks), closed date-interval partial orders, and SciPy exact statistical re-derivations (no .smt2).",
            },
            {
                "tier": "HEURISTIC_SCREEN",
                "label": "Heuristic Anomaly Screen",
                "count": tier_totals.get("HEURISTIC_SCREEN", 0),
                "description": "Soft screening rules (incl. 10,365 deaths_exceed_serious_affected, clone hashes, and PubMed abstract regexes) used for triage only.",
            },
        ],
        "verdict_counts": dict(verdict_counts),
        "docket_backing_counts": dict(backing_counts),
        "prevalence_by_sub_rule": prevalence.get("by_sub_rule", []),
        "cases": cases,
    }

    out_path = site_dir / "data.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path} ({len(cases)} cases, {out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
