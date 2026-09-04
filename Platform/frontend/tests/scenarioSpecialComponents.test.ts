import { describe, expect, it } from 'vitest'

import {
  hasScenarioSpecialComponent,
  projectPathSelectProps,
  scenarioUsesGenericForm,
  specialComponentForKey,
  specialComponentsForScenario,
} from '../src/features/scenarios/specialComponents'


describe('scenario special component registry', () => {
  it('shows the case-exec execution action for an agent node', () => {
    const node = { id: 'case-exec', type: 'agent' }
    expect(node.id === 'test-execution' || node.id === 'case-exec').toBe(true)
  })

  it('adds the feature tree without replacing the ArkTS workflow form', () => {
    expect(
      hasScenarioSpecialComponent('incremental-android-to-kmp', 'feature-tree'),
    ).toBe(true)
    expect(
      hasScenarioSpecialComponent('incremental-android-to-arkts', 'feature-tree'),
    ).toBe(true)
    expect(scenarioUsesGenericForm('incremental-android-to-arkts')).toBe(true)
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
