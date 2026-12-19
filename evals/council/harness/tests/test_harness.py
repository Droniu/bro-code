"""Unit tests for the council benchmark harness. No network, no model calls.

    python3 -m unittest discover -s evals/council/harness/tests
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from argparse import Namespace
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import common  # noqa: E402
import prepare  # noqa: E402
import run  # noqa: E402
import score  # noqa: E402

FINDING = {"file": "src/a.py", "line": 10, "severity": "high", "category": "logic",
           "claim": "off by one", "failure_scenario": "n=0 returns 1", "confidence": "high"}

# One defect at two locations, like click-1 and kong-1.
BUG = {"id": "lib-1", "kind": "bug", "repo": "https://github.com/o/lib", "base": "b" * 40,
       "head": "c" * 40, "fix": "d" * 40,
       "truth": [{"file": "src/a.py", "lines": [8, 12], "description": "off by one"},
                 {"file": "src/a.py", "lines": [40, 44], "description": "off by one"}]}
CLEAN = {"id": "lib-2", "kind": "clean", "repo": "https://github.com/o/lib", "base": "e" * 40,
         "head": "f" * 40, "fix": None, "truth": []}


def write(path: Path, obj) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(obj if isinstance(obj, str) else json.dumps(obj))
    return path


def report_finding(**kw) -> dict:
    base = {**FINDING, "sources": ["codex"], "refuted": None, "refuted_by": None,
            "chair_verdict": "keep", "chair_note": ""}
    return {**base, **kw}


def roster(**status) -> list[dict]:
    return [{"seat": s, "model": "m", "effort": "high", "status": status.get(s, "ok"),
             "note": ""} for s in common.SEATS]


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_shapes(self):
        cases = {
            "codex": {"findings": [FINDING]},
            "grok": {"structuredOutput": {"findings": [FINDING]}, "stopReason": "EndTurn"},
            "gemini": {"status": "SUCCESS", "structured_output": {"findings": [FINDING]}},
            "claude": {"structuredOutput": {"findings": [FINDING]}},
        }
        for seat, obj in cases.items():
            status, findings, _ = common.extract_seat(seat, write(self.tmp / f"{seat}.json", obj))
            self.assertEqual((status, len(findings)), ("ok", 1), seat)

    def test_failure_signals_are_degraded(self):
        signals = {
            "gemini": {"status": "SUCCESS", "denied_actions": [{"action": "command"}],
                       "structured_output": {"findings": []}},
            "grok": {"stopReason": "Cancelled", "structuredOutput": {"findings": []}},
            "codex": {"status": "ERROR", "error": "unknown model", "findings": []},
        }
        for seat, obj in signals.items():
            self.assertEqual(common.extract_seat(seat, write(self.tmp / f"{seat}.json", obj))[0],
                             "degraded", seat)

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
            for form in (root, root.resolve()):  # /var vs /private/var on macOS
                self.assertEqual(common.norm_path(f"{form}/src/a.py", [root]), "src/a.py")
            self.assertEqual(common.norm_path("./src/a.py", [root]), "src/a.py")
            self.assertEqual(common.norm_path("b/src/a.py", [root]), "src/a.py")
            write(root / "a" / "x.py", "x")
            self.assertEqual(common.norm_path("a/x.py", [root]), "a/x.py")
        self.assertEqual(common.norm_path("b/src/a.py"), "b/src/a.py")
        gone = "/nonexistent/review-x/lib"
        self.assertEqual(common.norm_path(f"{gone}/src/a.py", [Path(gone)]), "src/a.py")

    def test_opaque_fixture_names(self):
        self.assertNotIn("lib", common.fixture_dir(BUG).name)
        self.assertNotEqual(common.fixture_dir(BUG), common.fixture_dir(CLEAN))
        self.assertEqual(common.repo_name(BUG), "lib")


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


class ReportValidationTest(unittest.TestCase):
    def good(self):
        return {"roster": roster(), "findings": [report_finding()], "refutation_skipped": 0}

    def test_valid(self):
        self.assertEqual(common.validate_report(self.good()), [])

    def test_invalid(self):
        bad = [None, [], 123, {"roster": None, "findings": [], "refutation_skipped": 0},
               {"roster": [], "findings": None, "refutation_skipped": 0},
               {"roster": [], "findings": []}]
        for data in bad:
            self.assertTrue(common.validate_report(data), data)
        for key, value in (("sources", "codex"), ("refuted", "true"), ("chair_verdict", "kept"),
                           ("line", "10"), ("sources", [])):
            data = self.good()
            data["findings"][0][key] = value
            self.assertTrue(common.validate_report(data), key)


class MatchTest(unittest.TestCase):
    def test_window(self):
        for line, label in ((10, "tp"), (17, "tp"), (18, "unjudged"), (3, "tp"),
                            (2, "unjudged"), (42, "tp")):
            self.assertEqual(score.window_classifier(BUG, {**FINDING, "line": line})["label"],
                             label, line)
        self.assertEqual(score.window_classifier(CLEAN, FINDING)["label"], "unjudged")

    def judge(self, tmp, answer):
        calls = []

        class Fake(score.JudgeClassifier):
            def _call(self, prompt):
                self.calls += 1
                calls.append(prompt)
                return answer(prompt)

        patches = [mock.patch.object(score, name, return_value="x")
                   for name in ("fix_diff", "change_diff", "snippet")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        return Fake("haiku", Path(tmp) / "cache.json"), calls

    def test_any_file_can_be_the_known_bug(self):
        with tempfile.TemporaryDirectory() as tmp:
            judge, calls = self.judge(tmp, lambda p: {"label": "known_bug", "reason": "r"})
            other_file = {**FINDING, "file": "src/request.ts", "line": 900}
            self.assertEqual(judge(BUG, other_file)["label"], "tp")
            self.assertIn("KNOWN BUG IN THIS CHANGE", calls[0])
            self.assertEqual(judge(CLEAN, FINDING)["label"], "unclear")  # no known bug

    def test_window_hits_are_judged_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            judge, _ = self.judge(tmp, lambda p: {"label": "false_positive", "reason": "r"})
            self.assertEqual(judge(BUG, FINDING)["label"], "fp")

    def test_errors_are_not_cached(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = [None, {"label": "known_bug"}]
            judge, calls = self.judge(tmp, lambda p: answers[len(calls) - 1])
            self.assertEqual(judge(BUG, FINDING), {"label": "unclear", "by": "judge-error"})
            self.assertEqual(judge.errors, 1)
            self.assertFalse((Path(tmp) / "cache.json").exists())
            self.assertEqual(judge(BUG, FINDING)["label"], "tp")  # retried, not cached
            judge(BUG, FINDING)
            self.assertEqual(len(calls), 2)  # third call served from cache
            self.assertIn("known_bug", (Path(tmp) / "cache.json").read_text())

    def test_parse_judge(self):
        braces = '{"label": "known_bug", "reason": "type CLI struct{ options } loses hooks"}'
        self.assertEqual(score.parse_judge(braces)["label"], "known_bug")
        env = json.dumps({"type": "result", "result": f"Sure:\n{braces}\nDone."})
        self.assertEqual(score.parse_judge(env)["label"], "known_bug")
        self.assertEqual(score.parse_judge(json.dumps({"is_error": True, "result": braces})), {})
        self.assertEqual(score.parse_judge("no json { here"), {})

    def test_judge_call_survives_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            judge = score.JudgeClassifier("haiku", Path(tmp) / "c.json")
            with mock.patch.object(score.subprocess, "run",
                                   side_effect=subprocess.TimeoutExpired("claude", 300)), \
                    mock.patch.object(score.time, "sleep"):
                self.assertIsNone(judge._call("p"))

    def test_corrupt_cache_is_survivable(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(Path(tmp) / "c.json", '{"trunc')
            self.assertEqual(score.JudgeClassifier("haiku", Path(tmp) / "c.json").cache, {})


class ScoreTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        # Bug run 1: one finding at the second location of the two-location bug,
        # co-discovered, survives refutation. Plus refuted noise.
        hit = report_finding(line=41, sources=["codex", "gemini"], refuted=False,
                             refuted_by="grok")
        noise = report_finding(file="src/z.py", line=1, sources=["grok"], refuted=True,
                               refuted_by="codex", chair_verdict="kill")
        chair_kill = report_finding(file="src/z.py", line=50, sources=["codex"],
                                    chair_verdict="kill")
        self.make_run("lib-1", 1, [hit, noise, chair_kill], roster(grok="degraded"),
                      {"codex": [FINDING], "gemini": [{**FINDING, "line": 41}],
                       "grok": [FINDING]})
        self.make_run("lib-1", 2, [noise], roster(grok="out_of_quota"), {"codex": []})
        self.make_run("lib-2", 1, [noise], roster(), {"codex": [{**FINDING, "file": "src/z.py"}]})
        self.make_run("lib-1", 3, [hit], roster(), {}, meta={"complete": False})
        self.make_run("lib-1", 4, [hit], roster(), {}, meta={"leak_hits": ["cases.json"]})

    def make_run(self, case, n, findings, rost, seats, meta=None):
        run_dir = self.root / case / f"run-{n}"
        write(run_dir / "report.json",
              {"roster": rost, "findings": findings, "refutation_skipped": 0})
        m = {"complete": True, "wall_seconds": 600, "chair": {"total_cost_usd": 1.5},
             "config": {"model": "opus"}, **(meta or {})}
        write(run_dir / "meta.json", m)
        for seat, f in seats.items():
            write(run_dir / "sp" / f"{seat}-find.json", {"findings": f})

    def classify(self, case, f):
        lab = score.window_classifier(case, f)
        return lab if lab["label"] == "tp" else {"label": "fp", "by": "test"}

    def test_metrics(self):
        s = score.score([BUG, CLEAN], self.root, self.classify)
        self.assertEqual(s["runs"], {"bug": 2, "clean": 1})
        self.assertEqual(s["skipped_runs"], {"incomplete": 1, "leaky": 1})
        final = s["stages"]["final"]
        # One bug per case: a hit at either location finds it, counted once.
        self.assertEqual((final["bugs_found"], final["bug_runs"], final["recall"]), (2 - 1, 2, 0.5))
        self.assertEqual(s["stages"]["seat:gemini"]["recall"], 1.0)
        self.assertEqual(s["stages"]["seat:codex"]["recall"], 0.5)
        self.assertIsNone(s["stages"]["seat:grok"]["recall"])  # degraded, then out of quota
        self.assertEqual(s["seat_availability"]["grok"],
                         {"degraded": 1, "out_of_quota": 1, "absent": 1})
        self.assertEqual(s["stages"]["post_refutation"]["fp"], 1)  # the chair kill, unrefuted
        self.assertEqual(s["stages"]["union"]["fp_per_clean_run"], 1.0)
        self.assertEqual(s["co_discovery"]["multi"]["precision"], 1.0)
        self.assertEqual(s["refutation"], {"survived_tp": 1, "refuted_fp": 3})
        # Refuted findings are refutation's kills, not the chair's.
        self.assertEqual(s["chair"], {"killed_fp": 1})
        self.assertEqual(s["bug_detection_agreement"], 0.0)
        self.assertEqual(s["chair_cost_usd"], 4.5)
        self.assertEqual(s["minutes_per_bug_found"], 30.0)
        md = score.to_markdown({k: v for k, v in s.items() if k != "records"})
        self.assertIn("| final | 2 | 1 | 50% |", md)
        self.assertIn("| 1.00 |", md)  # FP per clean run is a count, not a percentage
        self.assertIn("30.0 min per bug", md)
        self.assertIn("1 with suspected answer-key leakage", md)

    def test_include_leaky_and_no_judge(self):
        s = score.score([BUG, CLEAN], self.root, score.window_classifier,
                        include_leaky=True, judged=False)
        self.assertEqual(s["runs"], {"bug": 3, "clean": 1})
        self.assertIsNone(s["stages"]["union"]["precision"])
        self.assertIsNone(s["stages"]["union"]["fp_per_clean_run"])
        self.assertIn("Judge off", score.to_markdown(s))

    def test_invalid_report_is_skipped(self):
        write(self.root / "lib-2" / "run-1" / "report.json", {"roster": None})
        s = score.score([BUG, CLEAN], self.root, self.classify)
        self.assertEqual(s["skipped_runs"]["invalid_report"], 1)

    def test_mixed_configs_warn(self):
        write(self.root / "lib-2" / "run-1" / "meta.json",
              {"complete": True, "config": {"model": "sonnet"}})
        md = score.to_markdown(score.score([BUG, CLEAN], self.root, self.classify))
        self.assertIn("mix configurations", md)


class PrepareTest(unittest.TestCase):
    def upstream(self, tmp: Path):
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
        case = {"id": "t-1", "kind": "bug", "repo": str(up), "base": base, "head": head,
                "fix": g("rev-parse", "HEAD"),
                "truth": [{"file": "src/a.py", "lines": [1, 1], "description": "d"}]}
        return case, g

    def test_fixture_is_leak_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            case, g = self.upstream(tmp)
            # A user's commit.gpgsign=true must not break fixture commits.
            signing = {"BRO_EVALS_CACHE": str(tmp / "cache"), "GIT_CONFIG_COUNT": "1",
                       "GIT_CONFIG_KEY_0": "commit.gpgsign", "GIT_CONFIG_VALUE_0": "true"}
            with mock.patch.dict(os.environ, signing):
                fx = prepare.build_fixture(case, force=False)
                self.assertEqual(prepare.build_fixture(case, force=False), fx)  # cached

                def f(*args):
                    return subprocess.run(["git", *args], cwd=fx, check=True,
                                          capture_output=True, text=True).stdout.strip()

                self.assertEqual(f("rev-list", "--all", "--count"), "2")
                self.assertEqual(f("remote"), "")
                self.assertEqual(f("branch", "--show-current"), "review")
                self.assertNotIn("secret", f("log", "--all", "--format=%s"))
                self.assertNotIn("t-1", str(fx))
                self.assertEqual((fx / "src" / "a.py").read_text(), "x = 2\n")
                self.assertFalse((fx / "gone.txt").exists())
                self.assertEqual(f("status", "--porcelain"), "")
                for ref, sha in (("base", case["base"]), ("review", case["head"])):
                    self.assertEqual(f("rev-parse", f"{ref}^{{tree}}"),
                                     g("rev-parse", f"{sha}^{{tree}}"), ref)

    def test_interrupted_rebuild_is_not_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            case, _ = self.upstream(tmp)
            with mock.patch.dict(os.environ, {"BRO_EVALS_CACHE": str(tmp / "cache")}):
                prepare.build_fixture(case, force=False)
                self.assertTrue(prepare.is_current(case))
                with mock.patch.object(prepare, "write_tree", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        prepare.build_fixture(case, force=True)
                self.assertFalse(prepare.is_current(case))


class RunTest(unittest.TestCase):
    def test_prompt(self):
        prompt = run.build_prompt(["codex", "grok"], Path("/out"))
        self.assertTrue(prompt.startswith("/council review --deep --base base --only codex,grok"))
        self.assertIn("/out/report.json", prompt)
        self.assertIn('"refutation_skipped"', prompt)
        self.assertNotIn("benchmark", prompt.lower().split("{")[0])

    def test_check_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertTrue(run.check_outputs(out, ["codex"]))
            write(out / "report.json", "{trunc")
            self.assertTrue(run.check_outputs(out, ["codex"]))
            write(out / "report.json", {"roster": roster(grok="out_of_quota"), "findings": [],
                                        "refutation_skipped": 0})
            problems = run.check_outputs(out, ["codex", "grok"])
            self.assertEqual(len(problems), 1)
            self.assertIn("codex is ok in the roster", problems[0])  # no sp file
            write(out / "sp" / "codex-find.json", {"findings": []})
            self.assertEqual(run.check_outputs(out, ["codex", "grok"]), [])

    def test_last_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = write(Path(tmp) / "t.jsonl", '{"type":"system"}\nnot json\n'
                      '{"type":"result","num_turns":40,"total_cost_usd":2.5,"is_error":false}\n')
            r = run.last_result(t)
            self.assertEqual((r["num_turns"], r["total_cost_usd"]), (40, 2.5))

    def test_timeout_kills_the_whole_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pidfile = tmp / "child.pid"
            # The child starts its own process group, like a backgrounded seat CLI.
            script = (f"python3 -c 'import os,time; os.setpgid(0,0); "
                      f"open(\"{pidfile}\",\"w\").write(str(os.getpid())); time.sleep(60)' & "
                      "sleep 60")
            started = time.time()
            code, timed_out = run.run_chair(["sh", "-c", script], tmp, 2,
                                            tmp / "o", tmp / "e", poll_s=0.2)
            self.assertTrue(timed_out)
            self.assertIsNone(code)
            self.assertLess(time.time() - started, 30)
            pid = int(pidfile.read_text())
            for _ in range(20):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(0.2)
            else:
                self.fail("the seat-like child outlived its run")

    def test_leak_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write(out / "sp" / "codex-find.json", {"claim": "see ../../repos/x and dddddddddd"})
            write(out / "transcript.jsonl", '{"type":"result"}')
            self.assertEqual(common.scan_for_leaks([out], common.leak_markers(BUG)),
                             ["dddddddddd"])
            self.assertEqual(common.scan_for_leaks([out / "transcript.jsonl"],
                                                   common.leak_markers(BUG)), [])

    def test_resume_respects_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs"
            args = Namespace(model="opus", seats=["codex"], permission_mode="auto",
                             plugin_dir=None, rerun=False, dry_run=False, keep_workdir=False,
                             timeout_min=1)
            final = runs / BUG["id"] / "run-1"
            with mock.patch.object(run, "RUNS_DIR", runs), \
                    mock.patch.object(run, "is_current", return_value=False):
                write(final / "meta.json", {"complete": True, "config": run.config_of(BUG, args)})
                self.assertEqual(run.run_one(BUG, 1, args), "skipped (complete)")
                args.model = "sonnet"
                self.assertIn("different config", run.run_one(BUG, 1, args))
                args.rerun = True
                self.assertIn("prepare.py", run.run_one(BUG, 1, args))  # would rerun
                write(final / "meta.json", {"complete": False})
                args.rerun = False
                self.assertIn("prepare.py", run.run_one(BUG, 1, args))  # incomplete: rerun


if __name__ == "__main__":
    unittest.main()
