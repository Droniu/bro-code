"""Tests for plugins/council/scripts/roster.py.

Run: python3 -m unittest discover tests
"""

import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "council" / "scripts" / "roster.py"
ALL = ("codex", "grok", "gemini", "claude")


def run(*args):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], capture_output=True, text=True)


class RosterTest(unittest.TestCase):
    def draw(self, *args):
        result = run(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_full_council_has_a_chair_each_and_yours_last(self):
        out = self.draw(*ALL)
        self.assertEqual(out.splitlines()[0].count(".-----."), 5)
        self.assertEqual(out.splitlines()[5].split(), [*ALL, "YOU"])
        self.assertNotIn("not here", out)

    def test_only_your_chair_is_marked(self):
        self.assertEqual(self.draw(*ALL).count("#####"), 1)

    def test_failed_seat_leaves_a_gap_in_its_place_with_the_reason(self):
        out = self.draw("codex", "gemini", "claude", "--empty", "grok=not signed in")
        self.assertEqual(out.splitlines()[0].count(".-----."), 4)
        self.assertEqual(out.splitlines()[5].split(), [*ALL, "YOU"])
        self.assertIn("grok is not here: not signed in", out)

    def test_seat_the_user_left_out_is_not_drawn(self):
        self.assertNotIn("grok", self.draw("codex", "gemini", "claude"))

    def test_plain_ascii_within_80_columns(self):
        reason = "quota\nexhausted, resets later " * 8
        for args in (ALL, ("claude", *(f"--empty={s}={reason}" for s in ALL[:3]))):
            out = self.draw(*args)
            self.assertTrue(out.isascii())
            self.assertLessEqual(max(map(len, out.splitlines())), 80)

    def test_bad_input_is_refused(self):
        for args in (["mistral"], ["--empty", "grok"], ["--empty", "grok= "], ["grok", "--empty", "grok=broken"]):
            with self.subTest(args=args):
                self.assertEqual(run(*args).returncode, 2)


if __name__ == "__main__":
    unittest.main()
