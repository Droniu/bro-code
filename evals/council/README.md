# Council review benchmark

Does `/council review` find more real bugs than one model, and does each stage earn its place? This benchmark measures that on real bugs from public repositories. It runs locally, as you, on your own provider logins. It is not part of CI.

## What a case is

Each case in [`corpus/cases.json`](corpus/cases.json) is one commit from a public, permissively licensed repository:

- **bug cases**: a commit that introduced a bug (`head`), its parent (`base`), and the later commit that fixed it (`fix`). The bug's file, line range in `head`, and a description form the answer key (`truth`).
- **clean controls**: a commit with no known bug. Every finding on one is a candidate false positive.

Cases are pinned by SHA and fetched at prepare time. No third-party code is vendored here. Bug-introducing commits date from 2026 or later, to limit how much a model can have memorized the fix.

## How a run is scored

Every case-run executes `/council review --deep` once. That run's artifacts are scored at seven stages:

| Stage | Source |
|---|---|
| `seat:codex`, `seat:grok`, `seat:gemini`, `seat:claude` | each seat's raw fan-out findings, copied from the council scratchpad |
| `union` | the deduplicated union the chair built |
| `post_refutation` | the union minus findings the `--deep` round refuted |
| `final` | what the chair's final report kept |

A single-seat stage stands in for running that model alone. The comparison is fair on findings but not on cost. Non-deep chair synthesis is not measured directly.

A finding hits a bug when it names the same file and a line within ±5 of the bug's range. Same-file findings outside the window, and findings with no candidate bug, go to an LLM judge (`claude -p --model haiku`) with the fix diff and the surrounding code. The judge labels each one `tp`, `fp` (contradicted by the code), `plausible` (a real defect other than the known bug), or `unclear`. Precision is `tp / (tp + fp)`. Verdicts are cached in `results/judge-cache.json`, so re-scoring costs nothing.

The summary also reports:

- precision of findings raised by two or more model families vs one
- what refutation killed: true positives vs false positives
- what the chair killed
- whether repeated runs of a case agree
- seat availability
- minutes per bug found

## Running it

Prerequisites: `git`, Python 3.11+, `claude`, and whichever seat CLIs you have (`codex`, `grok`, `agy`), already logged in. Everything else is standard library.

```bash
# 1. Clone the corpus repos and build fixtures (cache: ~/.cache/bro-code-evals,
#    override with BRO_EVALS_CACHE)
python3 evals/council/harness/prepare.py

# 2. Check the commands, then run. Resumable: finished runs are skipped.
python3 evals/council/harness/run.py --dry-run --case 'marshmallow-1'
python3 evals/council/harness/run.py --case 'marshmallow-1' --runs 1      # smoke test
python3 evals/council/harness/run.py                              # full suite, 2 runs per case

# 3. Score. --no-judge is free and deterministic, but leaves out-of-window findings unjudged.
python3 evals/council/harness/score.py
```

Run results land in `evals/council/results/` (gitignored). Each run gets a `transcript.jsonl`, a `report.json`, a `sp/` copy of the council scratchpad, and a `meta.json`.

Useful `run.py` flags:

- `--plugin-dir plugins/council` evaluates this checkout's skill instead of the installed plugin.
- `--model` sets the chair model. Default `opus`.
- `--seats` sets the roster passed to `--only`. Default all four. It is explicit, so a local "drop grok by default" rule doesn't silently shrink the roster.
- `--permission-mode` defaults to `auto`.
- `--timeout-min` defaults to 90.

## Cost and quota

A `--deep` run is four fan-out sessions plus one refutation session per critical or high finding, and often takes 20 to 40 minutes. The full suite (17 cases × 2 runs) is 34 of those. On subscriptions, spread it over several days.

Grok's free tier usually runs out within a run or two. An out-of-quota seat is recorded, not retried, and each seat's numbers use only the runs where it answered. Check the seat-availability table before comparing seats.

## Known limits

- Fixtures are fresh two-commit repos with no remote, so a seat can't find the fix in `git log`. A seat with network access could still look up the upstream project.
- The chair writes `report.json` and copies the scratchpad because the harness asks it to, in a note appended after the `/council` command. That note is the only intervention, and the skill itself is unchanged.
- Clean controls are best-effort. A commit with no known bug may still have an undiscovered one, so its findings judged `plausible` are reported separately, not as false positives.
- Each case runs twice. Treat single-digit differences between stages as noise.

## Harness tests

```bash
python3 -m unittest discover -s evals/council/harness/tests
```

No network and no model calls.
