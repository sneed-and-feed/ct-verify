"""INV-XREF-PUB: Batch PubMed & Europe PMC cross-audit for RESULT-linked clinical trials.

Checks:
  1. Retracted / Expression of Concern / Erratum publications linked as RESULT PMIDs.
  2. Large sample-size divergence between ClinicalTrials.gov ACTUAL EnrollmentCount and PubMed abstract N.
  3. Primary outcome p-value / significance claim contradictions (e.g. registry primary p >= 0.15
     vs abstract reporting p < 0.05 or 'statistically significant' on primary endpoint).

Uses official pubmed_api.py and europepmc_api.py wrappers exclusively (honoring rate limits
and automatically picking up NCBI_API_KEY from ~/.env when configured).
"""

from __future__ import annotations

import json
import random
import re
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from ct_verify.config import DATA_DIR, EUROPEPMC_SCRIPT, PUBMED_SCRIPT
from ct_verify.logic.intervals import parse_numeric_interval
from ct_verify.schemas import Witness

_N_RE = re.compile(
    r"(?:(?<!;\s)(?<!\(\s)\bn\s*=\s*([1-9]\d{0,2}(?:[,\u2009\u00a0 ]\d{3})+|[1-9]\d{1,6})(?!\.\d)(?![^\(]*\))|\b(?:enrolled|randomized|randomised|recruited|total\s+of|among|included|of)\s+([1-9]\d{0,2}(?:[,\u2009\u00a0 ]\d{3})+|[1-9]\d{1,6})(?!\.\d)\s+(?:patients|participants|subjects|adults|children|women|men|individuals|infants|cases|volunteers)\b)",
    re.I,
)
_P_RE = re.compile(r"\bp\s*([=<>≤≥])\s*(0?\.\d+|1\.0+|[<>]\s*0?\.\d+)\b", re.I)
_RETRACT_RE = re.compile(r"\b(retracted|retraction\s+of|expression\s+of\s+concern|withdrawn\s+by\s+publisher)\b", re.I)
_ERRATUM_RE = re.compile(r"\b(erratum|corrigendum|correction\s+to|published\s+correction)\b", re.I)


def extract_abstract_sample_sizes(abstract: str) -> list[int]:
    """Extract plausible total trial sample sizes while skipping HR/CI parenthetical event counts."""
    # Remove parenthetical clauses containing CI / HR / RR / OR alongside '; n='
    cleaned = re.sub(r"\([^)]*(?:CI|HR|RR|OR|hazard|ratio)[^)]*\)", " ", abstract, flags=re.I)
    out: list[int] = []
    for m in _N_RE.finditer(cleaned):
        raw_n = re.sub(r"[,\s\u2009\u00a0]+", "", (m.group(1) or m.group(2) or ""))
        if raw_n.isdigit():
            val = int(raw_n)
            if 10 <= val <= 5_000_000:
                out.append(val)
    return out


def has_scoped_primary_p_contradiction(abstract: str, registry_primary_p: float) -> list[str]:
    """Return significant (<0.01) p-values ONLY from sentences discussing the primary outcome,
    and suppress if the registry null primary p-value itself already appears in the abstract."""
    all_ps = []
    for m in _P_RE.finditer(abstract):
        iv = parse_numeric_interval(f"{m.group(1)}{m.group(2)}")
        if iv is not None and 0.0 <= float(iv.lo) and float(iv.hi) <= 1.0:
            all_ps.append(iv)
    # Suppress if registry null p-value already reported verbatim (within +-0.02)
    if any(abs(p.midpoint_float() - registry_primary_p) <= 0.02 for p in all_ps):
        return []
    sig_in_primary: list[str] = []
    for sent in re.split(r"(?<=[.!?])\s+", abstract):
        if "primary" not in sent.lower():
            continue
        for m in _P_RE.finditer(sent):
            iv = parse_numeric_interval(f"{m.group(1)}{m.group(2)}")
            if iv is not None and float(iv.hi) < 0.01:
                sig_in_primary.append(iv.raw)
    return sig_in_primary


def _run_pubmed_cmd(out_file: Path, func: str, arg: str, extra: list[str] | None = None) -> Any:
    cmd = ["uv", "run", str(PUBMED_SCRIPT), str(out_file), func, arg, *(extra or [])]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"pubmed_api {func} failed ({res.returncode}): {res.stderr[:500]} {res.stdout[:500]}")
    return json.loads(out_file.read_text(encoding="utf-8"))


