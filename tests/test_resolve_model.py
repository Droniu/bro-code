"""Tests for plugins/*/scripts/resolve_model.py against fixture catalogs.

Run: python3 -m unittest discover tests
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "plugins" / "council" / "scripts" / "resolve_model.py"

CODEX = {
    "models": [
        {"slug": "gpt-9.3-astra", "visibility": "list", "supported_reasoning_levels": [{"effort": "low"}, {"effort": "xhigh"}]},
        {"slug": "gpt-9.2-astra", "visibility": "list", "supported_reasoning_levels": [{"effort": "low"}]},
        {"slug": "gpt-9.10-sol", "visibility": "list", "supported_reasoning_levels": [{"effort": "high"}]},
        {"slug": "gpt-9.2-sol", "visibility": "list", "supported_reasoning_levels": [{"effort": "high"}]},
        {"slug": "gpt-reserve", "visibility": "hide", "supported_reasoning_levels": []},
        {"slug": "codex-auto-review", "visibility": "list", "supported_reasoning_levels": []},
    ]
}

GROK = """You are using XAI_API_KEY.

Default model: grok-7.6

Available models:
  - grok-7.20-0309-reasoning
  - grok-7.5
  * grok-7.6 (default)
  - grok-7.7
  - grok-imagine-video-1.5
