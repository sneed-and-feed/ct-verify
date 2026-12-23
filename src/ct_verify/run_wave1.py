"""Wave 1 End-to-End Orchestrator: scan 617K proto + 81.5K results -> DuckDB -> PubMed xref -> Docket."""

from __future__ import annotations

import argparse
import gzip
import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from ct_verify.config import (
    DATA_DIR,
    DB_DIR,
    DUCKDB_PATH,
    RAW_PROTO_DIR,
    RAW_RESULTS_DIR,
    SWARM_DIR,
    WITNESS_DIR,
)
from ct_verify.docket import build_docket, write_docket_outputs
from ct_verify.invariants.inv_ae import check_inv_ae
from ct_verify.invariants.inv_base import check_inv_base
from ct_verify.invariants.inv_dup import (
    ae_table_fingerprint,
    build_sponsor_and_year_clusters,
    detect_clones,
    outcome_table_fingerprint,
)
from ct_verify.invariants.inv_flow import _study_meta, check_inv_flow
from ct_verify.invariants.inv_stat import check_inv_stat
from ct_verify.invariants.inv_temp import check_inv_temp_and_schema
from ct_verify.logic.intervals import parse_numeric_interval
from ct_verify.schemas import Witness
from ct_verify.xref.pubmed_audit import run_pubmed_cross_audit


class _IdGen:
    def __init__(self) -> None:
        self.counts: dict[str, int] = defaultdict(int)

    def __call__(self, inv_id: str) -> str:
        self.counts[inv_id] += 1
        return f"{inv_id}-{self.counts[inv_id]:06d}"


