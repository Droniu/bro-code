# Models, effort and billing

For [council](../README.md#council) and [consult](../README.md#consult).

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
