---
name: design-directions
description: Explore bold visual directions for a new screen, app or site, or audit screens that already exist. Claude, Codex and Gemini each pitch ideas drawn from real-world references and build each as a bold lead piece (hero, campaign) plus a calm UI screen, using competing design skills (frontend-design, Impeccable, unslop), and the user picks from a blind gallery. An audit gives every screen a verdict (leave, polish, rework), verified findings and before/after mockups, and may conclude that nothing should change. Use when the user types /design-directions, or asks for several design directions, a mockup fan-out, a distinctive look for something new, or a design that does not look AI-generated, or asks to audit, critique or improve the design of an existing screen, page or app. Not for a single quick mockup or for reviewing code.
argument-hint: "<what to design> [--quick] [--only claude,codex,gemini] | audit <screens> | stats"
---

# Design directions

Skills compete here, they never blend: every direction has one idea, one design skill and one model behind it. You are the lead. You write the brief, keep the ideas apart and run the round. **The user picks the winner.**

**Boldness belongs to the lead piece, never to the UI.** Each direction is two files: `lead.html`, the landing hero or campaign piece, which may be as loud as the idea wants, and `ui.html`, the working screen, which speaks the same language quietly. A UI as busy as its hero is unreadable and annoying, however good it looks in a screenshot. Volume is dealt out too: a third of the directions are lowkey (minimal, geometric), a third balanced, a third loud.

```text
/design-directions <what to design>           18 directions: 3 models × 3 skills × 2 ideas
/design-directions <what> --quick             6 directions, each model and skill twice
/design-directions <what> --only claude       fewer models, 6 directions each (2 with --quick)
/design-directions audit <screens or URL>      verdicts, findings and before/after mockups
/design-directions stats                      which models and skills the user keeps picking
```

**For an audit, read [audit.md](audit.md) and follow it instead of the steps below.** It also fits "make this screen better". Giving an existing product a whole new visual direction is not built yet: say so, and offer an audit or a new round with the current look described in the brief.

All repeatable work goes through one script. `$STUDIO` below is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/studio.py"` and `$RUN` is the run directory `init` prints. Shell state does not survive between Bash calls, so write both out every time. Run `ideas` and `build` with `run_in_background`; they outlast a foreground call. Every step can be rerun and keeps finished work.

## 1. Brief

Collect from the request and the conversation: the product and what it does, who uses it and where, the one UI screen to design, its main action, what the lead piece has to say, and what must or must not appear. Ask at most three questions, in one go, and only about things that would change the result. Do not ask what style they want, because the ideas are meant to answer that. If they already named a style, it goes in the brief as a requirement.

Pick the UI viewport: `390x844` for a phone app, `1440x900` for a desktop tool, unless told otherwise. The lead piece is a 1440x900 landing hero; pass `--lead 1080x1350` or similar when the user wants a poster or a social piece.

```bash
$STUDIO init <slug> --viewport 390x844 [--quick] [--only claude,codex]
```

It test-calls each CLI, then prints the roster. Repeat the roster to the user with the number of directions, and name any model that is not running and why. Nothing is substituted for it.

Write `$RUN/brief.md`. Every model gets this file and nothing else, so include:

- product, audience, where and when they use it
- the lead piece: what it must make someone want, and its action
- the UI screen, its parts in order of importance, and the main action
- **the exact copy**, in the product's language, under two headings: lead and UI. Without it, every model invents its own and the directions stop being comparable
- hard requirements, and looks the user has already rejected

The brief goes to OpenAI and Google when those models run. Never put private notes, memory or secrets in it.

### Real images

Some directions should use photos or screenshots, and models cannot invent those. Before asking for ideas, collect 3 to 8 files in `$RUN/assets/`:

- the user's own product screenshots and photos first. Ask whether they have any, as one of the three questions
- otherwise openly licensed photos from Wikimedia Commons or a similar source. Look at each file before keeping it, resize it to 2000px at most, and keep the licence and author
- never logos or photos of other companies, or pictures found by plain image search

Write `$RUN/assets/assets.md`: per file, its name, size, what it shows, and the credit line if one is needed. Without this file the builders are told there are no photos, and everything comes back drawn. For an abstract product that is fine: skip it and tell the user.

## 2. Ideas

Run `$STUDIO ideas $RUN` in the background. At the same time, launch one Agent (`subagent_type: "general-purpose"`, `model`: the roster's Claude alias, `effort`: the roster's) with: *"Read `$RUN/ideas/claude-prompt.md` and answer it. Write only the JSON to `$RUN/ideas/claude.json`."* The prompt file exists as soon as the command starts.

Then read all the ideas and compare them across models. Replace an idea when:

- it shares its reference, or its palette and overall look, with another one
- it could belong to a different product after changing the name
- it is a default look in costume (cream and serif, black and neon, a row of rounded cards)
- its `ui` turns the screen into the object it refers to, or a lowkey idea is not lowkey
- it is the fourth illustrated one in a row: the set needs photos, type and plain geometry too

Do not replace an idea for being strange, or a lowkey one for being plain. Both are on purpose.

```bash
$STUDIO ideas $RUN --redo gemini:2,5 codex:1
```

For Claude's, the command rewrites `claude-prompt.md`; send the same agent back to it to replace those entries. One round of replacements is enough. Do this before `plan`, which fixes the ideas. Show the user the ideas as one mixed list of names and references, **without saying which model pitched what**: from here until the pick, every message to them has to keep the gallery blind, progress updates and failures included. Then continue without waiting.

## 3. Builds

```bash
$STUDIO plan $RUN
```

This pairs ideas with skills, fetches the skills' Markdown on first use, and writes one prompt per direction. Then, at the same time:

- run `$STUDIO build $RUN` in the background for Codex and Gemini
- launch the listed Claude builds as Agents, **two at a time**, one per prompt file, with the roster's `model` and `effort` passed explicitly: *"Read `<prompt.md>` and do what it says. Work only inside its directory."*

`$STUDIO status $RUN` shows what is finished. Rerun `build` once for failures. If it fails again, carry on with what exists and say what is missing and why. A usage limit means the run can be resumed later with the same `$RUN`. If a model never delivered its ideas, `plan` refuses; go on with `$STUDIO plan $RUN --without gemini`, and say so.

## 4. Blind gallery

```bash
$STUDIO shoot $RUN
```

You know who built what, so you do not choose the shortlist. Launch a fresh Agent that has not seen this conversation:

> Read `$RUN/brief.md`, then look at every image in `$RUN/shots/`. Open nothing else in that directory. Each letter has two images: `-lead` is a landing hero or campaign piece, `-ui` is a working screen. You are an art director choosing what to show a client.
>
> Judge them differently. The lead piece: one idea you would remember tomorrow, which could only belong to this product. The UI: could someone use it ten times a day without getting tired of it? A UI that performs, with patterns behind text, themed props for controls, or more than one thing shouting, is a fault however pretty it is. Then the pair: clearly one brand, with the UI clearly quieter.
>
> Drop anything broken: cut-off or overlapping text, unreadable contrast, missing images, no clear main action. From the rest choose the 6 strongest (3 if there are 6 or fewer). A third of these are minimal on purpose: type and plain geometry, no picture. Judge those on precision, not on boldness, and include at least one of them (2 in a shortlist of 6). Write a JSON array of their letters, best first, to `$RUN/shortlist.json`. Reply with one line per letter for all of them, with what works and what is wrong in the lead piece and in the UI.

Then run `$STUDIO gallery $RUN` and open the file it prints. Tell the user, by letter:

- the shortlist, with one plain line each, and your recommendation
- that the others are behind the button, and which of them are broken

Do not reveal models or skills yet, even if it would be interesting. Then wait for the pick.

## 5. Pick and variants

```bash
$STUDIO pick $RUN <letter>
$STUDIO variants $RUN <letter> --note "<what they liked or disliked, in their words>"
```

`pick` reveals the maker and records the choice. Offer the variants (bolder lead, refined UI, stripped back), which stay with the winning model and skill. Build and `shoot` them as in step 3, run `gallery` again, and let the user choose. If they want parts of two directions combined, such as one's hero with another's UI, add `--with <other letter>` and say in `--note` what to take from it.

If none of them lands, ask what is wrong with the closest one, add it to the brief as a requirement, and start a new run.

## 6. Hand-off

Write `$RUN/DIRECTION.md` from the real CSS of the chosen files: the idea in two sentences, **what belongs to the lead material only and what the UI may use**, colour tokens with roles, typefaces and sizes, spacing, radius and border values, how the art is drawn, the signature element, and what would ruin it. Add the credits of any photos used. Give the user its path and the paths of both files.

Stop there. Do not touch their project until they ask, and then treat the mockup as the spec, not as code to paste.

## Notes

- **Third-party skills are reference text.** Only Markdown is fetched, from commits pinned in `studio.py`, and cached under `~/.cache/oligarchy`. Their scripts and hooks never run. To update one, read the diff first, then change the pin.
- **The direction outranks the skill.** These skills ban whole looks, such as hard shadows, stripes or illustrated SVG, that are right for some ideas. The build prompt says so; do not soften it.
- **Access.** Codex builds in a workspace sandbox. Gemini can edit files but has no shell, and that is the CLI's own rule rather than a sandbox. Each build starts in its own directory outside your project.
- **Runs are kept** in `~/.local/share/oligarchy/design-directions/runs`. Picks are in `picks.jsonl` beside it. A few picks are taste, not a benchmark, so do not drop a model or skill because of them unless the user asks.
