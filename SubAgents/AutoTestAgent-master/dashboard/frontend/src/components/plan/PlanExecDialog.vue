<template>
  <UiModal v-model="visible" :width="520" class="exec-dialog">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
        </div>
        <div>
          <h3>执行用例集</h3>
          <p class="dialog-sub">{{ resource?.category }} · {{ resource?.total_cases }} 个用例</p>
        </div>
      </div>
    </template>
    <div class="exec-summary-card">
      <div class="exec-summary-row">
        <span class="exec-summary-label">用例文件</span>
        <span class="exec-summary-value exec-summary-path">{{ resourcePath }}</span>
      </div>
      <div v-if="resource?.total_runs" class="exec-summary-row">
        <span class="exec-summary-label">历史执行</span>
        <span class="exec-summary-value">{{ resource?.total_runs }} 次</span>
      </div>
      <div v-if="resource?.pass_rate" class="exec-summary-row">
        <span class="exec-summary-label">历史通过率</span>
        <span class="exec-summary-value" :class="getPassRateClass(resource?.pass_rate)">{{ resource?.pass_rate }}%</span>
      </div>
    </div>
    <form @submit.prevent class="dialog-form exec-form">
      <div class="exec-form-group">
        <div class="ui-form-item exec-form-item">
          <label class="ui-form-label">测试分类</label>
          <UiInput v-model="form.category" placeholder="默认使用文件名" />
        </div>
        <div class="ui-form-item exec-form-item exec-form-item-sm">
          <label class="ui-form-label">起始索引</label>
          <UiInputNumber v-model="startIndex" :min="1" placeholder="从第几个用例开始" />
        </div>
      </div>
      <div class="ui-form-item">
        <label class="ui-form-label">配置文件路径</label>
        <UiInput v-model="form.config" placeholder="可选，留空使用默认配置" />
      </div>
    </form>
    <template #footer>
      <UiButton @click="visible = false" title="取消并关闭对话框">取消</UiButton>
      <UiButton type="primary" :loading="submitting" @click="handleSubmit" title="开始执行该用例集">
        {{ submitting ? '提交中...' : '开始执行' }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { UiButton, UiInput, UiInputNumber, UiModal } from '@/ui'
import { executeBatchPlan } from '@/api'
import type { PlanResource, BatchPlanRequest, TaskStatus } from '@/types'

const props = defineProps<{
  modelValue: boolean
  resource: PlanResource | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'executed': [task: TaskStatus]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const form = ref<BatchPlanRequest>({ category: '', testcases_path: '', config: '' })
const startIndex = ref<number | undefined>(undefined)
const submitting = ref(false)

const resourcePath = computed(() => {
  if (!props.resource) return ''
  return 'resources/plans/' + props.resource.filename
})

watch(() => props.resource, (r) => {
  if (r) {
    form.value = { category: r.category, testcases_path: resourcePath.value, config: '' }
    startIndex.value = undefined
  }
})

function getPassRateClass(rate?: number): string {
  if (!rate) return ''
  if (rate >= 80) return 'rate-good'
  if (rate >= 50) return 'rate-warn'
  return 'rate-bad'
}

async function handleSubmit() {
  if (submitting.value) return
  submitting.value = true
  try {
    const payload: BatchPlanRequest = { ...form.value }
    if (startIndex.value && startIndex.value > 1) payload.start_index = startIndex.value
    const task = await executeBatchPlan(payload)
    visible.value = false
    emit('executed', task)
  } catch (err: any) {
    throw err
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.exec-summary-card {
  background: var(--hover-bg);
  border-radius: 10px;
  padding: 14px 16px;
  margin-bottom: 16px;
}
.exec-summary-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 4px 0;
}
.exec-summary-label {
  font-size: 13px;
  color: var(--text-muted);
}
.exec-summary-value {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}
.exec-summary-path {
  font-family: monospace;
  font-size: 12px;
}
.dialog-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.exec-form-group {
  display: flex;
  gap: 12px;
}
.exec-form-item {
  flex: 1;
}
.exec-form-item-sm {
  flex: 0 0 140px;
}
.rate-good { color: var(--success); }
.rate-warn { color: var(--warning); }
.rate-bad { color: var(--danger); }
</style>
