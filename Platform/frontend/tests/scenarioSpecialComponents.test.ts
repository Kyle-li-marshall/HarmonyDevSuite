import { describe, expect, it } from 'vitest'

import {
  hasScenarioSpecialComponent,
  projectPathSelectProps,
  scenarioUsesGenericForm,
  specialComponentForKey,
  specialComponentsForScenario,
} from '../src/features/scenarios/specialComponents'


describe('scenario special component registry', () => {
  it('shares the feature-tree extension across both incremental migrations', () => {
    for (const scenarioId of [
      'incremental-android-to-kmp',
      'incremental-android-to-arkts',
    ]) {
      expect(
        hasScenarioSpecialComponent(scenarioId, 'feature-tree'),
      ).toBe(true)
    }
    expect(specialComponentsForScenario('unknown')).toEqual([])
  })

  it('uses stable keys for device interactions and generic Figma inputs', () => {
    expect(
      specialComponentsForScenario('e2e-test-execution'),
    ).toContain('device-selector')
    expect(
      specialComponentsForScenario('d2c-figma-to-arkui'),
    ).toEqual([])
    expect(specialComponentForKey('device-selector')).toBeDefined()
    expect(specialComponentForKey('figma-input')).toBeUndefined()
    expect(
      specialComponentsForScenario('dfx-arkts-oom-source'),
    ).toEqual(['heap-snapshot-source-input'])
  })

  it('keeps project path controls paste-friendly', () => {
    expect(projectPathSelectProps).toEqual({
      filterable: true,
      allowCreate: true,
      defaultFirstOption: true,
    })
  })

  it('routes a new declarative scenario through the generic form by default', () => {
    expect(scenarioUsesGenericForm('new-static-yaml-flow')).toBe(true)
    expect(scenarioUsesGenericForm('e2e-test-execution')).toBe(false)
  })
})