def _extract_primary_pvalues(study: dict[str, Any]) -> list[float]:
    oms = ((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
    ps: list[float] = []
    for m in oms:
        if (m.get("type") or "").upper() != "PRIMARY":
            continue
        for an in m.get("analyses") or []:
            iv = parse_numeric_interval(an.get("pValue"))
            if iv is not None:
                ps.append(iv.midpoint_float())
    return ps


def _iter_gzip_studies(directory: Path):
    pages = sorted(directory.glob("page_*.json.gz"))
    for p in pages:
        with gzip.open(p, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        for s in payload.get("studies") or []:
            yield s


def run_wave1(*, skip_pubmed: bool = False, max_total_pmids: int = 1200) -> None:
    manifest_path = DATA_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError("data/manifest.json missing — run harvest.py first!")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ts = str(manifest.get("data_timestamp_pre") or "2026-12-22T10:00:05")
    snap_date = date.fromisoformat(ts[:10])

    next_id = _IdGen()
    all_witnesses: list[Witness] = []
    smt_blobs: dict[str, str] = {}

    alias_to_canon: dict[str, str] = {}
    proto_sponsor_totals: Counter[str] = Counter()
    res_sponsor_totals: Counter[str] = Counter()
    res_year_totals: Counter[str] = Counter()
    trial_digests: dict[str, dict[str, Any]] = {}

    # 1. Pass A: All ~617K protocol records -> INV-TEMP, INV-SCHEMA, alias map, duplicate title check
    print("[wave1] Scanning Pass A (all protocol records)...", flush=True)
    n_proto = 0
    seen_proto_ncts: set[str] = set()
    proto_rows: list[tuple] = []
    title_dup_map: dict[tuple[str, str, int], list[str]] = defaultdict(list)

    for study in _iter_gzip_studies(RAW_PROTO_DIR):
        n_proto += 1
        proto = study.get("protocolSection") or {}
        ident = proto.get("identificationModule") or {}
        nct = ident.get("nctId", "")
        if not nct or nct in seen_proto_ncts:
            continue
        seen_proto_ncts.add(nct)
        for alias in ident.get("nctIdAliases") or []:
            alias_to_canon[str(alias)] = nct

        sponsor = ((proto.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name") or ""
        if sponsor:
            proto_sponsor_totals[sponsor] += 1
        status = (proto.get("statusModule") or {}).get("overallStatus") or ""
        design = proto.get("designModule") or {}
        enr = (design.get("enrollmentInfo") or {}).get("count")
        enr_type = (design.get("enrollmentInfo") or {}).get("type") or ""
        phases = ",".join(design.get("phases") or [])
        study_type = design.get("studyType") or ""
        has_res = bool(study.get("hasResults"))
        sd_raw = ((proto.get("statusModule") or {}).get("startDateStruct") or {}).get("date") or ""
        rf_post = ((proto.get("statusModule") or {}).get("resultsFirstPostDateStruct") or {}).get("date") or ""
        btitle = (ident.get("briefTitle") or "").strip().lower()

        if len(btitle) >= 30 and sponsor and isinstance(enr, int) and enr >= 20:
            title_dup_map[(btitle[:160], sponsor.lower(), enr)].append(nct)

        proto_rows.append((nct, sponsor, status, study_type, phases, enr if isinstance(enr, int) else None, enr_type, has_res, sd_raw, rf_post))
        ws = check_inv_temp_and_schema(study, ts, snap_date, next_id)
        all_witnesses.extend(ws)

        if n_proto % 100_000 == 0:
            print(f"[wave1:proto] {n_proto:,} studies scanned | witnesses={len(all_witnesses):,}", flush=True)

    print(f"[wave1:proto] DONE: {len(seen_proto_ncts):,} unique studies, {len(alias_to_canon):,} aliases, {len(all_witnesses):,} witnesses", flush=True)

    # 2. Pass B: All ~81.5K hasResults=true studies -> INV-FLOW/Z3, INV-BASE, INV-AE, INV-STAT, clone hashes
    print("[wave1] Scanning Pass B (full resultsSection records)...", flush=True)
    n_res = 0
    seen_res_ncts: set[str] = set()
    ae_fps: dict[str, list[tuple[str, int, int, dict[str, Any]]]] = defaultdict(list)
    om_fps: dict[str, list[tuple[str, int, dict[str, Any]]]] = defaultdict(list)
    n_flow_tested = 0
    n_base_tested = 0
    n_ae_tested = 0
    n_stat_tested = 0

    for study in _iter_gzip_studies(RAW_RESULTS_DIR):
        n_res += 1
        meta = _study_meta(study)
        nct = meta["nct_id"]
        if not nct or nct in seen_res_ncts:
            continue
        seen_res_ncts.add(nct)
        if meta["lead_sponsor"]:
            res_sponsor_totals[meta["lead_sponsor"]] += 1
        yr = (meta["results_first_post_date"] or "")[:4]
        if len(yr) == 4 and yr.isdigit():
            res_year_totals[yr] += 1

        res_sec = study.get("resultsSection") or {}
        if res_sec.get("participantFlowModule"):
            n_flow_tested += 1
        if res_sec.get("baselineCharacteristicsModule"):
            n_base_tested += 1
        if res_sec.get("adverseEventsModule"):
            n_ae_tested += 1
        if res_sec.get("outcomeMeasuresModule"):
            n_stat_tested += 1

        # Invariants
        fw, f_smts = check_inv_flow(study, ts, next_id)
        all_witnesses.extend(fw)
        smt_blobs.update(f_smts)
        all_witnesses.extend(check_inv_base(study, ts, next_id))
        all_witnesses.extend(check_inv_ae(study, ts, next_id))
        all_witnesses.extend(check_inv_stat(study, ts, next_id))

        # Clone fingerprints
        afp = ae_table_fingerprint(study)
        if afp is not None:
            digest, n_rows, max_risk = afp
            ae_fps[digest].append((nct, n_rows, max_risk, meta))
        ofp = outcome_table_fingerprint(study)
        if ofp is not None:
            digest, n_rows = ofp
            om_fps[digest].append((nct, n_rows, meta))

        # Digest for PubMed cross-audit
        enr_type = ((study.get("protocolSection") or {}).get("designModule") or {}).get("enrollmentInfo", {}).get("type")
        trial_digests[nct] = {
            **meta,
            "enrollment_type": enr_type,
            "result_pmids": meta["linked_pmids_result"],
            "primary_pvalues": _extract_primary_pvalues(study),
        }

        if n_res % 10_000 == 0:
            print(f"[wave1:results] {n_res:,} studies scanned | witnesses={len(all_witnesses):,} | smt={len(smt_blobs):,}", flush=True)

    print(f"[wave1:results] DONE: {len(seen_res_ncts):,} unique results studies, total witnesses={len(all_witnesses):,}", flush=True)

    # 3. Cross-trial clones + title duplicates + sponsor/year clusters
    dup_ws, dup_clusters = detect_clones(ae_fps, om_fps, alias_to_canon, ts, next_id)
    all_witnesses.extend(dup_ws)
    all_clusters = dup_clusters + build_sponsor_and_year_clusters(all_witnesses, dict(res_sponsor_totals), dict(res_year_totals))

    # Persist internal witnesses & digests so PubMed xref can re-run independently!
    WITNESS_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    (DB_DIR / "internal_witnesses.json").write_text(
        json.dumps([w.model_dump() for w in all_witnesses]), encoding="utf-8"
    )
    (DB_DIR / "trial_digests.json").write_text(json.dumps(trial_digests), encoding="utf-8")

    # 4. Cross-source PubMed audit (Wave 1.5)
    xref_stats: dict[str, Any] = {"skipped": skip_pubmed}
    if not skip_pubmed:
        # Feed top internal anomalies + high-enrollment studies with RESULT PMIDs
        ranked_internal = sorted(
            [w for w in all_witnesses if w.linked_pmids_result],
            key=lambda w: w.severity_score,
            reverse=True,
        )
        cand_ncts: list[str] = []
        seen_c: set[str] = set()
        for w in ranked_internal:
            if w.nct_id not in seen_c:
                seen_c.add(w.nct_id)
                cand_ncts.append(w.nct_id)
            if len(cand_ncts) >= 250:
                break
        # Pad with largest completed Phase 2/3/4 RESULT-linked trials for high-impact discovery
        big_linked = sorted(
            [n for n, d in trial_digests.items() if d["result_pmids"] and n not in seen_c and (d.get("enrollment_count") or 0) >= 200],
            key=lambda n: trial_digests[n].get("enrollment_count") or 0,
            reverse=True,
        )
        cand_ncts.extend(big_linked[:150])
        xref_ws, xref_stats = run_pubmed_cross_audit(
            trial_digests, cand_ncts, ts, next_id,
            control_sample_size=300, max_total_pmids=max_total_pmids,
        )
        all_witnesses.extend(xref_ws)
        all_clusters = dup_clusters + build_sponsor_and_year_clusters(all_witnesses, dict(res_sponsor_totals), dict(res_year_totals))

    # 5. Prevalence summary with exact denominators
    denom_by_inv = {
        "INV-TEMP": len(seen_proto_ncts),
        "INV-SCHEMA": len(seen_proto_ncts),
        "INV-FLOW": n_flow_tested,
        "INV-BASE": n_base_tested,
        "INV-AE": n_ae_tested,
        "INV-STAT": n_stat_tested,
        "INV-DUP": len(seen_res_ncts),
        "INV-XREF-PUB": xref_stats.get("n_candidate_ncts", 0) + xref_stats.get("n_control_ncts", 0),
    }
    sub_groups: dict[tuple[str, str], list[Witness]] = defaultdict(list)
    for w in all_witnesses:
        sub_groups[(w.invariant_id, w.sub_rule)].append(w)

    by_sub_rule = []
    for (inv_id, sub), ws in sorted(sub_groups.items()):
        uniq = len({w.nct_id for w in ws})
        denom = denom_by_inv.get(inv_id, 0)
        by_sub_rule.append({
            "invariant_id": inv_id,
            "sub_rule": sub,
            "witness_count": len(ws),
            "unique_ncts": uniq,
            "denominator": denom,
            "rate": round(uniq / denom, 6) if denom else None,
        })

    # Count title-exact duplicate registrations across 617K (informational)
    title_dup_clusters = {k: v for k, v in title_dup_map.items() if len(set(v)) >= 2}

    prevalence = {
        "data_timestamp": ts,
        "total_proto_studies": len(seen_proto_ncts),
        "total_results_studies": len(seen_res_ncts),
        "total_aliases": len(alias_to_canon),
        "total_witnesses": len(all_witnesses),
        "unique_failing_ncts": len({w.nct_id for w in all_witnesses}),
        "total_title_dup_groups_617k": len(title_dup_clusters),
        "denominators": denom_by_inv,
        "xref_stats": xref_stats,
        "by_sub_rule": by_sub_rule,
        "results_studies_by_year": dict(sorted(res_year_totals.items())),
    }
    (DATA_DIR / "prevalence_summary.json").write_text(json.dumps(prevalence, indent=2), encoding="utf-8")
    (DATA_DIR / "sponsor_clusters.json").write_text(
        json.dumps([c.model_dump() for c in all_clusters[:200]], indent=2), encoding="utf-8"
    )

    # 6. Build DuckDB database for fast ad-hoc queries & Wave 2/3 slicing
    con = duckdb.connect(str(DUCKDB_PATH))
    con.execute("DROP TABLE IF EXISTS studies_proto")
    con.execute(
        "CREATE TABLE studies_proto (nct_id VARCHAR, lead_sponsor VARCHAR, overall_status VARCHAR, "
        "study_type VARCHAR, phase VARCHAR, enrollment_count BIGINT, enrollment_type VARCHAR, "
        "has_results BOOLEAN, start_date VARCHAR, results_first_post_date VARCHAR)"
    )
    con.executemany("INSERT INTO studies_proto VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", proto_rows)
    con.execute("DROP TABLE IF EXISTS witnesses")
    con.execute(
        "CREATE TABLE witnesses (witness_id VARCHAR, invariant_id VARCHAR, sub_rule VARCHAR, "
        "severity_tier VARCHAR, severity_score DOUBLE, nct_id VARCHAR, lead_sponsor VARCHAR, "
        "phase VARCHAR, enrollment_count BIGINT, results_first_post_date VARCHAR, "
        "predicate_violated VARCHAR, explanation VARCHAR)"
    )
    con.executemany(
        "INSERT INTO witnesses VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                w.witness_id, w.invariant_id, w.sub_rule, w.severity_tier, w.severity_score,
                w.nct_id, w.lead_sponsor, w.phase, w.enrollment_count, w.results_first_post_date,
                w.predicate_violated, w.explanation,
            )
            for w in all_witnesses
        ],
    )
    con.close()

    # 7. Build Investigation Docket & export proof-carrying witness artifacts (.json + .smt2)
    docket = build_docket(all_witnesses, all_clusters, target_size=32)
    for entry in docket:
        w = entry.witness
        (WITNESS_DIR / f"{w.witness_id}.json").write_text(w.model_dump_json(indent=2), encoding="utf-8")
        if w.witness_id in smt_blobs:
            (WITNESS_DIR / f"{w.witness_id}.smt2").write_text(smt_blobs[w.witness_id], encoding="utf-8")

    # Also export top 200 Z3 SMT files for reproducibility
    for wid, smt_txt in list(smt_blobs.items())[:200]:
        p = WITNESS_DIR / f"{wid}.smt2"
        if not p.exists():
            p.write_text(smt_txt, encoding="utf-8")

    write_docket_outputs(docket, prevalence, manifest, DATA_DIR, SWARM_DIR)
    print(f"[wave1] COMPLETE! Docket={len(docket)} entries -> data/docket.md | DuckDB -> {DUCKDB_PATH}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Wave 1 formal verification pipeline")
    parser.add_argument("--skip-pubmed", action="store_true")
    parser.add_argument("--max-pmids", type=int, default=1200)
    args = parser.parse_args()
    run_wave1(skip_pubmed=args.skip_pubmed, max_total_pmids=args.max_pmids)


if __name__ == "__main__":
    main()
