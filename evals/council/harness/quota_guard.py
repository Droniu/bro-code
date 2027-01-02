#!/usr/bin/env python3
"""Pause the benchmark before a subscription runs dry, resume when it recovers.

Every --interval seconds, reads remaining quota per provider from CodexBar's
CLI (`codexbar usage --json`) and prints one line. When any watched window
falls below --pause-below percent remaining, it writes the pause file; run.py
checks that file between runs, so the run in progress finishes and the next
one waits. Once every window is back at --resume-at or above, it removes the
file and the suite carries on.

The pause file is only ever written or removed by this guard, so deleting it
by hand resumes the suite until the next check.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RESULTS_DIR  # noqa: E402

PAUSE_FILE = RESULTS_DIR / "PAUSE"
# Seat name -> CodexBar provider id. Claude covers the chair and the Claude seat.
PROVIDERS = {"codex": "codex", "gemini": "antigravity", "grok": "grok", "claude": "claude"}


def windows(entry: dict) -> dict[str, float]:
    """Remaining percent per rate window that the benchmark draws on."""
    usage = entry.get("usage") or {}
    labels = entry.get("rateWindowLabels") or {}
    out: dict[str, float] = {}
    if entry.get("provider") == "antigravity":
        # Its primary/secondary split Gemini from the Claude/GPT models agy also
        # serves; the seat only uses Gemini, so read the Gemini windows.
        for w in usage.get("extraRateWindows") or []:
            if str(w.get("title", "")).startswith("Gemini"):
                used = (w.get("window") or {}).get("usedPercent")
                if isinstance(used, (int, float)):
                    out[w["title"]] = 100 - used
        return out
    for key in ("primary", "secondary", "tertiary"):
        used = (usage.get(key) or {}).get("usedPercent")
        if isinstance(used, (int, float)):
            out[labels.get(key, key)] = 100 - used
    return out


def read_quota(seats: list[str]) -> tuple[dict[str, dict[str, float]], list[str]]:
    try:
        proc = subprocess.run(["codexbar", "usage", "--json"], capture_output=True,
                              text=True, timeout=180, check=False)
        data = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
        return {}, [f"codexbar failed: {exc.__class__.__name__}"]
    by_provider = {e.get("provider"): e for e in data if isinstance(e, dict)}
    quota, problems = {}, []
    for seat in seats:
        entry = by_provider.get(PROVIDERS[seat])
        found = windows(entry) if entry else {}
        if found:
            quota[seat] = found
        else:
            problems.append(f"{seat}: no quota reading")
    return quota, problems


def fmt(quota: dict[str, dict[str, float]]) -> str:
    return " · ".join(f"{seat} " + "/".join(f"{v:.0f}%" for v in w.values())
                      for seat, w in quota.items())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seats", default="codex,gemini,grok,claude",
                    help="providers to watch (default all four; claude = chair + seat)")
    ap.add_argument("--pause-below", type=float, default=15, help="percent remaining (default 15)")
    ap.add_argument("--resume-at", type=float, default=25, help="percent remaining (default 25)")
    ap.add_argument("--interval", type=int, default=1800, help="seconds between checks (default 1800)")
    ap.add_argument("--once", action="store_true", help="check once and exit")
    args = ap.parse_args()
    seats = [s.strip() for s in args.seats.split(",") if s.strip()]
    unknown = set(seats) - set(PROVIDERS)
    if unknown:
        ap.error(f"unknown seats: {sorted(unknown)}")

    while True:
        quota, problems = read_quota(seats)
        stamp = datetime.now().strftime("%H:%M")
        low = [f"{seat} {name} {left:.0f}%" for seat, w in quota.items()
               for name, left in w.items() if left < args.pause_below]
        recovered = all(left >= args.resume_at for w in quota.values() for left in w.values())
        print(f"quota {stamp} remaining: {fmt(quota)}"
              + (f" | {'; '.join(problems)}" if problems else ""), flush=True)
        if low and not PAUSE_FILE.exists():
            PAUSE_FILE.parent.mkdir(parents=True, exist_ok=True)
            PAUSE_FILE.write_text("low quota: " + ", ".join(low) + "\n")
            print(f"PAUSE {stamp}: below {args.pause_below:.0f}%: {', '.join(low)}", flush=True)
        elif PAUSE_FILE.exists() and quota and not problems and recovered:
            PAUSE_FILE.unlink(missing_ok=True)
            print(f"RESUME {stamp}: every window at {args.resume_at:.0f}% or more", flush=True)
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
