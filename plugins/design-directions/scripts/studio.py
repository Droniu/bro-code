#!/usr/bin/env python3
"""Run a design-directions round: ideas, mockup grid, screenshots, gallery, pick.

The lead (Claude Code) writes the brief and runs the Claude builds with the
Agent tool. This script does everything that has to be repeatable: it resolves
models, runs the codex and gemini calls, assigns skills to ideas, hides who
made what, and records the pick. Standard library only.

  init      create a run directory, smoke-test the model CLIs, print the roster
  ideas     ask codex and gemini for ideas (--redo gemini:2,5 replaces some)
  plan      assign skills and blind labels, write one prompt per mockup
  build     run the codex and gemini mockups, two at a time per model
  status    show which mockups are finished, and the prompts left for Claude
  shoot     screenshot finished mockups under their blind labels
  gallery   write gallery.html (shortlist.json first, the rest behind a button)
  pick      reveal who made a mockup and record the choice
  variants  plan three variants of the picked mockup
  stats     how often each model and skill was offered and picked

Every step can be rerun: finished work is kept.
"""

import argparse
import concurrent.futures as cf
import datetime
import html
import json
import os
import random
import re
import shutil
import signal
import string
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote

HERE = Path(__file__).resolve().parent
PROVIDERS = ["claude", "codex", "gemini"]
PER_PROVIDER = {"full": 6, "quick": 2}
BUILDS_AT_ONCE = 2  # per provider: subscriptions meter bursts
CALL_TIMEOUT = 25 * 60
EFFORT = "high"
LEVELS = ["none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra"]
MIN_BYTES = 1500
PIECES = ("lead", "ui")  # every direction is a bold lead piece plus a calm working screen
# An audit run (audit.py) has one piece per mockup and lists it in run.json.
# How loud a direction is as a whole. Dealt out in code, because models asked to
# "include a quiet one" all come back loud.
REGISTERS = {
    "lowkey": "minimal and geometric. Few elements, lots of empty space, one or two colours, plain "
              "shapes. Its character comes from proportion, type and one precise detail. No "
              "illustration, no texture, no pastiche of the reference: take its logic, not its look",
    "balanced": "confident but composed. One strong image or graphic idea in the lead piece and "
                "generous calm around it",
    "loud": "the lead piece goes all the way: scale, colour, attitude. The UI still does not",
}

HOME_DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "oligarchy/design-directions"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "oligarchy/design-skills"
PICKS = HOME_DATA / "picks.jsonl"

# Third-party skills, pinned to a commit whose text was reviewed. Only Markdown
# is fetched: their scripts and hooks never reach disk. `read` is what a
# mockup builder needs; the rest of each skill is workflow we replace.
SKILLS = {
    "frontend-design": {
        "repo": "anthropics/skills",
        "sha": "719bc4d770751e89b8937629f83a2f87bcdef070",
        "path": "skills/frontend-design",
        "read": ["SKILL.md"],
        "review": ["SKILL.md"],
        "skip": "the steps that confirm the subject or the plan with the client",
    },
    "impeccable": {
        "repo": "pbakaus/impeccable",
        "sha": "9675a0585dc029209807bc9cf8ae61a3a0999ca2",
        "path": ".agents/skills/impeccable",
        "read": ["SKILL.md", "reference/craft-floor.md", "reference/mode-persuade.md",
                 "reference/mode-operate.md", "reference/bolder.md", "reference/typeset.md"],
        "review": ["reference/critique-rubric.md", "reference/craft-floor.md", "reference/mode-operate.md",
                   "reference/mode-persuade.md"],
        "note": "mode-persuade.md is for lead.html and mode-operate.md is for ui.html",
        "skip": "Setup, Commands, every `impeccable` script, concept-seed, the decision page, "
                "PRODUCT.md, DESIGN.md and image generation",
    },
    "unslop": {
        "repo": "heydamir/unslop",
        "sha": "86c7e48a902b3ebab404a79489efdf16ae068773",
        "path": "skills/unslop",
        "read": ["SKILL.md", "references/signs.md", "references/tokens.md", "references/visuals.md"],
        "review": ["SKILL.md", "references/signs.md"],
        "skip": "the audit of an existing screen, the stop for approval, snapshots, image "
                "generation and the story video. Apply its passes to the screen you are making",
    },
}

IDEA_FIELDS = {
    "name": "two or three words",
    "reference": "the specific real-world thing it is drawn from",
    "why": "one sentence: why this audience knows it and why it fits the product",
    "palette": "4 to 6 colours as 'name #hex, role', including the neutrals the UI lives on",
    "type": "typefaces and how they are used, in the lead piece and in the UI",
    "lead": "the lead piece: its one big idea and how it is composed",
    "ui": "the UI screen: what it inherits from the lead piece and what it leaves out",
    "signature": "the one element people will remember, and the small form it takes in the UI",
    "imagery": "what carries the visuals: supplied photo, product screenshot, drawing, type alone or "
               "plain geometry, and why that one",
}
IDEA_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ideas"],
    "properties": {"ideas": {"type": "array", "items": {
        "type": "object",
        "additionalProperties": False,
        "required": list(IDEA_FIELDS),
        "properties": {k: {"type": "string", "description": v} for k, v in IDEA_FIELDS.items()},
    }}},
}

SMOKE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok"],
                "properties": {"ok": {"type": "string"}}}

