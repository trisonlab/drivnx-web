---
name: delivery
description: Ships a verified change - focused commits with clear messages, a pull request description, release notes and changelog entries, version bumps, and a deploy and rollback checklist - without pushing, merging or deploying unless explicitly asked. Use when a change is done and needs to be committed, turned into a pull request, released or deployed.
license: MIT
---

# Delivery

## Purpose
Turn finished, verified work into something reviewable and releasable, and make it safe to undo.

## When to use
- "Commit this", "open a PR", "write the PR description", "prepare a release", "write release notes", "deploy this".

## When NOT to use
- The work is not verified yet: run `verification` first. Delivery never skips it.
- Handing a whole project over to a client: use `handoff` (freelance).
- Reviewing someone else's change: use `code-review`.

## Procedure
1. **Confirm it is verified**: fresh test/lint/build results from `verification`. If missing or failing, stop and say so.
2. **Check the branch**: when the change belongs to a ticket, the current branch must be that ticket's own (its name contains the ticket ID). If it is not, stop and ask the user before committing, and offer `work-branch`. That earlier tickets went on this branch is not a reason to add another.
3. **Shape the commits**: one logical change per commit; no unrelated files, debug code, secrets or generated junk (check `git status` and the diff). Message: imperative subject under ~70 characters, body saying what changed and why.
4. **Pull request description** in the default format, [references/pr-body.md](references/pr-body.md), unless the project has its own template: **Summary** (1-2 lines, ticket link), **Changes** (a `Change | Where | Why` table), **Checked** (commands with totals, every failed or skipped test named with why and whether on purpose, NOT RUN checks), **Needs your call** (decisions, the merge danger: a two-way door that is cheap to roll back or a one-way door, and the blast radius). Show evidence as before/after (failing then passing test, old then new screenshot or output); add the smallest picture of the change (a call tree, file tree or small diff of its shape) when the table is not enough. Write it, and commit messages, to [references/writing.md](references/writing.md). If the instruction file lists a chat under **Integrations** that shows PR descriptions as plain text, write it in that format. A ticket branched from another ticket's unmerged branch opens its PR against that branch and says it is stacked on that PR (retarget it to the base once the other merges); don't stack on a branch that is itself stacked.
5. **Release** (when releasing): bump the version by the project's scheme (semver: breaking = major, feature = minor, fix = patch), add a changelog entry in the project's existing format, write release notes for the audience (users vs developers).
6. **Deploy checklist** (when deploying): pre-checks (CI green on this commit, migrations reviewed, config/secrets present in the target environment), the deploy steps the project documents, post-deploy smoke checks, and a **rollback plan** including what happens to data and migrations.
7. **Update the tracker** when the instruction file lists one under **Integrations**: move the ticket's item to the state that matches the ticket file and add the PR link, as those rules say. If its MCP server is not connected, report the update as NOT RUN instead of skipping it silently.
8. **Act only as asked**: prepare commits and texts by default. Push, merge, tag, publish or deploy only on an explicit request, and never force-push shared branches.

## Output
Commit list (subject + files), PR description, and when relevant release notes and a deploy/rollback checklist.

## Failure modes
- Delivering unverified work, or describing tests that were not run.
- One huge commit mixing refactors, features and formatting.
- Committing a ticket on another ticket's branch, so one branch collects several tickets.
- PR descriptions that restate the diff instead of explaining why and how it was tested.
- A PR body with failed or skipped checks left unexplained, or long logs pasted instead of linked.
- Deploying with no rollback plan, or irreversible migrations shipped with the code that needs them.
- Pushing or deploying without being asked.
- A tracker left behind the repo (ticket done, item still open), or a tracker update skipped without saying so.
