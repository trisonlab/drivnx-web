---
name: code-review
description: Reviews a code change (diff, patch, branch or pull request) against its requirement, finding correctness bugs, security problems, missing tests and maintainability issues, each backed by file and line evidence and a concrete failure scenario, ranked by severity with a verdict. Also handles review feedback received on your own change - verifying each comment before acting on it. Use when asked to review code, a PR, a patch or someone else's change, before merging, or when addressing reviewer comments.
license: MIT
---

# Code review

## Purpose
Find what is wrong with a change before it ships, with evidence, without rewriting it. And when the review is of your change, act on what is right in it and push back on what is not.

## When to use
- "Review this PR / diff / patch / branch", "is this ready to merge?", reviewing an agent's or colleague's change.
- Review comments arrived on your change ("address the review", "fix comments 1-6"): see *Receiving review*.

## When NOT to use
- Checking your own finished work against acceptance criteria: use `verification`.
- A deep security audit: use `security` (code review applies it to the diff only).
- Fixing the problems you find: report them; change code only if asked, then use `implementation`.

## Procedure
1. **Pin the change and its goal**: the base it is compared with and the requirement, ticket or acceptance criteria. The change is `git diff --merge-base <base>` (from the merge-base to the working tree, so uncommitted work is included) plus untracked files (`git ls-files --others --exclude-standard`); for a pushed PR or branch you have not checked out, `git diff <base>...<branch>`. Confirm the ref resolves and the diff is not empty. If no requirement exists, say the review can only cover generic quality.
2. **Read the whole change**, then the code it relies on (callers, data model, config). Never review a diff line in isolation. With project knowledge, `ai-skills knowledge graph <changed file or component>` lists its dependents and the `WHY:` notes on it, and `ai-skills knowledge graph --hubs` shows whether the change touches a most-connected node; if it does, check its dependents and their tests before judging. **Blast radius**: listing callers is not the job; find what the change breaks where search stops (a JSON shape an API returns, a database column, a wire format, a feature flag, another language reading the same data, the pinned library's own source). Name the one fact the change is safe because of, and say how far you proved it: stated < `path:line` read < failure walked through and unreachable < run (a script or test calling the real code) < reproduced in the app. Prove the fact the verdict rests on by running it, or mark it unproven.
3. **Spec axis**: each acceptance criterion met / not met / not verifiable, with `path:line`; behaviour the requirement never asked for (scope creep); things that look implemented but are wrong.
4. **Run what covers the change**: the project's tests, type checks and linters. Report the real output. A change with no test for new behaviour is a finding.
5. **Look for, in this order**:
   - correctness: edge cases, error paths, null/empty input, concurrency, off-by-one, money/rounding, time zones, errors swallowed or silently defaulted;
   - data: migrations, backwards compatibility, data loss;
   - moved or merged code: every check the old version had (validation, error handling, authorization) is still there;
   - security: input validation, authorization, secrets, injection (apply `security`);
   - tests: missing cases, tests that cannot fail;
   - **comments**: narrating comments and commented-out code are findings; a surprise explained in a comment should be made obvious in the code; a constraint ("do not remove") should be a test or type; a decision belongs in `.ai/knowledge/decisions/`. Keep license headers, public API docs, links to issues, and gotchas forced by code you cannot change. A `WHY:` that the changed code no longer matches is a finding.
   - **standards axis**: the project's documented conventions - search for every file that documents how code is written (`CONTRIBUTING.md`, `CODING_STANDARDS.md`, `AGENTS.md`/`CLAUDE.md`, linter configs, `docs/`) and cite the rule, then common code smells as judgement calls (a documented project rule overrides them; skip what tooling enforces): [references/smells.md](references/smells.md).
6. **Keep only what you verified.** Report a finding when you can show the failure, not when it "might be" a problem; label judgement calls as such. Pre-existing problems outside the change are a separate note.
7. **Write each finding** on one line where possible: `path:line: severity: problem. Scenario: input -> wrong result. Fix: ...` (severity: blocker / risk / nit / question). Security and architecture findings get a full paragraph with the reasoning.
8. **Give a verdict**: ready / ready after fixes / not ready, plus what you could not verify, with the patch it covers (`ai-skills fingerprint`); any later edit needs a new review. The author never gives the final verdict on their own change: review your own diff as a pre-check, then hand it to someone who did not write it. Report the two axes separately: a change can follow every standard and implement the wrong thing.

## Receiving review
Comments on your change are claims to check, not orders. Read them all first; restate each in your own words; check it against the code; then answer with a technical acknowledgement or reasoned pushback - never performative agreement. If any item is unclear, ask about it before implementing *any* item (they are often related). Implement blockers first, then simple fixes, then complex ones, testing each. Details, when to push back, and the "implement it properly" check: [references/receiving-review.md](references/receiving-review.md).

## Output
```markdown
## Review: <change> (base: <ref>)
Goal: <one line>
### Spec
| Criterion | Status | Evidence |
- scope creep / wrong implementation findings
### Findings
1. `path:line`: blocker: problem. Scenario: input -> wrong result. Fix: ...
### Standards (judgement calls marked)
### Checks run
### Verdict
<ready | ready after fixes | not ready> - patch <id>
```

## Failure modes
- Findings without a location or a failure scenario ("this might be a problem").
- Inventing problems to look thorough; padding with style nits; smells presented as violations.
- Approving because tests pass when no test covers the new behaviour.
- Rewriting the change instead of reviewing it.
- On received review: "You're absolutely right!" followed by blind implementation; implementing the clear items while silently skipping the unclear ones.
