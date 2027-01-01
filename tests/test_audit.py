import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins/design-directions/scripts"
sys.path.insert(0, str(SCRIPTS))
import audit  # noqa: E402
import studio  # noqa: E402

PAGE = "<!doctype html><html><body>%s</body></html>" % ("x" * studio.MIN_BYTES)
FINDING = {"title": "Lost button", "where": "top right", "problem": "It is grey.", "cost": "People miss it.",
           "fix": "Make it blue.", "severity": "high"}


def verdict(name, v, findings=(), ideas=()):
    return {"name": name, "verdict": v, "why": "Because.", "keep": ["The logo"], "findings": list(findings),
            "ideas": list(ideas)}


class Cells(unittest.TestCase):
    def test_leave_builds_nothing(self):
        self.assertEqual(audit.cells("leave", studio.PROVIDERS, False, 0), [])

    def test_rework_covers_every_level_and_skill(self):
        full = audit.cells("rework", studio.PROVIDERS, False, 1)
        self.assertEqual(len(set(full)), 9)
        for p in studio.PROVIDERS:
            self.assertEqual({c[2] for c in full if c[0] == p}, set(studio.SKILLS))
        quick = audit.cells("rework", studio.PROVIDERS, True, 2)
        self.assertEqual({c[1] for c in quick}, set(audit.LEVELS))

    def test_polish_stays_polish(self):
        self.assertEqual([c[1] for c in audit.cells("polish", studio.PROVIDERS, False, 0)], ["polish"] * 3)


class ParseReview(unittest.TestCase):
    def test_accepts_prose_around_the_json_and_no_findings(self):
        text = "Here:\n```json\n%s\n```" % json.dumps({"screens": [verdict("home", "leave")]})
        self.assertEqual(audit.parse_review(text, ["home"], "x")[0]["verdict"], "leave")

    def test_rejects_gaps(self):
        bad = [[verdict("home", "great")], [verdict("other", "leave")], [verdict("home", "leave")] * 2,
               [verdict("home", "polish", [dict(FINDING, cost="")])],
               [verdict("home", "polish", [FINDING], [{"level": "huge", "pitch": "x"}])]]
        for screens in bad:
            with self.assertRaises(ValueError):
                audit.parse_review(json.dumps({"screens": screens}), ["home"], "x")


class Cli(unittest.TestCase):
    """screen → plan → build output → gallery → pick, with fakes for the models and Chrome."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.env = dict(os.environ, XDG_DATA_HOME=str(self.tmp / "data"), XDG_CACHE_HOME=str(self.tmp / "cache"))
        for name, s in studio.SKILLS.items():
            for f in s["read"] + s["review"]:
                p = self.tmp / "cache/oligarchy/design-skills" / ("%s-%s" % (name, s["sha"][:12])) / f
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("# " + name)
        self.rd = self.tmp / "run"
        self.rd.mkdir()
        (self.rd / "brief.md").write_text("A brief with {braces}")
        seats = {p: {"model": p + "-model", "effort": "high"} for p in studio.PROVIDERS}
        studio.save(self.rd / "run.json", {"slug": "demo", "kind": "audit", "pieces": ["ui"], "quick": True,
                                           "w": 1440, "h": 900, "roster": seats, "dropped": {}})
        (self.tmp / "s.png").write_bytes(b"png")
        for name in ("home", "list"):
            self.call("audit", "screen", self.rd, name, "--shot", self.tmp / "s.png", "--kind", "ui", "--purpose", "Look")

    def call(self, script, *args, code=0):
        r = subprocess.run([sys.executable, "-B", str(SCRIPTS / (script + ".py")), *map(str, args)], env=self.env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def findings(self, *screens):
        studio.save(self.rd / "findings.json", {"screens": list(screens)})

    def test_change_nothing_needs_no_mockups(self):
        self.findings(verdict("home", "leave"), verdict("list", "leave"))
        out = self.call("audit", "plan", self.rd)
        self.assertIn("nothing to build: home, list", out)
        self.assertIn("0 mockups", out)
        self.call("audit", "gallery", self.rd)
        self.assertEqual((self.rd / "audit.html").read_text().count("<p class=call>Change nothing"), 2)
        self.findings(verdict("home", "leave", [FINDING]), verdict("list", "leave"))
        self.call("audit", "gallery", self.rd)
        page = (self.rd / "audit.html").read_text()
        self.assertEqual((page.count("<p class=call>Change nothing"), page.count("<p class=call>Keep the design")), (1, 1))

    def test_a_change_without_a_finding_is_refused(self):
        self.findings(verdict("home", "rework"), verdict("list", "leave"))
        self.assertIn("that is a leave", self.call("audit", "plan", self.rd, code=1))

    def test_whole_round(self):
        # A live page also leaves a copy, which the redesigns start from.
        (self.rd / "screens/list/ui.html").write_text(PAGE)
        (self.rd / "screens/list/assets").mkdir()
        self.findings(verdict("home", "leave"),
                      verdict("list", "rework", [FINDING], [{"level": "stretch", "pitch": "Make it a map."}]))
        self.call("audit", "plan", self.rd)
        builds = studio.load(self.rd / "plan.json")
        self.assertEqual(sorted(b["label"] for b in builds), ["2A", "2B", "2C", "2D"])
        status = self.call("studio", "status", self.rd)
        self.assertEqual(status.count("not finished"), 3)  # an untouched copy is not a redesign
        self.assertIn("list-original ready", status)

        (self.rd / "shots").mkdir()
        for b in builds:
            d = self.rd / "builds" / b["id"]
            (self.rd / "shots" / (b["label"] + "-ui.png")).write_bytes(b"png")
            if not b.get("original"):
                prompt = (d / "prompt.md").read_text()
                self.assertIn("{braces}", prompt)
                self.assertIn("Make it blue.", prompt)
                self.assertEqual("Make it a map." in prompt, b["level"] == "stretch")
                (d / "changes.md").write_text("# Changes\n- Blue <button>\n")
        self.assertNotIn("not finished", self.call("studio", "status", self.rd))

        orig = next(b["label"] for b in builds if b.get("original"))
        others = [b["label"] for b in builds if not b.get("original")]
        studio.save(self.rd / "ranking.json", {"list": [{"version": x, "good": "Clear <b>"} for x in [orig] + others]})
        self.call("audit", "gallery", self.rd)
        page = (self.rd / "audit.html").read_text()
        self.assertIn("above every redesign", " ".join(page.split()))
        self.assertIn("Blue &lt;button&gt;", page)
        self.assertIn("Clear &lt;b&gt;", page)
        self.assertLess(page.index("Version " + others[0]), page.index("shots/%s-ui.png" % others[0]))
        for secret in list(studio.SKILLS) + ["codex", "gemini", "claude", "builds/"]:
            self.assertNotIn(secret, page)

        self.assertIn("keep it", self.call("studio", "pick", self.rd, orig))
        self.assertIn("original", self.call("studio", "stats"))
        self.assertIn("with", self.call("studio", "pick", self.rd, others[0].lower()))
        self.assertIn("for new directions", self.call("studio", "variants", self.rd, orig, code=1))

        studio.save(self.rd / "ranking.json", {"list": [{"version": "2Z"}]})
        self.assertIn("not ready", self.call("audit", "gallery", self.rd, code=1))

    def test_other_runs_are_refused(self):
        studio.save(self.rd / "run.json", {"slug": "demo"})
        self.assertIn("not an audit run", self.call("audit", "plan", self.rd, code=1))


if __name__ == "__main__":
    unittest.main()
