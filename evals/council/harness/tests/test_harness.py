"""Unit tests for the council benchmark harness. No network, no model calls.

    python3 -m unittest discover evals/council/harness/tests
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common
import prepare
import run
import score

FINDING = {"file": "src/a.py", "line": 10, "severity": "high", "category": "logic",
           "claim": "off by one", "failure_scenario": "n=0 returns 1", "confidence": "high"}

BUG = {"id": "lib-1", "kind": "bug", "repo": "https://github.com/o/lib", "base": "b", "head": "h",
       "fix": "f", "truth": [{"file": "src/a.py", "lines": [8, 12], "description": "off by one"}]}
CLEAN = {"id": "lib-2", "kind": "clean", "repo": "https://github.com/o/lib", "base": "b",
         "head": "h", "fix": None, "truth": []}


def write(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj))
    return path


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_shapes(self):
        cases = {
            "codex": {"findings": [FINDING]},
            "grok": {"structuredOutput": {"findings": [FINDING]}, "text": "..."},
            "gemini": {"status": "SUCCESS", "structured_output": {"findings": [FINDING]}},
            "claude": {"structuredOutput": {"findings": [FINDING]}},
        }
        for seat, obj in cases.items():
            status, findings, _ = common.extract_seat(seat, write(self.tmp / f"{seat}.json", obj))
            self.assertEqual((status, len(findings)), ("ok", 1), seat)

    def test_gemini_denied_is_degraded(self):
        obj = {"status": "SUCCESS", "response": "", "denied_actions": [{"action": "command"}],
               "structured_output": {"findings": []}}
        status, _, note = common.extract_seat("gemini", write(self.tmp / "g.json", obj))
        self.assertEqual(status, "degraded")
        self.assertIn("denied", note)

    def test_malformed_and_missing(self):
        self.assertEqual(common.extract_seat("codex", write(self.tmp / "x.json", "{nope"))[0],
                         "degraded")
        self.assertEqual(common.extract_seat("grok", write(self.tmp / "y.json", {"text": "hi"}))[0],
                         "degraded")
        self.assertEqual(common.extract_seat("codex", write(self.tmp / "z.json", [1, 2]))[0],
                         "degraded")
        self.assertEqual(common.extract_seat("codex", None)[0], "absent")

    def test_drops_non_dict_findings(self):
        path = write(self.tmp / "c.json", {"findings": [FINDING, "junk", {"line": 3}]})
        self.assertEqual(len(common.extract_seat("codex", path)[1]), 1)

    def test_seat_file_prefers_find(self):
        write(self.tmp / "codex.json", {"findings": []})
        write(self.tmp / "codex-find.json", {"findings": []})
        self.assertEqual(common.seat_file(self.tmp, "codex").name, "codex-find.json")
        self.assertIsNone(common.seat_file(self.tmp, "grok"))


class PathTest(unittest.TestCase):
    def test_norm_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "src" / "a.py", "x")
            self.assertEqual(common.norm_path(f"{root.resolve()}/src/a.py", root), "src/a.py")
            self.assertEqual(common.norm_path("./src/a.py", root), "src/a.py")
            self.assertEqual(common.norm_path("b/src/a.py", root), "src/a.py")
            write(root / "a" / "x.py", "x")
            self.assertEqual(common.norm_path("a/x.py", root), "a/x.py")
            self.assertEqual(common.norm_path("b/src/a.py"), "b/src/a.py")


class CasesTest(unittest.TestCase):
    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            write(path, {"cases": [BUG, CLEAN]})
            self.assertEqual(len(common.load_cases(path)), 2)
            write(path, {"cases": [BUG, BUG]})
            self.assertRaises(ValueError, common.load_cases, path)
            write(path, {"cases": [{**BUG, "truth": []}]})
            self.assertRaises(ValueError, common.load_cases, path)

    def test_shipped_corpus_is_valid(self):
        cases = common.load_cases()
        self.assertTrue(cases)
        for case in cases:
            for truth in case["truth"]:
                a, b = truth["lines"]
                self.assertLessEqual(a, b, case["id"])


class MatchTest(unittest.TestCase):
    def test_window(self):
        f = dict(FINDING)
        for line, label in ((10, "tp"), (8, "tp"), (17, "tp"), (18, "unjudged"), (3, "tp"), (2, "unjudged")):
            f["line"] = line
            self.assertEqual(score.window_classifier(BUG, f)["label"], label, line)
        self.assertEqual(score.window_classifier(BUG, {**FINDING, "file": "src/b.py"})["label"],
                         "unjudged")

    def test_judge_flow(self):
        calls = []

        class Fake(score.JudgeClassifier):
            def _call(self, prompt):
                calls.append(prompt)
                if "same defect" in prompt:
                    return {"same": "far line" in prompt, "reason": "r"}
                return {"label": "false_positive", "reason": "r"}

        with tempfile.TemporaryDirectory() as tmp:
            judge = Fake("haiku", Path(tmp) / "cache.json")
            with mock.patch.object(score, "fix_diff", return_value="diff"), \
                    mock.patch.object(score, "change_diff", return_value="diff"), \
                    mock.patch.object(score, "snippet", return_value="code"):
                self.assertEqual(judge(BUG, FINDING)["by"], "window")
                far = {**FINDING, "line": 90, "claim": "far line"}
                self.assertEqual(judge(BUG, far), {"label": "tp", "truth": 0, "by": "judge"})
                other = {**FINDING, "file": "src/z.py"}
                self.assertEqual(judge(BUG, other)["label"], "fp")
                n = len(calls)
                judge(BUG, other)  # cached
                self.assertEqual(len(calls), n)
                self.assertTrue((Path(tmp) / "cache.json").is_file())

    def test_parse_judge(self):
        env = json.dumps({"type": "result", "result": 'Sure, bro:\n{"same": true, "reason": "x"}'})
        self.assertEqual(score.parse_judge(env)["same"], True)
        self.assertEqual(score.parse_judge("no json here"), {})
        self.assertEqual(score.parse_judge('{"label": "unclear"}')["label"], "unclear")


class ScoreTest(unittest.TestCase):
    """Two bug runs (one hit, one miss) and one clean run with a false positive."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        hit = {**FINDING, "sources": ["codex", "gemini"], "refuted": False, "refuted_by": "grok",
               "chair_verdict": "keep", "chair_note": ""}
        noise = {**FINDING, "file": "src/z.py", "line": 1, "sources": ["grok"], "refuted": True,
                 "refuted_by": "codex", "chair_verdict": "kill", "chair_note": ""}
        roster = [{"seat": s, "model": "m", "effort": "high", "status": "ok", "note": ""}
                  for s in common.SEATS]
        roster[1]["status"] = "out_of_quota"
        self.make_run("lib-1", 1, [hit, noise], roster, {"codex": [FINDING], "gemini": [FINDING]})
        self.make_run("lib-1", 2, [noise], roster, {"codex": []})
        self.make_run("lib-2", 1, [noise], roster, {"codex": [{**FINDING, "file": "src/z.py"}]})

    def make_run(self, case, n, findings, roster, seats):
        run_dir = self.root / case / f"run-{n}"
        write(run_dir / "report.json",
              {"roster": roster, "findings": findings, "refutation_skipped": 0})
        write(run_dir / "meta.json", {"wall_seconds": 600, "chair": {"total_cost_usd": 1.5}})
        for seat, f in seats.items():
            write(run_dir / "sp" / f"{seat}-find.json", {"findings": f})

    def classify(self, case, f):
        lab = score.window_classifier(case, f)
        return lab if lab["label"] == "tp" else {"label": "fp", "truth": None, "by": "test"}

    def test_metrics(self):
        s = score.score([BUG, CLEAN], self.root, self.classify)
        self.assertEqual(s["runs"], {"bug": 2, "clean": 1})
        final = s["stages"]["final"]
        self.assertEqual((final["truth_hits"], final["truths"], final["recall"]), (1, 2, 0.5))
        self.assertEqual(final["precision"], 1.0)
        self.assertEqual(s["stages"]["union"]["fp"], 3)
        self.assertEqual(s["stages"]["post_refutation"]["fp"], 0)
        self.assertEqual(s["stages"]["union"]["fp_per_clean_run"], 1.0)
        self.assertIsNone(s["stages"]["seat:grok"]["recall"])  # out of quota every run
        self.assertEqual(s["stages"]["seat:codex"]["recall"], 0.5)
        self.assertEqual(s["stages"]["seat:gemini"]["bug_runs"], 1)
        self.assertEqual(s["co_discovery"]["multi"]["precision"], 1.0)
        self.assertEqual(s["co_discovery"]["single"]["precision"], 0.0)
        self.assertEqual(s["refutation"], {"survived_tp": 1, "refuted_fp": 3})
        self.assertEqual(s["chair_kills"], {"killed_fp": 3})
        self.assertEqual(s["final_run_agreement"], 0.0)
        self.assertEqual(s["seat_availability"]["grok"], {"out_of_quota": 3})
        self.assertEqual(s["chair_cost_usd"], 4.5)
        self.assertEqual(s["minutes_per_final_hit"], 30.0)
        md = score.to_markdown({k: v for k, v in s.items() if k != "records"})
        self.assertIn("| final | 2 | 1 | 50% |", md)
        self.assertIn("30.0 min per bug", md)


