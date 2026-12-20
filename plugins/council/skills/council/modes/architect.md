# Mode: architect

Loaded by `/council architect`. For engineering design questions where the code is the evidence: service boundaries, data models, migration strategies, library choices. Everything here runs on top of SKILL.md: the resolved roster (Step 1), the sandboxing rules (Step 2), "Launching a seat", the Grok-seats procedure, and the cost and failure rules. Seats work in `$REPO` with full read access.

Product, design, and business questions, or a technical question that may be the wrong question for the product's stage, belong in brainstorm mode.

## 1. Write the brief

Identical prompt to every provider. Write it to `$SP/brief.md` so all providers demonstrably get the same input.

Required contents:

- The user's question **verbatim**. Do not paraphrase — your framing is a bias vector.
- Relevant constraints from CLAUDE.md/AGENTS.md and the actual stack
- *"Explore the repository before answering."* — every seat has full repo read access
- *"In `premise`, say in one sentence what must be true for this question to matter now, or leave it `\"\"` if it plainly does."* — users ask stage questions in this mode ("GCP or AWS?" with no users yet), and this field catches them without turning the mode into brainstorm
- *"Respond in a neutral technical register."*

That last line matters: if a provider's global config (`~/.codex/AGENTS.md`, grok custom rules) applies a persona, you would otherwise measure manufactured attitude and score it as genuine disagreement.

## 2. Schema

`$SP/arch-schema.json`:

```json
{"type":"object","properties":{
  "premise":{"type":"string"},
  "position":{"type":"string"},
  "reasoning":{"type":"string"},
  "risks":{"type":"array","items":{"type":"string"}},
  "key_assumption":{"type":"string"},
  "confidence":{"type":"string","enum":["high","medium","low"]}
},"required":["premise","position","reasoning","risks","key_assumption","confidence"],
"additionalProperties":false}
```

`key_assumption` is the highest-value field. Models rarely disagree on logic; they disagree because they assumed different things about scale, team size, or latency budget. Surfacing the assumption usually dissolves the disagreement or reveals it as the real question.

`premise` is `""` when the question plainly matters now. Most runs should leave it empty; a generic line ("consider your scale") counts as empty.

## 3. Fan out

Launch every seat as in "Launching a seat" (SKILL.md), in parallel: `<brief>` is `$SP/brief.md`, `<schema>` is `$SP/arch-schema.json`, `<name>` is `arch`, `$WORKDIR` is `$REPO`, and Grok gets `--max-turns 15`. The Grok seat's read instruction is *"Explore the repository first."*

## 4. Rebuttal round (skip with `--solo`)

Give every provider all *other* positions, anonymized as "Model A / Model B" — labels invite deference to brand rather than argument. Include the provider's own prior position for reference (a fresh session does not remember it).

Ask for exactly: which position is strongest and why · which is weakest and why · what did everyone miss · does seeing these change your own position (yes/no + what).

Rebuttal uses the **rebuttal-row** efforts and this schema (`$SP/rebuttal-schema.json`). The Grok seat runs it the Grok-seats way, schema in the prompt and no `--json-schema`, with a fresh `-s` session:

```json
{"type":"object","properties":{
  "strongest":{"type":"string"},
  "weakest":{"type":"string"},
  "missed":{"type":"string"},
  "position_changed":{"type":"boolean"},
  "revised_position":{"type":"string"}
},"required":["strongest","weakest","missed","position_changed","revised_position"],
"additionalProperties":false}
```

Every field is `required` because strict structured output rejects optional properties — `revised_position` is `""` when `position_changed` is false.

Position changes are the single most informative output. A model that revises under argument was reasoning; one that never budges was pattern-matching.

## 5. Synthesize

```text
CONSENSUS n/N — <the agreed position>
CONTESTED — <topic>
  codex   <position>  (assumed: <key_assumption>)
  grok    <position>  (assumed: <key_assumption>)
  gemini  <position>  (assumed: <key_assumption>)
  claude  <position>  (assumed: <key_assumption>)
  → resolves to a disagreement about <the actual root question>
CHANGED POSITION — <who moved, after what argument>
PREMISE — <only when a seat filled it with something specific: who, and what must be true>
MY CALL — <your judgment, with the failure case that decides it>
```

When two or more seats question the premise, or one does so with evidence from the repository, say so above MY CALL and offer to rerun the question in brainstorm mode, which is built for "is this the right question for now".

You are the validation layer and the chair, not a vote counter and not a competitor. If every member agrees and they are all wrong, say so — with evidence from the code. Majority is not correctness. When seats disagree on a checkable fact, **check it yourself** before synthesizing — the chair's authority comes from having read the source and holding no position it needs to win.
