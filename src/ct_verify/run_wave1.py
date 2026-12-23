"""Wave 1 End-to-End Orchestrator (4-core parallel): 617K proto + 81.5K results -> DuckDB -> PubMed xref -> Docket."""

from __future__ import annotations

import argparse
import gzip
import json
import os
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa

from ct_verify.config import (
    DATA_DIR,
    DB_DIR,
    DUCKDB_PATH,
    RAW_PROTO_DIR,
    RAW_RESULTS_DIR,
    DOCS_DIR,
    SCHEMAS_DIR,
    VERDICTS_DIR,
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


class _LocalIdGen:
    def __init__(self, prefix: str) -> None:
        self.prefix = prefix
        self.counts: dict[str, int] = defaultdict(int)

    def __call__(self, inv_id: str) -> str:
        self.counts[inv_id] += 1
        return f"{inv_id}-{self.prefix}-{self.counts[inv_id]:06d}"


class _CanonIdGen:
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


def _process_proto_chunk(args: tuple[list[str], str, str, int]) -> dict[str, Any]:
    page_paths, ts, snap_iso, chunk_idx = args
    snap_date = date.fromisoformat(snap_iso)
    next_id = _LocalIdGen(f"P{chunk_idx}")
    aliases: dict[str, str] = {}
    proto_rows: list[tuple] = []
    witnesses: list[dict[str, Any]] = []
    title_dups: dict[tuple[str, str, int], list[str]] = defaultdict(list)

    for p_str in page_paths:
        with gzip.open(p_str, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        for study in payload.get("studies") or []:
            proto = study.get("protocolSection") or {}
            ident = proto.get("identificationModule") or {}
            nct = ident.get("nctId", "")
            if not nct:
                continue
            for alias in ident.get("nctIdAliases") or []:
                aliases[str(alias)] = nct
            sponsor = ((proto.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name") or ""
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
                title_dups[(btitle[:160], sponsor.lower(), enr)].append(nct)

            proto_rows.append((nct, sponsor, status, study_type, phases, enr if isinstance(enr, int) else None, enr_type, has_res, sd_raw, rf_post))
            for w in check_inv_temp_and_schema(study, ts, snap_date, next_id):
                witnesses.append(w.model_dump())

    return {
        "aliases": aliases,
        "proto_rows": proto_rows,
        "witnesses": witnesses,
        "title_dups": dict(title_dups),
        "n_pages": len(page_paths),
    }


def _process_results_chunk(args: tuple[list[str], str, int]) -> dict[str, Any]:
    page_paths, ts, chunk_idx = args
    next_id = _LocalIdGen(f"R{chunk_idx}")
    witnesses: list[dict[str, Any]] = []
    smt_blobs: dict[str, str] = {}
    ae_fps: dict[str, list[tuple[str, int, int, dict[str, Any]]]] = defaultdict(list)
    om_fps: dict[str, list[tuple[str, int, dict[str, Any]]]] = defaultdict(list)
    digests: dict[str, dict[str, Any]] = {}
    sponsor_totals: Counter[str] = Counter()
    year_totals: Counter[str] = Counter()
    n_flow = n_base = n_ae = n_stat = 0

    for p_str in page_paths:
        with gzip.open(p_str, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        for study in payload.get("studies") or []:
            meta = _study_meta(study)
            nct = meta["nct_id"]
            if not nct:
                continue
            if meta["lead_sponsor"]:
                sponsor_totals[meta["lead_sponsor"]] += 1
            yr = (meta["results_first_post_date"] or "")[:4]
            if len(yr) == 4 and yr.isdigit():
                year_totals[yr] += 1

            res_sec = study.get("resultsSection") or {}
            if res_sec.get("participantFlowModule"):
                n_flow += 1
            if res_sec.get("baselineCharacteristicsModule"):
                n_base += 1
            if res_sec.get("adverseEventsModule"):
                n_ae += 1
            if res_sec.get("outcomeMeasuresModule"):
                n_stat += 1

            fw, f_smts = check_inv_flow(study, ts, next_id)
            for w in fw:
                witnesses.append(w.model_dump())
            smt_blobs.update(f_smts)
            for w in check_inv_base(study, ts, next_id):
                witnesses.append(w.model_dump())
            for w in check_inv_ae(study, ts, next_id):
                witnesses.append(w.model_dump())
            for w in check_inv_stat(study, ts, next_id):
                witnesses.append(w.model_dump())

            afp = ae_table_fingerprint(study)
            if afp is not None:
                ae_fps[afp[0]].append((nct, afp[1], afp[2], meta))
            ofp = outcome_table_fingerprint(study)
            if ofp is not None:
                om_fps[ofp[0]].append((nct, ofp[1], meta))

            enr_type = ((study.get("protocolSection") or {}).get("designModule") or {}).get("enrollmentInfo", {}).get("type")
            digests[nct] = {
                **meta,
                "enrollment_type": enr_type,
                "result_pmids": meta["linked_pmids_result"],
                "primary_pvalues": _extract_primary_pvalues(study),
            }

    return {
        "witnesses": witnesses,
        "smt_blobs": smt_blobs,
        "ae_fps": dict(ae_fps),
        "om_fps": dict(om_fps),
        "digests": digests,
        "sponsor_totals": dict(sponsor_totals),
        "year_totals": dict(year_totals),
        "counts": (n_flow, n_base, n_ae, n_stat),
        "n_pages": len(page_paths),
    }


def _chunk_list(items: list[str], chunk_size: int) -> list[list[str]]:
    return [items[i : i + chunk_size] for i in range(0, len(items), chunk_size)]


def run_wave1(*, skip_pubmed: bool = False, max_total_pmids: int = 2400, workers: int = 0) -> None:
    if workers <= 0:
        workers = max(1, os.cpu_count() or 4)
    manifest_path = DATA_DIR / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError("data/manifest.json missing — run harvest.py first!")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ts = str(manifest.get("data_timestamp_pre") or "2026-12-22T10:00:05")
    snap_date = date.fromisoformat(ts[:10])

    # 1. Pass A (parallel across workers)
    proto_pages = [str(p) for p in sorted(RAW_PROTO_DIR.glob("page_*.json.gz"))]
    proto_chunks = _chunk_list(proto_pages, max(1, len(proto_pages) // (workers * 4)))
    print(f"[wave1] Pass A: {len(proto_pages)} pages across {workers} workers ({len(proto_chunks)} chunks)...", flush=True)

    alias_to_canon: dict[str, str] = {}
    seen_proto: set[str] = set()
    proto_rows: list[tuple] = []
    title_dup_map: dict[tuple[str, str, int], list[str]] = defaultdict(list)
    raw_witnesses: list[dict[str, Any]] = []

    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_process_proto_chunk, [(c, ts, snap_date.isoformat(), i) for i, c in enumerate(proto_chunks)]):
            alias_to_canon.update(res["aliases"])
            for row in res["proto_rows"]:
                if row[0] not in seen_proto:
                    seen_proto.add(row[0])
                    proto_rows.append(row)
            for k, vs in res["title_dups"].items():
                title_dup_map[k].extend(vs)
            raw_witnesses.extend(res["witnesses"])

    print(f"[wave1:proto] DONE: {len(seen_proto):,} unique studies, {len(alias_to_canon):,} aliases, {len(raw_witnesses):,} witnesses", flush=True)

    # 2. Pass B (parallel across workers)
    res_pages = [str(p) for p in sorted(RAW_RESULTS_DIR.glob("page_*.json.gz"))]
    res_chunks = _chunk_list(res_pages, max(1, len(res_pages) // (workers * 4)))
    print(f"[wave1] Pass B: {len(res_pages)} pages across {workers} workers ({len(res_chunks)} chunks)...", flush=True)

    smt_raw: dict[str, str] = {}
    ae_fps: dict[str, list[tuple[str, int, int, dict[str, Any]]]] = defaultdict(list)
    om_fps: dict[str, list[tuple[str, int, dict[str, Any]]]] = defaultdict(list)
    trial_digests: dict[str, dict[str, Any]] = {}
    res_sponsor_totals: Counter[str] = Counter()
    res_year_totals: Counter[str] = Counter()
    n_flow_tested = n_base_tested = n_ae_tested = n_stat_tested = 0
    seen_res: set[str] = set()
    pages_done = 0

    with ProcessPoolExecutor(max_workers=workers) as ex:
        for res in ex.map(_process_results_chunk, [(c, ts, i) for i, c in enumerate(res_chunks)]):
            pages_done += res["n_pages"]
            for nct, d in res["digests"].items():
                if nct not in seen_res:
                    seen_res.add(nct)
                    trial_digests[nct] = d
            res_sponsor_totals.update(res["sponsor_totals"])
            res_year_totals.update(res["year_totals"])
            nf, nb, na, ns = res["counts"]
            n_flow_tested += nf
            n_base_tested += nb
            n_ae_tested += na
            n_stat_tested += ns
            raw_witnesses.extend(res["witnesses"])
            smt_raw.update(res["smt_blobs"])
            for k, vs in res["ae_fps"].items():
                ae_fps[k].extend(vs)
            for k, vs in res["om_fps"].items():
                om_fps[k].extend(vs)
            print(f"[wave1:results] {pages_done}/{len(res_pages)} pages | studies={len(seen_res):,} | witnesses={len(raw_witnesses):,} | smt={len(smt_raw):,}", flush=True)

    # Assign canonical sequential witness IDs deterministically (sorted by invariant, nct_id, sub_rule)
    raw_witnesses.sort(key=lambda d: (d["invariant_id"], d["nct_id"], d["sub_rule"], -d["severity_score"]))
    canon_id = _CanonIdGen()
    all_witnesses: list[Witness] = []
    smt_blobs: dict[str, str] = {}
    for d in raw_witnesses:
        old_id = d["witness_id"]
        new_id = canon_id(d["invariant_id"])
        d["witness_id"] = new_id
        if old_id in smt_raw:
            d["smtlib2_ref"] = f"witnesses/{new_id}.smt2"
            smt_blobs[new_id] = smt_raw[old_id]
        all_witnesses.append(Witness(**d))

    proto_sponsor_totals: Counter[str] = Counter(row[1] for row in proto_rows if row[1])
    print(f"[wave1:results] DONE: {len(seen_res):,} unique results studies, internal witnesses={len(all_witnesses):,}, smt={len(smt_blobs):,}", flush=True)

    # 3. Cross-trial clones + sponsor/year clusters
    dup_ws, dup_clusters = detect_clones(ae_fps, om_fps, alias_to_canon, ts, canon_id)
    all_witnesses.extend(dup_ws)
    all_clusters = dup_clusters + build_sponsor_and_year_clusters(
        all_witnesses, dict(res_sponsor_totals), dict(res_year_totals), dict(proto_sponsor_totals)
    )

    WITNESS_DIR.mkdir(parents=True, exist_ok=True)
    DB_DIR.mkdir(parents=True, exist_ok=True)
    (DB_DIR / "internal_witnesses.json").write_text(
        json.dumps([w.model_dump() for w in all_witnesses]), encoding="utf-8"
    )
    (DB_DIR / "trial_digests.json").write_text(json.dumps(trial_digests), encoding="utf-8")

    # 4. Cross-source PubMed audit (Wave 1.5 — free mode 3 req/s handles 2,400 batched PMIDs cleanly)
    xref_stats: dict[str, Any] = {"skipped": skip_pubmed}
    if not skip_pubmed:
        by_fam_linked: dict[str, list[Witness]] = defaultdict(list)
        for w in all_witnesses:
            if w.linked_pmids_result:
                by_fam_linked[w.invariant_id].append(w)
        cand_ncts: list[str] = []
        seen_c: set[str] = set()
        for fam in ("INV-FLOW", "INV-AE", "INV-STAT", "INV-BASE", "INV-DUP", "INV-TEMP", "INV-SCHEMA"):
            fam_ws = sorted(by_fam_linked.get(fam, []), key=lambda w: w.severity_score, reverse=True)
            added = 0
            for w in fam_ws:
                if w.nct_id not in seen_c:
                    seen_c.add(w.nct_id)
                    cand_ncts.append(w.nct_id)
                    added += 1
                if added >= 80:
                    break
        big_linked = sorted(
            [n for n, d in trial_digests.items() if d["result_pmids"] and n not in seen_c and (d.get("enrollment_count") or 0) >= 200],
            key=lambda n: trial_digests[n].get("enrollment_count") or 0,
            reverse=True,
        )
        cand_ncts.extend(big_linked[:250])
        xref_ws, xref_stats = run_pubmed_cross_audit(
            trial_digests, cand_ncts, ts, canon_id,
            control_sample_size=300, max_total_pmids=max_total_pmids,
        )
        all_witnesses.extend(xref_ws)
        all_clusters = dup_clusters + build_sponsor_and_year_clusters(
            all_witnesses, dict(res_sponsor_totals), dict(res_year_totals), dict(proto_sponsor_totals)
        )

    # 5. Prevalence summary with exact denominators & yearly breakdown
    denom_by_inv = {
        "INV-TEMP": len(seen_proto),
        "INV-SCHEMA": len(seen_proto),
        "INV-FLOW": n_flow_tested,
        "INV-BASE": n_base_tested,
        "INV-AE": n_ae_tested,
        "INV-STAT": n_stat_tested,
        "INV-DUP": len(seen_res),
        "INV-XREF-PUB": xref_stats.get("n_candidate_ncts", 0) + xref_stats.get("n_control_ncts", 0),
    }
    sub_groups: dict[tuple[str, str], list[Witness]] = defaultdict(list)
    yr_inv_ncts: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for w in all_witnesses:
        sub_groups[(w.invariant_id, w.sub_rule)].append(w)
        yr = (w.results_first_post_date or "")[:4]
        if len(yr) == 4 and yr.isdigit():
            yr_inv_ncts[yr][w.invariant_id].add(w.nct_id)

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

    yearly_rates = {
        yr: {
            "total_results_studies": res_year_totals[yr],
            "failing_by_invariant": {inv: len(ns) for inv, ns in sorted(yr_inv_ncts.get(yr, {}).items())},
        }
        for yr in sorted(res_year_totals.keys())
    }

    title_dup_clusters = {k: sorted(set(v)) for k, v in title_dup_map.items() if len(set(v)) >= 2}
    title_dup_sample = [
        {"brief_title": k[0], "lead_sponsor": k[1], "enrollment": k[2], "nct_ids": v}
        for k, v in sorted(title_dup_clusters.items(), key=lambda kv: (len(kv[1]), kv[0][2]), reverse=True)[:50]
    ]
    (DATA_DIR / "title_dups_sample.json").write_text(json.dumps(title_dup_sample, indent=2), encoding="utf-8")

    prevalence = {
        "data_timestamp": ts,
        "total_proto_studies": len(seen_proto),
        "total_results_studies": len(seen_res),
        "total_aliases": len(alias_to_canon),
        "total_witnesses": len(all_witnesses),
        "unique_failing_ncts": len({w.nct_id for w in all_witnesses}),
        "total_title_dup_groups_617k": len(title_dup_clusters),
        "denominators": denom_by_inv,
        "xref_stats": xref_stats,
        "by_sub_rule": by_sub_rule,
        "results_studies_by_year": dict(sorted(res_year_totals.items())),
        "yearly_failures": yearly_rates,
    }
    (DATA_DIR / "prevalence_summary.json").write_text(json.dumps(prevalence, indent=2), encoding="utf-8")
    (DATA_DIR / "sponsor_clusters.json").write_text(
        json.dumps([c.model_dump() for c in all_clusters[:200]], indent=2), encoding="utf-8"
    )

    # 6. Bulk load DuckDB via PyArrow
    proto_tbl = pa.table({
        "nct_id": [r[0] for r in proto_rows],
        "lead_sponsor": [r[1] for r in proto_rows],
        "overall_status": [r[2] for r in proto_rows],
        "study_type": [r[3] for r in proto_rows],
        "phase": [r[4] for r in proto_rows],
        "enrollment_count": pa.array([r[5] for r in proto_rows], type=pa.int64()),
        "enrollment_type": [r[6] for r in proto_rows],
        "has_results": pa.array([r[7] for r in proto_rows], type=pa.bool_()),
        "start_date": [r[8] for r in proto_rows],
        "results_first_post_date": [r[9] for r in proto_rows],
    })
    wit_tbl = pa.table({
        "witness_id": [w.witness_id for w in all_witnesses],
        "invariant_id": [w.invariant_id for w in all_witnesses],
        "sub_rule": [w.sub_rule for w in all_witnesses],
        "severity_tier": [w.severity_tier for w in all_witnesses],
        "severity_score": pa.array([w.severity_score for w in all_witnesses], type=pa.float64()),
        "nct_id": [w.nct_id for w in all_witnesses],
        "lead_sponsor": [w.lead_sponsor or "" for w in all_witnesses],
        "phase": [w.phase or "" for w in all_witnesses],
        "enrollment_count": pa.array([w.enrollment_count for w in all_witnesses], type=pa.int64()),
        "results_first_post_date": [w.results_first_post_date or "" for w in all_witnesses],
        "predicate_violated": [w.predicate_violated for w in all_witnesses],
        "explanation": [w.explanation for w in all_witnesses],
    })
    con = duckdb.connect(str(DUCKDB_PATH))
    con.register("_proto_tbl", proto_tbl)
    con.execute("DROP TABLE IF EXISTS studies_proto")
    con.execute("CREATE TABLE studies_proto AS SELECT * FROM _proto_tbl")
    con.register("_wit_tbl", wit_tbl)
    con.execute("DROP TABLE IF EXISTS witnesses")
    con.execute("CREATE TABLE witnesses AS SELECT * FROM _wit_tbl")
    con.close()

    # 7. Docket & proof-carrying witness artifacts (.json + .smt2)
    docket = build_docket(all_witnesses, all_clusters, target_size=32)
    for entry in docket:
        w = entry.witness
        (WITNESS_DIR / f"{w.witness_id}.json").write_text(w.model_dump_json(indent=2), encoding="utf-8")
        if w.witness_id in smt_blobs:
            (WITNESS_DIR / f"{w.witness_id}.smt2").write_text(smt_blobs[w.witness_id], encoding="utf-8")

    w_scores = {w.witness_id: w.severity_score for w in all_witnesses if w.witness_id in smt_blobs}
    for wid in sorted(w_scores, key=lambda k: w_scores[k], reverse=True)[:300]:
        p = WITNESS_DIR / f"{wid}.smt2"
        if not p.exists():
            p.write_text(smt_blobs[wid], encoding="utf-8")

    write_docket_outputs(
        docket, prevalence, manifest, DATA_DIR,
        schemas_dir=SCHEMAS_DIR, docs_dir=DOCS_DIR, verdicts_dir=VERDICTS_DIR,
    )
    print(f"[wave1] COMPLETE! Docket={len(docket)} entries -> data/docket.md | DuckDB -> {DUCKDB_PATH}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Wave 1 formal verification pipeline (parallel)")
    parser.add_argument("--skip-pubmed", action="store_true")
    parser.add_argument("--max-pmids", type=int, default=2400)
    parser.add_argument("--workers", type=int, default=0)
    args = parser.parse_args()
    run_wave1(skip_pubmed=args.skip_pubmed, max_total_pmids=args.max_pmids, workers=args.workers)


if __name__ == "__main__":
    main()
