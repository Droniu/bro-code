#!/usr/bin/env python3
"""Resolve a model selector to a concrete slug for council / consult.

Shared by the council, consult and design plugins; the copies must stay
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

Saved defaults (the config file; nobody has to edit JSON by hand)
  --show                          effective default per provider, and where it came from
  --set codex=astra               save a model default (checked against the catalog first)
  --set gemini.effort=high        save an effort default
  --unset codex | codex.effort    remove a saved default
Edits apply in the order given, all or none. A save prints what --show prints,
plus "notes" when it could not save exactly what was asked.

Output: one JSON object on stdout (with --all: an object keyed by provider).
Exit 0 resolved or saved, 2 unresolved or refused (JSON on stdout carries
"error" and candidates), 1 usage or config error. A save exits 0 even when
another provider's entry in the printed result has an "error".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: saves are still atomic, but not serialized
    fcntl = None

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
    return codex_models(data)


def codex_models(data) -> dict:
    """Read Codex's own cache format, skipping whatever does not look like it."""
    models = data.get("models") if isinstance(data, dict) else None
    out = {}
    for m in models if isinstance(models, list) else []:
        slug = m.get("slug") if isinstance(m, dict) else None
        if not slug or not isinstance(slug, str) or m.get("visibility") == "hide":
            continue
        levels = m.get("supported_reasoning_levels")
        names = [lvl.get("effort") for lvl in levels if isinstance(lvl, dict)] if isinstance(levels, list) else []
        out[slug] = {"efforts": sort_efforts([n for n in names if n and isinstance(n, str)])}
    return out


def sort_efforts(levels: list[str]) -> list[str] | None:
    return sorted(levels, key=lambda e: EFFORTS.index(e) if e in EFFORTS else len(EFFORTS)) or None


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
            if slug.startswith("claude-"):
                continue  # agy also serves Claude; those are never a Gemini seat
            base, _, suffix = slug.rpartition("-")
            if base and suffix in EFFORTS:
                info = models.setdefault(base, {"efforts": None})
                info["efforts"] = (info["efforts"] or []) + [suffix]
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
        if name == "claude":
            name = BUILTIN["claude"]
        m = re.match(r"^(?:claude-)?(opus|sonnet|haiku|fable)\b(.*)$", name)
        if not m:
            raise Unresolved(f"'{selector}' is not a Claude model", list(CLAUDE_ALIASES))
        out = {"model": m.group(1), "efforts": None, "match": "exact"}
        if m.group(2):
            out["note"] = f"'{selector}' can't be pinned; the '{m.group(1)}' alias runs its current version"
        return out

    catalog = catalogs.get(provider)
    if not catalog:
        if provider != "codex" and provider in catalogs:
            raise Unresolved(f"the {provider} model list is empty (signed out or offline?)")
        raise Unresolved(f"no {provider} catalog available")  # the skills match this text for codex

    if selector in catalog:
        return {"model": selector, "efforts": catalog[selector]["efforts"], "match": "exact"}

    base, _, suffix = selector.rpartition("-")
    if provider == "gemini" and suffix in EFFORTS and base in catalog:
        # `agy models` prints one slug per effort; the seat takes the bare slug plus --effort
        if suffix not in (catalog[base]["efforts"] or []):
            raise Unresolved(f"gemini lists '{base}' but not with effort '{suffix}'", sorted(catalog))
        return {"model": base, "efforts": catalog[base]["efforts"], "match": "exact", "slug_effort": suffix}

    family = selector.removeprefix("latest:")
    if selector == provider or (family == provider and not family_members(catalog, family)):
        family = normalize(BUILTIN[provider]).removeprefix("latest:")
    members = family_members(catalog, family)
    if not members:
        raise Unresolved(f"no {provider} model matches '{selector}'", sorted(catalog))
    slug = members[0][1]
    return {"model": slug, "efforts": catalog[slug]["efforts"], "match": "family"}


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
    # BRO_CODE_MODELS and bro-code/ are the names from before the rename.
    env = os.environ.get("OLIGARCHY_MODELS") or os.environ.get("BRO_CODE_MODELS")
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = base / "oligarchy" / "models.json"
    legacy = base / "bro-code" / "models.json"
    return legacy if legacy.is_file() and not path.exists() else path


