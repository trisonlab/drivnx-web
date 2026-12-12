# Implementing a ticket: the flow and its gates

Use it top to bottom. The **first gate that is not met** is where the user is; its skill is the next step.

| # | Stage | Gate (evidence it is met) | If not met → skill |
|---|---|---|---|
| 0 | Blockers | No merge/rebase in progress, build green on the base branch, `ai-skills knowledge check` clean | `resolving-merge-conflicts` / `debugging` / the project's to-spec skill |
| 1 | Pick | One ticket chosen, `state: ready`, blockers done, its `feature_revision` equals the feature's current revision | `ai-skills next` to pick; a stale ticket → the project's to-ticket skill |
| 2 | Orient | Ticket, feature item and the code it touches have been read (`ai-skills context "<ticket title>"`, `ai-skills knowledge graph <ticket-id>`) | `knowledge-first` |
| 3 | Clear | Every criterion in the ticket is testable and agreed; no open question blocks it | the project's to-spec skill (never guess a rule) |
| 4 | Branch | The current branch or worktree is this ticket's own, with its ID in the name; another ticket's branch does not meet this gate, so recommend the skill rather than offering it as an aside (skip only when the user has said not to use branches) | `work-branch` / `worktrees` |
| 5 | Plan | For more than one file or one seam: a short plan of steps, files and checks, agreed. Always a **Done when** list: each criterion with the command that will prove it, written before building | `planning` (`simplicity-guard` if it grows) |
| 6 | Build | Each criterion: a failing test that names its ID (`<feature>/AC-01`), then the code, then green | `tdd` (`implementation` for non-testable glue; `debugging` when a failure is not understood) |
| 7 | Verify | Whole suite and project checks run in this session; a table of every criterion with evidence; verdict VERIFIED, recorded with its patch (`ai-skills fingerprint`) | `verification` |
| 8 | Review | Diff reviewed against the ticket and criteria by someone who did not write it (the `reviewer` agent or a fresh subagent), at the same patch as gate 7; findings fixed or accepted. Any edit after the verdicts reopens gates 7 and 8; a clean rebase does not (`ai-skills fingerprint --check <patch>`) | `code-review` (`security` for auth, input or secrets) |
| 9 | Ship | Only when the user asks: commit(s), PR text, ticket `state: done` | `delivery` / `finish-branch` |
| 10 | Learn | Knowledge current (`knowledge discover`, decisions/terms recorded); rework explained | `knowledge-update`, `retrospective` |

## Steps the gates don't name

The table names about half the installed skills. The others belong at a gate when the ticket calls for them; add
them as the "then" or "also" step, and only when they are installed.

| When | Add | At gate |
|---|---|---|
| Before any new code | `search-first` (with `planning`) | 5 Plan |
| The ticket adds or changes an HTTP, GraphQL or gRPC endpoint | `api` | 5 Plan |
| A UI ticket adds or changes a screen | `frontend-design` (plan); `accessibility`, `frontend-testing` (after build) | 5, 6 |
| A criterion is vague but not contradictory | `acceptance-criteria` (a contradiction is a spec change instead) | 3 Clear |
| A library, standard or vendor behaviour is unknown | `research` | where it comes up |
| A criterion or its evidence has a time, size or memory limit ("under 2 s on 1,000 rows") | `performance`, after the build and before `verification` | 6-7 |
| The change adds a component, endpoint, table or dependency | `architecture-diff` (with change diagrams when the PR spans several layers) | 8 Review |
| A first session on an unfamiliar codebase, or a PRD with no code yet | `floorplan` (map, or blueprint from the PRD) | 1 Orient |
| A merge added or removed a module, service, route or screen and the project has a `floorplan/` map | `floorplan` (refresh) | 9 Ship |
| The ticket asks for a diagram (system, flow, schema, PR) | `architecture` (references/diagrams.md) | where it comes up |
| The deliverable is a .docx, .pdf, .pptx or .xlsx file (report, proposal, deck, estimate) | `docx` / `pdf` / `pptx` / `xlsx`, with `documentation` for the content | where it comes up |
| The review finds duplication or a module doing two jobs | `refactoring`, then `verification` again | 8 Review |
| Run commands, setup or user-facing behaviour changed | `documentation`, before `delivery` | 9 Ship |
| A CI check fails after the PR opens | `ci-cd` (with `debugging`) | 9 Ship |

**Convention skills go alongside, not instead.** While building or reviewing, also load the stack skill for each
kind of file the change touches (`python` for `.py`, `react` for components, `postgres` / `database-engineer` for
migrations and SQL, `docker` for Compose and Dockerfiles, `ci-cd` for workflows, `security` for input,
credentials, file paths, SQL text or sessions). Name them on the **Next** line: "`$tdd` (with `$python`, `$postgres`)".

## Good habits in one chat

- **Start with a precise prompt.** For example: "Implement DU-FE-marketplace-launch-T03. Read the ticket item and
  its feature first; don't commit." Name the ticket ID, not just a description.
- **Start each step with the skill name** (`$tdd`, `$verification`). The agent then loads the right procedure
  instead of improvising.
- **One ticket per chat.** When the chat gets long or switches topic, end with `handoff` and start a fresh chat
  with that summary.
- **Gates beat speed:** criteria before code, a failing test before a fix, verification before "done", review
  before commit.
- **Evidence in the chat.** Ask for the command output behind every "passes". "NOT RUN" is an honest answer;
  "should work" is not.
- **Changing a requirement is a spec change, not a code change.** If the ticket is wrong, go back to the to-spec
  skill (new revision); then re-cut the tickets.
- **Name the IDs.** Tests and code that mention `<feature>/AC-xx` make coverage visible in `ai-skills next`, the
  knowledge graph and the read-only view.
- **Ask `$next-step` between steps.** It checks the gates above against the project state and the chat.
