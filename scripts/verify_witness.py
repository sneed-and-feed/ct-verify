#!/usr/bin/env python3
"""Standalone proof-carrying witness replayer.

Re-verifies docketed witnesses live against ClinicalTrials.gov API v2 (via the
official rate-limited clinical_trials_api.py wrapper) and replays Z3 SMT-LIB2 proofs.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import z3

from ct_verify.config import CT_SCRIPT, ROOT_DIR


def verify_smt_file(smt_path: Path) -> tuple[str, list[str]]:
    solver = z3.Solver()
    solver.set("unsat_core", True)
    solver.from_file(str(smt_path))
    status = str(solver.check())
    core = [str(c) for c in solver.unsat_core()] if status == "unsat" else []
    return status, core


def fetch_live_study(nct_id: str) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
        out_path = Path(tf.name)
    try:
        cmd = [
            "uv", "run", str(CT_SCRIPT),
            "get-study", nct_id,
            "--fields", "HasResults,NCTId,IdentificationModule,StatusModule,DesignModule,EligibilityModule,ReferencesModule,ResultsSection",
            "--output", str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"Failed fetching {nct_id}: {res.stderr[:300]}")
        return json.loads(out_path.read_text(encoding="utf-8"))
    finally:
        out_path.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay ct-verify witnesses and SMT-LIB2 proofs")
    parser.add_argument("--docket", type=Path, default=ROOT_DIR / "data/docket.json")
    parser.add_argument("--live", action="store_true", help="Also fetch each NCT ID live from ClinicalTrials.gov API v2")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--all-smt",
        action="store_true",
        help="Replay every standalone witnesses/*.smt2 file and require all to be unsat",
    )
    args = parser.parse_args()

    if args.all_smt:
        smt_files = sorted((ROOT_DIR / "witnesses").glob("*.smt2"))
        if not smt_files:
            raise SystemExit("No .smt2 files found in witnesses/")
        ok_all = 0
        bad_all: list[tuple[str, str]] = []
        for smt_path in smt_files:
            st, _core = verify_smt_file(smt_path)
            if st == "unsat":
                ok_all += 1
            else:
                bad_all.append((smt_path.name, st))
        print(f"All-SMT verification: {ok_all}/{len(smt_files)} unsat, unexpected={len(bad_all)}")
        for name, st in bad_all[:10]:
            print(f"  UNEXPECTED: {name} -> {st}")
        if bad_all:
            raise SystemExit(1)
        return

    entries = json.loads(args.docket.read_text(encoding="utf-8"))[: args.limit]
    ok_smt = 0
    bad_smt = 0
    live_checked = 0
    for e in entries:
        w = e["witness"]
        smt_ref = w.get("smtlib2_ref")
        smt_info = "n/a"
        if smt_ref:
            smt_path = ROOT_DIR / smt_ref
            if smt_path.exists():
                st, core = verify_smt_file(smt_path)
                smt_info = f"{st} (core={len(core)})"
                if st == "unsat":
                    ok_smt += 1
                else:
                    bad_smt += 1
            else:
                smt_info = "MISSING"
        live_info = ""
        if args.live:
            study = fetch_live_study(w["nct_id"])
            got_id = study.get("protocolSection", {}).get("identificationModule", {}).get("nctId")
            has_res = study.get("hasResults")
            live_info = f" | live={got_id} hasResults={has_res}"
            live_checked += 1
        print(f"{e['docket_id']} {w['invariant_id']}:{w['sub_rule']} {w['nct_id']} | smt={smt_info}{live_info}")

    print(f"\nSummary: smt_unsat_verified={ok_smt}, smt_unexpected={bad_smt}, live_checked={live_checked}")
    if bad_smt > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
