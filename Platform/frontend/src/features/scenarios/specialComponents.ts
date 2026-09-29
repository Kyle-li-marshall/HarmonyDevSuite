import { markRaw, type Component } from 'vue'

import DeviceSelectorInput from '../../components/DeviceSelectorInput.vue'


export type ScenarioSpecialComponentKey =
  | 'benchmark-case-selector'
  | 'device-selector'
  | 'test-execution-input'
  | 'feature-tree'
  | 'figma-input'
  | 'fidelity-input'
  | 'heap-snapshot-input'
  | 'heap-snapshot-source-input'
  | 'native-oom-input'
  | 'js-crash-input'
  | 'cpp-crash-input'
  | 'app-freeze-input'
  | 'cold-start-input'
  | 'trace-convert-input'
  | 'trace-analysis-input'
  | 'memory-peak-input'

const scenarioSpecialComponents: Readonly<
  Record<string, readonly ScenarioSpecialComponentKey[]>
> = {
  'full-migration-android-to-kmp-benchmark': ['benchmark-case-selector'],
  'incremental-android-to-kmp': ['feature-tree'],
  'incremental-android-to-arkts': ['feature-tree'],
  'e2e-test-execution': ['test-execution-input', 'device-selector'],
  'eval-ui-fidelity': ['fidelity-input'],
  'dfx-arkts-oom': ['heap-snapshot-input'],
  'dfx-arkts-oom-source': ['heap-snapshot-source-input'],
  'dfx-native-oom': ['native-oom-input'],
  'dfx-jscrash': ['js-crash-input'],
  'dfx-cppcrash': ['cpp-crash-input'],
  'dfx-appfreeze': ['app-freeze-input'],
  'dfx-cold-start': ['cold-start-input'],
  'dfx-trace-convert': ['trace-convert-input'],
  'dfx-trace-analysis': ['trace-analysis-input'],
  'dfx-memory-peak': ['memory-peak-input'],
}

export function specialComponentsForScenario(
  scenarioId: string | null | undefined,
): readonly ScenarioSpecialComponentKey[] {
  return scenarioId ? scenarioSpecialComponents[scenarioId] ?? [] : []
}

export function hasScenarioSpecialComponent(
  scenarioId: string | null | undefined,
  key: ScenarioSpecialComponentKey,
): boolean {
  return specialComponentsForScenario(scenarioId).includes(key)
}

export function scenarioUsesGenericForm(
  scenarioId: string | null | undefined,
): boolean {
  // ArkTS keeps its declarative workflow inputs and adds the feature tree as
  // an incremental-scope extension. The older KMP flow still owns its form.
  if (scenarioId === 'incremental-android-to-arkts') return true
  return specialComponentsForScenario(scenarioId).length === 0
}

const specialComponentRegistry: Partial<
  Record<ScenarioSpecialComponentKey, Component>
> = {
  'device-selector': markRaw(DeviceSelectorInput),
}

export function specialComponentForKey(
  key: ScenarioSpecialComponentKey,
): Component | undefined {
  return specialComponentRegistry[key]
}

export const projectPathSelectProps = Object.freeze({
  filterable: true,
  allowCreate: true,
  defaultFirstOption: true,
})