def load_raw(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text())
    except ValueError as e:
        sys.exit(f"resolve_model: {path} is not valid JSON: {e}")
    if not isinstance(raw, dict):
        sys.exit(f"resolve_model: {path} must hold a JSON object")
    return raw


def load_config(path: Path) -> dict:
    return check_config(load_raw(path), path)


def check_config(raw: dict, path: Path) -> dict:
    cfg = {}
    for key, val in raw.items():
        if key.startswith("$") or key.startswith("_"):
            continue  # "$schema", "_comment"
        if key not in PROVIDERS:
            sys.exit(f"resolve_model: unknown provider '{key}' in {path} (expected one of {', '.join(PROVIDERS)})")
        if not isinstance(val, dict):
            val = {"model": val}
        if "model" in val and not (isinstance(val["model"], str) and val["model"].strip()):
            sys.exit(f"resolve_model: '{key}' in {path} has a model that is not a name; "
                     f"fix it with --set {key}=MODEL or --unset {key}")
        if set(val) - {"model", "effort"}:
            sys.exit(f"resolve_model: '{key}' in {path} must be a string or {{\"model\": ..., \"effort\": ...}}")
        if "effort" in val and val["effort"] not in EFFORTS:
            sys.exit(f"resolve_model: '{key}.effort' in {path} must be one of {', '.join(EFFORTS)}")
        cfg[key] = val
    return cfg


@contextmanager
def locked(folder: Path):
    """One save at a time. Locks the folder itself, so no lock file is left behind."""
    fd = None
    if fcntl:
        try:
            fd = os.open(folder, os.O_RDONLY)
            fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError:
            pass  # unreadable folder, or a network filesystem without locks: save anyway
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)


def write_atomic(path: Path, text: str) -> None:
    """Replace the file in one step, so a failed write leaves the old one alone."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def edit_config(path: Path, edits: list[tuple[str, str]], catalogs: dict) -> list[str]:
    """Apply --set / --unset in order, keeping keys they don't touch. Returns notes for the user."""
    path = Path(os.path.realpath(path))  # write through a symlink, don't replace it
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with locked(path.parent):
            raw = load_raw(path)
            notes = apply_edits(raw, edits, catalogs)
            check_config(raw, path)  # never write a file the next run would reject
            write_atomic(path, json.dumps(raw, indent=2) + "\n")
    except OSError as e:
        sys.exit(f"resolve_model: could not save {path}: {e}")
    return notes


def apply_edits(raw: dict, edits: list[tuple[str, str]], catalogs: dict) -> list[str]:
    notes = []

    def entry(provider: str) -> dict:
        val = raw.get(provider, {})
        return dict(val) if isinstance(val, dict) else {"model": val}

    def set_value(spec: str) -> None:
        key, _, value = spec.partition("=")
        provider, _, field = key.strip().lower().partition(".")
        field = field or "model"
        if provider not in PROVIDERS or field not in ("model", "effort") or not value.strip():
            sys.exit(f"resolve_model: --set wants PROVIDER=MODEL or PROVIDER.effort=LEVEL, got '{spec}'")
        e = entry(provider)
        if field == "effort":
            value = value.strip().lower()
            if value not in EFFORTS:
                sys.exit(f"resolve_model: effort must be one of {', '.join(EFFORTS)}")
        else:
            value = normalize(value)
            try:
                hit = resolve_in(provider, value, catalogs)  # never save a model the catalog lacks
            except Unresolved as err:
                print(json.dumps({"provider": provider, "selector": value, "error": str(err),
                                  "candidates": err.candidates}, indent=2))
                sys.exit(2)
            if hit.get("note"):
                notes.append(hit["note"])
            if provider == "claude":
                value = hit["model"]
            elif hit["match"] == "exact":
                value = hit["model"]  # pinned; an effort suffix is saved as the effort
                if hit.get("slug_effort"):
                    e["effort"] = hit["slug_effort"]
            elif value == provider:
                value = BUILTIN[provider]  # "codex" is the provider, "latest:codex" a family
            elif not value.startswith("latest:"):
                value = f"latest:{value}"  # a nickname keeps tracking its newest version
        e[field] = value
        raw[provider] = e

    def unset_value(spec: str) -> None:
        provider, _, field = spec.strip().lower().partition(".")
        if provider not in PROVIDERS or field not in ("", "model", "effort"):
            sys.exit(f"resolve_model: --unset wants PROVIDER, PROVIDER.model or PROVIDER.effort, got '{spec}'")
        if not field:
            raw.pop(provider, None)
            return
        e = entry(provider)
        e.pop(field, None)
        if e:
            raw[provider] = e
        else:
            raw.pop(provider, None)

    for action, spec in edits:
        (set_value if action == "set" else unset_value)(spec)

    for provider in PROVIDERS:  # a model-only entry is written as a plain string
        val = raw.get(provider)
        if isinstance(val, dict) and set(val) == {"model"}:
            raw[provider] = val["model"]
    return notes


