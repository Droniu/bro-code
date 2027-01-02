# The demo, in full

The strip in the README is a real run, not a mock-up. On 2027-01-02 the council
reviewed [#11](https://github.com/Droniu/oligarchy/pull/11), the change that
added `resolve_model.py`, the script that picks which model each seat runs.
It had been merged two weeks earlier.

```text
/council review --deep
```

| Seat | Model | First round | Second round |
|---|---|---|---|
| Codex | gpt-6.2-sol | 9 findings | judged 3 claims by others |
| Gemini | gemini-4-neon | 9 findings | judged 3 claims by others |
| Claude | opus | 9 findings | judged 5 claims by others |
| Grok | grok-4.7 | 5 findings, cut short | judged 3 claims |

Claude Code chaired and had no vote. Merged, the 32 findings came to **17
different claims**. Fourteen went to a second model, which saw "Model A" instead
of a name and was told to knock the claim down. Three came in too late for that
round. The chair then ran the code for all 17.

**15 were real bugs. 2 were documented behaviour.**

## The argument

Three seats reported the same bug on their own:

> **Codex:** "A successful default change can return the same exit status as a
> rejected model when an unrelated provider fails to resolve."
>
> **Gemini:** "On machines without Codex installed […], a successful --set or
> --unset exits 2 after mutating the config file, colliding with the exit 2
> signal for a refused edit." Later: "…making callers that check exit 2 treat a
> saved config write as a refused model."
>
> **Claude:** "Both skills tell the agent that exit 2 from a save means the
> model was refused, so a completed save reads as a refusal."

Grok had missed it, and then argued against it:

> **Grok:** "That is not the refusal the skills describe: edit_config exits 2
> before writing only when the model being saved fails (lines 272-276)…"

So the chair ran it with no Codex catalog and an empty config:

```text
$ resolve_model.py --set claude=sonnet
file:  {"claude": "sonnet"}
exit:  2
```

The setting is saved, and the exit code is the one that means "refused".
Objection overruled.

## All 17 claims

| # | Claim | Raised by | Second model | After running it |
|---|---|---|---|---|
| 1 | A successful save exits like a refusal when another provider fails | Codex, Gemini, Claude | Grok: refuted | **Real** |
| 2 | Two saves at once can erase each other (29 of 30 tries) | Codex, Claude | Gemini: stands | **Real** |
| 3 | A failed write empties the whole settings file | Codex, Claude | Gemini: stands | **Real** |
| 4 | An empty or non-text model value crashes, or corrupts the file on the next edit | Codex, Gemini, Grok | Claude: stands | **Real** |
| 5 | A signed-out Grok or Gemini vanishes from the list without an error | Gemini, Claude | Codex: stands | **Real** |
| 6 | Accepts Gemini effort levels the catalog does not list | Codex, Gemini, Claude | Grok: refuted | **Real** |
| 7 | `latest:codex` picks the `sol` family even when a `codex` family exists | Codex, Gemini | Claude: stands | **Real** |
| 8 | Saving "opus 4.8" saves plain `opus` and drops the warning | all four | Grok: refuted | **Real** |
| 9 | "Reset, then set" in one command loses the new value | Gemini, Claude | Codex: stands | **Real** |
| 10 | An unexpected Codex cache crashes every provider | Codex, Claude | Gemini: stands | **Real** |
| 11 | An empty Codex cache counts as a missing one | Codex | Claude: refuted | Documented fallback |
| 12 | Saving a Gemini name that ends in `-high` keeps the old effort | Claude | Codex: stands | **Real** |
| 13 | `latest:` with no name becomes `opus` | Gemini | Claude: stands | **Real** |
| 14 | One error message leaves out the CLI's default model | Gemini | Claude: stands | **Real** |
| 15 | A saved `null` model is ignored without a word | Grok | not judged | **Real** |
| 16 | A catalog entry with no effort name crashes | Grok | not judged | **Real** |
| 17 | A broken Codex cache counts as a missing one | Grok | not judged | Documented fallback |

## What did not go well

- Grok's first run stopped after five turns, when it tried to run the script.
  Its findings come from resuming that session once.
- Claim 8 has no neutral judge. All four seats had raised it, and Grok then
  refuted it in a fresh session that did not know that.
- Every seat and the chair can be wrong. That is why the last column exists.
