# 0015 — AI consent and context policy: workspace opt-in, a preview on every request, raw values never kept

- **Status:** Accepted 2026-12-11 by the team (proposed 2026-11-17, revised 2026-12-05, decision 7)
- **Date:** 2026-11-17
- **Source:** The user's decisions in chat on 2026-11-17, recorded in spec `CFX-APP-ai-enablement` (deleted); now applied by spec `DRIVN-74`; direction doc
  Sections 1 ("Egress must be explicit"), 6, 7 and 11 ("AI consent granularity"); ADR 0004; threat register

## Context

Section 11 leaves consent open: approve once per workspace, or for every request. Section 6 sends metadata by default
and needs separate consent for raw values, free text and sensitive fields. ADR 0004 says values from source data are
computed on request and never saved. AI is the first feature that sends anything off the machine.

## Decision

**1. Consent is hybrid.** Turning on External or Local AI is a workspace-level choice, and AI is off in a new workspace.
Every request still opens a preview showing the endpoint host, model, whether it is a recommended preset, categories,
fields, raw-values choice, estimated input tokens and the exact JSON payload, with Send and Cancel. Local mode uses the
same preview, and only the destination line changes.

**2. Context comes in categories:** metadata (required), statistics, findings, confirmed definitions and dataset purpose,
all ticked by default and each able to be unticked. Raw values are a separate category, unticked by default.

**3. Raw values are approved for each request, and the approval is never remembered.** When ticked, at most the 10 most
frequent values per field are computed fresh and each is cut. Fields flagged possibly sensitive are excluded unless the
user ticks each one.

**4. What is sent is what was previewed.** The runtime holds the built payload in memory for at most 10 minutes under a
preview ID, and Send refers to that ID. The browser can't change a payload after approving it.

**5. Nothing sent is kept.** An `ai_request` row records provider, model, prompt version, categories, field IDs, a
raw-values flag, the payload's SHA-256, token counts and outcome. Payload text, raw values and provider responses are
never written to SQLite or logs. Only validated suggestions are saved, as Inferred items.

**6. The API key lives in the OS credential store,** through the same `local_api/credentials.py` store ADR 0008 set up
for PostgreSQL passwords, set from the browser but never returned by any route.

**7. The user sees where requests go.** An external endpoint must use `https`; a local one must be a loopback host
(ADR 0014). The preview's destination line, the header indicator and the disclosure name the endpoint's host. The
disclosure says that host's own terms and data-use policy apply and links the policy for a recommended preset, with no
claim of zero retention or compliance. A custom endpoint or model is labelled "Not evaluated by DrivnX".

*Note (2026-12-04): M8 is now AI on the Profile screen (`DRIVN-74`), which saves no AI output. Until
the Dictionary (M6) exists, the "confirmed definitions" and "dataset purpose" categories aren't offered, decision 5's
"only validated suggestions are saved" doesn't come up, and the *Draft all undocumented* consequence below applies from
M6. The rest of this ADR applies unchanged.*

## Alternatives considered

| Option | Why not |
|---|---|
| Approve once per workspace, no preview after | Breaks "you see what will be sent" for each request, and spike 5 tests the preview. |
| Approve every request, including turning AI on | The same consent, twice. The workspace switch adds the deliberate "AI is on" step Section 7 asks for. |
| Remember raw-value approval per field | A remembered tick turns into silent egress later. Values are the riskiest category. |
| Store the payload for audit | Raw values would be saved, which breaks ADR 0004. The hash proves what was sent without keeping it. |
| Skip the preview in local mode | Two code paths and two mental models. Users still benefit from seeing what the model sees. |

## Consequences

- An extra click on every AI action. *Draft all undocumented* keeps it to one click per 50 fields.
- An audit can prove that a given payload was sent (by re-hashing it), but can't reconstruct the payload.
- The prompt-injection risk is shifted, not removed: see the threat register and ADR 0016.
- **Revisit when:** spike 5 or user sessions show the preview isn't understood, or enterprise users need payload
  retention under their own controls.
