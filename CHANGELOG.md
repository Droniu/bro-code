# Changelog

All notable changes to the oligarchy plugins (formerly bro-code) are
documented here, one section per plugin, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
conventions. Versions are per-plugin semver from each plugin's `plugin.json`.

## design

### 0.2.1 — 2027-01-02

#### Fixed

- A Codex model list in an unexpected format stopped every run, including runs
  without Codex. Now it counts as having no list.
- Same resolver fixes as council 0.7.1.

### 0.2.0 — 2027-01-01

#### Added

- `/design audit` for screens that already exist. Claude, Codex and
  Gemini each give every screen a verdict (leave, polish or rework) with
  findings that must name what the problem costs a real user.
- "Change nothing" is a full answer: it is the default verdict, needs no
  mockups, and a change without a single finding behind it is refused.
- Mockups with improvements at three levels (polish, restructure, stretch),
  built on a static copy of the live page and shown side by side with it.
- The current screen is ranked blind among its own redesigns.
- Pages behind a login, through a browser profile used only for this.

#### Fixed

- Gemini was dropped from a run when it answered the start-up test with a plan
  document instead of a plain reply.
- One model that never delivered its ideas blocked the whole run. `plan
  --without <model>` goes on with the others.
- Variants can borrow from another direction with `--with <letter>`. Before, the
  builder was told about the other direction but could not see it.
- Stopping a run also stops the model CLIs it started.
- A saved effort that a model lacks becomes the nearest level, not the highest.
- Screenshots no longer follow the computer's light or dark setting.

### 0.1.0 — 2027-01-01

#### Added

- `/design` for new products. Claude, Codex and Gemini each pitch
  six ideas drawn from real things the audience knows: 3 models × 3 design
  skills × 2 ideas. `--quick` makes 6 in total.
- Every direction is two pieces. The lead piece (landing hero or campaign)
  carries the boldness, and the UI screen speaks the same language quietly.
  In a first version with one screen per idea, the UIs turned into posters.
- A third of the directions are lowkey, a third balanced and a third loud,
  dealt out evenly across models and skills.
- Real photos and screenshots can be supplied to every builder, with credits.
- A blind gallery. A judge that sees only screenshots picks the top six, the
  rest stay one click away, and who made what is hidden until you pick. The
  pick is recorded, and `/design stats` shows your taste so far.
- Three variants of the winner: bolder lead, refined UI, stripped back.
- frontend-design, Impeccable and unslop are fetched as Markdown from pinned
  commits. None of their scripts or hooks run.

## council

### 0.7.1 — 2027-01-02

#### Fixed

Saving defaults:

- A save that failed halfway, for example on a full disk, emptied the settings
  file. Now the old settings stay.
- Two saves at the same moment could lose one of them.
- A successful save was reported as refused when Codex was not installed.
- Saving "opus 4.8" saved plain `opus` without a word. It still saves `opus`,
  because a Claude version cannot be pinned, but now it says so.
- "Reset codex, then use astra" in one command lost astra.
- Saving a Gemini name that ends in an effort, like `-high`, kept the old
  effort. Now it saves that effort too.
- An empty or `null` model in the settings file was ignored, crashed, or broke
  the file on the next save. Now it is an error that says how to fix it, and
  resetting that provider repairs the file.

Picking models:

- A signed-out Grok or Gemini disappeared from the list. Now it is shown with
  the reason.
- Gemini names with an effort the model does not have are refused.
- `latest:codex` picks the newest `codex` model when there is one, not `sol`.
- `latest:` with no name is an error, not `opus`.
- A Codex model list in an unexpected format no longer stops the other models.
- When Grok or Gemini has no matching model, the error always names the CLI's
  own default.

### 0.7.0 — 2027-01-02

#### Added

- The council now sits down before it starts: a row of plain-text chairs above
  the roster line, one per model and one marked for you. A model that failed
  its check leaves an empty space, with the reason. Model, effort and source
  are still in the roster line.

### 0.6.0 — 2027-01-01

#### Changed

- **Breaking:** the marketplace is now `oligarchy` (was `bro-code`), so
  `council@bro-code` in `enabledPlugins` and the `bro-code` key in
  `extraKnownMarketplaces` must be renamed. See the README.
- Saved model defaults
  live in `~/.config/oligarchy/models.json` (or `$OLIGARCHY_MODELS`). An
  existing `~/.config/bro-code/models.json` is still read and edited in
  place until the new file exists, then ignored (not merged).
  `$BRO_CODE_MODELS` still works.

