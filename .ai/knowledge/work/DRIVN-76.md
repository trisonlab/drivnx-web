---
id: DRIVN-76
legacy_id: DRIVN-74-T02
title: "AI core: provider interface, OpenAI-compatible adapter, fake provider and validator"
feature: DRIVN-74
feature_revision: 3
stories: [US-05, US-07]
criteria: [AC-21, AC-22, AC-25, AC-27, AC-32]
blocked_by: [DRIVN-75]
state: ready
external_key: DRIVN-76
status: CONFIRMED
---

# AI core: provider interface, OpenAI-compatible adapter, fake provider and validator

Plane: [DRIVN-76](https://app.plane.so/drivnx/browse/DRIVN-76/) · was `DRIVN-74-T02`

## Outcome
DrivnX can ask any OpenAI-compatible endpoint for a structured answer and trust only what is schema-valid and cited. One adapter serves every endpoint, asking for `json_schema` output and falling back to `json_object` with the schema in the prompt; a fake provider replays recorded fixtures so no test contacts an endpoint; items citing unknown IDs are dropped and counted; an answer invalid as a whole is retried once; and changing a prompt's text without bumping its version fails the tests.

## Acceptance checklist
- [ ] AC-21 (US-05): Given a response with an item citing an ID that wasn't in the context sent, then that item is dropped, the others are shown, and the UI says how many were dropped.
- [ ] AC-22 (US-05): Given a response that fails schema validation as a whole, including from an endpoint that refused `json_schema`, then it is retried once without a new preview. If it fails again, the user sees an error, nothing is shown, and `ai_request.status` is `failed`.
- [ ] AC-25 (US-05): Given a column whose name is written as an instruction to the model, when the fake provider follows it, then the output still fails validation unless it is schema-valid and cited, and nothing is written but the `ai_request`.
- [ ] AC-27 (US-05): Given a prompt file whose text changed, when the tests run without bumping its `prompt_version`, then they fail.
- [ ] AC-32 (US-07): Given CI, then every AI test runs against the fake provider with recorded fixtures, and nothing contacts an endpoint. A `pytest -m live` smoke test against a configured endpoint exists and is skipped by default.

## Expected evidence
pytest for the adapter (both output modes), validator (dropped items, whole-answer failure and the single retry), prompt lock and a column named as an instruction; CI run showing no network call; `pytest -m live` present and skipped by default.

## Notes
Starts from T01's code. `httpx` moves from the dev group to the runtime dependencies (ADR 0014). Gate before starting: ADRs 0014, 0015 and 0016 accepted.

Decided in building it (2026-12-11, with the user): an answer whose every statement and pattern cites IDs that weren't sent has nothing to show, so it fails as a whole and is retried once like a schema failure (AC-22), instead of showing an empty explanation with a count.

AC-25's "nothing is written but the `ai_request`" is checked where requests are written, in DRIVN-79: this ticket's code writes nothing at all.

## Blocked by
DRIVN-75, done (#70). The gate is met: ADRs 0014, 0015 and 0016 accepted on 2026-12-11 (#71).