"""

GEMINI = """Fetching available models...
gemini-8-neon-high\tGemini Neon (High)
gemini-8-neon-low\tGemini Neon (Low)
gemini-7-neon-low\tGemini Neon (Low)
gemini-8-carbon-medium\tGemini Carbon (Medium)
gemini-helium-xhigh\tGemini Helium (XHigh)
gemini-pro-orchestrator\tOrchestrator
claude-opus-9-9-high\tClaude Opus (High)
"""


class ResolveModel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "codex").mkdir()
        (d / "codex" / "models_cache.json").write_text(json.dumps(CODEX))
        (d / "grok.txt").write_text(GROK)
        (d / "gemini.txt").write_text(GEMINI)
        self.dir = d
        self.env = {**os.environ, "CODEX_HOME": str(d / "codex"), "XDG_CONFIG_HOME": str(d / "xdg")}
        self.env.pop("BRO_CODE_MODELS", None)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args, config=None):
        cmd = [sys.executable, str(SCRIPT), "--catalog", f"grok={self.dir / 'grok.txt'}",
               "--catalog", f"gemini={self.dir / 'gemini.txt'}", *args]
        if config is not None:
            path = self.dir / "models.json"
            path.write_text(json.dumps(config))
            cmd += ["--config", str(path)]
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env)
        return p.returncode, (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr

    def test_builtin_defaults(self):
        code, out, _ = self.run_script("--all")
        self.assertEqual(code, 0)
        self.assertEqual(out["codex"]["model"], "gpt-9.10-sol")  # 9.10 > 9.2: numeric, not lexical
        self.assertEqual(out["grok"]["model"], "grok-7.7")  # newest, not the CLI's marked default
        self.assertEqual(out["gemini"]["model"], "gemini-8-neon")
        self.assertEqual(out["gemini"]["efforts"], ["low", "high"])
        self.assertEqual(out["claude"]["model"], "opus")
        self.assertTrue(all(v["source"] == "built-in default" for v in out.values()))

    def test_nicknames_infer_provider(self):
        cases = {"astra": ("codex", "gpt-9.3-astra"), "neon": ("gemini", "gemini-8-neon"),
                 "helium": ("gemini", "gemini-helium"), "grok": ("grok", "grok-7.7"),
                 "gpt-9.2 astra": ("codex", "gpt-9.2-astra"), "sonnet": ("claude", "sonnet")}
        for sel, (provider, model) in cases.items():
            code, out, _ = self.run_script(sel)
            self.assertEqual((code, out["provider"], out["model"]), (0, provider, model), sel)

    def test_exact_and_unknown(self):
        self.assertEqual(self.run_script("grok-7.5")[1]["model"], "grok-7.5")
        self.assertEqual(self.run_script("gemini-pro-orchestrator")[1]["efforts"], None)
        for sel in ("argon", "reserve", "grok-7.20-0309-reasoning-x"):
            code, out, _ = self.run_script(sel)
            self.assertEqual(code, 2, sel)
            self.assertIn("error", out)

    def test_gemini_never_returns_claude(self):
        code, out, _ = self.run_script("--provider", "gemini", "opus")
        self.assertEqual(code, 2)

    def test_claude_pin_note(self):
        code, out, _ = self.run_script("opus 4.8")
        self.assertEqual((out["provider"], out["model"]), ("claude", "opus"))
        self.assertIn("note", out)

    def test_config_precedence(self):
        cfg = {"codex": "latest:astra", "gemini": {"model": "latest:carbon", "effort": "high"}}
        _, out, _ = self.run_script("--all", config=cfg)
        self.assertEqual(out["codex"]["model"], "gpt-9.3-astra")
        self.assertEqual((out["gemini"]["model"], out["gemini"]["effort"]), ("gemini-8-carbon", "high"))
        self.assertEqual(out["grok"]["source"], "built-in default")
        _, out, _ = self.run_script("--provider", "codex", "sol", config=cfg)
        self.assertEqual((out["model"], out["source"]), ("gpt-9.10-sol", "argument"))

    def test_config_from_xdg(self):
        (self.dir / "xdg" / "bro-code").mkdir(parents=True)
        (self.dir / "xdg" / "bro-code" / "models.json").write_text('{"codex": "astra"}')
        _, out, _ = self.run_script("--provider", "codex")
        self.assertEqual(out["model"], "gpt-9.3-astra")

    def test_bad_config(self):
        for cfg in ({"openai": "x"}, {"codex": {"model": "sol", "effort": "insane"}}, {"codex": {"modle": "sol"}}):
            code, _, err = self.run_script("--provider", "codex", config=cfg)
            self.assertEqual(code, 1, cfg)
            self.assertTrue(err)
        code, out, _ = self.run_script("--provider", "codex", config={"codex": "argon"})
        self.assertEqual((code, out["selector"]), (2, "argon"))

    def test_set_unset_show(self):
        cfg = self.dir / "edit.json"
        base = [sys.executable, str(SCRIPT), "--catalog", f"grok={self.dir / 'grok.txt'}",
                "--catalog", f"gemini={self.dir / 'gemini.txt'}", "--config", str(cfg)]

        def call(*args):
            p = subprocess.run([*base, *args], capture_output=True, text=True, env=self.env)
            return p.returncode, json.loads(p.stdout) if p.stdout.strip() else None

        code, out = call("--show")
        self.assertEqual((code, out["config_exists"], out["seats"]["codex"]["source"]), (0, False, "built-in default"))

        code, out = call("--set", "codex=astra", "--set", "gemini.effort=high", "--set", "grok=grok-7.5")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(cfg.read_text()),
                         {"codex": "latest:astra", "gemini": {"effort": "high"}, "grok": "grok-7.5"})
        self.assertEqual(out["seats"]["codex"]["model"], "gpt-9.3-astra")
        self.assertEqual(out["seats"]["gemini"]["effort"], "high")

        before = cfg.read_text()
        self.assertEqual(call("--set", "codex=argon")[0], 2)  # unknown model: refused, file untouched
        self.assertEqual(call("--set", "codex.effort=insane")[0], 1)
        self.assertEqual(cfg.read_text(), before)

        call("--unset", "gemini.effort", "--unset", "grok")
        self.assertEqual(json.loads(cfg.read_text()), {"codex": "latest:astra"})

    def test_missing_codex_catalog(self):
        self.env["CODEX_HOME"] = str(self.dir / "nowhere")
        code, out, _ = self.run_script("--provider", "codex")
        self.assertEqual(code, 2)
        self.assertIn("no codex catalog", out["error"])


if __name__ == "__main__":
    unittest.main()