class PrepareTest(unittest.TestCase):
    def test_fixture_is_leak_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            up = tmp / "upstream" / "lib"
            up.mkdir(parents=True)
            env = {**os.environ, **prepare.IDENT}

            def g(*args):
                return subprocess.run(["git", *args], cwd=up, env=env, check=True,
                                      capture_output=True, text=True).stdout.strip()

            g("init", "-q", "-b", "main")
            write(up / "src" / "a.py", "x = 1\n")
            write(up / "gone.txt", "old\n")
            write(up / ".gitignore", "gen/\n")
            write(up / "gen" / ".gitkeep", "")
            g("add", "-A"), g("add", "-f", "gen/.gitkeep")  # force-added, like hono
            g("commit", "-q", "-m", "base")
            base = g("rev-parse", "HEAD")
            write(up / "src" / "a.py", "x = 2\n")
            (up / "gone.txt").unlink()
            g("add", "-A"), g("commit", "-q", "-m", "secret bug commit")
            head = g("rev-parse", "HEAD")
            write(up / "src" / "a.py", "x = 3\n")
            g("commit", "-qam", "fix the secret bug")
            fix = g("rev-parse", "HEAD")

            case = {"id": "t-1", "kind": "bug", "repo": str(up), "base": base, "head": head,
                    "fix": fix, "truth": [{"file": "src/a.py", "lines": [1, 1],
                                           "description": "d"}]}
            with mock.patch.dict(os.environ, {"BRO_EVALS_CACHE": str(tmp / "cache")}):
                fx = prepare.build_fixture(case, force=False)
                self.assertEqual(prepare.build_fixture(case, force=False), fx)  # cached

                def f(*args):
                    return subprocess.run(["git", *args], cwd=fx, check=True,
                                          capture_output=True, text=True).stdout.strip()

                self.assertEqual(f("rev-list", "--all", "--count"), "2")
                self.assertEqual(f("remote"), "")
                self.assertEqual(f("branch", "--show-current"), "review")
                self.assertNotIn("secret", f("log", "--all", "--format=%s"))
                self.assertEqual((fx / "src" / "a.py").read_text(), "x = 2\n")
                self.assertFalse((fx / "gone.txt").exists())
                self.assertEqual(f("diff", "--name-only", "base", "review").split(),
                                 ["gone.txt", "src/a.py"])
                self.assertEqual(f("status", "--porcelain"), "")
                for ref, sha in (("base", base), ("review", head)):
                    self.assertEqual(f("rev-parse", f"{ref}^{{tree}}"),
                                     g("rev-parse", f"{sha}^{{tree}}"), ref)


class RunTest(unittest.TestCase):
    def test_prompt(self):
        prompt = run.build_prompt(["codex", "grok"], Path("/out"))
        self.assertTrue(prompt.startswith("/council review --deep --base base --only codex,grok"))
        self.assertIn("/out/report.json", prompt)
        self.assertIn('"refutation_skipped"', prompt)

    def test_check_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertIn("no report.json", run.check_outputs(out, ["codex"]))
            write(out / "report.json", {"roster": [], "findings": [], "refutation_skipped": 0})
            write(out / "sp" / "codex-find.json", {"findings": []})
            self.assertEqual(run.check_outputs(out, ["codex"]), [])

    def test_last_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = write(Path(tmp) / "t.jsonl", '{"type":"system"}\nnot json\n'
                      '{"type":"result","num_turns":40,"total_cost_usd":2.5,"is_error":false}\n')
            r = run.last_result(t)
            self.assertEqual((r["num_turns"], r["total_cost_usd"]), (40, 2.5))


if __name__ == "__main__":
    unittest.main()
