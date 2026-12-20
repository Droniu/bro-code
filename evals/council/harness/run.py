#!/usr/bin/env python3
"""Run `/council review --deep` once per case-run, headless, as you.

Each run reviews a fresh copy of the case's fixture template in a new temp
dir, named after the upstream project, so nothing the models can see names the
case, the benchmark, the clone cache, or the answer key. The chair writes its
report into a second temp dir. Afterwards the run is copied to
results/runs/<case>/run-<n>/:
  transcript.jsonl  the chair's stream-json transcript
  report.json       the chair's machine-readable report (report_schema.json)
  sp/               a copy of the council scratchpad (raw seat outputs)
  meta.json         written last: config, wall time, chair cost, leak scan,
                    problems, and `complete`

A run counts as done only when meta.json says complete and its config matches
the current one. Sequential on purpose: one council already fans out four
seats against your subscriptions.

    python3 evals/council/harness/run.py [--case GLOB ...] [--runs 2] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (RESULTS_DIR, RUNS_DIR, SCHEMA_FILE, SEATS, extract_seat, fixture_dir,  # noqa: E402
                    leak_markers, load_cases, load_report, repo_name, scan_for_leaks,
                    seat_file, select_cases)
from prepare import is_current  # noqa: E402

TOKEN_VAR = "BRO_EVALS_RUN_TOKEN"

NOTE = """\

---
Record-keeping instructions from the user. They are additions, not a change
to how you run the council:

- The change under review is `git diff base...HEAD` in this repository.
- The full fan-out and the --deep refutation round are pre-approved: cost,
  duration, and session count. Do not pause to ask before launching.
- After the final report, do both of these:
  1. Copy your whole council scratchpad directory, subdirectories included,
     into {sp}/ (cp -R "<scratchpad>/." {sp}/). Every seat's fan-out output
     must be there under the names the council skill gives it (for example
     codex-find.json, grok-findings.json, gemini-find.json,
     claude-out/claude-find.json, claude-findings.json), unedited. When the
     Claude seat's findings exist only in the subagent's result, write that
     validated object to {sp}/claude-findings.json verbatim.
  2. Write {report} as JSON matching this schema exactly. `findings` is the
     deduplicated union of every seat's fan-out findings, before refutation;
     record for each one whether refutation refuted it and whether your final
     report kept or killed it. A seat that did not answer, or that you judged
     degraded, goes in `roster` with that status.

{schema}
"""


def build_prompt(seats: list[str], out: Path) -> str:
    command = f"/council review --deep --base base --only {','.join(seats)}"
    return command + NOTE.format(sp=out / "sp", report=out / "report.json",
                                 schema=SCHEMA_FILE.read_text().strip())


def council_plugin(plugin_dirs: list[str] | None) -> tuple[str, Path | None]:
    """Version and root of the council plugin claude -p will load: a
    --plugin-dir checkout first, else the installed plugin's record."""
    for d in plugin_dirs or []:
        try:
            meta = json.loads((Path(d) / ".claude-plugin" / "plugin.json").read_text())
        except (OSError, ValueError):
            continue
        if meta.get("name") == "council":
            return str(meta.get("version", "unknown")), Path(d)
    try:
        installed = json.loads((Path.home() / ".claude" / "plugins" / "installed_plugins.json").read_text())
        for key, entries in installed.get("plugins", {}).items():
            if key.split("@")[0] == "council" and entries:
                root = entries[0].get("installPath")
                return str(entries[0].get("version", "unknown")), Path(root) if root else None
    except (OSError, ValueError, AttributeError):
        pass
    return "unknown", None


def council_version(plugin_dirs: list[str] | None) -> str:
    """Runs of different council versions must not be scored as one config,
    and council releases often."""
    return council_plugin(plugin_dirs)[0]


