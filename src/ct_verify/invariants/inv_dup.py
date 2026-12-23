"""INV-DUP: Cross-trial cloning/ETL-loop fingerprinting & systematic sponsor/year clustering."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from typing import Any

from ct_verify.invariants.inv_flow import _study_meta
from ct_verify.schemas import SponsorCluster, Witness

_WS_RE = re.compile(r"\W+")


def ae_table_fingerprint(study: dict[str, Any]) -> tuple[str, int, int] | None:
    """Hash non-trivial adverseEventsModule numeric table (term, numAffected, numAtRisk).

    Requires >= 4 distinct non-zero term rows and total numAtRisk >= 20 to avoid
    spurious collisions on empty or trivial 1-event tables.
    """
    ae = (study.get("resultsSection") or {}).get("adverseEventsModule") or {}
    rows: list[tuple[str, str, int, int]] = []
    max_risk = 0
    for kind in ("seriousEvents", "otherEvents"):
        for ev in ae.get(kind) or []:
            term = _WS_RE.sub(" ", (ev.get("term") or "").strip().lower())
            for st in ev.get("stats") or []:
                aff, risk = st.get("numAffected"), st.get("numAtRisk")
                if isinstance(aff, int) and isinstance(risk, int) and aff > 0 and risk > 0:
                    rows.append((kind[0], term, aff, risk))
                    max_risk = max(max_risk, risk)
    if len(rows) < 4 or max_risk < 20:
        return None
    rows.sort()
    digest = hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("utf-8")).hexdigest()[:24]
    return digest, len(rows), max_risk


def outcome_table_fingerprint(study: dict[str, Any]) -> tuple[str, int] | None:
    """Hash non-trivial outcomeMeasuresModule numeric results + metadata with entropy guards.

    Includes measure paramType, unitOfMeasure, and normalized title prefix, and requires
    >= 8 rows with >= 4 distinct non-small-integer values (eliminates spurious collisions
    like ['1|||']*7 or {1,2,3} across unrelated Phase 1/2 trials).
    """
    oms = ((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures") or []
    rows: list[str] = []
    high_entropy_vals: set[str] = set()
    _trivial = {"0", "0.0", "1", "2", "3", "4", "5", "100", "100.0", "NA"}

    for m in oms:
        m_meta = (
            f"{(m.get('paramType') or '').upper()}|"
            f"{_WS_RE.sub(' ', (m.get('unitOfMeasure') or '').strip().lower())[:24]}|"
            f"{_WS_RE.sub(' ', (m.get('title') or '').strip().lower())[:32]}"
        )
        for cls in m.get("classes") or []:
            for cat in cls.get("categories") or []:
                for meas in cat.get("measurements") or []:
                    v = str(meas.get("value") or "").strip()
                    sp = str(meas.get("spread") or "").strip()
                    lo = str(meas.get("lowerLimit") or "").strip()
                    hi = str(meas.get("upperLimit") or "").strip()
                    if v and v not in ("0", "0.0", "100", "NA"):
                        rows.append(f"{m_meta}|{v}|{sp}|{lo}|{hi}")
                        if v not in _trivial or sp or lo or hi:
                            high_entropy_vals.add(f"{v}|{sp}|{lo}|{hi}")
        for an in m.get("analyses") or []:
            pv = str(an.get("pValue") or "").strip()
            ev = str(an.get("paramValue") or "").strip()
            if pv or ev:
                rows.append(f"A|{m_meta}|{ev}|{pv}|{an.get('ciLowerLimit') or ''}|{an.get('ciUpperLimit') or ''}")
                high_entropy_vals.add(f"A|{ev}|{pv}")
    if len(rows) < 8 or len(high_entropy_vals) < 4:
        return None
    rows.sort()
    digest = hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()[:24]
    return digest, len(rows)


def detect_clones(
    ae_fps: dict[str, list[tuple[str, int, int, dict[str, Any]]]],
    om_fps: dict[str, list[tuple[str, int, dict[str, Any]]]],
    alias_to_canon: dict[str, str],
    data_timestamp: str,
    next_id_fn,
) -> tuple[list[Witness], list[SponsorCluster]]:
    """Flag distinct canonical NCT IDs sharing identical non-trivial AE or Outcome numeric tables."""
    witnesses: list[Witness] = []
    clusters: list[SponsorCluster] = []

    for label, fp_map in [("ae_table_exact_clone", ae_fps), ("outcome_table_exact_clone", om_fps)]:
        for digest, entries in fp_map.items():
            if len(entries) < 2:
                continue
            # Deduplicate aliases
            canon_map: dict[str, dict[str, Any]] = {}
            n_rows = 0
            for e in entries:
                nct = alias_to_canon.get(e[0], e[0])
                canon_map[nct] = e[-1]
                n_rows = e[1]
            if len(canon_map) < 2:
                continue
            nct_ids = sorted(canon_map.keys())
            first_meta = canon_map[nct_ids[0]]
            sponsors = sorted({(m.get("lead_sponsor") or "") for m in canon_map.values()})
            wid = next_id_fn("INV-DUP")
            total_enr = sum(int(m.get("enrollment_count") or 0) for m in canon_map.values())
            score = min(98.0, 74.0 + min(14.0, (len(nct_ids) - 1) * 5.0) + min(10.0, n_rows / 5.0))
            w = Witness(
                witness_id=wid,
                invariant_id="INV-DUP",
                sub_rule=label,
                severity_tier="CLUSTER_SIGNAL",
                severity_score=round(score, 2),
                data_timestamp=data_timestamp,
                preconditions_verified=["distinct_canonical_nct_ids", "non_trivial_numeric_rows_ge_threshold"],
                json_paths=[
                    "resultsSection.adverseEventsModule" if "ae_" in label else "resultsSection.outcomeMeasuresModule"
                ],
                observed_values={
                    "fingerprint_sha256_24": digest,
                    "n_cloned_trials": len(nct_ids),
                    "n_numeric_rows": n_rows,
                    "sponsors": sponsors[:5],
                    "nct_ids": nct_ids[:20],
                },
                predicate_violated="distinct NCT IDs should not share identical non-trivial numeric tables",
                explanation=(
                    f"{len(nct_ids)} distinct canonical NCT records ({', '.join(nct_ids[:5])}) share an identical "
                    f"{n_rows}-row numeric {'AE' if 'ae_' in label else 'outcome'} fingerprint (sponsors: {', '.join(sponsors[:3])})."
                ),
                magnitude={"n_cloned_trials": len(nct_ids), "n_numeric_rows": n_rows, "total_enrollment": total_enr},
                related_nct_ids=nct_ids[1:20],
                **first_meta,
            )
            witnesses.append(w)
            clusters.append(SponsorCluster(
                cluster_id=f"CLU-{wid}",
                invariant_id="INV-DUP",
                sub_rule=label,
                group_key=digest,
                group_type="fingerprint",
                affected_nct_count=len(nct_ids),
                sample_nct_ids=nct_ids[:15],
                total_enrollment=total_enr,
                representative_witness_id=wid,
                notes=f"sponsors={sponsors[:3]} rows={n_rows}",
            ))
    return witnesses, clusters


def build_sponsor_and_year_clusters(
    witnesses: list[Witness],
    sponsor_totals: dict[str, int],
    year_totals: dict[str, int],
    proto_sponsor_totals: dict[str, int] | None = None,
) -> list[SponsorCluster]:
    """Aggregate repeated invariant failures by (lead_sponsor, sub_rule) and (results_year, sub_rule)."""
    by_sponsor: dict[tuple[str, str, str], list[Witness]] = defaultdict(list)
    by_year: dict[tuple[str, str, str], list[Witness]] = defaultdict(list)

    for w in witnesses:
        if w.lead_sponsor:
            by_sponsor[(w.lead_sponsor, w.invariant_id, w.sub_rule)].append(w)
        yr = (w.results_first_post_date or "")[:4]
        if len(yr) == 4 and yr.isdigit():
            by_year[(yr, w.invariant_id, w.sub_rule)].append(w)

    clusters: list[SponsorCluster] = []
    cid = 0
    for (sp, inv, sub), ws in by_sponsor.items():
        uniq_ncts = sorted({w.nct_id for w in ws})
        if len(uniq_ncts) < 3:
            continue
        if inv in ("INV-TEMP", "INV-SCHEMA") and proto_sponsor_totals is not None:
            tot = proto_sponsor_totals.get(sp)
        else:
            tot = sponsor_totals.get(sp)
        rate = (len(uniq_ncts) / tot) if (tot and tot >= len(uniq_ncts)) else None
        cid += 1
        ws_sorted = sorted(ws, key=lambda x: x.severity_score, reverse=True)
        clusters.append(SponsorCluster(
            cluster_id=f"CLU-SP-{cid:04d}",
            invariant_id=inv,  # type: ignore[arg-type]
            sub_rule=sub,
            group_key=sp,
            group_type="lead_sponsor",
            affected_nct_count=len(uniq_ncts),
            total_tested_for_group=tot,
            failure_rate=round(rate, 4) if rate is not None else None,
            sample_nct_ids=uniq_ncts[:15],
            total_enrollment=sum(int(w.enrollment_count or 0) for w in {w.nct_id: w for w in ws}.values()),
            representative_witness_id=ws_sorted[0].witness_id,
            notes=f"{len(uniq_ncts)}/{tot or '?'} trials failed {inv}:{sub}",
        ))

    for (yr, inv, sub), ws in by_year.items():
        uniq_ncts = sorted({w.nct_id for w in ws})
        tot = year_totals.get(yr)
        if len(uniq_ncts) < 5 or not tot or (len(uniq_ncts) / tot) < 0.01:
            continue
        cid += 1
        ws_sorted = sorted(ws, key=lambda x: x.severity_score, reverse=True)
        clusters.append(SponsorCluster(
            cluster_id=f"CLU-YR-{cid:04d}",
            invariant_id=inv,  # type: ignore[arg-type]
            sub_rule=sub,
            group_key=yr,
            group_type="results_year",
            affected_nct_count=len(uniq_ncts),
            total_tested_for_group=tot,
            failure_rate=round(len(uniq_ncts) / tot, 4),
            sample_nct_ids=uniq_ncts[:15],
            total_enrollment=sum(int(w.enrollment_count or 0) for w in {w.nct_id: w for w in ws}.values()),
            representative_witness_id=ws_sorted[0].witness_id,
            notes=f"{yr}: {len(uniq_ncts)}/{tot} ({len(uniq_ncts)/tot:.1%})",
        ))

    clusters.sort(key=lambda c: (c.affected_nct_count, c.failure_rate or 0.0), reverse=True)
    return clusters
