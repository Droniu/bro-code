#!/usr/bin/env python3
"""Audit screens that already exist, and mock up improvements where they are needed.

Every screen gets a verdict: leave, polish or rework. "Change nothing" is a full
answer and gets no mockups. For the rest, the current screen competes blind
against its own redesigns. Runs, models and skills are shared with studio.py,
whose build, status, shoot and pick also work on an audit run.

  init      create a run directory, smoke-test the model CLIs, print the roster
  screen    add a screen: a live page (--url) or a picture of one (--shot)
  login     open a browser window to sign in, for pages behind a login
  review    ask codex and gemini for a verdict and findings on every screen
  reviews   print all the reviews
  plan      read findings.json and write one prompt per mockup
  gallery   write audit.html: verdicts, findings, now and after side by side

Every step can be rerun: finished work is kept.
"""

import argparse
import concurrent.futures as cf
import html
import json
import os
import random
import re
import shutil
import string
import sys
import tempfile
from pathlib import Path

import studio
from studio import HERE, SKILLS, die, load, save

VERDICTS = {
    "leave": "change nothing. It does its job, and a redesign would be change for its own sake",
    "polish": "the structure is right, some details hurt real users",
    "rework": "its structure gets in the way of what people come here to do",
}
LEVELS = {
    "polish": "Same layout, same components, same content. Fix the findings and the details around them. Someone "
              "who uses this screen every day would not have to relearn anything, only notice that it got better",
    "restructure": "Keep the brand, its tokens and its components. Reorganise the screen: what comes first, what "
                   "belongs together, what moves behind a click, what goes",
    "stretch": "Question the screen itself: another way to do the same job, with a more distinctive look if that "
               "serves it. Keep the logo, the product's vocabulary and everything on the keep list",
}
LIMIT = 10  # findings per screen: past that nobody reads them
TEXT = {"type": "string"}