def seat_models(seats: list[str], plugin_dirs: list[str] | None) -> dict[str, str]:
    """The model each seat will get, from the plugin's own resolver and the
    user's saved defaults. Changing a default (say codex from astra to sol)
    is a different benchmark config, so it goes into config_of. The roster in
    each report.json still records what the chair actually ran."""
    _, root = council_plugin(plugin_dirs)
    resolver = root / "scripts" / "resolve_model.py" if root else None
    if not resolver or not resolver.is_file():
        return {seat: "unknown" for seat in seats}
    cmd = [sys.executable, str(resolver), "--all"]
    with tempfile.TemporaryDirectory() as tmp:
        if "gemini" in seats and shutil.which("agy"):
            catalog = Path(tmp) / "gemini.txt"
            try:
                catalog.write_text(subprocess.run(["agy", "models"], capture_output=True, text=True,
                                                  timeout=120, check=False).stdout)
                cmd += ["--catalog", f"gemini={catalog}"]
            except (OSError, subprocess.TimeoutExpired):
                pass
        # grok's catalog comes from `grok models`, which may be a shell function a
        # subprocess cannot run; without it the grok entry records the resolver's error.
        try:
            out = json.loads(subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                                            check=False).stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return {seat: "unknown" for seat in seats}
    found = out.get("seats", out) if isinstance(out, dict) else {}
    models = {}
    for seat in seats:
        entry = found.get(seat) if isinstance(found, dict) else None
        if isinstance(entry, dict) and entry.get("model"):
            models[seat] = str(entry["model"])
        else:
            models[seat] = "unresolved: " + str((entry or {}).get("error", "no entry"))[:80]
    return models


PAUSE_FILE = RESULTS_DIR / "PAUSE"


def wait_while_paused(pause_file: Path = PAUSE_FILE, poll_s: float = 60.0) -> None:
    """Hold before the next run while the pause file exists (quota_guard.py
    writes it when a subscription runs low). The run in progress is never cut."""
    if not pause_file.exists():
        return
    try:
        reason = pause_file.read_text().strip()
    except OSError:
        reason = ""
    print(f"  paused ({reason or pause_file}); waiting for {pause_file.name} to go", flush=True)
    while pause_file.exists():
        time.sleep(poll_s)
    print("  resumed", flush=True)


def config_of(case: dict, args) -> dict:
    return {"model": args.model, "seats": list(args.seats),
            "council_version": council_version(args.plugin_dir),
            "seat_models": getattr(args, "seat_models", {}),
            "permission_mode": args.permission_mode,
            "plugin_dirs": [str(Path(p).resolve()) for p in args.plugin_dir or []],
            "base": case["base"], "head": case["head"]}