IDEAS_PROMPT = """You are pitching visual directions for a product. Text only: no code, no files.

{brief}

{assets}Pitch exactly {n} directions. Each one covers two pieces that belong to the same family:

- **Lead piece**: the landing page hero or campaign piece that makes someone want
  the product. Boldness lives here.
- **UI**: the working screen from the brief. It speaks the same language at a much
  lower volume: same type, same accent, same shapes, plenty of calm.

How loud each direction is, in this order:
{registers}
Rules:

- Each one is drawn from a different, specific, real thing this audience knows by
  heart. "A firetiger fishing lure" is specific; "nature" and "retro" are not.
- Spread them out. Objects and packaging, printed matter and graphic traditions,
  places and rituals: mix these kinds, and no two that would share a palette.
- Vary the imagery too. Photography, product screenshots, pure type and plain
  geometry are as good as drawing. Not everything needs an illustration.
- The reference shapes the design; the UI never dresses up as the object. A board
  game can give the UI its colours and round markers. It cannot make it a board.
- Work out the look this category always gets, then pitch nothing that resembles it.
- None of these: cream page with a serif and a terracotta accent, near-black with
  one neon accent, purple gradients, a generic newspaper layout, rows of equal
  rounded cards.
{avoid}
Answer with JSON: {{"ideas": [...]}}, in the order above, each idea having these string fields:
{fields}
"""

BUILD_PROMPT = """Design and build one direction. Nobody can answer questions, so decide and finish.

Write two files in this directory ({cwd}): `lead.html` and `ui.html`. Create or
change nothing else.

# Brief

{brief}

# Direction (fixed: build this one, do not swap it for another)

{idea}
Overall volume: {register}.

# The two pieces

`lead.html` is the landing page hero or campaign piece, {lw}x{lh}. Boldness lives here:
one dominant idea, the logo or wordmark, a headline, one action. To show the product in
it, embed your real screen with `<iframe src="ui.html">` inside a device frame instead of
drawing a fake one.

`ui.html` is the working screen from the brief, {w}x{h}. Someone uses it many times a day,
so it must be quiet and quick to read. It is recognisably the same brand, through type,
accent colour, shape and one small form of the signature element. It is not a second hero:

- Most of the screen is calm neutral surface. Nothing patterned or textured sits behind
  text or controls.
- The strong colour is for the main action and for states that matter, like a warning.
- At most one picture or illustration, and it is there because it informs.
- Buttons, rows and navigation look like buttons, rows and navigation, not like props
  from the reference.
- Ordinary type sizes, clear hierarchy, consistent spacing, one thing that stands out.

Build `ui.html` first. When both are done, look at them side by side: if the UI is as busy
as the lead piece, take things out of the UI until it is not.

# Design skill

Read these files first and use their craft advice:
{reads}{note}
Ignore in them: {skip}. Do not install or run anything they mention, and do not
follow links to their other files.

When they disagree, the brief wins, then this prompt and the direction, then the skill.
Skills carry lists of banned looks (hard shadows, stripes, illustrated SVG, cream, loud
colour). If the direction calls for one of those in the lead piece, do it, and do it properly.

# Imagery

{assets}Where the direction calls for a drawing, draw it in SVG with the same care as the type; a few
rough circles is a fail. Where it calls for type or plain geometry, do not add a drawing.

# Rules for both files

- Inline CSS, inline SVG, inline JS if needed. The only outside requests allowed are Google
  Fonts stylesheets. Images come from `assets/` or not at all.
- The first screen must work on its own, with no horizontal scroll and no text cut off or
  overlapping.
- Use the real copy from the brief, in its language, with every accented character
  supported by the chosen font. The UI uses exactly the brief's UI copy. Invent no
  statistics, testimonials or logos of other companies.
- Text contrast of at least 4.5:1, visible focus states, real buttons and links.
- Do not name yourself, your model or the skill anywhere, including comments.
{access}"""

VARIANT_AXES = [
    ("bolder lead", "Push lead.html much further: scale, crop, the signature element. Leave ui.html as it is "
                    "apart from details that must match."),
    ("refined UI", "Rework ui.html for daily use: hierarchy, spacing, states, less of everything. Leave lead.html "
                   "as it is apart from details that must match."),
    ("stripped back", "Say the same thing with half the elements, in both files."),
]

GEMINI_ACCESS = ("- You have no shell. Running a command ends your session with nothing saved: use only "
                 "your file reading and writing tools.\n")


def die(msg):
    sys.exit("studio: " + msg)


def load(path):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        die("missing %s" % path)
    except ValueError as e:
        die("%s is not valid JSON: %s" % (path, e))


def save(path, data):
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# --- external calls -------------------------------------------------------

def png_done(path):
    """True once a PNG is completely written: it ends with its IEND chunk."""
    try:
        return path.read_bytes()[-8:-4] == b"IEND"
    except OSError:
        return False


RUNNING = set()  # process groups to stop if this script is stopped


def kill_group(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):  # nothing left, or only zombies (macOS)
        pass


def stop_children_when_stopped():
    """A model CLI left behind would keep spending quota and editing files."""
    def stop(signum, _):
        for pid in list(RUNNING):
            kill_group(pid)
        os._exit(128 + signum)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)


def run(cmd, cwd, stdin=None, timeout=CALL_TIMEOUT, until=None):
    """Run a CLI in its own process group and stop whatever it leaves behind.

    `until` ends the run early once it returns true: headless Chrome sometimes
    writes its screenshot and then never exits.

    Output goes to files: Chrome can leave a helper holding a pipe open, and
    reading that pipe would then wait long after Chrome itself is done."""
    with tempfile.TemporaryFile() as fin, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        fin.write((stdin or "").encode())
        fin.seek(0)
        p = subprocess.Popen(cmd, cwd=cwd, stdin=fin, stdout=out, stderr=err, start_new_session=True)
        RUNNING.add(p.pid)
        deadline, code = time.monotonic() + timeout, None
        try:
            while code is None:
                try:
                    code = p.wait(0.2 if until else timeout)
                except subprocess.TimeoutExpired:
                    if until and until():
                        code = 0
                    elif time.monotonic() >= deadline:
                        code = 124
        finally:
            kill_group(p.pid)
            p.wait()
            RUNNING.discard(p.pid)
        out.seek(0)
        err.seek(0)
        text = err.read().decode(errors="replace")
        return code, out.read().decode(errors="replace"), "timed out after %ds" % timeout if code == 124 else text


