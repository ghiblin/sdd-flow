---
name: sdd-flow-plan
description: Use when the sdd-flow-intent step has created the main issue and it's time to write or amend the high-level plan for that intent, before any spec text, scenarios or code exist.
---

# Spec-Anchored Plan

**Helper paths:** most scripts this skill uses are shared across the sdd-flow plugin, at `${CLAUDE_PLUGIN_ROOT}/scripts/…`. This skill's own `set-plan.py` lives at `<base>/scripts/set-plan.py`, where `<base>` is this skill's own base directory (the path on the `Base directory for this skill:` line the skill loader prints above this text) — it is specific to this skill because this is where it was first needed, not because no other skill rewrites the `## Plan` block: `sdd-flow-pr-validate` also calls it (by its path under `${CLAUDE_PLUGIN_ROOT}/skills/sdd-flow-plan/scripts/`), to record a finding it sends back for implementation.

## Overview

Writes a short, high-level plan into the main issue's `## Plan` block: the approach, which components/modules it touches, the major flow, and the key trade-offs. Explicitly **no** Gherkin scenarios, no code, and no file-level task breakdown — that detail belongs to `sdd-flow-draft` and `sdd-flow-tdd`, after the plan itself is approved. The plan lives only on the issue (it is not written into `docs/specs/`); approving it is cheap to redo and cheap to discard, which is the point — it is meant to be challenged and revised before any spec or test exists to make revising expensive.

At Tier 2 — the tier that exists specifically for "real ambiguity or a judgment call" — writing only the chosen approach's trade-offs is not enough: a documented SDD field experiment (a Spec Kit run building a geospatial data module) showed the tool's own single recommended option quietly narrowing the design space before the user ever saw the better architecture that was never framed as a first-class alternative. See **Alternatives considered** below — it is not optional at Tier 2.

Any decision in the plan that picks between viable approaches, is expensive to reverse, or crosses a module boundary gets an ADR — see **ADR check** below. This is the pipeline's primary ADR trigger point, and it runs at every tier.

A plan wide enough to decompose into independent pieces of implementation work — not wide enough to be a *separate feature* (that's `sdd-flow-intent`'s own complexity gate, step 4 there, which splits into separate main issues before this skill ever runs) — gets offered a split into tracked sub-tasks with a dependency map, each either landing straight on the feature branch or on a short-lived branch of its own. See **Size/split gate** below.

## Tier profile

Before step 1, read the main issue's `sdd:tier:<n>` label and load its profile: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sdd_flow_config.py" . get-tier-profile <n>`.

- **Tier 0** (`plan_review_roles: []`): write one short line into the `## Plan` block — what the batch changes and why it's behavior-preserving. No Plan review loop. The ADR check still runs, but a genuinely mechanical Tier-0 batch has no architecture decision to flag in practice.
- **Tier 1** (`plan_review_roles: [tech-lead]`): a short plan — the approach and its main trade-off is usually enough for a bugfix-sized change. Plan review runs with only the tech-lead role.
- **Tier 2** (`plan_review_roles: [pm, tech-lead, qa]`): the full plan — approach, components touched, major flow, trade-offs, and **Alternatives considered** (see below). All three roles review, up to two rounds.

## Steps

0. **Resolve the main issue.** `n=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-issue.py")`. If it exits non-zero, stop: the session is not on an `sdd/<n>-<slug>` branch. Tell the user to run `sdd-flow-intent` or to check out the feature branch. Read the issue with `gh issue view "$n" --json number,title,body,labels`. Check the stage note first:
   - If the stage note starts with "Approval resume", the user approved this plan. Skip straight to the approval commands at the end of step 7. Do nothing else.
   - If the stage note contains "The user requested these changes to the plan", this is a "Request changes" repeat. Before you write anything, check off the open approval line with the highest `k` as `changes requested` (see step 7). Also capture the current `## Plan` block's text now (from the `gh issue view` body you just read) — step 6 compares the revised plan against it to decide whether a new review round is needed. Then go on below, revising the plan content with the requested change.
