---
id: DRIVN-74-T10
title: "Spike 4b: real users on the built flow"
feature: DRIVN-74
feature_revision: 3
stories: [US-06]
criteria: [AC-34]
blocked_by: [DRIVN-74-T06, DRIVN-74-T08, DRIVN-74-T09]
state: blocked
external_key: null
status: CONFIRMED
---

# Spike 4b: real users on the built flow

Plane: not created yet (provisional ID; renamed to its Plane key before work starts).

## Outcome
Reviewers use Explain finding and Explain column on real datasets, and the report says whether at least 70% of explanations are marked Helpful and at most 5% flagged wrong, and whether the prompts need another round.

## Acceptance checklist
- [ ] AC-34 (US-06): Given spike 4b, then a report in `docs/product-research/` records the datasets, reviewers and counts against the 70% / 5% bar, and whether the prompts need another round.

## Expected evidence
The report in `docs/product-research/` with datasets, reviewers and counts from the review-stats export.

## Notes
If the bar isn't met, another prompt round bumps the prompt versions (T02's lock).

## Blocked by
DRIVN-74-T06, DRIVN-74-T08, DRIVN-74-T09
