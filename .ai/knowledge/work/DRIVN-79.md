---
id: DRIVN-79
legacy_id: DRIVN-74-T05
title: "Explain finding, end to end on every source type"
feature: DRIVN-74
feature_revision: 3
stories: [US-01, US-02, US-03, US-04, US-05]
criteria: [AC-11, AC-15, AC-19, AC-20, AC-23, AC-24, AC-26, AC-31]
blocked_by: [DRIVN-78]
state: blocked
external_key: DRIVN-79
status: CONFIRMED
---

# Explain finding, end to end on every source type

Plane: [DRIVN-79](https://app.plane.so/drivnx/browse/DRIVN-79/) · was `DRIVN-74-T05`

## Outcome
A user sends Explain finding and reads a cited explanation in the right panel: what it means, why it matters and what to check next, with a confidence band, for each of the six finding kinds and every source type. The payload sent is the one previewed, an `ai_request` row records it without content, citations jump to their evidence, closing the panel discards the answer, cancel and timeouts stop the request, endpoint errors say what to do without the key, and switching AI off removes the buttons and refuses the routes.

## Acceptance checklist
- [ ] AC-11 (US-02): Given a preview, when the user sends, then the payload sent is byte-for-byte the one previewed, its SHA-256 matches the `ai_request` record, and a send with an unknown or expired preview ID is refused.
- [ ] AC-15 (US-03): Given a finding of each of the six kinds, when the user runs Explain finding and sends, then the right panel shows what it means, why it matters and what to check next, each statement citing the finding or its observations, with a confidence band and its reason. Nothing is added to any artifact, and an `ai_request` is recorded.
- [ ] AC-19 (US-03, US-04): Given a profile of each source type (CSV, Parquet, XLSX sheet, PostgreSQL table), then Explain finding and Explain column work on it, and raw values come from that source's values on request.
- [ ] AC-20 (US-03, US-04): Given an answer on screen, when the user follows a citation, then the cited observation or finding is shown and focused. When the panel closes or another target is chosen, the answer is gone, and opening it again needs a new preview and Send.
- [ ] AC-23 (US-05): Given a request in progress, when the user cancels it, or it passes 60 s (external) or 180 s (local), then it stops, nothing from it is shown, and the status says why.
- [ ] AC-24 (US-05): Given an authentication, rate-limit, unknown-model or network error from the endpoint, then the user sees a plain message naming the cause and what to do, and the API key never appears in it or in logs.
- [ ] AC-26 (US-05): Given every AI request, then an `ai_request` row records its endpoint host, model, preset flag, prompt version, action, target, categories, columns, raw-values flag, payload hash, tokens when reported and status, and holds no payload or response text.
- [ ] AC-31 (US-01): Given AI switched from on to off, then AI buttons disappear, any answer on screen closes, and AI routes refuse requests. Not-fitting values on request keep working.

## Expected evidence
API tests on the fake provider for each finding kind and source type, the payload hash, unknown or expired preview IDs, timeouts and each endpoint error; Vitest for the answer panel and citations; an `ai_request` row with no payload or response text.

## Notes
The first thin path through every layer. Explain column (T06), patterns (T08) and feedback (T09) build on it.

## Blocked by
DRIVN-78
