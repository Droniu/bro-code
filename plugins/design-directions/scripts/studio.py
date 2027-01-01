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
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROVIDERS = ["claude", "codex", "gemini"]
PER_PROVIDER = {"full": 6, "quick": 2}
BUILDS_AT_ONCE = 2  # per provider: subscriptions meter bursts
CALL_TIMEOUT = 25 * 60
EFFORT = "high"
MIN_BYTES = 1500

HOME_DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "bro-code/design-directions"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "bro-code/design-skills"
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
        "skip": "the steps that confirm the subject or the plan with the client",
    },
    "impeccable": {
        "repo": "pbakaus/impeccable",
        "sha": "9675a0585dc029209807bc9cf8ae61a3a0999ca2",
        "path": ".agents/skills/impeccable",
        "read": ["SKILL.md", "reference/craft-floor.md", "reference/mode-persuade.md",
                 "reference/mode-operate.md", "reference/bolder.md", "reference/typeset.md"],
        "skip": "Setup, Commands, every `impeccable` script, concept-seed, the decision page, "
                "PRODUCT.md, DESIGN.md and image generation",
    },
    "unslop": {
        "repo": "heydamir/unslop",
        "sha": "86c7e48a902b3ebab404a79489efdf16ae068773",
        "path": "skills/unslop",
        "read": ["SKILL.md", "references/signs.md", "references/tokens.md", "references/visuals.md"],
        "skip": "the audit of an existing screen, the stop for approval, snapshots, image "
                "generation and the story video. Apply its passes to the screen you are making",
    },
}

