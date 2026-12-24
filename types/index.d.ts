declare module 'claude-code' {
  interface PluginState {
    'sdd-flow': { agentMonitorTotals: Shaped<Record<string, number>> }
  }
}
