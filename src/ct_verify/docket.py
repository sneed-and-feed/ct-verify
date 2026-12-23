"""Rank witnesses & systematic clusters into a stratified Investigation Docket for Wave 2 /swarm."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from ct_verify.schemas import DocketEntry, SponsorCluster, Witness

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
    """Build a balanced, stratified docket of top single witnesses + systematic clusters."""
    w_by_id = {w.witness_id: w for w in witnesses}
    # Priority quotas per invariant family
    quotas = {
        "INV-FLOW": 6,
        "INV-AE": 5,
        "INV-STAT": 6,
        "INV-BASE": 4,
        "INV-DUP": 4,
        "INV-XREF-PUB": 7,
        "INV-TEMP": 3,
        "INV-SCHEMA": 3,
    }
    # Note: reserve top cluster entries first (up to 6) across sponsor/fingerprint clusters
    selected: list[DocketEntry] = []
    used_ncts: set[str] = set()
    used_clusters: set[str] = set()
    fam_counts: dict[str, int] = defaultdict(int)

    # 1. Top systematic clusters (fingerprint clones + high-count sponsor ETL clusters)
    top_fp = [c for c in clusters if c.group_type == "fingerprint"]
    top_sp = [c for c in clusters if c.group_type == "lead_sponsor" and c.affected_nct_count >= 5]
    for c in (top_fp[:4] + top_sp[:4]):
        rep = w_by_id.get(c.representative_witness_id)
        if not rep or c.cluster_id in used_clusters:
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
            headline=f"[{c.group_type}] {c.group_key[:45]}: {c.affected_nct_count} NCTs fail {c.sub_rule}",
            witness=rep,
            cluster=c,
            red_team_questions=_RED_TEAM_QS.get(c.invariant_id, []),
        ))
        used_clusters.add(c.cluster_id)
        used_ncts.update(c.sample_nct_ids[:10])
        fam_counts[c.invariant_id] += 1

    # 2. Stratified top single witnesses per family
    by_fam: dict[str, list[Witness]] = defaultdict(list)
    for w in witnesses:
        by_fam[w.invariant_id].append(w)
    for fam in by_fam:
        by_fam[fam].sort(key=lambda w: _priority_score(w), reverse=True)

    for fam, quota in quotas.items():
        for w in by_fam.get(fam, []):
            if fam_counts[fam] >= quota or len(selected) >= target_size:
                break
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
                headline=f"{w.nct_id} ({w.sub_rule}): {w.explanation[:110]}",
                witness=w,
                red_team_questions=_RED_TEAM_QS.get(w.invariant_id, []),
            ))
            used_ncts.add(w.nct_id)
            fam_counts[fam] += 1

    # 3. Backfill to target_size with highest overall remaining witnesses
    all_sorted = sorted(witnesses, key=lambda w: _priority_score(w), reverse=True)
    for w in all_sorted:
        if len(selected) >= target_size:
            break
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
            headline=f"{w.nct_id} ({w.sub_rule}): {w.explanation[:110]}",
            witness=w,
            red_team_questions=_RED_TEAM_QS.get(w.invariant_id, []),
        ))
        used_ncts.add(w.nct_id)

    selected.sort(key=lambda d: d.priority_score, reverse=True)
    for i, entry in enumerate(selected, 1):
        entry.docket_id = f"DK-{i:02d}"
    return selected


def write_docket_outputs(
    docket: list[DocketEntry],
    prevalence: dict[str, Any],
    manifest: dict[str, Any],
    out_dir: Path,
    swarm_dir: Path,
) -> None:
    """Write data/docket.json, data/docket.md, and swarm/KILL_RUBRIC.md + swarm/SWARM_BRIEF.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    swarm_dir.mkdir(parents=True, exist_ok=True)

    (out_dir / "docket.json").write_text(
        json.dumps([e.model_dump() for e in docket], indent=2),
        encoding="utf-8",
    )

    ts = manifest.get("data_timestamp_pre", "unknown")
    md_lines = [
        "# ct-verify — Wave 1 Investigation Docket",
        "",
        f"- **Snapshot (`dataTimestamp`)**: `{ts}` (consistent={manifest.get('snapshot_consistent')})",
        f"- **Pass A (Protocol-level)**: {prevalence.get('total_proto_studies', 0):,} studies",
        f"- **Pass B (Full `resultsSection`)**: {prevalence.get('total_results_studies', 0):,} studies",
        f"- **Total Witnesses Emitted**: {prevalence.get('total_witnesses', 0):,}",
        "",
        "## Corpus-Wide Prevalence Summary",
        "",
        "| Invariant | Sub-Rule | Witnesses | Unique NCTs | Denominator | Rate |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in prevalence.get("by_sub_rule", []):
        rate_s = f"{row['rate']*100:.3f}%" if row.get("rate") is not None else "n/a"
        md_lines.append(
            f"| `{row['invariant_id']}` | `{row['sub_rule']}` | {row['witness_count']:,} | "
            f"{row['unique_ncts']:,} | {row['denominator']:,} | {rate_s} |"
        )

    md_lines.extend([
        "",
        f"## Ranked Investigation Docket ({len(docket)} Entries)",
        "",
        "| ID | Score | Type | Invariant | Sub-Rule | NCT(s) | PMIDs | Summary |",
        "| --- | ---: | --- | --- | --- | --- | --- | --- |",
    ])
    for e in docket:
        ncts = ", ".join(e.nct_ids[:3]) + (f" (+{len(e.nct_ids)-3})" if len(e.nct_ids) > 3 else "")
        pmids = ", ".join(e.linked_pmids[:2]) if e.linked_pmids else "—"
        summary = e.headline.replace("|", "/")
        md_lines.append(
            f"| `{e.docket_id}` | {e.priority_score:.1f} | {e.entry_type} | `{e.invariant_id}` | "
            f"`{e.sub_rule}` | {ncts} | {pmids} | {summary} |"
        )

    (out_dir / "docket.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    rubric = """# Wave 2 Kill Rubric — ct-verify Forensic Swarm

Every docket entry (`DK-01` .. `DK-XX`) MUST be independently verified by BOTH a **Forensic Investigator** and an **Adversarial Red-Team Skeptic** before receiving a final grade.

## Allowed Final Verdicts
1. `CONFIRMED_CORRUPTION` — Database/ETL/pipeline bug, clone, or impossible record verified via live `clinicaltrials.gov/api/v2/studies/{nctId}` replay (and Z3 `.smt2` replay where present).
2. `LITERATURE_CONTAMINATION` — Confirmed corrupted/contradictory NCT value cited downstream in ≥1 peer-reviewed paper, systematic review, meta-analysis, FDA document, or arXiv preprint / ML benchmark!
3. `CONFIRMED_CONTRADICTION` — Verified irreconcilable contradiction between ClinicalTrials.gov and linked PubMed/PMC `RESULT` publication (checked against full abstract and OA full text when available).
4. `DOWNGRADED_PROTOCOL_EXPLAINED` — Technically violated automated invariant, but explained by crossover/rollover, mITT vs ITT, non-TEAE deaths, multiplicity adjustment, interim cut, or explanatory comment.
5. `KNOWN_ERRATA` — Already explicitly acknowledged in erratum, correction notice, NLM note, or prior published audit.
6. `KILLED_ARTIFACT` — Caused by a bug or blind spot in our Wave 1 parser, rounding logic, or schema assumption. (MUST record exact regression test to add to `tests/`!)

## Evidence Requirements
- Exact live API URL / JSON path / verbatim value.
- Exact PMID / arXiv ID / DOI / URL for every literature claim (never cite unverified IDs).
- Output JSON saved to `swarm/verdicts/<docket_id>.json` containing `docket_id`, `verdict`, `confidence`, `evidence`, `red_team_attempt`, `contamination_hits`, `sources`.
"""
    (swarm_dir / "KILL_RUBRIC.md").write_text(rubric, encoding="utf-8")

    # Split docket into batches for swarm workers
    brief = f"""# Wave 2 Swarm Brief — ct-verify Adversarial Forensics

You are running Wave 2 of **ct-verify** (`/home/antigravity/ct-verify`), snapshot `dataTimestamp={ts}`.
Read `data/docket.md`, `data/docket.json`, and `swarm/KILL_RUBRIC.md` first.

## Team Roles (Recommended 12–16 workers)
- **Investigators (`inv-1` .. `inv-6`)**: Each claims a slice of 4–6 docket entries from `data/docket.json`. Use the official skill wrappers (`clinical_trials_api.py`, `pubmed_api.py`, `europepmc_api.py`, `search_arxiv.py`) + `scripts/verify_witness.py` to pull full live JSON (including `DescriptionModule` & comments omitted in Wave 1!), linked abstracts, and OA full texts. Write raw investigation notes to the board.
- **Adversarial Red-Team Skeptics (`red-1` .. `red-4`)**: Try ruthlessly to **destroy** every investigator finding (look for crossover/sequential arms, ITT vs mITT vs PP, multiplicity adjustments, rounding, unit mismatches, exposure-time denominators, NLM display conventions, or Wave 1 parser bugs!). Post any newly discovered schema quirk to the shared board immediately so other workers check it too!
- **Literature Contamination Auditors (`lit-1` .. `lit-2`)**: For every surviving `CONFIRMED_CORRUPTION`, `CONFIRMED_CONTRADICTION`, or clone cluster, search **arXiv, PubMed, Europe PMC, and the web** for the NCT ID(s) and PMID(s) to find: (a) prior errata/audits (novelty check), and (b) downstream meta-analyses, clinical guidelines, or ML benchmark papers (e.g. trial-matching / CliniFact datasets) that ingested the corrupted record!
- **Synthesizer (`synth-1`)**: After all verdicts land in `swarm/verdicts/*.json`, cross-check completeness, re-verify any Z3 `.smt2` files, update `REPORT.md`, and flag any `KILLED_ARTIFACT` cases for `tests/` regression fixes.

## Hard Rules
- Never fabricate PMIDs, arXiv IDs, or quotes.
- Never overwrite raw `data/raw/` files; write temp files into unique `tmp_<worker>/` subdirectories.
- Every verdict MUST include exact verbatim values, URLs, and a documented red-team falsification attempt.
"""
    (swarm_dir / "SWARM_BRIEF.md").write_text(brief, encoding="utf-8")
