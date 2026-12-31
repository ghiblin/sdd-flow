# Config reference

sdd-flow reads `.claude/sdd-flow.local.md` in the consuming project: YAML-ish frontmatter between two `---` lines, loaded by `scripts/sdd_flow_config.py`. The file is optional — every key has a default, so the plugin works with none of this present. Add it to the project's `.gitignore` (`.claude/*.local.md`), per the Claude Code plugin convention: it's a per-developer/per-project setting, not something to commit.

```yaml
---
state_backend: github-issues
tiers:
  classification: auto
  profiles:
    0: { plan_review_roles: [], spec_review_roles: [], code_review_rounds: 1, gherkin_required: false, batch_mode: true, refactor_step: false, agent_effort: low }
    1: { plan_review_roles: [tech-lead], spec_review_roles: [tech-lead], code_review_rounds: 1, gherkin_required: false, batch_mode: false, refactor_step: true, agent_effort: medium }
    2: { plan_review_roles: [pm, tech-lead, qa], spec_review_roles: [pm, tech-lead, qa], code_review_rounds: 2, gherkin_required: true, batch_mode: false, refactor_step: true, agent_effort: high }
notifications:
  desktop: false
  push: false
worktree:
  enabled: true
rules_file_glob: "*/RULES.md"
security_commands: []
---
```

## Keys

| Key | Default | Meaning |
|---|---|---|
| `state_backend` | `github-issues` | The resumable state machine backend. **Only implemented value.** `local-file` is tracked — see [Unimplemented choices](#unimplemented-choices) below. |
| `tiers.classification` | `auto` | `auto`: `sdd-flow-intent` skips the confirmation question when its classifier is confident (no ambiguity signal in its rationale) and just records the tier. `always-ask`: always ask, even when confident. |
| `tiers.profiles.<0\|1\|2>.plan_review_roles` | see table above | Which of `pm`/`tech-lead`/`qa` run in the Plan review loop (`sdd-flow-plan`, before any spec text exists). An empty list means no plan review at all (Tier 0). Independent of `spec_review_roles` — a project can tune the two gates separately, though they share the same default per tier. |
| `tiers.profiles.<0\|1\|2>.spec_review_roles` | see table above | Which of `pm`/`tech-lead`/`qa` run in the Spec review loop. An empty list means no spec review at all (Tier 0). |
| `tiers.profiles.<0\|1\|2>.code_review_rounds` | see table above | Max review rounds before an unresolved finding becomes a user decision instead of another round. Also the cap `sdd-flow-pr-validate` uses for its own independent-review rounds: past this many rounds on one issue, a nit-level finding (not a `blocking:`-tagged or otherwise correctness-affecting one) loses the "solve now" triage option — only "solve later"/"ignore" remain — so a low tier does not keep paying for another full independent-review round over a trivial fix. |
| `tiers.profiles.<0\|1\|2>.gherkin_required` | see table above | Whether `sdd-flow-draft` must write `@wip` BDD scenarios for this tier. |
| `tiers.profiles.<0\|1\|2>.batch_mode` | see table above | `true` (Tier 0 only by default): the whole intent is one unit — no per-file sub-issues, no red/green cycle. |
| `tiers.profiles.<0\|1\|2>.refactor_step` | see table above | Whether the implementer may make a discretionary refactor commit after green (Tiers 1/2; meaningless at Tier 0, which has no red/green to refactor after). |
| `tiers.profiles.<0\|1\|2>.agent_effort` | see table above | The Agent tool's `effort` for every stage subagent dispatched on an issue at this tier, once its tier is known (from `sdd-flow-plan` onward — `sdd-flow-intent`'s own first dispatch has no tier yet, so it runs at the model's default effort). One of `low`/`medium`/`high`/`xhigh`/`max`; matches a mechanical Tier 0 batch to less reasoning than a Tier 2 feature, instead of spending the same budget on both. |
| `notifications.desktop` | `false` | Run an `osascript` desktop notification on every `Notify` event. Off by default — this is an environment convenience (started life as one user's macOS/VS Code workaround for Claude Code's own notifications not reaching the desktop), not core to the workflow. |
| `notifications.push` | `false` | Call `PushNotification` on every `Notify` event (reaches a phone only while Remote Control is connected). |
| `worktree.enabled` | `true` | Whether each feature gets its own `.claude/worktrees/<slug>` worktree. There is no implemented alternative yet — see below. |
| `rules_file_glob` | `*/RULES.md` | The glob the reviewer agents use to find per-module rules files (generalized from the single-project convention of one `RULES.md` per crate/module). |
| `security_commands` | `[]` | A list of `{name, run}` shell commands (SAST, dependency audit, secret scan, ...) that `sdd-flow-tdd` and `sdd-flow-pr-validate` run on the clean tree alongside the project's own build-gate command, on every build gate invocation. A non-zero exit from any entry fails the gate the same way a failing build-gate command does; a project sets its own severity threshold via each command's own CLI flags (sdd-flow does not parse tool output). An empty list (the default) skips the step entirely — see `docs/specs/build-gate.md#security-scanning-step`. |

You can override one tier field without repeating the whole profile — the override merges over that tier's default:

```yaml
---
tiers:
  profiles:
    1: { code_review_rounds: 2 }
---
```

## Unimplemented choices

A value listed here is a real, named alternative — tracked as an issue, not a hypothetical. Selecting it raises a `ConfigError` naming the tracking issue, rather than silently falling back to the default.

| Key | Unimplemented value | Tracking issue |
|---|---|---|
| `state_backend` | `local-file` | [sdd-flow#1](https://github.com/ghiblin/sdd-flow/issues/1) — a local-file state machine for projects with no GitHub remote, or for Tier 0/1 work that doesn't want a GitHub issue at all. |

Related, not yet config-gated because it's about the orchestrator's own internal routing rather than a chosen strategy: [sdd-flow#2](https://github.com/ghiblin/sdd-flow/issues/2) — threading tier-awareness all the way through the orchestrator's state machine (Checkpoint A, the Resume table, `sdd_route.py`/`sdd_check_state.py`'s own routing logic), beyond the reviewer-role and round-cap gating v0.1.0 already does.

Also related, not yet config-gated because no config key exists for it yet: [sdd-flow#39](https://github.com/ghiblin/sdd-flow/issues/39) — an optional Proof-Driven-Development step (formal verification via a tool such as [pdd-kit](https://github.com/githubnext/pdd-kit)) for a small, reviewer-nominated set of pure, high-stakes Tier 2 rules, after `sdd-flow-tdd`'s red/green. Deliberately not adopted outright: the verifiers involved cover only a handful of languages (no Python yet as of December 2026), the tooling is an early research prototype with no stable cost profile, and it proves code matches an approved rule, not that the rule itself is complete — work sdd-flow's own spec review and spec linter already do. The cheaper pieces of the same idea (a boundary-value question in `sdd-flow-intent`'s Challenge loop, and a trust-list section in `sdd-flow-pr-validate`'s spec-conformance output) are adopted already, without taking a dependency on the tool — see those skills.

## Adding a new unimplemented-but-tracked choice

When you want to document a planned alternative without building it yet: add it to `IMPLEMENTED` in `scripts/sdd_flow_config.py` with the tracking-issue URL as its value (not `None` — `None` means "implemented, pick me"), file the issue, and add a row to the table above. `load()` will then reject that value with the issue link instead of ever silently no-op'ing it.
