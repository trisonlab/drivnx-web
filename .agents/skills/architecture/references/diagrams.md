# Diagrams that hold up

Adapted from Archify (tt-a1i/archify, Apache-2.0; see `licenses/archify.LICENSE` and `licenses/archify.NOTICE`).
Tool-agnostic: the rules apply to Mermaid in a markdown file as much as to a rendered page. When the
project has Archify or Floorplan installed, use them for the rendering; these rules still decide what is drawn.

## 1. Pick the diagram type from the question

| Question | Type | Mermaid |
|---|---|---|
| What is it made of: components, services, stores, trust/cloud boundaries | architecture | `flowchart` with `subgraph` boundaries |
| What happens step by step: process, approval gates, runbook, CI/CD | workflow | `flowchart` |
| Who calls whom, in what order, and what comes back | sequence | `sequenceDiagram` |
| Where data goes: pipelines, ETL, lineage, consumers | dataflow | `flowchart LR` |
| Where something stands: states, transitions, retries, terminal states | lifecycle | `stateDiagram-v2` |
| Tables, columns, keys, cardinality | erd | `erDiagram` |
| Types, members, inheritance / composition / dependency | class | `classDiagram` |
| Single-parent containment: module tree, capability breakdown | tree | `flowchart TD` or `mindmap` |
| When things happened: incident review, release history | timeline | `timeline` |
| Where the time went in one request or run | waterfall | `gantt` |

One diagram answers one question. If the request mixes two (structure *and* call order), draw two.
Reading a Mermaid diagram someone supplied: keep its topology and meaning, re-pick the type from the
question, and do not copy its styling.

## 2. Composition

- Default to an overview led by the main user journey; narrow to a mechanism or deployment view only when asked.
- Group cooperating roles into a named subsystem unless grouping hides control ownership, a trust or
  persistence boundary, or lifecycle behaviour.
- Boundaries state real isolation, ownership, runtime or persistence facts, never decoration.
- Relationship labels carry meaning: action, protocol, direction, sync/async. Omit one only when both
  endpoints already imply it.
- Show approval, authorization and state gates on the node or edge they govern; a note beside an
  unconditional arrow does not make it conditional.
- No node or edge count is a target. Show the main path and the branches that change behaviour.
- Examples teach shape, not facts: fresh IDs, wording and layout every time.

## 3. Diagrams of a real codebase need evidence

1. **Freeze identity.** Record `git rev-parse HEAD`, the origin URL with any credentials stripped, and
   `git status --short`. Evidence cites committed bytes at that revision; name dirty paths in your reply
   instead of presenting uncommitted code as `HEAD`.
2. **Map the slice.** Start from entry points, manifests, registrations and deploy config; follow imports
   and call sites until the requested responsibility reaches its real input, output or side effect. Read a
   small connected slice, not the whole repository looking for a convenient label.
3. **Trace ownership.** Draw an edge from the actor that performs the operation at the call site. Keep the
   controller that requests an operation, the runtime that executes it and the store that receives the bytes
   separate when the question depends on it. A file or database edge needs code that actually reads or
   writes; "maintains tasks" in a docstring is not evidence of I/O. A configured provider, an injected
   adapter, a local stub and a durable service are different claims: label the one the code supports.
4. **Keep `path:line` evidence** for every component and meaningful relationship (a comment, a legend row
   or a table under the diagram). An edge you cannot cite is either removed or marked as an assumption.
   Prefer `ai-skills knowledge graph <component>` evidence where it exists.

## 4. Diagrams of a change (PR, branch, diff)

- Read the real change: three-dot diff against the actual target (`git diff --find-renames base...head`).
- Draw only the layers the change touches, in the order it propagates: storage shape (erd) → boundaries
  and state (architecture, lifecycle, workflow) → interaction and payloads (sequence, dataflow).
- Each view is the union of before and after with one hop of unchanged context, each element marked
  added / removed / modified (Mermaid: `classDef added`, `classDef removed`, `classDef modified`).
- Diagrams show what changed and with what neighbours; they never grade the change. Do not pad a set
  with a view whose only content is unchanged.

## 5. ERD rules

Show every physical column with its type; mark each key role a column carries (a junction column is
PK *and* FK, and every FK names what it references). Group tables into functional domains and keep each
domain in one contiguous block. Over roughly 8 tables or 50 columns, split by domain rather than shrinking.

## 6. Check before delivering, with a repair limit

- Render or parse it (Mermaid: render it, or run `mmdc`/the project's docs build). A diagram that does not
  render is not delivered.
- Re-check against the question: every requested responsibility, direction, protocol and behaviour-changing
  condition is present; nothing is drawn that the evidence does not support.
- A failed check is never success. Repair the connected neighbourhood of the failure, not the whole diagram,
  and stop after two focused repair rounds: report what still fails instead of looping.
