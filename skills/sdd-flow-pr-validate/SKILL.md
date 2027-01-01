---
name: sdd-flow-pr-validate
description: Use when sdd-flow-reconcile has marked a feature complete and it's time to validate before opening or merging a pull request.
---

# Spec-Anchored PR Validate

**Helper paths:** every script and template this skill uses is shared across the sdd-flow plugin, at `${CLAUDE_PLUGIN_ROOT}/scripts/…` and `${CLAUDE_PLUGIN_ROOT}/templates/…`. `${CLAUDE_PLUGIN_ROOT}` is the plugin's own install directory, set by the Claude Code plugin runtime; it resolves the same way regardless of where the plugin is installed.

## Overview
Final gate before PR: confirms the loop actually reached completion (not just "probably done"), re-runs the project's own governance checks, then gets the branch reviewed by **independent subagents** — never by the agent that wrote the code.

**This skill never changes code, the spec, or any other tracked file, and it never decides a finding's fate on its own.** Every finding — a governance violation this skill's own checks turn up in step 3, or a reviewer finding from step 4 — gets triaged by the user, one at a time, into exactly one of three outcomes: **solve now** (sent back to `sdd-flow-tdd` as a real red-green fix, recorded in the plan), **solve later** (filed as a standalone `sdd:follow-up` issue), or **ignore** (recorded and dropped). A feature reaches `verified` only when both reviews came back clean, or every finding they raised was triaged to "solve later" or "ignore" — never by this skill fixing something itself and calling it done.

**Violating the letter of this gate is violating its spirit.** Your own read of the diff is not a review, and fixing a finding yourself — however small — is not triage.

## Steps

1. Resolve the main issue: `n=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-issue.py")`. On a non-zero exit, stop. Tell the user to run `sdd-flow-intent` or to check out the feature branch. Resolve its base branch too — `main`, unless the issue's `**Epic:**` line names an epic, in which case it is that epic's own branch: `base_branch=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/resolve-base-branch.py" "$n")`. Steps 4 and 7 below diff and open the PR against `$base_branch`, never a hardcoded `main`. Read `gh issue view "$n" --json labels,body` and the sub-issue summary:

   ```bash
   summary=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sub-issues-summary.py" "$n") || { echo "sub-issue summary failed" >&2; exit 1; }
   read completed total <<< "$summary"; [ -n "$completed" ] && [ -n "$total" ] || { echo "empty sub-issue summary" >&2; exit 1; }
   ```

   It prints `<completed> <total>` from the GraphQL `subIssuesSummary` and is read-only. Never read it through a process substitution that drops the exit status. A failed read leaves both values empty. Empty equals empty, so the `completed == total` check below would wrongly pass. A failed or empty summary is a stop, not a pass. The helpers are stdlib Python scripts in `${CLAUDE_PLUGIN_ROOT}/scripts/`; their tests run with `python3 -m unittest discover -s "${CLAUDE_PLUGIN_ROOT}/scripts"`. Keep dollar-plus-digit positional tokens (perl/shell capture references) out of this file: the skill loader substitutes the skill's arguments into them.

   **Refuse to proceed** — send it back to `sdd-flow-reconcile` — unless **all** of:
   - the label is `sdd:stage:complete`;
   - `completed == total` (with `total == 0` also acceptable);
   - the `## Open decisions` block has no unchecked `- [ ]` box (a lone `- [ ] _none_` is fine);
   - `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate-tasks.py" "$n"` exits 0 — no Task Map at all (`sdd-flow-plan` never split this feature), or every task closed and, for a dedicated branch, merged back into the feature branch. `sdd-flow-reconcile` is expected to have already caught this at step 5, but Checkpoint B or a direct resume can reach this skill without going through reconcile again, so it is checked here too.
