---
id: DRIVN-75
legacy_id: DRIVN-74-T01
title: "Spike 4a: pick the models and lock the first prompts"
feature: DRIVN-74
feature_revision: 3
stories: [US-07]
criteria: [AC-01]
blocked_by: []
state: ready
external_key: DRIVN-75
status: CONFIRMED
---

# Spike 4a: pick the models and lock the first prompts

Plane: [DRIVN-75](https://app.plane.so/drivnx/browse/DRIVN-75/) · was `DRIVN-74-T01`

## Outcome
A standalone script builds the AI context from fixed profiles, asks each candidate model for Explain finding and Explain column with the first prompts and schemas, and scores the answers against the bar: at least 95% schema-valid after one retry, at least 90% of statements with valid citations, at most 5% flagged for an unsupported claim. Its report names the models that meet the bar, and from it come the recommended presets and the locked prompt versions.

## Acceptance checklist
- [ ] AC-01 (US-07): Given spike 4a, then a report in `docs/product-research/` records, for each candidate model on the same fixed profiles, the share of schema-valid answers, of statements with valid citations and of answers flagged for an unsupported claim, plus latency and tokens, and names the models that meet the bar. The presets and the locked prompt versions match the report.

## Expected evidence
The report in `docs/product-research/` with per-model counts, latency and tokens on the same fixed profiles; the script and its fixed profiles committed so the run can be repeated; the presets and prompt versions matching the report.

## Notes
Candidates (fixed here, as the spec leaves model IDs to the spike). Local, served by Ollama or llama-server: Phi-4-mini (MIT), Qwen3-4B-Instruct-2507, Gemma 4 E4B, Inkling-2-Mini (Apache-2.0, 26.4B with 3.4B active), gpt-oss-20b, and Qwen4-35B-A3B (Apache-2.0, about 37 GB at Q4) with `reasoning_effort` off and low. Hosted, through the team's own keys: one Gemini Flash-Lite and one OpenAI mini model; check current IDs and prices on the providers' own pages. Use official model tags only, never community re-uploads. The script's context builder, schemas and prompts become the starting code of T02.

## Blocked by
None, it can start now.
