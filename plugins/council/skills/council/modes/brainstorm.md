# Mode: brainstorm

Loaded by `/council brainstorm`. For product, design, and business questions: which mockup, what to build next, pricing, positioning, build versus buy, and technical choices that may be premature for the product's stage ("GCP or AWS?" asked by a product with no users yet). Everything here runs on top of SKILL.md: the resolved roster (Step 1), the sandboxing rules (Step 2), "Launching a seat", the Grok-seats procedure, and the cost and failure rules.

Architect mode asks every seat for a position. Brainstorm asks for options, and for the frame around the question:

- **One level up is the main deliverable.** Every seat names the unstated requirements the answer depends on, says what the answer becomes when one of them is different, and says when the question is premature or the wrong question. The mockup question gets "this depends on the audience's age; do you have that data?" GCP versus AWS gets "with no users yet, one VPS is simpler, faster and cheaper than either." An answer that only answers the question as asked is half an answer.
- **Divergence is the goal.** When four model families converge, the idea is probably the conventional one, not necessarily the right one. A lone reframe is often the most valuable line in the run.
- **No source to check against.** In architect and review the code settles factual disputes. Here, market, pricing, competitor, and user-behaviour claims are unverified until the chair checks them.

## 1. Intake

Missing requirements are what the seats are for, so do not interview the user for them first: asking "who is the audience?" before the fan-out takes away the council's most valuable output. Ask only what you cannot write a brief without, at most two questions:

- What is being decided, if the question does not say.
- Material the user mentions but did not attach (mockups, numbers, a doc).

## 2. Context and access

**Default: no repository access.** Seats work in `$SP/ctx`, a directory holding only what the chair puts there, so a product question does not send your code to four vendors. It is also faster.

- Write the material into the brief itself (below). Attachments (mockups, PDFs, spreadsheets) are copied into `$SP/ctx/` and listed in the brief by file name.
- Not every CLI's file tools can read images. For each image, add a factual description to the brief: layout, copy, colours, hierarchy. Do not evaluate it ("cleaner", "more modern"), because your description is the only view some seats get, and an evaluative one decides the question for them.
- Product facts from the repository (README, positioning, pricing page) go in as quotes, not as your summary of them. Your summary is a bias vector.
- `$WORKDIR` is `$SP/ctx`. Codex needs `--skip-git-repo-check` there: outside a git repository it refuses to run without the flag (verified on codex-cli 0.166.0). Grok takes `--cwd "$SP/ctx"`, Gemini runs from `$SP/ctx`, and the Claude seat is told to read only `$SP/ctx`. The sandbox flags stay as Step 2 sets them. The Gemini working-tree snapshot is not needed, because the repository is not in the seat's workspace.

**`--repo`** gives seats `$REPO` as in architect mode, with all of Step 2 including the Gemini snapshot. Use it when the code is part of the evidence: what is already built, what is cheap to add, what the data model allows.

## 3. Write the brief

Identical prompt to every provider, written to `$SP/brief.md`:

- The user's question **verbatim**.
- The material from step 2, and the list of attached files.
- This block, verbatim:

  ```text
  Before you answer, go one level up.

  1. What does the right answer depend on that the question does not say?
     Think about audience, stage, scale, budget, team, timeline, what has
     already been tried, and what success means. Name only requirements that
     would change the answer, the most decisive first, at most three. For
     each one, say what you assumed and how the answer changes if it is
     different ("if there are no paying users yet, pick neither: one VPS
     until there are").
  2. Is this the right question for now? If another question has to be
     answered first, or the decision is premature, say which question and why.
  3. Does another field have a standard answer to this kind of problem? If it
     does, bring it in.

  If the question is well posed, say so in one line. Do not invent a reframe
  to fill the field.

  Then answer the question as asked. Give 3 to 5 distinct options, not one
  position. At least one option should be something the question's framing
  would not suggest. For each option, state the conditions under which it
  wins.
  ```

- *"Respond in a neutral register."* (same reason as architect mode: a persona in a provider's global config would otherwise read as disagreement).

Every seat gets the same block. Do not assign one seat a contrarian or "big picture" role. A role produces disagreement on demand, and the council measures genuine disagreement.

## 4. Schema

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

## 5. Fan out

Launch every seat as in "Launching a seat" (SKILL.md), in parallel: `<brief>` is `$SP/brief.md`, `<schema>` is `$SP/brainstorm-schema.json`, `<name>` is `bs`, `$WORKDIR` is as set in step 2, and Grok gets `--max-turns 8` (`15` with `--repo`). The Grok seat's read instruction is *"Read the attached files first, if there are any."* With `--repo` it is *"Explore the repository first."*

## 6. Cross-pollination round (skip with `--solo`)

This round replaces architect's rebuttal. Give every provider the other seats' answers, anonymized as "Model A / Model B" and including their reframes, plus its own answer for reference. Ask for exactly:

- Which reframe, if true, would change the decision most, and how the user could find out cheaply.
- Which option is strongest under the most likely conditions.
- One combination of two options that beats both, or `""` if none does.
- One option to drop, and why.
- What everyone missed.
- Whether this changes your recommendation (yes/no + what).

Rebuttal-row efforts. Schema `$SP/crosspoll-schema.json`; the Grok seat runs it the Grok-seats way with a fresh `-s` session:

```json
{"type":"object","properties":{
  "decisive_reframe":{"type":"string"},
  "strongest_option":{"type":"string"},
  "combination":{"type":"string"},
  "drop":{"type":"string"},
  "missed":{"type":"string"},
  "recommendation_changed":{"type":"boolean"},
  "revised_recommendation":{"type":"string"}
},"required":["decisive_reframe","strongest_option","combination","drop","missed","recommendation_changed","revised_recommendation"],
"additionalProperties":false}
```

## 7. Synthesize

Lead with the frame, because it decides whether the options matter at all:

```text
DEPENDS ON — <requirement>                     raised by <seats, or "1 seat">
  if <value A> → <option>   ·   if <value B> → <option>
  find out: <the cheapest way to learn which value holds>
QUESTION FIRST — <the question to answer before this one, and whether you agree>
FROM ELSEWHERE — <the idea from another field worth keeping>
OPTIONS — clustered; for each: who proposed it independently · wins when · riskiest assumption · cheapest test
COMBINED / DROPPED — from cross-pollination
CHANGED — <who moved, after what argument>
MY CALL — under what the user told us: <option>. If <requirement> turns out <value>, then <other option>.
          Next step: <the cheapest test, or the question to answer first>.
```

Chair rules for this mode:

- **Do not rank by headcount.** In review, independent co-discovery is the strongest signal. Here, four models trained on overlapping data drift toward the conventional answer, so agreement shows an idea is common, not that it is correct. Never drop or demote a reframe or option because only one seat raised it. Judge it on its argument.
- **Separate facts from judgment.** Seats will state market sizes, competitor features, prices, and audience statistics as if they were facts. Mark each one *unverified*, or *checked: <source>* after you check it (WebSearch, when it is available). Never turn a seat's claim into a fact by repeating it in your own voice.
- **A conditional answer is a complete answer.** When the decision depends on something only the user knows, do not guess it to force a single pick. Name the requirement, say what each value implies, and say how to find out.
- **Filter the reframes.** Drop generic ones ("it depends on your goals") and keep the ones that would change the decision. If you drop one a seat insisted on, say why in one line.
- You chair and hold no position beyond MY CALL, the same rule as every mode.

**Evidence gate.** Without `--repo` there is no `file:line` to check. A seat whose answer never mentions the material in the brief, or that answers the generic version of the question, is degraded; say which seat.