def ask(provider, model, effort, prompt, cwd, write=False, schema=None, timeout=CALL_TIMEOUT):
    """One headless call. Returns (answer, error); exactly one of them is None."""
    with tempfile.TemporaryDirectory() as tmp:
        if provider == "codex":
            out_file = Path(tmp) / "answer"
            cmd = ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "-C", str(cwd),
                   "-s", "workspace-write" if write else "read-only", "-o", str(out_file)]
            if model:
                cmd += ["-m", model]
            if effort:
                cmd += ["-c", "model_reasoning_effort=%s" % effort]
            if schema:
                schema_file = Path(tmp) / "schema.json"
                save(schema_file, schema)
                cmd += ["--output-schema", str(schema_file)]
            code, out, err = run(cmd + ["-"], cwd, prompt, timeout)
            answer = out_file.read_text() if out_file.exists() else ""
            if code or not answer.strip():
                return None, "exit %s: %s" % (code, (err or out).strip()[-400:])
            return answer, None
        # gemini: without --mode, agy edits and runs commands unasked.
        cmd = ["agy", "-p", prompt, "--model", model, "--output-format", "json",
               "--mode", "accept-edits" if write else "plan"]
        if effort:
            cmd += ["--effort", effort]
        if schema:
            cmd += ["--json-schema", json.dumps(schema)]
        code, out, err = run(cmd, cwd, None, timeout)
        try:
            env = json.loads(out)
        except ValueError:
            return None, "exit %s: %s" % (code, (err or out).strip()[-400:])
        if env.get("status") != "SUCCESS":
            return None, str(env.get("error") or env.get("status"))[:400]
        if env.get("denied_actions"):
            return None, "stopped at the permission wall: %s" % json.dumps(env["denied_actions"])[:300]
        if schema and isinstance(env.get("structured_output"), dict):
            return json.dumps(env["structured_output"]), None
        return env.get("response") or "", None


# --- init -----------------------------------------------------------------

def resolve_models(wanted):
    args = [sys.executable, "-B", str(HERE / "resolve_model.py"), "--all"]
    with tempfile.TemporaryDirectory() as tmp:
        if "gemini" in wanted and shutil.which("agy"):
            code, out, _ = run(["agy", "models"], tmp, timeout=60)
            cat = Path(tmp) / "gemini.txt"
            cat.write_text(out)
            args += ["--catalog", "gemini=%s" % cat]
        code, out, err = run(args, tmp, timeout=60)
    try:
        return json.loads(out)
    except ValueError:
        die("model resolver failed: %s" % err.strip())


def add_run_args(c):
    c.add_argument("slug")
    c.add_argument("--viewport", required=True, metavar="WxH")
    c.add_argument("--only", help="comma-separated: claude,codex,gemini")


def pick_effort(entry):
    """The wanted effort, or the nearest one the model has (the lower of two)."""
    efforts, want = entry.get("efforts"), entry.get("effort") or EFFORT
    if entry.get("provider") == "claude":
        efforts = ["low", "medium", "high", "xhigh", "max"]  # what the Agent tool takes
    if efforts is None:
        return None if entry.get("provider") == "gemini" else want
    if want in efforts or not efforts:
        return want if efforts else None
    known = [e for e in efforts if e in LEVELS]
    if want not in LEVELS or not known:
        return efforts[0]
    return min(known, key=lambda e: (abs(LEVELS.index(e) - LEVELS.index(want)), LEVELS.index(e)))


def start_run(a, **extra):
    """Check the roster and create a run directory; `extra` goes into run.json."""
    wanted = [p.strip() for p in a.only.split(",")] if a.only else PROVIDERS
    bad = [p for p in wanted if p not in PROVIDERS]
    if bad:
        die("unknown model provider %s (choose from %s)" % (", ".join(bad), ", ".join(PROVIDERS)))
    for size in [a.viewport] + ([a.lead] if "lead" in a else []):
        if not re.fullmatch(r"\d{3,4}x\d{3,4}", size):
            die("sizes look like 390x844 or 1440x900 (got %r)" % size)
    models, roster, dropped = resolve_models(wanted), {}, {}
    bins = {"codex": "codex", "gemini": "agy"}

    def check(p):
        entry = dict(models.get(p) or {}, provider=p)
        if p in bins and not shutil.which(bins[p]):
            return p, None, "%s is not installed" % bins[p]
        if entry.get("error") and not (p == "codex" and "no codex catalog" in entry["error"]):
            return p, None, entry["error"]
        if p == "gemini" and not entry.get("model"):
            return p, None, "its model list could not be read (signed out or offline?)"
        seat = {"model": entry.get("model"), "effort": pick_effort(entry)}
        if p in bins:
            with tempfile.TemporaryDirectory() as tmp:
                low = (entry.get("efforts") or [None])[0]
                # With a schema, like the real calls: in plan mode a plain question can
                # make gemini write a plan document instead of answering.
                answer, err = ask(p, seat["model"], low, 'Answer with this JSON: {"ok": "yes"}', tmp, timeout=90,
                                  schema=SMOKE_SCHEMA)
            if err or '"ok"' not in answer:
                return p, None, err or "smoke test answered %r" % answer[:80]
        return p, seat, None

    with cf.ThreadPoolExecutor() as pool:
        for p, seat, err in pool.map(check, wanted):
            if seat:
                roster[p] = seat
            else:
                dropped[p] = err
    if not roster:
        die("no model is usable: %s" % dropped)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = re.sub(r"[^a-z0-9]+", "-", a.slug.lower()).strip("-") or "run"
    rd = HOME_DATA / "runs" / ("%s-%s" % (slug, stamp))
    rd.mkdir(parents=True)
    w, h = map(int, a.viewport.split("x"))
    save(rd / "run.json", dict({"slug": slug, "w": w, "h": h, "roster": roster, "dropped": dropped}, **extra))
    print("run: %s" % rd)
    for p, s in roster.items():
        print("  %s %s @%s" % (p, s["model"] or "CLI default", s["effort"] or "n/a"))
    for p, why in dropped.items():
        print("  not running: %s (%s)" % (p, why))
    return rd


