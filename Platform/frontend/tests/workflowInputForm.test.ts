import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import WorkflowInputForm from '../src/components/WorkflowInputForm.vue'
import {
  createWorkflowInputValues,
  normalizeWorkflowInputValues,
  validateWorkflowInputValues,
  visibleWorkflowInputs,
} from '../src/features/scenarios/workflowForm'
import type { WorkflowValueSpec } from '../src/types'


const inputs: Record<string, WorkflowValueSpec> = {
  source: {
    type: 'directory',
    required: true,
    ui: {
      label: 'Source project',
      placeholder: '/workspace/source',
      example_label: 'Show REQ example',
      example: 'Settings\nEnable the feature.',
    },
  },
  target_project_path: {
    type: 'directory',
    required: true,
    ui: {
      label: 'Target project',
      placeholder: '/workspace/target',
    },
  },
  mode: {
    type: 'text',
    required: false,
    default: 'safe',
    ui: {
      options: [
        { label: 'Safe', value: 'safe' },
        { label: 'Fast', value: 'fast' },
      ],
    },
  },
  agent_adapter: { type: 'text', required: true },
  task_dir: { type: 'directory', required: true },
}

describe('WorkflowInputForm', () => {
  it('renders declared public inputs and hides runtime-owned inputs', () => {
    const values = createWorkflowInputValues(inputs)
    const wrapper = mount(WorkflowInputForm, {
      props: { inputs, modelValue: values },
    })

    expect(
      visibleWorkflowInputs(inputs).map(field => field.name),
    ).toEqual(['source', 'target_project_path', 'mode'])
    expect(wrapper.find('[data-input="source"]').exists()).toBe(true)
    expect(wrapper.find('[data-input="target_project_path"]').exists()).toBe(true)
    expect(wrapper.find('[data-input="agent_adapter"]').exists()).toBe(false)
    expect(wrapper.get('[data-input="source"] details summary').text()).toBe(
      'Show REQ example',
    )
    expect(wrapper.get('[data-input="source"] details pre').text()).toContain(
      'Enable the feature.',
    )
    expect(values.mode).toBe('safe')
  })

  it('emits changed values and rejects missing required input', async () => {
    const wrapper = mount(WorkflowInputForm, {
      props: {
        inputs,
        modelValue: createWorkflowInputValues(inputs),
      },
    })
    await wrapper.get('[data-input="source"] input').setValue('/repo/app')

    expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toMatchObject({
      source: '/repo/app',
    })
    expect(validateWorkflowInputValues(inputs, {})).toEqual([
      'Source project is required',
      'Target project is required',
    ])
    expect(validateWorkflowInputValues(inputs, {
      source: '/repo/app',
      target_project_path: '/repo/harmony',
    })).toEqual([])
  })

  it('normalizes declared JSON without leaking runtime inputs', () => {
    const declared = {
      ...inputs,
      config: { type: 'json' as const },
    }
    expect(normalizeWorkflowInputValues(declared, {
      source: '/repo/app',
      target_project_path: '/repo/harmony',
      config: '{"strict":true}',
      agent_adapter: 'opencode',
    })).toEqual({
      source: '/repo/app',
      target_project_path: '/repo/harmony',
      mode: undefined,
      config: { strict: true },
    })
  })

  it('keeps boolean defaults and emits false from an unchecked checkbox', async () => {
    const declared = {
      enable_result_review: {
        type: 'boolean' as const,
        required: false,
        default: true,
        ui: { label: 'Enable result review' },
      },
    }
    const values = createWorkflowInputValues(declared)
    expect(values.enable_result_review).toBe(true)
    const wrapper = mount(WorkflowInputForm, {
      props: { inputs: declared, modelValue: values },
    })

    const checkbox = wrapper.get('[data-input="enable_result_review"] input[type="checkbox"]')
    expect((checkbox.element as HTMLInputElement).checked).toBe(true)
    await checkbox.setValue(false)
    expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toMatchObject({
      enable_result_review: false,
    })
    expect(normalizeWorkflowInputValues(declared, { enable_result_review: false }))
      .toEqual({ enable_result_review: false })
  })
})
