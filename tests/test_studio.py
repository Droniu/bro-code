"""Tests for plugins/design-directions/scripts/studio.py. No model calls, no network.

Run: python3 -m unittest discover tests
"""

import collections
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "design-directions" / "scripts" / "studio.py"
spec = importlib.util.spec_from_file_location("studio", SCRIPT)
studio = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(studio)

PAGE = "<!doctype html><html><body>" + "x" * studio.MIN_BYTES + "</body></html>"


def idea(n):
    return {k: "%s %s" % (k, n) for k in studio.IDEA_FIELDS}


class Assign(unittest.TestCase):
    def counts(self, per, roster=("claude", "codex", "gemini")):
        cells = studio.assign(list(roster), per, list(studio.SKILLS))
        return cells, collections.Counter(s for _, _, s in cells), collections.Counter((p, s) for p, _, s in cells)

    def test_full_grid_covers_every_pairing_twice(self):
        cells, _, pairs = self.counts(6)
        self.assertEqual(len(cells), 18)
        self.assertEqual(set(pairs.values()), {2})
        self.assertEqual(len(pairs), 9)

    def test_quick_uses_each_skill_twice(self):
        cells, skills, pairs = self.counts(2)
        self.assertEqual(len(cells), 6)
        self.assertEqual(set(skills.values()), {2})
        self.assertEqual(set(pairs.values()), {1})


class Registers(unittest.TestCase):
    def spread(self, per):
        cfg = {"per_provider": per, "roster": dict.fromkeys(studio.PROVIDERS)}
        cells = studio.assign(studio.PROVIDERS, per, list(studio.SKILLS))
        loud = {p: studio.registers(cfg, p) for p in studio.PROVIDERS}
        return collections.Counter((loud[p][n], s) for p, n, s in cells)

    def test_full_run_mixes_volume_with_every_skill_evenly(self):
        pairs = self.spread(6)
        self.assertEqual((len(pairs), set(pairs.values())), (9, {2}))

    def test_quick_run_has_two_of_each_volume_with_different_skills(self):
        pairs = self.spread(2)
        self.assertEqual(set(pairs.values()), {1})
        self.assertEqual(set(collections.Counter(r for r, _ in pairs).values()), {2})


class CheckBuild(unittest.TestCase):
    def test_needs_both_pieces_and_notes_missing_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "builds/x"
            d.mkdir(parents=True)
            studio.save(Path(tmp) / "run.json", {})
            (d / "lead.html").write_text(PAGE.replace("<body>", '<body><img src="assets/a%20b.jpg"><img src="assets/c.jpg">'))
            self.assertIn("ui.html", studio.check_build(d)[0])
            (d / "ui.html").write_text(PAGE)
            (d / "assets").mkdir()
            (d / "assets/a b.jpg").write_text("x")
            self.assertEqual(studio.check_build(d), (None, ["lead.html uses missing assets/c.jpg"]))


class ParseIdeas(unittest.TestCase):
    def test_reads_json_inside_prose_and_fences(self):
        text = "Sure {not json}\n```json\n%s\n```" % json.dumps({"ideas": [idea(1), idea(2)]})
        self.assertEqual(studio.parse_ideas(text, 2, "x"), [idea(1), idea(2)])

    def test_incomplete_ideas_do_not_count(self):
        bad = dict(idea(2), signature=" ")
        with self.assertRaises(ValueError):
            studio.parse_ideas(json.dumps({"ideas": [idea(1), bad]}), 2, "x")


class CheckHtml(unittest.TestCase):
    def check(self, text):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "index.html"
            p.write_text(text)
            return studio.check_html(p)

    def test_truncated_file_is_a_problem(self):
        self.assertIn("incomplete", self.check(PAGE.replace("</html>", ""))[0])

    def test_outside_assets_are_noted_and_google_fonts_are_not(self):
        page = PAGE.replace("<body>", '<link href="https://fonts.googleapis.com/css2?family=Rubik">'
                                      '<body><img src="https://example.com/a.png">')
        self.assertEqual(self.check(page), (None, ["refers to example.com"]))


