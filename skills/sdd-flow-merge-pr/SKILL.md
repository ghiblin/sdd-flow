---
name: sdd-flow-merge-pr
description: Squash-merge a verified SDD feature's PR, or a ready epic's PR into main, and tear down its worktree/branch. User-triggered only — never run this on your own.
argument-hint: [worktree-name | --pr number] [--dry-run] [--skip-ci-check] [--repo OWNER/REPO]
disable-model-invocation: true
---

# Merge PR and tear down worktree

This is the manual, user-confirmed finish line for a feature validated by `sdd-flow-pr-validate`, or an epic that `sdd-flow-epic`'s own close step has moved to `sdd:epic-stage:ready-to-merge`: it squash-merges the PR, deletes the branch, removes the worktree (if one is found locally), and closes the main issue. Only run it because the user just typed `/sdd-flow:sdd-flow-merge-pr`, never on your own initiative.

Takes exactly one of a worktree name (positional) or `--pr <number>`. Use `--pr` when the user gives a PR number instead of (or without) a worktree name — the branch and, if it still exists locally, its worktree are resolved from the PR itself. The shared script tells a feature PR from an epic PR by the branch's own shape (`sdd/<n>-<slug>` vs `sdd/epic-<n>-<slug>`) and applies the matching gate itself — nothing here needs to know which one it is.

## Steps

1. If `$ARGUMENTS` is empty, don't guess a worktree name or PR number. List `.claude/worktrees/` and ask the user which one to merge, or for the PR number.
2. Run the shared script, passing through whatever was typed after the command:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/merge_pr.py" $ARGUMENTS
   ```

   e.g. `/sdd-flow:sdd-flow-merge-pr passwordless-auth` or `/sdd-flow:sdd-flow-merge-pr --pr 42`.

3. Show the script's output to the user as-is. On a non-zero exit, stop and report the error — don't retry or work around the refusal (e.g. a not-yet-`verified` stage gate, or open sub-issues) without the user's say.