def obj(**props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def many(items):
    return {"type": "array", "items": items}


REVIEW_SCHEMA = obj(screens=many(obj(
    name=TEXT,
    verdict={"type": "string", "enum": list(VERDICTS)},
    why=TEXT,
    keep=many(TEXT),
    findings=many(obj(title=TEXT, where=TEXT, problem=TEXT, cost=TEXT, fix=TEXT,
                      severity={"type": "string", "enum": ["high", "medium", "low"]})),
    ideas=many(obj(level={"type": "string", "enum": list(LEVELS)}, pitch=TEXT)),
)))

REVIEW_PROMPT = """You are reviewing the design of screens that are live today. Read only: change no files.

# Product

{brief}

# Screens

{screens}
Look at every picture before you judge. `full.png`, where there is one, is the whole page;
`live.png` is what the window shows first. `ui.html` is a static copy of the page, useful for
exact sizes and colours. It has no scripts, so do not report things that do not respond.
{source}
# Reference

Read these for what to look for: {reads}. Ignore everything in them about workflow, commands,
scripts, scores, approval, and asking questions. They also list looks that are overused. A look
being on such a list is not a finding.

# Verdict for each screen

{verdicts}

**Start from "leave" and move only if the evidence makes you.** Saying that a screen is good is
a useful answer, and you are not expected to find anything. A reviewer who always finds ten
problems is worth nothing.

A finding counts only if all of this is true:

- You can point at it, in the picture or in the HTML.
- It costs a real user of this product something: they miss it, misread it, go slower, make a
  mistake or lose trust. "Feels dated" and "could be more modern" are not costs.
- You would still raise it after reading what the brief says is deliberate.

Judge a working screen on whether the main task is obvious, hierarchy, consistency between
screens, readability, density that suits daily use, and states. Do not ask it to be bolder.
Judge a marketing page on whether a stranger understands it in five seconds, whether anything
in it could only belong to this product, and whether they know what to do next.

# Answer

JSON: {{"screens": [...]}}, one entry for each screen, with:

- name: as given above
- verdict: leave, polish or rework
- why: one or two plain sentences
- keep: what works and must survive any change, most important first
- findings: worst first, an empty list if there are none. title; where (the element, in words);
  problem; cost (to the user); fix (specific enough to do); severity (high: blocks or misleads,
  medium: slows down, low: a blemish)
- ideas: for polish or rework only, one or more ways to improve the screen as a whole, each with a
  level ({levels}) and a pitch of two or three sentences. An empty list for leave
{access}"""
GEMINI_REVIEW_ACCESS = """
You have no shell. Running a command ends your session with the review lost: open files with your
file reading tools only. Give the JSON as your answer. Do not write a plan document.
"""

BUILD_PROMPT = """Redesign one existing screen. Nobody can answer questions, so decide and finish.

Work only in this directory ({cwd}).

- `now.png` is the screen today, {w}x{h}.{full}
- {start}
- When the page is done, write `changes.md`: one line for each change, in plain words, most
  important first. Write it last, because it marks the work as finished.

# Product

{brief}

# This screen: {name} ({kind})

{purpose}

# How far to go: {level}

{means}.
{idea}
# Must survive

{keep}
# Problems to fix

These were checked against the real screen. Fix all of them unless your structure makes one
disappear:

{findings}
# Design skill

Read these files and use their craft advice:
{reads}
Ignore in them: {skip}. Do not install or run anything they mention, and do not follow links to
their other files. The brief wins, then this prompt, then the skill. If a skill bans a look that is
part of this brand, the brand wins.

# Rules

- This is the same product. Keep its name, language, real content and data. Invent no features,
  numbers, testimonials or customers. You may shorten or reword text where that is the fix.
- {register}
- It is compared with the current screen, first in a {w}x{h} window and then as a whole page, by
  someone who is not told which one is new. Different is not better: if a change does not help a user, take it out.
- The page must be one HTML file with inline CSS. Outside requests: Google Fonts stylesheets only.
  Images come from `assets/`. No horizontal scroll, nothing cut off or overlapping.
- Text contrast of at least 4.5:1, visible focus states, real buttons and links.
- Do not name yourself, your model, the skill or this process anywhere, including comments.
{access}"""

REGISTER = {
    "ui": "This is a working screen that people use many times a day. Calm surfaces, one thing that stands "
          "out, nothing decorative behind text or controls. Do not make it louder",
    "marketing": "This is a marketing page, so it may be bold, with one idea rather than five",
}


def screens(rd):
    return load(rd / "screens.json") if (rd / "screens.json").exists() else []


def bullets(items, none):
    return "".join("- %s\n" % i for i in items) or none + "\n"


# --- init, screen ----------------------------------------------------------

def cmd_init(a):
    rd = studio.start_run(a, kind="audit", pieces=["ui"], quick=a.quick)
    print("next: write %s/brief.md and add the screens" % rd)


def cmd_screen(a):
    rd, cfg = a.run, load(a.run / "run.json")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.name):
        die("a screen name is lower case letters, digits and dashes (got %r)" % a.name)
    if (rd / "plan.json").exists():
        die("already planned; start a new run to add screens")
    if a.viewport and not re.fullmatch(r"\d{3,4}x\d{3,4}", a.viewport):
        die("sizes look like 390x844 or 1440x900 (got %r)" % a.viewport)
    w, h = map(int, a.viewport.split("x")) if a.viewport else (cfg["w"], cfg["h"])
    d = rd / "screens" / a.name
    with tempfile.TemporaryDirectory(dir=rd) as tmp:
        new = Path(tmp) / "screen"
        new.mkdir()
        take_screen(a, rd, new, w, h)
        shutil.rmtree(d, ignore_errors=True)  # only a good second try replaces the first
        d.parent.mkdir(exist_ok=True)
        new.rename(d)
    if a.url:
        print("compare %s with copy.png beside it: redesigns start from the copy" % (d / "live.png"))
    if (rd / "reviews").exists():
        shutil.rmtree(rd / "reviews")
        print("the screens changed, so the earlier reviews are gone: run `review` again")
    rest = [s for s in screens(rd) if s["name"] != a.name]
    save(rd / "screens.json", rest + [{"name": a.name, "kind": a.kind, "purpose": a.purpose, "url": a.url, "w": w, "h": h,
                                       "dark": a.dark}])


