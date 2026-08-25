import type { Scenario } from '../../types'

const HIDDEN_SCENARIO_GROUPS = new Set([
  'incremental-feature',
])

export function isScenarioGroupVisible(group: string): boolean {
  return !HIDDEN_SCENARIO_GROUPS.has(group)
}

export function isScenarioAvailable(
  scenario: Pick<Scenario, 'enabled'>,
): boolean {
  return scenario.enabled !== false
}

export function scenarioAvailabilityReason(
  scenario: Pick<Scenario, 'availability_reason'>,
): string {
  return scenario.availability_reason || ''
}