def agy_usage() -> str:
    if not shutil.which("agy"):
        return "agy not installed"
    try:
        proc = subprocess.run(["agy", "usage"], capture_output=True, text=True,
                              timeout=60, check=False)
        return (proc.stdout + proc.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"agy usage failed: {exc.__class__.__name__}"


def run_chair(cmd: list[str], cwd: Path, timeout_s: float, stdout_path: Path,
              stderr_path: Path, poll_s: float = 2.0) -> tuple[int | None, bool]:
    """Run the chair and, whatever happens, kill every process it spawned:
    seat CLIs the chair started must not outlive their run and overlap the
    next one. Descendants are tracked by walking the process table while the
    chair runs, because a seat can leave the chair's process group and is
    reparented once the chair exits (macOS has no session-wide kill)."""
    tracked: dict[int, str] = {}
    # Every descendant inherits this token, so a seat reparented before any
    # poll saw it is still found by its environment.
    token = uuid.uuid4().hex
    # Headless claude -p stops background tasks 10 minutes after the chair's last
    # turn, which killed slow seats (a Gemini fan-out) before the chair could
    # synthesize. --timeout-min bounds the whole run instead.
    env = {**os.environ, TOKEN_VAR: token, "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}
    with open(stdout_path, "w") as out, open(stderr_path, "w") as err:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=out, stderr=err, env=env,
                                stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.time() + timeout_s
        timed_out = False
        code = None
        grace = 2.0
        try:
            while True:
                tracked.update(_descendants(proc.pid))
                try:
                    code = proc.wait(timeout=max(0.0, min(poll_s, deadline - time.time())))
                    break
                except subprocess.TimeoutExpired:
                    if time.time() >= deadline:
                        timed_out = True
                        grace = 15.0
                        tracked.update(_descendants(proc.pid))
                        break
        finally:
            # Also on Ctrl-C or SIGTERM: the chair is in its own session, so the
            # terminal's signal never reaches it or the seats.
            _kill_tracked(proc, tracked, token, grace=grace)
    return (None if timed_out else code), timed_out


def _process_table() -> dict[int, tuple[int, str]]:
    """pid -> (ppid, start time). The start time guards against pid reuse."""
    proc = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,lstart="], capture_output=True,
                          text=True, check=False)
    table = {}
    for line in proc.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            table[int(parts[0])] = (int(parts[1]), parts[2].strip())
    return table


def _descendants(root: int) -> dict[int, str]:
    table = _process_table()
    children: dict[int, list[int]] = {}
    for pid, (ppid, _) in table.items():
        children.setdefault(ppid, []).append(pid)
    found, stack = {}, list(children.get(root, []))
    while stack:
        pid = stack.pop()
        if pid not in found:
            found[pid] = table[pid][1]
            stack.extend(children.get(pid, []))
    return found


def _token_pids(token: str) -> list[int]:
    """Processes whose environment carries this run's token. On macOS, ps cannot
    read the environment of Apple platform binaries (/bin/sleep and the like);
    seat CLIs are third-party binaries or node, which it can read."""
    needle = f"{TOKEN_VAR}={token}"
    me = os.getpid()
    pids = []
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                if needle.encode() in (entry / "environ").read_bytes():
                    pids.append(int(entry.name))
            except OSError:
                continue
    else:
        out = subprocess.run(["ps", "-A", "-E", "-ww", "-o", "pid=,command="],
                             capture_output=True, text=True, errors="replace", check=False)
        for line in out.stdout.splitlines():
            parts = line.split(None, 1)
            if len(parts) == 2 and parts[0].isdigit() and needle in parts[1]:
                pids.append(int(parts[0]))
    return [pid for pid in pids if pid != me]


def _kill_tracked(proc: subprocess.Popen, tracked: dict[int, str], token: str,
                  grace: float) -> None:
    def alive() -> list[int]:
        table = _process_table()
        tree = [pid for pid, started in tracked.items()
                if pid in table and table[pid][1] == started]
        return sorted(set(tree) | set(_token_pids(token)))

    def signal_all(sig: int) -> None:
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            pass
        for pid in alive():
            try:
                os.kill(pid, sig)
            except (ProcessLookupError, PermissionError):
                pass

    signal_all(signal.SIGTERM)
    deadline = time.time() + grace
    while time.time() < deadline and (proc.poll() is None or alive()):
        time.sleep(0.25)
    signal_all(signal.SIGKILL)
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def last_result(transcript: Path) -> dict:
    result = {}
    try:
        for line in transcript.read_text(errors="replace").splitlines():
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
    report, problems = load_report(out / "report.json")
    problems = [f"report.json: {p}" for p in problems]
    if report is None:
        return problems
    roster = {r["seat"]: r["status"] for r in report["roster"]}
    for seat in seats:
        if seat not in roster:
            problems.append(f"roster has no entry for {seat}")
        elif roster[seat] == "ok":
            status, _, note = extract_seat(seat, seat_file(out / "sp", seat))
            if status != "ok":
                problems.append(f"{seat} is ok in the roster but its sp/ file is {status}: {note}")
    return problems


def read_meta(path: Path) -> dict:
    try:
        meta = json.loads(path.read_text())
        return meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json_atomic(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2) + "\n")
    tmp.replace(path)