def fetch_abstracts_batched(pmids: list[str], chunk_size: int = 200) -> dict[str, dict[str, Any]]:
    """Fetch PubMed abstracts in polite batches via NCBI History Server where N > 10."""
    uniq = sorted({str(p).strip() for p in pmids if str(p).strip().isdigit()})
    if not uniq:
        return {}
    results: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="ctv_pm_") as tmp_s:
        tmp = Path(tmp_s)
        for i in range(0, len(uniq), chunk_size):
            batch = uniq[i : i + chunk_size]
            joined = ",".join(batch)
            tag = uuid.uuid4().hex[:8]
            if len(batch) > 10:
                sess_file = tmp / f"sess_{tag}.json"
                sess = _run_pubmed_cmd(sess_file, "cache_results_history", joined)
                abs_file = tmp / f"abs_{tag}.json"
                rows = _run_pubmed_cmd(
                    abs_file,
                    "fetch_article_abstracts",
                    "",
                    ["--webenv", str(sess["webenv"]), "--query_key", str(sess["query_key"])],
                )
            else:
                abs_file = tmp / f"abs_{tag}.json"
                rows = _run_pubmed_cmd(abs_file, "fetch_article_abstracts", joined)
            for row in rows or []:
                pmid = str(row.get("pmid") or "")
                if pmid:
                    results[pmid] = row
            print(f"[pubmed] fetched {min(i + chunk_size, len(uniq))}/{len(uniq)} abstracts", flush=True)
    return results


def search_retracted_pmids(pmids: list[str], chunk_size: int = 100) -> set[str]:
    """Query PubMed directly for Retracted Publication / Expression of Concern tags on candidate PMIDs."""
    uniq = sorted({str(p).strip() for p in pmids if str(p).strip().isdigit()})
    flagged: set[str] = set()
    with tempfile.TemporaryDirectory(prefix="ctv_ret_") as tmp_s:
        tmp = Path(tmp_s)
        for i in range(0, len(uniq), chunk_size):
            batch = uniq[i : i + chunk_size]
            pmid_or = " OR ".join(f"{p}[uid]" for p in batch)
            q = (
                f"({pmid_or}) AND (\"Retracted Publication\"[pt] OR \"Retraction of Publication\"[pt] "
                "OR \"Expression of Concern\"[pt])"
            )
            out_f = tmp / f"ret_{uuid.uuid4().hex[:8]}.json"
            hits = _run_pubmed_cmd(out_f, "search_pubmed", q, ["--max_results", str(chunk_size)])
            for p in hits or []:
                flagged.add(str(p))
    return flagged


