# Release notes

## v0.9.0 (2026-12-28)

- Four changes, all aimed at the fixed per-checkpoint/per-round ceremony a small (Tier 0/1) issue was paying just as fully as a Tier 2 feature, found by auditing the token/time cost of a real Tier 1 issue against a Tier 2 one:
  - **Tier-aware restart recommendation.** Checkpoint Plan, Checkpoint A and Checkpoint B used to always recommend `Not now` (stop; resume fresh) once a session had dispatched any stage subagent, at every tier. Each `claude --agent sdd-flow "#<n>"` resume re-pays a multi-million-token cache-read cost just to re-establish issue/worktree/branch state before doing anything new — on a Tier 2 feature that's worth it to keep a long transcript short, but on a Tier 0/1 issue short enough to finish in one sitting, the restart tax outweighs the transcript-growth it avoids. Tier 0/1 now always recommends `Yes` (keep going); Tier 2 keeps the old behavior. See **Restart recommendation** in `agents/sdd-flow.md`.
  - **No re-review of an unchanged Plan/Draft.** A "Request changes" repeat at Checkpoint Plan or Checkpoint A used to always trigger a fresh review round, even when the requested change turned out to need no actual edit (the plan/spec already said it). `sdd-flow-plan` and `sdd-flow-draft` now compare the revised text/commit against the version last reviewed clean first, and skip straight to the approval question when it's unchanged.
  - **Bundled nit sub-issues.** `sdd-flow-pr-validate` used to open one `sdd:task` sub-issue per "solve now" finding, even for several nit-level findings (stale comments, wording) from the same triage pass. It now bundles same-pass nit-level "solve now" findings into one sub-issue — a nit has no behavior for a red-green test to isolate, so one implementer/review/reconcile pass covers all of them. A `blocking:`-tagged or otherwise correctness-affecting finding still always gets its own, isolated sub-issue.
  - **Round-capped "solve now" for nits.** `sdd-flow-pr-validate`'s independent-review rounds were uncapped — a tiny issue could cycle through round after round, each a full independent review, over nothing but nits. `code_review_rounds` (already the per-tier cap on code-review rounds elsewhere) now also caps how many of these rounds a nit-level finding gets "solve now" for; past the cap, only "solve later"/"ignore" remain for a nit. A `blocking:` finding is never capped.
  - These were reviewed against this plugin's own anti-shortcut design (the `sdd-flow-pr-validate` "Red Flags" table, "size is not an exemption") before shipping — the restart-recommendation and no-op-review changes don't touch any review guarantee at all (there's nothing new to review either way); the bundling and round-cap changes do trade away some of the per-finding isolation the Red Flags table argues for, in exchange for less ceremony on trivial, non-blocking findings specifically. Flagging that trade-off here for anyone tuning `code_review_rounds` later.

## v0.8.0 (2026-12-24)

- `sdd-flow-pr-validate` no longer fixes a finding itself. It now triages every finding — a governance violation (a `@wip` tag, a spec-lint violation) or a reviewer finding (code review, spec conformance) — and asks the user, one at a time, to **solve now** (opens an `sdd:task` sub-issue, records it in the `## Plan` block, and sends the issue back to `sdd:stage:implementing`/`drafting-spec` for `sdd-flow-tdd`), **solve later** (files an `sdd:follow-up` issue, same mechanism the old "waive" path already used), or **ignore**. `verified` is now reached only when nothing was sent back and every finding landed on "solve later" or "ignore," never by the skill committing its own fix and re-reviewing it. The old round-capped fix-and-re-review loop (steps 5's "Fresh fix subagent"/"Question after round 2") is gone along with the behavior it supported. `agents/sdd-flow.md`'s `NEEDS_REVIEWS` contract and Stages table, and `sdd_check_state.py` (new `--sent-back` flag), were updated to match.

## v0.7.0 (2026-12-24)

- New **SDD Flow** pane (`hooks/agent-monitor.tsx`, `/sdd-flow-agents` to reopen it): shows which sdd-flow stage (`intent`/`plan`/`draft`/`tdd`/`reconcile`/`pr-validate`), implementer or reviewer subagent is currently running, which model it's on, each one's total tokens used this session and its context-window fill, refreshed every two seconds. Agents the orchestrator didn't dispatch (an ad hoc `Explore`/`general-purpose` run, for instance) are grouped separately underneath instead of mixed in with the pipeline. Cumulative per-agent token totals are tracked by the plugin itself (`$.state`, a `turn.complete` hook summing each response's usage) since neither `$.agent.list()` nor `$.session.usage()` expose a running total in tokens, only the live context-window fill and a dollar cost estimate.

## v0.6.0 (2026-12-12)

- New `output-styles/concise.md`, with `force-for-plugin: true`: concise output is now forced for the whole session whenever this plugin is enabled, not left as a suggestion the user has to opt into with `/output-style concise`. Deliberately broader than "only while the orchestrator runs" — Claude Code has no finer-grained scoping for a forced style than the whole plugin, so installing sdd-flow means concise output everywhere in that project, including unrelated work; confirmed with the user before shipping, since it also overrides their own `/output-style` choice.

## v0.5.0 (2026-12-12)

- New `sdd_worktree_guard.py` PreToolUse hook, added to `sdd-flow-stage`, `sdd-flow-implementer` and `sdd-flow-spec-writer`: it mechanically denies an `Edit`/`MultiEdit`/`Write`/`NotebookEdit` call, or a Bash write command, whose effective location is the project's main checkout rather than the feature's own git worktree. "Never touch the main checkout" had only ever been prose in the orchestrator's dispatch instructions, enforced by nothing — unlike the stage-gating and feature-file rules, which `sdd_gate_guard.py`/`sdd_feature_guard.py` already turned into real PreToolUse denials rather than hoped-for compliance. It needs no remembered worktree path: it asks git directly whether a candidate directory's `--git-common-dir` matches the hook's own `cwd` *and* its `--git-dir` equals that common dir (the repository's first checkout, not a linked worktree), so any linked worktree of the project is allowed and only the one shared main checkout is denied.
- New `tiers.profiles.<0|1|2>.agent_effort` config key (`low`/`medium`/`high` by default for Tier 0/1/2) and a matching **Effort** rule in the orchestrator: every stage dispatch past the first (once the issue's tier is known) now passes that tier's `agent_effort` as the Agent tool's own `effort` parameter, instead of always running every stage at the model's default effort regardless of how mechanical or involved the underlying intent is. Reuses the tier profile read the orchestrator already does at other checkpoints rather than adding a new one.
- `sdd-flow-intent`'s Challenge loop now settles the intent into an explicit **What / Why / Rules / Definition of done** structure instead of a sentence plus an undifferentiated pile of Q&A. **Why** (the problem or motivation) is a new dimension — the prior 6-dimension list never asked for it. `create-issue.py` gained `--why`/`--rule`/`--done`, rendered into new `## Why`/`## Rules`/`## Definition of done` sections on the main issue, as a synthesized summary sitting alongside (not replacing) the existing round-by-round `## Open decisions` audit trail. `sdd-flow-plan`, `sdd-flow-draft` and `sdd-flow-reconcile` now read these sections too, and Checkpoint Plan shows them to the user alongside the `## Plan` block.

## v0.4.0 (2026-12-09)

- Resuming `sdd-flow` on an `sdd:follow-up` issue (a reviewer finding deferred by `create-follow-up.py`) no longer just stops with `not-sdd`. `sdd_route.py` now routes it to a fresh `sdd-flow-intent` pass, seeded with the follow-up's title and finding text as the intent — the normal Challenge loop, DDD check, complexity gate and tier classification all still run, including the usual split override if the finding covers more than one independent piece. A new `close-follow-up.py` comments `Refined into #<new issue(s)>` on the follow-up and closes it once the new main issue(s) exist, so the two stay cross-linked on GitHub ([#27](https://github.com/ghiblin/sdd-flow/issues/27)).

## v0.2.4 (2026-11-20)

- Round 2 of Plan review and Spec review now re-dispatches only the reviewer role(s) that had a blocking finding in round 1, instead of the full tier-scoped panel read fresh from `get-tier-profile` each round. A role that gave round 1 a clean bill is reviewing a diff that is, by construction, a fix for someone else's finding, so it's skipped on the re-review. Roughly halves reviewer subagent calls on a multi-round plan/spec review loop (the common case being 1-2 roles out of 3 flagging something) ([#23](https://github.com/ghiblin/sdd-flow/issues/23)).

## v0.2.3 (2026-11-20)

- `sdd-flow-intent`'s Complexity gate (step 4) now actively scans for a multi-layer/multi-service signal — an intent that names two or more layers or services as separate deliverables (e.g. "backend doesn't exist yet, plus frontend and a fake email service") — and treats it as a **default split**, instead of leaving the split judgment entirely to open-ended "does it decompose?" discretion. Root cause: a 2026-11-19 diet-pal session ran exactly this shape of intent as one monolithic Tier-2 run (~12h15m, 41 subagents, full PM/tech-lead/QA review fan-out applied twice across the whole scope) because the old wording never fired on the common case of explicitly-named separate deliverables ([#21](https://github.com/ghiblin/sdd-flow/issues/21)).

## v0.2.2 (2026-11-20)

- The orchestrator now offers to stop and print the resume command (`claude --agent sdd-flow "#<n>"`) at two more boundaries — after Checkpoint Plan's approval and after Checkpoint A's approval — not only at Checkpoint B. Previously it only ever exited at Checkpoint B or on Failure, so a Plan review loop, a Draft review loop and several Implement sub-issues could all pile into one long-lived session that kept re-paying the cache-read cost of its own growing transcript. Since `claude --agent sdd-flow "#<n>"` already resumes correctly from GitHub + worktree state (used by Checkpoint B and Failure already), this reuses the same resume path, just offered more often ([#22](https://github.com/ghiblin/sdd-flow/issues/22)).

## v0.2.1 (2026-11-18)

- New `sdd-flow-merge-pr` skill (`/sdd-flow:sdd-flow-merge-pr <worktree-name>`) wrapping `merge_pr.py`. Previously the orchestrator's final report told the user that `${CLAUDE_PLUGIN_ROOT}/scripts/merge_pr.py` "handles merge + teardown" — but that variable only resolves when Claude Code loads plugin markdown, never in the user's own shell, so there was no actual way to run it once installed as a plugin.

## v0.2.0 (2026-11-17)

New **Plan** stage and **Plan Review**, inserted between `sdd-flow-intent` and `sdd-flow-draft`, plus a backtrack path from drafting back to intent — a rework of the pipeline's front half based on real-world feedback:

- New `sdd-flow-plan` skill: writes a high-level, issue-only plan (`## Plan` block on the main issue) — approach, components, major flow, trade-offs; explicitly no Gherkin, no code, no file-level task breakdown. New `sdd:stage:planning`/`sdd:stage:plan-approved` labels, inserted before `drafting-spec` in the state machine.
- **Plan review**: the same PM/tech-lead/QA reviewer roles used for spec review now also run against the plan, tier-scoped by a new `plan_review_roles` config key (same defaults as `spec_review_roles`, independently tunable).
- **ADR check** moves from `sdd-flow-draft` to `sdd-flow-plan`, and now runs at every tier unconditionally (previously gated behind a Tier-2-only `adr_check` flag, now removed). The ADR scripts/template (`create-adr.py`, `templates/adr.md`) moved from being local to `sdd-flow-draft` to the plugin's shared `scripts/`/`templates/` directories.
- `sdd-flow-intent`'s elicitation is now an iterative **Challenge loop**: it raises one open question at a time (scope, constraints, edge cases, dependencies, non-goals, "how will we know this is done") and keeps going until a fresh pass finds nothing left to raise, instead of a single best-effort pass. Settled rounds are recorded as pre-resolved `## Open decisions` lines via a new `create-issue.py --resolved-decision` flag.
- `sdd-flow-draft` now seeds Architecture/Decisions from the already-approved plan instead of inventing them from scratch, and defines a concrete **Backtrack** test: a finding that would change the plan, invalidate an ADR, or have changed the tier ends the stage with a new `NEEDS_REPLAN` block (the orchestrator re-dispatches `sdd-flow-intent`) instead of being patched in place.
- "Approval criteria" is now explicit: the spec section's Criteria bullets support a third tag form, `[criteria: …]`, for a manual check, metric threshold, or migration-verification query — not just a BDD scenario or a named test.

## v0.1.3 (2026-11-04)

- Fix `sdd_route.py` and `sdd_check_state.py` running `gh`/their helper scripts in this script's own directory instead of the caller's working directory. As an installed plugin that directory is the marketplace cache (`~/.claude/plugins/cache/...`), not a git repo at all, so every route/state check failed with `fatal: not a git repository`. Both now inherit the caller's cwd, like every other script in `scripts/`.
- Fix the same class of bug in `merge_pr.py`: it resolved the feature's worktree, and ran every `git`/`gh` teardown command, against its own install/cache directory instead of the project's main checkout. It now finds the main checkout via `git rev-parse --git-common-dir`, the same method `sdd-flow-init` already uses, so it works correctly as an installed plugin and from inside a feature worktree.

## v0.1.2 (2026-11-04)

- New `sdd-flow` skill: a thin wrapper that dispatches the orchestrator agent via the Agent tool, so it can be launched as `/sdd-flow "<intent>"` or `/sdd-flow "#<issue>"` from inside an existing session instead of requiring a separate `claude --agent sdd-flow` terminal launch.

## v0.1.1 (2026-11-04)

- `sdd-flow-code-reviewer` now checks a project's optional `constitution.md` Simplicity section (speculative features, unrequested abstractions, reinvented stdlib/existing code), always as a `follow-up:` finding — never `blocking:` — so it can never justify dropping validation, error handling, or a spec-required edge case.

## v0.1.0 (2026-11-02)

Initial release. Ported from a project-local SDD workflow (diet-pal's `sdd-*` skills), generalized into a standalone, installable Claude Code plugin, and redesigned around three weight-class tiers so a mechanical change no longer pays feature-grade review ceremony.

- Three tiers (0 mechanical / 1 bugfix / 2 feature), classified by `scripts/tier_classifier.py` and confirmed by the user, recorded as an `sdd:tier:<n>` label.
- One shared `scripts/`/`templates/` directory (deduplicated from the per-skill copies of the source project).
- `scripts/sdd_flow_config.py`: a project-local `.claude/sdd-flow.local.md` config file, with defaults for every key and an `IMPLEMENTED` registry that fails loudly (naming the tracking issue) on an unimplemented choice instead of silently falling back.
- Red → green → optional refactor: a discretionary refactor step after green, gated by the tier profile's `refactor_step`, rerunning the build gate before it reaches review.
- The hard build-gate check (`sdd_gate_guard.py` + `gate_marker.py`'s tree-hash marker) is kept as-is on real project code, at every tier — it was never the source of the overhead this release fixes.
- Desktop/phone notifications are config-gated (`notifications.desktop`/`push`), off by default — they were a personal environment convenience, not core to the workflow.

Known gaps, tracked as issues (see `docs/config-reference.md`):
- `state_backend: local-file` — not implemented; `github-issues` is the only backend today.
- Deeper orchestrator state-machine tier-awareness (e.g. an explicit Tier-0 skip of Checkpoint A's approval question) is only partially threaded through; the review-fan-out and reviewer-role gating is fully wired, the stage-table shape is intentionally unchanged across tiers.
