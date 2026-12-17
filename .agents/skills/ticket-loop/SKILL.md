---
name: ticket-loop
description: Runs ready tickets through the ticket flow unattended as a conductor - one lane (git worktree and branch)
  per ticket, each step in a fresh subagent with a self-contained brief, shared resources taken in turns,
  an independent reviewer, questions to the user instead of guesses, a PR per finished ticket and its
  CI watched - logging every step. Use only when the user starts a build loop, asks to work through the
  ready tickets unattended or in parallel, or schedules such a run.
license: MIT
---

# Ticket loop

## Purpose
Move several ready tickets through the same gates a person would (`next-step`'s ticket flow) while nobody picks
the next skill by hand, without the loop deciding anything that is the user's call. This session is the
**conductor**: it keeps the gates, chooses lanes, keeps the log and does git delivery. Every building and
reviewing step runs in a fresh subagent, so long tickets never fill the conductor's context.

## When to use
- "Start the build loop", "work through the ready tickets", "run tickets in parallel overnight", a scheduled run.
- Under a recurring or self-paced runner (`/loop`, cron, a scheduler): one invocation = one iteration.

## When NOT to use
- One ticket with the user present: `next-step`, then the skill it names.
- Splitting one change into parallel parts: `subagent-development`.
- Deciding sprint scope: `sprint`. The loop builds what is already `ready`; it never pulls work in on its own.

## Before the first iteration: the authorisation
Write down, from the user's own words, what the loop may do on its own, and keep it in the log. Typical: commit
on the ticket's branch, push it, open its PR. Never by default: merge, push the base branch, force-push, rewrite
history, delete branches or worktrees, discard uncommitted work, post to chat or the tracker beyond its mirroring
rules, or change approved specs, ADRs, dependencies or lockfiles. This standing permission covers the loop only.

## The project's loop config and the `ai-skills loop` command
`.ai/loop.yaml` holds what is specific to the project (`ai-skills loop check` validates it; without it defaults
apply): `log` (`file`, or `page` with its `url`), `tracker`, `chat` (and whether it shows text raw), `push` (remotes),
`max_lanes_cap` (what the machine's memory allows), `limits` (overrides of the budget profile), `tests` (`lock`,
`fixture`: the command that starts a shared test service), `schedule` (UTC `days`, `start`, `stop_new`, `close`) and
`commit.title` and `tickets` (`from`: the folder holding `.ai/knowledge/work/` when the tickets live in another repo,
such as a docs repo; `title`: a regex picking this repo's tickets, e.g. `^be:`). With `tickets.from` set, read tickets
with `ai-skills next --project <that folder>`, and change a ticket's state there, on its own branch and PR in that
repo; never copy a ticket into this one. The bookkeeping is code, not judgement; use it instead of tracking these yourself:
- `ai-skills loop start [--run <id>] --mode loop|scheduled`: takes the run lock (another live run refuses), mints the
  run id on the first iteration and continues it on later ones; returns `steps_left` and the limits.
- `ai-skills loop plan --json`: the lanes to fill, in order, with each one's next step. A stuck lane takes no slot.
- `ai-skills loop step --run <id> --ticket T --skill S --gate G --result ok|failed|blocked|question|error
  [--patch <fingerprint>] [--failing <check>]... [--status <lane status>] [--note <one line>] [--pr <url>]`
  after every step: records it and says whether the lane is now **stuck** and how many steps are left.
- `ai-skills loop stop --run <id> --reason <why>`: ends the run and frees the lock.
- `ai-skills loop report [--plain]`: the end-of-run report (Summary, Changes, Checked, Needs your call); `--plain` when
  the chat shows text raw. Post it to the chat at the end of a run when `chat` is set.
- `ai-skills loop schedule on|off` (cron) and `ai-skills loop scheduled start|stop` (what cron runs).
Plans live in the loop's state folder (`ai-skills loop check` prints it) under `plans/<ticket>.md`, never in the repo
or a temp dir. Every record rewrites the loop's own page, `page.html` in that folder (`loop start` returns its path;
`ai-skills loop page open` opens it): give the user that path when a run starts and again in the end-of-run report.
When `log` is also a hosted page, mirror each record there too.
Ask the user through the loop, not only in the chat: record each question with `ai-skills loop ask --ticket T
--text <question> --option <choice> ... --recommend <n>` (2-4 choices; `--recommend` is the number of the one
you recommend), then the step with `--result question`. The loop UI shows them as choices.
The user answers with `ai-skills loop answer --ticket T [--question <n>] --text ...` or in the loop UI
(`ai-skills loop ui`). An answer sets `answered` on the lane (`loop status --json`) and is appended to its plan under
`## Answer from the user`: before placing that lane, read the answer and continue from it; don't ask again what it
settles.

## Procedure (one iteration)
1. **Gates.** Stop (and under a loop runner, end the loop) when: the user paused it; `ai-skills loop start` refuses
   (another run holds the lock); `steps_left` is 0 or the schedule's `stop_new` time has passed; or the tools the loop needs (its log, the skills, the reviewer agent) are missing in this session.
   Some headless modes lack tools an interactive session has: check, don't assume.
2. **Read answers** to earlier questions and act on each exactly; mark them resolved.
3. **Orient**: `git status`, `git worktree list`, `ai-skills next --json` (ready, blocked, stale tickets; `--project <tickets.from>` when set).
4. **Fill the lanes** from `ai-skills loop plan --json` (its `max_lanes` is the profile's, capped by the config and
   overridden by the user's own setting in the log): open lanes first; then
   `ready` tickets whose blockers are done, in `ai-skills next` order; then a ticket whose only open blocker has
   its PR open with CI green, stacked on that branch (never on a stacked branch). With a slot still free and
   nothing buildable, a **shaping lane** may cut tickets from an approved spec or draft a spec, but approval is
   always a question to the user. Skip a ticket whose remaining work all waits on an open question.
5. **Place each idle lane** on the ticket-flow gates from its log and its worktree's git state; the first unmet
   gate gives the skill, plus the steps and convention skills the gates don't name (`next-step`'s
   references/ticket-flow.md). Save each lane's plan outside the repo's knowledge folder and outside temp dirs.
6. **Dispatch** one background subagent per idle lane with the brief in
   [references/lanes.md](references/lanes.md) (its first line: `Read .ai/worker.md before anything else.`): its folder and branch only, the skill to run, its companions, the
   shared-resource rules, and a JSON reply. Log the step (lane, skill, gate, reason, start time from the clock)
   before dispatching.
7. **Review runs separately**: dispatch the independent `reviewer` agent (read-only, it didn't write the code)
   on the lane's diff against the ticket's criteria, at the patch `verification` recorded (`ai-skills fingerprint`). Findings to fix go back to `tdd`/`implementation`, then
   `verification`, then review again; at most two rounds, then a question.
8. **Ship** a lane only when `verification` says VERIFIED and the reviewer has no open finding, both at the
   lane's current patch (`ai-skills fingerprint --check <patch>`; a clean rebase keeps a verdict, any edit
   needs both again): commit only that ticket's files in the project's format (guards must pass, never bypass them), push,
   open the PR (against the blocker's branch when stacked), mirror the tracker. Never edit the PR body afterwards.
9. **CI**: poll each open PR's checks (not a blocking watch). Green → the lane is shipped and its knowledge
   update runs. Red → `debugging` with the failed job's log and OS in the brief, then `verification`, a fix
   commit and a normal push; after two failed attempts, a question with the log.
10. **Questions instead of guesses**: conflicting documents, an unclear criterion, a missing decision, a needed
    change to a spec, ADR, dependency or lockfile, or a real choice between options. Write it to the log with
    context, options and a recommendation; that line of work waits, other lanes go on.
11. **Stuck lanes**: after each step, `ai-skills loop step` records its progress key (gate, patch, failing checks)
    and answers `stuck: true` when the key was unchanged for `stuck_after` steps in a row or the step errored. A
    lane like that, or one whose subagent shows nothing new past its usual run time, is stuck: stop its subagent, set it `stuck` with the last evidence, free its
    slot and ask the user. A lane waiting on an answer, CI or another lane is not stuck.
12. **End of iteration**: record every finished step; at the end of a run, `ai-skills loop stop` and post
    `ai-skills loop report` (`--plain` for a raw-text chat); when nothing can move (all waiting on answers, CI or a
    blocker), mark the run blocked with one line per lane saying what it waits on, and check back on a slow
    timer (the profile's `idle_wakeup_min`). Schedule the next wake-up shorter while a PR is in CI.
    Models follow the profile too: `ai-skills route` caps tiers at its `max_tier`.

## Outputs
- A log the user can read while it runs (a file, a page or a database): runs, lanes, steps with skill, gate,
  status, evidence and timestamps, open questions, and per lane what it waits on.
- One branch and PR per finished ticket, with evidence in the step that shipped it.

## Failure modes
- The conductor doing a skill's work itself, until its context is full.
- Two lanes running the test suite against one shared database or temp dir at the same time.
- Guessing an answer to keep the loop busy, or marking a spec approved itself.
- A subagent command that makes a guard hook ask for confirmation: unattended, it stalls every lane.
- Retrying a refused tool call or a failing CI job in a loop instead of recording it and asking.
- A lane repeating the same failing step until the run ends, instead of being marked stuck.
- Counting steps, lock ages or stuck lanes by hand instead of reading `ai-skills loop`'s answer.
- Shipping on a verdict from before the last edit, or on the author's own "done".
- Estimated or rounded timestamps; summaries without the command output behind them.
- Killing processes by name, or touching another lane's folder.

## Example
Two ready tickets, `max_lanes: 2`. Iteration 1: lanes A and B get worktrees; A dispatches `planning` (with
`search-first`), B `tdd` with `python`. A's plan needs a database migration while B already has one unmerged, so A
waits on B's merge and goes on with the work that needs no migration. B passes `verification` and review, ships as
a PR, then CI fails on Windows only: `debugging` gets the log, the fix is pushed, CI goes green, and B's slot takes
the next ticket.
