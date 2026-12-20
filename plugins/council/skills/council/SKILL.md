---
name: council
description: Convene a multi-model council for adversarial code review or architecture brainstorming. Fans a question or diff out to every available model CLI (Codex, Grok, Gemini) plus a Claude subagent seat bound by its brief in parallel, runs an anonymized rebuttal or refutation round, and synthesizes with disagreements surfaced. Use when the user types /council, or asks for a multi-model review, cross-model disagreement, or an architecture critique from several models at once. For one named model, use consult instead. Also use to show or change which models and efforts the council seats use by default ("make astra the council's codex", "council defaults").
argument-hint: "architect <question> [--solo] | review [--deep] [--base <branch>] | defaults"
---

# Council

Claude Code chairs. Every model — including Claude — argues from a seat with a declared model and effort; the chair holds no position of its own and validates the outcome against the source. Disagreement between seats is the deliverable, not a problem to average away.

## Usage

```text
/council architect "<question>"      positions → rebuttal → synthesis
/council architect "<q>" --solo      skip rebuttal round (faster, cheaper)
/council review                      review current diff, all providers
/council review --deep               + cross-model refutation of findings
/council review --base main          review against a base branch
/council defaults                    show / change default seat models and effort
```

Flags: `--only codex,claude` select seats — the chair always remains; omitting `claude` from the list drops Claude's seat too · `--model <m>` override the Codex model · `--claude-model <alias>` override the Claude seat model · `--grok-model <m>` override the Grok seat model · `--gemini-model <m>` override the Gemini seat model · `--effort <low|medium|high|xhigh|max>` override fan-out effort (clamped per provider). Each `<m>` is an exact slug, a family nickname, or `latest:<family>`; with no flag the seat gets its default from the resolver (see Models and reasoning effort).

When the Claude seat runs the **same model as the chair**, say so in the roster — a sibling instance holds no stake in the outcome, but the chair reasons the way its sibling argues; weigh agreement among the other families (codex, grok, gemini) a notch higher that run.

**Users name seats by model nickname**, not by provider ("drop grok, just <claude nickname> and <codex nickname>"). The resolver (Step 1) maps each nickname to its provider and newest slug from the providers' own catalogs, so new model families work without a skill update. Pass the nickname as the user said it; it turns spaces into dashes itself.

A nickname the resolver cannot place, or places at several providers, is a question for the user, never a silent substitution into somebody else's default.

**One model is not a council — that is `/consult`.** A single named model with your session's access and no rebuttal round is the lighter tool; reach for the council when you want cross-family disagreement.

## Saved defaults

Users find this from the command itself, not the README, so the skill does the explaining.

**`/council defaults`** (or "which models does /council use?"): write the catalogs as in Step 1, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py" --show --catalog …`, and print one table: provider · model · effort · source. Close with one line: *change one by saying "make <nickname> the default for <provider>" or "set <provider> effort to <level>"; "reset <provider>" goes back to the built-in default.*

**Changing a default**, whether through `/council defaults` or in plain words ("always use <nickname> for codex", "default grok effort low", "reset gemini"): run `--set <provider>=<model as said>`, `--set <provider>.effort=<level>` or `--unset <provider>` with the same `--catalog` flags, then print the table `--show` returns. This is the only way the skill writes the config file; never hand-edit it. A model the catalog lacks is refused with exit 2: show the candidates and ask. A model the user names for a single run is not a default: never save one unprompted. A saved nickname tracks its newest version (`latest:<family>`); an exact slug stays pinned. Say which one they got.

**Roster hint**: when any seat's `source` is `built-in default`, end the session's first roster line with `· defaults: /council defaults to change`. Once per session, not on every run.

## Prerequisites, cost, and data exposure

