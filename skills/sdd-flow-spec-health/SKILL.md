---
name: sdd-flow-spec-health
description: Use any time to check whether the project's living specs under docs/specs/ have drifted from the code they describe, or were written once and never touched again — a repo-wide health check, not tied to any one feature's pipeline.
---

# Spec health

**Helper path:** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec_health.py"` — shared across the sdd-flow plugin, like every other script this skill uses.

## Overview

A thin, read-only wrapper around `spec_health.py`. `sdd-flow-draft`'s Backtrack mechanism (`NEEDS_REPLAN`) catches drift *during* a run — a solution-impacting discovery routes back to the plan instead of being patched into the spec in place. Nothing catches drift *after* merge, once a later change to a module happens outside sdd-flow entirely (a direct commit, a different tool, a human edit) — the spec can go stale and nobody notices. This skill exists to surface that: run it any time, standalone, with no issue or worktree involved.

Two signals, both heuristic and both for a human to act on, never a hard gate:

- **STALE** — the module's source has been touched more recently than its spec file, by more than the configured threshold. The spec may no longer describe what the code actually does.
- **SINGLE-COMMIT** — the spec file has exactly one commit in its whole history. It may have been written once as a formality and never maintained ("specification theater").

## Steps

1. Resolve `<repo-root>` via `git rev-parse --show-toplevel`.
2. Run the check:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/spec_health.py" "<repo-root>"
   ```

   Pass `--rules-glob` if the project's `rules_file_glob` config differs from the default `*/RULES.md` (read it with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sdd_flow_config.py" <repo-root> get rules_file_glob` if unsure), and `--days` to change the staleness threshold from its 30-day default.
3. **No spec files found:** report that plainly — nothing to check yet.
4. **One line per spec file**, tab-separated: `<path>  commits=<n>  spec_age_days=<x>  module=<dir|->  module_age_days=<y|->  flag=<...>`. Report every line whose `flag` isn't `OK` to the user, grouped by flag:
   - `STALE` — name the spec file and its matched module, and the day gap between them. Suggest the user (or a fresh `sdd-flow-draft` pass, if they want it fixed now) check whether the spec still matches the module's current behaviour.
   - `SINGLE-COMMIT` — name the spec file. This is a nudge to look, not proof of a problem — a module that's genuinely been stable since its spec was written has nothing wrong with it.
   - `NO-MODULE-MATCH` — name the spec file. Its module dir couldn't be matched by name; this is a limitation of the heuristic, not necessarily drift. If the project's module-naming convention doesn't line up with its spec-file slugs, say so rather than treating every one of these as a real finding.
   - `NO-HISTORY` — the spec file isn't committed yet. Not a drift signal, just worth noting if it's unexpected.
5. Do not fix a flagged spec file yourself as part of this skill. It's read-only by design — the human decides whether a flagged file is really stale, and the fix (if any) goes through `sdd-flow-draft` like any other spec change, with its own review.

## Common Mistakes

- Treating a `STALE` or `SINGLE-COMMIT` flag as a failure that must be fixed immediately. Both are heuristics for a human to judge, not a build-gate-style hard stop — nothing about this skill blocks any stage.
- Running this from inside a feature worktree and reporting findings against the wrong checkout. Run it from the main checkout so the `docs/specs/` glob and the module dirs reflect the project as a whole, not one feature's in-progress branch.
- Assuming `NO-MODULE-MATCH` always means the spec is orphaned. It often just means the spec file's slug doesn't resemble any directory name the configured `rules_file_glob` finds — a naming-convention mismatch, not a missing module.