1. From the issue body block (between `<!-- sdd:begin -->` / `<!-- sdd:end -->`), read `**Intent:**`, `**Worktree:**`, `**Branch:**`, and the `## Why`/`## Rules`/`## Definition of done` sections `sdd-flow-intent` wrote. `## Rules` names the constraints the approach must respect (don't propose an approach that violates one without flagging it as an ADR-worthy trade-off); `## Definition of done` is the shape the eventual approval criteria should take — the plan doesn't restate either, but both inform it.
2. **Always write the plan in the feature's worktree — never on the main branch or the main checkout.** The issue body's `**Worktree:**` line is the repo-relative worktree path that `sdd-flow-intent` recorded; its `**Branch:**` line is the exact branch name (`sdd/<n>-<slug>`). **REQUIRED SUB-SKILL:** use `superpowers:using-git-worktrees` to ensure that worktree exists on that branch. If it is absent, create it from the issue's **base branch** — `main`, unless the issue's `**Epic:**` line names an epic, in which case it is that epic's own branch instead (the feature builds on top of the epic, not on `main`, and later merges back into it):

   ```bash
   base_branch=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-base-branch.py" "$n")
   ```

   Create the worktree/branch from `$base_branch`, not from a hardcoded `main`. Do the rest of this skill from inside it. If this session is already confined to that worktree, just confirm the path matches. The worktree matters here only because **ADR check** below writes a tracked file (`docs/adr/`) that must land on the feature branch — the plan text itself is an issue-body edit, not a file in the checkout.
3. **Write the plan.** Compose the plan content per the tier profile above. At Tier 2, include an **Alternatives considered** subsection — see below; it is part of the plan content, not a separate step. Write it to a scratch file, then:

   ```bash
   python3 "<base>/scripts/set-plan.py" "$n" --body-file <scratch file>
   ```

   It replaces the `## Plan` block's content (everything between the `## Plan` heading and the next `#`/`##`-level heading or `<!-- sdd:end -->` — an internal `###`+ subheading inside your own plan content does not end the block early, so structure a Tier 2 plan with subheadings freely). It refuses unless the body has exactly one `## Plan` heading, re-reads the issue afterward, and exits non-zero if the block does not match what was written. A non-zero exit means stop. Do not retry blindly. Report the failure.
4. **Size/split gate** (see below) — run it against the plan content you just composed. Skipped entirely at Tier 0 (`batch_mode: true` — there is no per-task implementation pass to split).
5. **ADR check** (see below) — run it against the plan content you just composed, before step 3's write if you want the ADR reference inlined, or as a follow-up edit to the same block otherwise. Either order is fine as long as every ADR-worthy decision in the written plan carries its `(see docs/adr/ADR-NNN-<slug>.md)` reference.
6. Once the plan is written and every ADR check and Size/split gate question is settled: on a "Request changes" repeat, first compare the plan text you just wrote against the text captured in step 0 — if it is byte-identical (the requested change needed no actual edit, e.g. the plan already said what the user asked for), skip the review entirely: go straight to step 7's approval question, noting in it that no new review ran because the plan text is unchanged since it was last reviewed clean. Otherwise (a first draft, or a repeat that did change the text), end your turn with a `NEEDS_PLAN_REVIEW` block. Use the format your dispatch prompt gives. The results come back in a message starting `PLAN REVIEW RESULTS:`. Each finding is tagged `blocking:` or `follow-up:`. Fix each blocking finding (amend the plan with `set-plan.py` again) before continuing. File each follow-up finding as an issue with `create-follow-up.py`. Ask for round 2 only if round 1 had a blocking finding; never ask for round 3. After round 2, record every blocking finding that is still open as its own `## Open decisions` question, then ask the user all of them together in one `NEEDS_INPUT` — the Subagent contract's batched form, one `question:`/`options:` pair per finding — instead of a separate round trip per finding; apply every answer and amend the plan for all of them in one pass. Do not ask for the approval while a blocking finding is open. The Task Map (if any) does not go through this review loop — see **Size/split gate**.
7. **Get the approval.** Add the approval line to `## Open decisions`. Take `k` one above the highest `k` present in lines of the form `Approve the plan? (plan <k>)`, and 1 for a first plan:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/add-open-decision.py" "$n" --question "Approve the plan? (plan <k>)"
   ```

   Ask the user exactly that question. Under the `sdd` orchestrator, end your turn with a `NEEDS_INPUT` for it, as your dispatch prompt describes. The orchestrator shows the user the `## Plan` block and any new `docs/adr/*.md` files before it relays the question. A "Request changes" answer repeats from step 0's second case. After the user approves, check the line off and set the stage:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" "$n" --question "Approve the plan? (plan <k>)" --resolved-as "approved"
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/set-stage.py" "$n" plan-approved
   ```

   The script refuses unless the highest-numbered approval line is checked `yes` or `approved`. Never check it off before the user answers, and never write an approval the user did not give. It re-reads the issue afterward; a non-zero exit means the approval, the label or the body did not land. Stop. Do not retry blindly. Report the failure.

## Alternatives considered

At Tier 2 only (skip entirely at Tier 0/1 — a mechanical batch or a narrow bugfix has no real design space to survey). Before writing the plan's trade-offs for the approach you're about to recommend, name at least one other approach you seriously considered and rejected, and why — not a strawman, and not merely "do nothing." This is cheap (one short paragraph) and closes a concrete failure mode: a single recommended option, even one whose own trade-offs are stated honestly, can still narrow the design space before the user ever sees the road not taken, especially when an earlier constraint (a constitution rule, an early scope assumption) has already quietly tilted which option looks easiest.

- Write it as its own subsection inside the `## Plan` block: `**Alternatives considered:** <alternative> — rejected because <reason>.` One bullet per alternative; most plans need only one.
- A rejection reason tied to ease-of-implementation alone ("it's already in the standard library," "it needs no new dependency") is worth a second look before you write it down — that is exactly the kind of reasoning that can be a symptom of an early constraint doing the deciding rather than the problem's actual shape. If that is the real reason, say so plainly rather than dressing it up as a technical rejection; the reviewer roles and the user can then judge the trade-off themselves instead of being told it was already settled.
- This subsection is not an invitation to pad the plan with speculative options nobody would actually choose. If there genuinely was no other viable approach, say that in one sentence instead of inventing a strawman to reject.

## Size/split gate

Skipped entirely when the tier profile's `batch_mode` is `true` (Tier 0 — the whole intent is one batch commit; there is no per-task implementation pass to split). Distinct from `sdd-flow-intent`'s own complexity gate (its step 4): that gate decides whether something is independent enough to be a **separate main issue**, with its own worktree, spec and tier — it runs first, before this skill is ever dispatched. This gate never creates another issue. It stays inside the one issue/spec/tier already settled; it only decides how the implementation pass that follows (`sdd-flow-tdd`) breaks the work into tracked, ordered sub-tasks.

1. Scan the plan you just composed for a split signal: it names **3 or more** distinct components/modules as separate pieces of work, or it decomposes into pieces that touch disjoint files/data and could plausibly be built and reviewed apart from each other. This is a judgment call on the plan's own content, the same way `sdd-flow-intent`'s multi-layer heuristic is — don't wait for the split to be "independently obvious."
2. No signal found → continue straight to the ADR check. No Task Map is written; nothing else in this section applies.
3. Signal found → `NEEDS_INPUT`: "This plan touches `<N>` independent pieces — split the implementation into sub-tasks within this issue?", options `Split` (recommended) / `Keep as one`.
4. `Keep as one` → continue straight to the ADR check, same as no signal.
5. `Split` → draft the task list, covering the whole plan with no gaps and no overlaps:
   - Each task gets a short local id (`T1`, `T2`, …), a one-line title, and a `depends on` list taken from the plan's own stated order or data flow — never guessed. Two tasks with no dependency edge between them are the parallel-safe pairs (recorded for the user's own judgment; this pipeline still runs `sdd-flow-tdd` on them one at a time, never concurrently).
   - Each task's `branch` defaults to `shared` (its commits land straight on the feature branch, exactly like an unsplit plan today). Propose `dedicated:sdd/<n>-<task-slug>` only when the task has no dependency edge to or from any other not-yet-done task **and** touches a disjoint set of files/components — i.e. it is genuinely independent enough that isolating its history is worth the extra merge-back step `sdd-flow-tdd` will do for it.
   - Write it:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/set-task-map.py" "$n" \
       --task "T1: <title> (branch: shared; depends on: none)" \
       --task "T2: <title> (branch: dedicated:sdd/<n>-<task-slug>; depends on: T1)"
     ```

     Repeat `--task` once per task, in declaration order — `depends on` may only name an **earlier** `--task`'s id. The script refuses a shape error (duplicate id, bad branch field, a forward reference) before any `gh` call, refuses unless the body has at most one `## Task Map` heading and exactly one `## Open decisions` heading, inserts the section right before `## Open decisions` if none exists yet (or replaces an existing one wholesale, for a "Request changes" repeat), re-reads the issue afterward, and exits non-zero if it does not match what was written. A non-zero exit means stop. Do not retry blindly. Report the failure.
   - Ask **one** approval question, the same pattern as the plan's own approval:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/add-open-decision.py" "$n" --question "Approve this task split? (tasks <k>)"
     ```

     Take `k` one above the highest `k` present in lines of the form `Approve this task split? (tasks <k>)`, and 1 for a first split. Ask the user exactly that question, showing the task table in the question text (this block is not shown specially by the orchestrator, unlike the final plan approval — put the table in the `NEEDS_INPUT` itself). Under the `sdd` orchestrator, end your turn with a `NEEDS_INPUT` for it.
   - `Request changes` → redraft the task list from this same step 5 with the requested change, and ask again with the next `k`. `Approve` → check the line off:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" "$n" --question "Approve this task split? (tasks <k>)" --resolved-as "approved"
     ```

     Then continue straight to the ADR check.
