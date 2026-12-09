---
id: DRIVN-82
legacy_id: DRIVN-74-T08
title: "Patterns for values that don't fit, in Explain finding"
feature: DRIVN-74
feature_revision: 3
stories: [US-03]
criteria: [AC-17]
blocked_by: [DRIVN-79, DRIVN-81]
state: blocked
external_key: DRIVN-82
status: CONFIRMED
---

# Patterns for values that don't fit, in Explain finding

Plane: [DRIVN-82](https://app.plane.so/drivnx/browse/DRIVN-82/) · was `DRIVN-74-T08`

## Outcome
With raw values ticked, Explain finding on a `not_fitting` finding also lists the patterns the non-fitting values follow, each citing the values it covers. With raw values unticked, no patterns are asked for or shown.

## Acceptance checklist
- [ ] AC-17 (US-03): Given a `not_fitting` finding with raw values ticked, when the user runs Explain finding and sends, then the answer also lists patterns the non-fitting values follow, each citing the values it covers. With raw values unticked, no patterns are asked for or shown.

## Expected evidence
API tests on the fake provider with and without raw values; citations to `value:<n>` validated; Vitest for the patterns section.

## Notes
Split from the spec's planned ticket 7.

## Blocked by
DRIVN-79, DRIVN-81
