---
name: sdd-flow-epic
description: Use before starting a multi-feature initiative under the SDD workflow — defines the epic's use cases, components and data model, identifies (links or creates) its feature issues, orders them with a dependency graph, and creates the epic's own branch. Also the re-entry point for checking an epic's progress or closing it once every linked feature is done.
argument-hint: [epic-issue-number]
---

# SDD Epic

## Overview

An epic is a **features container**: a GitHub issue (`sdd:epic`) that turns a set of concrete use cases into the components and data model they touch, the feature issues that implement them, and a dependency order between those features — plus its own **epic branch** (`sdd/epic-<n>-<slug>`, created off `main`). Every linked feature branches from the epic branch instead of `main`, and its PR merges back into the epic branch instead of `main`; the epic branch itself merges into `main` only once every linked feature issue is closed. See `README.md`'s **Epics** section for how this fits the rest of the pipeline — in short: nothing about a linked feature's own `sdd-flow-intent → sdd-flow-plan → sdd-flow-draft → sdd-flow-tdd → sdd-flow-reconcile → sdd-flow-pr-validate` pipeline changes except where its branch is based and where its PR targets, both resolved automatically (`resolve-base-branch.py`) from the `**Epic:**` line this skill writes.

This skill is **standalone** — run directly (`/sdd-flow-epic`, or `/sdd-flow-epic #<n>` to resume one), not dispatched by the `sdd` orchestrator. It talks to the user directly, the same way `sdd-flow-merge-pr`/`sdd-flow-init` do: there is no `NEEDS_INPUT`/`DONE` contract here, just ask and wait for the reply.

A single use case is a **feature**, not an epic — run `sdd-flow-intent` instead. This skill refuses to create an epic with fewer than two use cases.

## Steps

0. **Resolve which case this run is.** If the user gave an existing epic's issue number, or names one: `gh issue view <e> --json number,title,body,labels,state`. Confirm label `sdd:epic` — if missing, stop, this is not an epic issue. With no issue number given (a genuinely new epic), skip straight to step 1.

   For an existing epic, read its `## Open decisions` and (if present) `## Features` blocks, and act on the **first** case below that applies:

   a. **An unresolved use-case mapping.** `## Open decisions` has an unchecked `Use case: "<uc>" — which feature?` line. Resume at step 4 for every such line.
   b. **Every use case is mapped, but there is no `## Features` block yet.** Continue at step 5 (the dependency graph).
   c. **`## Features` exists and every linked feature issue is `CLOSED`** (check live — `gh issue view <feature> --json state` per feature, or just trust the block's own checkboxes if `set-epic-features.py` rewrote them moments ago in this same run). Continue at step 6 (close the epic).
   d. **`## Features` exists and at least one linked feature is still open.** Report which are open and which are closed, one line each, and stop — there is nothing else to do until they close. Re-run this skill later to re-check.

1. **State the epic's use cases.** Ask for, or sharpen, **two or more** concrete use cases — reject a single one (tell the user it's a feature: run `sdd-flow-intent`). Challenge loop, the same 4-bucket discipline `sdd-flow-intent` step 1 uses (What/Why/Rules/Definition of done), except **What** here is the use-case list itself, not one sentence:
   - List each use case as its own bullet, sharpened the same way a single intent sentence would be — reject a vague one, ask for its scope boundary.
   - **Why**, **Rules**: same as `sdd-flow-intent` — the motivation for the whole initiative, and any constraint/guardrail that spans its features (a cross-cutting non-functional requirement, a dependency on another team, anything the user says the epic must not touch).
   - **Definition of done**: use-case-specific criteria only — the one every epic already shares ("every linked feature issue is closed and merged into the epic branch, and the epic branch is merged into `main`") is added automatically by `create-epic-issue.py`; do not ask the user for it or repeat it yourself.
   - Raise one open question at a time, recommended answer first. Keep going until a fresh pass finds nothing left to challenge.

