# PR body

The default body for every pull request. A project's own PR template (`.github/pull_request_template.md` or a
rule in its instruction file) wins; fill this content into its headings. Aim for a reviewer reading it in
about a minute; link long logs instead of pasting them.

```markdown
## Summary
<1-2 lines: what this does and why, with the ticket link>

## Changes
| Change | Where | Why |
|---|---|---|
| <one row per logical change> | <files, skill or component> | <the problem it solves> |

## Checked
- <command>: <totals with numbers, e.g. 209 tests, 205 passed, 4 skipped, 0 failed>
- <every failed or skipped test by name, why, and whether that is on purpose>
- <checks not run: NOT RUN, and why>

## Needs your call
- <decisions the reviewer must make; merge danger (two-way or one-way door) and blast radius when risky>
- <"Nothing" when there is nothing>
```

- No "Undo" or rollback section unless the change is a one-way door; then say how to recover in Needs your call.
- Before/after evidence (failing then passing test, old then new output or screenshot) goes in Checked.
- The smallest picture of the change (a call tree, file tree or small diff of its shape) may go under Changes
  when the table alone does not make it clear.

## Plain-text variant

When the body is shown as raw text (a chat under **Integrations** that posts PR descriptions unrendered), keep
the same four parts as plain label lines with `- ` bullets: no headings, tables, backticks or `[text](url)`
links. Each Changes bullet reads "change (where): why".

```text
Summary: <1-2 lines>

Changes:
- <change> (<where>): <why>

Checked:
- <command>: <totals>; <each failed or skipped test, why, on purpose or not>

Needs your call:
- <decision, or "nothing">
```
