---
name: sdd-flow-validate-tasks
description: Use any time to check whether a split SDD feature's Task Map sub-tasks are all closed and, for a dedicated branch, merged back — before trusting that the issue's stage can advance past `implementing`.
---

# Validate Task Map completion

**Helper path:** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate-tasks.py"` — shared across the sdd-flow plugin, like every other script this skill uses.

## Overview

A thin, read-only wrapper around `validate-tasks.py`. `sdd-flow-plan`'s size/split gate can split a wide plan into a `## Task Map` of sub-tasks — some landing straight on the feature branch, some on a dedicated branch of their own, merged back before closing. `sdd-flow-reconcile` (step 5) and `sdd-flow-pr-validate` (step 1) already call this same script automatically, as part of their own stage-transition gates — this skill exists so the same check can be run **standalone**, any time, without going through either of those: mid-implementation, to see what's actually still blocking; after a resume, to sanity-check where a split feature stands; or by a human who just wants the answer without re-running the whole reconcile pass.

Most issues have no Task Map at all — `sdd-flow-plan` only writes one when its split gate fires. For those, this check passes trivially every time; it is not specific to split features in the sense of only being relevant to them, it is simply a no-op for everything else.

## Steps

1. **Resolve the main issue.** `n=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-issue.py")`. If it exits non-zero, stop: the session is not on an `sdd/<n>-<slug>` branch. Tell the user to run `sdd-flow-intent` or to check out the feature branch.
2. Run the check from inside the feature's worktree (so its relative `--repo .` sees the right branch):

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate-tasks.py" "$n"
   ```

3. **Exit 0:** either `no task map` (this feature was never split — nothing to validate) or `all tasks complete` (every task is closed and, for a dedicated branch, merged into the feature branch). Report that to the user plainly; there is nothing blocking.
4. **Exit 1:** report each line it printed on stderr verbatim — one line per blocking task, naming the task id, title and the specific reason (not checked off yet / sub-issue not closed / linked sub-issue missing / dedicated branch not merged into the feature branch). Do not paraphrase or summarize a reason away; the exact wording tells the user (or the next `sdd-flow-tdd` pass) exactly what to do next:
   - "not checked off yet" → that task's sub-issue hasn't closed. Resume `sdd-flow-tdd` on it.
   - "sub-issue … is not closed" → the Task Map's checkbox and the sub-issue's real state have drifted (e.g. someone reopened it on GitHub). Investigate before trusting either.
   - "has no linked sub-issue" → an inconsistent Task Map; `sdd-flow-tdd`'s `link-task.py` step was skipped or failed partway. Fix the link, or re-run that task's creation.
   - "branch '…' is not merged into …" → the dedicated branch has commits `sdd-flow-tdd` never merged back (`git merge --no-ff`) into the feature branch. Do that merge (and rerun the build gate on the result) before the task can be marked done.

## Common Mistakes

- Running this against the main checkout instead of the feature's worktree — the `--is-ancestor` branch check needs to see the feature branch and any dedicated branches, which only exist in that worktree's git directory.
- Treating a non-zero exit as a reason to fix the Task Map's checkbox by hand. Fix the underlying cause (close the sub-issue, merge the branch) and let `check-task.py` (run by `sdd-flow-tdd`, step 9) flip the box — never edit the Task Map line directly.
- Assuming exit 1 always means "feature incomplete." Read the printed reason: a sub-issue that drifted back open, or a Task Map that lost its `sub-issue:` link, is a data-integrity problem to fix, not more implementation work to do.
