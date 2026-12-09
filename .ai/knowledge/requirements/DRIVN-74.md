---
id: DRIVN-74
external_key: DRIVN-74
legacy_id: CFX-APP-ai-profiling
kind: feature
title: "AI on the Profile screen: consent-gated explanations for profiling results"
summary: "Add optional AI through one OpenAI-compatible provider layer, for a local model or the user's own API key, so a user can ask for a cited, plain-language explanation of a finding or a column on any profiled source, always after seeing exactly what will be sent. AI output is shown, never saved."
owner: drivnx-web
lifecycle: approved
revision: 3
approved_revision: 3
approval_evidence: "user approved revision 3 as written in chat, 2026-12-08, after drivnx-web#64 merged it with the AI ADRs renumbered 0014-0016"
updated: "2026-12-08"
related: [DRIVN-9, DRIVN-8, DRIVN-45, DRIVN-60]
status: CONFIRMED
---

# AI on the Profile screen: consent-gated explanations for profiling results

## Problem
A user who has just profiled an unfamiliar source sees metrics and up to six kinds of finding (`possibly_sensitive`,
`not_fitting`, `duplicate_rows`, `missing_values`, `possible_identifier`, `single_value`), produced by fixed rules
(`packages/profiling/findings.py`). An analyst often can't tell what a finding means for their data, whether it
matters, what to check next, or what a column probably holds. Section 6 of the direction doc makes AI the way to help,
without ever letting it become the source of truth, and Section 1 says egress must be explicit.

Phase 1 is a free, open-source release whose target users try DrivnX with no friction. AI must therefore work with a
free local model or with a low-cost API key the user brings, not with one paid provider.

This slice delivers the first part of M8 on what exists today: profiles of CSV, Parquet, XLSX sheets and PostgreSQL
tables. It needs neither the Dictionary (M6) nor the Contract (M7).

Source of truth: `../drivnx-docs/docs/DrivnX_Phase1_Development_Direction.md` (Sections 1, 3, 6, 7, 9, 10, 11 and 12),
ADRs 0004 and 0008, and the proposed ADRs 0014 (provider and models), 0015 (consent and context policy) and 0016
(output contract).

## Scope
In:
- **Spike 4a, before any app work:** a standalone script that compares models on fixed profiles, locks the first
  prompts and picks the recommended models.
- **Explain finding**: what a finding means, why it matters and what to check next, for all six kinds. For
  `not_fitting`, when values are approved, it also groups the non-fitting values into patterns.
- **Explain column**: what a column probably holds, what stands out in its profile and what to check next.
- Both work for every profiled source (CSV, Parquet, XLSX sheet, PostgreSQL table or view). They are triggered by the
  user, one target at a time, shown only when AI is on, answered in the right-hand Intelligence & Review panel, and not
  saved.
- **Not-fitting values on request** (non-AI): the most frequent values of a column that don't fit its type, computed
  fresh, for sources that measure them.
- One OpenAI-compatible provider layer for local and external AI, and a fake provider for tests.
- Settings → AI: mode, endpoint, model, API key (OS credential store), recommended presets, health check, disclosure.
- The context preview before every request, in both modes.
- Raw values, opt-in for each request, with limits.
- An `ai_request` record of every request, without the payload.
- The header privacy indicator.
- Helpful / Not helpful and "Something here is wrong" feedback, and the review-stats export.
- **Spike 4b**: a check with real users once both actions work in the app.

## Assumptions
- ASSUMPTION: every supported endpoint speaks the OpenAI chat-completions API (`POST {base}/chat/completions`, `GET
  {base}/models`). Hosted providers, OpenRouter, Ollama and llama-server do; the spike confirms each preset.
- ASSUMPTION: the request asks for structured output with `response_format` of type `json_schema`. An endpoint that
  refuses it is asked again with type `json_object` and the schema in the prompt. The validator decides either way.
- ASSUMPTION: spike 4a candidates are 1–2 low-cost hosted models reached through the team's own keys (such as a Gemini
  Flash or GPT mini model, possibly through OpenRouter) and the small local models Phi-4-mini (MIT) and Qwen3
  (Apache-2.0), served by Ollama or llama-server. Exact model IDs are fixed when the spike starts.
- ASSUMPTION: the spike 4a bar for a recommended model is at least 95% schema-valid answers after the one retry, at
  least 90% of statements with valid citations, and at most 5% of answers a reviewer flags as making an unsupported
  claim.
