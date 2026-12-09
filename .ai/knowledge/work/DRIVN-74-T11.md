---
id: DRIVN-74-T11
title: "Full journey, security checks and document updates"
feature: DRIVN-74
feature_revision: 3
stories: [US-02, US-05, US-07]
criteria: [AC-14, AC-28, AC-33, AC-35]
blocked_by: [DRIVN-74-T06, DRIVN-74-T08, DRIVN-74-T09]
state: blocked
external_key: null
status: CONFIRMED
---

# Full journey, security checks and document updates

Plane: not created yet (provisional ID; renamed to its Plane key before work starts).

## Outcome
The installed wheel passes the whole journey in Playwright from one origin, with accessibility checks on the preview, settings and answer panel; planted values, answers and the API key are found nowhere in `workspace.db`, its WAL, logs or exports; and the threat register, direction doc and ADRs cite the spec as built.

## Acceptance checklist
- [ ] AC-14 (US-02): Given a full journey with distinctive planted values sent to the fake provider with raw values ticked, then a raw scan of `workspace.db` and its WAL finds none of them, nor any text of an answer, and logs at their most detailed hold none either.
- [ ] AC-28 (US-05): Given the workspace database, logs and exports after a full journey, then a scan finds no API key.
- [ ] AC-33 (US-07): Given the installed wheel, then the journey of enabling AI, profiling a CSV, previewing, sending Explain finding to the fake provider, seeing the cited explanation and marking it Helpful passes in Playwright from one origin, with an automated accessibility check on the preview, settings and answer panel.
- [ ] AC-35 (US-07): Given the threat register, the direction doc and ADRs 0014–0016, then they cite this spec, ADR 0014 records the OpenAI-compatible layer and presets, ADR 0015 the endpoint rules and generic disclosure, and the three ADRs are accepted.

## Expected evidence
Playwright run on the wheel with the accessibility report; raw scans of the database, WAL, logs and exports; the documents updated.

## Notes
ADRs 0014-0016 are accepted before T02 starts; this ticket checks they say what was built.

## Blocked by
DRIVN-74-T06, DRIVN-74-T08, DRIVN-74-T09