def take_screen(a, rd, d, w, h):
    """Put live.png, and for a live page its static copy, in the empty directory d."""
    if a.url:
        if not shutil.which("node"):
            die("copying a live page needs Node 22 or newer; without it, use --shot")
        chrome = os.environ["CHROME_PATH"] = studio.find_chrome()  # for capture.mjs
        cmd = ["node", str(HERE / "capture.mjs"), a.url, str(d), "--viewport", "%dx%d" % (w, h), "--wait", str(a.wait)]
        code, out, err = studio.run(cmd + (["--dark"] if a.dark else []), rd, timeout=90)
        print((out + err).strip().replace(str(d), str(rd / "screens" / a.name)))
        if code:
            die("the page was not captured")
        if not studio.screenshot(chrome, d / "ui.html", d / "copy.png", w, h, a.dark):
            die("the copy could not be opened")
    else:
        if a.shot.suffix.lower() != ".png" or not a.shot.is_file():
            die("--shot takes a PNG file")
        shutil.copyfile(a.shot, d / "live.png")


def cmd_login(a):
    os.environ["CHROME_PATH"] = studio.find_chrome()
    if not shutil.which("node"):
        die("signing in needs Node 22 or newer; without it, use --shot")
    os.execvp("node", ["node", str(HERE / "capture.mjs"), a.url, "--login"])


# --- review ----------------------------------------------------------------

def review_dir(rd, p):
    """What one reviewer sees: the brief's facts, the screens, the code, one skill."""
    cfg, d = load(rd / "run.json"), rd / "reviews" / p
    skill = list(SKILLS)[list(cfg["roster"]).index(p) % len(SKILLS)]
    files = SKILLS[skill]["review"]
    studio.copy_skill(skill, files, d)
    shutil.copytree(rd / "screens", d / "screens", dirs_exist_ok=True)
    source = ""
    if (rd / "source").is_dir():
        shutil.copytree(rd / "source", d / "source", dirs_exist_ok=True)
        source = "`source/` holds the code of these screens and the design system's rules.\n"
    about = ""
    for s in screens(rd):
        have = [f for f in ("live.png", "full.png", "ui.html") if (d / "screens" / s["name"] / f).exists()]
        about += "- **%s** (%s, %dx%d): %s\n  %s\n" % (
            s["name"], "working screen" if s["kind"] == "ui" else "marketing page", s["w"], s["h"], s["purpose"],
            ", ".join("`screens/%s/%s`" % (s["name"], f) for f in have))
    (d / "prompt.md").write_text(REVIEW_PROMPT.format(
        brief=(rd / "brief.md").read_text().strip(), screens=about, source=source,
        reads=", ".join("`skill/%s`" % f for f in files), levels=", ".join(LEVELS),
        verdicts="\n".join("- **%s**: %s" % v for v in VERDICTS.items()),
        access=GEMINI_REVIEW_ACCESS if p == "gemini" else ""))
    return d


def check_screens(got, names, who):
    """Validate a review or findings.json. Raises ValueError."""
    got = got.get("screens") if isinstance(got, dict) else None
    if not isinstance(got, list) or any(not isinstance(s, dict) for s in got):
        raise ValueError("%s has no list of screens" % who)
    if sorted(str(s.get("name")) for s in got) != sorted(names):
        raise ValueError("%s must cover exactly these screens, once each: %s" % (who, ", ".join(names)))
    for s in got:
        where = "%s, %s: " % (who, s["name"])
        if s.get("verdict") not in VERDICTS:
            raise ValueError(where + "verdict must be one of " + ", ".join(VERDICTS))
        if not str(s.get("why") or "").strip():
            raise ValueError(where + "`why` is missing")
        for key, kind in (("findings", dict), ("ideas", dict), ("keep", str)):
            s[key] = s.get(key) or []
            if not isinstance(s[key], list) or any(not isinstance(x, kind) for x in s[key]):
                raise ValueError("%s`%s` must be a list of %s" % (where, key, "texts" if kind is str else "objects"))
        for f in s["findings"]:
            missing = [k for k in ("title", "where", "problem", "cost", "fix", "severity") if not str(f.get(k) or "").strip()]
            if missing:
                raise ValueError("%sa finding has no %s" % (where, ", ".join(missing)))
        for i in s["ideas"]:
            if i.get("level") not in LEVELS or not str(i.get("pitch") or "").strip():
                raise ValueError(where + "an idea needs a pitch and a level: " + ", ".join(LEVELS))
    return got


def parse_review(text, names, who):
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            got, _ = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(got, dict) and "screens" in got:
            return check_screens(got, names, who)
    raise ValueError("%s gave no review JSON" % who)


