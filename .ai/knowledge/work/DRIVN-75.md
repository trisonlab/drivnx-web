---
id: DRIVN-75
legacy_id: DRIVN-74-T01
title: "Spike 4a: pick the models and lock the first prompts"
feature: DRIVN-74
feature_revision: 3
stories: [US-07]
criteria: [AC-01]
blocked_by: []
state: done
external_key: DRIVN-75
status: CONFIRMED
---

# Spike 4a: pick the models and lock the first prompts

Plane: [DRIVN-75](https://app.plane.so/drivnx/browse/DRIVN-75/) · was `DRIVN-74-T01`

## Outcome
A standalone script builds the AI context from fixed profiles, asks each candidate model for Explain finding and Explain column with the first prompts and schemas, and scores the answers against the bar: at least 95% schema-valid after one retry, at least 90% of statements with valid citations, at most 5% flagged for an unsupported claim. Its report names the models that meet the bar, and from it come the recommended presets and the locked prompt versions.

## Acceptance checklist
- [x] AC-01 (US-07): Given spike 4a, then a report in `docs/product-research/` records, for each candidate model on the same fixed profiles, the share of schema-valid answers, of statements with valid citations and of answers flagged for an unsupported claim, plus latency and tokens, and names the models that meet the bar. The presets and the locked prompt versions match the report.

## Expected evidence
The report in `docs/product-research/` with per-model counts, latency and tokens on the same fixed profiles; the script and its fixed profiles committed so the run can be repeated; the presets and prompt versions matching the report.

## Notes
Candidates (fixed here, as the spec leaves model IDs to the spike). Local, served by Ollama or llama-server: Phi-4-mini (MIT), Qwen3-4B-Instruct-2507, Gemma 4 E4B, Inkling-2-Mini (Apache-2.0, 26.4B with 3.4B active), gpt-oss-20b, and Qwen4-35B-A3B (Apache-2.0, about 37 GB at Q4) with `reasoning_effort` off and low. Hosted, through the team's own keys: one Gemini Flash-Lite and one OpenAI mini model; check current IDs and prices on the providers' own pages. Use official model tags only, never community re-uploads. The script's context builder, schemas and prompts become the starting code of T02.

## Blocked by
None, it can start now.

## Verification (2026-12-09, on `feat/drivn-75-spike-4a-models` from `8016581`)
| Criterion | Evidence | Result |
|---|---|---|
| AC-01: a report in `docs/product-research/` with, per candidate on the same fixed profiles, schema-valid, valid citations, flagged, latency and tokens | `docs/product-research/spike-4a.md`, written by `python -m tests.spike_4a report` from the committed runs and review sheets; earlier prompt versions in `spike-4a/v1/` and `spike-4a/v2/`. Same 4 profiles and 34 cases for every run | PASS |
| AC-01: it names the models that meet the bar | `gemini-3.5-flash-lite` (100% / 100% / 0%); Phi-4-mini, Qwen3 4B and Gemma 4 E4B don't | PASS |
| AC-01: the presets match the report | `packages/ai/presets.py`; `test_ai_prompts.py::test_every_preset_is_a_model_that_met_the_bar_in_the_spike_4a_report` | PASS |
| AC-01: the locked prompt versions match the report | `packages/ai/prompt_lock.py` (v3, v3); `test_ai_prompts.py::test_a_prompt_matches_its_locked_version_and_hash`, which failed on a one-word edit | PASS |
| Repeatable | `tests/spike_4a.py`, `tests/spike_4a_profiles.py` and `testdata/spike-4a/` committed; `test_testdata.py` regenerates the profiles byte for byte; `test_spike_4a.py` covers the runner against a fake endpoint | PASS |

Decided in building it (2026-12-09, with the user): big local models (`gpt-oss:20b`, `Inkling-2-Mini`, `Qwen4-35B-A3B`) and `gpt-5.4-mini` are not run for now, the first for want of a bigger machine, the last because the team's OpenAI key was rejected. No local model met the bar, so there is no local preset: a local endpoint is a custom entry, labelled "Not evaluated by DrivnX".

Checks run:
- `uv run --frozen pytest tests/integration/test_ai_prompts.py tests/integration/test_spike_4a.py tests/integration/test_testdata.py`: 14 passed, including `test_the_spike_4a_script_makes_every_profile_exactly`.
- The CI secret scan (`detect-secrets-hook` over every tracked file): clean.
- `uv run --frozen ruff check packages/ai tests/spike_4a.py tests/integration/test_ai_prompts.py`: all checks passed.
- The rest of `tests/integration`, `tests/golden` and `tests/e2e`: NOT RUN locally; nothing outside `packages/ai` and the spike's own files changed. CI runs them on the PR.

Known limits: one reviewer, and the v2 and v3 prompts were written after reading the cases they were scored on; see the report's Limits.