class Run(unittest.TestCase):
    def test_a_leftover_child_holding_the_output_does_not_block(self):
        start = time.monotonic()
        code, out, _ = studio.run(["sh", "-c", "sleep 30 & cat; exit 3"], ".", "hi", timeout=20)
        self.assertEqual((code, out), (3, "hi"))
        self.assertLess(time.monotonic() - start, 10)

    def test_until_ends_a_run_that_finished_its_work_but_hangs(self):
        with tempfile.TemporaryDirectory() as tmp:
            shot = Path(tmp) / "a.png"
            start = time.monotonic()
            code, _, _ = studio.run(["sh", "-c", "printf 'dataIEND1234' > a.png; sleep 30"], tmp, timeout=20,
                                    until=lambda: studio.png_done(shot))
            self.assertEqual(code, 0)
            self.assertLess(time.monotonic() - start, 10)

    def test_stopping_the_script_stops_the_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = ("import sys; sys.path.insert(0, sys.argv[1]); import studio; studio.stop_children_when_stopped()\n"
                    "import concurrent.futures as cf\n"
                    "with cf.ThreadPoolExecutor() as p: p.submit(studio.run, ['sh', '-c', 'echo $$ > pid; sleep 60'], sys.argv[2])")
            p = subprocess.Popen([sys.executable, "-B", "-c", code, str(SCRIPT.parent), tmp])
            pid = Path(tmp) / "pid"
            for _ in range(100):
                if pid.exists() and pid.read_text().strip():
                    break
                time.sleep(0.05)
            p.terminate()
            self.assertEqual(p.wait(5), 143)
            time.sleep(0.2)
            state = subprocess.run(["ps", "-o", "stat=", "-p", pid.read_text().strip()], capture_output=True, text=True).stdout
            self.assertIn(state.strip()[:1], ("", "Z"))

    def test_timeout_is_reported(self):
        self.assertEqual(studio.run(["sleep", "30"], ".", timeout=0.2)[0], 124)


class Effort(unittest.TestCase):
    def test_nearest_level_not_the_highest(self):
        codex = ["low", "medium", "high", "xhigh", "ultra"]
        for want, efforts, got in (("minimal", codex, "low"), ("max", codex, "xhigh"), ("none", ["high", "xhigh"], "high"),
                                   ("medium", codex, "medium"), ("high", [], None)):
            self.assertEqual(studio.pick_effort({"provider": "codex", "effort": want, "efforts": efforts}), got)
        self.assertEqual(studio.pick_effort({"provider": "claude", "effort": "ultra", "efforts": None}), "max")


class Prompts(unittest.TestCase):
    def test_braces_in_the_brief_and_idea_survive(self):
        with tempfile.TemporaryDirectory() as d:
            rd = Path(d)
            (rd / "brief.md").write_text("Show {name} and {0}")
            self.assertIn("Show {name} and {0}", studio.ideas_prompt(rd, ["lowkey", "loud"]))


