import type { Scenario } from '../../types'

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
