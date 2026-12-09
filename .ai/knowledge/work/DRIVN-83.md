---
id: DRIVN-83
legacy_id: DRIVN-74-T09
title: "Helpful / wrong feedback and the review-stats export"
feature: DRIVN-74
feature_revision: 3
stories: [US-06]
criteria: [AC-29, AC-30]
blocked_by: [DRIVN-79]
state: blocked
external_key: DRIVN-83
status: CONFIRMED
---

# Helpful / wrong feedback and the review-stats export

Plane: [DRIVN-83](https://app.plane.so/drivnx/browse/DRIVN-83/) · was `DRIVN-74-T09`

## Outcome
A user marks an answer Helpful or Not helpful, or flags it wrong, and can change it while it's shown; the choice is saved on its `ai_request`. Export review stats writes counts by action, endpoint host, model, preset and prompt version, with the DrivnX version and no column names or content.

## Acceptance checklist
- [ ] AC-29 (US-06): Given an answer on screen, when the user marks it Helpful or Not helpful, or flags "Something here is wrong", then the choice is saved on its `ai_request` row and can be changed while the answer is shown.
- [ ] AC-30 (US-06): Given Settings, when the user chooses Export review stats, then a JSON file is written with counts by action, endpoint host, model, preset flag and prompt version of answers requested, succeeded, failed, marked Helpful, Not helpful and flagged wrong, plus the DrivnX version, and no column names or content.

## Expected evidence
API tests for saving and changing feedback and for the export's fields; the export holds no column name or content; Vitest for the feedback controls.

## Notes
Spike 4b (T10) counts its results from this export.

## Blocked by
DRIVN-79
