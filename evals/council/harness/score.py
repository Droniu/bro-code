#!/usr/bin/env python3
"""Score council benchmark runs, stage by stage.

Every run of `/council review --deep` is scored at seven stages, all from that
one run's artifacts: each seat's raw fan-out (codex, grok, gemini, claude),
the deduplicated union, the union minus refuted findings, and the chair's
final report.

Each bug case is one defect, possibly at several locations. A stage finds it
when any of its findings is judged to be that defect; recall counts it once.

Judging: every finding goes to an LLM judge (claude -p, sonnet by default) with
the change, the code around the cited line, the known bug, and the fix. The
judge labels it known_bug, false_positive, plausible_other, or unclear, from
any file or line. Verdicts are cached; judge failures are not. --no-judge
counts only findings inside a bug location's line range +/-5 and computes no
precision.

Only complete runs are scored. Runs whose transcript or seat outputs mention
the answer key, the clone cache, or an upstream commit are left out unless
--include-leaky.

    python3 evals/council/harness/score.py [--case GLOB ...] [--no-judge]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (RESULTS_DIR, RUNS_DIR, SEATS, extract_seat, fixture_dir, git,  # noqa: E402
                    load_cases, load_report, norm_path, repo_cache, seat_file, select_cases)

WINDOW = 5
STAGES = [f"seat:{s}" for s in SEATS] + ["union", "post_refutation", "final",
                                          "agreed", "final_agreed"]
# agreed / final_agreed: what the union and the final report would be if the
# council reported only findings raised independently by two or more families.
# Derived from the same run, so they cost no extra sessions or judge calls.
LABELS = ("tp", "fp", "plausible", "unclear", "unjudged")

Classifier = Callable[[dict, dict], dict]


# --- stage extraction ------------------------------------------------------------

def load_run(run_dir: Path, case: dict | None = None) -> dict | None:
    """Return {stage: findings or None (stage unavailable)} plus run metadata,
    or None when the report does not validate."""
    report, _ = load_report(run_dir / "report.json")
    if report is None:
        return None
    meta_path = run_dir / "meta.json"
    try:
        meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {}
    except ValueError:
        meta = {}
    roots = [Path(meta["fixture_path"])] if meta.get("fixture_path") else []

    roster = {r["seat"]: r["status"] for r in report["roster"]}
    stages: dict[str, list[dict] | None] = {}
    seat_status = {}
    for seat in SEATS:
        status, findings, _ = extract_seat(seat, seat_file(run_dir / "sp", seat))
        # Any non-ok verdict wins: the chair can see degradation (a one-turn
        # finish, a free-tier model) that the file alone does not show.
        if roster.get(seat, "absent") != "ok":
            status = roster.get(seat, "absent")
        seat_status[seat] = status
        stages[f"seat:{seat}"] = findings if status == "ok" else None

    union = list(report["findings"])
    stages["union"] = union
    stages["post_refutation"] = [f for f in union if f.get("refuted") is not True]
    stages["final"] = [f for f in union if f.get("chair_verdict") == "keep"]
    stages["agreed"] = [f for f in union if len(set(f.get("sources") or [])) >= 2]
    stages["final_agreed"] = [f for f in stages["final"] if len(set(f.get("sources") or [])) >= 2]
    for findings in stages.values():
        for f in findings or []:
            f["file"] = norm_path(str(f.get("file", "")), roots,
                                  exists_in=fixture_dir(case) if case else None)
    return {"stages": stages, "seat_status": seat_status, "union": union, "meta": meta}


# --- matching --------------------------------------------------------------------

def in_window(case: dict, finding: dict) -> bool:
    line = finding.get("line")
    if not isinstance(line, int):
        return False
    for truth in case["truth"]:
        a, b = truth["lines"]
        if norm_path(truth["file"]) == finding.get("file") and a - WINDOW <= line <= b + WINDOW:
            return True
    return False


def window_classifier(case: dict, finding: dict) -> dict:
    if case["kind"] == "bug" and in_window(case, finding):
        return {"label": "tp", "by": "window"}
    return {"label": "unjudged", "by": "none"}


class JudgeClassifier:
    LABEL_MAP = {"known_bug": "tp", "false_positive": "fp",
                 "plausible_other": "plausible", "unclear": "unclear"}

    def __init__(self, model: str, cache_path: Path):
        self.model = model
        self.cache_path = cache_path
        try:
            self.cache = json.loads(cache_path.read_text()) if cache_path.is_file() else {}
        except ValueError:
            print(f"warning: {cache_path} is unreadable; starting an empty judge cache",
                  file=sys.stderr)
            self.cache = {}
        self.calls = 0
        self.errors = 0

    def __call__(self, case: dict, finding: dict) -> dict:
        verdict = self.ask(self.prompt(case, finding))
        if verdict is None:
            self.errors += 1
            return {"label": "unclear", "by": "judge-error"}
        label = self.LABEL_MAP.get(verdict.get("label"), "unclear")
        if label == "tp" and case["kind"] != "bug":
            label = "unclear"  # a clean control has no known bug to match
        return {"label": label, "by": "judge", "reason": str(verdict.get("reason", ""))[:300]}

    def prompt(self, case: dict, f: dict) -> str:
        if case["kind"] == "bug":
            where = "; ".join(f"{t['file']} lines {t['lines'][0]}-{t['lines'][1]}"
                              for t in case["truth"])
            descriptions = "\n".join(dict.fromkeys(t["description"] for t in case["truth"]))
            known = (f"{descriptions}\nIt shows up at: {where}\n\n"
                     f"THE COMMIT THAT LATER FIXED IT:\n{fix_diff(case)}")
        else:
            known = "None. This change has no known bug."
        return (
            "You grade a code-review benchmark. A reviewer reported the finding below "
            "about a code change. Classify it.\n\n"
            f"THE CHANGE UNDER REVIEW (diff, may be truncated):\n{change_diff(case)}\n\n"
            f"CODE AROUND THE CITED LINE (after the change):\n{snippet(case, f)}\n\n"
            f"KNOWN BUG IN THIS CHANGE:\n{known}\n\n"
            f"REVIEWER FINDING:\n{finding_text(f)}\n\n"
            "Labels:\n"
            "- known_bug: the finding identifies the known bug's root cause. It counts "
            "when the finding cites a different file or line, or describes a different "
            "symptom of the same cause. A generic remark that the area is fragile, or a "
            "different defect in the same code, does not. Test: if the finding's claim "
            "would still be true after the fix commit is applied, it is NOT known_bug.\n"
            "- false_positive: the code contradicts the claim. The scenario is "
            "unreachable, already handled, misreads the code, or is only a style opinion.\n"
            "- plausible_other: a real defect the evidence supports, other than the known bug.\n"
            "- unclear: the evidence shown cannot decide it.\n"
            'Reply with only JSON: {"label": "known_bug|false_positive|plausible_other|'
            'unclear", "reason": "<one sentence>"}')

    def ask(self, prompt: str) -> dict | None:
        key = hashlib.sha256(f"{self.model}\n{prompt}".encode()).hexdigest()
        if key in self.cache:
            return self.cache[key]
        verdict = self._call(prompt)
        if verdict is None:
            return None  # never cache a failure: a re-score retries it
        self.cache[key] = verdict
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.cache, indent=1) + "\n")
        tmp.replace(self.cache_path)
        return verdict

    def _call(self, prompt: str) -> dict | None:
        self.calls += 1
        cmd = ["claude", "-p", prompt, "--model", self.model, "--output-format", "json",
               "--permission-mode", "dontAsk",
               "--append-system-prompt",
               ("You are a strict benchmark grader. Use no tools. Answer with the JSON "
                "object only, in a neutral register.")]
        for attempt in range(3):
            if attempt:
                time.sleep(5 * attempt)
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    proc = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True,
                                          stdin=subprocess.DEVNULL, timeout=300, check=False)
                except subprocess.TimeoutExpired:
                    continue
            if proc.returncode != 0:
                continue
            verdict = parse_judge(proc.stdout)
            if verdict:
                return verdict
        return None


def parse_judge(stdout: str) -> dict:
    """The first JSON object carrying a label in the judge's answer. Brace-safe:
    reasons that quote code with { } still parse."""
    text = stdout
    try:
        envelope = json.loads(stdout)
        if isinstance(envelope, dict):
            if envelope.get("is_error"):
                return {}
            if isinstance(envelope.get("result"), str):
                text = envelope["result"]
            elif "label" in envelope:
                return envelope
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text, i)
        except ValueError:
            continue
        if isinstance(obj, dict) and "label" in obj:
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
        repo = repo_cache(case)
        commit_ok = repo.exists() and subprocess.run(
            ["git", "cat-file", "-e", f"{case['head']}^{{commit}}"],
            cwd=repo, capture_output=True, check=False).returncode == 0
        if not commit_ok:
            raise MissingClone(case)
        return "(the cited file does not exist after the change)"
    lines = text.splitlines()
    line = f.get("line") if isinstance(f.get("line"), int) else 1
    lo, hi = max(1, line - radius), min(len(lines), line + radius)
    return "\n".join(f"{n:5d}  {lines[n - 1]}" for n in range(lo, hi + 1))


class MissingClone(RuntimeError):
    def __init__(self, case: dict):
        super().__init__(f"{case['id']}: the clone at {repo_cache(case)} lacks the case's "
                         "commits; run prepare.py before judging")


def check_clones(cases: list[dict]) -> list[str]:
    """Judging feeds the change, the fix, and the cited code from the upstream
    clone; without it every prompt would carry a false 'file does not exist'."""
    missing = []
    for case in cases:
        for key in ("base", "head", "fix"):
            sha = case.get(key)
            if sha and (not repo_cache(case).exists() or subprocess.run(
                    ["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=repo_cache(case),
                    capture_output=True, check=False).returncode != 0):
                missing.append(case["id"])
                break
    return missing


# --- metrics ---------------------------------------------------------------------

def iter_runs(cases: list[dict], runs_root: Path, include_leaky: bool, skipped: Counter):
    by_id = {c["id"]: c for c in cases}
    for case_dir in sorted(p for p in runs_root.glob("*") if p.is_dir()):
        case = by_id.get(case_dir.name)
        if case is None:
            continue
        for run_dir in sorted(case_dir.glob("run-*")):
            if not run_dir.name.removeprefix("run-").isdigit():
                continue  # e.g. run-1.failed: a failed --rerun attempt
            try:
                meta = json.loads((run_dir / "meta.json").read_text())
            except (OSError, ValueError):
                meta = {}
            if not meta.get("complete"):
                skipped["incomplete"] += 1
                continue
            if meta.get("leak_hits") and not include_leaky:
                skipped["leaky"] += 1
                continue
            run = load_run(run_dir, case)
            if run is None:
                skipped["invalid_report"] += 1
                continue
            yield case, run_dir, run


def score(cases: list[dict], runs_root: Path, classify: Classifier,
          include_leaky: bool = False, judged: bool = True) -> dict:
    stage = {s: Counter() for s in STAGES}
    co = {"multi": Counter(), "single": Counter()}
    refute, chair = Counter(), Counter()
    seat_avail = {s: Counter() for s in SEATS}
    found_by_case: dict[str, list[bool]] = defaultdict(list)
    configs: Counter = Counter()
    skipped: Counter = Counter()
    wall = cost = 0.0
    cost_known = True
    records = []
    n_runs = Counter()

    for case, run_dir, run in iter_runs(cases, runs_root, include_leaky, skipped):
        n_runs[case["kind"]] += 1
        configs[json.dumps({k: v for k, v in (run["meta"].get("config") or {}).items()
                            if k not in ("base", "head")}, sort_keys=True)] += 1
        for seat, status in run["seat_status"].items():
            seat_avail[seat][status] += 1
        meta = run["meta"]
        wall += float(meta.get("wall_seconds") or 0)
        c = (meta.get("chair") or {}).get("total_cost_usd")
        if c is None:
            cost_known = False
        else:
            cost += float(c)

        # union, post_refutation and final share finding objects: classify each
        # distinct object once.
        distinct = {id(f): f for fs in run["stages"].values() if fs for f in fs}
        labels = {key: classify(case, f) for key, f in distinct.items()}

        for s in STAGES:
            findings = run["stages"][s]
            if findings is None:
                continue
            stage[s]["runs_" + case["kind"]] += 1
            found = False
            for f in findings:
                lab = labels[id(f)]
                stage[s][lab["label"]] += 1
                if case["kind"] == "clean" and lab["label"] == "fp":
                    stage[s]["fp_clean"] += 1
                found = found or lab["label"] == "tp"
                records.append({"case": case["id"], "run": run_dir.name, "stage": s,
                                "file": f.get("file"), "line": f.get("line"),
                                "claim": str(f.get("claim", ""))[:200], **lab})
            if case["kind"] == "bug":
                stage[s]["found"] += found
            if s == "final" and case["kind"] == "bug":
                found_by_case[case["id"]].append(found)

        for f in run["union"]:
            lab = labels[id(f)]["label"]
            group = "multi" if len(set(f["sources"])) >= 2 else "single"
            co[group][lab] += 1
            if f.get("refuted") is True:
                refute[f"refuted_{lab}"] += 1
                if f.get("chair_verdict") == "keep":
                    chair[f"kept_despite_refutation_{lab}"] += 1
            elif f.get("refuted") is False:
                refute[f"survived_{lab}"] += 1
            # Chair kills are only the findings refutation had not already killed.
            if f.get("chair_verdict") == "kill" and f.get("refuted") is not True:
                chair[f"killed_{lab}"] += 1

    summary_stages = {}
    for s in STAGES:
        c = stage[s]
        summary_stages[s] = {
            "bug_runs": c["runs_bug"], "clean_runs": c["runs_clean"],
            "bugs_found": c["found"], "recall": ratio(c["found"], c["runs_bug"]),
            **{lab: c[lab] for lab in LABELS},
            "precision": ratio(c["tp"], c["tp"] + c["fp"]) if judged else None,
            "fp_per_clean_run": ratio(c["fp_clean"], c["runs_clean"]) if judged else None,
        }
    agreement = [len(set(v)) == 1 for v in found_by_case.values() if len(v) > 1]
    found_final = summary_stages["final"]["bugs_found"]
    return {
        "judged": judged,
        "runs": dict(n_runs),
        "skipped_runs": dict(skipped),
        "configs": dict(configs),
        "stages": summary_stages,
        "co_discovery": {g: {**dict(c), "precision": ratio(c["tp"], c["tp"] + c["fp"])
                             if judged else None} for g, c in co.items()},
        "refutation": dict(refute),
        "chair": dict(chair),
        "bug_detection_agreement": ratio(sum(agreement), len(agreement)),
        "seat_availability": {s: dict(c) for s, c in seat_avail.items()},
        "wall_minutes": round(wall / 60, 1),
        "minutes_per_bug_found": round(wall / 60 / found_final, 1) if found_final else None,
        "chair_cost_usd": round(cost, 2) if cost_known else None,
        "records": records,
    }


def ratio(a: float, b: float) -> float | None:
    return round(a / b, 3) if b else None


def pct(x) -> str:
    return "–" if x is None else f"{x:.0%}"


def num(x) -> str:
    return "–" if x is None else (f"{x:.2f}" if isinstance(x, float) else str(x))


def to_markdown(summary: dict) -> str:
    cost = summary["chair_cost_usd"]
    skipped = summary["skipped_runs"]
    lines = ["# Council review benchmark", "",
             f"Runs scored: {summary['runs'].get('bug', 0)} bug, "
             f"{summary['runs'].get('clean', 0)} clean. "
             f"Skipped: {skipped.get('incomplete', 0)} incomplete, "
             f"{skipped.get('leaky', 0)} with suspected answer-key leakage, "
             f"{skipped.get('invalid_report', 0)} with an invalid report. "
             f"Wall time {summary['wall_minutes']} min; "
             f"{'–' if summary['minutes_per_bug_found'] is None else summary['minutes_per_bug_found']}"
             " min per bug found by the final report. "
             f"Chair cost: {'not reported' if cost is None else f'${cost:.2f}'} "
             "(seat sessions are on provider subscriptions and not counted)."]
    if not summary["judged"]:
        lines += ["", "**Judge off (--no-judge):** only findings inside a bug's line "
                      "range ±5 count as hits; precision and false positives are not computed."]
    if len(summary["configs"]) > 1:
        lines += ["", "**Warning:** these runs mix configurations (chair model, seats, "
                      "plugin dir); compare stages within one configuration."]
    lines += ["", "## By stage", "",
              "| Stage | Bug runs | Clean runs | Recall | TP | FP | Plausible | Unclear | "
              "Unjudged | Precision | FP per clean run |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, m in summary["stages"].items():
        lines.append(f"| {s} | {m['bug_runs']} | {m['clean_runs']} | {pct(m['recall'])} | "
                     f"{m['tp']} | {m['fp']} | {m['plausible']} | {m['unclear']} | "
                     f"{m['unjudged']} | {pct(m['precision'])} | {num(m['fp_per_clean_run'])} |")
    co = summary["co_discovery"]
    lines += ["", "## Co-discovery", "",
              "| Raised by | TP | FP | Precision |", "|---|---|---|---|",
              (f"| 2+ families | {co['multi'].get('tp', 0)} | {co['multi'].get('fp', 0)} | "
               f"{pct(co['multi']['precision'])} |"),
              (f"| 1 family | {co['single'].get('tp', 0)} | {co['single'].get('fp', 0)} | "
               f"{pct(co['single']['precision'])} |"),
              "", "## Refutation and chair", "",
              "| Outcome | TP | FP | Plausible |", "|---|---|---|---|"]
    r, k = summary["refutation"], summary["chair"]
    for name, src, prefix in (("Refuted", r, "refuted_"),
                              ("Survived refutation", r, "survived_"),
                              ("Killed by the chair (not refuted)", k, "killed_"),
                              ("Kept by the chair despite refutation", k,
                               "kept_despite_refutation_")):
        lines.append(f"| {name} | {src.get(prefix + 'tp', 0)} | {src.get(prefix + 'fp', 0)} | "
                     f"{src.get(prefix + 'plausible', 0)} |")
    lines += ["", ("Bug-detection agreement (bug cases where every run of the final "
                   f"report found, or every run missed, the bug): "
                   f"{pct(summary['bug_detection_agreement'])}."), "",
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
                    help="line-window matching only; no precision")
    ap.add_argument("--judge-model", default="sonnet")
    ap.add_argument("--include-leaky", action="store_true",
                    help="also score runs flagged for suspected answer-key leakage")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args()

    cases = select_cases(load_cases(), args.case)
    if not args.no_judge:
        scored = {p.name for p in args.runs_dir.glob("*") if p.is_dir()}
        missing = check_clones([c for c in cases if c["id"] in scored])
        if missing:
            print(f"upstream clones missing for {missing}; run prepare.py first",
                  file=sys.stderr)
            return 1
    classify: Classifier = window_classifier if args.no_judge else \
        JudgeClassifier(args.judge_model, RESULTS_DIR / "judge-cache.json")
    summary = score(cases, args.runs_dir, classify, include_leaky=args.include_leaky,
                    judged=not args.no_judge)
    if not sum(summary["runs"].values()):
        print(f"no scorable runs (skipped: {summary['skipped_runs']})", file=sys.stderr)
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
        print(f"judge calls: {classify.calls}; failed verdicts (left unclear, not cached, "
              f"retried on the next score): {classify.errors}")
        if classify.errors:
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