### 0.5.1 — 2026-12-20

#### Changed

- Brainstorm synthesis rewritten for the reader. It was a fixed-width
  `text` block of ten labelled sections with the recommendation last, pool
  IDs like `O6/O7`, and process notes mixed into the advice. It is now
  rendered markdown in a fixed order: the call first, then what would change
  it (each requirement asked as a question, with what each answer implies
  and how to find out), options by name, at most four "before you commit"
  points, and a footer for movement, degraded seats and spend. It ends with
  the open question for the user. Internal vocabulary stays in the
  scratchpad, and sections with nothing that changes the call are left out.

### 0.5.0 — 2026-12-20

#### Added

- `/council brainstorm` for product, design, and business questions, and for
  technical choices that may be premature for the product's stage. Every
  seat first goes one level up: which unstated requirements decide the
  answer and how it changes if they differ, whether another question has to
  come first, and what another field would do. Then it gives 3–5 options,
  each with the conditions under which it wins, its riskiest assumption, and
  the cheapest test. A cross-pollination round (steal, combine, drop) takes
  the place of rebuttal. The synthesis leads with the requirements, does not
  rank ideas by how many seats raised them, and marks market and pricing
  claims unverified until the chair checks them.
- Brainstorm seats are not pointed at the repository by default. They start
  in a scratch directory holding only the material the chair wrote into the
  brief; `--repo` points them at the repository instead. This narrows what
  they read but is not a read barrier, because read-only sandboxes block
  writes, not reads, and the skill says so.
- Brainstorm details, shaped by running the mode on itself:
  - Intake tells a decision from an exploration ("I want ideas"), which gets
    ranked composable ideas instead of a forced pick, and flags cheap,
    reversible decisions where trying beats convening.
  - The brief carries a Known-facts section of quoted, sourced facts, so
    seats do not list things the chair already knows as unknowns. Brain
    and auto-memory notes never go into it.
  - The worked example comes from a field far from the question, so it
    teaches going one level up without handing every seat the answer. Seats
    give 2 to 5 options, unpadded, and every schema field is defined.
  - Round 2 is a premortem over a pooled, unattributed packet that leaves
    out each seat's pick, in place of a strongest/drop vote.
  - The synthesis is capped at one screen and gains PREMORTEM and LATE
    lines. Afterwards the chair asks the user the one or two unknowns most
    likely to flip MY CALL and rewrites it locally, with no new sessions.
  - Agreement among seats counts for checkable claims once the chair
    verifies them, and not for judgment calls.
- Architect mode has a `premise` field: one sentence on what must be true
  for the question to matter now, empty when it plainly does. When seats
  question the premise, the chair offers a brainstorm rerun.
- A Claude-seat brief too large to paste into the prompt goes by file under
  `$SP/claude-in/`, with an empty-brief guard.

#### Fixed

- Smoke tests run in the scratch directory rather than `$REPO`, so the
  council starts outside a git repository. The Grok salvage resumes in the
  seat's own working directory, not always in `$REPO`.
- The Gemini quota meter is recorded before the first seat runs, so the
  cost line can report the run's draw.
- Brainstorm seats work in a fresh `mktemp -d` directory outside the
  council's scratch directory, so they can't read each other's raw answers,
  and every run starts without a previous run's attachments. Before this,
  the working directory sat beside every seat's output and was never created
  or cleared.
- The Grok salvage takes the schema's full path, matching the seat launcher.
  Before this it expanded to a path that did not exist.
- The Gemini working-tree snapshot runs whenever there is a repository. Plan
  mode can write by absolute path from any working directory.
- Cross-pollination names its launch values: a per-seat brief file, output
  name `cp` (round 1 is `bs`), workdir, and Grok turns. Before this a chair
  could reuse round 1's names and overwrite its answers and Grok session ids.

#### Changed

- The skill is split into one file per mode. SKILL.md keeps what every mode
  shares: model resolution, smoke tests, sandboxing, output parsing, a
  generic seat launcher, cost and failure handling. `modes/architect.md`,
  `modes/brainstorm.md` and `modes/review.md` hold each mode's brief,
  schemas, rounds and synthesis, and are read only when that mode runs.
  SKILL.md goes from 557 lines to about 410.
- Architect seat outputs are now named per mode (`codex-arch.json`, …).

### 0.4.1 — 2026-12-20

#### Changed

