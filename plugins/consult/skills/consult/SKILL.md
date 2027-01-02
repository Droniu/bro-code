---
name: consult
description: Consult one other model — Codex (GPT), Grok, Gemini, or a Claude model — on the issue at hand, with the same access as the current session. Use when the user types /consult, or asks for one named model's take on the current problem ("ask gpt-6 about this", "what does grok think", "run it past neon", "have sonnet look at it"). For a multi-model fan-out with rebuttal, use council instead. Also use to show or change the default model or effort per provider ("make neon my default gemini", "consult defaults").
argument-hint: "<model> [(codex|grok|gemini|claude)] [on <question>] [--effort <level>] [--mode <permission-mode>] | defaults"
---

# Consult

One outside model, one issue, **the same access as this session**. You stay the lead: the consultant investigates and answers, you relay that answer faithfully, check it against the code, and keep driving the task.

## Usage

```text
/consult <exact slug> (codex) on this issue
/consult grok on why the build broke — let it try fixing it
/consult <family nickname> on whether this migration is safe to run twice
/consult <claude alias> on whether SSE or websockets fits here
/consult defaults
```

A provider name alone (`grok`, `codex`, `gemini`, `claude`) means that provider's default model. A family nickname means its newest model.

Flags: `--effort <low|medium|high|xhigh|max>` (default: this session's effort) · `--mode <plan|default|acceptEdits|auto|dontAsk|bypassPermissions>` (default: this session's permission mode).

Follow-ups — "ask it why", "tell codex the test passes now" — go to the same consultant session (Step 5).

## Saved defaults

Users find this from the command itself, not the README, so the skill does the explaining.

**`/consult defaults`** (or "which models does /consult use?"): write the catalogs as in Step 1, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py" --show --catalog …`, and print one table: provider · model · effort · source. Close with one line: *change one by saying "make <nickname> the default for <provider>" or "set <provider> effort to <level>"; "reset <provider>" goes back to the built-in default.*

**Changing a default**, whether through `/consult defaults` or in plain words ("always use <nickname> for codex", "default grok effort low", "reset gemini"): run `--set <provider>=<model as said>`, `--set <provider>.effort=<level>` or `--unset <provider>` with the same `--catalog` flags, then print the table `--show` returns. This is the only way the skill writes the config file; never hand-edit it. Edits apply in the order given, so "reset codex, then use <nickname>" is one command: `--unset codex --set codex=<nickname>`. Exit 0 means saved, even when another provider's row in the result has an `error` (show it in the table, it does not undo the save). Exit 2 means refused and nothing was written: the catalog lacks the model, so show the candidates and ask. Exit 1 means nothing was saved: pass on the message. Repeat any `notes` in the result to the user: a Claude version cannot be pinned, so "opus 4.8" is saved as plain `opus`. A Gemini slug that ends in an effort saves that effort too. A model the user names for a single run is not a default: never save one unprompted. A saved nickname tracks its newest version (`latest:<family>`); an exact slug stays pinned. Say which one they got.

**Roster hint**: when any seat's `source` is `built-in default`, end the session's first roster line with `· defaults: /consult defaults to change`. Once per session, not on every run.

## Step 1 — Resolve the consultant

No model and no provider named → ask the user, offering installed providers only. Otherwise the resolver picks the provider and model; this skill names no models itself.

Write the catalogs of the installed CLIs (skip a missing CLI). Run `grok models` by name in this shell: it may be a shell function the script cannot see.