def fetch_europepmc_retraction_check(pmid: str) -> dict[str, Any] | None:
    """Confirm OA / retraction / citation count for a top candidate PMID via Europe PMC wrapper."""
    with tempfile.TemporaryDirectory(prefix="ctv_epmc_") as tmp_s:
        out_f = Path(tmp_s) / f"epmc_{pmid}.json"
        cmd = [
            "uv", "run", str(EUROPEPMC_SCRIPT),
            "search", f"EXT_ID:{pmid} AND SRC:MED",
            "--max_results", "1", "--output", str(out_f),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0 or not out_f.exists():
            return None
        data = json.loads(out_f.read_text(encoding="utf-8"))
        rows = data.get("results") or []
        return rows[0] if rows else None


def run_pubmed_cross_audit(
    trial_digests: dict[str, dict[str, Any]],
    candidate_ncts: list[str],
    data_timestamp: str,
    next_id_fn,
    *,
    control_sample_size: int = 300,
    seed: int = 20261222,
    max_total_pmids: int = 1200,
) -> tuple[list[Witness], dict[str, Any]]:
    """Cross-audit top candidate NCTs + a seeded random control slice against PubMed.

    Returns (witnesses, xref_stats).
    """
    # Select RESULT-linked trials from candidates + random control baseline
    all_linked = [nct for nct, d in trial_digests.items() if d.get("result_pmids")]
    rng = random.Random(seed)
    cand_linked = [nct for nct in candidate_ncts if nct in trial_digests and trial_digests[nct].get("result_pmids")]
    cand_set = set(cand_linked)
    pool_ctrl = [nct for nct in all_linked if nct not in cand_set]
    ctrl_ncts = rng.sample(pool_ctrl, min(control_sample_size, len(pool_ctrl)))

    selected_ncts = cand_linked + ctrl_ncts
    pmid_to_ncts: dict[str, list[str]] = {}
    for nct in selected_ncts:
        for p in trial_digests[nct]["result_pmids"][:3]:
            pmid_to_ncts.setdefault(str(p), []).append(nct)
            if len(pmid_to_ncts) >= max_total_pmids:
                break
        if len(pmid_to_ncts) >= max_total_pmids:
            break

    pmids = sorted(pmid_to_ncts.keys())
    print(f"[xref] Auditing {len(pmids)} unique RESULT PMIDs ({len(cand_linked)} candidate + {len(ctrl_ncts)} control NCTs)", flush=True)

    # Save target cache for reproducibility
    (DATA_DIR / "xref_targets.json").write_text(
        json.dumps({"candidate_ncts": cand_linked, "control_ncts": ctrl_ncts, "n_pmids": len(pmids)}, indent=2),
        encoding="utf-8",
    )

    retracted_pmids = search_retracted_pmids(pmids)
    abstracts = fetch_abstracts_batched(pmids)

    witnesses: list[Witness] = []
    n_retracted = 0
    n_n_mismatch = 0
    n_p_contradiction = 0
    ctrl_n_mismatch = 0
    ctrl_p_contradiction = 0
    ctrl_set = set(ctrl_ncts)

    for pmid, nct_list in pmid_to_ncts.items():
        art = abstracts.get(pmid) or {}
        title = str(art.get("title") or "")
        abstract = str(art.get("abstract") or "")
        blob = f"{title}\n{abstract}"

        # 1. Retracted publication / Expression of concern!
        is_ret = pmid in retracted_pmids or bool(_RETRACT_RE.search(title))
        is_err = bool(_ERRATUM_RE.search(title))

        # Extract candidate N values from abstract (handles 'of 35,533 men' and skips HR/CI parentheticals)
        abs_ns = extract_abstract_sample_sizes(abstract)

        for nct in nct_list:
            d = trial_digests[nct]
            is_ctrl = nct in ctrl_set
            enr = d.get("enrollment_count")
            enr_type = d.get("enrollment_type")
            meta = {
                "nct_id": nct,
                "lead_sponsor": d.get("lead_sponsor"),
                "phase": d.get("phase"),
                "enrollment_count": enr,
                "overall_status": d.get("overall_status"),
                "results_first_post_date": d.get("results_first_post_date"),
                "linked_pmids_result": d.get("result_pmids", []),
            }

            if is_ret:
                n_retracted += 1
                synced_ret = pmid in (d.get("synced_retracted_pmids") or [])
                wid = next_id_fn("INV-XREF-PUB")
                witnesses.append(Witness(
                    witness_id=wid, invariant_id="INV-XREF-PUB", sub_rule="retracted_result_publication",
                    severity_tier="XREF_MISMATCH", severity_score=98.0, data_timestamp=data_timestamp,
                    preconditions_verified=["pubmed_retraction_pt_or_title", "ctgov_type_RESULT"],
                    json_paths=["protocolSection.referencesModule.references"],
                    observed_values={
                        "pmid": pmid, "title": title[:220], "journal": art.get("journal"),
                        "pubdate": art.get("pubdate"), "is_control": is_ctrl, "doi": art.get("doi"),
                        "ctgov_ref_retractions_synced": synced_ret,
                    },
                    predicate_violated="RESULT publication should not remain linked with unwarned resultsSection after retraction",
                    explanation=(
                        f"ClinicalTrials.gov {nct} cites PMID {pmid} as type=RESULT, which is flagged RETRACTED/EOC on PubMed "
                        f"(ctgov_ref_retractions_synced={synced_ret}; '{title[:110]}')."
                    ),
                    magnitude={"retracted": True, "in_control_slice": is_ctrl, "synced_ret": synced_ret},
                    **meta,
                ))
            elif is_err:
                wid = next_id_fn("INV-XREF-PUB")
                witnesses.append(Witness(
                    witness_id=wid, invariant_id="INV-XREF-PUB", sub_rule="erratum_result_publication",
                    severity_tier="SOFT_ANOMALY", severity_score=64.0, data_timestamp=data_timestamp,
                    preconditions_verified=["title_erratum_match", "ctgov_type_RESULT"],
                    json_paths=["protocolSection.referencesModule.references"],
                    observed_values={"pmid": pmid, "title": title[:220], "is_control": is_ctrl},
                    predicate_violated="RESULT publication carries erratum/correction",
                    explanation=f"ClinicalTrials.gov {nct} RESULT PMID {pmid} is an Erratum/Corrigendum.",
                    magnitude={"erratum": True},
                    **meta,
                ))

            # 2. Extreme sample size divergence (only ACTUAL enrollment >= 50)
            if enr_type == "ACTUAL" and isinstance(enr, int) and enr >= 50 and abs_ns and not is_ret:
                closest = min(abs_ns, key=lambda x: abs(x - enr))
                ratio = max(closest, enr) / max(min(closest, enr), 1)
                if ratio >= 2.0 and all(max(x, enr) / max(min(x, enr), 1) >= 1.8 for x in abs_ns) and abs(closest - enr) >= 40:
                    n_n_mismatch += 1
                    if is_ctrl:
                        ctrl_n_mismatch += 1
                    wid = next_id_fn("INV-XREF-PUB")
                    witnesses.append(Witness(
                        witness_id=wid, invariant_id="INV-XREF-PUB", sub_rule="sample_size_2x_mismatch",
                        severity_tier="XREF_MISMATCH",
                        severity_score=round(min(94.0, 74.0 + min(20.0, ratio * 3.0)), 2),
                        data_timestamp=data_timestamp,
                        preconditions_verified=["actual_enrollment_ge_50", "all_abstract_Ns_differ_ge_1.8x", "excluded_hr_ci_parentheticals"],
                        json_paths=["protocolSection.designModule.enrollmentInfo", "protocolSection.referencesModule.references"],
                        observed_values={"pmid": pmid, "title": title[:200], "ctgov_enrollment": enr, "abstract_ns_extracted": sorted(set(abs_ns))[:8], "closest_n": closest, "is_control": is_ctrl},
                        predicate_violated="CT.gov ACTUAL EnrollmentCount approx PubMed abstract N",
                        explanation=f"{nct} lists ACTUAL EnrollmentCount={enr}, whereas linked RESULT PMID {pmid} mentions N={sorted(set(abs_ns))[:5]} (>= {ratio:.1f}x divergence).",
                        magnitude={"ratio": round(ratio, 2), "abs_diff": abs(closest - enr), "in_control_slice": is_ctrl},
                        **meta,
                    ))

            # 3. Sentence-scoped primary outcome p-value flip vs abstract
            prim_ps = d.get("primary_pvalues") or []
            if len(prim_ps) == 1 and prim_ps[0] >= 0.25 and not is_ret:
                scoped_sig = has_scoped_primary_p_contradiction(abstract, prim_ps[0])
                if scoped_sig:
                    n_p_contradiction += 1
                    if is_ctrl:
                        ctrl_p_contradiction += 1
                    wid = next_id_fn("INV-XREF-PUB")
                    witnesses.append(Witness(
                        witness_id=wid, invariant_id="INV-XREF-PUB", sub_rule="primary_p_vs_abstract_sig",
                        severity_tier="XREF_MISMATCH", severity_score=86.0, data_timestamp=data_timestamp,
                        preconditions_verified=["single_primary_p_ge_0.25", "sentence_scoped_primary_p_lt_0.01", "registry_p_absent_from_abstract"],
                        json_paths=["resultsSection.outcomeMeasuresModule", "protocolSection.referencesModule.references"],
                        observed_values={"pmid": pmid, "title": title[:200], "ctgov_primary_p": prim_ps[0], "abstract_sig_ps": scoped_sig[:5], "is_control": is_ctrl},
                        predicate_violated="registry primary p-value directionally consistent with published abstract primary-outcome sentence",
                        explanation=f"{nct} single primary outcome reports p={prim_ps[0]:.3g}, yet linked RESULT PMID {pmid} primary sentence cites {scoped_sig[:3]}.",
                        magnitude={"ctgov_p": prim_ps[0], "in_control_slice": is_ctrl},
                        **meta,
                    ))

    # Persist slim abstract cache for Wave 2 swarm verification
    (DATA_DIR / "raw" / "xref_abstracts_slim.json").write_text(
        json.dumps({p: {k: v for k, v in a.items() if k in ("pmid", "title", "journal", "pubdate", "doi", "abstract")} for p, a in abstracts.items()}),
        encoding="utf-8",
    )

    stats = {
        "n_pmids_checked": len(pmids),
        "n_candidate_ncts": len(cand_linked),
        "n_control_ncts": len(ctrl_ncts),
        "retracted_hits": n_retracted,
        "sample_size_2x_hits": n_n_mismatch,
        "sample_size_2x_control_hits": ctrl_n_mismatch,
        "primary_p_flip_hits": n_p_contradiction,
        "primary_p_flip_control_hits": ctrl_p_contradiction,
    }
    return witnesses, stats