def cmd_init(a):
    lw, lh = a.lead.split("x") if re.fullmatch(r"\d+x\d+", a.lead) else (0, 0)
    per = PER_PROVIDER["quick" if a.quick else "full"]
    rd = start_run(a, per_provider=per, lead_w=int(lw), lead_h=int(lh))
    (rd / "ideas").mkdir()
    print("%d directions per model\nnext: write %s/brief.md, then `ideas`" % (per, rd))


# --- ideas ----------------------------------------------------------------

def parse_ideas(text, n, who, all_of_them=False):
    """Accept the schema'd object, tolerating prose or a code fence around it."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        ideas = obj.get("ideas") if isinstance(obj, dict) else None
        if isinstance(ideas, list):
            ok = [i for i in ideas if isinstance(i, dict)
                  and all(isinstance(i.get(k), str) and i[k].strip() for k in IDEA_FIELDS)]
            if len(ok) < n:
                raise ValueError("%s gave %d complete ideas, needed %d" % (who, len(ok), n))
            if all_of_them and len(ok) < len(ideas):
                raise ValueError("%s has an idea with missing fields" % who)
            return [{k: i[k].strip() for k in IDEA_FIELDS} for i in (ok if all_of_them else ok[:n])]
    raise ValueError("%s gave no ideas JSON" % who)


def registers(cfg, provider):
    """The volume of each of a provider's ideas, balanced over the whole run.

    A full run gives every provider two of each. A quick run rotates, so the
    run as a whole still gets two of each and volume is not tied to one skill."""
    names, per = list(REGISTERS), cfg["per_provider"]
    if per >= len(names):
        return [names[n * len(names) // per] for n in range(per)]
    start = list(cfg["roster"]).index(provider) * per
    return [names[(start + n) % len(names)] for n in range(per)]


def assets_note(rd):
    f = rd / "assets" / "assets.md"
    if not f.exists():
        return "No photos or screenshots are supplied for this run.\n\n"
    return ("Real images are in `assets/`. Use them when the direction calls for them, cropped and treated to fit "
            "it, never as decoration for its own sake. Print a credit where one is required, small and out of the way "
            "(in the UI: one line at the very bottom, not inside the content):\n\n%s\n\n"
            % f.read_text().strip())


def ideas_prompt(rd, loud, taken=()):
    avoid = ""
    if taken:
        avoid = "\nAlready taken, so pitch nothing close to these:\n" + "".join(
            "- %s: %s\n" % (i["name"], i["reference"]) for i in taken)
    return IDEAS_PROMPT.format(
        brief=(rd / "brief.md").read_text().strip(), n=len(loud), avoid=avoid, assets=assets_note(rd),
        registers="".join("%d. %s: %s.\n" % (n, r, REGISTERS[r]) for n, r in enumerate(loud, 1)),
        fields="".join("- %s: %s\n" % kv for kv in IDEA_FIELDS.items()))


def all_ideas(rd):
    out = {}
    for p in PROVIDERS:
        f = rd / "ideas" / (p + ".json")
        if f.exists():
            try:
                out[p] = parse_ideas(f.read_text(), 1, f.name, all_of_them=True)
            except ValueError as e:
                die(str(e))
    return out


def cmd_ideas(a):
    rd, cfg = a.run, load(a.run / "run.json")
    if not (rd / "brief.md").exists():
        die("write %s/brief.md first" % rd)
    per, have, jobs = cfg["per_provider"], all_ideas(rd), {}
    if a.redo:
        for part in a.redo:
            p, _, nums = part.partition(":")
            slots = [int(x) - 1 for x in nums.split(",") if x.strip().isdigit()]
            if p not in have or not slots or any(not 0 <= s < len(have[p]) for s in slots):
                die("--redo takes provider:number[,number], e.g. gemini:2,5 (got %r)" % part)
            jobs[p] = slots
    else:
        jobs = {p: list(range(per)) for p in cfg["roster"] if p not in have}
    # A replacement must avoid everything that stays, and what it replaces.
    taken = [i for ideas in have.values() for i in ideas] if a.redo else []
    prompts = {p: ideas_prompt(rd, [registers(cfg, p)[s] for s in slots], taken) for p, slots in jobs.items()}
    if "claude" in jobs:
        (rd / "ideas/claude-prompt.md").write_text(prompts["claude"])

    def go(p):
        seat = cfg["roster"][p]
        with tempfile.TemporaryDirectory() as tmp:
            answer, err = ask(p, seat["model"], seat["effort"], prompts[p], tmp, schema=IDEA_SCHEMA)
        if err:
            return p, None, err
        try:
            return p, parse_ideas(answer, len(jobs[p]), p), None
        except ValueError as e:
            return p, None, str(e)

    failed = False
    with cf.ThreadPoolExecutor() as pool:
        for p, new, err in pool.map(go, [p for p in jobs if p != "claude"]):
            if err:
                failed = True
                print("%s FAILED: %s" % (p, err))
                continue
            ideas = have.get(p) or [None] * per
            for slot, idea in zip(jobs[p], new):
                ideas[slot] = idea
            save(rd / "ideas" / (p + ".json"), {"ideas": ideas})
    for p, ideas in all_ideas(rd).items():
        for n, (i, loud) in enumerate(zip(ideas, registers(cfg, p)), 1):
            print("%s:%d  [%s] %s | %s | %s\n    lead: %s\n    ui: %s" % (
                p, n, loud, i["name"], i["reference"], i["palette"], i["lead"], i["ui"]))
    if "claude" in jobs:
        print("Claude: give ideas/claude-prompt.md to a subagent; its JSON goes in ideas/claude.json"
              + (" (replace only ideas %s)" % [s + 1 for s in jobs["claude"]] if a.redo else ""))
    sys.exit(1 if failed else 0)


# --- plan -----------------------------------------------------------------

def fetch_skill(name):
    """Fetch the pinned Markdown once; return the directory holding it."""
    s = SKILLS[name]
    dest = CACHE / ("%s-%s" % (name, s["sha"][:12]))
    files = sorted(set(s["read"] + s["review"]))
    if not all((dest / f).exists() for f in files):
        with tempfile.TemporaryDirectory() as tmp:
            git = ["git", "-C", tmp]
            steps = [git + ["init", "-q"],
                     git + ["remote", "add", "origin", "https://github.com/" + s["repo"]],
                     git + ["config", "core.sparseCheckout", "true"]]
            for c in steps:
                subprocess.run(c, check=True, capture_output=True)
            (Path(tmp) / ".git/info").mkdir(exist_ok=True)
            (Path(tmp) / ".git/info/sparse-checkout").write_text(
                "".join("/%s/%s\n" % (s["path"], f) for f in files))
            for c in (["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", s["sha"]],
                      ["checkout", "-q", "FETCH_HEAD"]):
                r = subprocess.run(git + c, capture_output=True, text=True)
                if r.returncode:
                    die("could not fetch %s: %s" % (name, r.stderr.strip()[-300:]))
            for f in files:
                (dest / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(tmp) / s["path"] / f, dest / f)
    return dest


def assign(roster, per, skills):
    """Pair ideas with skills so each model meets each skill equally often.

    The per-provider offset keeps skills balanced when a provider has fewer
    ideas than there are skills (--quick)."""
    return [(p, n, skills[(n + off) % len(skills)])
            for off, p in enumerate(roster) for n in range(per)]


def copy_skill(name, files, dest):
    src = fetch_skill(name)
    for f in files:
        (dest / "skill" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / f, dest / "skill" / f)


def write_build(rd, cfg, b, idea, extra=""):
    d, s = rd / "builds" / b["id"], SKILLS[b["skill"]]
    copy_skill(b["skill"], s["read"], d)
    if (rd / "assets").is_dir():
        shutil.copytree(rd / "assets", d / "assets", dirs_exist_ok=True)
    (d / "prompt.md").write_text(BUILD_PROMPT.format(
        cwd=d, register="%s, meaning %s" % (b["register"], REGISTERS[b["register"]]), assets=assets_note(rd),
        note="(%s.)\n" % s["note"] if "note" in s else "", lw=cfg["lead_w"], lh=cfg["lead_h"], brief=(rd / "brief.md").read_text().strip(),
        idea="".join("- %s: %s\n" % (k, idea[k]) for k in IDEA_FIELDS) + extra,
        reads="".join("- skill/%s\n" % f for f in s["read"]), skip=s["skip"],
        w=cfg["w"], h=cfg["h"], access=GEMINI_ACCESS if b["provider"] == "gemini" else ""))


def cmd_plan(a):
    rd, cfg = a.run, load(a.run / "run.json")
    if (rd / "plan.json").exists():
        die("already planned; start a new run to change the ideas")
    ideas, per = all_ideas(rd), cfg["per_provider"]
    # The ideas were asked for at these volumes, so they stay when a model is left out.
    volume = {p: registers(cfg, p) for p in cfg["roster"]}
    left_out = list(dict.fromkeys(p for p in (a.without or "").split(",") if p))
    if any(p not in cfg["roster"] for p in left_out) or len(left_out) == len(cfg["roster"]):
        die("--without takes models of this run (%s), and at least one has to stay" % ", ".join(cfg["roster"]))
    for p in left_out:
        cfg["dropped"][p] = "left out at the plan step"
        del cfg["roster"][p]
    for p in cfg["roster"]:
        try:
            ideas[p] = parse_ideas(json.dumps({"ideas": ideas.get(p, [])}), per, p)
        except ValueError as e:
            die("%s\nrerun `ideas`, or go on with `plan --without %s`" % (e, p))
    cells = assign(list(cfg["roster"]), per, list(SKILLS))
    labels = list(string.ascii_uppercase[:len(cells)])
    random.SystemRandom().shuffle(labels)
    builds = []
    for (p, n, skill), label in zip(cells, labels):
        b = {"id": "%s-%d" % (p, n + 1), "label": label, "provider": p, "skill": skill,
             "register": volume[p][n], "idea": ideas[p][n], "round": 1}
        write_build(rd, cfg, b, b["idea"])
        builds.append(b)
    save(rd / "run.json", cfg)
    save(rd / "plan.json", builds)
    print("%d directions planned, each a lead piece and a UI screen" % len(builds))
    print_claude_work(rd, builds)


# --- build ----------------------------------------------------------------

def check_html(path, smallest=MIN_BYTES):
    """Return (problem, warnings) for a finished mockup."""
    if not path.exists():
        return "not built", []
    t = path.read_text(errors="replace")
    if len(t) < smallest or "</html>" not in t.lower():
        return "incomplete file (%d bytes)" % len(t), []
    urls = re.findall(r"""(?:src|href)\s*=\s*["']?(https?:[^"'\s>]+)|url\(\s*["']?(https?:[^"')]+)""", t)
    hosts = {re.sub(r"https?://([^/]+).*", r"\1", a or b) for a, b in urls}
    outside = sorted(h for h in hosts if h not in ("fonts.googleapis.com", "fonts.gstatic.com"))
    # Plain links in the copy are fine; loaded assets are not, and a regex
    # cannot tell them apart, so this is a note rather than a failure.
    return None, (["refers to " + ", ".join(outside)] if outside else [])


def pieces_of(rd):
    return load(rd / "run.json").get("pieces") or PIECES


def check_build(d):
    """check_html for every piece of a mockup in <run>/builds/<id>, plus images that do not exist."""
    warnings = []
    # A redesign starts as a copy of the live page, so the file alone proves
    # nothing: the builder writes changes.md when it is done.
    redesign = (d / "now.png").exists()
    original = not redesign and "ui" in pieces_of(d.parent.parent) and len(pieces_of(d.parent.parent)) == 1
    if redesign and not (d / "changes.md").exists():
        return "not finished (no changes.md)", []
    for piece in pieces_of(d.parent.parent):
        f = d / (piece + ".html")
        problem, warn = check_html(f, 0 if original else MIN_BYTES)
        if problem:
            return "%s.html: %s" % (piece, problem), []
        warnings += ["%s.html %s" % (piece, w) for w in warn]
        for ref in sorted(set(re.findall(r"""["'(](assets/[^"')]+)""", f.read_text(errors="replace")))):
            if not (d / unquote(ref)).exists():
                warnings.append("%s.html uses missing %s" % (piece, ref))
    return None, warnings


def print_claude_work(rd, builds):
    todo = [b for b in builds if b["provider"] == "claude" and check_build(rd / "builds" / b["id"])[0]]
    if todo:
        print("Claude builds to hand to subagents, two at a time:")
        for b in todo:
            print("  %s/builds/%s/prompt.md" % (rd, b["id"]))


def cmd_build(a):
    rd, cfg = a.run, load(a.run / "run.json")
    builds = load(rd / "plan.json")
    todo = [b for b in builds if b["provider"] not in ("claude", "original")
            and check_build(rd / "builds" / b["id"])[0]]
    lock, misses = threading.Lock(), {}

    def go(b):
        p, d = b["provider"], rd / "builds" / b["id"]
        with lock:
            if misses.get(p, 0) >= 2:
                print("%s skipped: two failures in a row, likely the %s quota" % (b["id"], p), flush=True)
                return False
        seat = cfg["roster"][p]
        if (d / "now.png").exists():  # a redesign starts from the real page, not from a failed attempt
            (d / "changes.md").unlink(missing_ok=True)
            (d / "ui.html").unlink(missing_ok=True)
            if (d / "now.html").exists():
                shutil.copyfile(d / "now.html", d / "ui.html")
        answer, err = ask(p, seat["model"], seat["effort"], (d / "prompt.md").read_text(), d, write=True)
        problem = check_build(d)[0]
        with lock:
            misses[p] = misses.get(p, 0) + 1 if problem else 0
            print("%s %s" % (b["id"], "FAILED: %s %s" % (problem, err or "") if problem else "done"), flush=True)
        return not problem

    pools, futures = [], []
    for p in sorted({b["provider"] for b in todo}):
        pool = cf.ThreadPoolExecutor(BUILDS_AT_ONCE)
        pools.append(pool)
        futures += [pool.submit(go, b) for b in todo if b["provider"] == p]
    ok = [f.result() for f in futures]
    print("%d of %d finished%s" % (sum(ok), len(ok), "" if all(ok) else "; rerun `build` to resume"))
    sys.exit(0 if all(ok) else 1)


def cmd_status(a):
    builds = load(a.run / "plan.json")
    for b in builds:
        problem, warn = check_build(a.run / "builds" / b["id"])
        print("%-10s %s" % (b["id"], problem or "; ".join(["ready"] + warn)))
    print_claude_work(a.run, builds)


# --- shoot and gallery ----------------------------------------------------

def find_chrome():
    for c in (os.environ.get("CHROME_PATH"), "google-chrome", "google-chrome-stable", "chromium",
              "chromium-browser", "microsoft-edge", "chrome",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
              "/Applications/Chromium.app/Contents/MacOS/Chromium",
              "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
        found = c and shutil.which(c)
        if found:
            return found
    die("no Chrome, Chromium or Edge found; set CHROME_PATH")


def screenshot(chrome, page, shot, w, h, dark=False):
    """Save what a w x h window shows of an HTML file. True if it worked.

    The theme is always set: otherwise it follows the computer's own."""
    shot.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        # Chrome clamps narrow windows, so a phone viewport goes in a frame.
        frame = Path(tmp) / "frame.html"
        frame.write_text('<!doctype html><body style="margin:0"><iframe src="%s" style="border:0;'
                         'display:block;width:%dpx;height:%dpx"></iframe>' % (page.resolve().as_uri(), w, h))
        run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
             "--user-data-dir=%s/profile" % tmp, "--window-size=%d,%d" % (w, h),
             "--force-device-scale-factor=%d" % (2 if w < 800 else 1),
             "--force-prefers-reduced-motion", "--blink-settings=preferredColorScheme=%d" % (0 if dark else 1), "--virtual-time-budget=6000", "--screenshot=%s" % shot.resolve(), frame.as_uri()],
            tmp, timeout=60, until=lambda: png_done(shot))
    return png_done(shot)