```bash
CAT="<session scratchpad>/consult"; mkdir -p "$CAT"; grok models > "$CAT/catalog-grok.txt"; agy models > "$CAT/catalog-gemini.txt"
```

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve_model.py" --catalog grok="$CAT/catalog-grok.txt" --catalog gemini="$CAT/catalog-gemini.txt" [--provider <p>] ["<model as the user said it>"]
```

Pass `--provider` when the user marked one (`(codex)` / `(grok)` / `(gemini)` / `(claude)`), which wins over everything else. Pass the model text as said; the script turns spaces into dashes. It reads the codex catalog (`~/.codex/models_cache.json`, hidden models excluded) itself. Precedence, first match wins: what the user named → the user's config (`~/.config/oligarchy/models.json`, or `$OLIGARCHY_MODELS`; the script falls back to the old `bro-code` names) → built-in defaults, which are selectors against the live catalogs, never pinned slugs.

It prints `provider`, `model`, `efforts` (the levels the catalog lists; `null` = unknown), `source`, and `effort` when the config sets one. Report `source` in the roster.

- **`error`** — show the `candidates` and ask. A nickname matching several providers is the same question. An `error` is never a cue to drop `-m` and quietly run some default. The single exception is codex with no catalog file: run it without `-m` and say "CLI default (no model catalog)".
- **gemini** — the model is a bare slug; the catalog's per-effort suffixes are already folded into `efforts`. A suffixed slug the user typed resolves to its bare slug with `slug_effort` set: that is the effort unless `--effort` was given. The resolver never returns a Claude slug for gemini, even though `agy` lists some: Claude models are a claude consult.
- **claude** — the model is an Agent-tool alias. A version-pinned request comes back with a `note` that the alias runs its current version: say so.

A CLI rejecting the resolved model gets reported, not retried on another model.

`command -v codex` / `command -v grok` / `command -v agy` must succeed. Invoke them by name, never by a resolved binary path — `grok` in particular may be a shell function that sets its home and credentials, so never put an external program in front of it either (`timeout`, `env`, `nohup`, `xargs`, `bash -c`): those exec the PATH binary and skip the function, and the call fails "Not signed in". Auth failures surface on the first call — report them; never swap in a different provider.

## Step 2 — Resolve the session's access

The consultant runs in the same working directory, loads its own full user config (instructions, MCP servers, plugins, rules — Grok additionally reads Claude's `settings.json`, `CLAUDE.md`, hooks, and plugins), has network, and gets **this session's permission mode** mapped onto the provider.

**Mode** — first match wins; name the source in the roster:

1. `--mode` flag
2. The latest system reminder says plan mode is active → `plan`
3. `permissions.defaultMode` in managed settings (`/Library/Application Support/ClaudeCode/managed-settings.json` on macOS, `/etc/claude-code/managed-settings.json` on Linux)
4. A flag on this session's process: `ps -o command= -p "$CLAUDE_PID"` (`--permission-mode <m>`; `--dangerously-skip-permissions` → `bypassPermissions`)
5. `permissions.defaultMode` in `.claude/settings.local.json`, then `.claude/settings.json`, then `~/.claude/settings.json`
6. `default`

A mid-session Shift+Tab switch (other than into plan mode) is invisible to all of these, which is why the roster states the mode and where it came from.

**Effort** — `--effort`, else the resolver's `effort` (from the user's config), else `$CLAUDE_EFFORT`, else `high`. Clamp to the provider and note any clamp:

- **codex** — the resolver's `efforts` (the model's `supported_reasoning_levels`).
- **grok** — read `models_cache.json` next to the `user` layer path in `grok inspect --json` → `.configSources.layers` (it follows wrappers that set `GROK_HOME`; default `~/.grok`). When `.models[<model>].info.supports_reasoning_effort` is false the flag is silently ignored: drop it and put "effort: n/a" in the roster; otherwise clamp to `.info.reasoning_efforts[].value`.
- **gemini** — the resolver's `efforts`. Pass the bare slug plus `--effort`; a suffixed slug together with `--effort` is rejected as a conflict, and so is a level the model lacks. A model with `efforts: null` (orchestrator slugs) rejects `--effort` altogether: drop the flag and put "effort: n/a" in the roster.

| Mode | codex flags | grok flags | gemini flags | claude |
|---|---|---|---|---|
| `plan` | `-s read-only` | `--permission-mode default --sandbox read-only` | `--mode plan` | inherits |
| `default`, `dontAsk` | `-s read-only` | `--permission-mode default --sandbox read-only` | `--mode plan` | inherits |
| `acceptEdits` | `-s workspace-write` | `--permission-mode default --allow Edit --allow Write --deny Bash --sandbox workspace` | `--mode accept-edits` | inherits |
| `auto` | `--approve-for-me -c sandbox_workspace_write.network_access=true` | `--permission-mode bypassPermissions --sandbox workspace` | `--mode auto --sandbox` | inherits |
| `bypassPermissions` | `--dangerously-bypass-approvals-and-sandbox` | `--permission-mode bypassPermissions` | `--dangerously-skip-permissions` | inherits |

Verified 2026-09-10 against codex-cli 0.153.2, grok 0.2.103, Claude Code 2.1.267:

- A headless consultant has nobody to ask. Where this session would prompt the user, the consultant is denied — never silently upgraded. Codex can't split edits from commands, so `acceptEdits` confines both to the workspace with no network.
- Codex `workspace-write` blocks network unless `network_access=true`.
- Grok's `--permission-mode` flag only applies `default` and `bypassPermissions`; `plan`, `acceptEdits`, and `auto` are accepted and ignored, so those rows are rebuilt from allow rules plus a kernel sandbox profile.
- Grok headless with `--permission-mode default` is **not** a read-only consultant on grok 1.x. On 1.0.116 (verified 2026-12-20) a headless `default` run executed `touch` in its working directory without asking, even with a project `.claude/settings.json` setting `defaultMode: "default"`. That contradicts grok's docs, which say a call that needs approval is refused. Grok 0.2.103 ended such a run instead (`stopReason: "Cancelled"`). So the `default`/`dontAsk` row adds `--sandbox read-only`, which did block the same write. The `acceptEdits` row was hit by the same change: with only `--allow Edit --allow Write`, a 1.0.116 consultant created a file and also ran `touch` in the shell. Adding `--deny Bash` let it edit and refused the command. Removing the shell by tool name does not work: `--disallowed-tools run_terminal_cmd` left the shell in place, and the CLI warns that `Execute` "names no tool". If a run stops at a permission wall, report "stopped at the permission wall", offer a `--mode`, and don't retry silently.
- Grok runs Claude's hooks but feeds them its own payload (`toolName`, `toolInput`). A guard hook that reads Claude's `tool_name` / `tool_input` sees nothing and allows the call, since hooks fail open — don't count on it for a grok consultant that can write.
- Verified 2026-12-19 against agy 1.6.1: **a Gemini consultant always gets a `--mode`** (or the bypass flag). Run headless with neither, `agy` edits files and runs shell commands unasked — the widest access, reached by leaving a flag out.
- Gemini `plan` reads and searches files but has no shell and no edits: a shell command is auto-denied and **ends the run** — exit 0, `status: "SUCCESS"`, empty `response`, `denied_actions` naming the tool. `accept-edits` allows file edits and ends the run the same way on a shell command. There is no mode that only prompts, so `default` and `dontAsk` land on `plan`. Plan mode is the CLI honouring its own setting, not a sandbox: allow rules in the user's own `agy` settings and writing MCP tools still apply. Put "plan mode, not sandboxed" in the roster and snapshot the tree for **every** Gemini run, read-only rows included.
- Gemini `auto` runs shell commands sandboxed first (no writes outside the workspace, no network), then lets the model re-run a blocked one with the sandbox bypassed, approved automatically — in practice full disk and network. `--sandbox` makes the restriction stick, so the mapping adds it: workspace writes only and **no network** — narrower than this session, which is the side to err on. Put "no network" in the roster; the user can pass `--mode bypassPermissions` when the consultant needs to reach out.
- Asked to change files in `plan`, a Gemini consultant writes an `implementation_plan.md` under its own state directory and asks for approval instead of answering. The brief has to ask for a direct answer.
- Claude consultants are `general-purpose` Agent-tool subagents. With no `permissionMode` of their own they inherit this session's mode in every row, along with its MCP tools, permission rules, and hooks. In the background they keep the working built-ins but lose interactive ones like AskUserQuestion; their permission prompts surface in this session.

**The mapping is the access — never narrow it.** The reflex is to lock a consultant down; `/council` does that on purpose, this skill does not.

| Tempting move | Why it's wrong here |
|---|---|
| read-only sandbox "since it's only advice" | Advice vs. changes is the brief's mandate (Step 3), not a sandbox |
| `--ignore-user-config`, banning MCP/web tools, `Plan`/`Explore` agent type | Strips tools this session has; the consultant can't reproduce, run, or look anything up |
| no network "for safety" | This session has network |
| `fork` subagent for a Claude consultant | Ignores the model override and inherits your anchoring — not a second opinion |

## Step 3 — Write the brief

The consultant has seen none of this conversation. Write `$SP/brief.md` with these parts, in order — `$SP` is a fresh directory per consultation, `<session scratchpad>/consult/<provider>-<HHMMSS>`, so a later consult never overwrites an earlier one's session id. In plan mode, where you can't write files, pass the same text inline: a quoted heredoc on codex's stdin (`- <<'BRIEF'`), `-p "$(cat <<'BRIEF' … BRIEF)"` for grok and gemini, the Agent `prompt` for claude.

1. **Role** — "You are being consulted by another coding agent (Claude Code) working with a user. Investigate independently; the hypotheses below are unverified — try to refute them. Respond in a neutral technical register." (Provider configs can set a persona.)
2. **The ask** — the user's words, verbatim, plus one line saying what "this" refers to when they point at the conversation.
3. **Context** — the problem; exact errors and output, verbatim; what was tried and what happened; the current hypothesis, marked unverified; relevant paths; `git status --short`.
4. **Project rules the CLI won't load** — for codex, which reads `AGENTS.md` but not `CLAUDE.md`, and gemini, which reads `AGENTS.md` and `GEMINI.md` but not `CLAUDE.md`: copy the rules that matter (package manager, verify commands). Claude and Grok consultants load `CLAUDE.md` themselves.
5. **Mandate** — by default: "Investigate and advise. Run whatever helps (tests, builds, repro scripts), but leave project files as you found them." When the user said fix / implement / let it try: "You may change files in the workspace to fix this." A Gemini consultant with no shell (`plan`, `default`, `dontAsk`, `acceptEdits`) gets this default instead, since "run whatever helps" would end its run: "Investigate by reading and advise. Name the commands you would run and what you expect from them; do not run them." Either way: no commits, pushes, or other outward-facing actions.
6. **Access** — one line on what the mapped access allows and what happens at its edge, so the consultant doesn't spend its run discovering it. Codex: blocked commands fail back to it. Grok in `plan`, `default`, or `acceptEdits`: a command that needs approval ends the run — name the verification commands instead of running them. Gemini in `plan`, `default`, or `dontAsk`: "read-only, no shell — attempting a shell command ends your run with no answer; use file reading and search tools, and answer directly instead of writing a plan document." Gemini in `acceptEdits`: edits go through, a shell command ends the run.
7. **Response contract** — "Reply with exactly these sections: Answer (first line is the verdict) · Evidence (file:line; commands run with key output) · Key assumption · Confidence (high/medium/low) · Changes made (paths, or none) · Open questions."

## Step 4 — Run

Announce the roster in one line before running:
`Consulting codex <model> @xhigh · access: auto (~/.claude/settings.json) → approve-for-me + network · reads go to OpenAI`
`Consulting gemini <model> @high · access: plan (system reminder) → plan mode, no shell, not sandboxed · reads go to Google`

`$SP`, `$REPO`, `$MODEL`, `$EFFORT`, and `$ACCESS` below stand for concrete values — shell state doesn't survive between Bash calls, so write them into every command.

When the mapped access can write — and for every Gemini consultant, whose read-only rows are a CLI mode rather than a sandbox — snapshot the working tree — tracked and untracked — into a throwaway index; your real index and files stay untouched:

```bash
SP="<session scratchpad>/consult/<provider>-<HHMMSS>"; mkdir -p "$SP"; REPO=$(git rev-parse --show-toplevel)
cp "$(git -C "$REPO" rev-parse --path-format=absolute --git-path index)" "$SP/index"
GIT_INDEX_FILE="$SP/index" git -C "$REPO" add -A && GIT_INDEX_FILE="$SP/index" git -C "$REPO" write-tree > "$SP/tree.before"
```

Run with Bash `run_in_background: true` — consultations routinely outlast the foreground timeout. Wait for the completion notification; never predict the answer. Leave the working tree alone until it returns: anything you edit meanwhile shows up as the consultant's change.

```bash
# codex — $ACCESS from the table; drop -m to use the config default. Answer lands
# in -o; session id is the first JSONL event: {"type":"thread.started","thread_id":"..."}
codex exec --json -C "$REPO" -m "$MODEL" -c model_reasoning_effort="$EFFORT" $ACCESS \
  -o "$SP/codex.md" - < "$SP/brief.md" > "$SP/codex.jsonl" 2> "$SP/codex.err"
