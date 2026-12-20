# Mode: brainstorm

Loaded by `/council brainstorm`. For product, design, and business questions: which mockup, what to build next, pricing, positioning, build versus buy, and technical choices that may be premature for the product's stage ("GCP or AWS?" asked by a product with no users yet). Everything here runs on top of SKILL.md: the resolved roster (Step 1), the sandboxing rules (Step 2), "Launching a seat", the Grok-seats procedure, and the cost and failure rules.

Architect mode asks every seat for a position. Brainstorm asks for options, and for the frame around the question:

- **One level up is the main deliverable.** Every seat names the unstated requirements the answer depends on, says what the answer becomes when one of them is different, and says when the question is premature or the wrong question. The mockup question gets "this depends on the audience's age; do you have that data?" GCP versus AWS gets "with no users yet, one VPS is simpler, faster and cheaper than either." An answer that only answers the question as asked is half an answer.
- **Divergence is the goal.** On judgment calls, four model families converging usually means the idea is the conventional one, not that it is right. A lone reframe is often the most valuable line in the run.
- **No source to check against.** In architect and review the code settles factual disputes. Here, market, pricing, competitor, and user-behaviour claims are unverified until the chair checks them.

## 1. Intake

Missing requirements are what the seats are for, so do not interview the user for them first: asking "who is the audience?" before the fan-out takes away the council's most valuable output. Ask only what you cannot write a brief without, at most two questions:

- What is being decided, if the question does not say.
- Material the user mentions but did not attach (mockups, numbers, a doc).

Then settle two things yourself, without asking:

- **Shape.** A *decision* chooses between alternatives ("which mockup", "GCP or AWS"). An *exploration* asks for ideas ("how could onboarding be better", "I want ideas here"). The brief, round 2 and the synthesis differ slightly between them; the steps below say where.
- **Two-way door.** If the decision is cheap to reverse and cheap to try (a copy change, a feature flag, a setting), say so before convening: trying it is usually faster than eight sessions plus a test. Convene only if the user still wants the council.

## 2. Context and where seats work

**Default: seats are not pointed at the repository.** They start in `$CTX`, a fresh directory holding only what the chair puts there, and the brief carries the material. Create it once per council, before writing anything into it:

```bash
CTX=$(mktemp -d "${TMPDIR:-/tmp}/council-ctx.XXXXXX"); echo "CTX=$CTX"
```

`$CTX` is outside `$SP` on purpose: `$SP` holds every seat's raw output with names and picks, and a seat started next to it could read the others' answers and break both rounds' independence. A fresh directory per council also means no stale attachments from an earlier run. Like `$SP`, write the path into each command literally. This keeps a product question from sending your code to four vendors by default, and it is faster.

This is where the seats are pointed, not a wall around them. Read-only sandboxes block writes, not reads: Codex's `-s read-only`, Grok's `--sandbox read-only` and Gemini's plan mode let a seat that goes looking read files outside `$CTX`. The Claude seat runs as a subagent of this session and starts with the user's CLAUDE.md files loaded. Say "not pointed at the repo", never "no repo access", and add `claude seat: has session context` to the roster so the asymmetry is on the record.

- Write the material into the brief itself (below). Attachments (mockups, PDFs, spreadsheets) are copied into `$CTX/` and listed in the brief by file name.
- Not every CLI's file tools can read images. For each image, add a factual description to the brief: layout, copy, colours, hierarchy. Do not evaluate it ("cleaner", "more modern"), because your description is the only view some seats get, and an evaluative one decides the question for them.
- Product facts from the repository (README, positioning, pricing page) go in as quotes, not as your summary of them. Your summary is a bias vector.
- `$WORKDIR` is `$CTX`. Codex needs `--skip-git-repo-check` there: outside a git repository it refuses to run without the flag (verified on codex-cli 0.166.0). Grok takes `--cwd "$CTX"`, Gemini runs from `$CTX`, and the Claude seat is told to read only `$CTX`. The sandbox flags stay as Step 2 sets them.
- **Keep the Gemini working-tree snapshot whenever `$REPO` is non-empty**, even though the seat does not work there. Plan mode is held only by the CLI, and allow rules or a writing MCP tool can write to the repository by absolute path from any working directory. Skip it only outside a git repository.

**`--repo`** points seats at `$REPO` as in architect mode, with all of Step 2 including the Gemini snapshot. Use it when the code is part of the evidence: what is already built, what is cheap to add, what the data model allows.

## 3. Known facts