- ASSUMPTION: the spike 4b bar is at least 70% of explanations marked Helpful and at most 5% flagged "Something here is
  wrong", over the explanations that got feedback.
- ASSUMPTION: raw values are at most the 10 most frequent values of the target column, each cut at 200 characters
  (ADR 0015). Not-fitting values follow the same limits.
- ASSUMPTION: timeouts are 60 s for external endpoints and 180 s for local ones.
- ASSUMPTION: the built screens meet WCAG 2.2 AA.

## User Stories
### US-01 — Turn AI on with a local model or my own key, and know where requests go
### US-02 — See exactly what will be sent before any AI request, and change it
### US-03 — Ask AI to explain a finding in plain language, including why values don't fit
### US-04 — Ask AI what a column probably holds
### US-05 — Trust that AI can't invent evidence, keep my data, or leak what I didn't approve
### US-06 — Say whether an explanation helped, and share the counts without sharing my data
### US-07 — As a developer, know which models and prompts work before building, and prove the AI paths without calling a provider in CI

## Decisions and Contracts
Decided with the user in chat, 2026-12-04 (grilling session, Q1–Q16), then revised on 2026-12-05 after team feedback
in Pumble #meetings, which the user accepted:
- **Provider:** one OpenAI-compatible adapter over `httpx` serves every hosted and local endpoint. No provider SDK is
  added (ADR 0014).
- **Models:** the user picks a recommended preset or enters an endpoint and model of their own. Presets come from spike
  4a and live in code; a custom entry is labelled "Not evaluated by DrivnX".
- **Local AI is first-class**, with Phi-4-mini and Qwen3 tested from the start. DrivnX never downloads models or bundles
  a model server in this slice; packaged builds with llama-server are a release decision outside this spec.
- **Spike 4 is split.** 4a runs first, as a script, and decides models and prompts. 4b runs with users after Explain
  finding and Explain column work, and decides whether the prompts need another round.
