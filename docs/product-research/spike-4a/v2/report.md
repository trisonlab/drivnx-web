# Spike 4a: which models and prompts explain profiles well enough (DRIVN-75)

Written by `uv run --frozen python -m tests.spike_4a report` from the runs in `spike-4a/`. Do not edit the table by hand.

Bar (spec DRIVN-74): at least 95% schema-valid after one retry, at least 90% of statements with valid citations, at most 5% of answers flagged for an unsupported claim.

Prompts: explain_finding v2, explain_column v2. Profiles: customers, orders, sensors, staff; 34 cases a run.

| Candidate | Model | Answers | Schema-valid | Valid citations | Flagged | Median s | p90 s | Tokens in / out (mean) | Meets the bar |
|---|---|---|---|---|---|---|---|---|---|
| gemma4-e4b | `gemma4:e4b-it-q4_K_M` | 34 | 94% | 99% | 9% | 173.68 | 258.54 | 1519 / 1313 | no |
| phi4-mini | `phi4-mini:3.8b-q4_K_M` | 34 | 91% | 97% | 26% | 91.64 | 132.32 | 1510 / 360 | no |
| qwen3-4b-instruct-2507 | `qwen3:4b-instruct-2507-q4_K_M` | 34 | 100% | 97% | 24% | 85.25 | 131.45 | 1287 / 348 | no |
