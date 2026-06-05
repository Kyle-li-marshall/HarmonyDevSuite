<template>
  <UiModal v-model="visible" :width="520" class="batch-exec-dialog">
    <template #header>
      <div class="dialog-header">
        <div class="dialog-icon">
          <svg width="18" height="18" viewBox="0 0 14 14" fill="none"><path d="M3 1.5l9 5.5-9 5.5V1.5z" fill="currentColor"/></svg>
        </div>
        <div>
          <h3>批量执行</h3>
          <p class="dialog-sub">将依次执行选中的 {{ selectedResources.length }} 个用例集</p>
        </div>
      </div>
    </template>
    <div class="batch-preview">
      <div v-for="r in selectedResources" :key="r.filename" class="batch-preview-item">
        <div class="batch-preview-left">
          <div class="batch-preview-icon" :style="{ background: getCardColor(r.category) + '14', color: getCardColor(r.category) }">
            {{ r.category.charAt(0).toUpperCase() }}
          </div>
          <span class="batch-preview-name">{{ r.category }}</span>
        </div>
        <span class="batch-preview-count">{{ r.total_cases }} 用例</span>
      </div>
    </div>
    <form @submit.prevent class="dialog-form">
      <div class="ui-form-item">
        <label class="ui-form-label">配置文件路径</label>
        <UiInput v-model="config" placeholder="可选，留空使用默认配置" />
      </div>
    </form>
    <template #footer>
      <UiButton @click="visible = false" title="取消并关闭对话框">取消</UiButton>
      <UiButton type="primary" :loading="submitting" @click="handleSubmit" title="执行所有选中的用例集">
        {{ submitting ? '提交中...' : '全部执行' }}
      </UiButton>
    </template>
  </UiModal>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { UiButton, UiInput, UiModal } from '@/ui'
import { executeBatchPlan } from '@/api'
import type { PlanResource, TaskStatus } from '@/types'

const props = defineProps<{
  modelValue: boolean
  resources: PlanResource[]
  selectedFilenames: string[]
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'executed': [task: TaskStatus | null]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
})

const config = ref('')
const submitting = ref(false)

const CARD_COLORS = ['#4f6ef7', '#e85d04', '#2da44e', '#9333ea', '#d4a72c', '#0891b2', '#dc2626', '#7c3aed']

function hashStr(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = s.charCodeAt(i) + ((h << 5) - h)
  return Math.abs(h)
}

function getCardColor(s: string): string {
  return CARD_COLORS[hashStr(s) % CARD_COLORS.length]
}

const selectedResources = computed(() =>
  props.resources.filter(r => props.selectedFilenames.includes(r.filename))
)

async function handleSubmit() {
  submitting.value = true
  try {
    let firstTask: TaskStatus | null = null
    for (const r of selectedResources.value) {
      const task = await executeBatchPlan({
        category: r.category,
        testcases_path: 'resources/plans/' + r.filename,
        config: config.value || undefined,
      })
      if (!firstTask) firstTask = task
    }
    visible.value = false
    emit('executed', firstTask)
  } catch (err: any) {
    throw err
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.batch-preview {
  background: var(--hover-bg);
  border-radius: 10px;
  padding: 12px;
  margin-bottom: 16px;
  max-height: 200px;
  overflow-y: auto;
}
.batch-preview-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  border-radius: 6px;
}
.batch-preview-item:not(:last-child) {
  border-bottom: 1px solid var(--border-subtle);
}
.batch-preview-left {
  display: flex;
  align-items: center;
  gap: 10px;
}
.batch-preview-icon {
  width: 28px;
  height: 28px;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  font-size: 13px;
}
.batch-preview-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-primary);
}
.batch-preview-count {
  font-size: 12px;
  color: var(--text-muted);
}
.dialog-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
</style>
