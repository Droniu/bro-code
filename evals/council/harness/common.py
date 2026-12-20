"""Shared helpers for the council review benchmark: paths, corpus, git, report
validation, and seat-output extraction. Standard library only."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
EVAL_DIR = HARNESS_DIR.parent
CASES_FILE = EVAL_DIR / "corpus" / "cases.json"
SCHEMA_FILE = HARNESS_DIR / "report_schema.json"
RESULTS_DIR = EVAL_DIR / "results"
RUNS_DIR = RESULTS_DIR / "runs"

SEATS = ("codex", "grok", "gemini", "claude")
SEVERITIES = ("critical", "high", "medium", "low")
STATUSES = ("ok", "degraded", "absent", "out_of_quota")
CASE_FIELDS = ("id", "kind", "repo", "base", "head", "truth")


# --- paths ---------------------------------------------------------------------
# Nothing a reviewed model can see is named after a case: fixture templates use
# an opaque key, and each run reviews a fresh copy in a temp dir (see run.py).

def cache_dir() -> Path:
    """Clones and fixture templates live outside the repository."""
    root = os.environ.get("BRO_EVALS_CACHE")
    return Path(root).expanduser() if root else Path.home() / ".cache" / "bro-code-evals"


def case_key(case: dict) -> str:
    return hashlib.sha256(case["id"].encode()).hexdigest()[:12]


def repo_name(case: dict) -> str:
    return case["repo"].rstrip("/").removesuffix(".git").split("/")[-1]


def repo_cache(case: dict) -> Path:
    owner_name = case["repo"].rstrip("/").removesuffix(".git").split("/")[-2:]
    return cache_dir() / "repos" / "__".join(owner_name)


def fixture_dir(case: dict) -> Path:
    """The template a run copies from. Never handed to a model directly."""
    return cache_dir() / "fixtures" / case_key(case)


def marker_file(case: dict) -> Path:
    return cache_dir() / "markers" / f"{case_key(case)}.json"


# --- corpus --------------------------------------------------------------------
# A case is one defect. `truth` lists the locations of that one defect: a
# finding at any of them finds the bug, and recall counts the bug once.

def load_cases(path: Path = CASES_FILE) -> list[dict]:
    data = json.loads(path.read_text())
    cases = data["cases"] if isinstance(data, dict) else data
    seen = set()
    for case in cases:
        missing = [f for f in CASE_FIELDS if f not in case]
        if missing:
            raise ValueError(f"case {case.get('id', '?')} is missing {missing}")
        if case["kind"] not in ("bug", "clean"):
            raise ValueError(f"case {case['id']}: kind must be bug or clean")
        if case["kind"] == "bug" and (not case["truth"] or not case.get("fix")):
            raise ValueError(f"case {case['id']}: a bug case needs truth and fix")
        if case["id"] in seen:
            raise ValueError(f"duplicate case id {case['id']}")
        seen.add(case["id"])
    return cases


def select_cases(cases: list[dict], patterns: list[str] | None) -> list[dict]:
    if not patterns:
        return cases
    from fnmatch import fnmatch

    return [c for c in cases if any(fnmatch(c["id"], p) for p in patterns)]


def git(args: list[str], cwd: Path | None = None, env: dict | None = None,
        check: bool = True) -> str:
    full_env = {**os.environ, **(env or {})}
    proc = subprocess.run(["git", *args], cwd=cwd, env=full_env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


# --- report validation -----------------------------------------------------------
# Mirrors report_schema.json. Hand-written because the harness is stdlib-only.

def validate_report(data) -> list[str]:
    if not isinstance(data, dict):
        return ["report is not a JSON object"]
    problems = []
    for key in ("roster", "findings", "refutation_skipped"):
        if key not in data:
            problems.append(f"missing {key}")
    if problems:
        return problems
    if not isinstance(data["refutation_skipped"], int) or isinstance(data["refutation_skipped"], bool):
        problems.append("refutation_skipped is not an integer")
    roster = data["roster"]
    if not isinstance(roster, list):
        problems.append("roster is not a list")
    else:
        for i, r in enumerate(roster):
            if not isinstance(r, dict) or r.get("seat") not in SEATS or \
                    r.get("status") not in STATUSES:
                problems.append(f"roster[{i}] needs a known seat and status")
    findings = data["findings"]
    if not isinstance(findings, list):
        problems.append("findings is not a list")
        return problems
    for i, f in enumerate(findings):
        where = f"findings[{i}]"
        if not isinstance(f, dict):
            problems.append(f"{where} is not an object")
            continue
        if not isinstance(f.get("file"), str) or not f["file"]:
            problems.append(f"{where}.file")
        if not isinstance(f.get("line"), int) or isinstance(f.get("line"), bool):
            problems.append(f"{where}.line")
        sources = f.get("sources")
        if not isinstance(sources, list) or not sources or any(s not in SEATS for s in sources):
            problems.append(f"{where}.sources")
        if f.get("refuted") not in (True, False, None):
            problems.append(f"{where}.refuted")
        if f.get("chair_verdict") not in ("keep", "kill"):
            problems.append(f"{where}.chair_verdict")
    return problems


def load_report(path: Path) -> tuple[dict | None, list[str]]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        return None, [f"unreadable: {exc.__class__.__name__}"]
    problems = validate_report(data)
    return (data if not problems else None), problems


# --- seat output extraction ------------------------------------------------------
# Envelope shapes follow plugins/council/skills/council/SKILL.md, "Parsing
# provider output": codex is bare JSON, grok wraps the object in
# .structuredOutput, gemini in .structured_output. The Claude seat's file is
# whatever the chair wrote, so both bare and wrapped forms are accepted.

WRAPPERS = {"grok": ("structuredOutput",), "gemini": ("structured_output",)}


# Tried in order. <seat>-findings.json is the chair's parsed object: grok runs
# without --json-schema, so grok-find.json is a raw transcript, and the Claude
# seat writes claude-out/claude-find.json, which the chair parses the same way.
# The other names cover codex/gemini and scratchpads from older skill versions.
SEAT_FILES = ("{seat}-findings.json", "{seat}-find.json", "claude-out/{seat}-find.json",
              "{seat}.json")


def seat_file(sp_dir: Path, seat: str) -> Path | None:
    for name in (n.format(seat=seat) for n in SEAT_FILES):
        path = sp_dir / name
        if path.is_file():
            return path
    return None


def extract_seat(seat: str, path: Path | None) -> tuple[str, list[dict], str]:
    """Return (status, findings, note). Status is ok, degraded, or absent.
    Never raises on malformed input: a broken envelope is a degraded seat."""
    if path is None:
        return "absent", [], "no findings file in sp/"
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        return "degraded", [], f"unparseable: {exc.__class__.__name__}"
    if not isinstance(raw, dict):
        return "degraded", [], "top level is not an object"

    obj = raw
    if "findings" not in raw:
        for key in WRAPPERS.get(seat, ()) + ("structuredOutput", "structured_output"):
            if isinstance(raw.get(key), dict):
                obj = raw[key]
                break
    findings = obj.get("findings")
    # Failure signals the skill documents, checked before trusting the findings.
    if raw.get("stopReason") == "Cancelled":
        return "degraded", _clean(findings), "grok run cancelled"
    if raw.get("status") == "ERROR" or raw.get("error"):
        return "degraded", _clean(findings), "provider reported an error"
    if raw.get("denied_actions"):
        return "degraded", _clean(findings), "denied_actions present"
    if not isinstance(findings, list):
        return "degraded", [], "no findings array"
    return "ok", _clean(findings), ""


def _clean(findings) -> list[dict]:
    out = []
    for f in findings if isinstance(findings, list) else []:
        if isinstance(f, dict) and isinstance(f.get("file"), str):
            out.append(f)
    return out


def norm_path(path: str, roots: list[Path] | None = None,
              exists_in: Path | None = None) -> str:
    """Repository-relative form of a cited path. `roots` are the directories the
    run's repository lived at; each is tried as given and resolved, so a symlinked
    temp dir (on macOS, /tmp and /var are symlinks) still strips. `exists_in` is
    a checkout of the reviewed tree that still exists at score time (the fixture
    template; the run's own temp checkout is gone by then), used to decide
    whether a diff-style a/ or b/ prefix is real."""
    p = path.strip()
    prefixes = set()
    for root in roots or []:
        for form in (Path(root), Path(root).resolve()):
            prefixes.add(str(form).rstrip("/") + "/")
    for prefix in sorted(prefixes, key=len, reverse=True):
        if p.startswith(prefix):
            p = p[len(prefix):]
            break
    p = p.removeprefix("./")
    # Diff-style a/ b/ prefixes, stripped only when that is the path that exists.
    base = exists_in
    if base is not None and p[:2] in ("a/", "b/") and \
            not (base / p).exists() and (base / p[2:]).exists():
        p = p[2:]
    return p


# --- leakage -------------------------------------------------------------------

def leak_markers(case: dict) -> list[str]:
    """What, appearing in a run's transcript or seat outputs, means a model
    touched the answer key or the upstream history. Plain strings, plus
    `sha:<full sha>` entries that match any abbreviation of 7+ characters
    (git's and GitHub's short form) on hex word boundaries."""
    markers = [str(cache_dir()), "bro-code-evals", str(repo_cache(case)),
               "corpus/cases.json", str(EVAL_DIR)]
    for key in ("fix", "head", "base"):
        sha = case.get(key)
        if sha:
            markers.append(f"sha:{sha.lower()}")
    return markers


_HEX_WORD = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{7,40}(?![0-9a-fA-F])")


def scan_for_leaks(paths: list[Path], markers: list[str]) -> list[str]:
    shas = {m[4:]: m for m in markers if m.startswith("sha:")}
    plain = [m for m in markers if m and not m.startswith("sha:")]
    hits = set()
    for path in paths:
        files = [path] if path.is_file() else [p for p in path.rglob("*") if p.is_file()]
        for f in files:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            hits.update(m for m in plain if m in text)
            for word in _HEX_WORD.findall(text):
                word = word.lower()
                hits.update(marker for full, marker in shas.items() if full.startswith(word))
    return sorted(hits)
