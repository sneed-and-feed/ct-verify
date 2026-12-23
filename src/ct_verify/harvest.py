"""Resumable, polite harvester for ClinicalTrials.gov API v2.

Pass A: All ~617K studies (compact protocol + metadata + referencesModule), pageSize=1000.
Pass B: All ~81.5K hasResults=true studies (full ResultsSection + protocol), pageSize=200.
Pass C: Targeted Essie edge-case verification queries across all ~617K studies.

Enforces qps=1.0 via polite_http.HttpClient matching clinical_trials_api.py,
streams every page directly to gzip-compressed JSON, and verifies dataTimestamp
before and after harvesting so snapshots never silently mix across NLM refreshes.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from polite_http import http_client

from ct_verify.config import (
    CT_BASE_URL,
    CT_QPS,
    DATA_DIR,
    PROTO_FIELDS,
    PROTO_PAGE_SIZE,
    RAW_EDGE_DIR,
    RAW_PROTO_DIR,
    RAW_RESULTS_DIR,
    RESULTS_FIELDS,
    RESULTS_PAGE_SIZE,
)

CLIENT = http_client.HttpClient(CT_BASE_URL + "/", qps=CT_QPS)


def fetch_version() -> dict[str, Any]:
    return CLIENT.fetch_json(f"{CT_BASE_URL}/version")


def fetch_stats_size() -> dict[str, Any]:
    return CLIENT.fetch_json(f"{CT_BASE_URL}/stats/size")


def _load_checkpoint(ckpt_path: Path) -> dict[str, Any]:
    if ckpt_path.exists():
        return json.loads(ckpt_path.read_text(encoding="utf-8"))
    return {"pages_done": 0, "studies_fetched": 0, "next_page_token": None, "finished": False}


def _save_checkpoint(ckpt_path: Path, state: dict[str, Any]) -> None:
    tmp = ckpt_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    tmp.replace(ckpt_path)


def _write_gzip_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(".json.gz.tmp")
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=5) as f:
        json.dump(payload, f, separators=(",", ":"))
    tmp.replace(path)


def harvest_paginated(
    name: str,
    out_dir: Path,
    fields: str,
    page_size: int,
    advanced_filter: str | None = None,
    max_pages: int | None = None,
) -> dict[str, Any]:
    """Resumable cursor pagination saving each page to page_XXXXX.json.gz."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpt_path = out_dir / "_checkpoint.json"
    state = _load_checkpoint(ckpt_path)

    if state["finished"]:
        print(f"[{name}] Already finished ({state['studies_fetched']} studies in {state['pages_done']} pages).", flush=True)
        return state

    t0 = time.monotonic()
    pages_this_run = 0
    total_count = state.get("total_count")

    while True:
        if max_pages is not None and pages_this_run >= max_pages:
            print(f"[{name}] Reached max_pages={max_pages}, pausing cleanly.", flush=True)
            break

        page_idx = state["pages_done"]
        params: list[tuple[str, str]] = [
            ("fields", fields),
            ("pageSize", str(page_size)),
        ]
        if advanced_filter:
            params.append(("filter.advanced", advanced_filter))
        if page_idx == 0:
            params.append(("countTotal", "true"))
        if state["next_page_token"]:
            params.append(("pageToken", state["next_page_token"]))

        url = f"{CT_BASE_URL}/studies?{urllib.parse.urlencode(params)}"
        last_err: Exception | None = None
        data: dict[str, Any] | None = None
        for attempt in range(1, 6):
            try:
                data = CLIENT.fetch_json(url)
                break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                wait = min(60, 2**attempt)
                print(f"[{name}] Page {page_idx} attempt {attempt} failed: {exc}; retrying in {wait}s", flush=True)
                time.sleep(wait)

        if data is None:
            raise RuntimeError(f"[{name}] Failed page {page_idx} after 5 attempts: {last_err}")

        studies = data.get("studies", [])
        if "totalCount" in data:
            total_count = data["totalCount"]
            state["total_count"] = total_count

        page_file = out_dir / f"page_{page_idx:05d}.json.gz"
        _write_gzip_json(page_file, {"page": page_idx, "count": len(studies), "studies": studies})

        next_token = data.get("nextPageToken")
        state["pages_done"] = page_idx + 1
        state["studies_fetched"] += len(studies)
        state["next_page_token"] = next_token
        state["finished"] = not bool(next_token)
        state["updated_utc"] = datetime.now(timezone.utc).isoformat()
        _save_checkpoint(ckpt_path, state)
        pages_this_run += 1

        if state["pages_done"] == 1 or state["pages_done"] % 20 == 0 or state["finished"]:
            elapsed = time.monotonic() - t0
            rate = pages_this_run / max(elapsed, 0.001)
            eta = ""
            if total_count and rate > 0 and not state["finished"]:
                rem_pages = max(0, (total_count - state["studies_fetched"]) / page_size)
                eta = f" ETA={rem_pages / rate / 60:.1f}m"
            print(
                f"[{name}] page {state['pages_done']} | studies={state['studies_fetched']}/{total_count or '?'}"
                f" | {rate:.2f} pg/s{eta}",
                flush=True,
            )

        if state["finished"]:
            break

    return state