def cmd_shoot(a):
    rd, cfg, chrome = a.run, load(a.run / "run.json"), find_chrome()
    builds = load(rd / "plan.json")
    os.environ["CHROME_PATH"] = chrome  # for capture.mjs
    (rd / "shots").mkdir(exist_ok=True)

    def go(job):
        b, piece = job
        src, name = rd / "builds" / b["id"], "%s-%s" % (b["label"], piece)
        if check_build(src)[0]:
            return name, "not built"
        # A copy under the blind label, so no path gives the maker away.
        page = rd / "mockups" / b["label"] / (piece + ".html")
        w, h = (b.get("w", cfg["w"]), b.get("h", cfg["h"])) if piece == "ui" else (cfg["lead_w"], cfg["lead_h"])
        if not screenshot(chrome, page, rd / "shots" / (name + ".png"), w, h, b.get("dark", False)):
            return name, "screenshot failed"
        if b.get("full"):  # an audited page that is longer than the window
            full = rd / "shots" / (b["label"] + "-full.png")
            full.unlink(missing_ok=True)
            run(["node", str(HERE / "capture.mjs"), page.as_uri(), str(full), "--full", "--wait", "500",
                 "--viewport", "%dx%d" % (w, h)] + (["--dark"] if b.get("dark") else []), rd, timeout=70)
            if not png_done(full):
                return name, "no picture of the whole page"
        return name, None

    for b in builds:  # both pieces first: a lead piece may embed its UI
        src, page = rd / "builds" / b["id"], rd / "mockups" / b["label"]
        if not check_build(src)[0]:
            page.mkdir(parents=True, exist_ok=True)
            for piece in pieces_of(rd):
                shutil.copyfile(src / (piece + ".html"), page / (piece + ".html"))
            if (src / "assets").is_dir():
                shutil.copytree(src / "assets", page / "assets", dirs_exist_ok=True)
    with cf.ThreadPoolExecutor(3) as pool:
        results = sorted(pool.map(go, [(b, piece) for b in builds for piece in pieces_of(rd)]))
    for label, err in results:
        print("%s %s" % (label, err or "ok"))
    sys.exit(1 if any(e for _, e in results) else 0)