2. **Identify components and the data model.** For each use case, run the DDD check — `graphify query "<use case>"` / `graphify explain "<ModuleName>"`, exactly as `sdd-flow-intent` step 2 does — to find which component/module already owns it, or that none does yet. Synthesize two lists, challenging the user one question at a time only where a use case's owning component or data impact is genuinely ambiguous:
   - **Components:** one bullet per module/service a use case touches, tagged `(existing)` or `(new)`.
   - **Data model:** one bullet per entity a use case implies, stating `(new)` or `(update: <field(s)>)` for an existing one.

3. **Create the epic issue and branch.** The issue has to exist before step 4 can link anything to it.

   **Preconditions:** `gh auth status` green and a GitHub `origin`. If the first `gh` call fails on auth, stop; tell the user to run `gh auth login`.

   ```bash
   number=$(python3 "<base>/scripts/create-epic-issue.py" \
     --slug "<epic-slug>" \
     --use-case "<uc 1>" --use-case "<uc 2>" [...] \
     --why "<the Why bucket, synthesized into one line>" \
     --rule "<one Rules-bucket item>" [...] \
     --component "<module/service> (existing|new)" [...] \
     --data-model "<entity> (new|update: <field(s)>)" [...] \
     --done "<a use-case-specific verification criterion>" [...] \
     --resolved-decision "<question from a Challenge loop round> -> <the user's answer>" [...])
   ```

   It creates the issue with `sdd:epic` and `sdd:epic-stage:planning`, writes the base Definition-of-done bullet itself, and rewrites the body once with the real number in `**Branch:**`. A non-zero exit means the body or labels did not land — stop, do not retry blindly, report the failure.

   Then create and push the epic's own branch from the current `main`, from the main checkout — the epic branch never gets a worktree or a commit of its own: every linked feature's branch is based on it, and its only content ever comes from squash-merging those features' PRs into it (`sdd-flow-merge-pr`, same as a feature merging into `main`):

   ```bash
   git branch sdd/epic-<number>-<slug> main
   git push -u origin sdd/epic-<number>-<slug>
   ```

   This is the only place an epic branch is created, the same way `sdd-flow-plan` is the only place a feature branch is created.