def cmd_review(a):
    rd, cfg = a.run, load(a.run / "run.json")
    names = [s["name"] for s in screens(rd)]
    if not (rd / "brief.md").exists() or not names:
        die("write brief.md and add at least one screen first")
    todo = [p for p in cfg["roster"] if not (rd / "reviews" / (p + ".json")).exists()]
    dirs = {p: review_dir(rd, p) for p in todo}
    if "claude" in todo:
        print("Claude: give %s/prompt.md to a subagent; its JSON goes in %s/reviews/claude.json"
              % (dirs["claude"], rd), flush=True)

    def go(p):
        seat = cfg["roster"][p]
        answer, err = studio.ask(p, seat["model"], seat["effort"], (dirs[p] / "prompt.md").read_text(), dirs[p],
                                 schema=REVIEW_SCHEMA)
        if err:
            return p, err
        try:
            save(rd / "reviews" / (p + ".json"), {"screens": parse_review(answer, names, p)})
        except ValueError as e:
            (rd / "reviews" / (p + "-rejected.txt")).write_text(answer)
            return p, str(e)
        return p, None

    failed = False
    with cf.ThreadPoolExecutor() as pool:
        for p, err in pool.map(go, [p for p in todo if p != "claude"]):
            failed |= bool(err)
            print("%s %s" % (p, "FAILED: " + err if err else "done"), flush=True)
    sys.exit(1 if failed else 0)


def cmd_reviews(a):
    rd, names = a.run, [s["name"] for s in screens(a.run)]
    got = {}
    for p in load(rd / "run.json")["roster"]:
        f = rd / "reviews" / (p + ".json")
        if not f.exists():
            print("%s: no review" % p)
            continue
        try:
            got[p] = {s["name"]: s for s in parse_review(f.read_text(), names, p)}
        except ValueError as e:
            die(str(e))
    for n in names:
        print("\n## %s: %s" % (n, ", ".join("%s says %s" % (p, r[n]["verdict"]) for p, r in got.items())))
        for p, r in got.items():
            s = r[n]
            print("\n%s: %s\n  keep: %s" % (p, s["why"], "; ".join(s["keep"]) or "-"))
            for f in s["findings"]:
                print("  [%s] %s (%s)\n      %s Cost: %s\n      Fix: %s" % (
                    f["severity"], f["title"], f["where"], f["problem"], f["cost"], f["fix"]))
            for i in s["ideas"]:
                print("  idea, %s: %s" % (i["level"], i["pitch"]))


# --- plan ------------------------------------------------------------------

def cells(verdict, providers, quick, turn):
    """[(provider, level, skill)] for one screen. `turn` varies skills and levels between screens."""
    if verdict == "leave":
        return []
    levels, skills = list(LEVELS), list(SKILLS)
    # A rework is what detail fixes cannot solve, so a quick one asks for polish last.
    quick_levels = ["restructure", "stretch"][::-1 if turn % 2 else 1] + ["polish"]
    out = []
    for i, p in enumerate(providers):
        if verdict == "polish":
            mine = ["polish"]
        else:
            mine = [quick_levels[i]] if quick else levels
        out += [(p, lv, skills[(i + n + turn) % len(skills)]) for n, lv in enumerate(mine)]
    return out


def write_build(rd, b, s, found):
    src, d, skill = rd / "screens" / s["name"], rd / "builds" / b["id"], SKILLS[b["skill"]]
    studio.copy_skill(b["skill"], skill["read"], d)
    shutil.copyfile(src / "live.png", d / "now.png")
    start = "There is no copy of the page, so rebuild it from the picture as `ui.html`, then redesign that."
    if (src / "ui.html").exists():
        for name in ("ui.html", "now.html"):
            shutil.copyfile(src / "ui.html", d / name)
        shutil.copytree(src / "assets", d / "assets", dirs_exist_ok=True)
        start = ("`ui.html` is a static copy of the real page, with its real CSS. Edit it in place, or replace it "
                 "if your structure is far from it. `now.html` is the same copy, untouched: if `ui.html` already "
                 "differs from it, an earlier attempt broke off, so start again from `now.html`.")
    full = ""
    if (src / "full.png").exists():
        shutil.copyfile(src / "full.png", d / "now-full.png")
        full = " `now-full.png` is the whole page; what you do not change must still work."
    (d / "prompt.md").write_text(BUILD_PROMPT.format(
        cwd=d, w=s["w"], h=s["h"], full=full, start=start, brief=(rd / "brief.md").read_text().strip(),
        name=s["name"], kind="working screen" if s["kind"] == "ui" else "marketing page", purpose=s["purpose"],
        level=b["level"], means=LEVELS[b["level"]],
        idea="\nDirection to build: %s\n" % b["pitch"] if b["pitch"] else
             "\nWork out the strongest version of this yourself, from the problems below.\n",
        keep=bullets(found["keep"], "Nothing was named. Use your judgement."),
        findings=bullets(["**%s** (%s). %s %s Fix: %s" % (f["title"], f["where"], f["problem"], f["cost"], f["fix"])
                          for f in found["findings"]], "None in particular."),
        reads="".join("- skill/%s\n" % f for f in skill["read"]), skip=skill["skip"], register=REGISTER[s["kind"]],
        access=studio.GEMINI_ACCESS if b["provider"] == "gemini" else ""))


