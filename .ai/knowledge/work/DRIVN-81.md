---
id: DRIVN-81
legacy_id: DRIVN-74-T07
title: "Not-fitting values on request, without AI"
feature: DRIVN-74
feature_revision: 3
stories: [US-03]
criteria: [AC-16]
blocked_by: []
state: ready
external_key: DRIVN-81
status: CONFIRMED
---

# Not-fitting values on request, without AI

Plane: [DRIVN-81](https://app.plane.so/drivnx/browse/DRIVN-81/) · was `DRIVN-74-T07`

## Outcome
For a column with values that don't fit its type, a user can see the 10 most frequent non-fitting values with their counts, computed fresh and never saved, whether AI is on or off.

## Acceptance checklist
- [ ] AC-16 (US-03): Given a column with values that don't fit its type, when the user asks for its values, then the 10 most frequent non-fitting values are shown with their counts, computed fresh and not saved, with AI on or off.

## Expected evidence
API tests for each source type, including nothing written to `workspace.db`; Vitest for the list.

## Notes
Split from the spec's planned ticket 7 so it can start now: it builds on the existing values on request and needs nothing from AI. T08 uses these values for patterns.

## Blocked by
None, it can start now.
