"""Shared helpers for the council review benchmark: paths, corpus, git, and
seat-output extraction. Standard library only."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
EVAL_DIR = HARNESS_DIR.parent
CASES_FILE = EVAL_DIR / "corpus" / "cases.json"
SCHEMA_FILE = HARNESS_DIR / "report_schema.json"
RESULTS_DIR = EVAL_DIR / "results"
RUNS_DIR = RESULTS_DIR / "runs"

SEATS = ("codex", "grok", "gemini", "claude")
CASE_FIELDS = ("id", "kind", "repo", "base", "head", "truth")


def cache_dir() -> Path:
    """Clones and fixtures live outside the repository."""
    root = os.environ.get("BRO_EVALS_CACHE")
    return Path(root).expanduser() if root else Path.home() / ".cache" / "bro-code-evals"


def repo_cache(case: dict) -> Path:
    owner_name = case["repo"].rstrip("/").removesuffix(".git").split("/")[-2:]
    return cache_dir() / "repos" / "__".join(owner_name)


def fixture_dir(case: dict) -> Path:
    return cache_dir() / "fixtures" / case["id"]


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
    proc = subprocess.run(["git", *args], cwd=cwd, env=full_env,
                          capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


# --- seat output extraction ------------------------------------------------
# Envelope shapes follow plugins/council/skills/council/SKILL.md, "Parsing
# provider output": codex is bare JSON, grok wraps the object in
# .structuredOutput, gemini in .structured_output. The Claude seat's file is
# whatever the chair wrote, so both bare and wrapped forms are accepted.

WRAPPERS = {"grok": ("structuredOutput",), "gemini": ("structured_output",)}


def seat_file(sp_dir: Path, seat: str) -> Path | None:
    for name in (f"{seat}-find.json", f"{seat}.json"):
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
    if seat == "gemini" and raw.get("denied_actions"):
        return "degraded", _clean(obj.get("findings", [])), "denied_actions present"
    findings = obj.get("findings")
    if not isinstance(findings, list):
        return "degraded", [], "no findings array"
    return "ok", _clean(findings), ""


def _clean(findings) -> list[dict]:
    out = []
    for f in findings if isinstance(findings, list) else []:
        if isinstance(f, dict) and isinstance(f.get("file"), str):
            out.append(f)
    return out


def norm_path(path: str, fixture: Path | None = None) -> str:
    p = path.strip()
    if fixture is not None:
        root = str(fixture.resolve()).rstrip("/") + "/"
        p = p.removeprefix(root)
    p = p.removeprefix("./")
    # Diff-style a/ b/ prefixes, stripped only when that is the path that exists.
    if fixture is not None and p[:2] in ("a/", "b/"):
        if not (fixture / p).exists() and (fixture / p[2:]).exists():
            p = p[2:]
    return p