- The Claude seat runs as an Agent-tool subagent instead of through the
  Workflow tool. The Agent tool now takes `effort`, which was the main reason
  for Workflow, so every Claude seat call passes `model` and `effort`
  explicitly, with effort clamped to the tool's `low`…`max`. The seat writes
  its JSON answer to `$SP/claude-out/`, cleared before every launch so a
  stale answer can't pass, and is told not to read the other seats' files in
  `$SP`. The chair checks it with the same parser as the Grok seats (now also
  accepting a bare answer file). One `SendMessage` retry follows a failed
  check. This
  removes the workflow-args trap (briefs arriving stringified or empty) and
  the extra orchestration for a single call.
- An older Claude Code whose Agent tool has no `effort` still runs the seat,
  flagged "effort: session default (uncontrolled)" in the roster.

### 0.4.0 — 2026-12-20

#### Changed

- Seat models come from `scripts/resolve_model.py` instead of names written
  in the skill. Defaults are selectors resolved against each CLI's live
  catalog: newest `sol` (Codex), newest `grok-<version>` (Grok), newest
  `neon` (Gemini), the `opus` alias (Claude). Codex no longer inherits the
  `model` key from `~/.codex/config.toml`, and Grok no longer runs the CLI's
  marked default, which can lag the newest model.
- Nicknames resolve against the catalogs, not a table in the skill, so a new
  model family works the day a CLI lists it.
- Smoke tests run the model each seat will actually use.

#### Added

- Optional `~/.config/bro-code/models.json` (or `$BRO_CODE_MODELS`) sets a
  model and/or fan-out effort per provider.
- `/council defaults` shows each seat's effective model, effort and source.
  Asking in plain words ("make astra the default for codex") saves it
  through the resolver's `--set`/`--unset`, which refuse models the catalog
  lacks. The first roster of a session points at `/council defaults` while
  any seat runs a built-in default. The skill now has an `argument-hint`.

### 0.3.4 — 2026-12-20

#### Fixed

- Grok seats no longer pass `--json-schema`. Grok applies the schema to
  every agent message and ends the run at the first one without a tool call,
  so a schema'd seat usually answered (empty, placeholder, or invented
  findings) without reading the repository. That happened in 19 of 19 test
  runs on grok 0.2.103 and 1.0.116. The schema now goes in the prompt, the
  chair parses the last matching JSON object from the reply, and a one-turn
  `--resume --json-schema` call salvages a seat that was cut short.
- Grok seats get `-s <uuid>` and a same-shell wall-clock watchdog, so a
  timed-out seat can still be resumed for its findings instead of leaving an
  empty file.
- The salvage turn is truly tool-free: `--tools todo_write` plus
  `--disallowed-tools search_tool,use_tool`. Without both, a file read or MCP
  lookup can use up the single turn before any JSON is written.
- After code review: the grok seat blocks run in the background, so a seat
  can outlive the 10-minute foreground limit. The parser now checks types,
  enums and nested items. Session ids and salvage outputs are kept per call
  in `$SP`. The watchdog no longer holds the call's output open. A refutation
  schema is defined. The `Cancelled` notes now describe grok 1.x.
- The envelope notes cover grok 1.x: the reply is at `.result`, the stop
  reason is `end_turn`, and a run that hits `--max-turns` reports
  `max_turn_requests`.

### 0.3.3 — 2026-12-19

#### Fixed

- The grok smoke test now runs with `--cwd "$REPO" --sandbox read-only`, like
  every other grok call. It used to run unsandboxed in the session's
  working directory.
- The Claude seat is no longer described as sandboxed in the plugin,
  marketplace and skill descriptions. Nothing sandboxes it; its brief is the
  only hold.
- Step 2 no longer calls grok's `--sandbox read-only` a "filesystem/network
  sandbox". It blocks writes to the repo and `~`, but still allows writes to
  `$GROK_HOME` and the temp dirs, and on macOS it does not block network.
  This was verified live and agrees with grok's docs. The "stops writes to
  your disk" claims now say "repository".

#### Added

- Step 2 documents what MCP servers do under each sandbox, verified with a
  probe server. Codex runs them outside `-s read-only`, so a pre-approved
  writing tool can change the repo. Grok runs stdio servers inside
  `--sandbox read-only`. No local sandbox reaches a remote MCP server.

### 0.3.2 — 2026-12-19

#### Fixed

- Step 2 no longer says every seat is enforced read-only. It now states what
  holds each one: an OS sandbox for Codex and Grok, a CLI permission mode for
  Gemini, and only the brief for the Claude seat.