def run_one(case: dict, n: int, args) -> str:
    final = RUNS_DIR / case["id"] / f"run-{n}"
    config = config_of(case, args)
    meta = read_meta(final / "meta.json")
    if meta.get("complete"):
        if meta.get("config") == config:
            return "skipped (complete)"
        if not args.rerun:
            return "skipped: a complete run with a different config exists (--rerun replaces it)"
    if not is_current(case):
        return "no current fixture; run prepare.py first"

    work = Path(tempfile.mkdtemp(prefix="review-"))
    out = Path(tempfile.mkdtemp(prefix="council-out-"))
    repo = work / repo_name(case)
    cmd = ["claude", "-p", build_prompt(args.seats, out),
           "--model", args.model,
           "--permission-mode", args.permission_mode,
           "--output-format", "stream-json", "--verbose",
           "--add-dir", str(out)]
    for plugin_dir in config["plugin_dirs"]:
        cmd += ["--plugin-dir", plugin_dir]
    if args.dry_run:
        print("    " + " ".join(cmd[:2]) + " <prompt> " + " ".join(cmd[3:]))
        print(f"    cwd: {repo} (fresh copy of the fixture template)")
        shutil.rmtree(work)
        shutil.rmtree(out)
        return "dry run"

    try:
        shutil.copytree(fixture_dir(case), repo, symlinks=True)
        (out / "sp").mkdir()
        meta = {"case": case["id"], "run": n, "config": config, "fixture_path": str(repo),
                "agy_usage_before": agy_usage()}
        started = time.time()
        code, timed_out = run_chair(cmd, repo, args.timeout_min * 60,
                                    out / "transcript.jsonl", out / "stderr.log")
        meta.update(exit_code=code, timed_out=timed_out,
                    wall_seconds=round(time.time() - started, 1),
                    agy_usage_after=agy_usage(), chair=last_result(out / "transcript.jsonl"))
        meta["leak_hits"] = scan_for_leaks([out], leak_markers(case))
        meta["problems"] = check_outputs(out, args.seats)
        if timed_out:
            meta["problems"].append("timed out")
        meta["complete"] = not meta["problems"]

        dest = final
        if not meta["complete"] and read_meta(final / "meta.json").get("complete"):
            # A failed --rerun must not destroy the complete run it was replacing.
            dest = final.with_name(final.name + ".failed")
            meta["kept_previous_complete_run"] = str(final)
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(out, dest, symlinks=True)
        write_json_atomic(dest / "meta.json", meta)  # last: it marks the run complete
    finally:
        if not args.keep_workdir:
            shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(out, ignore_errors=True)

    status = "complete" if meta["complete"] else "incomplete: " + "; ".join(meta["problems"])
    if meta.get("kept_previous_complete_run"):
        status += " (previous complete run kept; this attempt saved as run-N.failed)"
    if meta["leak_hits"]:
        status += f" | LEAK SUSPECTED: {', '.join(meta['leak_hits'])}"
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
                    help="chair permission mode (default auto). bypassPermissions lets "
                         "the chair and the unsandboxed Claude seat run any command as "
                         "you while reading third-party code: a fresh temp checkout "
                         "does not contain that")
    ap.add_argument("--plugin-dir", action="append",
                    help="load council from this directory instead of the installed "
                         "plugin, e.g. plugins/council to evaluate this checkout")
    ap.add_argument("--timeout-min", type=int, default=90, help="per run (default 90)")
    ap.add_argument("--rerun", action="store_true",
                    help="replace complete runs whose config differs from this one")
    ap.add_argument("--keep-workdir", action="store_true",
                    help="keep each run's temp checkout for debugging")
    ap.add_argument("--dry-run", action="store_true", help="print commands only")
    args = ap.parse_args()
    args.seats = [s.strip() for s in args.seats.split(",") if s.strip()]
    unknown = set(args.seats) - set(SEATS)
    if unknown:
        ap.error(f"unknown seats: {sorted(unknown)}")
    args.seat_models = seat_models(args.seats, args.plugin_dir)
    print("seat models: " + ", ".join(f"{k} {v}" for k, v in args.seat_models.items()), flush=True)

    cases = select_cases(load_cases(), args.case)
    if not cases:
        print("no cases matched", file=sys.stderr)
        return 1
    # Run 1 of every case before any run 2, so a suite cut short by quota still
    # covers every case once.
    for n in range(1, args.runs + 1):
        for case in cases:
            if not args.dry_run:
                wait_while_paused()
            print(f"{case['id']} run {n}:", flush=True)
            print(f"  {run_one(case, n, args)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
