# Council review benchmark

Does `/council review` find more real bugs than one model, and does each stage earn its place? This benchmark measures that on real bugs from public repositories. It runs locally, as you, on your own provider logins. It is not part of CI.

## What a case is

Each case in [`corpus/cases.json`](corpus/cases.json) is one commit from a public, permissively licensed repository:

- **bug cases**: a commit that introduced one bug (`head`), its parent (`base`), and the later commit that fixed it (`fix`). The answer key (`truth`) lists where that bug shows up in `head`: a file and line range per location, with a description. Some bugs live in two places (for example a producer and its consumer); they are still one bug.
- **clean controls**: a commit with no known bug. Every finding on one is a candidate false positive.

Cases are pinned by SHA and fetched at prepare time. No third-party code is vendored here. Bug-introducing commits date from 2026 or later, to limit how much a model can have memorized the fix. The corpus spans TypeScript (hono), Python (click, marshmallow), Go (kong) and Rust (clap).

## Keeping the answer key away from the models

- `prepare.py` builds one template per case: a fresh repository with two commits (the trees of `base` and `head`), no upstream history, no remote, neutral commit messages, and an opaque directory name.
- `run.py` reviews a **fresh copy** of that template in a new temp directory named after the upstream project, so no run sees another run's leftovers, a case id, the clone cache, or this repository. The chair writes its report into a second temp directory, copied into `results/` afterwards.
- After each run, the transcript and every seat output are scanned for the clone cache path, `corpus/cases.json`, and the upstream `base`/`head`/`fix` SHAs. A hit marks the run as suspected leakage, and scoring leaves it out unless you pass `--include-leaky`.

The models still run as you, with network access. A seat that goes looking through your home directory or the upstream project online can find the fix. The leak scan catches the traces this leaves in what the seats report, not every possible read.

## How a run is scored

Every case-run executes `/council review --deep` once. That run's artifacts are scored at nine stages:

| Stage | Source |
|---|---|
| `seat:codex`, `seat:grok`, `seat:gemini`, `seat:claude` | each seat's fan-out findings, copied from the council scratchpad (the chair-parsed `<seat>-findings.json` where the skill writes one) |
| `union` | the deduplicated union the chair built |
| `post_refutation` | the union minus findings the `--deep` round refuted |
| `final` | what the chair's final report kept |
| `agreed` | union findings raised by 2 or more model families |
| `final_agreed` | final-report findings raised by 2 or more model families |

A single-seat stage stands in for running that model alone. The comparison is fair on findings but not on cost. Non-deep chair synthesis is not measured directly. A seat counts only in runs where it answered: when the chair's roster marks it degraded, absent, or out of quota, or its output carries a failure signal, it is left out of that run's seat stage.

Every finding goes to an LLM judge (`claude -p --model sonnet`, set with `--judge-model`) with the change, the code around the cited line, the known bug, and the fix commit. A finding is the known bug only if its claim would stop being true once the fix is applied. The judge labels it:

- `tp`: it identifies the known bug, from any file or line
- `fp`: the code contradicts it
- `plausible`: a real defect other than the known bug
- `unclear`: the evidence can't decide

Recall counts bugs: a stage finds a case's bug when any of its findings is a `tp`. Precision is `tp / (tp + fp)`. Verdicts are cached in `results/judge-cache.json`, so re-scoring costs nothing. A failed judge call is never cached: the finding scores `unclear` this time, the failure count is printed, `score.py` exits 2, and the next score retries it.

`--no-judge` is free and deterministic: a finding inside a bug location's line range ±5 counts as found, everything else is `unjudged`, and no precision or false-positive numbers are computed.

The summary also reports:

- precision of findings raised by two or more model families vs one
- what refutation killed, what the chair killed on its own, and what it kept despite refutation
- whether repeated runs of a bug case agree on finding it
- seat availability
- minutes per bug found
- runs skipped as incomplete, leaky, or invalid, and a warning when runs mix configurations