6. The Task Map does **not** go through pm/tech-lead/qa Plan Review (step 6) — it gets its own direct user decision instead, the same way an ADR-worthy decision already bypasses Plan Review. `sdd-flow-tdd` creates the real sub-issues from the Task Map later, one at a time in dependency order, and links/checks each task's line as it goes (`link-task.py`/`check-task.py`). `sdd-flow-reconcile` and `sdd-flow-pr-validate` both refuse to let the stage advance past `implementing` until `validate-tasks.py` confirms every task is closed and, for a dedicated branch, merged back — see `sdd-flow-validate-tasks`.

## ADR check

Runs at **every tier**, unconditionally — not gated by any tier-profile flag. For each decision the plan states, ask: does it pick between two or more viable approaches, is it expensive to reverse, or does it affect more than this module? A narrow implementation detail ("retry three times") is not ADR-worthy; "use a router instead of a DAG for dispatch" is. Check each decision once, as you compose it — do not batch every decision in the plan into one pass at the end.

- For a flagged decision, add an `## Open decisions` question before writing it into the plan:

  ```bash
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/add-open-decision.py" "$n" --question "Record '<decision text>' as an ADR?"
  ```

  One question per flagged decision — never one question covering several decisions at once.
- Ask the user exactly that question. Do not write the decision into the plan, and do not create the ADR, before the user answers. Under the `sdd` orchestrator, end your turn with a `NEEDS_INPUT` for it.
- On yes, check the line off and create the ADR, in that order:

  ```bash
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" "$n" --question "Record '<decision text>' as an ADR?" --resolved-as "yes (user, <date>)"
  path=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/create-adr.py" \
      --title "<short decision title>" --context "<why this came up>" \
      --decision "<decision text>" --consequences "<what this rules in or out>")
  ```

  `create-adr.py` numbers the file from what is already in `docs/adr/`, writes `docs/adr/ADR-NNN-<slug>.md`, and appends a row to `docs/adr/README.md`. It never shells out to any other command. A non-zero exit means the ADR or its README row did not land. Stop. Do not retry blindly. Report the failure.