4. **Identify the related features.** For each use case (grouping adjacent ones that are really one feature-sized piece of work — the same judgment `sdd-flow-intent`'s complexity gate makes, just made here first instead of after issue creation):
   - Look for an existing `sdd:feature` issue that already covers it: `gh issue list --label sdd:feature --search "<keywords>"`, then confirm the match with the user before linking anything. If confirmed:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/link-epic-feature.py" <e> <feature>
     ```
   - Otherwise this use case needs a **new** feature issue. Do not create it yourself — record an open question so a cleared session still tracks it:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/add-open-decision.py" <e> --question 'Use case: "<uc>" — which feature?'
     ```

     Tell the user to run, in any session:

     ```
     claude --agent sdd-flow "epic #<e>: <use-case text>"
     ```

     (or the same text via `/sdd-flow`). `sdd-flow-intent` recognizes the `epic #<e>:` prefix, strips it, runs its normal Challenge loop and tier classification on the rest, and links the new main issue to this epic itself — no separate link call needed on that side.
   - Once the user is back with a created-or-linked feature, check the matching open decision off:

     ```bash
     python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" <e> --question 'Use case: "<uc>" — which feature?' --resolved-as "linked -> #<feature> (user, <date>)"
     ```
   - If this step leaves **any** use case unresolved when the user has to stop, stop here too — do not attempt the dependency graph over a partial feature list. Re-running this skill later resumes at step 0a.

5. **Plan the dependency graph.** Reached once every use case maps to a linked feature issue. Read each linked feature's own `## Why`/`## Plan` for the data or control flow it assumes, and decide which features block which. Assign each a short local id (`F1`, `F2`, …) in an order where every `depends on` only names an **earlier** id — this rules out a cycle **by construction**, the same guarantee `sdd-flow-plan`'s own Task Map gives one level down. Two features with no edge between them are parallel-safe (worth telling the user; nothing here enforces sequencing beyond what each feature's own branch base requires).

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/sdd-flow-epic/scripts/set-epic-features.py" <e> \
     --feature "F1: #<issue> <title> (depends on: none)" \
     --feature "F2: #<issue> <title> (depends on: F1)"
   ```

   Repeat `--feature` once per linked feature, in the declared build order. The script queries each issue's live open/closed state itself and renders the checkbox accordingly — never pass a done state. It refuses a shape error (duplicate id, self-dependency, forward reference, duplicate issue) before any `gh` call, refuses unless the body has exactly one `## Features` heading, re-reads the issue afterward, and exits non-zero if the block does not match what was written. A non-zero exit means stop; do not retry blindly.

   Show the user the table and ask them to confirm the order before moving on (`Approve` / `Request changes`, the same one-question pattern `sdd-flow-plan`'s own Task Map approval uses). On a requested change, redraft and ask again.

6. **Close the epic.** Reached only once every linked feature issue is `CLOSED`. The epic branch is already up to date (every linked feature landed on it via its own `sdd-flow-merge-pr`) and already pushed — just open its own PR into `main`, from the main checkout:

   ```bash
   pr_url=$(gh pr view sdd/epic-<e>-<slug> --json url -q .url 2>/dev/null || gh pr create --base main --head sdd/epic-<e>-<slug> --title "<slug>" --body "Closes #<e>")
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/sdd-flow-epic/scripts/set-epic-stage.py" <e> ready-to-merge
   ```

   `set-epic-stage.py` itself re-checks (live, via GraphQL `subIssues`) that every linked feature is closed before it allows the move — never trust the `## Features` block's own checkboxes for this gate, only for display. A non-zero exit means at least one is still open (it names which); stop, there is nothing to retry until they close.

   Tell the user the epic is ready: take the PR number out of `$pr_url` and run `/sdd-flow:sdd-flow-merge-pr --pr <that number>` to merge it into `main` and close `#<e>` — the same command that merges any feature's PR. **Always use `--pr` for an epic, never a worktree name:** the epic branch never has a worktree (step 3 created it directly in the main checkout), and `merge_pr.py`'s positional-name form requires one. It still recognizes the `sdd/epic-<n>-<slug>` branch shape from the PR and applies the epic's own gate (`sdd:epic-stage:ready-to-merge` plus no open linked feature) instead of a feature's, and skips worktree removal since none exists.

## Common Mistakes

- Treating this as a feature-sized intent and running the single-sentence `sdd-flow-intent` Challenge loop on it — an epic needs **two or more** use cases; one use case is a feature.
- Building the dependency graph (step 5) before every use case has a linked feature (step 4) — a graph over a partial list gets reordered anyway once the rest land, so resume at step 0a/4 instead of guessing ahead.
- Creating a new feature issue directly from inside this skill instead of telling the user to run `sdd-flow-intent` with the `epic #<e>:` prefix — this skill never dispatches `sdd-flow-intent` itself (it has no Agent tool dependency, by design, to stay a plain standalone skill).
- Forgetting the base Definition-of-done bullet — `create-epic-issue.py` always adds it; don't also ask the user for it or duplicate it in `--done`.
- Writing a feature's checkbox in `## Features` by hand instead of letting `set-epic-features.py` query live state — a body edit alone cannot track whether GitHub actually closed the issue.
- Calling `set-epic-stage.py … ready-to-merge` (or telling the user to merge) while any linked feature is still open — the script itself refuses, but don't paper over that refusal by retrying blindly; find out which feature is still open and wait for it.
- Assuming `sdd-flow-merge-pr` needs a different command for an epic — it doesn't; it detects the `sdd/epic-<n>-<slug>` branch shape itself and swaps in the epic's own gate.
