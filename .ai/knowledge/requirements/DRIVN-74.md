---
id: DRIVN-74
external_key: DRIVN-74
legacy_id: CFX-APP-ai-profiling
kind: feature
title: "AI on the Profile screen: consent-gated explanations for profiling results"
summary: "Add optional external (Anthropic) and local (Ollama) AI behind one provider interface, so a user can ask for cited, plain-language help with a profile: explain a finding or a column, see what to look at first, find hidden missing values, and explain what changed since an earlier run, always after seeing exactly what will be sent. AI output is shown, never saved."
owner: drivnx-web
lifecycle: draft
revision: 2
approved_revision: null
approval_evidence: null
updated: "2026-12-04"
related: [DRIVN-9, DRIVN-8, DRIVN-45, DRIVN-60]
status: CONFIRMED
---

# AI on the Profile screen: consent-gated explanations for profiling results

## Problem
A user who has just profiled an unfamiliar CSV sees metrics and up to six kinds of finding (`possibly_sensitive`,
`not_fitting`, `duplicate_rows`, `missing_values`, `possible_identifier`, `single_value`), produced by fixed rules
(`packages/profiling/findings.py`). An analyst or business user often can't tell:
- what a finding means for their data, whether it matters, or what to check next;
- what a column probably holds;
- where to start when a wide file has dozens of findings;
- that placeholders like `N/A`, `-` or `999` are being counted as real values, so missing counts and statistics are wrong;
- why the values that don't fit a column's type don't fit;
- what changed since the same file was last profiled, and why it might have.

Section 6 of the direction doc makes AI the way to help, without ever letting it become the source of truth, and
Section 1 says egress must be explicit.

This slice delivers M8 on what exists today: the CSV profile (M3). It needs neither the Dictionary (M6) nor the
Contract (M7). AI that writes artifacts (*Draft description*, *Suggest identifier*) belongs to the M6 and M7 specs.

Source of truth: `../drivnx-docs/docs/DrivnX_Phase1_Development_Direction.md` (Sections 1, 3, 6, 7, 9, 10, 11 and 12),
ADR 0004, and the proposed ADRs 0013 (provider and models), 0014 (consent and context policy) and 0015 (output
contract).

