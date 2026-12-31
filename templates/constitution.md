# Project constitution

Read by every sdd-flow reviewer (`sdd-flow-code-reviewer`, the three spec reviewer roles, and `sdd-flow-reviewer-generic` at Tier 1) and by the implementer, at every tier. Keep this file short — once it passes roughly 200 lines, move whatever can be checked mechanically into a CI check instead of adding another sentence here. A longer file costs inference budget without raising the odds an agent actually follows any single rule in it.

**Before filling this in:** a first draft needs someone who knows the architecture, not a filled-in template — a rule written by whoever happened to run `sdd-flow-init` is easy to contradict by accident the first time an agent hits a case the rule's author didn't think of.

## Precedence

- A **prohibition** ("never do X") always wins, even where the current code already does X. The code is the bug in that case, not this rule — flag the code, don't relax the rule to match it. Enforce a prohibition in CI wherever that's possible, not only in review.
- A **descriptive** rule ("this project does X this way") that disagrees with the current code loses to the code. Update this file instead of forcing new work to match a description the codebase has already moved past.

## Non-negotiables

_MUST-level rules that never get waived: tech stack, banned patterns, licensing or compliance constraints. One bullet per rule._

## Simplicity

_Checked by `sdd-flow-code-reviewer` (or `sdd-flow-reviewer-generic` at Tier 1) as a `follow-up:` finding — never `blocking:`. No speculative features, no unrequested abstractions, no reinventing the standard library or an existing in-repo utility. Simplicity is a style lens: it can never excuse a missing validation, error-handling path, or spec-required edge case — those are correctness bugs, reported as such instead._

## Conventions

_SHOULD-level house style: naming, module layout, error-handling pattern, logging. Prefer a CI check over a sentence here for anything a linter or test can actually enforce — a rule that only ever lives in this file is a rule an agent will eventually follow past the point where it stopped matching the code._
