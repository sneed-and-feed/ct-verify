"""Rank witnesses & systematic clusters into a stratified Investigation Docket for Wave 2 /swarm."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from ct_verify.schemas import DocketEntry, SponsorCluster, Verdict, Witness

_RED_TEAM_QS = {
    "INV-FLOW": [
        "Confirm via live API v2 JSON whether crossover, re-randomization, or rollover arms explain the count imbalance.",
        "Check preAssignmentDetails, recruitmentDetails, and period descriptions for screening failures or off-protocol additions.",
        "Search PubMed/Europe PMC/web for the NCT ID to check if published CONSORT flow matches or copied the bad number.",
    ],
    "INV-BASE": [
        "Check measure description/populationDescription for subgroup denominators or rounding/truncation rules.",
        "For sex/age eligibility contradictions, check if protocol amendment widened eligibility or record had a dropdown coding typo.",
        "Verify whether linked RESULT paper reports the same impossible baseline percentage/age/sex.",
    ],
    "INV-AE": [
        "Check AE timeFrame, populationDescription, and notes for exposure-time/multiple-enrollment/non-TEAE explanations.",
        "For Frechet violations, confirm exact JSON integers on live API and check whether NLM displays a warning on the web record.",
        "Check arXiv/PubMed/FAERS/FDA literature to see if this trial's AE totals contaminated any meta-analysis or safety review.",
    ],
    "INV-STAT": [
        "Check statisticalComment, pValueComment, estimateComment for multiplicity adjustment, one-sided alpha, non-inferiority margin, or log-scale CI.",
        "Recompute from raw table in the linked PubMed/PMC paper (not just abstract) — did the registry or the paper introduce the error?",
        "For SE-as-SD candidates, confirm unit/dispersion label in published Table 1/Table 2.",
    ],
    "INV-TEMP": [
        "Inspect live record Study History (web UI if available) for administrative re-openings or backdated registry migrations.",
        "Check whether 'WITHDRAWN' with enrollment > 0 reflects target/estimated enrollment left over after withdrawal.",
    ],
    "INV-SCHEMA": [
        "Determine if this is a systematic NLM migration/ETL bug (cluster across upload years/dates) vs isolated sponsor typo.",
        "Search ClinicalTrials.gov release notes / web / arXiv to verify whether this pipeline bug is already documented.",
    ],
    "INV-DUP": [
        "Verify whether the duplicate NCT IDs are unmerged duplicate registrations (same protocol/alias candidates) vs distinct trials with copy-pasted tables!",
        "Check if both NCT IDs were double-counted in any systematic review, meta-analysis, or ML clinical-trial benchmark on arXiv.",
    ],
    "INV-XREF-PUB": [
        "Read the full PubMed abstract (and Europe PMC OA full text if available) to rule out interim-cut, subgroup-N, or secondary-endpoint confusion.",
        "Verify retraction/erratum notice text directly and check whether ClinicalTrials.gov has any unlinked warning or post-retraction update.",
        "Check arXiv/PubMed citations of the retracted/contradictory NCT-PMID pair for downstream contamination.",
    ],
}


def _priority_score(w: Witness, cluster_boost: float = 0.0) -> float:
    enr_bonus = min(10.0, math.log10(max(w.enrollment_count or 1, 1)) * 2.5)
    pmid_bonus = 6.0 if w.linked_pmids_result else 0.0
    phase_bonus = 4.0 if w.phase and any(p in w.phase for p in ("PHASE3", "PHASE4", "PHASE2")) else 0.0
    return round(w.severity_score * 0.7 + enr_bonus + pmid_bonus + phase_bonus + cluster_boost, 2)


def build_docket(
    witnesses: list[Witness],
    clusters: list[SponsorCluster],
    *,
    target_size: int = 32,
) -> list[DocketEntry]:
    """Build a balanced, high-signal stratified docket spanning every contradiction class."""
    w_by_id = {w.witness_id: w for w in witnesses}
    selected: list[DocketEntry] = []
    used_ncts: set[str] = set()
    used_clusters: set[str] = set()
    sub_counts: dict[str, int] = defaultdict(int)

    # Per sub-rule caps so one noisy rule cannot drown the swarm docket
    sub_cap = {
        "deaths_exceed_serious_affected": 0,
        "sample_size_2x_mismatch": 2,
        "sex_eligibility_contradiction": 2,
        "negative_ratio_estimate": 2,
        "pvalue_out_of_domain": 2,
        "started_exceeds_actual_enrollment": 3,
        "binary_2x2_pvalue_mismatch": 2,
        "ci_excludes_null_but_nonsig_p": 2,
        "ci_inverted_bounds": 1,
        "estimate_outside_ci": 2,
        "locale_decimal_comma_in_numeric": 2,
        "grim_percentage_infeasible": 2,
        "percentage_out_of_domain": 1,
        "event_group_affected_exceeds_at_risk": 2,
        "frechet_upper_bound_violated": 2,
        "ae_table_exact_clone": 3,
        "outcome_table_exact_clone": 2,
        "retracted_result_publication": 3,
        "primary_p_vs_abstract_sig": 2,
        "recruiting_with_posted_results": 1,
        "results_submitted_before_start": 1,
        "results_post_before_submit": 1,
        "study_post_before_submit": 1,
        "withdrawn_with_nonzero_enrollment": 1,
    }

    # 1. Top non-death systematic clusters (deduplicated across NCT overlap so e.g. NCT00255151 isn't listed twice)
    top_fp = [c for c in clusters if c.group_type == "fingerprint" and c.sub_rule == "ae_table_exact_clone"][:6]
    top_om_fp = [c for c in clusters if c.group_type == "fingerprint" and c.sub_rule == "outcome_table_exact_clone"][:4]
    top_sp = sorted(
        [
            c for c in clusters
            if c.group_type == "lead_sponsor"
            and c.sub_rule not in ("deaths_exceed_serious_affected", "cross_period_resurrection")
            and c.affected_nct_count >= 15
        ],
        key=lambda c: ((c.failure_rate or 0.0) * 100.0 + c.affected_nct_count * 0.5),
        reverse=True,
    )[:4]
    cluster_added = 0
    for c in (top_fp + top_om_fp + top_sp):
        if cluster_added >= 6:
            break
        rep = w_by_id.get(c.representative_witness_id)
        if not rep or c.cluster_id in used_clusters:
            continue
        if sub_counts[c.sub_rule] >= sub_cap.get(c.sub_rule, 2):
            continue
        # Skip if representative NCT or majority of sample NCTs already covered by another cluster
        if rep.nct_id in used_ncts or any(nid in used_ncts for nid in c.sample_nct_ids[:3]):
            continue
        score = _priority_score(rep, cluster_boost=min(20.0, math.log2(max(c.affected_nct_count, 2)) * 4.5))
        selected.append(DocketEntry(
            docket_id=f"DK-{len(selected)+1:02d}",
            entry_type="cluster",
            invariant_id=c.invariant_id,
            sub_rule=c.sub_rule,
            priority_score=score,
            nct_ids=c.sample_nct_ids[:10],
            linked_pmids=rep.linked_pmids_result[:5],
            headline=f"[{c.group_type}] {c.group_key[:45]}: {c.affected_nct_count}/{c.total_tested_for_group or '?'} fail {c.sub_rule}",
            witness=rep,
            cluster=c,
            red_team_questions=_RED_TEAM_QS.get(c.invariant_id, []),
        ))
        used_clusters.add(c.cluster_id)
        used_ncts.update(c.sample_nct_ids[:10])
        sub_counts[c.sub_rule] += 1
        cluster_added += 1

    # 2. Seed at least 1 top witness from every high-signal formal sub_rule
    must_seed_order = [
        "retracted_result_publication",
        "event_group_affected_exceeds_at_risk",
        "frechet_upper_bound_violated",
        "binary_2x2_pvalue_mismatch",
        "ci_inverted_bounds",
        "estimate_outside_ci",
        "locale_decimal_comma_in_numeric",
        "ci_excludes_null_but_nonsig_p",
        "pvalue_out_of_domain",
        "negative_ratio_estimate",
        "percentage_out_of_domain",
        "grim_percentage_infeasible",
        "sex_eligibility_contradiction",
        "started_exceeds_actual_enrollment",
        "dropwithdraw_exceeds_not_completed",
        "primary_p_vs_abstract_sig",
        "recruiting_with_posted_results",
        "results_submitted_before_start",
        "results_post_before_submit",
        "study_post_before_submit",
        "withdrawn_with_nonzero_enrollment",
        "sample_size_2x_mismatch",
    ]
    by_sub: dict[str, list[Witness]] = defaultdict(list)
    for w in witnesses:
        by_sub[w.sub_rule].append(w)
    for sub in by_sub:
        by_sub[sub].sort(key=lambda w: _priority_score(w), reverse=True)

    # Round-robin 1 pass then 2nd pass respecting sub_cap
    for _pass in range(2):
        for sub in must_seed_order:
            if len(selected) >= target_size:
                break
            cap = sub_cap.get(sub, 1)
            if sub_counts[sub] >= cap:
                continue
            for w in by_sub.get(sub, []):
                if w.nct_id in used_ncts:
                    continue
                selected.append(DocketEntry(
                    docket_id=f"DK-{len(selected)+1:02d}",
                    entry_type="single_witness",
                    invariant_id=w.invariant_id,
                    sub_rule=w.sub_rule,
                    priority_score=_priority_score(w),
                    nct_ids=[w.nct_id, *w.related_nct_ids[:5]],
                    linked_pmids=w.linked_pmids_result[:5],
                    headline=f"{w.nct_id} ({w.sub_rule}): {w.explanation[:115]}",
                    witness=w,
                    red_team_questions=_RED_TEAM_QS.get(w.invariant_id, []),
                ))
                used_ncts.add(w.nct_id)
                sub_counts[sub] += 1
                break

    # 3. Backfill any remaining slots cleanly while obeying sub_cap
    for w in sorted(witnesses, key=lambda x: _priority_score(x), reverse=True):
        if len(selected) >= target_size:
            break
        if w.nct_id in used_ncts:
            continue
        if sub_counts[w.sub_rule] >= sub_cap.get(w.sub_rule, 1):
            continue
        selected.append(DocketEntry(
            docket_id=f"DK-{len(selected)+1:02d}",
            entry_type="single_witness",
            invariant_id=w.invariant_id,
            sub_rule=w.sub_rule,
            priority_score=_priority_score(w),
            nct_ids=[w.nct_id, *w.related_nct_ids[:5]],
            linked_pmids=w.linked_pmids_result[:5],
            headline=f"{w.nct_id} ({w.sub_rule}): {w.explanation[:115]}",
            witness=w,
            red_team_questions=_RED_TEAM_QS.get(w.invariant_id, []),
        ))
        used_ncts.add(w.nct_id)
        sub_counts[w.sub_rule] += 1

    selected.sort(key=lambda d: d.priority_score, reverse=True)
    for i, entry in enumerate(selected, 1):
        entry.docket_id = f"DK-{i:02d}"
    return selected


PROOF_BACKING_BY_SUBRULE: dict[str, str] = {
    # Z3 QF_LIA SMT proofs (unsat + minimal core)
    "period_conservation": "Z3_SMT_UNSAT",
    "dropwithdraw_exceeds_not_completed": "Z3_SMT_UNSAT",
    "started_exceeds_actual_enrollment": "Z3_SMT_UNSAT",
    "cross_period_resurrection": "Z3_SMT_UNSAT",
    # Deterministic exact integer / rational arithmetic & domain bounds (no .smt2)
    "num_affected_exceeds_at_risk": "EXACT_ARITHMETIC",
    "num_events_less_than_affected": "EXACT_ARITHMETIC",
    "event_group_affected_exceeds_at_risk": "EXACT_ARITHMETIC",
    "frechet_lower_bound_violated": "EXACT_ARITHMETIC",
    "frechet_upper_bound_violated": "EXACT_ARITHMETIC",
    "sex_eligibility_contradiction": "EXACT_ARITHMETIC",
    "sex_partition_sum_exceeds_denom": "EXACT_ARITHMETIC",
    "sex_partition_sum_below_denom": "EXACT_ARITHMETIC",
    "negative_sd": "EXACT_ARITHMETIC",
    "age_outside_full_range": "EXACT_ARITHMETIC",
    "age_below_eligibility_min": "EXACT_ARITHMETIC",
    "age_above_eligibility_max": "EXACT_ARITHMETIC",
    "grim_percentage_infeasible": "EXACT_ARITHMETIC",
    "percentage_out_of_domain": "EXACT_ARITHMETIC",
    "pvalue_out_of_domain": "EXACT_ARITHMETIC",
    "negative_ratio_estimate": "EXACT_ARITHMETIC",
    "ci_inverted_bounds": "EXACT_ARITHMETIC",
    "estimate_outside_ci": "EXACT_ARITHMETIC",
    "locale_decimal_comma_in_numeric": "EXACT_ARITHMETIC",
    "dropped_decimal_point_in_numeric": "EXACT_ARITHMETIC",
    # Interval partial-order / state-machine checks
    "start_after_primary_completion": "INTERVAL_ORDER",
    "primary_completion_after_completion": "INTERVAL_ORDER",
    "start_after_completion": "INTERVAL_ORDER",
    "results_submitted_before_start": "INTERVAL_ORDER",
    "actual_date_in_future": "INTERVAL_ORDER",
    "date_before_1950": "INTERVAL_ORDER",
    "withdrawn_with_nonzero_enrollment": "INTERVAL_ORDER",
    "recruiting_with_posted_results": "INTERVAL_ORDER",
    "study_qc_before_submit": "INTERVAL_ORDER",
    "study_post_before_submit": "INTERVAL_ORDER",
    "results_qc_before_submit": "INTERVAL_ORDER",
    "results_post_before_submit": "INTERVAL_ORDER",
    # SciPy numerical statistical re-derivation
    "ci_excludes_null_but_nonsig_p": "STAT_REDERIVATION",
    "ci_spans_null_but_sig_p": "STAT_REDERIVATION",
    "binary_2x2_pvalue_mismatch": "STAT_REDERIVATION",
    "continuous_ttest_pvalue_mismatch": "STAT_REDERIVATION",
    "se_entered_as_sd": "STAT_REDERIVATION",
    # Heuristic / soft screening flags
    "deaths_exceed_serious_affected": "HEURISTIC_SCREEN",
    "ae_at_risk_far_exceeds_enrollment": "HEURISTIC_SCREEN",
    "implausible_enrollment_gt_10m": "HEURISTIC_SCREEN",
    "ae_table_exact_clone": "HEURISTIC_SCREEN",
    "outcome_table_exact_clone": "HEURISTIC_SCREEN",
    "retracted_result_publication": "HEURISTIC_SCREEN",
    "erratum_result_publication": "HEURISTIC_SCREEN",
    "sample_size_2x_mismatch": "HEURISTIC_SCREEN",
    "primary_p_vs_abstract_sig": "HEURISTIC_SCREEN",
}


def proof_backing_for(sub_rule: str) -> str:
    return PROOF_BACKING_BY_SUBRULE.get(sub_rule, "HEURISTIC_SCREEN")


def write_docket_outputs(
    docket: list[DocketEntry],
    prevalence: dict[str, Any],
    manifest: dict[str, Any],
    out_dir: Path,
    *,
    schemas_dir: Path | None = None,
    docs_dir: Path | None = None,
    verdicts_dir: Path | None = None,
) -> None:
    """Write data/docket.json, data/docket.md, schemas/verdict.schema.json, and docs/ADJUDICATION_RUBRIC.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if verdicts_dir is not None:
        verdicts_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "docket.json").write_text(
        json.dumps([e.model_dump() for e in docket], indent=2),
        encoding="utf-8",
    )
    if schemas_dir is not None:
        schemas_dir.mkdir(parents=True, exist_ok=True)
        (schemas_dir / "verdict.schema.json").write_text(
            json.dumps(Verdict.model_json_schema(), indent=2),
            encoding="utf-8",
        )

    # Aggregate 3-tier provenance breakdown explicitly
    tier_totals: dict[str, int] = defaultdict(int)
    for row in prevalence.get("by_sub_rule", []):
        pb = proof_backing_for(row["sub_rule"])
        row["proof_backing"] = pb
        tier_totals[pb] += int(row["witness_count"])
    prevalence["proof_backing_totals"] = dict(tier_totals)
    (out_dir / "prevalence_summary.json").write_text(json.dumps(prevalence, indent=2), encoding="utf-8")

    ts = manifest.get("data_timestamp_pre", "unknown")
    z3_tot = tier_totals.get("Z3_SMT_UNSAT", 0)
    det_tot = tier_totals.get("EXACT_ARITHMETIC", 0) + tier_totals.get("INTERVAL_ORDER", 0) + tier_totals.get("STAT_REDERIVATION", 0)
    heur_tot = tier_totals.get("HEURISTIC_SCREEN", 0)
    md_lines = [
        "# ct-verify — Wave 1 Investigation Docket",
        "",
        f"- **Snapshot (`dataTimestamp`)**: `{ts}` (consistent={manifest.get('snapshot_consistent')})",
        f"- **Pass A (Protocol-level)**: {prevalence.get('total_proto_studies', 0):,} studies",
        f"- **Pass B (Full `resultsSection`)**: {prevalence.get('total_results_studies', 0):,} studies",
        "",
        "## Provenance Tier Breakdown (Never Blended)",
        "",
        "> **Provenance Note**: Wave 1 emits automated candidates across distinct verification methods. Only `Z3_SMT_UNSAT` rows are backed by an SMT solver (`QF_LIA` `unsat` + minimal core; top 300 + docket entries exported as standalone `witnesses/*.smt2`), and even an SMT `unsat` proves contradiction *under the modeled conservation axioms*, requiring Wave 2 protocol red-teaming.",
        "",
        "| Provenance Tier | Witness Count | Description |",
        "| --- | ---: | --- |",
        f"| `Z3_SMT_UNSAT` | {z3_tot:,} | Z3 `QF_LIA` solver `unsat` + minimal core (top 300 + docket serialized to `witnesses/*.smt2`) |",
        f"| `EXACT_ARITHMETIC` + `INTERVAL_ORDER` + `STAT_REDERIVATION` | {det_tot:,} | Deterministic Python / `Fraction` / `DateInterval` / SciPy checks (no `.smt2`) |",
        f"| `HEURISTIC_SCREEN` | {heur_tot:,} | Soft anomaly screens (`deaths_exceed_serious_affected`, clone hashes, PubMed regex screens) |",
        "",
        "## Corpus-Wide Prevalence Summary",
        "",
        "| Invariant | Sub-Rule | Proof Backing | Witnesses | Unique NCTs | Denominator | Rate |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in prevalence.get("by_sub_rule", []):
        rate_s = f"{row['rate']*100:.3f}%" if row.get("rate") is not None else "n/a"
        md_lines.append(
            f"| `{row['invariant_id']}` | `{row['sub_rule']}` | `{row['proof_backing']}` | {row['witness_count']:,} | "
            f"{row['unique_ncts']:,} | {row['denominator']:,} | {rate_s} |"
        )

    md_lines.extend([
        "",
        f"## Ranked Investigation Docket ({len(docket)} Entries)",
        "",
        "| ID | Score | Type | Proof Backing | Invariant | Sub-Rule | NCT(s) | PMIDs | Summary |",
        "| --- | ---: | --- | --- | --- | --- | --- | --- | --- |",
    ])
    for e in docket:
        ncts = ", ".join(e.nct_ids[:3]) + (f" (+{len(e.nct_ids)-3})" if len(e.nct_ids) > 3 else "")
        pmids = ", ".join(e.linked_pmids[:2]) if e.linked_pmids else "—"
        pb = proof_backing_for(e.sub_rule)
        if e.witness.smtlib2_ref:
            pb = f"{pb} (.smt2)"
        summary = e.headline.replace("|", "/")
        md_lines.append(
            f"| `{e.docket_id}` | {e.priority_score:.1f} | {e.entry_type} | `{pb}` | `{e.invariant_id}` | "
            f"`{e.sub_rule}` | {ncts} | {pmids} | {summary} |"
        )

    (out_dir / "docket.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    if docs_dir is not None:
        docs_dir.mkdir(parents=True, exist_ok=True)
        rubric = """# Forensic Adjudication Rubric — ct-verify

Every docketed anomaly (`DK-01` .. `DK-32`) MUST survive independent **forensic investigation**, **adversarial red-teaming**, and **independent verification** before publication in `REPORT.md`.

## Final Verdict Taxonomy (enforced by `scripts/validate_verdicts.py` & `schemas/verdict.schema.json`)

1. `CONFIRMED_CORRUPTION` — Database/ETL/pipeline bug, impossible number, or cross-trial clone confirmed via live `https://clinicaltrials.gov/api/v2/studies/{nctId}` replay (and Z3 `.smt2` replay where applicable).
2. `LITERATURE_CONTAMINATION` — Confirmed corrupted, contradictory, or retracted NCT record cited downstream in ≥1 peer-reviewed paper, systematic review, meta-analysis, regulatory document, or arXiv preprint / ML benchmark. **Requires ≥1 populated `contamination_hits` entry with verified identifier and URL.**
3. `CONFIRMED_CONTRADICTION` — Verified irreconcilable contradiction between ClinicalTrials.gov and a linked PubMed/PMC `RESULT` publication (checked against full abstract and Europe PMC OA full text where available).
4. `DOWNGRADED_PROTOCOL_EXPLAINED` — Technically triggered an automated invariant, but explained by protocol design (crossover/rollover/run-in, mITT vs ITT, maternal-infant dyad, non-TEAE deaths, multiplicity adjustment, interim cut, or verbatim `comment`/`description` note).
5. `KNOWN_ERRATA` — Already explicitly acknowledged in an erratum, correction notice, NLM release note, or prior published audit.
6. `KILLED_ARTIFACT` — Caused by a bug, parser assumption, or blind spot in our Wave 1 engine. **Requires non-empty `regression_test_needed` specifying the exact test to add to `tests/`.**

## Machine Validation Gate
Every verdict saved in `verdicts/<DK-ID>.json` MUST pass:
```bash
uv run python scripts/validate_verdicts.py --require-complete --require-verified
```

## Epistemic Standards
- Never fabricate PMIDs, PMCIDs, DOIs, arXiv IDs, quotes, or URLs.
- Query external databases strictly through the polite rate-limited wrappers (`clinical_trials_api.py`, `pubmed_api.py`, `europepmc_api.py`, `search_arxiv.py`).
- Always retrieve full live ClinicalTrials.gov JSON including `DescriptionModule`, `preAssignmentDetails`, `populationDescription`, `pValueComment`, `statisticalComment`, and `estimateComment`.
"""
        (docs_dir / "ADJUDICATION_RUBRIC.md").write_text(rubric, encoding="utf-8")
