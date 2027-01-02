#!/usr/bin/env python3
"""Build fixture templates for the council review benchmark.

Each template is a fresh repository with exactly two commits: the tree of the
case's `base` (branch `base`) and the tree of its `head` (branch `review`,
checked out). No upstream history, no remote, neutral messages, and an opaque
directory name. run.py copies the template into a fresh temp dir per run, so
the models never see this cache, the upstream clones, or a case id.

    python3 evals/council/harness/prepare.py [--case GLOB ...] [--force]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (cache_dir, fixture_dir, git, load_cases, marker_file, repo_cache,  # noqa: E402
                    select_cases)

IDENT = {
    "GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@example.invalid",
    "GIT_COMMITTER_NAME": "eval", "GIT_COMMITTER_EMAIL": "eval@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
}
# A user's commit.gpgsign=true would fail without a TTY, and signing an
# eval@example.invalid commit means nothing anyway.
COMMIT = ["-c", "commit.gpgsign=false", "commit", "--quiet", "--no-verify"]


def ensure_clone(case: dict) -> Path:
    repo = repo_cache(case)
    if not (repo / ".git").exists():
        repo.parent.mkdir(parents=True, exist_ok=True)
        print(f"  cloning {case['repo']}")
        git(["clone", "--quiet", "--no-checkout", case["repo"], str(repo)])
    needed = [case["base"], case["head"]] + ([case["fix"]] if case.get("fix") else [])
    for sha in needed:
        if not _has_commit(repo, sha):
            git(["fetch", "--quiet", "origin", sha], cwd=repo)
    return repo


def _has_commit(repo: Path, sha: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=repo,
                          capture_output=True, check=False).returncode == 0


def write_tree(source: Path, sha: str, dest: Path) -> None:
    """Check out `sha`'s tree into dest without touching the cache's index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        common = ["--git-dir", str(source / ".git"), "--work-tree", str(dest)]
        git([*common, "read-tree", sha], env=env)
        git([*common, "checkout-index", "--all", "--force"], env=env)


def is_current(case: dict) -> bool:
    marker = marker_file(case)
    if not (fixture_dir(case) / ".git").exists() or not marker.is_file():
        return False
    try:
        meta = json.loads(marker.read_text())
    except ValueError:
        return False
    return meta.get("base") == case["base"] and meta.get("head") == case["head"]


def build_fixture(case: dict, force: bool) -> Path:
    dest = fixture_dir(case)
    marker = marker_file(case)
    if not force and is_current(case):
        print(f"  fixture up to date: {dest}")
        return dest
    source = ensure_clone(case)
    # The marker goes first: an interrupted rebuild must never look current.
    marker.unlink(missing_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    # --force on every add: the worktree only holds files from the upstream tree,
    # and upstream may track files its own .gitignore excludes.
    git(["init", "--quiet", "--initial-branch", "review"], cwd=dest)
    write_tree(source, case["base"], dest)
    git(["add", "--all", "--force"], cwd=dest)
    git([*COMMIT, "--allow-empty", "-m", "Base snapshot"], cwd=dest, env=IDENT)
    git(["branch", "base"], cwd=dest)

    git(["rm", "-r", "--quiet", "--cached", "."], cwd=dest)
    for child in dest.iterdir():
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
    write_tree(source, case["head"], dest)
    git(["add", "--all", "--force"], cwd=dest)
    git([*COMMIT, "-m", "Change under review"], cwd=dest, env=IDENT)

    if not git(["diff", "--stat", "base", "review"], cwd=dest).strip():
        raise RuntimeError(f"{case['id']}: base and head trees are identical")
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"id": case["id"], "base": case["base"],
                                  "head": case["head"]}) + "\n")
    print(f"  fixture ready: {dest}")
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--case", action="append", help="case id glob (repeatable)")
    ap.add_argument("--force", action="store_true", help="rebuild existing fixtures")
    args = ap.parse_args()

    cases = select_cases(load_cases(), args.case)
    if not cases:
        print("no cases matched", file=sys.stderr)
        return 1
    print(f"cache: {cache_dir()}")
    failed = 0
    for case in cases:
        print(f"{case['id']}:")
        try:
            build_fixture(case, args.force)
        except (RuntimeError, OSError) as exc:  # report and continue with the other cases
            failed += 1
            print(f"  FAILED: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
