# sdd-flow

A spec-driven-development (SDD) workflow for Claude Code, packaged as an installable plugin, with one core idea: **not every change deserves the same ceremony.**

## Why

A pipeline built for ambiguous, judgment-heavy features — spec draft, multi-role spec review, TDD with code review, independent pre-PR review — is the right amount of process for a feature. It is wildly wrong for a mechanical refactor with no behavior change. Running every change through the same heavy loop means a "split this file" task pays for three parallel spec reviewers, a full red/green TDD cycle, and two independent pre-PR reviewers — ceremony built for judgment calls, spent on something that needed none.

sdd-flow classifies every intent into one of three tiers and scales the pipeline to match.

## Tiers

| Tier | Qualifies when | Plan review | Spec review | Implementation | Pre-PR review |
|---|---|---|---|---|---|
| **0 — mechanical** | No behavior change; build gate already green before the change (refactor, file split, rename, dependency bump) | None — one-line plan, no review | None — one-paragraph description, no spec, no Gherkin | One batch: the whole intent is one unit, one worktree, no per-file sub-issues, no red/green | One code-review pass over the whole diff |
| **1 — bugfix** | Behavior changes, but the root cause is already narrow and known | One reviewer role (tech lead) | One reviewer role (tech lead), short spec = description + the regression test | Red → green → optional refactor, typically one sub-issue | One code-review round |
| **2 — feature** | Real ambiguity or a judgment call | PM + tech lead + QA, up to 2 rounds | PM + tech lead + QA, up to 2 rounds | Red → green → optional refactor per sub-issue, reconcile after each | Independent code-review + spec-conformance fan-out, up to 2 rounds |

Classification happens once per intent (and once per split-off piece, if `sdd-flow-intent` splits a batch into independent pieces), proposed by a small heuristic (`scripts/tier_classifier.py`) and always confirmable or overridable by you — see `tiers.classification` below.

## What's kept from a traditional heavyweight SDD setup, and why

- **GitHub issue as a resumable state machine.** A long-running, multi-session feature needs to survive a session dying mid-way. Stage labels (`sdd:stage:*`) and a tier label (`sdd:tier:*`) on the main issue carry that state.
- **Worktree-per-feature.** Keeps `main` clean regardless of tier; cheap enough to apply everywhere.
- **The hard build-gate check before closing work.** `close-sub-issue.py` and the `sdd_gate_guard.py` hook refuse to close a sub-issue or mark a stage complete/verified without a fresh, clean-tree, passing build-gate run — on real project code, every tier. This is not the thing that was overcomplicated; the ceremony *around* deciding whether a change needed a 3-reviewer spec debate was.
- **The planner/reviewer separation.** An implementer never judges its own code; a spec writer never judges its own spec. Kept at every tier — just with fewer roles at the lighter tiers.
- **Red → green → optional refactor.** The classic third TDD step, discretionary and gated by a rerun of the build gate so a refactor that breaks something is caught before review, not after.

## What's new here vs. a non-tiered setup

- The tier classifier and the `sdd:tier:*` label.
- A single config file (below) instead of hardcoded ceremony.
- One shared `scripts/` and `templates/` directory instead of per-skill duplicates.
- No gate-marker machinery applied to *this plugin's own development* — see `docs/config-reference.md` if you're extending sdd-flow itself.
- A size/split gate in `sdd-flow-plan`: a plan wide enough to decompose into independent pieces gets offered a `## Task Map` of sub-tasks, each landing on the shared feature branch or a dedicated one of its own, with a dependency map of what blocks what and what's parallel-safe. `sdd-flow-reconcile`/`sdd-flow-pr-validate` refuse to advance the issue's stage until every task is actually done (closed, and merged back if dedicated) — also checkable standalone with `sdd-flow-validate-tasks`.

## Installing

From inside the target project, on Claude Code 2.1.275 or later:

```
/plugin install sdd-flow --marketplace ghiblin/sdd-flow
```

(Older Claude Code: `/plugin marketplace add ghiblin/sdd-flow` then `/plugin install sdd-flow@sdd-flow-marketplace`.) Add `--scope local` to keep the install personal to you in that repo, or `--scope project` to share it via the repo's committed `.claude/settings.json`; omitting `--scope` installs for every project. This is a private repo, so `gh auth login && gh auth setup-git` must already be done once on the machine.

Then run its `sdd-flow-init` skill once to create the GitHub labels (`sdd:*`) and record the project's source directories. Launch the orchestrator as the main session:

```
claude --agent sdd-flow "<a one- or two-sentence intent>"
claude --agent sdd-flow "#<issue-number>"   # resume
```

Or, from inside an existing session, invoke the `sdd-flow` skill instead of dropping to a terminal — it just dispatches the same orchestrator agent:

```
/sdd-flow <a one- or two-sentence intent>
/sdd-flow #<issue-number>   # resume
```

## Configuring

See `docs/config-reference.md` for the full key reference, including which alternatives are tracked-but-not-built yet (and fail loudly with their tracking issue if you select them, rather than silently falling back).

## Repo layout

```
.claude-plugin/plugin.json   plugin manifest
agents/                      the orchestrator + its subagents (sdd-flow-*)
skills/                      sdd-flow (orchestrator wrapper) + the 8 pipeline skills (sdd-flow-init/intent/plan/draft/tdd/reconcile/pr-validate/validate-tasks)
hooks/                       sdd_gate_guard.py (hard build-gate check) + sdd_feature_guard.py (implementer can't edit feature files)
scripts/                     shared stdlib-Python helpers + their unittest suites
templates/                   shared issue-body templates
docs/config-reference.md     every config key, default, and tracking issue for unimplemented ones
```