## Running it

Prerequisites: `git`, Python 3.11+, `claude`, and whichever seat CLIs you have (`codex`, `grok`, `agy`), already logged in. Everything else is standard library.

```bash
# 1. Clone the corpus repos and build fixture templates (cache: ~/.cache/bro-code-evals,
#    override with BRO_EVALS_CACHE)
python3 evals/council/harness/prepare.py

# 2. Check the commands, then run. Finished runs are skipped.
python3 evals/council/harness/run.py --dry-run --case 'marshmallow-1'
python3 evals/council/harness/run.py --case 'marshmallow-1' --runs 1      # smoke test
python3 evals/council/harness/run.py                              # full suite, 2 runs per case

# 3. Score.
python3 evals/council/harness/score.py
```

Run results land in `evals/council/results/` (gitignored). Each run gets a `transcript.jsonl`, a `report.json`, a `sp/` copy of the council scratchpad, and a `meta.json`. `meta.json` is written last and marks the run complete. A run that timed out, wrote an invalid report, or is missing a seat file it claims is complete gets rerun next time.

Useful `run.py` flags:

- `--plugin-dir plugins/council` evaluates this checkout's skill instead of the installed plugin.
- `--model` sets the chair model. Default `opus`.
- `--seats` sets the roster passed to `--only`. Default all four. It is explicit, so a local "drop grok by default" rule doesn't silently shrink the roster.
- `--permission-mode` defaults to `auto`. `bypassPermissions` lets the chair and the unsandboxed Claude seat run any command as you while reading third-party code; the temp checkout does not contain that.
- `--timeout-min` defaults to 90. On timeout, the chair and every process it started (seat CLIs included) are killed before the next run. The chair runs with `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`: by default headless `claude -p` stops background tasks 10 minutes after its last turn, which kills a slow seat before the chair can synthesize. The same happens on Ctrl-C. Processes are found through the process tree and through an environment token. On macOS, `ps` cannot read the environment of Apple's own binaries, so one of those that detaches from the tree between two polls can survive. Seat CLIs are not Apple binaries.
- Before each run, `run.py` waits while `results/PAUSE` exists. `harness/quota_guard.py` (needs the [CodexBar](https://github.com/steipete/CodexBar) CLI) checks every subscription the suite draws on every 30 minutes. It writes that file when any window drops below 15% remaining and removes it once every window is back at 25%. The run in progress always finishes. Start it next to the suite: `python3 evals/council/harness/quota_guard.py --seats codex,gemini,claude`.
- A complete run made with a different chair model, seat list, permission mode, or plugin dir is not overwritten: `--rerun` replaces it.
- `--keep-workdir` keeps each run's temp checkout for debugging.

## Cost and quota

A `--deep` run is four fan-out sessions plus one refutation session per critical or high finding, and often takes 20 to 40 minutes. The full suite (19 cases × 2 runs) is 38 of those. On subscriptions, spread it over several days.

Grok's free tier usually runs out within a run or two. An out-of-quota seat is recorded, not retried, and each seat's numbers use only the runs where it answered. Check the seat-availability table before comparing seats.

## Known limits

- The chair writes `report.json` and copies the scratchpad because the harness asks it to, in a note appended after the `/council` command. That note is the only intervention, and the skill itself is unchanged. The note never names the benchmark, but the chair can still tell it is being recorded.
- Clean controls are best-effort. A commit with no known bug may still have an undiscovered one, so its findings judged `plausible` are reported separately, not as false positives.
- Each case runs twice. Treat single-digit differences between stages as noise.
- The judge is a model. The same finding reworded (a seat's raw claim vs the chair's merged one) can land on different labels. `classifications.json` lists every verdict with its reason, so spot-check close calls.

## Harness tests

```bash
python3 -m unittest discover -s evals/council/harness/tests
```

No network and no model calls.