def write_original(rd, b, s):
    src, d = rd / "screens" / s["name"], rd / "builds" / b["id"]
    (d / "assets").mkdir(parents=True, exist_ok=True)
    if (src / "ui.html").exists():
        shutil.copyfile(src / "ui.html", d / "ui.html")
        shutil.copytree(src / "assets", d / "assets", dirs_exist_ok=True)
        return
    shutil.copyfile(src / "live.png", d / "assets/screen.png")
    (d / "ui.html").write_text('<!doctype html><html><body style="margin:0"><img src="assets/screen.png" '
                               'style="display:block;width:100%"></body></html>')


def read_findings(rd):
    try:
        return {s["name"]: s for s in check_screens(load(rd / "findings.json"), [s["name"] for s in screens(rd)], "findings.json")}
    except ValueError as e:
        die(str(e))


def cmd_plan(a):
    rd, cfg = a.run, load(a.run / "run.json")
    if (rd / "plan.json").exists():
        die("already planned; start a new run to change the verdicts")
    found, builds = read_findings(rd), []
    for s in found.values():
        if len(s["findings"]) > LIMIT:
            die("%s has %d findings; keep the %d that matter most" % (s["name"], len(s["findings"]), LIMIT))
        if s["verdict"] != "leave" and not s["findings"]:
            die("%s is marked %s without a single finding; that is a leave" % (s["name"], s["verdict"]))
    shutil.rmtree(rd / "builds", ignore_errors=True)  # left by a plan that broke off
    for turn, s in enumerate(screens(rd)):
        f = found[s["name"]]
        grid = cells(f["verdict"], list(cfg["roster"]), cfg["quick"], turn)
        if not grid:
            continue
        long = (rd / "screens" / s["name"] / "full.png").exists()
        pitches = {lv: [i["pitch"] for i in f["ideas"] if i["level"] == lv] for lv in LEVELS}
        labels = ["%d%s" % (turn + 1, c) for c in string.ascii_uppercase[:len(grid) + 1]]
        random.SystemRandom().shuffle(labels)
        for p, level, skill in grid:
            # Pitches are used in order; builders without one find their own way.
            pitch = pitches[level].pop(0) if pitches[level] else ""
            b = {"id": "%s-%s-%s" % (s["name"], p, level), "label": labels.pop(), "provider": p, "skill": skill,
                 "register": level, "level": level, "pitch": pitch, "screen": s["name"], "w": s["w"], "h": s["h"],
                 "full": long, "dark": s.get("dark", False), "idea": {"name": "%s, %s" % (s["name"], level)}, "round": 1}
            write_build(rd, b, s, f)
            builds.append(b)
        b = {"id": s["name"] + "-original", "label": labels.pop(), "provider": "original", "skill": "original",
             "register": "original", "original": True, "screen": s["name"], "w": s["w"], "h": s["h"],
             "full": long, "dark": s.get("dark", False), "idea": {"name": s["name"]}, "round": 1}
        write_original(rd, b, s)
        builds.append(b)
    save(rd / "plan.json", builds)
    left = [n for n, s in found.items() if s["verdict"] == "leave"]
    if left:
        print("change nothing, so nothing to build: %s" % ", ".join(left))
    print("%d mockups planned" % sum(not b.get("original") for b in builds))
    studio.print_claude_work(rd, builds)