IDEA_FIELDS = {
    "name": "two or three words",
    "reference": "the specific real-world thing it is drawn from",
    "why": "one sentence: why this audience knows it and why it fits the product",
    "palette": "4 to 6 colours as 'name #hex, role'",
    "type": "typefaces and how they are used",
    "layout": "how this exact screen is composed",
    "signature": "the one element people will remember",
    "art": "what is drawn in SVG or CSS, concretely",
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

IDEAS_PROMPT = """You are pitching visual directions for one screen. Text only: no code, no files.

{brief}

Pitch exactly {n} directions.

- Each one is drawn from a different, specific, real thing this audience knows by
  heart. "A firetiger fishing lure" is specific; "nature" and "retro" are not.
- Spread them out. Objects and packaging, printed matter and graphic traditions,
  places and rituals: mix these kinds, and no two that would share a palette.
- Work out the look this category always gets, then pitch nothing that resembles it.
- At least one is unreasonably loud, and at least one is quiet and still could not
  be mistaken for another product.
- None of these: cream page with a serif and a terracotta accent, near-black with
  one neon accent, purple gradients, a generic newspaper layout, rows of equal
  rounded cards.
- Each must survive real use: readable text, an obvious main action.
{avoid}
Answer with JSON: {{"ideas": [...]}}, each idea having these string fields:
{fields}
"""

BUILD_PROMPT = """Design and build one mockup. Nobody can answer questions, so decide and finish.

Write it to `index.html` in this directory ({cwd}). Create or change nothing else.

# Brief

{brief}

# Direction (fixed: build this one, do not swap it for another)

{idea}

# Design skill

Read these files first and use their craft advice:
{reads}

Ignore in them: {skip}. Do not install or run anything they mention, and do not
follow links to their other files.

When they disagree, the brief wins, then the direction above, then the skill. Skills
carry lists of banned looks (hard shadows, stripes, illustrated SVG, cream, loud
colour). If the direction calls for one of those, do it, and do it properly.

# Rules for the file

- One self-contained HTML file: inline CSS, inline SVG, inline JS if needed. The only
  outside requests allowed are Google Fonts stylesheets. No images from the web.
- Designed for a {w}x{h} viewport. The first screen must work on its own, with no
  horizontal scroll and no text cut off or overlapping.
- Use the real copy from the brief, in its language, with every accented character
  supported by the chosen font. Invent no statistics, testimonials or logos.
- Draw the art. Give the SVG the same care as the type; a few rough circles is a fail.
- Text contrast of at least 4.5:1, visible focus states, real buttons and links.
- Do not name yourself, your model or the skill anywhere, including comments.
{access}"""

VARIANT_AXES = [
    ("composition", "Recompose the screen: different scale, crop and order of the same parts."),
    ("louder", "Push the same idea much further: scale, colour coverage, the signature element."),
    ("calmer", "Keep the identity but make it comfortable to use every day for a year."),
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

def run(cmd, cwd, stdin=None, timeout=CALL_TIMEOUT):
    """Run a CLI in its own process group so a timeout takes its children too."""
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        out, err = p.communicate(stdin or "", timeout=timeout)
        return p.returncode, out, err
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return 124, "", "timed out after %ds" % timeout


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


def pick_effort(entry):
    efforts = entry.get("efforts")
    want = entry.get("effort") or EFFORT
    if efforts is None:
        return None if entry.get("provider") == "gemini" else want
    return want if want in efforts else (efforts[-1] if efforts else None)


def cmd_init(a):
    wanted = [p.strip() for p in a.only.split(",")] if a.only else PROVIDERS
    bad = [p for p in wanted if p not in PROVIDERS]
    if bad:
        die("unknown model provider %s (choose from %s)" % (", ".join(bad), ", ".join(PROVIDERS)))
    if not re.fullmatch(r"\d{3,4}x\d{3,4}", a.viewport):
        die("--viewport looks like 390x844 or 1440x900")
    models, roster, dropped = resolve_models(wanted), {}, {}
    bins = {"codex": "codex", "gemini": "agy"}

    def check(p):
        entry = dict(models.get(p) or {}, provider=p)
        if p in bins and not shutil.which(bins[p]):
            return p, None, "%s is not installed" % bins[p]
        if entry.get("error") and not (p == "codex" and "no codex catalog" in entry["error"]):
            return p, None, entry["error"]
        seat = {"model": entry.get("model"), "effort": pick_effort(entry)}
        if p in bins:
            with tempfile.TemporaryDirectory() as tmp:
                low = (entry.get("efforts") or [None])[0]
                answer, err = ask(p, seat["model"], low, "Reply with exactly: OK", tmp, timeout=90)
            if err or "OK" not in answer:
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
    (rd / "ideas").mkdir(parents=True)
    w, h = map(int, a.viewport.split("x"))
    per = PER_PROVIDER["quick" if a.quick else "full"]
    save(rd / "run.json", {"slug": slug, "w": w, "h": h, "per_provider": per,
                           "roster": roster, "dropped": dropped})
    print("run: %s" % rd)
    for p, s in roster.items():
        print("  %s %s @%s: %d ideas, %d mockups" % (p, s["model"] or "CLI default", s["effort"] or "n/a", per, per))
    for p, why in dropped.items():
        print("  not running: %s (%s)" % (p, why))
    print("next: write %s/brief.md, then `ideas`" % rd)


# --- ideas ----------------------------------------------------------------

def parse_ideas(text, n, who):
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
            return [{k: i[k].strip() for k in IDEA_FIELDS} for i in ok[:n]]
    raise ValueError("%s gave no ideas JSON" % who)


def ideas_prompt(rd, n, taken=()):
    avoid = ""
    if taken:
        avoid = "\nAlready taken, so pitch nothing close to these:\n" + "".join(
            "- %s: %s\n" % (i["name"], i["reference"]) for i in taken)
    return IDEAS_PROMPT.format(brief=(rd / "brief.md").read_text().strip(), n=n, avoid=avoid,
                               fields="".join("- %s: %s\n" % kv for kv in IDEA_FIELDS.items()))


def all_ideas(rd):
    out = {}
    for p in PROVIDERS:
        f = rd / "ideas" / (p + ".json")
        if f.exists():
            out[p] = load(f)["ideas"]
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
    prompts = {p: ideas_prompt(rd, len(slots), taken) for p, slots in jobs.items()}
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
        for n, i in enumerate(ideas, 1):
            print("%s:%d  %s | %s | %s" % (p, n, i["name"], i["reference"], i["palette"]))
    if "claude" in jobs:
        print("Claude: give ideas/claude-prompt.md to a subagent; its JSON goes in ideas/claude.json"
              + (" (replace only ideas %s)" % [s + 1 for s in jobs["claude"]] if a.redo else ""))
    sys.exit(1 if failed else 0)


# --- plan -----------------------------------------------------------------

def fetch_skill(name):
    """Fetch the pinned Markdown once; return the directory holding it."""
    s = SKILLS[name]
    dest = CACHE / ("%s-%s" % (name, s["sha"][:12]))
    if not all((dest / f).exists() for f in s["read"]):
        with tempfile.TemporaryDirectory() as tmp:
            git = ["git", "-C", tmp]
            steps = [git + ["init", "-q"],
                     git + ["remote", "add", "origin", "https://github.com/" + s["repo"]],
                     git + ["config", "core.sparseCheckout", "true"]]
            for c in steps:
                subprocess.run(c, check=True, capture_output=True)
            (Path(tmp) / ".git/info").mkdir(exist_ok=True)
            (Path(tmp) / ".git/info/sparse-checkout").write_text(
                "".join("/%s/%s\n" % (s["path"], f) for f in s["read"]))
            for c in (["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", s["sha"]],
                      ["checkout", "-q", "FETCH_HEAD"]):
                r = subprocess.run(git + c, capture_output=True, text=True)
                if r.returncode:
                    die("could not fetch %s: %s" % (name, r.stderr.strip()[-300:]))
            for f in s["read"]:
                (dest / f).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(tmp) / s["path"] / f, dest / f)
    return dest


def assign(roster, per, skills):
    """Pair ideas with skills so each model meets each skill equally often.

    The per-provider offset keeps skills balanced when a provider has fewer
    ideas than there are skills (--quick)."""
    return [(p, n, skills[(n + off) % len(skills)])
            for off, p in enumerate(roster) for n in range(per)]


def write_build(rd, cfg, b, idea, extra=""):
    d = rd / "builds" / b["id"]
    (d / "skill").mkdir(parents=True, exist_ok=True)
    src, s = fetch_skill(b["skill"]), SKILLS[b["skill"]]
    for f in s["read"]:
        (d / "skill" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / f, d / "skill" / f)
    (d / "prompt.md").write_text(BUILD_PROMPT.format(
        cwd=d, brief=(rd / "brief.md").read_text().strip(),
        idea="".join("- %s: %s\n" % (k, idea[k]) for k in IDEA_FIELDS) + extra,
        reads="".join("- skill/%s\n" % f for f in s["read"]), skip=s["skip"],
        w=cfg["w"], h=cfg["h"], access=GEMINI_ACCESS if b["provider"] == "gemini" else ""))


def cmd_plan(a):
    rd, cfg = a.run, load(a.run / "run.json")
    if (rd / "plan.json").exists():
        die("already planned; start a new run to change the ideas")
    ideas, per = all_ideas(rd), cfg["per_provider"]
    for p in cfg["roster"]:
        try:
            ideas[p] = parse_ideas(json.dumps({"ideas": ideas.get(p, [])}), per, p)
        except ValueError as e:
            die(str(e))
    cells = assign(list(cfg["roster"]), per, list(SKILLS))
    labels = list(string.ascii_uppercase[:len(cells)])
    random.SystemRandom().shuffle(labels)
    builds = []
    for (p, n, skill), label in zip(cells, labels):
        b = {"id": "%s-%d" % (p, n + 1), "label": label, "provider": p, "skill": skill,
             "idea": ideas[p][n], "round": 1}
        write_build(rd, cfg, b, b["idea"])
        builds.append(b)
    save(rd / "plan.json", builds)
    print("%d mockups planned" % len(builds))
    print_claude_work(rd, builds)


# --- build ----------------------------------------------------------------

def check_html(path):
    """Return (problem, warnings) for a finished mockup."""
    if not path.exists():
        return "not built", []
    t = path.read_text(errors="replace")
    if len(t) < MIN_BYTES or "</html>" not in t.lower():
        return "incomplete file (%d bytes)" % len(t), []
    urls = re.findall(r"""(?:src|href)\s*=\s*["']?(https?:[^"'\s>]+)|url\(\s*["']?(https?:[^"')]+)""", t)
    hosts = {re.sub(r"https?://([^/]+).*", r"\1", a or b) for a, b in urls}
    outside = sorted(h for h in hosts if h not in ("fonts.googleapis.com", "fonts.gstatic.com"))
    # Plain links in the copy are fine; loaded assets are not, and a regex
    # cannot tell them apart, so this is a note rather than a failure.
    return None, (["refers to " + ", ".join(outside)] if outside else [])


def print_claude_work(rd, builds):
    todo = [b for b in builds if b["provider"] == "claude" and check_html(rd / "builds" / b["id"] / "index.html")[0]]
    if todo:
        print("Claude builds to hand to subagents, two at a time:")
        for b in todo:
            print("  %s/builds/%s/prompt.md" % (rd, b["id"]))


def cmd_build(a):
    rd, cfg = a.run, load(a.run / "run.json")
    builds = load(rd / "plan.json")
    todo = [b for b in builds if b["provider"] != "claude"
            and check_html(rd / "builds" / b["id"] / "index.html")[0]]
    lock, misses = threading.Lock(), {}

    def go(b):
        p, d = b["provider"], rd / "builds" / b["id"]
        with lock:
            if misses.get(p, 0) >= 2:
                print("%s skipped: two failures in a row, likely the %s quota" % (b["id"], p), flush=True)
                return False
        seat = cfg["roster"][p]
        answer, err = ask(p, seat["model"], seat["effort"], (d / "prompt.md").read_text(), d, write=True)
        problem = check_html(d / "index.html")[0]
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
        problem, warn = check_html(a.run / "builds" / b["id"] / "index.html")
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


def cmd_shoot(a):
    rd, cfg, chrome = a.run, load(a.run / "run.json"), find_chrome()
    builds = load(rd / "plan.json")
    (rd / "shots").mkdir(exist_ok=True)

    def go(b):
        src = rd / "builds" / b["id"] / "index.html"
        if check_html(src)[0]:
            return b["label"], "not built"
        # A copy under the blind label, so no path gives the maker away.
        page = rd / "mockups" / b["label"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, page)
        shot = rd / "shots" / (b["label"] + ".png")
        shot.unlink(missing_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            # Chrome clamps narrow windows, so a phone viewport goes in a frame.
            frame = Path(tmp) / "frame.html"
            frame.write_text('<!doctype html><body style="margin:0"><iframe src="%s" style="border:0;'
                             'display:block;width:%dpx;height:%dpx"></iframe>' % (page.as_uri(), cfg["w"], cfg["h"]))
            run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--user-data-dir=%s/profile" % tmp, "--window-size=%d,%d" % (cfg["w"], cfg["h"]),
                 "--force-device-scale-factor=%d" % (2 if cfg["w"] < 800 else 1),
                 "--virtual-time-budget=6000", "--screenshot=%s" % shot, frame.as_uri()], tmp, timeout=60)
        return b["label"], None if shot.exists() else "screenshot failed"

    with cf.ThreadPoolExecutor(3) as pool:
        results = sorted(pool.map(go, builds))
    for label, err in results:
        print("%s %s" % (label, err or "ok"))
    sys.exit(1 if any(e for _, e in results) else 0)