class Cli(unittest.TestCase):
    """plan → shoot output → gallery → pick → variants → stats, with fakes for the slow parts."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, XDG_DATA_HOME=str(self.tmp / "data"), XDG_CACHE_HOME=str(self.tmp / "cache"))
        for name, s in studio.SKILLS.items():  # pre-filled cache, so nothing is fetched
            for f in s["read"] + s["review"]:
                p = self.tmp / "cache/oligarchy/design-skills" / ("%s-%s" % (name, s["sha"][:12])) / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("# " + name)
        self.run_dir = self.tmp / "run"
        (self.run_dir / "ideas").mkdir(parents=True)
        (self.run_dir / "brief.md").write_text("A brief")
        seats = {p: {"model": p + "-model", "effort": "high"} for p in studio.PROVIDERS}
        studio.save(self.run_dir / "run.json", {"slug": "demo", "w": 390, "h": 844, "lead_w": 1440, "lead_h": 900, "per_provider": 2,
                                                "roster": seats, "dropped": {}})
        for p in studio.PROVIDERS:
            studio.save(self.run_dir / "ideas" / (p + ".json"), {"ideas": [idea(p + "1"), idea(p + "2")]})

    def studio(self, *args, code=0):
        r = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def finish(self):
        builds = studio.load(self.run_dir / "plan.json")
        (self.run_dir / "shots").mkdir(exist_ok=True)
        for b in builds:
            for piece in studio.PIECES:
                (self.run_dir / "builds" / b["id"] / (piece + ".html")).write_text(PAGE)
                (self.run_dir / "shots" / ("%s-%s.png" % (b["label"], piece))).write_bytes(b"png")
        return builds

    def test_whole_round(self):
        run = str(self.run_dir)
        self.assertEqual(self.studio("plan", run).count("prompt.md"), 2)  # only Claude's are handed out
        builds = self.finish()
        self.assertEqual(sorted(b["label"] for b in builds), list("ABCDEF"))
        gemini = next(b for b in builds if b["provider"] == "gemini")
        self.assertIn("no shell", (self.run_dir / "builds" / gemini["id"] / "prompt.md").read_text())

        studio.save(self.run_dir / "shortlist.json", ["B", "A", "D"])
        self.studio("gallery", run)
        page = (self.run_dir / "gallery.html").read_text()
        self.assertIn("Show the other 3", page)
        self.assertLess(page.index("<b>B</b>"), page.index("<b>A</b>"))
        for secret in list(studio.SKILLS) + ["codex-model", "builds/"]:
            self.assertNotIn(secret, page)

        self.studio("pick", run, "a")
        self.assertIn(builds[0]["skill"] if builds[0]["label"] == "B" else "with", self.studio("pick", run, "B"))
        self.assertIn("1 runs", self.studio("stats"))  # the second pick replaced the first

        self.studio("variants", run, "B", "--note", "more fish")
        variants = [b for b in studio.load(self.run_dir / "plan.json") if b["round"] == 2]
        self.assertEqual([b["label"] for b in variants], ["B1", "B2", "B3"])
        d = self.run_dir / "builds" / variants[0]["id"]
        self.assertIn("more fish", (d / "prompt.md").read_text())
        self.assertEqual((d / "picked-ui.html").read_text(), PAGE)
        self.finish()
        self.studio("gallery", run)
        self.assertEqual((self.run_dir / "gallery.html").read_text().count("<figure>"), 4)

    def test_init_drops_gemini_when_its_model_list_is_unreadable(self):
        bins = self.tmp / "bin"
        bins.mkdir()
        (bins / "agy").write_text("#!/bin/sh\nexit 1\n")
        (bins / "agy").chmod(0o755)
        self.env["PATH"] = "%s%s%s" % (bins, os.pathsep, self.env["PATH"])
        out = self.studio("init", "demo", "--viewport", "390x844", "--only", "claude,gemini")
        self.assertIn("not running: gemini", out)
        self.assertIn("claude opus", out)

    def test_a_model_without_ideas_can_be_left_out(self):
        run, before = str(self.run_dir), studio.load(self.run_dir / "run.json")
        (self.run_dir / "ideas/gemini.json").unlink()
        self.assertIn("--without gemini", self.studio("plan", run, code=1))
        self.assertIn("4 directions", self.studio("plan", run, "--without", "gemini"))
        for b in studio.load(self.run_dir / "plan.json"):
            n = int(b["id"][-1]) - 1
            self.assertEqual(b["register"], studio.registers(before, b["provider"])[n])
        self.assertNotIn("gemini", studio.load(self.run_dir / "run.json")["roster"])

    def test_ideas_of_the_wrong_shape_are_named(self):
        (self.run_dir / "ideas/claude.json").write_text(json.dumps([idea("x")]))
        self.assertIn("claude.json gave no ideas", self.studio("plan", str(self.run_dir), code=1))

    def test_variants_can_borrow_from_another_direction(self):
        run = str(self.run_dir)
        self.studio("plan", run)
        self.finish()
        self.studio("variants", run, "B", "--with", "B", code=1)
        self.studio("variants", run, "B", "--with", "D", "--note", "B's hero with D's UI")
        d = next(b for b in studio.load(self.run_dir / "plan.json") if b["label"] == "B1")
        self.assertTrue((self.run_dir / "builds" / d["id"] / "other-ui.html").exists())
        self.assertIn("other-ui.html", (self.run_dir / "builds" / d["id"] / "prompt.md").read_text())

    def test_replanning_is_refused(self):
        self.studio("plan", str(self.run_dir))
        self.assertIn("already planned", self.studio("plan", str(self.run_dir), code=1))

    def test_shortlist_with_an_unknown_letter_is_refused(self):
        self.studio("plan", str(self.run_dir))
        self.finish()
        studio.save(self.run_dir / "shortlist.json", ["Z"])
        self.assertIn("not ready: Z", self.studio("gallery", str(self.run_dir), code=1))


if __name__ == "__main__":
    unittest.main()