- **Scope:** Explain finding (with patterns for values that don't fit) and Explain column. *What to look at first*
  moves to M5, so ranking is designed once with the Executive Overview. Missing-value markers and *Explain changes*
  with run comparison become later follow-up specs if still needed after M5. *Draft description* moves to the M6 spec,
  *Suggest identifier* and *Suggest contract rule* to M7.
- **All profiled sources:** the actions read saved observations and findings, which every source type has, and values
  on request, which exists for CSV, Parquet, XLSX sheets and PostgreSQL objects. A typed database column never has a
  `not_fitting` finding, so patterns don't arise there.
- **Not saved:** AI output lives in the panel and is gone when the panel closes or the target changes. Only the
  `ai_request` row is written. ADR 0016 decisions 6–7 (Inferred, supersede) don't apply here.
- **Trigger:** on request, one target at a time. Nothing runs automatically after a profile run.
- **Endpoints:**
  - External mode accepts only an `https` base URL.
  - Local mode accepts only a loopback host (`127.0.0.1`, `::1` or `localhost`), over `http` or `https`, so "nothing
    leaves this device" stays true. Default `http://127.0.0.1:11434/v1` (Ollama).
  - The backend alone calls the endpoint. The browser never reaches it.
- **Consent** (ADR 0015): AI is a workspace-level opt-in, every request still shows the preview, and raw values need
  approval for each request, which is never remembered. The preview's destination line names the endpoint's host and the
  model.
- **Disclosure:** External mode says requests go to the named host, that host's terms and data-use policy apply, and
  links the policy for a recommended preset. It makes no claim of zero retention or compliance.
- **Context categories:** metadata (required), statistics and findings (on by default, can be unticked), and raw values
  (off by default).
- **Raw values:** optional for both actions. For a `not_fitting` finding they are the most frequent non-fitting values;
  otherwise the most frequent values. Not offered for `duplicate_rows`. Computed fresh (ADR 0004), at most 10, each
  cut. A possibly sensitive column is excluded unless the user ticks it in the preview. Never written to SQLite or logs.
- **What a request records:** endpoint host, model, whether it was a preset, prompt version, action, target, approved
  categories, column names included, a raw-values flag, a SHA-256 of the exact payload sent, token counts when the
  endpoint reports them, outcome, timing, and later the user's feedback. Never the payload text or the response.
- **API key:** optional (local endpoints need none), kept in the OS credential store through `local_api/credentials.py`
  (ADR 0008), one entry per workspace and endpoint host. Write-only from the browser and shown masked.
- **Output contract** (ADR 0016): one Pydantic schema per action. Every statement and pattern cites at least one context
  item ID, and one citing an unknown ID is dropped while the others are shown with a count of how many were dropped.
  Each answer carries a confidence band (low / medium / high) with a one-line reason, never a number.
- **Failure:** a response invalid as a whole is retried once with the same approved context and no new preview. If the
  retry also fails, the user sees an error and nothing is shown.
- **Prompts:** one file per action in `packages/ai/prompts/`, with `prompt_version` in frontmatter, first written and
  locked by spike 4a. A lock file of content hashes makes any wording change bump the version. Every endpoint gets the
  same prompt.
- **Prompt injection:** context goes in a separate JSON data block, the model gets no tools, and output can only be
  schema-valid and cited. Nothing AI returns is saved or applied, so the worst case is a misleading answer on screen,
  which the citations and the "wrong" flag expose.
- **Feedback:** Helpful / Not helpful and "Something here is wrong", stored on the `ai_request` row. Counts only leave
  the machine through the review-stats export, which the user writes on request from Settings.
- **Wording:** "Explanation" in the UI, marked as AI-written.

Binding from earlier:
- ADR 0004: values from source data are computed on request and never saved. This slice extends that to AI context.
- ADR 0008: secrets live in the OS credential store, or in memory only where there is none.
- First slice: session, Host and Origin checks on every new route, and GET routes don't change anything.
- CSV profile: finding texts hold no column name, value or number. AI answers are built from the observations a finding
  cites, at request time.

API (`/api/ai`, plus one non-AI route):
- `GET /api/ai/settings`, `PUT /api/ai/settings` (mode, endpoint, model), `PUT /api/ai/key`, `DELETE /api/ai/key`
- `GET /api/ai/health`: whether the endpoint answers `GET {base}/models` and lists the chosen model.
- `POST /api/ai/preview`: takes an action and a target (finding ID, or run ID and column), builds the context and
  returns the preview, plus a short-lived preview ID.
- `POST /api/ai/requests`: sends exactly the previewed context, by preview ID, and returns the validated answer.
- `POST /api/ai/requests/{id}/cancel`
- `PUT /api/ai/requests/{id}/feedback`: helpful / not helpful, and the wrong flag.
- `GET /api/ai/review-stats`: the export file.
- Non-AI: the not-fitting values of a column on request, alongside today's values route.

## High-Level Design
- `packages/ai` holds the interface, the OpenAI-compatible and fake providers, schemas, prompts, context builder, policy
  and validator. It depends on `domain` and reads through `artifacts` and `profiling`, but never on `apps/local-api`.
- The context builder turns a target and the chosen categories into a context document, giving each item a stable ID
  (`obs:<id>`, `finding:<id>`, `column:<name>`, `value:<n>`). Spike 4a uses the same builder on fixed profiles.
- The policy enforces the Assumptions' limits, the endpoint rules and the sensitive-column rule. It is the only AI code
  that fetches raw values.
- A preview is held in memory on the runtime for at most 10 minutes. Sending by preview ID means the browser can't
  change what is sent after approving it, and nothing has to be stored.
- The validator checks the schema and drops items with unknown citations. The valid answer goes back to the browser
  and is not written anywhere.
- `packages/profiling` gains not-fitting values on request.
- UI: an "Explain" button on each finding row (`Findings.tsx`) and each column row (`ProfileTab.tsx`), for every source
  type, shown only when AI is on. Each opens the preview modal, and the answer appears in the right panel with its
  citations linked to the evidence already on screen (`evidenceId`).

## Low-Level Design
- New table `ai_request`: id, created_at, endpoint_host, model, preset (bool), prompt_version, action, target (JSON),
  approved_categories (JSON), columns (JSON), raw_values_included, payload_sha256, input_tokens, output_tokens
  (nullable), status (`succeeded` / `partially_dropped` / `failed` / `cancelled`), dropped_count, error_kind,
  feedback (`helpful` / `not_helpful` / null), flagged_wrong. No payload or response column.
- Workspace settings gain AI endpoint base URL and model. The key is never stored there.
- Schemas, each a list of sections of statements `{text, cites: [id]}`, plus `confidence: {band, reason}`:
  - `FindingExplanation`: `means` / `why_it_matters` / `check_next`, plus optional `patterns: [{pattern, cites}]` for
    `not_fitting`
  - `ColumnExplanation`: `probably_holds` / `stands_out` / `check_next`
- Presets: a short list in `packages/ai` of `{label, base_url, model, mode, policy_url}`, written from spike 4a's
  results. Changing it needs a release.
- Dependencies: `httpx` (BSD-3-Clause) moves from the dev group to the runtime dependencies and serves the adapter;
  `keyring` serves the credential store. Nothing else is added.

## Acceptance Criteria
- AC-01 (US-07): Given spike 4a, then a report in `docs/product-research/` records, for each candidate model on the same fixed profiles, the share of schema-valid answers, of statements with valid citations and of answers flagged for an unsupported claim, plus latency and tokens, and names the models that meet the bar. The presets and the locked prompt versions match the report.
- AC-02 (US-01): Given a new workspace, then AI mode is off, no AI button is shown, and no request to any endpoint is possible, including a direct call to `POST /api/ai/preview` or `POST /api/ai/requests`.
- AC-03 (US-01): Given Settings → AI, when the user picks External and a recommended preset, enters an API key and saves, then the key is stored in the OS credential store, the screen shows it masked, and no API route ever returns it.
- AC-04 (US-01): Given Settings → AI, when the user enters a custom endpoint and model instead of a preset, then it is saved and labelled "Not evaluated by DrivnX" in Settings and in every preview.
- AC-05 (US-01): Given External mode, when the base URL isn't `https`, or given Local mode, when its host isn't `127.0.0.1`, `::1` or `localhost`, then saving is refused with a message saying why.
- AC-06 (US-01): Given External mode, then a short disclosure names the endpoint's host, says what is sent and that the host's own terms and data-use policy apply, and links that policy for a recommended preset. It makes no claim of zero retention or compliance.
- AC-07 (US-01): Given either mode, when Settings → AI opens, then a health check shows whether the endpoint answers and lists the chosen model. For a local endpoint that doesn't, it says how to start Ollama or llama-server and pull a recommended model; DrivnX doesn't download it.
- AC-08 (US-01): Given each AI mode, then the header indicator reads "AI off", "Local AI: nothing leaves this device" or "External AI: <host>, sends only what you approve", and clicking it opens Settings → AI.
- AC-09 (US-02): Given any Explain button, when it is chosen, then a preview opens before anything is sent. It shows the endpoint host and model, whether it is a preset, the context categories with metadata required, the target, the raw-values choice, an estimated count of input tokens, a "View exact payload" toggle showing the JSON, and Send and Cancel.
- AC-10 (US-02): Given a preview, when the user unticks a category, then the payload and the estimate update, and the sent request contains nothing from that category.
- AC-11 (US-02): Given a preview, when the user sends, then the payload sent is byte-for-byte the one previewed, its SHA-256 matches the `ai_request` record, and a send with an unknown or expired preview ID is refused.
- AC-12 (US-02): Given the raw-values box left unticked, then the payload holds no value from the source. Given it ticked, then it holds at most 10 values of the target column, each cut at 200 characters, computed fresh.
- AC-13 (US-02): Given a column flagged possibly sensitive, then its values are excluded even with raw values ticked, unless the user ticks that column too. The tick isn't remembered for the next request.
- AC-14 (US-02): Given a full journey with distinctive planted values sent to the fake provider with raw values ticked, then a raw scan of `workspace.db` and its WAL finds none of them, nor any text of an answer, and logs at their most detailed hold none either.
- AC-15 (US-03): Given a finding of each of the six kinds, when the user runs Explain finding and sends, then the right panel shows what it means, why it matters and what to check next, each statement citing the finding or its observations, with a confidence band and its reason. Nothing is added to any artifact, and an `ai_request` is recorded.
- AC-16 (US-03): Given a column with values that don't fit its type, when the user asks for its values, then the 10 most frequent non-fitting values are shown with their counts, computed fresh and not saved, with AI on or off.
- AC-17 (US-03): Given a `not_fitting` finding with raw values ticked, when the user runs Explain finding and sends, then the answer also lists patterns the non-fitting values follow, each citing the values it covers. With raw values unticked, no patterns are asked for or shown.
- AC-18 (US-04): Given a profiled column, when the user runs Explain column and sends, then the right panel shows what it probably holds, what stands out and what to check next, each statement citing the column's observations or findings, with a confidence band and its reason. Nothing is saved but the `ai_request`.
- AC-19 (US-03, US-04): Given a profile of each source type (CSV, Parquet, XLSX sheet, PostgreSQL table), then Explain finding and Explain column work on it, and raw values come from that source's values on request.
- AC-20 (US-03, US-04): Given an answer on screen, when the user follows a citation, then the cited observation or finding is shown and focused. When the panel closes or another target is chosen, the answer is gone, and opening it again needs a new preview and Send.
- AC-21 (US-05): Given a response with an item citing an ID that wasn't in the context sent, then that item is dropped, the others are shown, and the UI says how many were dropped.
- AC-22 (US-05): Given a response that fails schema validation as a whole, including from an endpoint that refused `json_schema`, then it is retried once without a new preview. If it fails again, the user sees an error, nothing is shown, and `ai_request.status` is `failed`.
- AC-23 (US-05): Given a request in progress, when the user cancels it, or it passes 60 s (external) or 180 s (local), then it stops, nothing from it is shown, and the status says why.
- AC-24 (US-05): Given an authentication, rate-limit, unknown-model or network error from the endpoint, then the user sees a plain message naming the cause and what to do, and the API key never appears in it or in logs.
- AC-25 (US-05): Given a column whose name is written as an instruction to the model, when the fake provider follows it, then the output still fails validation unless it is schema-valid and cited, and nothing is written but the `ai_request`.
- AC-26 (US-05): Given every AI request, then an `ai_request` row records its endpoint host, model, preset flag, prompt version, action, target, categories, columns, raw-values flag, payload hash, tokens when reported and status, and holds no payload or response text.
- AC-27 (US-05): Given a prompt file whose text changed, when the tests run without bumping its `prompt_version`, then they fail.
- AC-28 (US-05): Given the workspace database, logs and exports after a full journey, then a scan finds no API key.
- AC-29 (US-06): Given an answer on screen, when the user marks it Helpful or Not helpful, or flags "Something here is wrong", then the choice is saved on its `ai_request` row and can be changed while the answer is shown.
- AC-30 (US-06): Given Settings, when the user chooses Export review stats, then a JSON file is written with counts by action, endpoint host, model, preset flag and prompt version of answers requested, succeeded, failed, marked Helpful, Not helpful and flagged wrong, plus the DrivnX version, and no column names or content.
- AC-31 (US-01): Given AI switched from on to off, then AI buttons disappear, any answer on screen closes, and AI routes refuse requests. Not-fitting values on request keep working.
- AC-32 (US-07): Given CI, then every AI test runs against the fake provider with recorded fixtures, and nothing contacts an endpoint. A `pytest -m live` smoke test against a configured endpoint exists and is skipped by default.
- AC-33 (US-07): Given the installed wheel, then the journey of enabling AI, profiling a CSV, previewing, sending Explain finding to the fake provider, seeing the cited explanation and marking it Helpful passes in Playwright from one origin, with an automated accessibility check on the preview, settings and answer panel.
- AC-34 (US-06): Given spike 4b, then a report in `docs/product-research/` records the datasets, reviewers and counts against the 70% / 5% bar, and whether the prompts need another round.
- AC-35 (US-07): Given the threat register, the direction doc and ADRs 0014–0016, then they cite this spec, ADR 0014 records the OpenAI-compatible layer and presets, ADR 0015 the endpoint rules and generic disclosure, and the three ADRs are accepted.

## Non-functional
- **Security:** no value from a source and no AI response is saved. No secret is in SQLite, logs, exports or responses.
  AI routes keep the session, Host and Origin checks. Only the backend calls an endpoint, and Local mode only reaches a
  loopback host.
- **Cost:** the preview shows the estimated input tokens. DrivnX shows no prices, needs no paid key for local AI, and
  recommends low-cost hosted presets.
- **Performance (ASSUMPTION):** the preview opens within 1 s. Endpoint latency isn't a target, but the UI shows progress
  and allows cancelling.
- **Accessibility (ASSUMPTION):** WCAG 2.2 AA. The preview modal traps focus and works by keyboard, the answer panel
  is announced when it fills, and confidence bands don't rely on colour alone.

## Verification
- Each criterion is covered by a test naming its ID, such as `DRIVN-74/AC-02`, except AC-01, AC-34 and AC-35, which
  are checked by reading their reports and documents.
- pytest for `packages/ai`, `packages/profiling`, storage and the API; Vitest for the preview, settings and answer
  panel; Playwright for AC-33.
- Live endpoint calls and Windows credential-store behaviour are reported as NOT RUN until they can run.

## Dependencies
- `DRIVN-9` (CSV profile), `DRIVN-45` (PostgreSQL) and `DRIVN-60` (XLSX and Parquet) for runs, observations, findings,
  sensitive flags and values on request.
- ADR 0008 for the OS credential store.
- Proposed ADRs 0014, 0015 and 0016, accepted before ticket 2.
- The team's own API keys for the hosted candidates in spike 4a, and a machine that can run the local candidates.
- One runtime dependency: `httpx`, already a dev dependency, moves to the runtime dependencies (ADR 0014).

## Planned tickets (after approval)
1. *Spike 4a*: a standalone script with the context builder, schemas and first prompts, run on fixed profiles against
   the candidate models; writes the report, the presets and the locked prompts
2. AI interface, OpenAI-compatible adapter, fake provider and fixtures, from the spike's code
3. Settings → AI (mode, endpoint, model, presets, key in the credential store, health check, disclosure, header
   indicator)
4. Policy (including raw values and endpoint rules) and the preview modal
5. Explain finding, end to end on the fake provider, in the right panel, for every source type
6. Explain column
7. Not-fitting values on request (non-AI), and patterns in Explain finding
8. Helpful / wrong feedback and the review-stats export
9. *Spike 4b*: real users on the built flow, against the 70% / 5% bar
10. Full-journey E2E, security checks (no key, values or responses in the DB, WAL or logs) and the document updates
    in AC-35

## Out of Scope
Later: *What to look at first* and rule-based prioritisation (M5), missing-value markers, run comparison and *Explain
changes* (follow-up specs after M5 if still needed), *Draft description* and the review inbox (M6), *Suggest
identifier* and *Suggest contract rule* (M7), *Suggest relationship*, saving AI answers, downloading models or
bundling a model server (a release decision), a conversational assistant, data-residency or zero-retention options.
Not planned for Phase 1: AI running automatically after profiling, AI detection of personal data, autonomous AI
actions, AI changing any trust state, generating cleaning code or SQL, embeddings or a vector store, and orchestration
frameworks (Section 4).

## Open Questions
None blocks approval.
- **Candidate model IDs** for spike 4a are fixed when it starts, including whether a hosted model is reached directly or
  through OpenRouter.
- **Phase 1 Public Release & Licensing doc:** its local-model plan (Phi-4-mini, Qwen3, llama-server in packaged builds)
  isn't in drivnx-docs or this repo, so this spec relies on the team's summary of it. Link it when it is shared.
- **Where Settings → AI lives** in the shell is settled in ticket 3.

## Conflicts with Current System
- **First slice AC-34:** the indicator reads "Processing: Local · External AI: Off". AC-08 here replaces its wording.
- **Direction doc Section 6:** "one approved external provider" becomes any OpenAI-compatible endpoint the user
  chooses, with recommended presets. Section 6 and the M8 note in Section 10 need a dated note.
- **Direction doc Section 10:** M8's first slice is Explain finding and Explain column; *What to look at first* moves
  to M5.
- **ADR 0014** (Anthropic first, a fixed allow-list, Ollama experimental) is rewritten by this revision before it is
  accepted. **ADR 0015** gains the endpoint rules and the generic disclosure.

## Revision History
- Revision 1: Initial draft from the user's decisions in chat, 2026-12-04; not approved. Replaces the deleted draft
  `CFX-APP-ai-enablement` (revision 1, 2026-11-17).
- Revision 2: Added What to look at first, Find hidden missing values with markers, patterns for non-fitting values, and
  Explain changes with run comparison, by the user's decision in chat, 2026-12-04; then rebased on main (ADRs renumbered
  0014–0016, the API key in ADR 0008's store, Plane keys); not approved.
- Revision 3: Team feedback in Pumble #meetings, accepted by the user in chat, 2026-12-05. One OpenAI-compatible layer
  instead of Anthropic only, with presets and custom endpoints; local AI first-class with Phi-4-mini and Qwen3; spike 4
  split, with 4a first; scope trimmed to Explain finding and Explain column, for every profiled source. Approved by
  the user in chat, 2026-12-08.
