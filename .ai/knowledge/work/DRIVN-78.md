---
id: DRIVN-78
legacy_id: DRIVN-74-T04
title: "Policy and the preview: see and change what will be sent"
feature: DRIVN-74
feature_revision: 3
stories: [US-02]
criteria: [AC-09, AC-10, AC-12, AC-13]
blocked_by: [DRIVN-77]
state: blocked
external_key: DRIVN-78
status: CONFIRMED
---

# Policy and the preview: see and change what will be sent

Plane: [DRIVN-78](https://app.plane.so/drivnx/browse/DRIVN-78/) · was `DRIVN-74-T04`

## Outcome
Choosing Explain on a finding opens a preview before anything is sent: endpoint host and model, preset or not, context categories, target, the raw-values choice, an input-token estimate and the exact JSON payload. Unticking a category removes it from the payload. Raw values are off by default, at most 10 values of 200 characters when on, and a possibly sensitive column's values stay out unless that column is ticked too, for this request only.

## Acceptance checklist
- [ ] AC-09 (US-02): Given any Explain button, when it is chosen, then a preview opens before anything is sent. It shows the endpoint host and model, whether it is a preset, the context categories with metadata required, the target, the raw-values choice, an estimated count of input tokens, a "View exact payload" toggle showing the JSON, and Send and Cancel.
- [ ] AC-10 (US-02): Given a preview, when the user unticks a category, then the payload and the estimate update, and the sent request contains nothing from that category.
- [ ] AC-12 (US-02): Given the raw-values box left unticked, then the payload holds no value from the source. Given it ticked, then it holds at most 10 values of the target column, each cut at 200 characters, computed fresh.
- [ ] AC-13 (US-02): Given a column flagged possibly sensitive, then its values are excluded even with raw values ticked, unless the user ticks that column too. The tick isn't remembered for the next request.

## Expected evidence
pytest for the policy and payload builder (categories, value limits, sensitive columns); Vitest for the preview modal; the payload updating with each tick.

## Notes
Send arrives in T05; until then the preview can be opened and cancelled.

## Blocked by
DRIVN-77
