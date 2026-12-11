# 0014 — AI provider and models: one OpenAI-compatible layer, recommended presets, local AI first-class

- **Status:** Accepted 2026-12-11 by the team (proposed 2026-11-17, revised 2026-12-05 and 2026-12-11, decision 3 after
  spike 4a)
- **Date:** 2026-12-11
- **Source:** The user's decisions in chat on 2026-11-17 and 2026-12-04, and the team's feedback in Pumble #meetings on
  2026-12-05, accepted by the user; spec `DRIVN-74` revision 3; direction doc Sections 1, 4, 6 and 11 ("External AI
  provider and local model: to be selected before M8"); Review Notes #9; spike 4a's report
  (`docs/product-research/spike-4a.md`, DRIVN-75), and the user's decision in chat on 2026-12-11 to revise decision 3
  rather than lower the bar for local models

## Context

Section 6 asks for an external provider as the quality path and a local model as the privacy and offline option, both
behind a provider-neutral adapter. Section 4 rules out orchestration frameworks, so the adapter must stay small.

Phase 1 is a free, open-source release, and its users are individual analysts trying DrivnX with no friction. They
bring their own key or run a model locally. A single paid provider with a high-end default model is a wall for anyone
without credits, and costly for the team's own testing. Explaining a profile's findings and statistics doesn't need a
top model.

Almost every hosted provider, the OpenRouter gateway, and local servers such as Ollama and llama-server accept the
OpenAI chat-completions API. The team's Phase 1 release plan favours permissively licensed local models (Phi-4-mini
under MIT, Qwen3 under Apache-2.0).

## Decision

**1. One OpenAI-compatible adapter serves every endpoint.** `packages/ai` calls `POST {base}/chat/completions` and
`GET {base}/models` through `httpx`, which the tests already use and which moves from the dev group to the runtime
dependencies. No provider SDK is added. A fake provider serves tests.

**2. Two modes, with rules on where requests may go.** External mode accepts only an `https` base URL. Local mode
accepts only a loopback host (`127.0.0.1`, `::1` or `localhost`), so "nothing leaves this device" stays true. The
backend alone calls the endpoint.

**3. Recommended presets, and custom entries allowed.** A short list in code names the endpoint and model of each
model that met spike 4a's bar, and no other: a test holds the list to the spike's report. Hosted and local models meet
the same bar. The user may instead enter any endpoint and model, which DrivnX labels "Not evaluated by DrivnX" in
Settings and in every preview. Changing the presets needs a release.

*Revised 2026-12-11.* This decision first promised at least one hosted and one local preset. Spike 4a found one
hosted model that meets the bar (Gemini 3.5 Flash-Lite) and no local one: Phi-4-mini, Qwen3 4B and Gemma 4 E4B each
had 9% or more of their answers flagged for unsupported claims, against a bar of 5%. So M8 ships one hosted preset
and no local preset. A local model becomes a preset once it meets the bar in a later run of the spike.

**4. Local AI is first-class.** Phi-4-mini and Qwen3 are spike 4a candidates from the start, served by Ollama (the
default local endpoint) or llama-server. DrivnX doesn't download models or bundle a model server in M8. Shipping
llama-server and weights in packaged builds is a separate release decision. Until a local model meets the bar, Local
mode works with any model the user enters, labelled "Not evaluated by DrivnX" like every custom entry.

**5. Spike 4a picks models and prompts before the app is built.** A standalone script runs the real context builder,
schemas and prompts on fixed profiles against each candidate and measures schema validity, citation validity and
unsupported claims (spec `DRIVN-74`, AC-01).

**6. Structured output, with a fallback.** Each request asks for `response_format` of type `json_schema`. An endpoint
that refuses it is asked again with type `json_object` and the schema in the prompt. Every answer goes through the
same validator (ADR 0016), and every endpoint gets the same prompt.

## Alternatives considered

| Option | Why not |
|---|---|
| Anthropic only, through its SDK, with a fixed allow-list (this ADR's first version) | No free tier, so users without credits hit a wall; a high-end default is costly for explaining statistics; the SDK adds a dependency the OpenAI-compatible layer doesn't need. |
| One adapter per provider (Anthropic, OpenAI, Gemini, Ollama) | Multiplies code, fixtures and support. The OpenAI-compatible API already reaches all of them. |
| A local preset below the bar, as the first version of decision 3 promised | It would recommend a model the spike found making unsupported claims in 9% to 29% of its answers, with nothing on screen to say so. A custom entry's label says it plainly. |
| A lower bar for local models | Two bars would make "recommended" mean different things by mode, and the users who chose Local for privacy would get the weaker answers without being told. |
| A fixed allow-list with no custom entries | Users couldn't use a cheaper or newer model, or their own local server. The "Not evaluated" label keeps the risk visible instead. |
| Ollama as an experimental add-on at the end | Free local AI is the easiest path for evaluators, so it must be part of the core flow and tested first. |
| Bundling llama-server and a model in M8 | Gigabytes per platform, and a packaging and licensing decision for the release, not for explaining findings. |
| An orchestration framework (LangChain-style) | Ruled out in Section 4. Two actions need only a prompt, a schema and one call. |

## Consequences

- One runtime dependency added: `httpx` (BSD-3-Clause), until now a dev dependency, serves the adapter. `keyring`
  serves the credential store (ADR 0008).
- Quality depends on the model the user picks. Presets carry the spike's evidence; custom entries carry a label.
- Local AI has no preset in M8: a Local-mode user always sees "Not evaluated by DrivnX". Local mode, its loopback rule
  and its header indicator are unchanged.
- The disclosure can't name one provider's terms. It names the endpoint's host and links the policy of a preset
  (ADR 0015).
- Endpoints differ in structured-output support and token reporting, so `ai_request` token counts may be empty.
- **Revisit when:** spike 4b shows a preset falls short, a local model meets spike 4a's bar (the larger candidates,
  such as `gpt-oss:20b`, haven't been run yet), a provider drops OpenAI compatibility, or the release plan decides to
  bundle a local model server.
