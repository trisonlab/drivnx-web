# 0016 — AI output contract: structured, cited, banded, versioned, and always Inferred

- **Status:** Accepted 2026-12-11 by the team (proposed 2026-11-17)
- **Date:** 2026-11-17
- **Source:** The user's decisions in chat on 2026-11-17, recorded in spec `CFX-APP-ai-enablement` (deleted); now applied by spec `DRIVN-74`; direction doc
  Sections 3 (confidence only on Inferred items), 6 (structured outputs only), 10 (AI fixtures) and 12 (trust-state rules)

## Context

Section 6 says free-form AI text never enters the domain model, and all responses are schema-validated. Section 10's AI
fixtures check schema validity, unsupported claims, evidence references, raw-value leakage and the Inferred state. The
direction doc doesn't say how "unsupported claims" are caught, how confidence is expressed, or how a prompt change shows
up in provenance.

## Decision

**1. One Pydantic schema per action.** A response that fails its schema as a whole is retried once with the same
approved context. If the retry also fails, nothing is saved.

**2. Every suggestion cites its evidence.** Each item sent has a stable ID (`obs:`, `finding:`, `field:`, `entry:`).
Each suggestion must cite at least one, and a suggestion citing an ID that wasn't sent is dropped. The others are kept,
and the user is told how many were dropped. The citations become the item's `evidence_references`, which View Evidence
opens.

**3. Confidence is a band, not a number:** `low`, `medium` or `high`, with a one-line reason. A percentage the model rates
itself on would be false precision.

**4. Prompts are versioned files.** `packages/ai/prompts/<action>.md` carries `prompt_version` in its frontmatter. A
lock file of content hashes makes the tests fail when the text changes without a version bump. The version goes into
every ProvenanceEvent and `ai_request` row.

**5. Context is data, not instructions.** It goes in a separate JSON block, and the instructions say to treat it as data.
The model gets no tools.

**6. Output is always Inferred, with actor AI.** The domain layer already refuses AI moving anything to Confirmed or
Defined. Each action has a test that tries.

**7. A new suggestion supersedes the open one** for the same target. The old one leaves the inbox and is recorded with a
system `supersede` action.

*Note (2026-12-04): M8 is now AI on the Profile screen (`DRIVN-74`). Its explanations are shown, never
saved, so decisions 6 and 7 and the `SUPERSEDE` consequence apply from the first spec that saves AI output (M6).
Decisions 1–5 apply to explanations: each cited statement plays the part of a "suggestion".*

## Alternatives considered

| Option | Why not |
|---|---|
| Free text, parsed later | Section 6 forbids free text in the domain model. |
| Numeric confidence | Not calibrated. Users would read 0.87 as a probability. |
| Drop the whole response if one citation is wrong | Throws away good suggestions in a batch of 50 for one bad one. |
| Prompts inline in code | Changes slip through without a version bump, so provenance can't tell suggestions apart. |
| Keep every suggestion for the same target | The inbox fills with competing drafts and review stats double-count. |

## Consequences

- "Unsupported claim" becomes partly mechanical: no citation, no suggestion. A cited but wrong claim still needs a
  person, which is why everything stays Inferred.
- `packages/domain/trust.py` gains a `SUPERSEDE` action for `Actor.SYSTEM`.
- Review stats can be split by prompt version, so spike 4 and later prompt changes can be compared.
- **Revisit when:** a provider offers verifiable grounding, or users want calibrated confidence and there's data to
  calibrate it.