- Write the plan's mention of the decision with a trailing reference to the path `create-adr.py` printed: `<decision text> (see docs/adr/ADR-NNN-<slug>.md)`.
- Commit the new ADR file and README row on the feature branch: `git add docs/adr && git commit -m "docs: record ADR-NNN-<slug> (#<n>)"`. This is the only git commit this skill makes — the plan text itself is an issue-body edit via `set-plan.py`, not a tracked file.
- On no, check the line off with `--resolved-as "no (user, <date>)"`, and write the decision into the plan with no ADR reference.
- Never run `create-adr.py` without an explicit yes on the matching open-decision line.

## Common Mistakes

- Writing Gherkin scenarios, a file-level task breakdown, or implementation-level code into the `## Plan` block. That is `sdd-flow-draft`'s and `sdd-flow-tdd`'s job, after this plan is approved.
- Writing the plan into `docs/specs/` instead of the issue's `## Plan` block. The plan is deliberately cheap to discard; a spec file is not.
- Skipping the ADR check because the tier profile looks Tier-0/1-shaped. The check runs at every tier; it simply has nothing to flag on a genuinely mechanical change.
- Batching every ADR-worthy decision in the plan into one question at the end instead of asking once per decision as it comes up.
- Writing or amending `## Plan` by hand with `perl`/`sed` instead of `set-plan.py`. A hand edit can silently corrupt non-ASCII characters elsewhere in the body, and skips the exactly-one-heading precondition and the re-read verification.
- Running the build gate here. Nothing executable changed except, possibly, a new ADR markdown file — there is no code or test for a build gate to check yet.
- Creating the worktree/branch from a hardcoded `main` instead of resolving the issue's actual base branch first — an epic-linked feature builds on its epic's branch, not `main`, and a worktree created from the wrong base diverges immediately.
- Confusing the Size/split gate with `sdd-flow-intent`'s complexity gate. This one never creates a second main issue, worktree or spec file — it stays inside the one already settled and only shapes how `sdd-flow-tdd` breaks the implementation into sub-tasks.
- Guessing a task's `depends on` instead of reading it off the plan's own stated order or data flow, or defaulting every task to `dedicated` "for isolation" — `shared` is the default; propose `dedicated` only for a task with no dependency edge to or from any other open task and a disjoint file set.
- Routing the Task Map approval through Plan Review, or batching it with the final `Approve the plan?` question, instead of its own direct `NEEDS_INPUT` before the ADR check.
- Requesting a full Plan Review round on a "Request changes" repeat whose `## Plan` block came out byte-identical to the version already reviewed clean. Compare first (step 6); a round that reviews nothing new is pure ceremony.
- Writing a Tier 2 plan with trade-offs for the chosen approach but no **Alternatives considered** subsection, or filling that subsection with a strawman nobody would actually pick instead of the approach you genuinely weighed against it.
- Rejecting an alternative with only "it needs a new dependency" or "the standard library already does this" as the stated reason, without checking whether that's really an argument about the problem or just an easier path the project's own constitution happened to make look cheaper.
