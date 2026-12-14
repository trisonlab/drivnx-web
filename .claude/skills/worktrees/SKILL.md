---
name: worktrees
description: Uses git worktrees to work on several branches at once in separate folders - an urgent fix next to unfinished feature work, parallel agents on different branches, or reviewing a branch without stashing - and cleans them up afterwards. Use when asked for a worktree, when work must happen on another branch without disturbing uncommitted changes, or when parallel agents need isolated checkouts.
license: MIT
---

# Worktrees

## Purpose
Parallel work without stashing, switching or clobbering: each branch gets its own folder that shares one repository.

## When to use
- A hotfix while a feature branch has uncommitted work; reviewing or testing another branch side by side; several agents working in parallel on separate branches.

## When NOT to use
- Normal single-branch work: `work-branch`. Merging and cleaning up a finished branch: `finish-branch`.

## Procedure
1. **Check the current state**: `git status`, `git worktree list`. Leave the user's uncommitted work exactly where it is.
2. **Choose a location outside the current working tree** (e.g. `../<repo>-<branch>`) or the project's convention. Never create a worktree inside the repository folder (it would show up as untracked files).
3. **Create it**: `git worktree add <path> -b <new-branch> <base>` for new work, or `git worktree add <path> <existing-branch>`. A branch can be checked out in only one worktree at a time.
4. **Set it up**: dependencies, environment files and build output are per folder; install/copy what the task needs (never copy secrets into tracked files).
5. **Work there** with the normal discipline (`work-branch`): commits, hooks, tests run from inside that folder.
6. **Clean up** when done: `git worktree remove <path>` (only when it has no uncommitted changes, or with the user's approval), then `git worktree prune`. Delete the branch only if it was merged or the user agrees.

## Output
The worktree path and branch, what was done there, and the cleanup state (`git worktree list`).

## Failure modes
- Stashing or overwriting the user's uncommitted work instead of using a worktree.
- Worktrees inside the repo folder; forgotten worktrees and branches.
- Removing a worktree with uncommitted changes (`--force`) without asking.