Some of what the seats would list as unknown, you already know: whether the product has users, who it is for, what has been tried, whether this mode has run before. Seats that spend their `depends_on` on those waste the run's most valuable field. Before writing the brief, collect the facts that bear on the question from:

- the user's own words in this conversation, quoted;
- the repository (README, docs, git history), quoted with the path.

Each fact goes in as a quote with its source. **Never put brain notes, auto-memory, or anything else the user's instructions keep from other vendors into the brief.** Those reach four providers. You may still use them yourself, later, when you answer a `depends_on` item or rewrite "The call" (step 8).

If you have no facts to add, leave the section out rather than writing "none".

## 4. Write the brief

Identical prompt to every provider, written to `$SP/brief.md`:

- The user's question **verbatim**.
- The material from step 2, the list of attached files, and the Known facts from step 3 under the heading *"Known facts (do not list these as unknowns)"*.
- This block, verbatim, with `<EXAMPLE>` and `<SHAPE>` filled in as described after it:

  ```text
  Before you answer, go one level up.

  1. What does the right answer depend on that the question does not say?
     For example: audience, stage, scale, budget, team, timeline, what has
     already been tried, what success means. Treat that list as a prompt,
     not a checklist. Name only requirements that would change the answer,
     the most decisive first, at most three, and none that the Known facts
     already settle. For each one, say what you assumed and how the answer
     changes if it is different. <EXAMPLE>
  2. Is this the right question for now? If another question has to be
     answered first, or the decision is premature, or it is cheap to
     reverse so that trying it beats deliberating, say so and say why.
  3. Does another field have a standard answer to this kind of problem? If it
     does, bring it in, but only if it changes which option wins.

  If the question is well posed, say so in one line. Do not invent a reframe
  to fill the field.

  Then answer the question. Give 2 to 5 options; fewer real ones beat padding.
  At least one option should be something the question's framing would not
  suggest. <SHAPE>

  For each option:
  - wins_when: the conditions under which it is the best choice.
  - riskiest_assumption: the belief that, if false, sinks it.
  - cheapest_test: the cheapest way the user could check that belief.

  recommendation: which option you would pick under the conditions you
  assumed, and what would change your pick. confidence: how sure you are of
  that recommendation, not of the options. question_first and
  from_another_field are "" when you have nothing real to put there.
  ```

