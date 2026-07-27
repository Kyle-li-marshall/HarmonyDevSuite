import type { WorkflowValueSpec } from '../../types'


const INTERNAL_INPUTS = new Set([
  'agent_adapter',
  'python_executable',
  'platform_root',
  'task_dir',
  'target_project_path',
  'custom_prompt',
])

export function visibleWorkflowInputs(
  inputs: Record<string, WorkflowValueSpec>,
): Array<{ name: string; spec: WorkflowValueSpec }> {
  return Object.entries(inputs)
    .filter(([name]) => !INTERNAL_INPUTS.has(name))
    .map(([name, spec]) => ({ name, spec }))
}

export function createWorkflowInputValues(
  inputs: Record<string, WorkflowValueSpec>,
  previous: Record<string, unknown> = {},
): Record<string, unknown> {
  return Object.fromEntries(
    visibleWorkflowInputs(inputs).map(({ name, spec }) => {
      const previousValue = previous[name]
      return [
        name,
        previousValue !== undefined
          && previousValue !== null
          && previousValue !== ''
          ? previousValue
          : spec.default ?? '',
      ]
    }),
  )
}

export function workflowInputLabel(
  name: string,
  spec: WorkflowValueSpec,
): string {
  return spec.ui?.label
    || name
      .split('_')
      .filter(Boolean)
      .map(part => part[0].toUpperCase() + part.slice(1))
      .join(' ')
}

export function validateWorkflowInputValues(
  inputs: Record<string, WorkflowValueSpec>,
  values: Record<string, unknown>,
): string[] {
  const errors: string[] = []
  for (const { name, spec } of visibleWorkflowInputs(inputs)) {
    const value = values[name]
    if (
      spec.required
      && (
        value === null
        || value === undefined
        || (typeof value === 'string' && !value.trim())
      )
    ) {
      errors.push(`${workflowInputLabel(name, spec)} is required`)
      continue
    }
    if (
      spec.type === 'json'
      && typeof value === 'string'
      && value.trim()
    ) {
      try {
        JSON.parse(value)
      } catch {
        errors.push(`${workflowInputLabel(name, spec)} must be valid JSON`)
      }
    }
  }
  return errors
}

export function normalizeWorkflowInputValues(
  inputs: Record<string, WorkflowValueSpec>,
  values: Record<string, unknown>,
): Record<string, unknown> {
  return Object.fromEntries(
    visibleWorkflowInputs(inputs).map(({ name, spec }) => {
      const value = values[name]
      if (
        spec.type === 'json'
        && typeof value === 'string'
        && value.trim()
      ) {
        return [name, JSON.parse(value)]
      }
      return [name, value]
    }),
  )
}
