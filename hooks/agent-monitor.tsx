import { atom, read, update } from 'claude-code'
import type { AgentInfo, Register } from 'claude-code'

const PANE = 'sdd-flow-agents'

const totals = atom(
  { plugin: 'sdd-flow', key: 'agentMonitorTotals' } as const,
  {} as Record<string, number>,
  { shape: 'totals-1' },
)

// Friendly names for sdd-flow's own bundled agent types (agents/*.md's
// frontmatter `name:`), so the pane reads like the pipeline, not raw type ids.
const ROLE_LABELS: Record<string, string> = {
  'sdd-flow': 'Orchestrator',
  'sdd-flow-stage': 'Stage',
  'sdd-flow-implementer': 'Implementer (TDD)',
  'sdd-flow-spec-writer': 'Spec writer (Draft)',
  'sdd-flow-code-reviewer': 'Code reviewer',
  'sdd-flow-spec-reviewer-pm': 'Spec reviewer · PM',
  'sdd-flow-spec-reviewer-qa': 'Spec reviewer · QA',
  'sdd-flow-spec-reviewer-tech-lead': 'Spec reviewer · Tech lead',
}

// `sdd-flow-stage` runs any of these six skills; its own type name doesn't
// say which, so pull the skill out of the task description/progress label.
const STAGE_SKILLS = [
  'sdd-flow-intent',
  'sdd-flow-plan',
  'sdd-flow-draft',
  'sdd-flow-tdd',
  'sdd-flow-reconcile',
  'sdd-flow-pr-validate',
]

function stageOf(text: string): string | undefined {
  const skill = STAGE_SKILLS.find(s => text.includes(s))
  return skill?.replace('sdd-flow-', '')
}

// A plugin-bundled agent's type may come back bare (`sdd-flow-stage`) or
// namespaced (`sdd-flow:sdd-flow-stage`) depending on how it was dispatched;
// match on the part after a colon either way.
function bareType(type: string): string {
  const i = type.indexOf(':')
  return i === -1 ? type : type.slice(i + 1)
}

function roleOf(a: AgentInfo): string {
  const bare = bareType(a.type)
  const base = ROLE_LABELS[bare] ?? a.type
  if (bare === 'sdd-flow-stage') {
    const stage = stageOf(a.label) ?? stageOf(a.description)
    if (stage) return `Stage · ${stage}`
  }
  return base
}

function isSddFlow(a: AgentInfo): boolean {
  const bare = bareType(a.type)
  return bare === 'sdd-flow' || bare.startsWith('sdd-flow-')
}

function fmt(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(Math.round(n))
}

function barColor(percent: number): 'success' | 'warning' | 'error' {
  if (percent >= 90) return 'error'
  if (percent >= 70) return 'warning'
  return 'success'
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'sdd-flow-agents',
      description:
        'Show sdd-flow stage/implementer/reviewer subagents, their model, total tokens used and context window fill',
    })
    void $.ui.open({ id: PANE, title: 'SDD Flow' })

    $.clock.every(2000, () => $.ui.invalidate('ui.render'))

    return next(e)
  })

  on('command.run', { command: 'sdd-flow-agents' }, async $ => {
    await $.ui.open({ id: PANE, title: 'SDD Flow' })
    return { text: 'SDD Flow agent monitor opened.' }
  })

  on('turn.complete', async ($, e, next) => {
    if (e.usage) {
      const key = e.agentId ?? 'main'
      const u = e.usage
      const add =
        u.input_tokens + u.output_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens
      await update($, totals, map => ({ ...map, [key]: (map[key] ?? 0) + add }))
    }

    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Progress } = $.ui.resolve(e)
    const [agents, usage, totalsMap, mainModel] = await Promise.all([
      $.agent.list(),
      $.session.usage(),
      read($, totals),
      $.session.model(),
    ])

    const mainTokens = usage.context.tokens ?? 0
    const mainWindow = usage.context.window
    const mainPercent =
      usage.context.percent ?? (mainWindow ? Math.round((mainTokens / mainWindow) * 100) : 0)
    const mainTotal = totalsMap.main ?? 0

    const rows = agents
      .filter(a => a.hasRow)
      .sort((a, b) => Number(b.status === 'running') - Number(a.status === 'running'))
    const pipeline = rows.filter(isSddFlow)
    const other = rows.filter(a => !isSddFlow(a))

    const renderAgent = (a: AgentInfo) => {
      const window = a.contextWindowSize ?? 0
      const percent = window ? Math.round((a.tokenCount / window) * 100) : 0
      const total = totalsMap[a.id] ?? a.tokenCount
      const isRunning = a.status === 'running'

      return (
        <Box key={a.id} flexDirection="column" marginBottom={1}>
          <Text color={isRunning ? 'success' : undefined} dimColor={!isRunning}>
            {isRunning ? '● ' : '○ '}
            {roleOf(a)} — {a.status}
            {a.model ? ` (${a.model})` : ''}
          </Text>
          <Text dimColor>{a.label}</Text>
          {window > 0 && (
            <Progress
              label={`Context window (${percent}%)`}
              value={a.tokenCount}
              max={window}
              valueText={`${fmt(a.tokenCount)} / ${fmt(window)}`}
              color={barColor(percent)}
            />
          )}
          <Text dimColor>Total tokens used: {fmt(total)}</Text>
        </Box>
      )
    }

    return (
      <Box flexDirection="column" gap={1}>
        <Box flexDirection="column">
          <Text weight="bold">● Session ({mainModel})</Text>
          <Progress
            label={`Context window (${mainPercent}%)`}
            value={mainTokens}
            max={mainWindow || 1}
            valueText={`${fmt(mainTokens)} / ${fmt(mainWindow)}`}
            color={barColor(mainPercent)}
          />
          <Text dimColor>Total tokens used: {fmt(mainTotal)}</Text>
        </Box>

        <Box flexDirection="column">
          <Text weight="bold">
            SDD Flow pipeline {pipeline.length === 0 ? '(none running)' : `(${pipeline.length})`}
          </Text>
          {pipeline.length === 0 && <Text dimColor>No stage, implementer or reviewer subagent running.</Text>}
          {pipeline.map(renderAgent)}
        </Box>

        {other.length > 0 && (
          <Box flexDirection="column">
            <Text weight="bold">Other agents ({other.length})</Text>
            {other.map(renderAgent)}
          </Box>
        )}
      </Box>
    )
  })
}