2. Locate the project's build-gate command from its governance docs (e.g. a "Build gate" line in `constitution.md`/`rules.md`/`CLAUDE.md`). If none is documented, ask the user once for the command and suggest they add it to the project's docs.
3. Run that build-gate command on a clean tree, after the last commit. Use the project's gate script if its docs name one (for example `scripts/check.sh`). On a pass from a clean tree, that script can write the gate marker `git rev-parse --git-path sdd-gate/<tree>`. Right after the build-gate command passes, run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/run_security_commands.py"` on the same clean tree — every build gate invocation runs it. Each configured `security_commands` entry's own exit code is its pass/fail signal; a non-zero exit fails the gate the same way a failing build-gate command does. On an all-zero-exit pass with the tree still clean on the same `HEAD^{tree}`, it writes the security marker at `sdd-security/<tree>`, alongside the gate marker. Step 6 needs both markers on `HEAD^{tree}` whenever `security_commands` is non-empty: under the SDD agents a hook denies `set-stage.py "$n" verified` without them. **A build-gate or security-command failure here is a stop, not something this skill works around:** every sub-issue's own gate already had to be green before it closed, so a failure on this tree is an anomaly. Report it to the user and stop; do not attempt a fix.

   These checks are **hard blockers** — the project's own governance, not reviewer opinion, so there is no "ignore" option for them. But this skill cannot clear one itself:
   - Search the project's BDD feature files, if it has them, for a `@wip` tag (`git grep -n '@wip'` limited to those files). The build gate skips `@wip` scenarios, so a green gate does not show them. Each `@wip` tag still on the branch means a drafted scenario was never implemented.
   - If the project has a spec linter (for example `scripts/check_spec_lint.py`), run it with `--resolve-tests` (`python3 scripts/check_spec_lint.py --resolve-tests`). The build gate checks only the shape of a `[test: …]` tag; this run checks that the named test exists. Each violation it prints means a spec clause has no real test behind it.

   Collect every `@wip` tag and every spec-lint violation found. If there is at least one, **do not run step 4.** Instead, follow **Sending work back for implementation** below, once, with every one of them as its own item — batch them all into that one pass instead of looping back and forth. Then end this run (see that section for the exact `DONE` shape) — do not continue to step 4, 5, 6 or 7 this time.

   With none found, the project may have a graph refresh script (for example `scripts/graphify_refresh.py`). If so, run `python3 scripts/graphify_refresh.py --full`. The review in step 4 then reads every source directory.
