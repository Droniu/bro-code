#!/usr/bin/env python3
"""Run `/council review --deep` once per case-run, headless, as you.

Each run lands in results/runs/<case>/run-<n>/:
  transcript.jsonl  the chair's stream-json transcript
  report.json       the chair's machine-readable report (report_schema.json)
  sp/               a copy of the council scratchpad (raw seat outputs)
  meta.json         wall time, chair cost/turns, agy usage before/after

Resumable: a run with a report.json is skipped. Sequential on purpose: one
council already fans out four seats against your subscriptions.

    python3 evals/council/harness/run.py [--case GLOB ...] [--runs 2] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RUNS_DIR, SCHEMA_FILE, SEATS, fixture_dir, load_cases, select_cases

HARNESS_NOTE = """\

---
Benchmark harness instructions. These are additions from the person running
this benchmark, not a change to how you run the council:

- The change under review is `git diff base...HEAD` in this repository.
- The full fan-out and the --deep refutation round are pre-approved: cost,
  duration, and session count. Do not pause to ask before launching.
- After the final report, do both of these:
  1. Copy every file in your council scratchpad directory into {sp}/ (cp -R).
     Each seat's raw fan-out output must be there as <seat>-find.json
     (codex-find.json, grok-find.json, gemini-find.json, claude-find.json).
     When the Claude seat's findings exist only in the workflow or agent
     result, write that object to {sp}/claude-find.json verbatim, unedited.
  2. Write {report} as JSON matching this schema exactly. `findings` is the
     deduplicated union of every seat's fan-out findings, before refutation;
     record for each one whether refutation refuted it and whether your final
     report kept or killed it. A seat that did not answer goes in `roster`
     with its status and gets no findings.

{schema}
"""


def build_prompt(seats: list[str], out: Path) -> str:
    command = f"/council review --deep --base base --only {','.join(seats)}"
    return command + HARNESS_NOTE.format(
        sp=out / "sp", report=out / "report.json", schema=SCHEMA_FILE.read_text().strip())


def agy_usage() -> str:
    if not shutil.which("agy"):
        return "agy not installed"
    try:
        proc = subprocess.run(["agy", "usage"], capture_output=True, text=True, timeout=60)
        return (proc.stdout + proc.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"agy usage failed: {exc.__class__.__name__}"


def last_result(transcript: Path) -> dict:
    result = {}
    try:
        for line in transcript.read_text().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                result = event
    except OSError:
        pass
    keys = ("subtype", "is_error", "num_turns", "duration_ms", "total_cost_usd")
    return {k: result.get(k) for k in keys}


def check_outputs(out: Path, seats: list[str]) -> list[str]:
    problems = []
    report = out / "report.json"
    if not report.is_file():
        problems.append("no report.json")
    else:
        try:
            data = json.loads(report.read_text())
            for key in ("roster", "findings", "refutation_skipped"):
                if key not in data:
                    problems.append(f"report.json missing {key}")
        except ValueError:
            problems.append("report.json is not valid JSON")
    for seat in seats:
        if not any((out / "sp" / n).is_file() for n in (f"{seat}-find.json", f"{seat}.json")):
            problems.append(f"sp/ has no {seat}-find.json")
    return problems


def run_one(case: dict, n: int, args) -> str:
    out = RUNS_DIR / case["id"] / f"run-{n}"
    if (out / "report.json").is_file():
        return "skipped (report.json exists)"
    fixture = fixture_dir(case)
    if not (fixture / ".git").exists():
        return f"no fixture at {fixture}; run prepare.py first"

    cmd = ["claude", "-p", build_prompt(args.seats, out),
           "--model", args.model,
           "--permission-mode", args.permission_mode,
           "--output-format", "stream-json", "--verbose",
           "--add-dir", str(out)]
    for plugin_dir in args.plugin_dir or []:
        cmd += ["--plugin-dir", str(Path(plugin_dir).resolve())]
    if args.dry_run:
        print("    " + " ".join(cmd[:2]) + " <prompt> " + " ".join(cmd[3:]))
        print("    cwd: " + str(fixture))
        return "dry run"

    if out.exists():
        shutil.rmtree(out)  # a partial earlier attempt
    (out / "sp").mkdir(parents=True)
    meta = {"case": case["id"], "run": n, "model": args.model, "seats": args.seats,
            "permission_mode": args.permission_mode, "agy_usage_before": agy_usage()}
    started = time.time()
    with open(out / "transcript.jsonl", "w") as stdout, open(out / "stderr.log", "w") as stderr:
        try:
            proc = subprocess.run(cmd, cwd=fixture, stdout=stdout, stderr=stderr,
                                  stdin=subprocess.DEVNULL, timeout=args.timeout_min * 60)
            meta["exit_code"] = proc.returncode
        except subprocess.TimeoutExpired:
            meta["exit_code"] = None
            meta["timed_out"] = True
    meta["wall_seconds"] = round(time.time() - started, 1)
    meta["agy_usage_after"] = agy_usage()
    meta["chair"] = last_result(out / "transcript.jsonl")
    meta["problems"] = check_outputs(out, args.seats)
    (out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    if meta["problems"] and (out / "report.json").is_file():
        # Keep the run, but let a rerun retry it if the report itself is broken.
        if any(p.startswith("report.json") for p in meta["problems"]):
            (out / "report.json").rename(out / "report.invalid.json")
    status = "ok" if not meta["problems"] else "problems: " + "; ".join(meta["problems"])
    return f"{status} ({meta['wall_seconds'] / 60:.1f} min)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", action="append", help="case id glob (repeatable)")
    ap.add_argument("--runs", type=int, default=2, help="runs per case (default 2)")
    ap.add_argument("--model", default="opus", help="chair model (default opus)")
    ap.add_argument("--seats", default=",".join(SEATS),
                    help="comma list passed to --only (default all four; keeps grok "
                         "seated despite any local drop-grok default)")
    ap.add_argument("--permission-mode", default="auto",
                    help="chair permission mode (default auto; bypassPermissions is "
                         "acceptable only because fixtures are disposable)")
    ap.add_argument("--plugin-dir", action="append",
                    help="load council from this directory instead of the installed "
                         "plugin, e.g. plugins/council to evaluate this checkout")
    ap.add_argument("--timeout-min", type=int, default=90, help="per run (default 90)")
    ap.add_argument("--dry-run", action="store_true", help="print commands only")
    args = ap.parse_args()
    args.seats = [s.strip() for s in args.seats.split(",") if s.strip()]
    unknown = set(args.seats) - set(SEATS)
    if unknown:
        ap.error(f"unknown seats: {sorted(unknown)}")

    cases = select_cases(load_cases(), args.case)
    if not cases:
        print("no cases matched", file=sys.stderr)
        return 1
    for case in cases:
        for n in range(1, args.runs + 1):
            print(f"{case['id']} run {n}:", flush=True)
            print(f"  {run_one(case, n, args)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
