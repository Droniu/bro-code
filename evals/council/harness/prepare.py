#!/usr/bin/env python3
"""Build leak-free fixture repos for the council review benchmark.

Each fixture is a fresh repository with exactly two commits: the tree of the
case's `base` (branch `base`) and the tree of its `head` (branch `review`,
checked out). No upstream history, no remote, neutral messages, so a seat
with repository read access cannot find the fix in `git log`.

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
from common import cache_dir, fixture_dir, git, load_cases, repo_cache, select_cases

IDENT = {
    "GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@example.invalid",
    "GIT_COMMITTER_NAME": "eval", "GIT_COMMITTER_EMAIL": "eval@example.invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
}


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
                          capture_output=True).returncode == 0


def write_tree(source: Path, sha: str, dest: Path) -> None:
    """Check out `sha`'s tree into dest without touching the cache's index."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        common = ["--git-dir", str(source / ".git"), "--work-tree", str(dest)]
        git([*common, "read-tree", sha], env=env)
        git([*common, "checkout-index", "--all", "--force"], env=env)


def build_fixture(case: dict, force: bool) -> Path:
    dest = fixture_dir(case)
    marker = dest.parent / f"{case['id']}.json"
    if dest.exists() and marker.exists() and not force:
        meta = json.loads(marker.read_text())
        if meta.get("base") == case["base"] and meta.get("head") == case["head"]:
            print(f"  fixture up to date: {dest}")
            return dest
    source = ensure_clone(case)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    git(["init", "--quiet", "--initial-branch", "review"], cwd=dest)
    # --force on every add: the worktree only holds files from the upstream tree,
    # and upstream may track files its own .gitignore excludes.
    write_tree(source, case["base"], dest)
    git(["add", "--all", "--force"], cwd=dest)
    git(["commit", "--quiet", "--no-verify", "--allow-empty", "-m", "Base snapshot"],
        cwd=dest, env=IDENT)
    git(["branch", "base"], cwd=dest)

    git(["rm", "-r", "--quiet", "--cached", "."], cwd=dest)
    for child in dest.iterdir():
        if child.name != ".git":
            shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
    write_tree(source, case["head"], dest)
    git(["add", "--all", "--force"], cwd=dest)
    git(["commit", "--quiet", "--no-verify", "-m", "Change under review"], cwd=dest, env=IDENT)

    if not git(["diff", "--stat", "base", "review"], cwd=dest).strip():
        raise RuntimeError(f"{case['id']}: base and head trees are identical")
    marker.write_text(json.dumps({"base": case["base"], "head": case["head"]}) + "\n")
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
        except Exception as exc:  # report and continue with the other cases
            failed += 1
            print(f"  FAILED: {exc}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