4. **REQUIRED: independent review by subagents.** Launch both reviews below, in parallel, in one message, exactly **once** per run of this skill — there is no re-review loop here, because this skill never produces a fix of its own to re-check. Both review the whole branch diff against `$base_branch` (`git diff $base_branch...HEAD` — `main`, or the linked epic's own branch), not just the latest commit.
   - **Code review** — invoke the `code-review` skill. Set its target to the open PR number, or to the branch `sdd/<n>-<slug>` if no PR exists yet. It runs as a forked subagent and hunts correctness bugs. **Never pass `--fix` or `--comment` here** — this skill only ever reads a review's output, it does not let one touch the branch or the PR.
   - **Spec-conformance review** — dispatch a fresh `sdd-flow-code-reviewer` subagent with the Agent tool (`subagent_type: "sdd-flow-code-reviewer"`). It is a read-only reviewer agent that the project defines in `.claude/agents/sdd-flow-code-reviewer.md`. If the project has no `sdd-flow-code-reviewer` agent, dispatch a fresh `general-purpose` subagent, with `model: "sonnet"` (a checklist comparison doesn't need the top model). Its prompt has these parts, in order:
     1. Role: "You are reviewing branch `sdd/<n>-<slug>` for conformance. You did not write this code. Report findings only; do not edit files, except the one findings file below."
     2. Inputs: the branch name, `git diff $base_branch...HEAD`, the touched spec section(s) (the `**Spec files:**` paths) and the findings path (see **Findings in files**). If the project has them, also include the touched modules' rules files (e.g. a per-module `RULES.md`). If it has one, also include the project's constitution/non-negotiables (e.g. `constitution.md`).
     3. Checks: each behaviour in the touched spec section has an implementation **and** an executable BDD scenario in the project's tests. No behaviour is implemented that the spec doesn't describe. No blocklist item from a touched rules file is used (if the project has them). No constitution non-negotiable is violated (if the project has one). Also compile a trust list: every external dependency the touched behaviour relies on — database state, a network or third-party call, the system clock, the filesystem, injected config — that this diff's own tests don't exercise directly (mocked, stubbed, or simply assumed correct).
     4. Red check: read each `test:` red commit of each sub-issue (its subject ends with `(#<child>)`). Report a weak or fake red as its own finding, tagged `weak-red:`. A weak or fake red is a test that cannot fail, or a test that fails for an unrelated reason.
     5. Output: the findings go to the findings file below. Each finding has `file:line`, the rule or spec clause broken, a concrete failure scenario, and a `blocking:`/`follow-up:`/`weak-red:` tag. The reply is one line, `<N> findings -> <path>`, or `NONE`. Append one more section to the same findings file, headed `## Trust list` — one bullet per dependency identified above, `<dependency> — <the test that exercises it, or "no test — relies on <assumption>">`. This section is informational, never triaged: no `blocking:`/`follow-up:`/`weak-red:` tag, and it does not count toward `<N> findings`.

   **Findings in files.** Each review writes its findings to a file in `$(git rev-parse --git-path sdd-reviews)`. That is the per-worktree git directory, so no commit holds the files. A file is named `<n>-r<round>-<code-review|spec-conformance>.txt`, where `<n>` is the number of the main issue and `<round>` is one more than however many `<n>-r*-<same kind>.txt` files are already there — this run's reviews are a fresh pass, never a re-review of a round already on disk. Give the path in the prompt of the review. The conformance reviewer creates the directory with `mkdir -p`, writes the file and returns one line, `<N> findings -> <path>`, or `NONE`. The `code-review` skill does not write a file. Outside the orchestrator, the agent that ran it writes the code-review findings file. It first creates the directory with `mkdir -p`. Triage (step 5) reads a findings file only by line range (`sed -n`, `grep -n`), never the whole of a large file.

   Wait for **both** results. Never predict, summarize ahead of, or assume a pending result.

   **Round cap.** This run's round number is one more than however many `<n>-r*-code-review.txt` files are already in `$(git rev-parse --git-path sdd-reviews)` (the same count **Findings in files** above uses to name this round's own files) — or, if you are the fresh subagent an orchestrator dispatched to start at step 5 after **Independent reviews**, the round number its stage note already gave you; either way step 5 uses the same number. Read the issue's `sdd:tier:<n>` label and its tier profile: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sdd_flow_config.py" . get-tier-profile <n>`; its `code_review_rounds` is the cap (Tier 0/1: 1; Tier 2: 2 by default). At or under the cap, step 5 offers every finding the normal three options. Once this run's round number is **greater** than the cap, step 5 drops **Solve now** for a nit-level finding (tagged `nit`, or a severity-less finding the reviewer itself called a nit/stale-comment/wording issue — never for a `blocking:`-tagged or otherwise correctness-affecting finding, which keeps all three options at any round). The point is to stop a low tier from paying for another full independent-review round over a trivial fix indefinitely — not to ever skip reviewing a real bug.

   If the Agent tool or the `code-review` skill is unavailable in this session, **stop**: tell the user which one is missing. Do not replace it with your own review. **Exception — orchestrator subagent:** do not stop if your dispatch prompt gives a `NEEDS_REVIEWS` block format. Instead, end your turn with a `NEEDS_REVIEWS` block, in the format your dispatch prompt gives. List the branch, the diff range, the touched spec sections, the touched rules files and the constitution. List each only if the project has it. The orchestrator runs the reviews as independent subagents. It sends the one-line results and the findings paths to a fresh subagent. A `NEEDS_REVIEWS` block ends your turn, and that subagent is not resumed. The fresh subagent starts at step 5 (see below).
5. **Triage every finding** from both reviews — if neither has one, skip straight to step 6. The spec-conformance file's `## Trust list` section, if present, is not a finding: skip it here, and carry it into the audit trail below instead, for the human merging the PR to read. For each finding, in the order its findings file gives:
   1. Read it (by line range). Record a question in the main issue's `## Open decisions` block, so a cleared session sees it:

      ```bash
      python3 "${CLAUDE_PLUGIN_ROOT}/scripts/add-open-decision.py" "$n" --question "<file:line> — <one-line summary of the finding>?"
      ```
   2. Ask the user exactly that question. Under the `sdd` orchestrator, end your turn with a `NEEDS_INPUT` for it, as your dispatch prompt describes. At or under the **Round cap** (step 4), offer exactly three options: **Solve now**, **Solve later (follow-up issue)**, **Ignore**. Past the cap, a nit-level finding (see **Round cap**) offers only **Solve later** / **Ignore** — no **Solve now** — so a low tier does not spin up yet another independent-review round over a trivial fix; a `blocking:`-tagged or otherwise correctness-affecting finding still offers all three at any round. Recommend (list first) whichever fits the finding's own tag: `blocking:` → Solve now; `follow-up:` → Solve later; `weak-red:` → Ignore (today's default treatment for a weak/fake red — it needs no fix before `verified`, but the user still gets the final say). A plain finding with no tag (e.g. from the `code-review` skill) gets no particular recommendation beyond listing Solve now first (or Solve later first, past the cap, for a nit).
   3. Apply the answer:
      - **Solve now:** record it (which finding, which `NEEDS_INPUT`'s question text, and whether it is nit-level) and move on. Do **not** create its sub-issue yet, and do not check its `## Open decisions` line off yet — that happens once, for every "solve now" finding together, in **Sending work back for implementation** below, after this whole loop finishes.
      - **Solve later:** file one follow-up issue now. Read the finding by line range; it can have more than one line. Write its title (`file:line` and the rule) and its full text to two files, each with a quoted heredoc (`<<'EOF'`). Then run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/create-follow-up.py" "$n" --title "$(cat <title file>)" --finding "$(cat <finding file>)"`. Do not paste the title or the finding into the command. A backtick or a dollar sign in them is shell syntax. Check the line off now:

        ```bash
        python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" "$n" --question "<the same question text>" --resolved-as "solve later -> #<follow-up issue> (user, <date>)"
        ```
      - **Ignore:** check the line off now, the same way, with `--resolved-as "ignored (user, <date>)"`. Nothing else happens to this finding.
   4. Move to the next finding. One `NEEDS_INPUT` per finding — never batch several findings into one question.

   **Stopping mid-triage.** If the user's answer to a `NEEDS_INPUT` is "stop" rather than one of the three options (free text, not a fourth menu choice — never offer it alongside solve now/solve later/ignore), leave every finding from here on untriaged (open `## Open decisions` lines stay open), post the audit trail for whatever was triaged so far, and end the run:

   ```
   DONE
   summary: validation stopped mid-triage by the user
   stage label: sdd:stage:complete
   issue: #<n>   branch: <branch>   worktree: <absolute path>
   open sub-issues: none
   outcome: stopped by the user
   ```

   The stage stays `complete`, not `verified` — a resume starts this skill over from step 1.

   Once every finding is triaged: if at least one was **Solve now**, run the single **Sending work back for implementation** pass now — it creates one sub-issue per such finding, checks off each of their `## Open decisions` lines, writes the one Plan amendment covering all of them, posts the audit trail (its own step there, covering every review and every finding here, not just the ones it sends back), sets the stage and ends the run. Do not continue to step 6 or 7 this run. With none triaged "solve now," post the audit trail now, then continue to step 6.

   **Audit trail:** `gh issue comment "$n" --body-file <file>`. One line per review that ran this pass: which review, clean or N findings. One line per finding triaged above: `file:line` — solve now (`#<sub-issue>`) / solve later (`#<follow-up issue>`) / ignored. If the spec-conformance file has a `## Trust list` section, add one more line noting it exists and its path — for the human to read before merging, not for triage.
6. Move the issue to stage `verified`. Only reached when step 3 found no hard blocker and step 5 triaged every finding to "solve later" or "ignore" (or there were none). If the project has a merge / worktree-teardown script, it treats `verified` as its precondition. Skipping this step blocks that script:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/set-stage.py" "$n" verified
   ```

   It swaps every other `sdd:stage:*` label for `sdd:stage:verified` and rewrites the `**Stage:**` body line to match. It reads and writes UTF-8 and refuses to write an empty body. Then it re-reads the issue. A non-zero exit means the label or the body did not land as intended. Stop. Do not retry blindly. Report the failure. Never hand-edit the body with `perl`/`sed`: either can silently corrupt non-ASCII characters elsewhere in the body.
7. Push the branch and make sure a PR exists: `gh pr view` it, or create it with `gh pr create --base "$base_branch"`. The PR body must contain `Closes #<n>` so the main issue closes on merge. An epic-linked feature's PR targets its epic branch, not `main` — the epic branch only merges to `main` once `sdd-flow-epic` confirms every linked feature is closed (see that skill).

## Sending work back for implementation

Used by step 3 (a hard blocker — every batched item here is a `@wip` tag or a spec-lint violation) and step 5 (every finding the user triaged **Solve now**, once the whole triage loop is done). Either way, this skill makes **no code or spec-file change** of its own; it only opens the tracked work and lets `sdd-flow-tdd` do the fix under its usual red-green discipline.

1. **Group this pass's items first.** A hard-blocker (step 3's call) and any "solve now" finding tagged `blocking:` or otherwise correctness-affecting each get their own sub-issue, one each — isolate a real behavior fix so `sdd-flow-tdd`'s red-green proves that one fix alone, nothing else. But two or more "solve now" findings from this same pass that are all nit-level (see **Round cap**) get bundled into **one** sub-issue together: a nit has no behavior for a red-green test to isolate, so one implementer pass covering all of them pays the sub-issue/review/reconcile ceremony once instead of once per nit. A single nit-level finding with nothing to bundle it with still gets its own sub-issue, same as before.

   For each non-nit item, or each bundle of nit-level items, create one `sdd:task` sub-issue, nested under the main issue:

   ```bash
   child=$(python3 "${CLAUDE_PLUGIN_ROOT}/scripts/create-sub-issue.py" "$n" --title "<file:line> — <one-line description>" [--needs-spec])
   ```

   Title a non-bundled item from the finding's own `file:line` and summary — specific enough that `sdd-flow-tdd` can start from the title alone. Title a bundle from every item in it, e.g. `<N> nit fixes: file:line, file:line, …` — still specific enough to start from the title alone. Add `--needs-spec` only when the fix would add or change behaviour that the spec section does not already describe (for example, a spec-conformance finding about undescribed behaviour); a straightforward correctness bug fix needs no spec change, so it gets a plain sub-issue. A non-zero exit naming a child means the child exists but is not nested — report the un-nested child rather than dropping it. For each step-5 "solve now" finding this sub-issue covers (one, or every item of a bundle), immediately check its `## Open decisions` line off once the sub-issue number is known:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check-open-decision.py" "$n" --question "<that finding's question text>" --resolved-as "solve now -> #<child> (user, <date>)"
   ```

   For a bundled item, run that command once per item in the bundle, all against the same `#<child>`.