## Scope
In, AI actions (each triggered by the user, one target at a time, shown only when AI is on, answered in the right-hand
Intelligence & Review panel, and not saved):
- **Explain finding**: what a finding means, why it matters and what to check next, for all six kinds. For
  `not_fitting`, when values are approved, it also groups the non-fitting values into patterns (for example "two date
  formats" or "numbers with a currency symbol").
- **Explain column**: what a column probably holds, what stands out in its profile and what to check next.
- **What to look at first**: for one profile run, at most 5 findings ranked by how much they matter for this file, each
  with a one-line reason.
- **Find hidden missing values**: for one column, which of its most frequent values look like placeholders for
  "no value". The user can add them to the column's missing-value markers in Source settings.
- **Explain changes**: for a run and an earlier run of the same source, what the measured differences may mean and what
  to check.

In, non-AI parts these actions need, useful on their own:
- **Not-fitting values on request**: the most frequent values of a column that don't fit its type, computed fresh.
- **Missing-value markers**: a per-column list in Source settings of values to count as missing.
- **Run comparison**: the differences between two runs of the same source, computed by rules from their saved
  observations and shown in a Changes view.

In, shared:
- An `AIProvider` interface in `packages/ai` with three implementations: Anthropic (external), Ollama (local) and a
  fake provider for tests. The interface declares only the actions of this slice.
- Settings → AI: mode, API key (OS credential store), model from an allow-list, Ollama health check, provider disclosure.
- The context preview before every request, in both external and local mode.
- Raw values, opt-in for each request, with limits.
- An `ai_request` record of every request, without the payload.
- The header privacy indicator.
- Helpful / Not helpful and "Something here is wrong" feedback, and the review-stats export.
- Spike 4, run partway through, as a go/no-go gate.

## Assumptions
- ASSUMPTION: the model allow-list is `claude-sonnet-5-5` (default) and `claude-haiku-5-5`. It lives in code and changes
  only with a release (ADR 0013).
- ASSUMPTION: raw values are at most the 10 most frequent values of the target column, each cut at 200 characters
  (ADR 0014). Not-fitting values follow the same limits.
- ASSUMPTION: What to look at first sends at most 100 findings, in the fixed order of `KINDS`. A run with more says
  in the preview how many were left out.
- ASSUMPTION: run comparison reports a change in missing or distinct percentage only when it moves by at least 5
  percentage points, and compares only runs of the same kind (fast with fast, full with full).
- ASSUMPTION: a column holds at most 20 missing-value markers, each at most 200 characters.
- ASSUMPTION: timeouts are 60 s for Anthropic and 180 s for Ollama.
- ASSUMPTION: the spike 4 bar is at least 70% of explanations marked Helpful and at most 5% flagged "Something here is
  wrong", over the explanations that got feedback, for each action built before the gate.
- ASSUMPTION: the Ollama model is chosen by spike 4 from 2–3 candidates of about 8B parameters.
- ASSUMPTION: the built screens meet WCAG 2.2 AA.
- INFERRED: per-column markers can be applied in the profiling SQL, which reads every cell as text
  (`all_varchar = true`), as `CASE WHEN cell IN (...) THEN NULL`. DuckDB's `nullstr` is per file, not per column, so
  it isn't used.

## User Stories
### US-01 — Turn AI on, choose where it runs, and know what that means
### US-02 — See exactly what will be sent before any AI request, and change it
### US-03 — Ask AI to explain a finding in plain language, including why values don't fit
### US-04 — Ask AI what a column probably holds
### US-05 — Trust that AI can't invent evidence, keep my data, or leak what I didn't approve
### US-06 — Say whether an explanation helped, and share the counts without sharing my data
### US-07 — As a developer, prove the AI paths without calling a provider in CI
### US-08 — Know which findings to look at first in a wide file
### US-09 — Find placeholders counted as real values, and count them as missing
### US-10 — See what changed since an earlier run, and what it may mean

## Decisions and Contracts
Decided with the user in chat, 2026-12-04 (grilling session, Q1–Q16, then "add all 4" for the features of revision 2).
This spec replaces the deleted draft `CFX-APP-ai-enablement`.
- **End-user:** an analyst or business user who has profiled an unfamiliar CSV. AI explains and suggests; rules decide
  what is a finding and compute every number.
- **Actions in this slice:** Explain finding (with pattern grouping for `not_fitting`), Explain column, What to look at
  first, Find hidden missing values and Explain changes. *Draft description* moves to the M6 spec, *Suggest
  identifier* and *Suggest contract rule* to M7, and *Suggest relationship* follows candidate relationships (M5).
- **What to look at first and M5:** the AI ranking ships here. M5 keeps rule-based prioritisation and the
  executive summary. When M5 lands, the AI ranking may use its order as context.
- **Not saved:** AI output lives in the panel and is gone when the panel closes or the target changes. Only the
  `ai_request` row is written. ADR 0015 decisions 6–7 (Inferred, supersede) don't apply here, and `trust.py` gains no
  `SUPERSEDE` action in this slice.
- **Missing-value markers are the user's setting, not AI output.** Find hidden missing values only suggests; the user
  applies them in Source settings, where the source's settings are saved as today, and a new profile run is needed
  for the numbers to change. Markers can also be typed without AI. Sensitive-field rules are unaffected (Section 9:
  no AI detection of personal data).
- **Run comparison is rules only.** It reads saved observations of both runs and never reads either file. It covers
  rows read, columns added or removed (by name), changed type, missing and distinct percentage moves at or above the
  threshold, and findings that appeared or disappeared. Explain changes only explains these differences.
- **Trigger:** on request, one target at a time (a finding, a column, a run, or a pair of runs). Nothing runs
  automatically after a profile run.
- **Provider:** Anthropic first, through its official SDK behind the adapter (ADR 0013). Ollama is kept minimal and
  labelled experimental, reached only by the backend at `127.0.0.1:11434`, with structured output through its
  JSON-schema `format`. DrivnX never pulls models itself.
- **Consent** (ADR 0014): AI is a workspace-level opt-in, every request still shows the preview, and raw values need
  approval for each request, which is never remembered. Local mode shows the same preview with only the destination
  line changed.
- **Context categories:** metadata (required), statistics, findings, changes (Explain changes only, required), and raw
  values. Statistics and findings are on by default and can be unticked, except that findings are required for What to
  look at first. Raw values are off by default. ADR 0014's "confirmed definitions" and "dataset purpose" don't exist
  until M6 and aren't offered.
- **Raw values by action:**
  - Explain finding, Explain column: optional. For a `not_fitting` finding they are the most frequent non-fitting
    values; otherwise the most frequent values. Not offered for `duplicate_rows`.
  - Find hidden missing values: required. The preview explains why and Send stays disabled until the box is ticked.
  - What to look at first, Explain changes: not offered. A run spans every column, and an earlier run's file may no
    longer match.
  - Always computed fresh through `packages/profiling/on_request.py` (ADR 0004), at most 10 values, each cut. A possibly
    sensitive column is excluded unless the user ticks it in the preview. Never written to SQLite or logs.
- **What a request records:** provider, model, prompt version, action, target, approved categories, column names
  included, a raw-values flag, a SHA-256 of the exact payload sent, token counts, outcome, timing, and later the
  user's feedback. Never the payload text or the response.
- **API key:** the OS credential store through `local_api/credentials.py` (ADR 0008), as PostgreSQL passwords are.
  Write-only from the browser and shown masked.
- **Output contract** (ADR 0015): one Pydantic schema per action. Every statement, ranked item, pattern or marker
  suggestion cites at least one context item ID, and one citing an unknown ID is dropped while the others are shown
  with a count of how many were dropped. A suggested marker must be one of the values sent, or it is dropped. Each
  answer carries a confidence band (low / medium / high) with a one-line reason, never a number.
- **Failure:** a response invalid as a whole is retried once with the same approved context and no new preview. If the
  retry also fails, the user sees an error and nothing is shown.
- **Prompts:** one file per action in `packages/ai/prompts/`, with `prompt_version` in frontmatter. A lock file of content
  hashes makes any wording change bump the version. Anthropic and Ollama use the same prompt.
- **Prompt injection:** context goes in a separate JSON data block, the model gets no tools, and output can only be
  schema-valid and cited. Nothing AI returns is saved or applied without a user action, so the worst case is a
  misleading answer on screen, which the citations and the "wrong" flag expose.
- **Feedback:** Helpful / Not helpful and "Something here is wrong", stored on the `ai_request` row. Counts only leave
  the machine through the review-stats export, which the user writes on request from Settings.
- **Wording:** "Explanation" in the UI, marked as AI-written. Marker suggestions are "Suggested missing-value markers".
- **Spike 4:** runs after the Anthropic adapter and feedback land, over Explain finding (with patterns) and Explain
  column, with the bar in the Assumptions. It also picks the Ollama model. The later actions are built only on a go.

Binding from earlier:
- ADR 0004: values from source data are computed on request and never saved. This slice extends that to AI context.
  Markers are typed or chosen by the user, saved as part of the source's settings like a delimiter.
- First slice: session, Host and Origin checks on every new route, and GET routes don't change anything.
- CSV profile: finding texts hold no column name, value or number. AI answers are built from the observations a
  finding cites, at request time.

API (`/api/ai`, plus the non-AI routes):
- `GET /api/ai/settings`, `PUT /api/ai/settings`, `PUT /api/ai/key`, `DELETE /api/ai/key`, `GET /api/ai/health`
- `POST /api/ai/preview`: takes an action and a target (finding ID; run ID and column; run ID; or two run IDs), builds
  the context and returns the preview, plus a short-lived preview ID.
- `POST /api/ai/requests`: sends exactly the previewed context, by preview ID, and returns the validated answer.
- `POST /api/ai/requests/{id}/cancel`
- `PUT /api/ai/requests/{id}/feedback`: helpful / not helpful, and the wrong flag.
- `GET /api/ai/review-stats`: the export file.
- Non-AI: the not-fitting values of a column on request (alongside today's values route); `missing_markers` on the
  source settings route; `GET` the comparison of two runs of a source.

## High-Level Design
- `packages/ai` holds the interface, schemas, prompts, context builder, policy, validator and adapters. It depends on
  `domain` and reads through `artifacts` and `profiling`, but never on `apps/local-api`.
- The context builder turns a target and the chosen categories into a context document, giving each item a stable ID
  (`obs:<id>`, `finding:<id>`, `column:<name>`, `value:<n>`, `change:<n>`).
- The policy enforces the Assumptions' limits, the raw-values rule for each action and the sensitive-column rule. It is
  the only AI code that fetches raw values.
- A preview is held in memory on the runtime for at most 10 minutes. Sending by preview ID means the browser can't
  change what is sent after approving it, and nothing has to be stored.
- The validator checks the schema and drops items with unknown citations. The valid answer goes back to the browser
  and is not written anywhere.
- `packages/profiling` gains not-fitting values on request, markers applied in the profiling SQL, and a rule-based
  run comparison over saved observations. None of them involve AI.
- UI:
  - an "Explain" button on each finding row (`Findings.tsx`) and each column row (`ProfileTab.tsx`);
  - "What to look at first" at the top of the findings list;
  - "Find hidden missing values" on each column row;
  - a Changes view, reached from the earlier-runs list, with an "Explain changes" button.
  AI buttons show only when AI is on. Each opens the preview modal, and the answer appears in the right panel with
  citations linked to the evidence already on screen (`evidenceId`). Suggested markers have an "Add to missing-value
  markers" button that opens Source settings with them filled in, unsaved.

## Low-Level Design
- New table `ai_request`: id, created_at, provider, model, prompt_version, action, target (JSON), approved_categories
  (JSON), columns (JSON), raw_values_included, payload_sha256, input_tokens, output_tokens, status (`succeeded` /
  `partially_dropped` / `failed` / `cancelled`), dropped_count, error_kind, feedback (`helpful` / `not_helpful` / null),
  flagged_wrong. No payload or response column.
- Source settings gain `missing_markers`: a JSON object of column name to a list of strings. A profile run records the
  markers it used, so earlier runs stay explained.
- Schemas: each a list of sections of statements `{text, cites: [id]}`, plus `confidence: {band, reason}`:
  - `FindingExplanation`: `means` / `why_it_matters` / `check_next`, plus optional `patterns: [{pattern, cites}]` for
    `not_fitting`
  - `ColumnExplanation`: `probably_holds` / `stands_out` / `check_next`
  - `RunPriorities`: `items: [{finding_id, reason, cites}]`, at most 5
  - `MissingMarkers`: `markers: [{value_id, reason, cites}]`
  - `ChangesExplanation`: `what_changed` / `may_mean` / `check_next`
- The API key gets its own entry in that credential store for each workspace and provider.
- `httpx` serves the Ollama adapter and `keyring` the credential store; both are already dependencies. New
  dependency: `anthropic`, pinned.

## Acceptance Criteria
- AC-01 (US-01): Given a new workspace, then AI mode is off, no AI button is shown, and no request to any provider is possible, including a direct call to `POST /api/ai/preview` or `POST /api/ai/requests`.
- AC-02 (US-01): Given Settings → AI, when the user picks External, enters an API key and picks a model from the allow-list, then the key is stored in the OS credential storg, the screen shows it masked, and no API route ever returns it.
- AC-03 (US-01): Given Settings → AI in External mode, then a short disclosure says what is sent, that Anthropic's commercial API terms apply, and links to their data-use policy. It makes no claim of zero retention or compliance.
- AC-04 (US-01): Given Local mode, when Settings → AI opens, then a health check shows whether Ollama answers at `127.0.0.1:11434` and whether the recommended model is pulled. If not, it shows the `ollama pull` command to run.
- AC-05 (US-01): Given each AI mode, then the header indicator reads "AI off", "Local AI: nothing leaves this device" or "External AI: Anthropic, sends only what you approve", and clicking it opens Settings → AI.
- AC-06 (US-02): Given any AI button, when it is chosen, then a preview opens before anything is sent. It shows the provider and model, the destination line, the context categories with the required ones marked, the target, the raw-values choice, an estimated count of input tokens, a "View exact payload" toggle showing the JSON, and Send and Cancel.
- AC-07 (US-02): Given a preview, when the user unticks a category, then the payload and the estimate update, and the sent request contains nothing from that category.
- AC-08 (US-02): Given a preview, when the user sends, then the payload sent is byte-for-byte the one previewed, its SHA-256 matches the `ai_request` record, and a send with an unknown or expired preview ID is refused.
- AC-09 (US-02): Given the raw-values box left unticked, then the payload holds no value from the source. Given it ticked, then it holds at most 10 values of the target column, each cut at 200 characters, computed fresh.
- AC-10 (US-02): Given a column flagged possibly sensitive, then its values are excluded even with raw values ticked, unless the user ticks that column too. The tick isn't remembered for the next request.
- AC-11 (US-02): Given a full journey through every action with distinctive planted values sent to the fake provider with raw values ticked, then a raw scan of `workspace.db` and its WAL finds none of them, nor any text of an answer, except markers the user saved in Source settings, and logs at their most detailed hold none.
- AC-12 (US-03): Given a finding of each of the six kinds, when the user runs Explain finding and sends, then the right panel shows what it means, why it matters and what to check next, each statement citing the finding or its observations, with a confidence band and its reason. Nothing is added to any artifact, and an `ai_request` is recorded.
- AC-13 (US-03): Given an answer on screen, when the user follows a citation, then the cited observation, finding or change is shown and focused.
- AC-14 (US-04): Given a profiled column, when the user runs Explain column and sends, then the right panel shows what it probably holds, what stands out and what to check next, each statement citing the column's observations or findings, with a confidence band and its reason. Nothing is saved but the `ai_request`.
- AC-15 (US-03, US-04, US-08, US-09, US-10): Given an answer on screen, when the panel closes or another target is chosen, then the answer is gone, and opening it again needs a new preview and Send.
- AC-16 (US-05): Given a response with an item citing an ID that wasn't in the context sent, then that item is dropped, the others are shown, and the UI says how many were dropped.
- AC-17 (US-05): Given a response that fails schema validation as a whole, then it is retried once without a new preview. If it fails again, the user sees an error, nothing is shown, and `ai_request.status` is `failed`.
- AC-18 (US-05): Given a request in progress, when the user cancels it, or it passes 60 s (Anthropic) or 180 s (Ollama), then it stops, nothing from it is shown, and the status says why.
- AC-19 (US-05): Given an authentication, rate-limit or network error from the provider, then the user sees a plain message naming the cause and what to do, and the API key never appears in it or in logs.
- AC-20 (US-05): Given a column whose name is written as an instruction to the model, when the fake provider follows it, then the output still fails validation unless it is schema-valid and cited, and nothing is written but the `ai_request`.
- AC-21 (US-05): Given every AI request, then an `ai_request` row records its provider, model, prompt version, action, target, categories, columns, raw-values flag, payload hash, tokens and status, and holds no payload or response text.
- AC-22 (US-05): Given a prompt file whose text changed, when the tests run without bumping its `prompt_version`, then they fail.
- AC-23 (US-05): Given the workspace database, logs and exports after a full journey, then a scan finds no API key.
- AC-24 (US-06): Given an answer on screen, when the user marks it Helpful or Not helpful, or flags "Something here is wrong", then the choice is saved on its `ai_request` row and can be changed while the answer is shown.
- AC-25 (US-06): Given Settings, when the user chooses Export review stats, then a JSON file is written with counts by action, provider/model and prompt version of answers requested, succeeded, failed, marked Helpful, Not helpful and flagged wrong, plus markers added from a suggestion, and the DrivnX version, and no column names or content.
- AC-26 (US-01): Given AI switched from on to off, then AI buttons disappear, any answer on screen closes, and AI routes refuse requests. Missing-value markers, not-fitting values and the Changes view keep working.
- AC-27 (US-07): Given CI, then every AI test runs against the fake provider with recorded fixtures, and nothing contacts a provider. A `pytest -m live` smoke test for each real provider exists and is skipped by default.
- AC-28 (US-07): Given the installed wheel, then the journey of enabling AI, profiling a CSV, previewing, sending Explain finding to the fake provider, seeing the cited explanation and marking it Helpful passes in Playwright from one origin, with an automated accessibility check on the preview, settings and answer panel.
- AC-29 (US-07): Given the threat register, the direction doc and ADRs 0013–0015, then they cite this spec, ADRs 0014 and 0015 note which of their decisions wait for saved AI output (M6), the direction doc notes that the AI ranking ships in M8 while rule-based prioritisation stays in M5, and the three ADRs are accepted.
- AC-30 (US-03): Given a column with values that don't fit its type, when the user asks for its values, then the 10 most frequent non-fitting values are shown with their counts, computed fresh and not saved, with AI on or off.
- AC-31 (US-03): Given a `not_fitting` finding with raw values ticked, when the user runs Explain finding and sends, then the answer also lists patterns the non-fitting values follow, each citing the values it covers. With raw values unticked, no patterns are asked for or shown.
- AC-32 (US-08): Given a profile run with findings, when the user runs What to look at first and sends, then the right panel shows at most 5 findings in ranked order, each with a one-line reason citing it, and following one shows that finding. Findings are required in the preview and raw values aren't offered.
- AC-33 (US-08): Given a run with more than 100 findings, then the preview says how many were left out, and the payload holds the first 100 in the fixed order of kinds.
- AC-34 (US-09): Given Source settings, when the user types missing-value markers for a column and saves, then the next profile run counts those exact values as missing in that column only, the run records the markers it used, and earlier runs keep their numbers. This works with AI off.
- AC-35 (US-09): Given a column, when the user runs Find hidden missing values, then the preview requires raw values and Send stays disabled until they are ticked. After sending, the panel lists suggested markers, each with a reason, and every suggestion is one of the values sent, or it is dropped.
- AC-36 (US-09): Given suggested markers, when the user chooses "Add to missing-value markers", then Source settings opens with them filled in for that column and unsaved. Nothing changes until the user saves, and no profile runs by itself.
- AC-37 (US-10): Given two runs of the same kind of the same source, when the user opens Changes, then it lists rows read, columns added and removed, changed types, missing and distinct percentage moves of at least 5 points, and findings that appeared or disappeared, computed from saved observations without reading the file, with AI on or off. Runs of different kinds can't be compared, and the screen says why.
- AC-38 (US-10): Given a Changes view with at least one difference, when the user runs Explain changes and sends, then the panel shows what changed, what it may mean and what to check next, each statement citing changes. Raw values aren't offered.

## Non-functional
- **Security:** no value from a source and no AI response is saved, except markers the user saves in Source settings. No
  secret is in SQLite, logs, exports or responses. AI routes keep the session, Host and Origin checks. The Ollama
  endpoint is never reachable from the browser.
- **Performance (ASSUMPTION):** the preview opens within 1 s, including What to look at first on a run with 100
  findings. The Changes view opens within 1 s. Provider latency isn't a target, but the UI shows progress and allows
  cancelling.
- **Accessibility (ASSUMPTION):** WCAG 2.2 AA. The preview modal traps focus and works by keyboard, the answer panel
  is announced when it fills, and confidence bands don't rely on colour alone.
- **Cost:** the preview shows the estimated input tokens. DrivnX shows no prices.

## Verification
- Each criterion is covered by a test naming its ID, such as `DRIVN-74/AC-01`, except that AC-29 is checked
  by reading the documents.
- pytest for `packages/ai`, `packages/profiling`, storage and the API; Vitest for the preview, settings, answer panel,
  Source settings and Changes view; Playwright for AC-28.
- Spike 4 is recorded in `docs/product-research/` with its datasets, reviewers, counts and the go/no-go call.
- Live provider calls and Windows keyring behaviour are reported as NOT RUN until they can run.

## Dependencies
- `DRIVN-9` (was `CFX-APP-csv-profile`; M3, done) for runs, observations, findings, sensitive flags, values on request, Source settings
  and earlier runs.
- Proposed ADRs 0013, 0014 and 0015, accepted before ticket 2.
- New dependency: `anthropic`, pinned. `httpx` and `keyring` are already present.
- ADR 0008 (M4) for the OS credential store.

## Planned tickets (after approval)
1. AI interface, schemas, fake provider and fixtures
2. Keyring and Settings → AI (mode, key, model allow-list, disclosure, header indicator)
3. Context builder, policy (including raw values) and the preview modal
4. Explain finding, end to end on the fake provider, in the right panel
5. Explain column
6. Not-fitting values on request (non-AI), and patterns in Explain finding
7. Anthropic adapter and live smoke test
8. Helpful / wrong feedback and the review-stats export
9. *Spike 4 gate*: the 70% / 5% bar over tickets 4–6, and choosing the Ollama model
10. What to look at first
11. Missing-value markers in Source settings and the profiler (non-AI)
12. Find hidden missing values
13. Run comparison and the Changes view (non-AI)
14. Explain changes
15. Ollama adapter and health check
16. Full-journey E2E, security checks (no key, values or responses in the DB, WAL or logs) and the document updates
    in AC-29

Tickets 11 and 13 don't depend on the AI tickets and can be built in parallel with them.

## Out of Scope
Later: *Draft description* and the review inbox (M6 spec), *Suggest identifier* and *Suggest contract rule* (M7 spec),
rule-based prioritisation and the executive summary (M5), *Suggest relationship* (after candidate relationships),
saving AI answers, applying markers without the user saving them, comparing runs of different sources or kinds, a
conversational assistant, a second external provider, data-residency or zero-retention options.
Not planned for Phase 1: AI running automatically after profiling, AI detection of personal data, autonomous AI
actions, AI changing any trust state, generating cleaning code or SQL, embeddings or a vector store, and orchestration
frameworks (Section 4).

## Open Questions
None blocks approval.
- **Ollama model name.** Spike 4 picks it.
- **Exact allow-list model IDs** are confirmed against Anthropic's model list when ticket 7 starts.
- **Sources other than CSV.** Parquet, XLSX (`DRIVN-60`) and PostgreSQL tables (`DRIVN-45`) are now profiled too, with
  the same observations and findings. The AI actions read those, so they should work for any profiled source; whether
  not-fitting values and missing-value markers apply to each source type is settled in tickets 6 and 11.
- **Where Settings → AI lives** in the shell (a section of an existing settings view, or its own) is settled in ticket 2.
- **Markers and an earlier run's file:** if the source's file has changed since a run, its Changes view still compares
  saved observations; whether to warn that the file changed is settled in ticket 13.

## Conflicts with Current System
- **First slice AC-34:** the indicator reads "Processing: Local · External AI: Off". AC-05 here replaces its wording.
- **Direction doc Section 10:** M8 is now AI on the Profile screen and doesn't wait for M6 or M7, and the AI ranking
  (What to look at first) ships in M8 while M5 keeps rule-based prioritisation. Section 10 needs a dated note.
- **Direction doc Section 11:** "External AI provider and local model" and "AI consent granularity" are answered by
  ADRs 0013–0014. Section 11 needs a dated note.
- **ADR 0014** lists "confirmed definitions" and "dataset purpose" categories and *Draft all undocumented*; **ADR 0015**
  decisions 6–7 assume saved suggestions. Both get a dated note that those parts apply from M6.
- **CSV profile:** Source settings and the profiler gain per-column missing-value markers, and a run records the
  markers it used. Earlier runs are unaffected.
- **Credential store:** ADR 0008 brought it in for PostgreSQL passwords (M4). This slice stores the AI API key there
  too, so no new store or dependency is needed.

## Revision History
- Revision 1: Initial draft from the user's decisions in chat, 2026-12-04; not approved. Replaces the deleted draft
  `CFX-APP-ai-enablement` (revision 1, 2026-11-17).
- Revision 2: Adds What to look at first, Find hidden missing values (with per-column missing-value markers), patterns
  for non-fitting values (with not-fitting values on request), and Explain changes (with rule-based run comparison), by
  the user's decision in chat, 2026-12-04; not approved.
  Updated the same day after rebasing on main: ADRs renumbered 0013–0015 (0005–0012 were taken), the API key
  reuses ADR 0008's credential store, and related features use their Plane keys.
