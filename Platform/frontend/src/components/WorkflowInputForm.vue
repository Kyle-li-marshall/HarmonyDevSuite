<script setup lang="ts">
import { computed } from 'vue'

import {
  visibleWorkflowInputs,
  workflowInputLabel,
} from '../features/scenarios/workflowForm'
import type { WorkflowValueSpec } from '../types'


const props = defineProps<{
  inputs: Record<string, WorkflowValueSpec>
  modelValue: Record<string, unknown>
}>()

const emit = defineEmits<{
  'update:modelValue': [value: Record<string, unknown>]
}>()

const fields = computed(() => visibleWorkflowInputs(props.inputs))

function update(name: string, value: unknown): void {
  emit('update:modelValue', {
    ...props.modelValue,
    [name]: value,
  })
}

function optionValue(
  option: string | number | boolean | { label: string; value: unknown },
): unknown {
  return typeof option === 'object' ? option.value : option
}

function optionLabel(
  option: string | number | boolean | { label: string; value: unknown },
): string {
  return typeof option === 'object'
    ? option.label
    : String(option)
}
</script>

<template>
  <div class="workflow-input-form" data-testid="workflow-input-form">
    <label
      v-for="{ name, spec } in fields"
      :key="name"
      class="workflow-field"
      :data-input="name"
    >
      <span class="field-label">
        {{ workflowInputLabel(name, spec) }}
        <b v-if="spec.required">*</b>
      </span>
      <select
        v-if="spec.ui?.options?.length"
        :value="modelValue[name] as any"
        @change="update(
          name,
          optionValue(
            spec.ui!.options![
              ($event.target as HTMLSelectElement).selectedIndex
            ],
          ),
        )"
      >
        <option
          v-for="option in spec.ui.options"
          :key="optionLabel(option)"
          :value="optionValue(option) as any"
        >{{ optionLabel(option) }}</option>
      </select>
      <textarea
        v-else-if="spec.type === 'json'"
        :value="String(modelValue[name] ?? '')"
        :placeholder="spec.ui?.placeholder"
        rows="5"
        @input="update(
          name,
          ($event.target as HTMLTextAreaElement).value,
        )"
      />
      <input
        v-else
        :value="String(modelValue[name] ?? '')"
        :placeholder="spec.ui?.placeholder"
        :required="spec.required"
        :data-type="spec.type || 'any'"
        @input="update(
          name,
          ($event.target as HTMLInputElement).value,
        )"
      />
      <small v-if="spec.ui?.description">
        {{ spec.ui.description }}
      </small>
    </label>
  </div>
</template>

<style scoped>
.workflow-input-form { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
.workflow-field { display:flex; min-width:0; flex-direction:column; gap:6px; }
.field-label { color:var(--text-secondary); font-size:12px; font-weight:600; }
.field-label b { margin-left:3px; color:var(--accent-red); }
input,select,textarea { width:100%; border:1px solid var(--border-card); border-radius:7px; background:#fff; padding:8px 10px; color:var(--text-primary); font-size:13px; outline:none; }
input:focus,select:focus,textarea:focus { border-color:var(--accent-blue); box-shadow:0 0 0 2px rgba(44,123,229,.1); }
textarea { resize:vertical; font-family:monospace; }
small { color:var(--text-muted); font-size:11px; line-height:1.45; }
@media (max-width: 720px) { .workflow-input-form { grid-template-columns:1fr; } }
</style>
