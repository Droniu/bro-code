#!/usr/bin/env python3
"""Resolve a model selector to a concrete slug for council / consult.

Shared by the council and consult plugins; the two copies must stay
byte-identical (CI checks this). Standard library only.

Selectors
  <exact-slug>        e.g. gpt-6.2-sol, grok-4.7, gemini-4-neon
  latest:<family>     newest version of a family, e.g. latest:astra
  <family>            same as latest:<family>, e.g. "astra", "neon", "grok"
  opus|sonnet|haiku|fable   Claude aliases (the Agent tool resolves the version)

Where the selector comes from, first match wins:
  1. the SELECTOR argument (what the user typed)
  2. the user's config file, see --config
  3. the built-in default below

Catalogs are read from files, not by running the CLIs, because `grok` may be a
shell function a subprocess cannot see:
  codex   ~/.codex/models_cache.json (read automatically; $CODEX_HOME honoured)
  grok    --catalog grok=FILE    with the output of `grok models`
  gemini  --catalog gemini=FILE  with the output of `agy models`

Output: one JSON object on stdout (with --all: an object keyed by provider).
Exit 0 resolved, 2 unresolved (JSON on stdout carries "error" and candidates),
1 usage or config error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

PROVIDERS = ("codex", "grok", "gemini", "claude")

# Built-in defaults: selectors, never pinned slugs, so they follow each
# provider's catalog as new versions ship.
BUILTIN = {
    "codex": "latest:sol",
    "grok": "latest:grok",
    "gemini": "latest:neon",
    "claude": "opus",
}

CLAUDE_ALIASES = ("opus", "sonnet", "haiku", "fable")
EFFORTS = ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")

# <prefix>[-<version>][-<family>] -- anything with more parts (dated snapshots,
# "-reasoning", "-orchestrator", "imagine-video-1.5") is not a family member.
SLUG_RE = re.compile(r"^(?P<pre>[a-z]+)(?:-(?P<ver>\d+(?:\.\d+)*))?(?:-(?P<fam>[a-z]+))?$")
CATALOG_LINE_RE = re.compile(r"^[\s*-]*([a-z0-9][a-z0-9._-]*[a-z0-9])\b(.*)$")


class Unresolved(Exception):
    def __init__(self, message: str, candidates: list[str] | None = None):
        super().__init__(message)
        self.candidates = candidates or []


# ---------------------------------------------------------------- catalogs


def codex_catalog() -> dict:
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    path = home / "models_cache.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for m in data.get("models", []):
        slug = m.get("slug")
        if not slug or m.get("visibility") == "hide":
            continue
        levels = [lvl.get("effort") for lvl in m.get("supported_reasoning_levels") or [] if lvl.get("effort")]
        out[slug] = {"efforts": levels or None}
    return out


def text_catalog(path: str, provider: str) -> tuple[dict, str | None]:
    """Parse `grok models` / `agy models` output. Returns (models, cli_default)."""
    models: dict = {}
    default = None
    for line in Path(path).read_text().splitlines():
        m = CATALOG_LINE_RE.match(line)
        if not m:
            continue
        slug, rest = m.group(1), m.group(2)
        if "." in slug and not re.search(r"\d\.\d", slug):
            continue  # prose such as "e.g." rather than a slug
        if "(default)" in rest:
            default = slug
        if provider == "gemini":
            base, _, suffix = slug.rpartition("-")
            if base and suffix in EFFORTS:
                models.setdefault(base, {"efforts": []})["efforts"].append(suffix)
                continue
            models.setdefault(slug, {"efforts": None})
        else:
            models.setdefault(slug, {"efforts": None})
    if provider == "gemini":
        for info in models.values():
            if info["efforts"]:
                info["efforts"].sort(key=EFFORTS.index)
    return models, default


# --------------------------------------------------------------- resolving


def version_key(ver: str | None) -> tuple:
    return tuple(int(p) for p in ver.split(".")) if ver else (-1,)


def family_members(catalog: dict, family: str) -> list[tuple[tuple, str]]:
    members = []
    for slug in catalog:
        m = SLUG_RE.match(slug)
        if not m:
            continue
        fam, pre = m.group("fam"), m.group("pre")
        if fam == family or (fam is None and pre == family):
            members.append((version_key(m.group("ver")), slug))
    return sorted(members, reverse=True)


def normalize(selector: str) -> str:
    return re.sub(r"\s+", "-", selector.strip().lower())


def resolve_in(provider: str, selector: str, catalogs: dict) -> dict:
    selector = normalize(selector)
    if provider == "claude":
        name = selector.removeprefix("latest:")
        if name in ("claude", ""):
            name = BUILTIN["claude"]
        m = re.match(r"^(?:claude-)?(opus|sonnet|haiku|fable)\b(.*)$", name)
        if not m:
            raise Unresolved(f"'{selector}' is not a Claude model", list(CLAUDE_ALIASES))
        out = {"model": m.group(1), "efforts": None}
        if m.group(2):
            out["note"] = f"'{selector}' can't be pinned; the '{m.group(1)}' alias runs its current version"
        return out

    catalog = catalogs.get(provider)
    if not catalog:
        raise Unresolved(f"no {provider} catalog available")

    if selector in catalog:
        return {"model": selector, "efforts": catalog[selector]["efforts"]}

    family = selector.removeprefix("latest:")
    if family == provider:
        family = normalize(BUILTIN[provider]).removeprefix("latest:")
    members = family_members(catalog, family)
    if not members:
        raise Unresolved(f"no {provider} model matches '{selector}'", sorted(catalog))
    slug = members[0][1]
    return {"model": slug, "efforts": catalog[slug]["efforts"]}


def infer_provider(selector: str, catalogs: dict) -> str:
    s = normalize(selector)
    if s in PROVIDERS:
        return s
    if re.match(r"^(?:latest:)?(?:claude-)?(opus|sonnet|haiku|fable)\b", s):
        return "claude"
    hits = []
    for provider in ("codex", "grok", "gemini"):
        try:
            resolve_in(provider, s, catalogs)
            hits.append(provider)
        except Unresolved:
            pass
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise Unresolved(f"no installed provider has a model matching '{selector}'")
    raise Unresolved(f"'{selector}' matches several providers; name one", hits)


# ------------------------------------------------------------------ config


def config_path(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("BRO_CODE_MODELS")
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "bro-code" / "models.json"


def load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text())
    except ValueError as e:
        sys.exit(f"resolve_model: {path} is not valid JSON: {e}")
    if not isinstance(raw, dict):
        sys.exit(f"resolve_model: {path} must hold a JSON object")
    cfg = {}
    for key, val in raw.items():
        if key.startswith("$") or key.startswith("_"):
            continue  # "$schema", "_comment"
        if key not in PROVIDERS:
            sys.exit(f"resolve_model: unknown provider '{key}' in {path} (expected one of {', '.join(PROVIDERS)})")
        if isinstance(val, str):
            val = {"model": val}
        if not isinstance(val, dict) or set(val) - {"model", "effort"}:
            sys.exit(f"resolve_model: '{key}' in {path} must be a string or {{\"model\": ..., \"effort\": ...}}")
        if "effort" in val and val["effort"] not in EFFORTS:
            sys.exit(f"resolve_model: '{key}.effort' in {path} must be one of {', '.join(EFFORTS)}")
        cfg[key] = val
    return cfg


# -------------------------------------------------------------------- main


def resolve(provider: str | None, selector: str | None, catalogs: dict, cfg: dict, cfg_file: Path) -> dict:
    if selector:
        provider = provider or infer_provider(selector, catalogs)
        source = "argument"
    elif provider is None:
        raise Unresolved("name a model or --provider")
    elif cfg.get(provider, {}).get("model"):
        selector, source = cfg[provider]["model"], f"config ({cfg_file})"
    else:
        selector, source = BUILTIN[provider], "built-in default"

    out = {"provider": provider, "selector": selector, "source": source}
    try:
        out.update(resolve_in(provider, selector, catalogs))
    except Unresolved as e:
        e.context = {"provider": provider, "selector": selector, "source": source}
        raise
    if cfg.get(provider, {}).get("effort"):
        out["effort"] = cfg[provider]["effort"]
        out["effort_source"] = f"config ({cfg_file})"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("selector", nargs="?", help="model the user named; omit for the default")
    ap.add_argument("--provider", choices=PROVIDERS)
    ap.add_argument("--all", action="store_true", help="resolve the default for every provider with a catalog")
    ap.add_argument("--catalog", action="append", default=[], metavar="PROVIDER=FILE")
    ap.add_argument("--config", help="config file (default: $BRO_CODE_MODELS, else $XDG_CONFIG_HOME/bro-code/models.json)")
    args = ap.parse_args()

    catalogs: dict = {"codex": codex_catalog()}
    cli_defaults: dict = {}
    for spec in args.catalog:
        name, _, path = spec.partition("=")
        if name not in ("codex", "grok", "gemini") or not path:
            ap.error(f"--catalog wants codex=FILE, grok=FILE or gemini=FILE, got '{spec}'")
        if name == "codex":
            data = json.loads(Path(path).read_text())
            catalogs["codex"] = {
                m["slug"]: {"efforts": [lvl["effort"] for lvl in m.get("supported_reasoning_levels") or []] or None}
                for m in data.get("models", []) if m.get("slug") and m.get("visibility") != "hide"
            }
        else:
            catalogs[name], cli_defaults[name] = text_catalog(path, name)

    cfg_file = config_path(args.config)
    cfg = load_config(cfg_file)

    def run(provider, selector):
        try:
            return resolve(provider, selector, catalogs, cfg, cfg_file)
        except Unresolved as e:
            out = getattr(e, "context", None) or {"provider": provider, "selector": selector}
            out["error"] = str(e)
            if e.candidates:
                out["candidates"] = e.candidates
            if provider in cli_defaults and cli_defaults[provider]:
                out["cli_default"] = cli_defaults[provider]
            return out

    if args.all:
        wanted = [p for p in PROVIDERS if p == "claude" or catalogs.get(p)]
        result = {p: run(p, None) for p in wanted}
        print(json.dumps(result, indent=2))
        return 2 if any("error" in r for r in result.values()) else 0

    result = run(args.provider, args.selector)
    print(json.dumps(result, indent=2))
    return 2 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
