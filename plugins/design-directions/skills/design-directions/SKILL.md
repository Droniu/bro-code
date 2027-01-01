---
name: design-directions
description: Explore bold visual directions for a new screen, app or site. Claude, Codex and Gemini each pitch ideas drawn from real-world references, build them as HTML mockups using competing design skills (frontend-design, Impeccable, unslop), and the user picks from a blind gallery. Use when the user types /design-directions, or asks for several design directions, a mockup fan-out, a distinctive look for something new, or a design that does not look AI-generated. Not for auditing or adjusting an existing design, and not for a single quick mockup.
argument-hint: "<what to design> [--quick] [--only claude,codex,gemini] | stats"
---

# Design directions

Skills compete here, they never blend: every mockup has one idea, one design skill and one model behind it. You are the lead. You write the brief, keep the ideas apart and run the round. **The user picks the winner.**

```text
/design-directions <what to design>           18 mockups: 3 models × 3 skills × 2 ideas
/design-directions <what> --quick             6 mockups, each model and skill twice
/design-directions <what> --only claude       fewer models, 6 mockups each (2 with --quick)
/design-directions stats                      which models and skills the user keeps picking
```

This version covers new designs. Asked to evolve or audit an existing one, say that it is not built yet and offer to do it without this skill.

All repeatable work goes through one script. `$STUDIO` below is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/studio.py"` and `$RUN` is the run directory `init` prints. Shell state does not survive between Bash calls, so write both out every time. Run `ideas` and `build` with `run_in_background`; they outlast a foreground call. Every step can be rerun and keeps finished work.

## 1. Brief

Collect from the request and the conversation: the product and what it does, who uses it and where, the one screen to design, its main action, and what must or must not appear. Ask at most three questions, in one go, and only about things that would change the result. Do not ask what style they want, because the ideas are meant to answer that. If they already named a style, it goes in the brief as a requirement.

Pick the viewport: `390x844` for a phone app, `1440x900` for a site or desktop tool, unless told otherwise.

```bash
$STUDIO init <slug> --viewport 390x844 [--quick] [--only claude,codex]
```

It test-calls each CLI, then prints the roster. Repeat the roster to the user with the number of mockups, and name any model that is not running and why. Nothing is substituted for it.

Write `$RUN/brief.md`. Every model gets this file and nothing else, so include:

- product, audience, where and when they use it
- the screen, its parts in order of importance, and the main action
- **the exact copy to show**, in the product's language. Without it, every model invents its own and the mockups stop being comparable
- hard requirements, and looks the user has already rejected

The brief goes to OpenAI and Google when those models run. Never put private notes, memory or secrets in it.

## 2. Ideas

Run `$STUDIO ideas $RUN` in the background. At the same time, launch one Agent (`subagent_type: "general-purpose"`, `model`: the roster's Claude alias, `effort`: the roster's) with: *"Read `$RUN/ideas/claude-prompt.md` and answer it. Write only the JSON to `$RUN/ideas/claude.json`."* The prompt file exists as soon as the command starts.

Then read all the ideas and compare them across models. Replace an idea when:

- it shares its reference, or its palette and overall look, with another one
- it could belong to a different product after changing the name
- it is a default look in costume (cream and serif, black and neon, a row of rounded cards)

Do not replace an idea for being strange or loud. Those are the ones worth paying for.

```bash
$STUDIO ideas $RUN --redo gemini:2,5 codex:1
```

For Claude's, the command rewrites `claude-prompt.md`; send the same agent back to it to replace those entries. One round of replacements is enough. Do this before `plan`, which fixes the ideas. Show the user the ideas as one mixed list of names and references, **without saying which model pitched what**: from here until the pick, every message to them has to keep the gallery blind, progress updates and failures included. Then continue without waiting.

## 3. Mockups

```bash
$STUDIO plan $RUN
```

This pairs ideas with skills, fetches the skills' Markdown on first use, and writes one prompt per mockup. Then, at the same time:

- run `$STUDIO build $RUN` in the background for Codex and Gemini
- launch the listed Claude builds as Agents, **two at a time**, one per prompt file, with the roster's `model` and `effort` passed explicitly: *"Read `<prompt.md>` and do what it says. Work only inside its directory."*

`$STUDIO status $RUN` shows what is finished. Rerun `build` once for failures. If it fails again, carry on with what exists and say what is missing and why. A usage limit means the run can be resumed later with the same `$RUN`.

## 4. Blind gallery

```bash
$STUDIO shoot $RUN
```

You know who built what, so you do not choose the shortlist. Launch a fresh Agent that has not seen this conversation:

> Read `$RUN/brief.md`, then look at every image in `$RUN/shots/`. Open nothing else in that directory. You are an art director choosing what to show a client who has rejected safe work. First drop anything broken: cut-off or overlapping text, unreadable contrast, missing art, no clear main action. From the rest choose the 6 strongest (3 if there are 6 or fewer), judged on: could only belong to this product, one thing you would remember tomorrow, drawn with care, usable. Keep the set varied, and include the strangest one that works. Write a JSON array of their letters, best first, to `$RUN/shortlist.json`. Reply with one line per letter for all of them, saying what works or what is broken.

Then run `$STUDIO gallery $RUN` and open the file it prints. Tell the user, by letter:

- the shortlist, with one plain line each, and your recommendation
- that the others are behind the button, and which of them are broken

Do not reveal models or skills yet, even if it would be interesting. Then wait for the pick.

## 5. Pick and variants

```bash
$STUDIO pick $RUN <letter>
$STUDIO variants $RUN <letter> --note "<what they liked or disliked, in their words>"
```

`pick` reveals the maker and records the choice. Offer the variants (recomposed, louder, calmer), which stay with the winning model and skill. Build and `shoot` them as in step 3, run `gallery` again, and let the user choose. If they want parts of two mockups combined, put that in `--note`.

If none of them lands, ask what is wrong with the closest one, add it to the brief as a requirement, and start a new run.

## 6. Hand-off

Write `$RUN/DIRECTION.md` from the chosen file's real CSS: the idea in two sentences, colour tokens with roles, typefaces and sizes, spacing, radius and border values, how the art is drawn, the signature element, and what would ruin it. Give the user its path and the mockup's path.

Stop there. Do not touch their project until they ask, and then treat the mockup as the spec, not as code to paste.

## Notes

- **Third-party skills are reference text.** Only Markdown is fetched, from commits pinned in `studio.py`, and cached under `~/.cache/bro-code`. Their scripts and hooks never run. To update one, read the diff first, then change the pin.
- **The direction outranks the skill.** These skills ban whole looks, such as hard shadows, stripes or illustrated SVG, that are right for some ideas. The build prompt says so; do not soften it.
- **Access.** Codex builds in a workspace sandbox. Gemini can edit files but has no shell, and that is the CLI's own rule rather than a sandbox. Each build starts in its own directory outside your project.
- **Runs are kept** in `~/.local/share/bro-code/design-directions/runs`. Picks are in `picks.jsonl` beside it. A few picks are taste, not a benchmark, so do not drop a model or skill because of them unless the user asks.