- A tree difference around the Gemini seat now has a defined outcome: show
  what changed and attribute it to that seat unless the user says otherwise.
  The list of paths the snapshot misses now includes `.git/` and submodules.
- The Codex smoke test passes `-C "$REPO"`: run from a scratch directory it
  failed with "Not inside a trusted directory" and unseated a working Codex.
  Step 1 now defines `$REPO`.

### 0.3.1 — 2026-12-19

#### Fixed

- The grok smoke test no longer runs under `timeout`. `timeout` execs the
  `grok` binary on PATH, which skips a `grok` shell function that injects the
  API key or `GROK_HOME`, so the seat failed "Not signed in" on every council
  while direct calls worked. A same-shell watchdog replaces it.
- The grok auth-routing note now names the wrappers that cause this
  (`timeout`, `env`, `nohup`, `xargs`, `bash -c`) and says not to `grok login`.

### 0.3.0 — 2026-12-19

#### Added

- Gemini seat, run through the Antigravity CLI (`agy`): default model
  `gemini-4-neon`, a `--gemini-model` flag, nicknames (`neon`, `carbon`,
  `hydrogen`, `helium`, `gemini*`), its own smoke test, effort row, envelope
  parsing (`.structured_output`), and quota reporting via `agy usage`. A full
  roster is now four seats.
- Read-only enforcement for the Gemini seat is `--mode plan` on every call:
  headless `agy` without a mode edits files and runs commands unasked.
  It is a permission mode inside the CLI, not an OS sandbox, so the chair
  snapshots the working tree into a throwaway index before and after the seat
  runs.
- An access note for the Gemini seat's brief: plan mode has no shell, and one
  attempted command ends the run with exit 0 and an empty answer. The review
  seat gets the diff as a file through `--add-dir` instead of running
  `git diff`; the diff includes untracked files, and an empty one stops the
  launch.
- Failure handling for the Gemini seat: exit 0 with `denied_actions` is a
  degraded seat, and an exhausted plan meter is quota, not auth.

### 0.2.0 — 2026-09-12

#### Added

- Per-seat preflight: a one-turn smoke call decides the roster, so a broken
  codex install or an exhausted grok quota is caught before three seats get
  announced and two get retracted mid-run.
- Nickname resolution for seat selection ("just fable and astra"), with an
  alias table mapping nicknames to provider and model.
- Seat budgets: turn caps, a codex wall-clock timeout, and a watchdog on the
  Claude seat, so one runaway seat cannot swallow a run.
- Wall-clock expectations up front, plus a spend line drawn from the provider
  envelopes.
- An evidence gate: a seat whose answer carries no `file:line` citation is
  reported degraded instead of counted as a position.
- A pointer to `consult` for the single-model case.

#### Fixed

- Codex seats no longer use `codex exec review`, which rejects `-C`, refuses
  `--base` alongside a prompt, and ignores `--output-schema` (it returns
  prose). The diff target moved into the brief.
- `find-schema.json` now lists every property in `required`, as OpenAI strict
  structured output demands; the old schema was rejected outright.
- Grok failures are diagnosed as quota (`429`, `free-usage-exhausted`,
  `reauthable: false`) instead of advising a pointless `grok login`, and grok
  is always invoked by name so a shell wrapper's API key and `GROK_HOME`
  still apply.
- Dropped `--permission-mode plan` from the Grok seat: the flag only applies
  `default` and `bypassPermissions`, so `plan` was accepted and silently
  ignored. `--sandbox read-only` was and remains the actual enforcement.
- Corrected the Grok model and effort claims: `grok models` lists the catalog
  and `-m` pins a seat model (new `--grok-model` flag), and
  `--reasoning-effort` is silently ignored when the model's catalog entry says
  `supports_reasoning_effort: false`, so the roster now reports "effort: n/a"
  instead of a level that was never applied.
- Grok auth detection no longer probes a hardcoded `~/.grok/auth.json`, which
  missed wrapper setups that relocate `GROK_HOME`.
- The Claude seat's brief is passed as literal text and asserted non-empty,
  since workflow args can arrive stringified or empty; seats also write results
  to disk so notification truncation is off the critical path.
- Documented that a headless Grok seat ends its whole run
  (`stopReason: "Cancelled"`) at the first command needing approval.

### 0.1.0 — 2026-07-19

#### Added

