---
id: DRIVN-77
legacy_id: DRIVN-74-T03
title: "Settings → AI: mode, endpoint, model, presets, key and health"
feature: DRIVN-74
feature_revision: 3
stories: [US-01]
criteria: [AC-02, AC-03, AC-04, AC-05, AC-06, AC-07, AC-08]
blocked_by: [DRIVN-76]
state: blocked
external_key: DRIVN-77
status: CONFIRMED
---

# Settings → AI: mode, endpoint, model, presets, key and health

Plane: [DRIVN-77](https://app.plane.so/drivnx/browse/DRIVN-77/) · was `DRIVN-74-T03`

## Outcome
A user turns AI on with a local model or their own key and always knows where requests go. AI is off in a new workspace and every AI route refuses; Settings → AI offers the recommended presets or a custom endpoint labelled "Not evaluated by DrivnX"; the key goes to the OS credential store and is never returned; external endpoints must be `https` and local ones loopback; External mode shows the disclosure; a health check lists the chosen model; and the header indicator names the mode.

## Acceptance checklist
- [ ] AC-02 (US-01): Given a new workspace, then AI mode is off, no AI button is shown, and no request to any endpoint is possible, including a direct call to `POST /api/ai/preview` or `POST /api/ai/requests`.
- [ ] AC-03 (US-01): Given Settings → AI, when the user picks External and a recommended preset, enters an API key and saves, then the key is stored in the OS credential store, the screen shows it masked, and no API route ever returns it.
- [ ] AC-04 (US-01): Given Settings → AI, when the user enters a custom endpoint and model instead of a preset, then it is saved and labelled "Not evaluated by DrivnX" in Settings and in every preview.
- [ ] AC-05 (US-01): Given External mode, when the base URL isn't `https`, or given Local mode, when its host isn't `127.0.0.1`, `::1` or `localhost`, then saving is refused with a message saying why.
- [ ] AC-06 (US-01): Given External mode, then a short disclosure names the endpoint's host, says what is sent and that the host's own terms and data-use policy apply, and links that policy for a recommended preset. It makes no claim of zero retention or compliance.
- [ ] AC-07 (US-01): Given either mode, when Settings → AI opens, then a health check shows whether the endpoint answers and lists the chosen model. For a local endpoint that doesn't, it says how to start Ollama or llama-server and pull a recommended model; DrivnX doesn't download it.
- [ ] AC-08 (US-01): Given each AI mode, then the header indicator reads "AI off", "Local AI: nothing leaves this device" or "External AI: <host>, sends only what you approve", and clicking it opens Settings → AI.

## Expected evidence
API tests for the settings and key routes, the endpoint rules and AI-off refusal; Vitest for Settings → AI and the header indicator; the key masked on screen and absent from every response.

## Notes
Workspace settings already hold `ai_mode`; this ticket adds the endpoint and model beside it. Where Settings → AI lives in the shell is decided here (an open question in the spec).

## Blocked by
DRIVN-76
