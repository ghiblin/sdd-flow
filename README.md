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
- **Worktree-per-feature.** Keeps `main` clean regardless of tier; cheap enough to apply everywhere. Enforced mechanically, not just by instruction: the `sdd_worktree_guard.py` hook denies a stage subagent's write (`Edit`/`Write`/a Bash write command) whose effective location is the main checkout rather than a linked worktree.
- **The hard build-gate check before closing work.** `close-sub-issue.py` and the `sdd_gate_guard.py` hook refuse to close a sub-issue or mark a stage complete/verified without a fresh, clean-tree, passing build-gate run — on real project code, every tier. This is not the thing that was overcomplicated; the ceremony *around* deciding whether a change needed a 3-reviewer spec debate was.
- **The planner/reviewer separation.** An implementer never judges its own code; a spec writer never judges its own spec. Kept at every tier — just with fewer roles at the lighter tiers.
- **Red → green → optional refactor.** The classic third TDD step, discretionary and gated by a rerun of the build gate so a refactor that breaks something is caught before review, not after.

## What's new here vs. a non-tiered setup

- The tier classifier and the `sdd:tier:*` label.
- A single config file (below) instead of hardcoded ceremony.
- One shared `scripts/` and `templates/` directory instead of per-skill duplicates.
- No gate-marker machinery applied to *this plugin's own development* — see `docs/config-reference.md` if you're extending sdd-flow itself.
- A size/split gate in `sdd-flow-plan`: a plan wide enough to decompose into independent pieces gets offered a `## Task Map` of sub-tasks, each landing on the shared feature branch or a dedicated one of its own, with a dependency map of what blocks what and what's parallel-safe. `sdd-flow-reconcile`/`sdd-flow-pr-validate` refuse to advance the issue's stage until every task is actually done (closed, and merged back if dedicated) — also checkable standalone with `sdd-flow-validate-tasks`.
- Tier scales reasoning effort, not just review ceremony: `tiers.profiles.<n>.agent_effort` (`low`/`medium`/`high` by default) is passed as the Agent tool's own `effort` on every stage dispatch once the tier is known, so a Tier 0 mechanical batch doesn't spend the same reasoning budget as a Tier 2 feature.
- `sdd-flow-intent`'s Challenge loop settles the intent into an explicit **What / Why / Rules / Definition of done** structure on the main issue (`**Intent:**` is What; `## Why`, `## Rules`, `## Definition of done` are written by `create-issue.py`) — not just a sentence plus a pile of Q&A in `## Open decisions` (which still holds the full round-by-round audit trail underneath the synthesized summary).
- A formal-layer spec linter (`scripts/spec_lint.py`): `sdd-flow-draft` runs it on every drafted section, before any reviewer subagent is dispatched — EARS form, no banned ambiguous wording, an `Out of scope:` line, each `## Definition of done` bullet checked for apparent Criteria coverage. Cheap and mechanical, so it catches a structural defect before spending review-round budget on it, not after.
- `sdd-flow-init` scaffolds a `constitution.md` (from `templates/constitution.md`) if the project has none, and flags one that's grown past ~200 lines. The template ships a precedence rule by default: a prohibition always wins even over existing code; a merely descriptive rule loses to the code if they disagree.
- At Tier 2, `sdd-flow-plan` must name at least one alternative approach it seriously considered and rejected, not only the chosen approach's trade-offs — closing a concrete failure mode where a single recommended option quietly narrows the design space before the user ever sees it.
- `sdd-flow-spec-health`, standalone and repo-wide (not tied to any one feature's pipeline): flags a `docs/specs/` file whose module's code has moved on without it (`STALE`), or one with only a single commit ever (`SINGLE-COMMIT`) — a heuristic nudge, never a gate.

## Epics

A feature can optionally sit inside an **epic**: a features container with its own GitHub issue (`sdd:epic`) and its own branch (`sdd/epic-<n>-<slug>`). `sdd-flow-epic` turns a multi-feature initiative's use cases into the components and data model they touch, the feature issues that implement them (linking existing ones, or pointing the user at `claude --agent sdd-flow "epic #<e>: <use case>"` to create new ones already linked), and a dependency graph between those features with no cycles — the same "depends on an earlier-declared id" invariant `sdd-flow-plan`'s own Task Map uses one level down. Every linked feature branches from the epic branch instead of `main` and merges its PR back into it instead of `main` (both resolved automatically — `scripts/resolve-base-branch.py` — so the rest of that feature's pipeline is unchanged); the epic branch itself merges into `main`, via the same `sdd-flow-merge-pr`, only once every linked feature issue is closed. Standalone — run `/sdd-flow-epic` directly, the same way as `sdd-flow-merge-pr`, not through the `sdd` orchestrator.

## Installing

From inside the target project, on Claude Code 2.1.275 or later:

```
/plugin install sdd-flow --marketplace ghiblin/sdd-flow
```

(Older Claude Code: `/plugin marketplace add ghiblin/sdd-flow` then `/plugin install sdd-flow@sdd-flow-marketplace`.) Add `--scope local` to keep the install personal to you in that repo, or `--scope project` to share it via the repo's committed `.claude/settings.json`; omitting `--scope` installs for every project. This is a private repo, so `gh auth login && gh auth setup-git` must already be done once on the machine.

**Side effect of installing:** the plugin ships `output-styles/concise.md` with `force-for-plugin: true`, so enabling sdd-flow forces concise output for the *whole* Claude Code session in that project — not only while the orchestrator runs — and overrides your own `/output-style` choice there. Disable the plugin, or remove/rename `output-styles/concise.md` in a local checkout, if you don't want that.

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
skills/                      sdd-flow (orchestrator wrapper) + the 8 pipeline skills (sdd-flow-init/intent/plan/draft/tdd/reconcile/pr-validate/validate-tasks) + sdd-flow-merge-pr (user-triggered only: squash-merge a verified feature's or a ready epic's PR by worktree name or `--pr <number>`, tear down its worktree/branch, close the main issue) + sdd-flow-spec-health (standalone, repo-wide: flags a drifted or abandoned docs/specs/ file, not tied to any one feature) + sdd-flow-epic (standalone: plans a multi-feature epic — use cases, components, data model, linked features, their dependency graph — and its own branch)
hooks/                       sdd_gate_guard.py (hard build-gate check) + sdd_feature_guard.py (implementer can't edit feature files) + sdd_worktree_guard.py (stage subagents can't write to the main checkout) + agent-monitor.tsx (SDD Flow pane: which stage/implementer/reviewer subagent is running, on which model, its total tokens used and context window fill)
output-styles/               concise.md, force-for-plugin: true — concise output for the whole session whenever this plugin is enabled
scripts/                     shared stdlib-Python helpers + their unittest suites (including spec_lint.py, the formal-layer spec linter, and spec_health.py, the drift/staleness check)
templates/                   shared issue-body templates + constitution.md (scaffolded by sdd-flow-init if the project has none yet)
types/index.d.ts             $.state contract for agent-monitor.tsx's own cumulative token counters
docs/config-reference.md     every config key, default, and tracking issue for unimplemented ones
```

## Agent monitor

Whenever this plugin is enabled, a **SDD Flow** pane (`/sdd-flow-agents` to reopen it) tracks the orchestrator's subagents live: which stage (`sdd-flow-intent`/`plan`/`draft`/`tdd`/`reconcile`/`pr-validate`), implementer or reviewer is currently running, which model it's on, each one's total tokens used this session and its context-window fill, refreshed every two seconds. Agents outside the sdd-flow pipeline (an ad hoc `Explore`/`general-purpose` dispatch, for instance) are listed separately underneath.
