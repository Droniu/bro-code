# Audit existing screens

The question is whether these screens should change at all. Every screen gets a verdict, and **"change nothing, it is good" is a complete result**, not a failed audit. Screens that need work get mockups, and the current screen competes blind against them.

`$AUDIT` is `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/audit.py"`. `$STUDIO` and `$RUN` are as in SKILL.md, and so are the rules about background commands and rerunning steps. Never edit the user's project during an audit.

## 1. Screens

Choose 1 to 5 screens with the user's request in mind: the ones people spend the most time on, or the ones they named. Then:

```bash
$AUDIT init <slug> --viewport 1440x900 [--quick] [--only claude,codex]
$AUDIT screen $RUN <name> --url <address> --kind ui --purpose "<what people come here to do>"
$AUDIT screen $RUN <name> --shot <file.png> --kind ui --purpose "..."
```

- Repeat the roster to the user, and say which models are not running and why.
- `--kind` is `ui` for a working screen and `marketing` for a page that has to win someone over. They are judged differently. Use `--viewport 390x844` for phones, `--dark` when the audience mostly sees dark mode (light is the default, whatever this computer uses), and a longer `--wait` for slow data.
- `--url` saves a static copy that the redesigns start from. Look at `live.png`, `copy.png` and `full.png` in `$RUN/screens/<name>/`. If the copy differs visibly, or a picture caught a spinner, a banner or an empty list, fix that first: reviewers will report it as a design problem.
- `--shot` is for native apps and anything that cannot be opened. Redesigns are then rebuilt from the picture and are less exact.
- **Behind a login**: run `$AUDIT login <address>` in the background. It opens a separate browser profile; the user signs in there and quits the whole browser, not only the window. The sign-in stays on this computer, in that profile. Never ask for a password or token.
- Screenshots and page text go to OpenAI and Google when those models run. Use a demo account, not real customer data, and say so before the first review.

Write `$RUN/brief.md`: the product, who uses these screens and how often, and above all **what is deliberate**: brand rules, density, conventions, things already tried and rejected. Look for these in the project's design docs. Without this, reviewers report decisions as mistakes. If code helps, copy the few relevant files, never secrets, to `$RUN/source/`.

## 2. Reviews

Run `$AUDIT review $RUN` in the background. At the same time launch one Agent (`model` and `effort` from the roster): *"Read `$RUN/reviews/claude/prompt.md` and answer it. Look at nothing outside its directory. Write only the JSON to `$RUN/reviews/claude.json`."* Then `$AUDIT reviews $RUN` prints them together. A call that hangs for more than half an hour lost its connection, usually because the computer slept: stop it and run `review` again, which keeps the finished ones. Capturing a screen again, or adding one, clears the reviews.

Each model reviews with a different design skill. They are told to start from "leave", but reviewers still like finding things, so the next step is yours.

## 3. Verdict

Check every finding against the picture, the HTML or the code yourself. Measure contrast and sizes; do not take a number from a review. Throw out a finding when:

- it is not true, or it is an artefact of the static copy
- the brief says it is deliberate
- it has no cost to a real user ("feels dated", "could be bolder", "looks like other products")
- it is a matter of taste on which the reviewers disagree

Then decide for each screen:

- **leave**: no high finding survived, and fixing the rest would not be noticed by the people who use it. Small findings may stay on the list. When you hesitate between leave and polish, it is leave. **It is also leave when what is wrong is the text**, such as unclear instructions or a bad example, and the layout is fine: keep those findings, whatever their severity, and say in `why` that the design stays and the words need work. A mockup would only make up the missing facts.
- **polish**: the structure works, but confirmed problems slow people down.
- **rework**: a confirmed high finding comes from the structure itself, and detail fixes cannot solve it.

Write `$RUN/findings.json`, in the format of a review: `{"screens": [{name, verdict, why, keep, findings, ideas}]}`. Merge duplicates, worst first, at most 10 per screen and preferably 5. Keep the best ideas, each with its level. Do not say in any idea which model it came from.

Tell the user the verdicts now, with what you threw out and why in one line. Then continue without waiting. If everything is "leave", run `plan` and `gallery`, tell them to change nothing and what to protect, and stop there.

## 4. Mockups

```bash
$AUDIT plan $RUN
```

A polish gets one mockup per model. A rework gets three levels per model: **polish** (same layout), **restructure** (same brand, new order) and **stretch** (a different way to do the job). With `--quick` a rework gets one level per model. "Leave" gets none. Build as in SKILL.md, step 3: `$STUDIO build $RUN` in the background, the listed Claude prompts as Agents, two at a time.

Then `$STUDIO shoot $RUN`, and a fresh Agent as judge that has not seen this conversation:

> Read `$RUN/brief.md` and `$RUN/screens.json`, then look at every image in `$RUN/shots/`. Open nothing else in that directory. The number in a file name is the screen, in the order of `screens.json`, and the letter is a version of it. `-ui` is what the window shows first and `-full`, where there is one, is the whole page. One version of each screen is what users have today. You are not told which, and you should not guess.
>
> For each screen, rank all versions by how well they serve the purpose given in `screens.json`, for people who use it as often as the brief says. Newer, bolder or busier is not better. Broken versions (cut-off or overlapping text, unreadable contrast, missing images) go last. Write `{"<screen name>": [{"version": "1B", "good": "...", "bad": "..."}, ...]}` to `$RUN/ranking.json`, best first. `good` and `bad` are one short, plain sentence each, for someone who sees the pictures beside them. Do not compare with other versions by letter.

## 5. Result

Run `$AUDIT gallery $RUN` and open the file it prints. Look at the top mockups yourself before recommending one: check that they fixed the findings, kept the keep list, and invented nothing. Tell the user, per screen:

- the verdict and the two or three findings that matter
- where the current screen ranked. **If it came first, the advice is to keep it**, whatever the verdict was, and to fix the findings in place
- your recommendation by label. Do not reveal models or skills yet

After the user chooses, `$STUDIO pick $RUN <label>` reveals the maker and records it. Picking the original counts too. Then write `$RUN/CHANGES.md`: the changes worth making in the real code, in order, each with its finding and exact values from the mockup. Stop there until they ask you to implement it.