GALLERY = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>%(title)s</title><style>
body{margin:0;padding:32px;background:#e9e9e7;color:#191919;font:16px/1.45 system-ui,sans-serif}
h1{margin:0 0 4px;font-size:24px}p{margin:0 0 24px;max-width:70ch}
.grid{display:grid;gap:40px 28px;grid-template-columns:repeat(auto-fill,minmax(min(100%%,%(col)dpx),1fr))}
figure{margin:0}img{display:block;width:100%%;height:auto;background:#fff}
figcaption{padding-top:10px}b{font-size:20px}a{color:inherit}
button{margin:40px 0 24px;padding:12px 18px;font:inherit;border:1px solid #191919;background:none;cursor:pointer}
</style><h1>%(title)s</h1><p>%(intro)s</p><div class="grid">%(top)s</div>%(rest)s</html>"""


def figure(b):
    i = b["idea"]
    note = b.get("note") or i["reference"]
    return ('<figure><a href="mockups/%s/index.html" target="_blank"><img src="shots/%s.png" alt="Mockup %s"></a>'
            "<figcaption><b>%s</b> %s<br>%s</figcaption></figure>" % (
                b["label"], b["label"], b["label"], b["label"], html.escape(i["name"]), html.escape(note)))


def cmd_gallery(a):
    rd, cfg, builds = a.run, load(a.run / "run.json"), load(a.run / "plan.json")
    last = max(b["round"] for b in builds)
    ready = {b["label"]: b for b in builds if (rd / "shots" / (b["label"] + ".png")).exists()}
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
        intro = "Click one to open it live. Who made which stays hidden until you pick."
    more = ""
    if rest:
        more = ('<button onclick="this.nextElementSibling.hidden=false;this.remove()">Show the other %d</button>'
                '<div class="grid" hidden>%s</div>' % (len(rest), "".join(figure(ready[x]) for x in rest)))
    out = rd / "gallery.html"
    out.write_text(GALLERY % {"title": html.escape(cfg["slug"].replace("-", " ")), "intro": intro,
                              "col": 280 if cfg["w"] < 800 else 520,
                              "top": "".join(figure(ready[x]) for x in top), "rest": more})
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
    if check_html(a.run / "builds" / b["id"] / "index.html")[0]:
        die("mockup %s was never built" % b["label"])
    if b["round"] == 1:  # variants share one maker, so they say nothing about pairings
        seen = [x for x in builds if x["round"] == 1 and (a.run / "shots" / (x["label"] + ".png")).exists()]
        PICKS.parent.mkdir(parents=True, exist_ok=True)
        old = [json.loads(x) for x in PICKS.read_text().splitlines()] if PICKS.exists() else []
        old = [x for x in old if x["run"] != a.run.name]  # changing your mind replaces the pick
        old.append({"run": a.run.name, "date": datetime.date.today().isoformat(),
                    "picked": [b["provider"], b["skill"]],
                    "offered": [[x["provider"], x["skill"]] for x in seen]})
        PICKS.write_text("".join(json.dumps(x) + "\n" for x in old))
    print("%s is %s (%s) with %s" % (b["label"], b["idea"]["name"],
                                     cfg["roster"][b["provider"]]["model"] or b["provider"], b["skill"]))
    print("file: %s/builds/%s/index.html" % (a.run, b["id"]))


def cmd_variants(a):
    rd, cfg, builds = a.run, load(a.run / "run.json"), load(a.run / "plan.json")
    parent = by_label(builds, a.label)
    if any(b.get("parent") == parent["label"] for b in builds):
        die("%s already has variants" % parent["label"])
    source = rd / "builds" / parent["id"] / "index.html"
    if check_html(source)[0]:
        die("mockup %s was never built" % parent["label"])
    rnd = max(b["round"] for b in builds) + 1
    for n, (axis, how) in enumerate(VARIANT_AXES, 1):
        b = {"id": "%s-v%d" % (parent["id"], n), "label": "%s%d" % (parent["label"], n), "note": axis,
             "provider": parent["provider"], "skill": parent["skill"], "idea": parent["idea"],
             "round": rnd, "parent": parent["label"]}
        extra = ("\nThis direction was already built and chosen: read `picked.html`. Make a variant that keeps its "
                 "identity (palette, type, signature element, art style) and changes one thing.\n%s\n" % how)
        if a.note:
            extra += "The client's reaction to it: %s\n" % a.note
        write_build(rd, cfg, b, parent["idea"], extra)
        shutil.copyfile(source, rd / "builds" / b["id"] / "picked.html")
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
    for title, key in (("model", lambda x: x[0]), ("skill", lambda x: x[1]), ("pairing", " + ".join)):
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
    c.add_argument("slug")
    c.add_argument("--viewport", required=True, metavar="WxH")
    c.add_argument("--quick", action="store_true", help="2 mockups per model instead of 6")
    c.add_argument("--only", help="comma-separated: claude,codex,gemini")
    c.set_defaults(fn=cmd_init)
    for name, fn in (("ideas", cmd_ideas), ("plan", cmd_plan), ("build", cmd_build), ("status", cmd_status),
                     ("shoot", cmd_shoot), ("gallery", cmd_gallery), ("pick", cmd_pick), ("variants", cmd_variants)):
        c = sub.add_parser(name)
        c.add_argument("run", type=run_dir)
        c.set_defaults(fn=fn)
        if name == "ideas":
            c.add_argument("--redo", nargs="+", metavar="PROVIDER:N,N")
        if name in ("pick", "variants"):
            c.add_argument("label")
        if name == "variants":
            c.add_argument("--note", help="what the user liked or disliked")
    sub.add_parser("stats").set_defaults(fn=cmd_stats)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