2. Amend the `## Plan` block once, covering every item this pass is sending back together — never once per item. Read the current block (`gh issue view "$n" --json body`, the text between the `## Plan` heading and the next heading or `<!-- sdd:end -->`), append a short subsection naming each item and its new sub-issue, and write it back:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/skills/sdd-flow-plan/scripts/set-plan.py" "$n" --body-file <scratch file with the old content plus the new subsection>
   ```

   It replaces the whole `## Plan` block with exactly what you give it, refuses unless the body has exactly one `## Plan` heading, re-reads the issue afterward, and exits non-zero if the block does not match what was written. A non-zero exit means stop. Do not retry blindly. Report the failure. This script is `sdd-flow-plan`'s own — the only one that rewrites `## Plan` — reached here by its path under `${CLAUDE_PLUGIN_ROOT}/skills/`, not the shared `scripts/` directory.
3. Decide the stage, exactly the way `sdd-flow-reconcile` step 5 does: `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/needs-spec.py" "$n"`. If it prints any sub-issue (one of this pass's own sub-issues carried `--needs-spec`), move the issue to `drafting-spec` instead of `implementing` — `sdd-flow-draft` has to write that behaviour into the spec before `sdd-flow-tdd` can touch it:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/set-stage.py" "$n" <drafting-spec|implementing>
   ```

   Both are allowed straight from `complete` (where this skill always starts). It swaps the label and the `**Stage:**` line and re-reads the issue to confirm. A non-zero exit means stop. Do not retry blindly. Report the failure.
4. Post the audit trail on the main issue: `gh issue comment "$n" --body-file <file>`. This is the only audit-trail post for this pass — step 5 does not post its own when it calls in here.
   - **Called from step 3** (a hard blocker, before any review ran): one line per item just sent back — `file:line` — sent back (`#<sub-issue>`). No review lines; step 4's reviews never ran this pass.
   - **Called from step 5** (after the full triage loop): one line per review from step 4 (which review, clean or N findings), then one line per finding triaged in step 5 — `file:line` — solve now (`#<sub-issue>`, the number just created above) / solve later (`#<follow-up issue>`) / ignored.
5. End the run:

   ```
   DONE
   summary: <what was sent back, 1-3 lines>
   stage label: <sdd:stage:drafting-spec | sdd:stage:implementing, whichever step 3 chose>
   issue: #<n>   branch: <branch>   worktree: <absolute path>
   open sub-issues: <#numbers and titles just created>
   outcome: sent back for implementation
   ```

   Tell the user the next stage is `sdd-flow-draft` (only if any sub-issue needed it) then `sdd-flow-tdd` for the new sub-issue(s), then `sdd-flow-reconcile`, then `sdd-flow-pr-validate` again — this time reviewing the fix commits along with everything already on the branch, which is how a fix actually gets checked, instead of a same-session re-review of a change this skill never made.

## Red Flags — STOP, you are skipping the review gate

| Thought | Reality |
|---|---|
| "I wrote it and I've read the diff — that's a review." | The author can't see their own blind spots. Only a subagent review counts. |
| "The build gate is green, so a review is redundant." | Tests only cover what someone thought to test. The review looks for what they didn't. |
| "The diff is tiny / just docs / just a fix." | Every branch gets both reviews. Size is not an exemption. |
| "That finding is minor, I'll just fix it myself, it's a one-liner." | This skill makes no code change, ever — not even a one-liner. "Solve now" sends it to `sdd-flow-tdd`; there's no fourth option where you touch the file. |
| "The finding's minor, I'll mark it ignored without asking." | Every finding gets its own `NEEDS_INPUT`. The user picks solve now / solve later / ignore — never this skill. |
| "The review is still running; I'll mark `verified` now." | `verified` comes after both results are in and every finding is triaged to solve later or ignore (or there are none left unsolved). |
| "The subagent tool isn't here, so I'll review it myself." | Stop and tell the user — or, as an `sdd` orchestrator subagent, return `NEEDS_REVIEWS`. A self-review is not a substitute. |
| "A `@wip` tag/lint violation is basically a reviewer finding, I can offer to ignore it." | Governance hard blockers have no "ignore" — they always route to **Sending work back for implementation**. |

## Common Mistakes
- Committing a fix for a finding, however small, instead of creating a sub-issue and sending it back to `sdd-flow-tdd`. This skill has no `git commit` of its own anywhere in it.
- Running the build gate before checking the main issue's state. A green build gate on an incomplete feature is not readiness.
- Reading the wrong issue because the branch isn't `sdd/<n>-<slug>` — if `n` comes back empty, stop; do not guess an issue number.
- Reviewing only the last commit instead of `$base_branch...HEAD`: bugs from earlier tasks on the branch go unseen.
- Diffing or opening the PR against a hardcoded `main` instead of `$base_branch` — an epic-linked feature's real base is its epic's branch, and a diff against `main` there would also show every already-merged sibling feature's commits as if they were new.
- Passing `--fix` or `--comment` to the `code-review` skill. This skill only reads a review's output.
- Batching several findings into one `NEEDS_INPUT`, or deciding a finding's fate without asking, because the answer "seemed obvious."
- Writing the plan amendment more than once in a pass — one `set-plan.py` rewrite covers every "solve now" finding of that pass together, even though each one still gets its own checked-off `## Open decisions` line. Nit-level findings may share one sub-issue (see **Sending work back for implementation** step 1); a `blocking:`-tagged or otherwise correctness-affecting finding never does — it always gets its own.
- Swapping the label to `sdd:stage:verified` with an untriaged finding, a hard blocker, or a "solve now" item still open. Then nothing downstream can tell this feature passed validation, and worktree teardown tooling will refuse to run.
- Trusting `completed == total` alone as proof the feature is done, skipping `validate-tasks.py`. A split feature can have every sub-issue closed while a dedicated branch was never actually merged into the feature branch — the code genuinely isn't on the PR's diff yet.