```

```bash
# grok — drop -m for its default, and --reasoning-effort when effort is n/a.
# Answer at .text (.result on 1.x), session id at .sessionId (.session_id on 1.x); .stopReason must be "end_turn" (grok 1.x) or "EndTurn" (0.2.x)
grok --prompt-file "$SP/brief.md" --cwd "$REPO" -m "$MODEL" --reasoning-effort "$EFFORT" $ACCESS \
  --output-format json > "$SP/grok.json" 2> "$SP/grok.err"
```

```bash
# gemini — agy has no --cwd: run from $REPO in a subshell. Bare slug + --effort
# (drop --effort for a slug listed with no effort suffix).
# $ACCESS is never empty. Answer at .response, session id at .conversation_id;
# .status must be "SUCCESS" with a non-empty .response and no .denied_actions
(cd "$REPO" && agy -p "$(cat "$SP/brief.md")" --model "$MODEL" --effort "$EFFORT" $ACCESS \
  --output-format json > "$SP/gemini.json" 2> "$SP/gemini.err")
```

```text
claude — Agent tool (subagents run in the background):
  subagent_type: "general-purpose"   (all tools and MCP servers, this session's mode)
  model: the resolved alias
  effort: $EFFORT clamped to low…max — the Agent tool rejects anything else,
          and a config effort can be none/minimal/ultra: ultra → max,
          none/minimal → low; note the clamp in the roster
  prompt: the brief
Keep the agent id it returns — follow-ups go there and keep its effort.
Older Claude Code whose Agent tool has no effort parameter: launch without it,
roster says "effort: session default", and a --effort flag is ignored — say so.
Data stays with Anthropic. When the model matches this session's, say so: fresh context, same family.
```

## Step 5 — Report, verify, follow up

1. **Failure first.** Non-zero exit, an empty answer, no `turn.completed` event in codex's JSONL, a grok `stopReason` other than `end_turn` (grok 1.x; `EndTurn` on 0.2.x), or a gemini `status` other than `SUCCESS` → report the consultation as failed or cut short, quoting the relevant stderr lines. CLIs log noise (MCP auth errors and the like) on every run, so stderr alone isn't failure. A gemini run with an empty `response` and a `denied_actions` list exited 0 and still failed: it stopped at the permission wall — say which tool was denied and offer a `--mode`. Never write its answer for it.
2. **What it changed** — whenever you snapshotted, failed and cut-short runs included: rerun the `add -A` / `write-tree` line into `$SP/tree.after`, then `git -C "$REPO" diff --stat <before> <after>`. Gitignored paths (build output, generated code) aren't covered. A mismatch with its "Changes made" is itself a finding. Undoing exactly its edits, when the user asks: `git -C "$REPO" diff --binary <after> <before> | git -C "$REPO" apply`.
3. **Present** it attributed and intact — including where it disagrees with you:

```text
<model> (codex) · auto access · session <id>
<its Answer, faithfully>
Evidence: <its key file:line citations> · Key assumption: <…> · Confidence: <…>
Changed: <diff stat | none> · Open questions: <…>
My read: <agree / disagree — and what you checked in the code>
```

Add grok's `total_cost_usd` to the header when it's reported; gemini reports tokens only (`.usage`), and on a subscription login `agy usage` shows what is left of the five-hour and weekly meters. Read the code its answer rests on before repeating any claim as fact. Neither the consultant nor you is the authority — the code is. Don't adopt its fix or keep its changes on its say-so; the user decides, then the project's verify gate runs.

**Follow-ups** go to the same session, run in the background from `$REPO`, with the follow-up as a new file in `$SP` (inline in plan mode). Re-snapshot first when access can write:

| Provider | Follow-up |
|---|---|
| codex | `codex exec $ACCESS resume <thread_id> --json -c model_reasoning_effort="$EFFORT" -o "$SP/codex-2.md" - < "$SP/followup.md" > "$SP/codex-2.jsonl" 2> "$SP/codex-2.err"` — repeat the first call's `$ACCESS` *before* `resume`: without it a resumed session silently drops `--approve-for-me` to approval policy `never` and loses `-c` overrides like network. Resume has no `-C`, so run it from `$REPO` |
| grok | `grok --prompt-file "$SP/followup.md" --resume <sessionId or session_id> --cwd "$REPO" -m "$MODEL" --reasoning-effort "$EFFORT" $ACCESS --output-format json > "$SP/grok-2.json" 2> "$SP/grok-2.err"` — the sandbox profile is fixed per session, but permission flags are read per process: repeat `$ACCESS` or the follow-up silently loses `--allow` rules and `bypassPermissions`. With no id in the envelope, start a fresh consult: a bare `--resume` picks the most recent session instead |
| gemini | `(cd "$REPO" && agy -p "$(cat "$SP/followup.md")" --conversation <conversation_id> --model "$MODEL" --effort "$EFFORT" $ACCESS --output-format json > "$SP/gemini-2.json" 2> "$SP/gemini-2.err")` — the mode is read per process, not stored with the conversation: a `plan` session resumed without `--mode plan` wrote the file it had just refused to write. Repeat `$ACCESS` on every follow-up |
| claude | `SendMessage` to the agent id the Agent call returned |

## Cost and data exposure

A consultation is a real session on that provider's quota; follow-ups add turns to it. Codex, Grok, and Gemini send what they read to OpenAI, xAI, and Google — no sandbox mode changes that. Don't consult an external provider on code you may not share with it. A first Codex run in a directory also adds a `[projects."<path>"]` trust entry to `~/.codex/config.toml`. A Gemini consultation on a subscription login draws on the plan's Gemini quota rather than a per-token bill, and `agy` keeps each conversation, plus any plan it drafted, under its own state directory.
