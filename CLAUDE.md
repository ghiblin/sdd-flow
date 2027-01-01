# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

`sdd-flow` is a Claude Code **plugin** (not an application): a tiered, spec-driven-development workflow. It ships an orchestrator agent, per-stage subagents, one skill per pipeline stage, shared Python helper scripts, and a couple of enforcement hooks. There is no build step and no runtime service — "running" this project means installing it as a plugin in another project and driving that project's own features through it, or editing its own `agents/`/`skills/`/`scripts/` and running the Python unit tests.

Read `README.md` first — it has the tier table, the full repo layout, and the rationale behind what's kept vs. cut from a traditional heavyweight SDD setup. `docs/config-reference.md` has every `.claude/sdd-flow.local.md` config key and which alternatives are tracked-but-unimplemented.

## Commands

All logic lives in stdlib-only Python scripts, each with a co-located `test_<name>.py`. No external dependencies, no pytest, no lint config, no build step.

```bash
# Run every test suite in the shared scripts/ dir
python3 -m unittest discover -s scripts -v

# Run every test suite for one skill's own scripts/
python3 -m unittest discover -s skills/<skill-name>/scripts -v

# Run a single test file
python3 -m unittest skills/sdd-flow-intent/scripts/test_create_issue.py -v

# Run every test suite in the repo (scripts/ + every skill's own scripts/)
for d in scripts skills/*/scripts; do python3 -m unittest discover -s "$d" -v; done
```

A script run directly needs no install step — they're plain `#!/usr/bin/env python3` files, invoked via `python3 <path>/<script>.py ...`. A `gh`-calling script's tests monkey-patch its module-level `run_gh` with a `FakeGh` object that records every call and plays GitHub's side in-memory; no test ever touches the network.

## Architecture

**Two kinds of script location.** `scripts/` holds helpers shared across more than one skill (`resolve-issue.py`, `set-stage.py`, `merge_pr.py`, `sdd_flow_config.py`, ...). A skill's own `skills/<name>/scripts/` holds a script specific to that skill (e.g. `sdd-flow-plan/scripts/set-plan.py`) — other skills still call it by its full path when they need to (e.g. `sdd-flow-pr-validate` calls `sdd-flow-plan`'s `set-plan.py` to record a finding). Don't move a skill-specific script into the shared dir just because another skill happens to invoke it once.

**GitHub issues are the persistent state machine.** A feature's main issue carries an `sdd:stage:*` label and a `**Stage:**` body line (kept in sync by `set-stage.py`), plus a fixed `<!-- sdd:begin -->`…`<!-- sdd:end -->` block with `**Intent:**`/`**Worktree:**`/`**Branch:**`/`**Epic:**`/`**Spec files:**` lines and `## Why`/`## Rules`/`## Definition of done`/`## Plan`/`## Open decisions` sections (optionally `## Task Map` or, on an epic, `## Features`). Every script that edits one of these sections re-reads the issue afterward and exits non-zero if the body doesn't match what was written — never retry blindly on that failure; report it, since the thing it would retry already exists.

**The orchestrator (`agents/sdd-flow.md`) drives one feature through its stages** by dispatching a fresh subagent per stage (`sdd-flow-stage` agent type, or `sdd-flow-spec-writer`/`sdd-flow-implementer`), relaying every question the stage raises to the user via `AskUserQuestion`, and running the Plan/Spec/Code review fan-outs itself. It never edits code or issues directly. The **Stages** table and **Resume** routing table (backed by `scripts/sdd_route.py`/`sdd_check_state.py`) are the two places that encode the full state machine — read both before changing how a stage transitions to the next.

**Tiers scale ceremony, not the state machine.** `scripts/tier_classifier.py` proposes Tier 0 (mechanical)/1 (bugfix)/2 (feature); `scripts/sdd_flow_config.py`'s `get-tier-profile` reads the per-tier profile (review roles, round caps, `agent_effort`, `gherkin_required`, `batch_mode`) from `.claude/sdd-flow.local.md` (optional, per-project, gitignored — every key has a default). The stage *labels* and *table* never change by tier; only what each skill does inside its own stage does, driven by that profile. Don't special-case a tier in the orchestrator's stage table — special-case it inside the skill.

**Hooks enforce invariants mechanically, not just by instruction**, attached via the stage/implementer agents' own frontmatter (not globally):
- `sdd_gate_guard.py` — denies closing an issue/sub-issue or advancing certain stage labels without a fresh build-gate marker on the clean tree.
- `sdd_worktree_guard.py` — denies a stage subagent's write whose effective location is the main checkout rather than a linked worktree.
- `sdd_feature_guard.py` — denies the implementer writing to a `*.feature` file directly (scenario changes go through a specific patch/reapply flow in `sdd-flow-tdd`).

**Epics** (`skills/sdd-flow-epic/`) are a features container one level above a single feature: their own GitHub issue (`sdd:epic`) and branch (`sdd/epic-<n>-<slug>`, never a worktree — it only ever receives squash-merged feature PRs). A feature linked to an epic (via the main issue's `**Epic:**` line, written by `scripts/link-epic-feature.py`) resolves its base branch — `main`, or the epic's own branch — through `scripts/resolve-base-branch.py`, used everywhere a feature's branch base, diff base, or PR `--base` used to hardcode `main` (`sdd-flow-plan`/`sdd-flow-draft` worktree creation, `sdd-flow-pr-validate`'s diff and PR, the orchestrator's Checkpoint Plan/A and Independent reviews). `scripts/merge_pr.py` tells a feature branch from an epic branch by shape and swaps in the matching gate. This is the one place the "every feature branches from and merges to `main`" assumption doesn't hold — check `**Epic:**` before assuming `main` is the right base anywhere new.

**Script conventions to match when adding one:**
- A module-level `run_gh(args, stdin=None)` (or `run_git`) helper, duplicated per script rather than imported — deliberate, so each script's tests can monkey-patch it in isolation without affecting others.
- UTF-8 explicit everywhere (`encoding="utf-8"`), CRLF bodies (GitHub web-UI edits) normalized to LF on read.
- A mutating script re-reads after writing and exits non-zero on any mismatch; it names the issue/resource it already touched in the error so the caller fixes it instead of duplicating it.
- A block with a "depends on" field (the Task Map, the epic's Features block) only allows naming an *earlier*-declared id — this rules out a cycle by construction instead of a separate graph walk.
- `argparse` CLI, `main(argv=None)` entry point so tests can call it directly without subprocessing.