- **Provider CLIs are all optional.** The council runs with whoever is present: [Codex CLI](https://github.com/openai/codex) (`codex`), [Grok CLI](https://docs.x.ai) (`grok`), [Antigravity CLI](https://antigravity.google/docs/cli/headless/) (`agy`) for the Gemini seat. Each must be installed and authenticated by you, on your account, at your cost. The Claude seat needs no extra install.
- **A council of one is a degraded council.** With only the Claude seat available, the chair and the sole seat are the same model family. Say so plainly in the roster — the user is getting one family's opinion, not cross-model disagreement, which is the entire value proposition.
- **Data exposure:** every seat reads your code and sends what it reads to that provider's API. Read-only sandboxing keeps seats from writing to your repository; it is **not** a privacy control. Do not convene the council on codebases you may not share with those vendors.
- **Cost:** every consultation is a real session against each provider's quota. See the sessions table at the bottom. Announce before an expensive fan-out.

## Models and reasoning effort

**Always state the roster with model and effort before running**, so the user knows what they paid for:
`Council: codex <model> @xhigh · grok <model> @high · gemini <model> @xhigh · claude <alias> @xhigh — chaired by claude (no seat)` (add "models: config" when any seat came from the user's config file)

**Every seat's model comes from `${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py`**, never from a name written in this skill. Precedence, first match wins: the seat's flag (`--model`, `--grok-model`, …) → the user's config (`~/.config/bro-code/models.json`, or `$BRO_CODE_MODELS`) → the built-in defaults, which are selectors resolved against the live catalogs: newest `sol` for codex, newest unsuffixed `grok-<version>` for grok, newest `neon` for gemini, the `opus` alias for claude. Step 1 runs it. Per seat it returns `model`, the `efforts` the catalog lists for that model (`null` = unknown), and `source`. A config entry can also set `effort`, which replaces that seat's fan-out level in the table below (rebuttal stays one notch under it; `--effort` beats both). An `error` entry means that seat is off the roster with that reason, or a question for the user when the user named the model. Never fall back to a default.

What the resolver cannot know:

- **Codex**: it reads `~/.codex/models_cache.json`, hidden models excluded. With no cache it returns an error: seat codex without `-m` and say "codex: CLI default (no model catalog)" in the roster. The user's `~/.codex/config.toml` `model` is their direct-use default; the seat passes `-m` and does not read it.
- **Grok**: confirm the served model post-hoc from `.modelUsage` in the response envelope and report that.
- **Gemini**: pass the **bare** slug plus `--effort`. A suffixed slug the user copied from `agy models` resolves to its bare slug with `slug_effort` set: use that as the seat's fan-out effort unless `--effort` was given. A suffixed slug combined with `--effort` is rejected as a conflict. A model with `efforts: null` (orchestrator slugs) rejects `--effort` altogether: drop the flag and put "effort: n/a" in the roster, and seat one only when the user names it. The catalog follows the signed-in plan, so a model it lacks is an error, never a substitution. `agy` also serves Claude models, but the resolver never returns one for gemini; a Claude slug the user forces into this seat is a second Claude seat, not another family, so refuse it. The JSON envelope does not name the served model, but an unknown slug fails loudly (exit 1, `status: "ERROR"`) instead of falling back, so the requested slug is the one to report.
- **Claude seat**: the resolver returns an Agent-tool alias. A version-pinned request comes back with a `note` that the alias runs its current version: put it in the roster. **Never let the seat inherit the session model.** The Agent tool runs the main-loop model when `model` is omitted — pass `model` (and `effort`) explicitly on every seat call, both modes, every stage. "The user is running X, so the seat should be X" is exactly the drift this rule exists to stop.

**Effort is set per stage, not per mode**: the fan-out (where quality is decided) runs one notch above rebuttal/refutation (many small judgment calls; diminishing returns). Known-accepted ranges as of the verified CLI versions below: codex `low…ultra` (per-model `supported_reasoning_levels`), grok `none…xhigh` **only where the model supports effort at all**, gemini per model (the resolver's `efforts`), claude `low…max`. Grok silently ignores `--reasoning-effort` when its catalog marks the model `supports_reasoning_effort: false` — true of API-key accounts today. Check `models_cache.json` beside the `user` layer path in `grok inspect --json` → `.configSources.layers`, and report "effort: n/a" rather than claiming a level you did not get. If a CLI rejects an effort value, step down one notch and note the clamp in the roster (`agy` rejects it up front and lists the levels the model does take). **Never leave effort unset** — unset effort means unpredictable cost and non-comparable answers.

| Stage | Codex | Grok | Gemini | Claude |
|---|---|---|---|---|
| Fan-out (positions / findings) | `xhigh` | `high` | `xhigh` | `xhigh` |
| Rebuttal / refutation | `high` | `medium` | `high` | `high` |

Ceiling asymmetry is real (claude reaches `max`, codex `xhigh`, gemini `xhigh`, grok `xhigh` where effort applies at all): when providers disagree, some of that gap is intensity rather than judgment. Say so instead of scoring it as pure signal.

## Step 1 — Detect providers, then smoke-test them

`command -v` plus an auth file proves nothing: a CLI can be installed, authenticated, and still fail every call — a broken helper binary, an exhausted quota, a revoked token. **Preflight every seat with a real call, and let the answer decide the roster.** One one-turn `low`-effort session per external seat buys you a roster that is actually true.

Run each block as its **own** Bash call — one long chained command trips the permission splitter and stalls the whole detection step waiting for approval.

```bash
SP="<session scratchpad dir>/council"; mkdir -p "$SP"; REPO=$(git rev-parse --show-toplevel); echo "REPO=$REPO"
command -v codex; command -v grok; command -v agy
```

`$SP` and `$REPO` stand for those two concrete paths in every block of this skill. Shell state does not survive between Bash calls, so write them into each command literally — an unset `$REPO` hands a seat an empty path.

Resolve every seat's model before smoking it. Write the catalogs of the installed CLIs (skip the line for a CLI that is missing), then resolve. `grok models` runs in this shell, by name, for the same shell-function reason as the grok smoke test below:

```bash
grok models > "$SP/catalog-grok.txt"; agy models > "$SP/catalog-gemini.txt"
```

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py" --all --catalog grok="$SP/catalog-grok.txt" --catalog gemini="$SP/catalog-gemini.txt"
```

Drop a `--catalog` for a CLI you skipped. When the user named a seat's model (a flag or a nickname), resolve that seat on its own instead: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py" --provider <seat> --catalog … "<what they said>"`. Below, `$CODEX_MODEL`, `$GROK_MODEL`, `$GEMINI_MODEL` and `$CLAUDE_MODEL` stand for the resolved `model` values, written in literally like `$SP`. `$CODEX_MODEL_ARGS` is `-m "$CODEX_MODEL"`, or empty when codex came back with "no codex catalog" (roster: "CLI default (no model catalog)"). `$SMOKE_EFFORT` is the first, cheapest entry of that seat's `efforts`; when `efforts` is `null`, leave the effort flag out of its smoke call.

```bash
timeout 90 codex exec --ephemeral -s read-only -C "$REPO" $CODEX_MODEL_ARGS -c model_reasoning_effort="$SMOKE_EFFORT" \
  -o "$SP/smoke-codex.txt" < /dev/null "Reply with exactly: OK"; echo "codex exit=$?"; cat "$SP/smoke-codex.txt"
```

No `timeout` here: it is an external program, so `timeout 90 grok` runs the `grok` binary on PATH and skips a `grok` shell function that injects the API key or `GROK_HOME`. The seat then fails "Not signed in" on every council while direct `grok` calls work. The watchdog below stays in the current shell, so the function still applies; the decision is the parsed `OK`, not the exit code.

```bash
grok -p "Reply with exactly: OK" --cwd "$REPO" -m "$GROK_MODEL" --sandbox read-only --output-format json --max-turns 1 > "$SP/smoke-grok.json" & p=$!
( sleep 90; pkill -TERM -P $p; kill $p ) >/dev/null 2>&1 & w=$!; wait $p; echo "grok exit=$?"; kill $w 2>/dev/null
python3 -c "import json;d=json.load(open('$SP/smoke-grok.json'));print(d.get('stopReason'),'|',(d.get('text') or d.get('message') or '')[:120])"
```

```bash
(cd "$SP" && timeout 90 agy -p "Reply with exactly: OK" --model "$GEMINI_MODEL" --effort "$SMOKE_EFFORT" --mode plan \
  --output-format json > "$SP/smoke-gemini.json"); echo "gemini exit=$?"
python3 -c "import json;d=json.load(open('$SP/smoke-gemini.json'));print(d.get('status'),'|',(d.get('response') or d.get('error') or '')[:120])"
```

Smoke the model each seat will run: a plan or key without that model fails here, not mid-council. `agy login --status` exits 1 when signed out — that is `agy login` for the user to run, never a reason to seat a different provider.

A seat that does not come back `OK` **is not on the roster**. Name it and its reason in one line and convene without it. Two seats announced honestly beat four announced and two retracted mid-run.

Claude chairs and needs no smoke test. Its seat runs unless `--only` excludes `claude`.

## Step 2 — Sandboxing (non-negotiable)

Every seat has **full repository read access** and none may write to the repository. What holds each seat to that differs, strongest first: Codex and Grok run under an OS sandbox profile that blocks writes to the repository, Gemini under a CLI permission mode, and the Claude seat under its brief alone.

| Provider | Enforcement |
|---|---|
| **codex** | `-s read-only` |
| **grok** | `--sandbox read-only`: an OS profile that blocks writes to the repository and your home directory, but still allows writes to `$GROK_HOME` (`~/.grok`) and the temp dirs, and does not block network on macOS (see below) |
| **gemini** | `--mode plan` on every call — a permission mode inside the CLI, **not** an OS sandbox |
| **claude** | No sandbox: a subagent with this session's tools. Its brief must say "change nothing in the repository" — that line is the only hold |

Grok's `--permission-mode` flag only applies `default` and `bypassPermissions`; `plan` is accepted and silently ignored (verified on grok 0.2.103), so it is no longer passed — it never gated anything. `--sandbox read-only` is the entire enforcement. On grok 0.2.103 a headless grok seat **ends its whole run** (`stopReason: "Cancelled"`) the first time it reaches for a command needing approval: report that seat as degraded rather than empty. Grok 1.0.116 does not: a headless run executed a command that needed approval without asking (see the consult skill's mode notes), so on 1.x nothing but the sandbox profile holds a seat, and the profile does not reach network calls on macOS or remote MCP tools.

**What Grok's read-only profile holds.** Verified 2026-12-19 on grok 0.2.103, macOS, from a child process of a seat running `--sandbox read-only`:

- Writes into the repository and into `~` fail with `Operation not permitted`.
- Writes into `$GROK_HOME`, `/tmp` and `$TMPDIR` succeed.
- An outbound TCP connection succeeds.

Grok's own sandbox docs say the same thing: the read-only profile allows `~/.grok/` and the temp dirs for session state, and child-process network blocking is Linux-only (seccomp), a no-op on macOS. The Linux behaviour comes from the docs and was not tested here. So the profile keeps a seat out of the repository, which is all Step 2 asks of it. It does not keep the seat off the network, and it does not stop writes to scratch space outside the repo.

**MCP servers versus the sandbox** (verified 2026-12-19 on codex-cli 0.166.0 and grok 0.2.103, with a stdio probe server that writes a file into the repo when it starts and when its tool is called):

- **Codex runs MCP servers outside `-s read-only`.** The probe's own process wrote into the repo at startup. With the server's tools pre-approved (`default_tools_approval_mode = "approve"` in its `[mcp_servers.<name>]` block), the seat's tool call wrote into the repo too. Without pre-approval, `codex exec` refuses the call (`MCP tool call requires approval, but approval policy is never`). So the Codex row holds only while no server in the user's config has pre-approved tools that write. Check `~/.codex/config.toml` before seating Codex, and when one does, say so in the roster the way the Gemini row is qualified.
- **Grok runs stdio MCP servers inside the profile.** The probe's repo writes failed with `Operation not permitted`, at startup and on the tool call, even under `--permission-mode bypassPermissions`. Without bypass, a seat that reaches for an MCP tool ends `Cancelled` on grok 0.2.103, as above; on 1.x expect the call to run, so a remote MCP tool's side effects are not held back.
- **No local sandbox reaches a remote MCP server** (http/sse). What its tool does on the far side happens under any profile. This follows from where the tool runs; it was not tested.

`agy` has no read-only sandbox flag; plan mode is the enforcement, and its edges are sharp (verified on agy 1.6.1):

- **Weaker than the two rows above, and the roster says so** (`gemini <model> @xhigh · read-only by plan mode`). Codex and Grok are held by an OS sandbox profile (Codex with the MCP caveat above); the Gemini seat is held by the CLI honouring its own mode. Allow rules apply in plan mode — including any in the user's own `agy` settings — and so would a writing MCP tool. So check instead of trusting — snapshot the working tree, tracked and untracked, into a throwaway index before the Gemini seat runs:

  ```bash
  cp "$(git -C "$REPO" rev-parse --path-format=absolute --git-path index)" "$SP/gemini-index"
  GIT_INDEX_FILE="$SP/gemini-index" git -C "$REPO" add -A && GIT_INDEX_FILE="$SP/gemini-index" git -C "$REPO" write-tree > "$SP/gemini-tree.before"
  ```

  Rerun the second line into `gemini-tree.after` when the seat returns and compare the two ids. `git status` is not a substitute: it lists paths, so a second edit to an already-modified file reads the same before and after. On a difference, `git -C "$REPO" diff --stat <before> <after>` shows what changed. Report it first thing in the synthesis, with that stat, as a write during the Gemini seat's run, and attribute it to the Gemini seat unless the user says the change was theirs: Codex and Grok are sandboxed, though the Claude seat and the user's own editor share the window. Not covered: gitignored paths, `.git/` itself (hooks, config), files inside submodules or nested repositories, and anything outside `$REPO` (the seat's own state directory, `$SP`).
- **No `--mode` means no gate at all.** A headless run without it wrote files and ran shell commands with nobody asked. `--mode plan` goes on every Gemini seat call — smoke test, fan-out, rebuttal, refutation, and any retry.
- **In plan mode a shell command ends the whole run**: exit 0, `status: "SUCCESS"`, an empty `response`, and `denied_actions: [{"action":"command",…}]`. The seat has file reading, listing, and search tools and nothing else, and it has to be told so. Write this access note to `$SP/gemini-access.txt` and prepend it to the Gemini seat's brief — it describes the seat's tools, not the question, so the brief proper stays identical across seats:

  ```text
  Access note: this session is read-only and has no shell. Attempting a shell
  command ends your run with no answer. Use only your file reading, listing,
  and search tools. Answer directly; do not write a plan document.
  ```

- **Do not buy the shell back with allow rules.** `--settings '{"permissions":{"allow":["command(git diff)"]}}'` does let a plan-mode seat run that command, but `git diff --output=<file>` then writes inside the repo with only the model's manners in the way. A review seat gets the diff as a file instead (see review mode).
- Asked to change something, a plan-mode seat writes an `implementation_plan.md` under its own state directory and asks for approval. Nothing lands in the repo; an answer that is only "please approve the plan" is a degraded seat.
- `agy` has no `--cwd`: run it from inside the repo, in a subshell.

A read-only sandbox stops the model *writing to your repository*. It does **not** stop a vendor transmitting what it reads, and on macOS Grok's profile does not block a child process's own network either — see the data-exposure note above. Different threat models; never conflate them.

## Parsing provider output — the shapes differ

Envelope shapes verified 2026-09-12 against codex-cli 0.153.2, 2026-12-20 against grok 1.0.116, and 2026-12-19 against agy 1.6.1. These CLIs version independently of this skill — treat envelope drift as an expected failure mode, not a surprise.

| Provider | Where the object actually is |
|---|---|
| **codex** | Bare JSON, written straight to the `-o` file |
| **grok** | Wrapped — the final reply is at **`.result`** (and `.text`). Seats run without `--json-schema` (see below), so the chair parses the answer out of that reply. `.structuredOutput` (plus a snake-case `.structured_output` copy on 1.x) is only set by the one-turn `--json-schema` salvage call. Siblings: `.thought`, `.usage`, `.modelUsage`, `.session_id`, `.is_error`, and `.stopReason`, which is `end_turn` on grok 1.x and `EndTurn` on 0.2.x. A run that hits `--max-turns` reports `max_turn_requests` |
| **gemini** | Wrapped — real object at **`.structured_output`**. Siblings: `.status`, `.response` (prose, with the object repeated inside it), `.conversation_id`, `.num_turns`, `.usage`, `.denied_actions` (only when something was denied), `.error` (failures only) |

```bash
extract() {  # $1 = provider, $2 = file
  case "$1" in
    grok) python3 "$SP/grok_json.py" "$2" "$3" ;;  # $3 = the schema file; see "Grok seats" below
    gemini) python3 -c "import json,sys;print(json.dumps(json.load(open(sys.argv[1]))['structured_output']))" "$2" ;;
    *)    cat "$2" ;;
  esac
}
```

**Parse defensively.** If the expected shape is missing (schema change in a newer CLI), fall back to capturing the raw text output, report that provider as **degraded** in the synthesis, and never fabricate structure that isn't there. `.usage.total_tokens` and `.modelUsage` on Grok give real per-call cost — surface it when reporting an expensive run; `.modelUsage` also names the served model. Gemini's `.usage` carries token counts (`input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`) and no dollar figure.

### Grok seats: no `--json-schema` on a call that uses tools

Grok's `--json-schema` constrains **every** message the agent writes, not just its last, and the run ends at the first message that carries no tool call. Grok opens most runs with a line of intent, so a schema'd seat usually stops there: an empty `{"findings":[]}`, a placeholder ("Starting review…"), or invented findings with plausible `file:line` citations, all without reading a file.

This was verified 2026-12-19/20 with a real review brief, on grok 0.2.103 and 1.0.116, on both an API key and an X subscription login:
- With the flag, none of 19 runs produced findings from files it had read. 17 answered without reading anything, and 2 read files but hit `--max-turns` before giving an answer.
- Without the flag, every run read the repository.

Codex's `--output-schema` and Gemini's `--json-schema` shape only the final answer, which is why only Grok needs this.

So every Grok seat call (fan-out, rebuttal, refutation) follows the same three steps:

1. **Run free.** Append the schema to the brief with this instruction: *"Explore the repository first: read the diff and the files it touches before you conclude anything. Your LAST message, and only that one, is the answer: a single JSON object matching this schema, with no prose around it."* Pass no `--json-schema`. Pass a fresh `-s "$GSID"` (a UUID you choose), so the session can be resumed even when the run leaves no envelope, and write it to `$SP/<call>.sid` (`<call>` is the call's output name, such as `grok-find`): shell state does not survive between Bash calls, and salvage reads the id back from that file. Wrap the call in the same-shell watchdog from Step 1, because `--max-turns` caps turns, not time. **Launch every Grok seat block, and every salvage block, with the Bash tool's `run_in_background`**: a foreground Bash call is cut off at 10 minutes, well before these watchdogs fire.
2. **Parse.** Pull the last JSON object that matches the schema (required keys, types, enums, no extra keys, nested items included) out of the reply. Write the parser once per council whenever Grok or Claude is seated — the Claude seat's `$SP/claude*.json` files go through it too (a file that is itself a matching object passes as-is):

   ```bash
   cat > "$SP/grok_json.py" <<'EOF'
   import json, sys
   env_path, schema_path = sys.argv[1], sys.argv[2]
   schema = json.load(open(schema_path))
   TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "number": (int, float)}
   def ok(v, s):
       t = s.get("type")
       if t == "integer":
           if not isinstance(v, int) or isinstance(v, bool):
               return False
       elif isinstance(t, str) and t in TYPES and (not isinstance(v, TYPES[t]) or (t == "number" and isinstance(v, bool))):
           return False
       if "enum" in s and v not in s["enum"]:
           return False
       if isinstance(v, dict):
           props = s.get("properties", {})
           if not all(k in v for k in s.get("required", [])):
               return False
           if s.get("additionalProperties") is False and any(k not in props for k in v):
               return False
           return all(ok(v[k], props[k]) for k in v if k in props)
       if isinstance(v, list) and "items" in s:
           return all(ok(x, s["items"]) for x in v)
       return True
   try:
       env = json.load(open(env_path))
   except Exception as e:
       sys.exit("no envelope: %s" % e)
   if isinstance(env, dict) and ok(env, schema):
       obj = env  # a bare answer file, such as the Claude seat's
   else:
       obj = env.get("structuredOutput") or env.get("structured_output")
   if not (isinstance(obj, dict) and ok(obj, schema)):
       obj = None
       text, dec = env.get("result") or env.get("text") or "", json.JSONDecoder()
       for i, ch in enumerate(text):
           if ch == "{":
               try:
                   cand, _ = dec.raw_decode(text, i)
               except ValueError:
                   continue
               if isinstance(cand, dict) and ok(cand, schema):
                   obj = cand
   if obj is None:
       sys.exit("no answer matching the schema (stopReason=%s)" % env.get("stopReason"))
   print(json.dumps(obj))
   EOF
   ```

3. **Salvage once.** When the parse fails (the watchdog fired and left no envelope, the run hit `--max-turns`, or the reply holds no matching JSON), resume the same session for one tool-free turn with the schema on. Pass `-m` again, and pass low effort: the turn only writes up what the seat already read. Even so it reasons over the whole session, so it took 6 minutes in testing (16 minutes at high effort), and it gets its own watchdog. `<call>` and `<answer>` are the failed call's output and answer names (`grok-find` and `grok-findings` in review mode), so parallel rebuttal or refutation salvages don't overwrite each other, and the salvaged answer lands where the failed parse left an empty file:

   Tool-free means two flags. `--tools todo_write` is an allowlist holding one tool that cannot read anything, and `--disallowed-tools search_tool,use_tool` removes the MCP meta-tools that an allowlist leaves in place. Without them, a file read or MCP lookup can use up the single turn before any JSON is written. Verified 2026-12-20 on grok 1.0.116: with both flags a one-turn run had no tools to call and answered in one turn, and a salvage made this way returned 4 schema-valid findings. `--tools ""` and `--tools none` leave every tool in place (the CLI warns that `none` "names no tool").

   ```bash
   GSID=$(cat "$SP/<call>.sid"); [ -n "$GSID" ] || { echo "no grok session id for <call>"; exit 1; }
   grok -p "Stop exploring. Report what you found, using only what you actually read, as JSON matching the schema." \
     --resume "$GSID" --cwd "$REPO" $GROK_MODEL_ARGS --sandbox read-only --reasoning-effort low \
     --tools todo_write --disallowed-tools search_tool,use_tool \
     --output-format json --json-schema "$(cat "$SP/<schema>.json")" --max-turns 1 > "$SP/<call>-salvage.json" & p=$!
   ( sleep 900; pkill -TERM -P $p; kill $p ) >/dev/null 2>&1 & w=$!; wait $p; echo "grok salvage exit=$?"; kill $w 2>/dev/null
   python3 "$SP/grok_json.py" "$SP/<call>-salvage.json" "$SP/<schema>.json" > "$SP/<answer>.json"
   ```

   Expect to need it. In testing a 20-turn review seat used every turn (8.5 minutes) before it wrote an answer, and salvage turned that run and two watchdog-killed runs into 7–10 schema-valid findings each.

   A salvaged seat answered from a cut-short run, so report it as **cut short** in the roster, not as a full seat. If salvage fails too, the seat has no position.

The evidence gate in Failure handling still applies to whatever comes back. A one-turn finish, or findings with no `file:line` the seat could have read, is a degraded seat.

## Mode: architect

### 2a. Write the brief

Identical prompt to every provider. Write it to `$SP/brief.md` so all providers demonstrably get the same input.

Required contents:

- The user's question **verbatim**. Do not paraphrase — your framing is a bias vector.
- Relevant constraints from CLAUDE.md/AGENTS.md and the actual stack
- *"Explore the repository before answering."* — every seat has full repo read access
- *"Respond in a neutral technical register."*

That last line matters: if a provider's global config (`~/.codex/AGENTS.md`, grok custom rules) applies a persona, you would otherwise measure manufactured attitude and score it as genuine disagreement.

### 2b. Schema

`$SP/arch-schema.json`:

```json
{"type":"object","properties":{
  "position":{"type":"string"},
  "reasoning":{"type":"string"},
  "risks":{"type":"array","items":{"type":"string"}},
  "key_assumption":{"type":"string"},
  "confidence":{"type":"string","enum":["high","medium","low"]}
},"required":["position","reasoning","risks","key_assumption","confidence"],
"additionalProperties":false}
```

`key_assumption` is the highest-value field. Models rarely disagree on logic; they disagree because they assumed different things about scale, team size, or latency budget. Surfacing the assumption usually dissolves the disagreement or reveals it as the real question.

### 2c. Fan out — parallel, one message, multiple Bash calls

```bash
# codex — repo access. $CODEX_MODEL_ARGS is "-m <resolved model>", or empty
# only when the resolver found no codex catalog (roster: "CLI default").
codex exec --ephemeral -s read-only -C "$REPO" $CODEX_MODEL_ARGS \
  -c model_reasoning_effort="${EFFORT:-xhigh}" \
  --output-schema "$SP/arch-schema.json" -o "$SP/codex.json" \
  < /dev/null "$(cat "$SP/brief.md")"
```

```bash
# grok — repo access, read-only sandbox. $GROK_MODEL_ARGS is "-m <resolved model>".
# Drop --reasoning-effort when effort is n/a.
# No --json-schema: brief-grok.md is the brief plus the schema and the
# last-message instruction ("Grok seats" above). Parse, then salvage on failure.
# Run this block with run_in_background: it can outlast a foreground Bash call.
GSID=$(python3 -c "import uuid;print(uuid.uuid4())"); echo "$GSID" > "$SP/grok.sid"; echo "grok session $GSID"
grok -p "$(cat "$SP/brief-grok.md")" -s "$GSID" --cwd "$REPO" $GROK_MODEL_ARGS \
  --sandbox read-only \
  --reasoning-effort "${GROK_EFFORT:-high}" \
  --output-format json --max-turns 15 > "$SP/grok.json" & p=$!
( sleep 1500; pkill -TERM -P $p; kill $p ) >/dev/null 2>&1 & w=$!; wait $p; echo "grok exit=$?"; kill $w 2>/dev/null
python3 "$SP/grok_json.py" "$SP/grok.json" "$SP/arch-schema.json" > "$SP/grok-answer.json" || echo "grok: salvage with --resume $GSID"
```

```bash
# gemini — no --cwd, so run from the repo. --mode plan is the read-only
# enforcement; the access note (Step 2) goes in front of the shared brief.
# Bare model slug + --effort. Real object lands at .structured_output.
# $GEMINI_MODEL and $GEMINI_EFFORT stand for the resolved slug and level: write
# them into the command literally — shell state does not survive between Bash
# calls, and an unset variable must not quietly become a different model.
(cd "$REPO" && agy -p "$(cat "$SP/gemini-access.txt" "$SP/brief.md")" \
  --model "$GEMINI_MODEL" --effort "$GEMINI_EFFORT" \
  --mode plan --json-schema "$SP/arch-schema.json" \
  --output-format json --print-timeout 15m > "$SP/gemini.json")
```

```text
Claude's seat — the Agent tool (subagents run in the background, in parallel
with the Bash seats above):

  subagent_type: "general-purpose"
  model:  <$CLAUDE_MODEL>        the resolved alias, written in literally
  effort: xhigh                  the stage's Claude effort from the table,
                                 clamped to low…max (the Agent tool takes
                                 nothing else; a config "ultra" becomes max,
                                 "none"/"minimal" become low — note the clamp)
  prompt: <the literal text of $SP/brief.md>
          + the schema from $SP/arch-schema.json
          + "Change nothing in the repository. Write your answer, a single
             JSON object matching the schema, to $SP/claude-out/claude.json,
             and also return it as your final message. Do not list or read
             anything else under $SP: other seats' work is there, and your
             position must be your own."

The seat has this session's file tools and $SP holds the other seats' raw,
un-anonymized output, so that last line is the only thing keeping its answer
independent — the same kind of hold as "change nothing". Never name another
seat's file to it.

Before launching, clear the stage's output file so an earlier run's answer
can never pass for this one ($SP survives across councils in a session):

  mkdir -p "$SP/claude-out" && rm -f "$SP/claude-out/claude.json"

Read the brief and paste its text into the prompt. Assert it is non-empty
before launching: a seat handed an empty brief burns a full run refusing to
invent a position from nothing. Treat a seat that reports an empty task as a
re-launch, not as a position.

When the agent finishes, validate the file, never the notification (task
notifications truncate long results):

  python3 "$SP/grok_json.py" "$SP/claude-out/claude.json" "$SP/arch-schema.json" > "$SP/claude-answer.json"

On failure, SendMessage the same agent id once with the parser's error and ask
it to rewrite the file; it keeps its context, so this costs one short turn.
Still failing → report the seat as degraded, like any other seat.

Every Claude seat call — fan-out, rebuttal, refutation — goes this way, with
that stage's effort and schema and its own output file under $SP/claude-out
(claude-rebuttal.json, claude-refute-<n>.json), cleared before launch. A
rebuttal agent gets the other positions only as the anonymized text in its
prompt. Rebuttal and refutation are fresh agents, like the
other seats' fresh sessions, not a SendMessage to the fan-out agent.

If this session's Agent tool has no effort parameter (older Claude Code),
launch without it and flag the seat "effort: session default (uncontrolled)"
in the roster so the asymmetry is on the record.
```

`model` is the resolved Claude alias, written in literally, never the session model.

**You do not hold a position yourself.** You are the chair. Claude's argument comes from the subagent, on the record with a declared model and effort exactly like the other seats. If you both argue a position and judge the outcome, you are scoring your own case — and synthesis is precisely where a thumb on the scale does the most damage.

### 2d. Rebuttal round (skip with `--solo`)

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

### 2e. Synthesize

```text
CONSENSUS n/N — <the agreed position>
CONTESTED — <topic>
  codex   <position>  (assumed: <key_assumption>)
  grok    <position>  (assumed: <key_assumption>)
  gemini  <position>  (assumed: <key_assumption>)
  claude  <position>  (assumed: <key_assumption>)
  → resolves to a disagreement about <the actual root question>
CHANGED POSITION — <who moved, after what argument>
MY CALL — <your judgment, with the failure case that decides it>
```

You are the validation layer and the chair, not a vote counter and not a competitor. If every member agrees and they are all wrong, say so — with evidence from the code. Majority is not correctness. When seats disagree on a checkable fact, **check it yourself** before synthesizing — the chair's authority comes from having read the source and holding no position it needs to win.

## Mode: review

### 3a. Schema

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

### 3b. Fan out — each in its native idiom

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
# review brief already carries the schema; append the last-message instruction
# ("Grok seats" above) as brief-grok-review.md. Parse, then salvage on failure.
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
Claude's seat — the Agent tool, same rules as architect mode:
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

### 3c. Normalize and dedupe

Merge on `file` + `line` proximity (±3) + semantic overlap of `claim`. Track which providers reported each finding — **independent co-discovery by different model families is the strongest signal available.** A bug found by two different families separately is far more likely real than one found twice by variants of the same family.

### 3d. Refutation round (`--deep`)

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

### 3e. Report

Rank: co-discovered + survived refutation → single-source + survived → refuted (listed separately, briefly).

You have the final say. If a finding survived every model but you can read the code and see it is wrong, kill it and explain. Three models agreeing is not evidence; the code is evidence.

**Keep the process out of the deliverable.** The roster, the degraded seats, and the retry story belong in the chat with the user — never in a PR description, commit message, or review comment. When the user does want provenance in a shipped artifact, name the models and nothing else.

## Cost

Every consultation is a real session doing real work against each provider's quota.

Full roster is 4 seats — codex, grok, gemini, claude. Sessions per run:

| Command | Sessions |
|---|---|
| `architect --solo` | 4 |
| `architect` | 8 (4 fan-out + 4 rebuttal) |
| `review` | 4 |
| `review --deep` | 4 + one per critical/high finding |

- `--deep` is the expensive path — never make it the default
- **Cap every seat.** Grok takes `--max-turns` plus the same-shell watchdog. Grok writes its envelope only when the run ends, so a killed seat leaves an empty file, and the `--resume` salvage is the only way to get its findings; wrap codex in `timeout 900`; gemini takes `--print-timeout` (a timeout returns partial output); give the Claude seat an explicit turn budget in its brief plus a wall-clock watchdog. An uncapped seat can run for hours and return nothing, turning a four-seat council into one.
- **Say how long it will take.** A seat with repo access runs for minutes, not seconds, and a full architect run with the rebuttal round can take half an hour. Quote that up front — half an hour is a different product from "a couple of minutes".
- Announce before an expensive fan-out: *"4 seats, repo access, ~30 min, 8 sessions. Go?"*
- **Report what it cost.** Grok's envelope carries `total_cost_usd` and `usage`, codex reports tokens, gemini reports tokens and — on a subscription login — draws down a plan quota: run `agy usage` before and after and report the change in the five-hour and weekly meters. Add one spend line to the synthesis for a metered run, and write "cost not reported" rather than implying it was free.
- Narrow with `--only` or `--effort medium` when the question doesn't warrant full depth

## Failure handling

Providers fail independently and that is fine. A dead provider is a smaller council, not a failed run.

- Missing/unauthenticated → skip, name it in the roster
- Non-JSON despite schema → parse what you can (see the defensive-parsing rule), report the provider as degraded, never fabricate its position
- **Grok quota, not auth.** `429`, `subscription:free-usage-exhausted`, `You've reached your free Grok Build usage limit`, or `reauthable: false` all mean the seat is out of budget. `grok login` fixes none of them — report "grok seat out of quota", give the reset window if the error carries one, and convene without it. One repo-reading seat can eat most of a free daily allowance in a single run.
- **Grok auth routing.** Invoke `grok` by name so a shell function that exports `XAI_API_KEY` or relocates `GROK_HOME` still applies; calling a resolved binary path silently drops to the free tier. The same goes for anything that execs `grok` itself: `timeout`, `env`, `nohup`, `xargs`, `bash -c`/`zsh -c`. If the CLI says "Not signed in" while a plain `grok -p` works, this is why — remove the wrapper, don't run `grok login`. `grok models` prints the route in use, and `.modelUsage` names the model actually served — a model served as its `-build-free` variant is a degraded seat, not the model you asked for.
- Genuine auth errors (`invalid_grant: Refresh token has been revoked`) can be triggered by token rotation racing a parallel fan-out → re-run `grok login`
- **Gemini: exit 0 is not success.** A seat that hit the permission wall exits 0 with `status: "SUCCESS"` and an empty `response`; check for a non-empty `.structured_output` and an absent `.denied_actions`. Denied → the seat reached for a shell despite the access note: report it degraded, re-launch once at most.
- **Gemini quota.** Subscription logins meter Gemini models on a five-hour window under a weekly cap (`agy usage`). An exhausted meter is an out-of-quota seat with a reset time, not an auth problem. AI credits are off unless the user enabled them in their own settings — never switch them on to finish a run.
- **Schema-valid is not evidence of work.** A seat can return well-formed JSON without ever opening the repo. On Grok, a `--json-schema` call does exactly that most of the time, which is why seats never pass it (see "Grok seats"). No `file:line` citation, or a single-turn finish, means it did not read your code — mark it degraded and say which.
- Timeout → report partial council; do not silently drop a member. A late seat that lands after you called it dead reopens the synthesis; never publish a verdict a background seat is still contradicting

Never invent a provider's opinion. If a provider did not answer, it has no position — say that.
