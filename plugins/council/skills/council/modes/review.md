# Mode: review

Loaded by `/council review`. Everything here runs on top of SKILL.md: the resolved roster (Step 1), the sandboxing rules (Step 2), the Grok-seats procedure, and the cost and failure rules. Seats work in `$REPO` with full read access, so `$WORKDIR` (used by the Grok salvage) is `$REPO`.

## 1. Schema

`$SP/find-schema.json`:

```json
{"type":"object","properties":{"findings":{"type":"array","items":{
  "type":"object","properties":{
    "file":{"type":"string"},
    "line":{"type":"integer"},
    "severity":{"type":"string","enum":["critical","high","medium","low"]},
    "category":{"type":"string"},
    "claim":{"type":"string"},
    "failure_scenario":{"type":"string"},
    "confidence":{"type":"string","enum":["high","medium","low"]}
  },"required":["file","line","severity","category","claim","failure_scenario","confidence"],
  "additionalProperties":false}}},
"required":["findings"],"additionalProperties":false}
```

`failure_scenario` (concrete inputs → wrong output) is mandatory because it is the field a refuter can actually attack. "This is fragile" cannot be refuted; "if `items` is empty this throws" can be checked in ten seconds.

## 2. Fan out — each in its native idiom

```bash
# codex — plain `exec`, never `exec review`: that subcommand rejects -C, refuses
# --base alongside a prompt, and ignores --output-schema (it answers in prose).
codex exec --ephemeral -s read-only -C "$REPO" $CODEX_MODEL_ARGS \
  -c model_reasoning_effort="${EFFORT:-xhigh}" \
  --output-schema "$SP/find-schema.json" -o "$SP/codex-find.json" \
  < "$SP/review-brief.md"
```

The diff target belongs in the brief, not in flags: *"Review the uncommitted changes (`git diff HEAD`)"*, or `git diff main...HEAD` when the user named a base. Append the schema to the brief too — a seat that loses the flag still answers in shape.

```bash
# grok — reads the diff itself, read-only sandbox. No --json-schema: the
# review brief already carries the schema; append the read instruction ("Explore
# the repository first: read the diff and the files it touches.") and the
# last-message instruction ("Grok seats" in SKILL.md) as brief-grok-review.md. Parse, then salvage on failure.
# Run this block with run_in_background: it can outlast a foreground Bash call.
GSID=$(python3 -c "import uuid;print(uuid.uuid4())"); echo "$GSID" > "$SP/grok-find.sid"; echo "grok session $GSID"
grok -p "$(cat "$SP/brief-grok-review.md")" -s "$GSID" \
  --cwd "$REPO" $GROK_MODEL_ARGS --sandbox read-only \
  --reasoning-effort "${GROK_EFFORT:-high}" \
  --output-format json --max-turns 20 > "$SP/grok-find.json" & p=$!
( sleep 1500; pkill -TERM -P $p; kill $p ) >/dev/null 2>&1 & w=$!; wait $p; echo "grok exit=$?"; kill $w 2>/dev/null
python3 "$SP/grok_json.py" "$SP/grok-find.json" "$SP/find-schema.json" > "$SP/grok-findings.json" || echo "grok: salvage with --resume $GSID"
```

```bash
# gemini — plan mode has no shell, so it cannot run git diff: hand it the diff
# as a file. A dedicated input dir keeps the other seats' outputs out of reach.
# The diff comes from a throwaway index so untracked files are in it — the seat
# has no shell to discover them — and an empty diff stops the launch.
mkdir -p "$SP/gemini-in" && cp "$(git -C "$REPO" rev-parse --path-format=absolute --git-path index)" "$SP/review-index"
GIT_INDEX_FILE="$SP/review-index" git -C "$REPO" add -A && GIT_INDEX_FILE="$SP/review-index" git -C "$REPO" diff --cached HEAD > "$SP/gemini-in/review.diff"
[ -s "$SP/gemini-in/review.diff" ] && (cd "$REPO" && agy -p "$(cat "$SP/gemini-access.txt") Review the change in $SP/gemini-in/review.diff against this repository: read the diff, then the files it touches. Report findings matching the schema. failure_scenario must be concrete." \
  --model "$GEMINI_MODEL" --effort "$GEMINI_EFFORT" \
  --mode plan --add-dir "$SP/gemini-in" --json-schema "$SP/find-schema.json" \
  --output-format json --print-timeout 15m > "$SP/gemini-find.json")
```

Write the same change the other seats were pointed at (`git diff main...HEAD` when the user named a base, with no throwaway index needed). An empty `review.diff` is a chair error to fix before launch, not a seat with no findings.

```text
Claude's seat — the Agent tool, same rules as "Launching a seat" in SKILL.md:
  mkdir -p "$SP/claude-out" && rm -f "$SP/claude-out/claude-find.json"

  subagent_type: "general-purpose", model: <$CLAUDE_MODEL>, effort: xhigh (clamped)
  prompt: "Review the change in <REPO> (git diff HEAD, or git diff <base>...HEAD
           when the user named a base — the same change the other seats got). Read the
           diff, then the files it touches. Change nothing in the repository.
           Write your findings, a single JSON object matching this schema, to
           $SP/claude-out/claude-find.json and also return it as your final
           message. Do not list or read anything else under $SP."
          + the schema from $SP/find-schema.json

  python3 "$SP/grok_json.py" "$SP/claude-out/claude-find.json" "$SP/find-schema.json" > "$SP/claude-findings.json"
```

Same rule: you chair, you do not file findings of your own. And same rule on the seat: `model` and `effort` explicit, the resolved alias, never the session model.

## 3. Normalize and dedupe

Merge on `file` + `line` proximity (±3) + semantic overlap of `claim`. Track which providers reported each finding — **independent co-discovery by different model families is the strongest signal available.** A bug found by two different families separately is far more likely real than one found twice by variants of the same family.

## 4. Refutation round (`--deep`)

Not a debate. Each finding goes to a **different** provider than the one that raised it:

> "Here is a claimed defect: `<claim>` / `<failure_scenario>` at `<file>:<line>`. Read the code and try to REFUTE it. Is the scenario actually reachable? Does existing validation prevent it? Default to `refuted: true` when uncertain."

Every refuter answers in this schema (`$SP/refute-schema.json`), passed the way that provider takes a schema:

```json
{"type":"object","properties":{
  "refuted":{"type":"boolean"},
  "reasoning":{"type":"string"}
},"required":["refuted","reasoning"],"additionalProperties":false}
```

A refutation that lands on Grok runs the Grok-seats way too, parsed against `$SP/refute-schema.json`: it has to read code, and a schema'd run would answer without reading.

Defaulting to refuted is deliberate — AI review's dominant failure mode is confident false positives, so the burden of proof sits with the finding.

**Bound the cost.** Refute only `critical` and `high`. State what was skipped:
`Refuted 6 of 14 findings (critical+high only); 8 medium/low reported unverified.`
Never silently truncate — silent caps read as "we checked everything."

## 5. Report

Rank: co-discovered + survived refutation → single-source + survived → refuted (listed separately, briefly).

You have the final say. If a finding survived every model but you can read the code and see it is wrong, kill it and explain. Three models agreeing is not evidence; the code is evidence.

**Keep the process out of the deliverable.** The roster, the degraded seats, and the retry story belong in the chat with the user — never in a PR description, commit message, or review comment. When the user does want provenance in a shipped artifact, name the models and nothing else.
