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

const fields = computed(() =>
  visibleWorkflowInputs(props.inputs).filter(
    ({ spec }) => spec.ui?.component !== 'skill-select',
  ),
)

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
    <div
      v-for="{ name, spec } in fields"
      :key="name"
      class="workflow-field"
      :data-input="name"
    >
      <div class="field-heading">
        <label class="field-label" :for="`workflow-input-${name}`">
          {{ workflowInputLabel(name, spec) }}
          <b v-if="spec.required">*</b>
          <em v-else>可选</em>
        </label>
        <details v-if="spec.ui?.example" class="field-example">
          <summary>{{ spec.ui.example_label || '查看格式示例' }}</summary>
          <div class="field-example-popover">
            <div class="field-example-title">REQ.txt 格式示例</div>
            <pre>{{ spec.ui.example }}</pre>
          </div>
        </details>
      </div>
      <select
        v-if="spec.ui?.options?.length"
        :id="`workflow-input-${name}`"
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
        :id="`workflow-input-${name}`"
        :value="String(modelValue[name] ?? '')"
        :placeholder="spec.ui?.placeholder"
        rows="5"
        @input="update(
          name,
          ($event.target as HTMLTextAreaElement).value,
        )"
      />
      <label
        v-else-if="spec.type === 'boolean'"
        class="boolean-control"
        :for="`workflow-input-${name}`"
      >
        <input
          :id="`workflow-input-${name}`"
          type="checkbox"
          :checked="modelValue[name] === true"
          :data-type="spec.type"
          @change="update(name, ($event.target as HTMLInputElement).checked)"
        />
        <span>{{ modelValue[name] === true ? '已启用' : '已关闭' }}</span>
      </label>
      <input
        v-else
        :id="`workflow-input-${name}`"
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
    </div>
  </div>
</template>

<style scoped>
.workflow-input-form { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px 20px; max-width:1120px; margin:0 auto; }
.workflow-field { position:relative; display:flex; min-width:0; flex-direction:column; gap:6px; }
.field-heading { display:flex; min-height:20px; align-items:center; justify-content:space-between; gap:12px; }
.field-label { min-width:0; color:var(--text-secondary); font-size:12px; font-weight:600; line-height:1.35; }
.field-label b { margin-left:3px; color:var(--accent-red); }
.field-label em { margin-left:7px; padding:1px 5px; border-radius:4px; background:#f1f3f5; color:var(--text-muted); font-size:9px; font-style:normal; font-weight:500; }
input,select,textarea { width:100%; min-height:38px; border:1px solid #dce2ea; border-radius:8px; background:#fff; padding:8px 10px; color:var(--text-primary); font-size:13px; outline:none; transition:border-color .15s ease,box-shadow .15s ease,background .15s ease; }
input:hover,select:hover,textarea:hover { border-color:#c5cfdb; }
input:focus,select:focus,textarea:focus { border-color:var(--accent-blue); box-shadow:0 0 0 2px rgba(44,123,229,.1); }
textarea { resize:vertical; font-family:monospace; }
small { color:var(--text-muted); font-size:11px; line-height:1.45; }
.boolean-control { display:flex; min-height:38px; align-items:center; gap:9px; border:1px solid #dce2ea; border-radius:8px; background:#fff; padding:8px 10px; color:var(--text-secondary); font-size:13px; cursor:pointer; }
.boolean-control input { width:16px; min-height:16px; margin:0; accent-color:var(--accent-blue); }
.field-example { position:relative; flex:none; }
.field-example summary { list-style:none; color:var(--accent-blue); font-size:10px; font-weight:600; white-space:nowrap; cursor:pointer; user-select:none; }
.field-example summary::-webkit-details-marker { display:none; }
.field-example summary::before { content:'?'; display:inline-flex; width:15px; height:15px; margin-right:4px; align-items:center; justify-content:center; border:1px solid #a9c6f7; border-radius:50%; font-size:9px; }
.field-example[open] summary { color:#1559c0; }
.field-example-popover { position:absolute; z-index:20; top:26px; left:0; width:min(460px,80vw); overflow:hidden; border:1px solid #dce5f2; border-radius:10px; background:#fff; box-shadow:0 12px 32px rgba(28,45,74,.16); }
.field-example-title { border-bottom:1px solid #edf1f6; background:#f7faff; padding:9px 12px; color:var(--text-secondary); font-size:11px; font-weight:600; }
.field-example pre { max-height:260px; margin:0; padding:12px; overflow:auto; color:#3e4a5b; font-family:monospace; font-size:11px; line-height:1.65; white-space:pre-wrap; word-break:break-word; }
@media (max-width: 720px) {
  .workflow-input-form { grid-template-columns:1fr; }
  .field-example-popover { right:0; left:auto; }
}
</style>
