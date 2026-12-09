# Spike 4a: which models and prompts explain profiles well enough (DRIVN-75)

Written by `uv run --frozen python -m tests.spike_4a report` from the runs in `spike-4a/`. Do not edit the table by hand.

Bar (spec DRIVN-74): at least 95% schema-valid after one retry, at least 90% of statements with valid citations, at most 5% of answers flagged for an unsupported claim.

Prompts: explain_finding v3, explain_column v3. Profiles: customers, orders, sensors, staff; 34 cases a run.

| Candidate | Model | Answers | Schema-valid | Valid citations | Flagged | Median s | p90 s | Tokens in / out (mean) | Meets the bar |
|---|---|---|---|---|---|---|---|---|---|
| gemini-3.5-flash-lite | `gemini-3.5-flash-lite` | 34 | 100% | 100% | 0% | 3.11 | 8.32 | 1491 / 262 | yes |
| qwen3-4b-instruct-2507 | `qwen3:4b-instruct-2507-q4_K_M` | 34 | 100% | 98% | 29% | 117.37 | 172.18 | 1434 / 362 | no |