# -------------------------------------------------------------------- main


def resolve(provider: str | None, selector: str | None, catalogs: dict, cfg: dict, cfg_file: Path) -> dict:
    if selector and normalize(selector) in PROVIDERS:
        named = normalize(selector)
        if provider and provider != named:
            raise Unresolved(f"'{selector}' names provider {named}, not {provider}")
        provider, selector = named, None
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
    ap.add_argument("--config", help="config file (default: $OLIGARCHY_MODELS, else $XDG_CONFIG_HOME/oligarchy/models.json; the old bro-code names still work)")
    ap.add_argument("--show", action="store_true", help="effective default per provider and the config file in use")
    ap.add_argument("--set", action="append", dest="edits", default=[], type=lambda s: ("set", s), metavar="PROVIDER[.effort]=VALUE", help="save a default")
    ap.add_argument("--unset", action="append", dest="edits", default=[], type=lambda s: ("unset", s), metavar="PROVIDER[.effort]", help="remove a saved default")
    args = ap.parse_args()

    catalogs: dict = {"codex": codex_catalog()}
    cli_defaults: dict = {}
    for spec in args.catalog:
        name, _, path = spec.partition("=")
        if name not in ("codex", "grok", "gemini") or not path:
            ap.error(f"--catalog wants codex=FILE, grok=FILE or gemini=FILE, got '{spec}'")
        if name == "codex":
            catalogs["codex"] = codex_models(json.loads(Path(path).read_text()))
        else:
            catalogs[name], cli_defaults[name] = text_catalog(path, name)

    cfg_file = config_path(args.config)
    notes = []
    if args.edits:
        notes = edit_config(cfg_file, args.edits, catalogs)
        args.show = True
    cfg = load_config(cfg_file)

    def run(provider, selector):
        try:
            return resolve(provider, selector, catalogs, cfg, cfg_file)
        except Unresolved as e:
            out = getattr(e, "context", None) or {"provider": provider, "selector": selector}
            out["error"] = str(e)
            if e.candidates:
                out["candidates"] = e.candidates
            if cli_defaults.get(out["provider"]):
                out["cli_default"] = cli_defaults[out["provider"]]
            return out

    wanted = [p for p in PROVIDERS if p == "claude" or p in catalogs]  # codex always is
    if args.show:
        seats = {p: run(p, None) for p in wanted}
        print(json.dumps({
            "config": str(cfg_file),
            "config_exists": cfg_file.is_file(),
            "seats": seats,
            **({"notes": notes} if notes else {}),
            "change_with": "--set PROVIDER=MODEL, --set PROVIDER.effort=LEVEL, --unset PROVIDER",
        }, indent=2))
        return 2 if not args.edits and any("error" in r for r in seats.values()) else 0

    if args.all:
        result = {p: run(p, None) for p in wanted}
        print(json.dumps(result, indent=2))
        return 2 if any("error" in r for r in result.values()) else 0

    result = run(args.provider, args.selector)
    print(json.dumps(result, indent=2))
    return 2 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())