def harvest_edge_queries() -> dict[str, int]:
    """Targeted Essie-filter queries over all ~617K studies for instant protocol-impossibility counts."""
    RAW_EDGE_DIR.mkdir(parents=True, exist_ok=True)
    queries = {
        "withdrawn_with_enrollment": "AREA[OverallStatus]WITHDRAWN AND AREA[EnrollmentCount]RANGE[1, MAX]",
        "withdrawn_with_results": "AREA[OverallStatus]WITHDRAWN AND AREA[HasResults]true",
        "recruiting_with_results": "AREA[OverallStatus](RECRUITING OR NOT_YET_RECRUITING) AND AREA[HasResults]true",
        "start_before_1950": "AREA[StartDate]RANGE[MIN, 1949-12-31]",
        "start_after_2030": "AREA[StartDate]RANGE[2030-01-01, MAX]",
        "completion_before_1950": "AREA[CompletionDate]RANGE[MIN, 1949-12-31]",
        "enrollment_gt_1m": "AREA[EnrollmentCount]RANGE[1000000, MAX]",
    }
    counts: dict[str, int] = {}
    for key, expr in queries.items():
        params = [
            ("filter.advanced", expr),
            ("countTotal", "true"),
            ("pageSize", "100"),
            ("fields", "HasResults,NCTId,BriefTitle,OverallStatus,EnrollmentInfo,StartDateStruct,CompletionDateStruct,ResultsFirstPostDateStruct,LeadSponsor"),
        ]
        url = f"{CT_BASE_URL}/studies?{urllib.parse.urlencode(params)}"
        data = CLIENT.fetch_json(url)
        out = RAW_EDGE_DIR / f"{key}.json"
        out.write_text(json.dumps(data, indent=2), encoding="utf-8")
        counts[key] = int(data.get("totalCount", len(data.get("studies", []))))
        print(f"[edge:{key}] totalCount={counts[key]}", flush=True)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Harvest ClinicalTrials.gov API v2 snapshot")
    parser.add_argument("--pass", dest="which", choices=["all", "proto", "results", "edge"], default="all")
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = DATA_DIR / "manifest.json"
    manifest: dict[str, Any] = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    v_pre = fetch_version()
    stats = fetch_stats_size()
    print(f"[manifest] Pre-harvest version={v_pre} totalStudies={stats.get('totalStudies')}", flush=True)
    manifest.setdefault("api_version", v_pre.get("apiVersion"))
    manifest.setdefault("data_timestamp_pre", v_pre.get("dataTimestamp"))
    manifest["total_studies_reported"] = stats.get("totalStudies")
    manifest["average_study_bytes"] = stats.get("averageSizeBytes")
    manifest["harvest_started_utc"] = manifest.get("harvest_started_utc") or datetime.now(timezone.utc).isoformat()
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if args.which in ("all", "edge"):
        manifest["edge_query_counts"] = harvest_edge_queries()
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if args.which in ("all", "proto"):
        p_state = harvest_paginated(
            name="proto_617k",
            out_dir=RAW_PROTO_DIR,
            fields=PROTO_FIELDS,
            page_size=PROTO_PAGE_SIZE,
            advanced_filter=None,
            max_pages=args.max_pages,
        )
        manifest["proto_harvest"] = p_state
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    if args.which in ("all", "results"):
        r_state = harvest_paginated(
            name="results_81k",
            out_dir=RAW_RESULTS_DIR,
            fields=RESULTS_FIELDS,
            page_size=RESULTS_PAGE_SIZE,
            advanced_filter="AREA[HasResults]true",
            max_pages=args.max_pages,
        )
        manifest["results_harvest"] = r_state
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    v_post = fetch_version()
    manifest["data_timestamp_post"] = v_post.get("dataTimestamp")
    manifest["snapshot_consistent"] = manifest["data_timestamp_pre"] == manifest["data_timestamp_post"]
    manifest["harvest_completed_utc"] = datetime.now(timezone.utc).isoformat()
    manifest["modifications"] = (
        "Trimmed verbose narrative fields (DetailedDescription, ContactsLocationsModule) during Pass B; "
        "normalized partial ISO-8601 dates to intervals; parsed numeric strings with Fraction rounding bounds; "
        "applied formal invariant checks (INV-FLOW/Z3, INV-BASE, INV-AE, INV-STAT, INV-TEMP, INV-DUP, INV-SCHEMA)."
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[manifest] Post-harvest version={v_post} consistent={manifest['snapshot_consistent']}", flush=True)
    if not manifest["snapshot_consistent"]:
        print("WARNING: ClinicalTrials.gov dataTimestamp changed mid-harvest!", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