- *"Respond in a neutral register."* (same reason as architect mode: a persona in a provider's global config would otherwise read as disagreement).

`<EXAMPLE>`: one worked example, **taken from a field far from the question's**, so it teaches the move without supplying the answer. For a design or product question, use: *(An example from another field: "GCP or AWS?" asked by a product with no users yet; the answer may be neither, but one VPS until there are users.)* For an infrastructure or technical question, use: *(An example from another field: choosing between two mockups; if most users are over sixty, the denser layout may lose however polished it is, so the age data matters more than the pick.)* For anything else, use whichever is further from the question.

`<SHAPE>`: for a decision, *"The options are alternatives; say which conditions make each one win."* For an exploration, *"The options are ideas and may combine; they need not exclude each other. Rank them by how much they would change the outcome for the effort."*

Every seat gets the same block. Do not assign one seat a contrarian or "big picture" role. A role produces disagreement on demand, and the council measures genuine disagreement.

## 5. Schema

`$SP/brainstorm-schema.json`:

```json
{"type":"object","properties":{
  "depends_on":{"type":"array","items":{"type":"object","properties":{
    "requirement":{"type":"string"},
    "assumed":{"type":"string"},
    "if_different":{"type":"string"}
  },"required":["requirement","assumed","if_different"],"additionalProperties":false}},
  "question_first":{"type":"string"},
  "from_another_field":{"type":"string"},
  "options":{"type":"array","items":{"type":"object","properties":{
    "option":{"type":"string"},
    "wins_when":{"type":"string"},
    "why":{"type":"string"},
    "riskiest_assumption":{"type":"string"},
    "cheapest_test":{"type":"string"}
  },"required":["option","wins_when","why","riskiest_assumption","cheapest_test"],"additionalProperties":false}},
  "recommendation":{"type":"string"},
  "confidence":{"type":"string","enum":["high","medium","low"]}
},"required":["depends_on","question_first","from_another_field","options","recommendation","confidence"],
"additionalProperties":false}
```

`question_first` and `from_another_field` are `""` when the seat has nothing real to put there; strict structured output rejects optional properties. `depends_on` and `wins_when` together turn "it depends" into a usable answer, so the synthesis is built around them. `cheapest_test` is there because a product question is settled by evidence the user can collect, and the cheapest way to collect it is usually worth more than any seat's opinion.

The schema cannot require a non-empty `options` array or non-blank strings (the Grok parser checks shape, not content). An answer with no options or blank fields is a degraded seat; see the evidence gate in step 8.

## 6. Fan out

Launch every seat as in "Launching a seat" (SKILL.md), in parallel: `<brief>` is `$SP/brief.md`, `<schema>` is `$SP/brainstorm-schema.json`, `<name>` is `bs`, `$WORKDIR` is as set in step 2, and Grok gets `--max-turns 8` (`15` with `--repo`). The Grok seat's read instruction is *"Read the attached files first, if there are any."* With `--repo` it is *"Explore the repository first."*

## 7. Cross-pollination round (skip with `--solo`)

This round replaces architect's rebuttal, and it is a premortem, not a vote. Seats that see each other's picks drift toward the conventional one; a round that asks them to pick a winner and a loser speeds that up.

**Build one pooled packet** (`$SP/pool.md`) from the round-1 answers:

- All `depends_on` items, `question_first` and `from_another_field` lines, with near-duplicates merged.
- All options, clustered: near-duplicates merged under one representative wording (quote a seat's text, do not write your own), each with an ID (`O1`, `O2`, …) and its `wins_when`, `riskiest_assumption` and `cheapest_test`.
- **No authorship** and **no `recommendation` or `confidence`.** Seats judge ideas, not each other's picks, and cannot spot their own.

Merging is chair framing, so keep it conservative: merge only options a seat would agree are the same, and keep anything in doubt separate. Every seat gets the same pool, plus one line of its own: *"Your round-one recommendation was: <its recommendation>."* Ask for exactly:

- Which reframe, if true, would change the decision most, and how the user could find out cheaply.
- Which option (by ID) is most likely to be chosen under the most likely conditions, and a **premortem** of it: assume it was chosen and failed within ninety days. What was the mechanism, what was the earliest warning, and what fact, known up front, would have flipped the choice?
- One combination of two options that beats both and removes that failure mode, or `""` if none does.
- What everyone missed.
- Whether this changes your recommendation (yes/no + what).

**Launching round 2.** Each seat gets its own brief, because of its own-recommendation line: write `$SP/cp-brief-<seat>.md` (the pool, that seat's line, and the questions above) for codex, grok, gemini and claude. Then launch as in "Launching a seat", with rebuttal-row efforts:

- `<brief>` is that seat's `$SP/cp-brief-<seat>.md`.
- `<schema>` is `$SP/crosspoll-schema.json`.
- `<name>` is `cp`. It must differ from round 1's `bs`, or round 2 overwrites round 1's answers and Grok session ids, and a salvage resumes the wrong session.
- `$WORKDIR` is the same as round 1 (`$CTX`, or `$REPO` with `--repo`).
- Grok gets a fresh `-s` session and `--max-turns 8` (`15` with `--repo`). Its read instruction is *"Check a claim against the attached files only when you need to."*
- The pool is large (a full round-1 set ran to about 50 KB in testing), so the Claude seat gets its brief by file under `$SP/claude-in/`; see "Launching a seat".

Schema `$SP/crosspoll-schema.json`, which the Grok seat gets in its prompt the Grok-seats way:

```json
{"type":"object","properties":{
  "decisive_reframe":{"type":"string"},
  "likely_choice":{"type":"string"},
  "premortem":{"type":"object","properties":{
    "mechanism":{"type":"string"},
    "earliest_warning":{"type":"string"},
    "flipping_fact":{"type":"string"}
  },"required":["mechanism","earliest_warning","flipping_fact"],"additionalProperties":false},
  "combination":{"type":"string"},
  "missed":{"type":"string"},
  "recommendation_changed":{"type":"boolean"},
  "revised_recommendation":{"type":"string"}
},"required":["decisive_reframe","likely_choice","premortem","combination","missed","recommendation_changed","revised_recommendation"],
"additionalProperties":false}
```

`combination` is `""` when no combination beats both. `revised_recommendation` is `""` when `recommendation_changed` is false. For an exploration, `likely_choice` is the idea most likely to be pursued first.

## 8. Synthesize

The user reads the synthesis cold. They saw none of the seat answers, the pool or round 2. They want to know what to do, what that depends on, and what else is on the table. Write it for that reader:

- **Rendered markdown, never a code block.** Use headings, short paragraphs, bullets and bold. No ```` ```text ```` fence, no hand-wrapped lines, no column alignment, no `→` or `·` shorthand. A fenced block is monospace, cannot render emphasis, and wraps badly at any terminal width but the one you guessed.
- **Answer first.** The call comes right after the roster line. Everything after it supports the call.
- **No internal vocabulary.** Pool IDs (`O3`), schema field names (`depends_on`, `wins_when`), "pool", "round 1" and "round 2", "LATE" and counts like "3/3" stay in the scratchpad. Name each option by what it is ("one VPS", "seeded test cases"). Say who raised something in words: "all three seats", "only gemini", "two seats independently".
- **Full sentences.** When the synthesis runs long, cut the weakest point instead of squeezing every point into a fragment. Fragments are what make a synthesis unreadable.
- **Drop what does not change the call.** A section with nothing that changes the call or the next step is left out, never padded. An empty "From another field" is the normal case.
- **One screen**, about 40 lines including the footer.
- **Process notes go last.** Degraded seats, chair mistakes a seat caught, a clean Gemini snapshot and spend go in the footer, never between pieces of advice. One exception: a write the Gemini snapshot detected goes above "The call", with its stat, as SKILL.md requires.

The shape, for a decision (adapt the words; keep the order):

```markdown
### The call

<Two to four plain sentences: the option you would pick under what the user has
told us, the one fact that would flip it and to what, and the next step.>

### What would change it

1. **<The requirement, asked as a question>?** If <value A>, <option>. If
   <value B>, <other option>. Cheapest way to find out: <…>. *(<who raised it>)*
2. <At most three, the one most likely to flip the call first. One you can
   answer yourself, from the Known facts or your own notes, says so and gives
   the answer.>

### Options

- **<Option name>.** <What it is, in one sentence.> Best when <…>. Fails if
  <riskiest assumption>. Check it by <cheapest test>. *(<who proposed it>)*
- <At most five, the likely choice first. An option first raised in round 2
  joins this list in its ranked place, not after it. Options their own
  proposers ranked last get one closing line, by name only.>

### Before you commit

- **Answer first:** <the question to settle before this one, and whether you agree>
- **How it fails:** <the likely choice's premortem: mechanism, earliest warning,
  the fact that would have flipped it>
- **Better together:** <the combination worth keeping>
- **From another field:** <the idea worth keeping>
- **Missed at first:** <a round-2 point that is not an option: a risk, a
  constraint, a flaw in the others' reasoning>

---

<One or two lines: who changed their recommendation and after what argument,
degraded seats, chair errors a seat caught, spend.>

**<The top open question from "What would change it", asked directly.>**
```

"Before you commit" holds at most four bullets, each one a full sentence that changes the call or the next step; leave out any label with nothing behind it. A seat's market, pricing, competitor or audience claim carries *(unverified)* or *(checked: <source>)* inline wherever it appears.

For an exploration, "The call" names the ideas to pursue first and in what order instead of a single pick, and "Options" is ranked by how much each idea changes the outcome for the effort. There is no forced elimination.

**End with the ask.** The last line asks the user the one or two "What would change it" items you could not answer yourself, ranked by how likely the answer is to flip the call, so they can reply without scrolling. You may now draw on brain and memory notes to answer items yourself, since nothing goes back to the seats. When the user answers, rewrite "The call" from the seats' `if_different` and `wins_when` fields, in the same plain shape. Run no new sessions. If the answer leaves a real trade-off that those fields do not cover, say so and offer a second, focused run.

Chair rules for this mode:

- **Headcount depends on the kind of claim.** For a *checkable* claim (a statement about the attached material, the repository, or something you can look up), several seats raising it independently is a reason to check it, and once checked it counts as in review mode. For a *judgment* (which option is better, which reframe matters), four models trained on overlapping data drift toward the conventional answer, so agreement shows an idea is common, not that it is correct. Never drop or demote a judgment because only one seat raised it. Judge it on its argument.
- **Separate facts from judgment.** Seats will state market sizes, competitor features, prices, and audience statistics as if they were facts. Mark each one *unverified*, or *checked: <source>* after you check it (WebSearch, when it is available). Never turn a seat's claim into a fact by repeating it in your own voice.
- **A conditional answer is a complete answer.** When the decision depends on something only the user knows, do not guess it to force a single pick. Name the requirement, say what each value implies, and ask.
- **Filter the reframes.** Drop generic ones ("it depends on your goals") and keep the ones that would change the decision. If you drop one a seat insisted on, say why in one line.
- You chair and hold no position beyond "The call", the same rule as every mode.

**Evidence gate.** Without `--repo` there is no `file:line` to check. A seat is degraded, and you say which, when its answer has no options or blank required fields, or when it answers a generic version of the question: with attachments, it never engages with them; without attachments, its options would fit any company asking anything similar.
