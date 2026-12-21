# Council review benchmark: baseline (2026-12-21)

The first full run of the review benchmark. It is the reference every later
change to `/council review` is measured against.

## Setup

- Council 0.5.0 / 0.5.1 (review mode is identical in both), `/council review --deep`.
- Seats: codex `gpt-6.2-sol` @xhigh, gemini `gemini-4-neon` @xhigh, claude `opus` @xhigh.
  Grok was excluded. The chair was `opus`.
- Corpus: 14 bug cases (hono, click, marshmallow, kong, clap) and 4 clean
  controls, 2 runs each: 36 scored runs. `click-c2` is excluded (see Corpus
  problems).
- Judge: Sonnet, 702 verdicts, none failed.
- Cost: about 11 hours of wall time including quota pauses, and $80 of chair
  usage at API prices (on a subscription). That is about 25 minutes and $3.10 per
  bug the final report caught.

## Results

| Stage | Recall | Precision | False positives per clean run |
|---|---|---|---|
| codex seat | 93% | 29% | 2.25 |
| gemini seat | 93% | 35% | 1.50 |
| claude seat | 89% | **57%** | 1.25 |
| union of seats | 93% | 32% | 3.88 |
| after refutation | 89% | 31% | 3.88 |
| **final report** | **93%** | **35%** | **3.12** |

Recall counts each bug once per run. Precision is real hits over real hits plus
false positives; findings the judge rated "plausible" (possibly real, not the
known bug) count on neither side.

What it shows:

- **No recall gain.** The final report found the bug in 26 of 28 runs. So did
  codex alone.
- **Worse precision than a single seat.** The claude seat alone was right more
  often (57% against 35%) and raised fewer false positives on clean code.
- **The `--deep` refutation round did nothing useful.** It refuted 2 real hits and
  2 false positives, and recall dropped from 93% to 89% before the chair put a
  refuted bug back.
- **The chair's own kills were good.** It dropped 22 findings without a
  refutation: 14 false positives, 8 plausible, no real hits.
- **The merge can lose a seat's finding.** In click-4 run 2 the claude seat found
  the bug, but the union and the final report did not contain it.
- **Agreement between families is real signal.** Findings raised by 2 or more
  families were 42% precise; findings from one family were 17% precise.

## Variants scored from the same runs

These need no new sessions: they filter the findings the runs already produced.

| Variant | Recall | Precision | False positives per clean run |
|---|---|---|---|
| final report | 93% | 35% | 3.12 |
| final, raised by 2+ families (`final_agreed`) | 93% | 42% | 1.25 |
| `final_agreed`, code files only (no docs, tests, changelog) | 89% | 52% | 0.50 |

## Success bar

The council has to beat every single model it seats, or it is not worth four
times the sessions. Against this baseline that means, for the final report:

- recall at least 93% (the best seat), and
- precision above 57% (the claude seat), and
- at most 1.25 false positives per clean run (the claude seat).

No variant above meets it yet.

## Corpus problems

- **click-c2 is not clean.** Upstream commit `7a81527` (2026-12-01) later changed
  the `NoSuchCommand` call this control introduced, for the
  `token_normalize_func` case that all three seats flagged. It must become a bug
  case or leave the corpus.
- **click-c1 and marshmallow-c1** carry most of the clean-run noise: 6 false
  positives and 6 plausible (click-c1), 16 and 5 (marshmallow-c1) in the final
  reports. hono-c1 had 3 false positives and hono-c2 none. Worth a manual look
  before trusting either as a control.

## Run notes

- The suite needed `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`: by default headless
  `claude -p` stops background seats 10 minutes after the chair's last turn.
- A Mac on battery sleeps under `caffeinate -i`; sleep-damaged runs were moved
  aside and rerun.
- Codex's five-hour window was the only limit hit (on `gpt-6.3-astra`, before the
  switch to sol). Gemini's weekly quota ended the suite at about 20% left.
