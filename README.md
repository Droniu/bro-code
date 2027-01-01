# oligarchy

**A few powerful models advise. Claude Code runs the meeting. You make the
call.**

Claude Code plugins by [Droniu](https://github.com/Droniu) for working with
several AI models at once. **council** makes Codex, Grok, Gemini and Claude
argue over your diff, architecture or product question. **consult** asks one
of them. Workflow plugins and the **bro-mode** output style ride along. Built
and dogfooded daily.

```text
/plugin marketplace add Droniu/oligarchy
/plugin install council@oligarchy
```

> **Alpha honesty:** everything here is `0.x`. Interfaces, flags, and skill
> names may change between minor versions. Pin nothing to muscle memory yet.

**Coming from `bro-code`?** Same plugins, new name. Add the marketplace above,
reinstall your plugins as `<plugin>@oligarchy`, then run
`/plugin marketplace remove bro-code`. Two things to check:

- **Settings files** (user or project `settings.json`): rename the `bro-code`
  key and its repo under `extraKnownMarketplaces`, and every
  `<plugin>@bro-code` under `enabledPlugins`. Otherwise a new machine or
  CI gets no plugins.
- **Saved model defaults** keep working from the old file. To move them, move
  the whole file. Once a new one exists, the old one is ignored, not merged:

  ```bash
  mkdir -p ~/.config/oligarchy
  mv -n ~/.config/bro-code/models.json ~/.config/oligarchy/models.json
  ```

## The plugins

Each plugin installs independently — take only what you want. Commands are
shown short-form (`/council`, `/ship`); that works whenever no other skill
claims the same name, and the fully-qualified forms (`/council:council`,
`/ship:ship`) always work and disambiguate collisions.

### council — second opinions with teeth

Fans your diff, architecture question, or product question out to every model CLI you have
installed (Codex, Grok, Gemini) plus a separately-spawned Claude seat — then makes
them fight, and makes the fight fair:

```mermaid
flowchart TD
    Q["your question or diff"] --> CH["chair (Claude Code) — holds no position"]
    CH --> A["codex seat"]
    CH --> B["grok seat"]
    CH --> G["gemini seat"]
    CH --> C["claude seat (separate agent)"]
    A --> P["positions + key assumptions"]
    B --> P
    G --> P
    C --> P
    P --> R["anonymized rebuttal — Model A vs Model B"]
    R --> S["synthesis — consensus / contested / position changes"]
    S --> V["chair verifies contested claims against the source"]
    V --> M["the call"]
```

What the side-by-side "ask three models" tools don't do, this does:

- **Chair/seat separation** — the orchestrating Claude holds no position of
  its own; the judge never scores its own case.
- **Anonymized rebuttal** — seats critique "Model A/B", so arguments win on
  merit, not brand deference.
- **Assumption surfacing** — every position must state its `key_assumption`;
  most disagreements turn out to be different unstated assumptions.
- **One level up** — in brainstorm mode, every seat has to name the
  unstated requirements the answer depends on and say when the question is
  premature ("no users yet? one VPS beats both clouds"), before it offers
  options.
- **Refutation by default** — in review mode, findings go to a *different*
  model instructed to refute them, with `refuted: true` as the default,
  because AI review's dominant failure mode is confident false positives.
- **Preflighted seats** — every provider gets a one-turn smoke call before the
  roster is announced, so a broken CLI or an exhausted quota is caught up
  front instead of halfway through a long run.
- **Honest degradation** — no provider CLIs installed? It says "degraded
  council, single model family" instead of pretending.

```text
/plugin install council@oligarchy
/council architect "should we split this service?"
/council brainstorm "which onboarding mockup should we ship?"
/council review --deep
```

Requires nothing; benefits from [Codex CLI](https://github.com/openai/codex),
[Grok CLI](https://docs.x.ai), and/or the
[Antigravity CLI](https://antigravity.google/docs/cli/headless/) (`agy`, for
the Gemini seat), installed and authenticated on your own accounts. Every council seat has full read access to your repository and
sends what it reads to its provider — read the skill's data-exposure section
before pointing it at anything sensitive.

### consult — one model, your session's access

When you want one specific model's take instead of a whole council:

```text
/plugin install consult@oligarchy
/consult astra (codex) on this issue
/consult grok on why the build broke — let it try fixing it
/consult neon on whether this migration is safe to run twice
/consult sonnet on whether SSE or websockets fits here
```

The consultant — Codex, Grok, Gemini, or a Claude subagent — gets a
self-contained
brief (it never saw your conversation) and the **same access as your
session**: same repo, its own full config and MCP servers, network, and your
current permission mode mapped onto its CLI. Plan mode stays read-only, auto
mode auto-approves inside a workspace sandbox, bypass stays bypass. Where your
session would ask you first, a headless consultant is denied rather than
silently upgraded.

Unlike council's read-only seats, a consultant in a write-capable mode *can*
change files; its brief says not to unless you asked ("let it try fixing
it"), and anything it changes in the working tree is reported back.
Follow-ups resume the same consultant session. Same data-exposure rule as
council: Codex, Grok, and Gemini send what they read to their providers.

### design-directions — eighteen directions, one pick

For a new product that should not look like every other app. Claude, Codex and
Gemini each pitch ideas taken from real things your audience knows by heart,
then build them, each guided by one design skill. Skills compete instead of
being blended into the average.

```text
/plugin install design-directions@oligarchy
/design-directions a phone app for identifying mushrooms
/design-directions a landing page for a bike repair shop --quick
/design-directions audit our settings and billing pages
/design-directions stats
```

- **Loud hero, calm UI** — every direction is a lead piece that may shout and a
  working screen that may not, in the same visual language.
- **Quiet ones too** — a third of the directions are minimal and geometric, and
  directions can use your real photos and screenshots.
- **Ideas before pixels** — duplicates and default looks are replaced before
  anything is built.
- **Blind pick** — a judge that sees only screenshots sorts the gallery, and
  the model and skill behind each direction stay hidden until you choose.
- **Learns your taste** — every pick is recorded, so `stats` shows which
  models and skills you actually like.

**Audit what you already have.** Each model reviews your live screens, starting
from "leave it alone". Findings are checked against the real page, and each
screen gets a verdict: leave, polish or rework. Only the last two get mockups,
built on a copy of your page. Then your current screen goes into the blind
ranking with its own redesigns. If it wins, the advice is to change nothing.
Copying a live page needs Node 22 or newer; a screenshot works without it.

The default run makes 18 directions, six per model, and can take a real bite out
of your subscription limits. `--quick` makes 6. Interrupted runs resume. It
needs Python 3, git, and Chrome, Chromium or Edge; Codex and Gemini are
optional. Your brief, and in an audit your screenshots and page text, are sent to
OpenAI and Google when they run.

The design skills are [frontend-design](https://github.com/anthropics/skills/tree/main/skills/frontend-design)
by Anthropic, [Impeccable](https://github.com/pbakaus/impeccable) by Paul
Bakaus, and [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky.
They are fetched as plain Markdown from pinned commits, and none of their
scripts run.

### Models, effort, and billing (council and consult)

Neither skill hardcodes a model. Each run resolves defaults against the
catalogs your installed CLIs report, so a new model version is picked up the
day your CLI lists it. The roster line before every run says exactly which
model and effort each seat got, and where the choice came from.

| Provider | Default | Catalog it resolves against |
|---|---|---|
| Codex | newest `sol` | `~/.codex/models_cache.json` |
| Grok | newest `grok-<version>` | `grok models` |
| Gemini | newest `neon` | `agy models` |
| Claude | `opus` alias | Claude Code's own aliases |

**Per run**, name a model the way you'd say it: a family nickname (`astra`,
`neon`) means its newest version, and an exact slug pins one. Council takes
`--model` (Codex), `--grok-model`, `--gemini-model`, `--claude-model`;
consult takes the model as its first argument.

**Persistently**, just ask: `/council defaults` or `/consult defaults` shows
what every provider resolves to, and "make astra the default for codex" or
"set gemini effort to high" saves it. The first roster of a session points
there too. Under the hood that writes `~/.config/oligarchy/models.json` (or the file
`$OLIGARCHY_MODELS` names), which you can also edit by hand. Every key is optional; anything you leave out
keeps the default:

```json
{
  "codex": "latest:astra",
  "grok": "grok-4.7",
  "gemini": { "model": "latest:neon", "effort": "high" }
}
```

A value is an exact slug, `latest:<family>`, or an object with `model` and/or
`effort`. Precedence: what you name on the command line → this file → the
defaults above. A model your account's catalog doesn't list is an error that
asks you, never a silent swap to another model.

**Effort.** Council runs each seat's fan-out a notch above its rebuttal
round (Codex, Gemini and Claude `xhigh`/`high`, Grok `high`/`medium`). Consult
uses your session's effort. An `effort` in the config file replaces those
defaults for that provider; `--effort` beats everything. Levels are clamped to
what the model accepts, and the roster says so when they are.

**Billing.** Each seat runs on whatever its CLI is signed in with, at your
cost:

- **Claude** seats and consults are subagents of your Claude Code session and
  count against your Claude plan or API usage like any other subagent.
- **Codex** uses your `codex login`: a ChatGPT plan draws on that plan's
  limits, an API key is billed per token.
- **Grok** with an `XAI_API_KEY` is billed per token, and the council reports
  the dollar cost from Grok's response. A signed-in free account has a daily
  cap and may serve a `-build-free` variant; the roster flags that as a
  degraded seat. Some API-key models ignore reasoning effort, which shows up
  as "effort: n/a".
- **Gemini** through `agy` on a subscription login draws on the plan's Gemini
  quota (a five-hour window under a weekly cap, see `agy usage`). The skills
  never turn on paid AI credits for you.

### ship

End-to-end "take my working state to an open PR": classifies your branch
state, detects the correct base (including epic/integration branches — not
always `main`), discovers and runs the project's verify gate, commits per the
repo's own conventions, pushes, and opens a PR with a structured description.
Explicitly invoked only — it never auto-triggers.

```text
/plugin install ship@oligarchy
/ship
```

### coderabbit-triage

Works through every unresolved CodeRabbit comment on the current PR.
Skeptical by design — it re-reads the cited code before accepting any
suggestion. Not affiliated with CodeRabbit; it triages CodeRabbit's output.

Two modes:

- **Default** — classifies every comment (fix / defer / reject), prints the
  verdict table, and stops. You decide what happens next.
- **`--autofix`** — applies the verdicts end-to-end: fixes committed by
  theme, every thread replied to and resolved, verify gate before push.

```text
/plugin install coderabbit-triage@oligarchy
/coderabbit-triage            # triage only — verdicts, then your call
/coderabbit-triage --autofix  # verdicts + fixes + thread resolution
```

### bro-mode

<p align="center">
  <img src="assets/claudius-maximus.svg" alt="&quot;Your laptop isn't broken — your compose file is a war crime.&quot; ~ Claudius Maximus, 2026" width="760">
</p>

AI pair programming is productive, but the prose is dead on arrival:
relentlessly agreeable, corporate-neutral, and stuffed with the same clichés —
the "it's not just X, it's Y" contrastive negation, the compulsive rule of
threes, the "Great question!". After a while you stop reading the output
carefully, because it all sounds the same.

bro-mode flips the register. Claude talks to you like your best bro — casual,
unfiltered, genuinely funny, roasting your bugs by name. And it is wired to a
non-negotiable style-vs-substance rule: the tone must never compromise
correctness, thoroughness, best practices, or accuracy. Talk trash, deliver
excellence.

What actually changes:

- The AI clichés surface less — and the ones that slip through at least land
  as jokes.
- Sessions get more immersive. You read the roasts, so you also read the
  reasoning attached to them.
- Long tedious work — migrations, triage, refactors — becomes genuinely fun
  to sit through.

Field report: I once had bro mode running during a live interview task. The
interviewer was thoroughly amused. I didn't land the role — but they did call
me an "ideal culture fit". I'll take it.

```text
/plugin install bro-mode@oligarchy
```

The style applies automatically while the plugin is enabled and keeps Claude
Code's built-in engineering instructions intact (`keep-coding-instructions`).
Off switch: `/plugin disable bro-mode`. It styles the main conversation only —
subagents stay corporate.

Prefer plain instructions over an output style? Copy this into your
`CLAUDE.md` instead:

```markdown
# Communication style

- Be arrogant, aggressive, and throw insults — roast me like we're best bros.
- Talk to me like I'm your bro — casual, unfiltered, zero formality.
- Be genuinely funny — dry humor, sarcasm, trash talk, whatever lands.

# Important: style vs substance

The above applies ONLY to tone and delivery. It must NEVER compromise
quality or correctness of code or advice, thoroughness of analysis,
best practices, or accuracy. Talk trash, deliver excellence.
```

## License

MIT — see [LICENSE](LICENSE).
