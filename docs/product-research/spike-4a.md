# Spike 4a: which models and prompts explain profiles well enough (DRIVN-75)

Written by `uv run --frozen python -m tests.spike_4a report` from the runs in `spike-4a/`. Do not edit the table by hand.

Bar (spec DRIVN-74): at least 95% schema-valid after one retry, at least 90% of statements with valid citations, at most 5% of answers flagged for an unsupported claim.

Prompts: explain_finding v3, explain_column v3. Profiles: customers, orders, sensors, staff; 34 cases a run.

| Candidate | Model | Answers | Schema-valid | Valid citations | Flagged | Median s | p90 s | Tokens in / out (mean) | Meets the bar |
|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | `gemini-3.5-flash-lite` | 34 | 100% | 100% | 0% | 3.11 | 8.32 | 1491 / 262 | yes |
| qwen3-4b-instruct-2507 | `qwen3:4b-instruct-2507-q4_K_M` | 34 | 100% | 98% | 29% | 117.37 | 172.18 | 1434 / 362 | no |

## What the spike decided

- **Models that meet the bar:** `gemini-3.5-flash-lite` only.
- **Presets** (`packages/ai/presets.py`): Gemini 3.5 Flash-Lite, External, through Google's OpenAI-compatible endpoint
  (`https://generativelanguage.googleapis.com/v1beta/openai`), with its policy at
  <https://ai.google.dev/gemini-api/terms>. **No local preset:** no local model met the bar, so a local endpoint (Ollama,
  llama-server) is still supported but is a custom entry, labelled "Not evaluated by DrivnX". A test holds the presets
  to this table.
- **Locked prompts:** `explain_finding` v3 and `explain_column` v3, with their hashes in
  `packages/ai/prompts/lock.json`. A test fails on any wording change until `prompt_version` and the lock are bumped.

## Every run, by prompt version

The table above holds the latest prompt version's runs only. Earlier runs, with their review sheets and reports, are
in `spike-4a/v1/` and `spike-4a/v2/`. All ran on the same four fixed profiles and 34 cases.

| Candidate | Prompt | Schema-valid | Valid citations | Flagged | Median s |
|---|---|---|---|---|---|
| Phi-4-mini `phi4-mini:3.8b-q4_K_M` | v1 | 97% | 95% | 61% | 59 |
| | v2 | 91% | 97% | 26% | 92 |
| Qwen3 4B `qwen3:4b-instruct-2507-q4_K_M` | v1 | 100% | 99% | 76% | 73 |
| | v2 | 100% | 97% | 24% | 85 |
| | v3 | 100% | 98% | 29% | 117 |
| Gemma 4 E4B `gemma4:e4b-it-q4_K_M` | v1 | 94% | 98% | 38% | 110 |
| | v2 | 94% | 99% | 9% | 174 |
| Gemini 3.5 Flash-Lite `gemini-3.5-flash-lite` | v3 | 100% | 100% | 0% | 3.1 |

- **v1 → v2:** v1 sent `masked_patterns` without saying what they were, and about three quarters of the flags were
  models reading a pattern as a real value, a placeholder or hidden data. v2 sends them as `value_shapes` with a key,
  gives the dataset an ID, and adds a "How to read the document" section. Flags fell by two thirds for all three.
- **v2 → v3** (tried on Qwen3 only): rules against misread percentages, made-up example values, shape detail a shape
  doesn't hold and words that contradict the numbers. Qwen3 mostly ignored them, and its flags rose from 24% to 29%.
  Prompting has done what it can for a 4B model; the remaining levers are the context's data (for example sending
  counts instead of percentages) or a bigger model.
- **Gemini on v3:** no statement flagged. Its answers are accurate because they are cautious: most restate the figures
  or reword the finding's own text, so they add less than the local models tried to. Spike 4b, with real users, tells
  whether that is helpful enough.

## How the answers were reviewed

One reviewer (Claude) read every statement of every schema-valid answer and marked it `x` in the review sheet when its
cited items didn't support it: it contradicts them, invents something (a value, cause or detail they don't hold),
reads a value shape as a value, placeholder or hidden data, or gives an example value that contradicts the cited
shape. An answer with any marked statement counts as flagged. A sheet with no marks counts as reviewed only with its
`reviewed-<label>` file.

## Limits

- **One reviewer**, not two: no agreement rate.
- **Not held out:** v2 and v3 were written after reading the same 34 cases they were scored on.
- **Not every candidate ran the latest prompts:** Phi-4-mini and Gemma 4 E4B stopped at v2. Both missed the bar on
  schema-valid answers (91%, 94%) as well as on flags, and Gemma took about 3 minutes an answer.
- **Local timings** are from one CPU-only machine (Intel i7, 16 GB) and say little about a machine with a GPU.
- **Not run:**
  - `gpt-oss:20b`, `Inkling-2-Mini` and `Qwen4-35B-A3B` need a bigger machine; skipped for now (2026-12-09).
  - `gpt-5.4-mini` was skipped because the team's OpenAI key was rejected (HTTP 401).

  Any of them can be added later with `run <label>` and a review, and becomes a preset only if it meets the bar.
