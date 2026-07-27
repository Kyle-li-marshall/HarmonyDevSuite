import { describe, expect, it } from 'vitest'
import {
  isScenarioAvailable,
  scenarioAvailabilityReason,
} from '../src/features/scenarios/availability'

describe('scenario availability', () => {
  it('uses catalog metadata instead of scenario ids', () => {
    const available = {
      enabled: true,
      availability_reason: null,
    }
    const unavailable = {
      enabled: false,
      availability_reason: '尚未完成端到端验收',
    }

    expect(isScenarioAvailable(available)).toBe(true)
    expect(isScenarioAvailable(unavailable)).toBe(false)
    expect(scenarioAvailabilityReason(unavailable)).toBe(
      '尚未完成端到端验收',
    )
  })
})