- Initial release: architect mode (positions → anonymized rebuttal →
  synthesis), review mode (findings → dedupe → optional refutation), chair/
  seat separation, capability discovery, full repo read access for every
  seat (enforced read-only), degraded-roster reporting.

## consult

### 0.4.1 — 2027-01-02

#### Fixed

- Same fixes to saved defaults and model picking as council 0.7.1.

### 0.4.0 — 2027-01-01

#### Changed

- Same `bro-code` → `oligarchy` rename and config fallbacks as council
  0.6.0.

### 0.3.1 — 2026-12-20

#### Fixed

- A Claude consult now passes the resolved effort to the Agent tool instead
  of claiming the tool has no effort parameter and ignoring `--effort`.
  Config efforts outside `low`…`max` are clamped, and the clamp is noted.

### 0.3.0 — 2026-12-20

#### Changed

- The consultant's model comes from `scripts/resolve_model.py`, shared with
  council: same defaults, nickname lookup against live catalogs, and the same
  optional `~/.config/bro-code/models.json`. A config `effort` sits between
  `--effort` and the session's effort.
- Usage and roster examples use placeholders instead of model slugs.

#### Added

- `/consult defaults` and plain-word default changes, same as council's.

### 0.2.2 — 2026-12-20

#### Fixed

- The grok stop-reason checks accept grok 1.x's `end_turn` alongside
  0.2.x's `EndTurn`, so a successful grok consult is no longer read as failed.
- The `default` / `dontAsk` row now runs grok with `--sandbox read-only`. On
  grok 1.0.116 a headless `--permission-mode default` run wrote a file in its
  working directory without asking. The sandbox blocks that.
- The `acceptEdits` row adds `--deny Bash`. On grok 1.0.116 the consultant
  ran shell commands as well as edits. Verified live: with the deny rule it
  edited the file and was refused the command.
- grok 1.x envelopes keep the answer at `.result` and the session id at
  `.session_id`. A follow-up with no session id starts a new consult rather
  than running a bare `--resume`.

### 0.2.1 — 2026-12-19

#### Fixed

- Warn against putting an external program (`timeout`, `env`, `nohup`,
  `xargs`, `bash -c`) in front of `grok`: it skips a credential-setting shell
  function and the call fails "Not signed in".

### 0.2.0 — 2026-12-19

#### Added

- Gemini consultants through the Antigravity CLI (`agy`): provider signals
  (`gemini*`, `neon`, `carbon`, `hydrogen`, `helium`), catalog and effort
  resolution from `agy models`, a permission-mode mapping, run and follow-up
  commands, and failure detection for a run that exits 0 at the permission
  wall.
- Follow-ups repeat the access flags: `agy` reads the mode per process, so a
  plan-mode conversation resumed without `--mode plan` can write.
- `auto` maps to `--mode auto --sandbox`: bare `auto` lets the model re-run a
  blocked command with the sandbox bypassed. Every Gemini run is snapshotted,
  and a consultant with no shell gets a read-and-advise mandate.

### 0.1.0 — 2026-09-10

#### Added

- Initial release: one-on-one consultation with a single named model —
  Codex, Grok, or a Claude subagent. The consultant's access mirrors the
  parent session's permission mode, it gets a self-contained brief, changes
  it makes to the working tree are reported, and follow-ups resume the same
  consultant session.

## ship

### 0.1.0 — 2026-07-19

#### Added

- Initial release: three-state branch classifier, base/integration-branch
  detection, verify-gate discovery ladder, convention-sampling commits and PR
  bodies. `disable-model-invocation: true`.

## coderabbit-triage

### 0.2.0 — 2026-12-19

#### Changed

- Dropped `disable-model-invocation: true`. The skill is now model-invocable,
  so natural-language asks ("do coderabbit", "address coderabbit") and
  workflows can trigger it without a typed `/coderabbit-triage`. The default
  mode stays triage-only and stops at the verdict table; nothing is edited or
  pushed without `--autofix` or an explicit go-ahead.

### 0.1.0 — 2026-07-19

#### Added

- Initial release: gather → classify (fix/defer/reject) verdict table.
  Default mode stops at the verdicts and awaits instructions; `--autofix`
  applies fixes grouped by theme and replies to / resolves every thread.
  `disable-model-invocation: true`.

## bro-mode

### 0.1.0 — 2026-07-19

#### Added

- Initial release: the Bro output style (`keep-coding-instructions: true`,
  `force-for-plugin: true`), plus a CLAUDE.md fallback snippet in the README.
