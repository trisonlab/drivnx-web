# 0013 — AI provider and models: Anthropic first, a fixed allow-list, Ollama as experimental local AI

- **Status:** Proposed 2026-11-17
- **Date:** 2026-11-17
- **Source:** The user's decisions in chat on 2026-11-17, recorded in spec `CFX-APP-ai-enablement` (deleted); now applied by spec `CFX-APP-ai-profiling`; direction doc
  Sections 1, 4, 6 and 11 ("External AI provider and local model: to be selected before M8"); Review Notes #9

## Context

Section 6 asks for one approved external provider as the quality path and local Ollama as the privacy and offline
option, both behind a provider-neutral adapter. Section 11 leaves both choices open until before M8, and spike 4 can't run
without them. Section 4 rules out orchestration frameworks, so the adapter must stay small.

## Decision

**1. Anthropic is the one external provider in Phase 1,** called through its official Python SDK inside
`packages/ai`. Nothing outside the adapter imports the SDK.

**2. Models come from a fixed allow-list in code:** `claude-sonnet-5-5` (default) and `claude-haiku-5-5`. The user picks
one in Settings → AI. Free-text model IDs aren't accepted. Changing the list needs a release.

**3. Ollama is the local option, labelled experimental.** The backend alone calls it, at `127.0.0.1:11434`, because
Ollama's API has no authentication (Section 6). DrivnX recommends exactly one model, chosen by spike 4 from 2–3
candidates of about 8B parameters, and it never pulls models itself.

**4. One interface, three implementations.** `AIProvider` declares the Section 12 methods. `AnthropicProvider`,
`OllamaProvider` and a `FakeProvider` for tests implement the actions built so far. `NoAIProvider` isn't needed:
AI off means the routes refuse.

**5. The same prompts and output schemas serve both providers.** Anthropic is asked for structured output against the
schema, and Ollama through its JSON-schema `format`. Both go through the same validator (ADR 0015).

## Alternatives considered

| Option | Why not |
|---|---|
| OpenAI first | Either would meet Section 6. The team chose Anthropic, and the adapter keeps OpenAI open as a later second provider. |
| Several external providers in Phase 1 | Doubles the fixtures, disclosures and support for no validated need. Section 6 says "one approved provider". |
| User-entered model IDs | Untested models would reach users, and the preview would show a model nobody evaluated. |
| An orchestration framework (LangChain-style) | Ruled out in Section 4. Three actions need only a prompt, a schema and one call. |
| Shipping Ollama later | Section 6 keeps a privacy/offline path in Phase 1. The interface makes a minimal adapter cheap. |

## Consequences

- Spike 4 can run once tickets 1–5 of the spec land, against real Anthropic output.
- The disclosure in Settings names Anthropic and links its data-use policy. No zero-retention or compliance claims
  (Section 7).
- Local-mode quality is whatever the recommended model gives, and the UI says so.
- **Revisit when:** users ask for another provider or data residency, a newer model clearly beats the allow-list, or
  spike 4 shows Haiku is good enough to be the default.
