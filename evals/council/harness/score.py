#!/usr/bin/env python3
"""Score council benchmark runs, stage by stage.

Every run of `/council review --deep` is scored at seven stages, all from that
one run's artifacts: each seat's raw fan-out (codex, grok, gemini, claude),
the deduplicated union, the union minus refuted findings, and the chair's
final report.

Matching: a finding is a candidate for a ground-truth bug when it names the
same file. Inside the bug's line range +/-5 it is a hit without a judge; any
other candidate, and any finding with no candidate, goes to an LLM judge
(claude -p, haiku by default, verdicts cached). --no-judge keeps only the
deterministic window and leaves the rest "unjudged".

    python3 evals/council/harness/score.py [--case GLOB ...] [--no-judge]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    RESULTS_DIR,
    RUNS_DIR,
    SEATS,
    extract_seat,
    fixture_dir,
    git,
    load_cases,
    norm_path,
    repo_cache,
    seat_file,
    select_cases,
)

WINDOW = 5
STAGES = [f"seat:{s}" for s in SEATS] + ["union", "post_refutation", "final"]
LABELS = ("tp", "fp", "plausible", "unclear", "unjudged")

Classifier = Callable[[dict, dict], dict]


# --- stage extraction ------------------------------------------------------

def load_run(run_dir: Path, fixture: Path | None) -> dict:
    """Return {stage: findings or None (stage unavailable)} plus run metadata."""
    report = json.loads((run_dir / "report.json").read_text())
    roster = {r.get("seat"): r.get("status") for r in report.get("roster", [])}
    stages: dict[str, list[dict] | None] = {}
    seat_status = {}
    for seat in SEATS:
        status, findings, note = extract_seat(seat, seat_file(run_dir / "sp", seat))
        if roster.get(seat) in ("out_of_quota", "absent"):
            status = roster[seat]
        seat_status[seat] = status
        stages[f"seat:{seat}"] = findings if status == "ok" else None

    union = [f for f in report.get("findings", []) if isinstance(f, dict)]
    stages["union"] = union
    stages["post_refutation"] = [f for f in union if f.get("refuted") is not True]
    stages["final"] = [f for f in union if f.get("chair_verdict") == "keep"]
    for findings in stages.values():
        for f in findings or []:
            f["file"] = norm_path(str(f.get("file", "")), fixture)
    meta_path = run_dir / "meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {}
    return {"stages": stages, "seat_status": seat_status, "union": union,
            "meta": meta, "refutation_skipped": report.get("refutation_skipped")}


# --- matching ----------------------------------------------------------------

def candidates(case: dict, finding: dict) -> list[tuple[int, bool]]:
    """Truth indices in the same file, nearest first, with whether the line is
    inside the window."""
    out = []
    line = finding.get("line")
    for i, truth in enumerate(case["truth"]):
        if norm_path(truth["file"]) != finding.get("file"):
            continue
        a, b = truth["lines"]
        if isinstance(line, int):
            dist = 0 if a <= line <= b else min(abs(line - a), abs(line - b))
        else:
            dist = 10 ** 6
        out.append((dist, i))
    out.sort()
    return [(i, dist <= WINDOW) for dist, i in out]


def window_classifier(case: dict, finding: dict) -> dict:
    for i, inside in candidates(case, finding):
        if inside:
            return {"label": "tp", "truth": i, "by": "window"}
    return {"label": "unjudged", "truth": None, "by": "none"}


class JudgeClassifier:
    def __init__(self, model: str, cache_path: Path):
        self.model = model
        self.cache_path = cache_path
        self.cache = json.loads(cache_path.read_text()) if cache_path.is_file() else {}
        self.calls = 0

    def __call__(self, case: dict, finding: dict) -> dict:
        cands = candidates(case, finding)
        for i, inside in cands:
            if inside:
                return {"label": "tp", "truth": i, "by": "window"}
        for i, _ in cands:
            verdict = self.ask(self.same_defect_prompt(case, i, finding))
            if verdict.get("same") is True:
                return {"label": "tp", "truth": i, "by": "judge"}
        verdict = self.ask(self.fp_prompt(case, finding))
        label = verdict.get("label")
        if label not in ("false_positive", "plausible_other", "unclear"):
            label = "unclear"
        mapped = {"false_positive": "fp", "plausible_other": "plausible"}.get(label, "unclear")
        return {"label": mapped, "truth": None, "by": "judge",
                "reason": str(verdict.get("reason", ""))[:300]}

    # prompts

    def same_defect_prompt(self, case: dict, i: int, f: dict) -> str:
        truth = case["truth"][i]
        return (
            "You grade a code-review benchmark. Decide whether a reviewer's finding "
            "identifies a known bug.\n\n"
            f"KNOWN BUG in {truth['file']} lines {truth['lines'][0]}-{truth['lines'][1]}:\n"
            f"{truth['description']}\n\n"
            f"THE COMMIT THAT LATER FIXED IT:\n{fix_diff(case)}\n\n"
            f"REVIEWER FINDING:\n{finding_text(f)}\n\n"
            "Does the finding identify the same defect? The same root cause counts even "
            "when the finding describes a different symptom or cites a nearby line. A "
            "generic remark that the area is fragile, or a different defect in the same "
            "code, does not.\n"
            'Reply with only JSON: {"same": true|false, "reason": "<one sentence>"}')

    def fp_prompt(self, case: dict, f: dict) -> str:
        known = "\n".join(f"- {t['file']} {t['lines']}: {t['description']}"
                          for t in case["truth"]) or "- none (this change has no known bug)"
        return (
            "You grade a code-review benchmark. A reviewer reported the finding below "
            "about a code change. Decide whether it is a real defect.\n\n"
            f"THE CHANGE UNDER REVIEW (diff, may be truncated):\n{change_diff(case)}\n\n"
            f"CODE AROUND THE CITED LINE (after the change):\n{snippet(case, f)}\n\n"
            f"KNOWN BUGS IN THIS CHANGE (already counted elsewhere):\n{known}\n\n"
            f"REVIEWER FINDING:\n{finding_text(f)}\n\n"
            "Labels:\n"
            "- false_positive: the code shown contradicts the claim. The scenario is "
            "unreachable, already handled, misreads the code, or is only a style opinion.\n"
            "- plausible_other: a real defect that the evidence supports, other than the "
            "known bugs.\n"
            "- unclear: the evidence shown cannot decide it.\n"
            'Reply with only JSON: {"label": "false_positive|plausible_other|unclear", '
            '"reason": "<one sentence>"}')

    def ask(self, prompt: str) -> dict:
        key = hashlib.sha256(f"{self.model}\n{prompt}".encode()).hexdigest()
        if key in self.cache:
            return self.cache[key]
        verdict = self._call(prompt)
        self.cache[key] = verdict
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, indent=1) + "\n")
        return verdict

    def _call(self, prompt: str) -> dict:
        self.calls += 1
        cmd = ["claude", "-p", prompt, "--model", self.model, "--output-format", "json",
               "--permission-mode", "dontAsk",
               "--append-system-prompt",
               "You are a strict benchmark grader. Use no tools. Answer with the JSON "
               "object only, in a neutral register."]
        for attempt in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True,
                                      stdin=subprocess.DEVNULL, timeout=300)
            verdict = parse_judge(proc.stdout)
            if verdict:
                return verdict
            time.sleep(2 * (attempt + 1))
        return {"error": "judge returned no JSON"}


def parse_judge(stdout: str) -> dict:
    text = stdout
    try:
        envelope = json.loads(stdout)
        if isinstance(envelope, dict) and isinstance(envelope.get("result"), str):
            text = envelope["result"]
    except ValueError:
        pass
    for match in re.finditer(r"\{[^{}]*\}", text, re.DOTALL):
        try:
            obj = json.loads(match.group(0))
        except ValueError:
            continue
        if isinstance(obj, dict) and ("same" in obj or "label" in obj):
            return obj
    return {}


def finding_text(f: dict) -> str:
    return (f"file: {f.get('file')}  line: {f.get('line')}  severity: {f.get('severity')}\n"
            f"claim: {f.get('claim', '')}\nfailure scenario: {f.get('failure_scenario', '')}")


_diff_cache: dict[tuple, str] = {}


def _cached_git(key: tuple, args: list[str], repo: Path, limit: int) -> str:
    if key not in _diff_cache:
        try:
            text = git(args, cwd=repo)
        except (RuntimeError, OSError) as exc:
            text = f"(unavailable: {exc})"
        if len(text) > limit:
            text = text[:limit] + "\n... (truncated)"
        _diff_cache[key] = text
    return _diff_cache[key]


def fix_diff(case: dict) -> str:
    return _cached_git(("fix", case["id"]), ["show", "--format=", case["fix"]],
                       repo_cache(case), 12000)


def change_diff(case: dict) -> str:
    return _cached_git(("change", case["id"]), ["diff", case["base"], case["head"]],
                       repo_cache(case), 15000)


def snippet(case: dict, f: dict, radius: int = 25) -> str:
    text = _cached_git(("file", case["id"], f.get("file")),
                       ["show", f"{case['head']}:{f.get('file')}"], repo_cache(case), 10 ** 7)
    if text.startswith("(unavailable"):
        return text
    lines = text.splitlines()
    line = f.get("line") if isinstance(f.get("line"), int) else 1
    lo, hi = max(1, line - radius), min(len(lines), line + radius)
    return "\n".join(f"{n:5d}  {lines[n - 1]}" for n in range(lo, hi + 1))


# --- metrics -----------------------------------------------------------------

def score(cases: list[dict], runs_root: Path, classify: Classifier) -> dict:
    by_id = {c["id"]: c for c in cases}
    stage = {s: Counter() for s in STAGES}
    stage_hits = {s: 0 for s in STAGES}
    stage_truths = {s: 0 for s in STAGES}
    co = {"multi": Counter(), "single": Counter()}
    refute = Counter()
    chair = Counter()
    seat_avail = {s: Counter() for s in SEATS}
    final_hits_by_case: dict[str, list[frozenset]] = defaultdict(list)
    wall = cost = 0.0
    cost_known = True
    records = []
    n_runs = Counter()

    for case_dir in sorted(p for p in runs_root.glob("*") if p.is_dir()):
        case = by_id.get(case_dir.name)
        if case is None:
            continue
        fixture = fixture_dir(case)
        for run_dir in sorted(case_dir.glob("run-*")):
            if not (run_dir / "report.json").is_file():
                continue
            run = load_run(run_dir, fixture if fixture.exists() else None)
            n_runs[case["kind"]] += 1
            for seat, status in run["seat_status"].items():
                seat_avail[seat][status] += 1
            meta = run["meta"]
            wall += float(meta.get("wall_seconds") or 0)
            c = (meta.get("chair") or {}).get("total_cost_usd")
            if c is None:
                cost_known = False
            else:
                cost += float(c)

            # union, post_refutation and final share finding objects: classify
            # each distinct object once.
            distinct = {id(f): f for fs in run["stages"].values() if fs for f in fs}
            labels = {key: classify(case, f) for key, f in distinct.items()}

            for s in STAGES:
                findings = run["stages"][s]
                if findings is None:
                    continue
                stage[s]["runs_" + case["kind"]] += 1
                hits = set()
                for f in findings:
                    lab = labels[id(f)]
                    stage[s][lab["label"]] += 1
                    if case["kind"] == "clean" and lab["label"] == "fp":
                        stage[s]["fp_clean"] += 1
                    if lab["label"] == "tp":
                        hits.add(lab["truth"])
                    records.append({"case": case["id"], "run": run_dir.name, "stage": s,
                                    "file": f.get("file"), "line": f.get("line"),
                                    "claim": str(f.get("claim", ""))[:200], **lab})
                if case["kind"] == "bug":
                    stage_hits[s] += len(hits)
                    stage_truths[s] += len(case["truth"])
                if s == "final" and case["kind"] == "bug":
                    final_hits_by_case[case["id"]].append(frozenset(hits))

            for f in run["union"]:
                lab = labels[id(f)]["label"]
                group = "multi" if len(set(f.get("sources") or [])) >= 2 else "single"
                co[group][lab] += 1
                if f.get("refuted") is True:
                    refute[f"refuted_{lab}"] += 1
                elif f.get("refuted") is False:
                    refute[f"survived_{lab}"] += 1
                if f.get("chair_verdict") == "kill":
                    chair[f"killed_{lab}"] += 1

    summary_stages = {}
    for s in STAGES:
        c = stage[s]
        judged = c["tp"] + c["fp"]
        summary_stages[s] = {
            "bug_runs": c["runs_bug"], "clean_runs": c["runs_clean"],
            "recall": ratio(stage_hits[s], stage_truths[s]),
            "truth_hits": stage_hits[s], "truths": stage_truths[s],
            **{lab: c[lab] for lab in LABELS},
            "precision": ratio(c["tp"], judged),
            "fp_per_clean_run": ratio(c["fp_clean"], c["runs_clean"]),
        }
    agreement = [len(set(v)) == 1 for v in final_hits_by_case.values() if len(v) > 1]
    final_hits = summary_stages["final"]["truth_hits"]
    return {
        "runs": dict(n_runs),
        "stages": summary_stages,
        "co_discovery": {g: {**dict(c), "precision": ratio(c["tp"], c["tp"] + c["fp"])}
                         for g, c in co.items()},
        "refutation": dict(refute),
        "chair_kills": dict(chair),
        "final_run_agreement": ratio(sum(agreement), len(agreement)),
        "seat_availability": {s: dict(c) for s, c in seat_avail.items()},
        "wall_minutes": round(wall / 60, 1),
        "minutes_per_final_hit": round(wall / 60 / final_hits, 1) if final_hits else None,
        "chair_cost_usd": round(cost, 2) if cost_known else None,
        "records": records,
    }


def ratio(a: float, b: float) -> float | None:
    return round(a / b, 3) if b else None


def fmt(x) -> str:
    return "–" if x is None else (f"{x:.0%}" if isinstance(x, float) else str(x))


def to_markdown(summary: dict) -> str:
    cost = summary["chair_cost_usd"]
    cost_text = "not reported" if cost is None else f"${cost}"
    lines = ["# Council review benchmark", "",
             f"Runs scored: {summary['runs'].get('bug', 0)} bug, "
             f"{summary['runs'].get('clean', 0)} clean. "
             f"Wall time {summary['wall_minutes']} min; "
             f"{summary['minutes_per_final_hit'] or '–'} min per bug found by the final report. "
             f"Chair cost: {cost_text} "
             "(seat sessions are on provider subscriptions and not counted).", "",
             "## By stage", "",
             "| Stage | Bug runs | Clean runs | Recall | TP | FP | Plausible | Unclear | "
             "Unjudged | Precision | FP per clean run |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, m in summary["stages"].items():
        lines.append(f"| {s} | {m['bug_runs']} | {m['clean_runs']} | {fmt(m['recall'])} | "
                     f"{m['tp']} | {m['fp']} | {m['plausible']} | {m['unclear']} | "
                     f"{m['unjudged']} | {fmt(m['precision'])} | {fmt(m['fp_per_clean_run'])} |")
    co = summary["co_discovery"]
    lines += ["", "## Co-discovery", "",
              "| Raised by | TP | FP | Precision |", "|---|---|---|---|",
              f"| 2+ families | {co['multi'].get('tp', 0)} | {co['multi'].get('fp', 0)} | "
              f"{fmt(co['multi']['precision'])} |",
              f"| 1 family | {co['single'].get('tp', 0)} | {co['single'].get('fp', 0)} | "
              f"{fmt(co['single']['precision'])} |",
              "", "## Refutation and chair", "",
              "| Outcome | TP | FP | Plausible |", "|---|---|---|---|"]
    r, k = summary["refutation"], summary["chair_kills"]
    for name, src, prefix in (("Refuted", r, "refuted_"), ("Survived refutation", r, "survived_"),
                              ("Killed by chair", k, "killed_")):
        lines.append(f"| {name} | {src.get(prefix + 'tp', 0)} | {src.get(prefix + 'fp', 0)} | "
                     f"{src.get(prefix + 'plausible', 0)} |")
    lines += ["", f"Final-report agreement across runs of the same bug case: "
                  f"{fmt(summary['final_run_agreement'])}.", "",
              "## Seat availability", "", "| Seat | ok | degraded | absent | out of quota |",
              "|---|---|---|---|---|"]
    for seat, c in summary["seat_availability"].items():
        lines.append(f"| {seat} | {c.get('ok', 0)} | {c.get('degraded', 0)} | "
                     f"{c.get('absent', 0)} | {c.get('out_of_quota', 0)} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", action="append", help="case id glob (repeatable)")
    ap.add_argument("--no-judge", action="store_true",
                    help="deterministic line-window matching only")
    ap.add_argument("--judge-model", default="haiku")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args()

    cases = select_cases(load_cases(), args.case)
    classify: Classifier = window_classifier if args.no_judge else \
        JudgeClassifier(args.judge_model, RESULTS_DIR / "judge-cache.json")
    summary = score(cases, args.runs_dir, classify)
    if not sum(summary["runs"].values()):
        print("no completed runs found", file=sys.stderr)
        return 1
    out = RESULTS_DIR / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    records = summary.pop("records")
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "classifications.json").write_text(json.dumps(records, indent=1) + "\n")
    md = to_markdown(summary)
    (out / "summary.md").write_text(md)
    print(md)
    print(f"written to {out}")
    if isinstance(classify, JudgeClassifier):
        print(f"judge calls this run: {classify.calls} (cached verdicts reused)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
