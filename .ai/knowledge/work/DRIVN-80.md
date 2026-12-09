---
id: DRIVN-80
legacy_id: DRIVN-74-T06
title: "Explain column"
feature: DRIVN-74
feature_revision: 3
stories: [US-03, US-04]
criteria: [AC-18, AC-19]
blocked_by: [DRIVN-79]
state: blocked
external_key: DRIVN-80
status: CONFIRMED
---

# Explain column

Plane: [DRIVN-80](https://app.plane.so/drivnx/browse/DRIVN-80/) · was `DRIVN-74-T06`

## Outcome
A user asks what a profiled column probably holds and gets what stands out and what to check next, each statement citing the column's observations or findings, with a confidence band, on every source type. Nothing is saved but the `ai_request`.

## Acceptance checklist
- [ ] AC-18 (US-04): Given a profiled column, when the user runs Explain column and sends, then the right panel shows what it probably holds, what stands out and what to check next, each statement citing the column's observations or findings, with a confidence band and its reason. Nothing is saved but the `ai_request`.
- [ ] AC-19 (US-03, US-04): Given a profile of each source type (CSV, Parquet, XLSX sheet, PostgreSQL table), then Explain finding and Explain column work on it, and raw values come from that source's values on request.

## Expected evidence
API tests on the fake provider for each source type; Vitest for the column's Explain entry point and answer.

## Notes
Reuses T05's preview, send, panel and validator.

## Blocked by
DRIVN-79