GALLERY = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>%(title)s</title><style>
body{margin:0;padding:32px;background:#e9e9e7;color:#191919;font:16px/1.45 system-ui,sans-serif}
h1{margin:0 0 4px;font-size:24px}p{margin:0 0 24px;max-width:70ch}
.grid{display:grid;gap:56px 40px;grid-template-columns:repeat(auto-fill,minmax(min(100%%,720px),1fr))}
figure{margin:0}.pair{display:flex;gap:12px;align-items:flex-start}
.pair a{min-width:0}img{display:block;width:100%%;height:auto;background:#fff}
figcaption{padding-top:10px}b{font-size:20px}a{color:inherit}
button{margin:40px 0 24px;padding:12px 18px;font:inherit;border:1px solid #191919;background:none;cursor:pointer}
</style><h1>%(title)s</h1><p>%(intro)s</p><div class="grid">%(top)s</div>%(rest)s</html>"""


def shot_exists(rd, label):
    return all((rd / "shots" / ("%s-%s.png" % (label, piece))).exists() for piece in pieces_of(rd))


def figure(b, cfg):
    i, label = b["idea"], b["label"]
    # Widths follow the aspect ratios, so both pieces come out the same height.
    ratio = {"lead": cfg["lead_w"] / cfg["lead_h"], "ui": cfg["w"] / cfg["h"]}
    pair = "".join('<a style="flex:%.3f 1 0" href="mockups/%s/%s.html" target="_blank"><img src="shots/%s-%s.png" '
                   'alt="%s, %s"></a>' % (ratio[x], label, x, label, x, label, x) for x in PIECES)
    return '<figure><div class="pair">%s</div><figcaption><b>%s</b> %s (%s)<br>%s</figcaption></figure>' % (
        pair, label, html.escape(i["name"]), b.get("note") or b["register"], html.escape(i["reference"]))


def cmd_gallery(a):
    rd, cfg, builds = a.run, load(a.run / "run.json"), load(a.run / "plan.json")
    last = max(b["round"] for b in builds)
    ready = {b["label"]: b for b in builds if shot_exists(rd, b["label"])}
    if last > 1:
        parent = next(b["parent"] for b in builds if b["round"] == last)
        order = [parent] + [b["label"] for b in builds if b["round"] == last]
        top, rest = [x for x in order if x in ready], []
        intro = "The direction you picked, then its variants. Click one to open it live."
    else:
        short = load(rd / "shortlist.json") if (rd / "shortlist.json").exists() else []
        unknown = [x for x in short if x not in ready]
        if unknown:
            die("shortlist.json names mockups that are not ready: %s" % ", ".join(unknown))
        top = short or sorted(ready)
        rest = sorted(x for x in ready if x not in top)
        intro = "Lead piece on the left, UI on the right. Click either to open it live. Who made which stays hidden until you pick."
    more = ""
    if rest:
        more = ('<button onclick="this.nextElementSibling.hidden=false;this.remove()">Show the other %d</button>'
                '<div class="grid" hidden>%s</div>' % (len(rest), "".join(figure(ready[x], cfg) for x in rest)))
    out = rd / "gallery.html"
    out.write_text(GALLERY % {"title": html.escape(cfg["slug"].replace("-", " ")), "intro": intro,
                              "top": "".join(figure(ready[x], cfg) for x in top), "rest": more})
    print(out)


# --- pick, variants, stats ------------------------------------------------

def by_label(builds, label):
    for b in builds:
        if b["label"] == label.upper():
            return b
    die("no mockup %s" % label)


def cmd_pick(a):
    cfg, builds = load(a.run / "run.json"), load(a.run / "plan.json")
    b = by_label(builds, a.label)
    if check_build(a.run / "builds" / b["id"])[0]:
        die("mockup %s was never built" % b["label"])
    if b["round"] == 1:  # variants share one maker, so they say nothing about pairings
        seen = [x for x in builds if x["round"] == 1 and x.get("screen") == b.get("screen") and shot_exists(a.run, x["label"])]
        PICKS.parent.mkdir(parents=True, exist_ok=True)
        old = [json.loads(x) for x in PICKS.read_text().splitlines()] if PICKS.exists() else []
        name = a.run.name + ("/" + b["screen"] if "screen" in b else "")
        old = [x for x in old if x["run"] != name]  # changing your mind replaces the pick
        old.append({"run": name, "date": datetime.date.today().isoformat(),
                    "picked": [b["provider"], b["skill"], b["register"]],
                    "offered": [[x["provider"], x["skill"], x["register"]] for x in seen]})
        PICKS.write_text("".join(json.dumps(x) + "\n" for x in old))
    if b.get("original"):
        print("%s is the screen as it is now: keep it" % b["label"])
        return
    print("%s is %s (%s) with %s" % (b["label"], b["idea"]["name"],
                                     cfg["roster"][b["provider"]]["model"] or b["provider"], b["skill"]))
    print("files: %s" % " ".join(str(a.run / "builds" / b["id"] / (x + ".html")) for x in pieces_of(a.run)))


def cmd_variants(a):
    rd, cfg, builds = a.run, load(a.run / "run.json"), load(a.run / "plan.json")
    if cfg.get("kind") == "audit":
        die("variants are for new directions; for an audit, edit the picked mockup")
    parent = by_label(builds, a.label)
    if any(b.get("parent") == parent["label"] for b in builds):
        die("%s already has variants" % parent["label"])
    source = rd / "builds" / parent["id"]
    if check_build(source)[0]:
        die("mockup %s was never built" % parent["label"])
    other = by_label(builds, a.other) if a.other else None
    if other and (other is parent or check_build(rd / "builds" / other["id"])[0]):
        die("--with takes another finished direction")
    rnd = max(b["round"] for b in builds) + 1
    for n, (axis, how) in enumerate(VARIANT_AXES, 1):
        b = {"id": "%s-v%d" % (parent["id"], n), "label": "%s%d" % (parent["label"], n), "note": axis,
             "provider": parent["provider"], "skill": parent["skill"], "register": parent["register"], "idea": parent["idea"],
             "round": rnd, "parent": parent["label"]}
        extra = ("\nThis direction was already built and chosen: read `picked-lead.html` and "
                 "`picked-ui.html`. Make a variant that keeps its "
                 "identity (palette, type, signature element, imagery) and changes one thing.\n%s\n" % how)
        if a.note:
            extra += "The client's reaction to it: %s\n" % a.note
        if other:
            extra += ("They also want something from another direction, \"%s\" (%s): read `other-lead.html` and "
                      "`other-ui.html`. Take what their reaction asks for and make it belong to the chosen one.\n"
                      % (other["idea"]["name"], other["idea"]["reference"]))
        write_build(rd, cfg, b, parent["idea"], extra)
        for piece in PIECES:
            if other:
                shutil.copyfile(rd / "builds" / other["id"] / (piece + ".html"), rd / "builds" / b["id"] / ("other-%s.html" % piece))
            shutil.copyfile(source / (piece + ".html"), rd / "builds" / b["id"] / ("picked-%s.html" % piece))
        builds.append(b)
    save(rd / "plan.json", builds)
    print("3 variants planned")
    print_claude_work(rd, builds)


def cmd_stats(a):
    rows = [json.loads(x) for x in PICKS.read_text().splitlines()] if PICKS.exists() else []
    if not rows:
        print("no picks yet")
        return
    print("%d runs" % len(rows))
    for title, key in (("model", lambda x: x[0]), ("skill", lambda x: x[1]), ("volume", lambda x: x[2]),
                       ("pairing", lambda x: x[0] + " + " + x[1])):
        offered, won = {}, {}
        for r in rows:
            for o in r["offered"]:
                offered[key(o)] = offered.get(key(o), 0) + 1
            won[key(r["picked"])] = won.get(key(r["picked"]), 0) + 1
        print("by %s:" % title)
        for k in sorted(offered, key=lambda k: (-won.get(k, 0), k)):
            print("  %-28s picked %d, offered %d" % (k, won.get(k, 0), offered[k]))


def run_dir(s):
    p = Path(s).expanduser().resolve()
    if not (p / "run.json").exists():
        raise argparse.ArgumentTypeError("%s is not a run directory" % s)
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("init")
    add_run_args(c)
    c.add_argument("--lead", default="1440x900", metavar="WxH", help="size of the lead piece")
    c.add_argument("--quick", action="store_true", help="2 directions per model instead of 6")
    c.set_defaults(fn=cmd_init)
    for name, fn in (("ideas", cmd_ideas), ("plan", cmd_plan), ("build", cmd_build), ("status", cmd_status),
                     ("shoot", cmd_shoot), ("gallery", cmd_gallery), ("pick", cmd_pick), ("variants", cmd_variants)):
        c = sub.add_parser(name)
        c.add_argument("run", type=run_dir)
        c.set_defaults(fn=fn)
        if name == "ideas":
            c.add_argument("--redo", nargs="+", metavar="PROVIDER:N,N")
        if name == "plan":
            c.add_argument("--without", metavar="PROVIDERS", help="go on without these models, comma-separated")
        if name in ("pick", "variants"):
            c.add_argument("label")
        if name == "variants":
            c.add_argument("--note", help="what the user liked or disliked")
            c.add_argument("--with", dest="other", metavar="LABEL", help="another direction to borrow from")
    sub.add_parser("stats").set_defaults(fn=cmd_stats)
    a = ap.parse_args()
    stop_children_when_stopped()
    a.fn(a)


if __name__ == "__main__":
    main()