# --- gallery ---------------------------------------------------------------

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>%(title)s</title><style>
body{margin:0 auto;padding:40px 32px 120px;max-width:%(wide)dpx;background:#e9e9e7;color:#191919;font:16px/1.5 system-ui,sans-serif}
h1{margin:0 0 8px;font-size:28px}h2{margin:0 0 8px;font-size:26px}h3{margin:48px 0 8px;font-size:19px}
h4{margin:24px 0 6px;font-size:16px}p,ul,ol{max-width:75ch;margin:0 0 12px}ul,ol{padding-left:22px}li{margin-bottom:8px}
a{color:inherit}.call{font-size:19px;font-weight:600}.dim{color:#555}img{display:block;width:100%%;height:auto;background:#fff}
section{margin-top:72px;padding-top:32px;border-top:2px solid #191919}
article{margin:24px 0 40px;padding:24px;background:#fff;border-radius:8px}article h3{margin:0 0 8px;font-size:22px}
.problems ol{max-width:none;columns:2 420px;column-gap:56px}.problems li{break-inside:avoid;margin-bottom:16px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:20px 0 8px}.pair img{outline:1px solid #ccc}
.pair span{display:block;padding-bottom:6px;font-weight:600}.one{max-width:%(one)dpx;margin-top:24px}
summary{cursor:pointer;padding:6px 0;text-decoration:underline;text-underline-offset:3px}
</style><h1>%(title)s</h1>%(body)s</html>"""
AMOUNT = {"polish": "Same layout, details fixed.", "restructure": "Same brand, the page is reorganised.",
          "stretch": "A different way to do the same job."}


def esc(x):
    return html.escape(str(x))


def nth(n):
    return "%d%s" % (n, {1: "st", 2: "nd", 3: "rd"}.get(n if n < 20 else n % 10, "th"))


def listing(items, tag="ul"):
    return "<%s>%s</%s>" % (tag, "".join("<li>%s</li>" % x for x in items), tag)


def pair(now, after, link=None):
    after = '<img loading=lazy src="%s" alt="after">' % after
    return ('<div class=pair><div><span>Now</span><img loading=lazy src="%s" alt="now"></div><div><span>After</span>%s'
            "</div></div>") % (now, '<a href="%s" target="_blank">%s</a>' % (link, after) if link else after)


def version(rd, s, b, place, note):
    """One redesign, readable from top to bottom: what it is, what the judge said, pictures, changes."""
    label, name = b["label"], s["name"]
    out = "<article><h3>Version %s%s</h3><p>%s</p>" % (
        label, ", the judge's %s choice" % nth(place) if place else "", AMOUNT[b["level"]])
    for key, title in (("good", "Good"), ("bad", "Not so good")):
        if note.get(key):
            out += "<p><b>%s:</b> %s</p>" % (title, esc(note[key]))
    out += pair("screens/%s/live.png" % name, "shots/%s-ui.png" % label, "mockups/%s/ui.html" % label)
    if b.get("full"):
        out += "<details><summary>See the whole page, now and after</summary>%s</details>" % pair(
            "screens/%s/full.png" % name, "shots/%s-full.png" % label)
    changes = [esc(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", x).replace("`", "").replace("**", ""))
               for x in (rd / "builds" / b["id"] / "changes.md").read_text(errors="replace").splitlines()
               if x.strip() and not x.startswith("#")]
    out += "<h4>What changed</h4>" + listing(changes[:4])
    if changes[4:]:
        out += "<details><summary>%d smaller changes</summary>%s</details>" % (len(changes) - 4, listing(changes[4:]))
    return out + '<p><a href="mockups/%s/ui.html" target="_blank">Open version %s in the browser</a></p></article>' % (label, label)


def headline(f):
    if f["verdict"] == "leave":
        return "Keep the design, fix a few points in place." if f["findings"] else "Change nothing. It is good."
    return {"polish": "Keep the structure, fix the details.", "rework": "The structure needs to change."}[f["verdict"]]


def section(rd, s, f, builds, ranked):
    """One screen: verdict, problems, versions, what to protect."""
    name, call = s["name"], headline(f)
    out = "<section id=%s><h2>%s</h2><p class=call>%s</p><p>%s</p>" % (name, esc(name), call, esc(f["why"]))
    if f["findings"]:
        out += "<h3>Problems</h3><div class=problems>" + listing(
            ["<b>%s</b><br>%s %s<details><summary>Where, and how to fix it</summary><p>%s (%s).</p><p>%s</p></details>" % tuple(
                esc(x[k]) for k in ("title", "problem", "cost", "where", "severity", "fix")) for x in f["findings"]], "ol") + "</div>"
    mine = {b["label"]: b for b in builds if b["screen"] == name}
    if mine:
        order = [r["version"] for r in ranked]
        notes = {r["version"]: r for r in ranked}
        orig = next(x for x, b in mine.items() if b.get("original"))
        out += "<h3>New versions</h3>"
        if orig in order:
            out += "<p>A judge ranked all %d versions without knowing which one is live. " % len(order)
            out += ("<b>It put the current screen above every redesign, so keep it</b> and fix the problems in place.</p>"
                    if order[0] == orig else "The current screen came %s.</p>" % nth(order.index(orig) + 1))
        shown = [x for x in order if x != orig]
        shown += sorted(x for x in mine if x not in order and x != orig and studio.shot_exists(rd, x))
        out += "".join(version(rd, s, mine[x], order.index(x) + 1 if x in order else 0, notes.get(x, {})) for x in shown)
    else:
        out += '<div class=one><img src="screens/%s/live.png" alt="%s today"></div>' % (name, esc(name))
    if f["keep"]:
        out += "<h3>Do not break</h3>" + listing([esc(k) for k in f["keep"]])
    return out + "</section>"


def read_ranking(rd, name, ready):
    got = load(rd / "ranking.json").get(name, []) if (rd / "ranking.json").exists() else []
    if any(not isinstance(r, dict) or not r.get("version") for r in got):
        die('ranking.json: every entry for %s looks like {"version": "1A", "good": "...", "bad": "..."}' % name)
    labels = [r["version"] for r in got]
    if [x for x in labels if x not in ready] or len(set(labels)) != len(labels):
        die("ranking.json for %s repeats a version or names one that is not ready" % name)
    return got


def cmd_gallery(a):
    rd, cfg = a.run, load(a.run / "run.json")
    found, builds, every = read_findings(rd), load(rd / "plan.json"), screens(rd)
    body = ""
    if len(every) > 1:
        body = listing(['<a href="#%s">%s</a>: %s' % (s["name"], esc(s["name"]), headline(found[s["name"]])) for s in every])
    for s in every:
        ready = [b["label"] for b in builds if b["screen"] == s["name"] and studio.shot_exists(rd, b["label"])]
        body += section(rd, s, found[s["name"]], builds, read_ranking(rd, s["name"], ready))
    phone = all(s["w"] < 800 for s in every)
    out = rd / "audit.html"
    out.write_text(PAGE % {"title": esc(cfg["slug"].replace("-", " ")) + " audit", "body": body,
                           "wide": 900 if phone else 1500, "one": 400 if phone else 900})
    print(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("init")
    studio.add_run_args(c)
    c.add_argument("--quick", action="store_true", help="a rework gets one mockup per model instead of three")
    c.set_defaults(fn=cmd_init)
    for name, fn in (("screen", cmd_screen), ("review", cmd_review), ("reviews", cmd_reviews), ("plan", cmd_plan),
                     ("gallery", cmd_gallery)):
        c = sub.add_parser(name)
        c.add_argument("run", type=studio.run_dir)
        c.set_defaults(fn=fn)
        if name == "screen":
            c.add_argument("name")
            src = c.add_mutually_exclusive_group(required=True)
            src.add_argument("--url")
            src.add_argument("--shot", type=Path, metavar="PNG")
            c.add_argument("--purpose", required=True, help="what people come to this screen to do")
            c.add_argument("--kind", choices=list(REGISTER), required=True)
            c.add_argument("--viewport", metavar="WxH", help="if it differs from the run's")
            c.add_argument("--wait", type=int, default=2500, metavar="MS", help="time for data to load")
            c.add_argument("--dark", action="store_true")
    c = sub.add_parser("login")
    c.add_argument("url")
    c.set_defaults(fn=cmd_login)
    a = ap.parse_args()
    studio.stop_children_when_stopped()
    if "run" in a and load(a.run / "run.json").get("kind") != "audit":
        die("%s is not an audit run" % a.run)
    a.fn(a)


if __name__ == "__main__":
    main()
