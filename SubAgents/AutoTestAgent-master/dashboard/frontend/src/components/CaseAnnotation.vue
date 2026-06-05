<template>
  <div class="annotation-panel">
    <div class="annotation-header">
      <span class="annotation-title">人工标注</span>
      <span v-if="saved" class="annotation-saved">已保存</span>
    </div>

    <div class="annotation-row">
      <span class="annotation-label">自动化结果</span>
      <div class="annotation-options">
        <span :class="['ann-result', (lastRunStatus || 'FAIL') === 'PASS' ? 'ann-pass' : 'ann-fail']">
          {{ lastRunStatus || 'FAIL' }}
        </span>
      </div>
    </div>

    <div class="annotation-row">
      <span class="annotation-label">人工结果</span>
      <div class="annotation-options">
        <button
          :class="['ann-btn', 'ann-pass', { active: form.human_result === 'PASS' }]"
          @click="form.human_result = 'PASS'"
        >PASS</button>
        <button
          :class="['ann-btn', 'ann-fail', { active: form.human_result === 'FAIL' }]"
          @click="form.human_result = 'FAIL'"
        >FAIL</button>
      </div>
    </div>

    <div class="annotation-row">
      <span class="annotation-label">自动化准确性</span>
      <div class="annotation-options">
        <button
          :class="['ann-btn', 'ann-accurate', { active: form.accuracy === 'accurate' }]"
          @click="form.accuracy = 'accurate'"
        >准确</button>
        <button
          :class="['ann-btn', 'ann-inaccurate', { active: form.accuracy === 'inaccurate' }]"
          @click="form.accuracy = 'inaccurate'"
        >不准确</button>
        <button
          :class="['ann-btn', 'ann-unconfirmed', { active: form.accuracy === 'unconfirmed' }]"
          @click="form.accuracy = 'unconfirmed'"
        >未确认</button>
      </div>
    </div>

    <div class="annotation-row annotation-row-note">
      <span class="annotation-label">备注</span>
      <textarea
        v-model="form.note"
        class="annotation-input"
        placeholder="可选备注..."
        rows="3"
        @keydown.ctrl.enter="() => handleSave()"
        @keydown.meta.enter="() => handleSave()"
      />
    </div>

    <div v-if="!hideFooter" class="annotation-footer">
      <UiButton size="small" @click="handleSave" :disabled="saving">
        <IconLoading v-if="saving" :size="14" class="icon-spin" />
        {{ saving ? '保存中...' : '保存' }}
      </UiButton>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { UiButton, IconLoading } from '@/ui'
import { annotateCase } from '@/api'
import { Toast } from '@/ui'
import type { CaseAnnotation } from '@/types'

const props = defineProps<{
  caseUuid: string
  annotation?: CaseAnnotation | null
  lastRunStatus?: string | null
  hideFooter?: boolean
}>()

const emit = defineEmits<{
  (e: 'saved', annotation: CaseAnnotation): void
}>()

const form = ref<{ human_result: 'PASS' | 'FAIL'; accuracy: 'accurate' | 'inaccurate' | 'unconfirmed'; note: string }>({
  human_result: 'PASS',
  accuracy: 'unconfirmed',
  note: '',
})

const saving = ref(false)
const saved = ref(false)
let savedTimer: ReturnType<typeof setTimeout> | null = null

onUnmounted(() => {
  if (savedTimer) clearTimeout(savedTimer)
})

onMounted(() => {
  if (props.annotation) {
    form.value.human_result = props.annotation.human_result
    form.value.accuracy = props.annotation.accuracy
    form.value.note = props.annotation.note
  }
})

watch(() => props.annotation, (ann) => {
  if (ann) {
    form.value.human_result = ann.human_result
    form.value.accuracy = ann.accuracy
    form.value.note = ann.note
  }
})

async function handleSave(silent = false) {
  saving.value = true
  saved.value = false
  try {
    const result = await annotateCase(props.caseUuid, {
      human_result: form.value.human_result,
      accuracy: form.value.accuracy,
      note: form.value.note,
    })
    emit('saved', result)
    saved.value = true
    if (!silent) {
      Toast.success('标注已保存')
    }
    if (savedTimer) clearTimeout(savedTimer)
    savedTimer = setTimeout(() => { saved.value = false }, 2000)
  } catch {
    if (!silent) {
      Toast.error('保存失败')
    }
    throw new Error('annotation save failed')
  } finally {
    saving.value = false
  }
}

defineExpose({ form, handleSave })
</script>

<style scoped>
.annotation-panel {
  background: var(--card-bg);
  border: 1px solid var(--border-subtle);
  border-radius: 10px;
  padding: 16px 20px;
  margin-top: 12px;
}

.annotation-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.annotation-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-primary);
  text-transform: uppercase;
  letter-spacing: 0.4px;
}

.annotation-saved {
  font-size: 12px;
  color: var(--success);
  font-weight: 500;
}

.annotation-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.annotation-label {
  font-size: 13px;
  color: var(--text-muted);
  font-weight: 500;
  min-width: 80px;
  flex-shrink: 0;
}

.annotation-options {
  display: flex;
  gap: 6px;
}

.ann-result {
  padding: 4px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.3px;
}
.ann-result.ann-pass {
  background: rgba(45, 164, 78, 0.12);
  color: var(--success);
}
.ann-result.ann-fail {
  background: rgba(207, 34, 46, 0.12);
  color: var(--danger);
}

.ann-btn {
  padding: 4px 14px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  border: 1px solid var(--border-subtle);
  background: var(--bg);
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s ease;
}

.ann-btn:hover {
  border-color: var(--accent);
  color: var(--text-primary);
}

.ann-pass.active {
  background: rgba(45, 164, 78, 0.1);
  border-color: var(--success);
  color: var(--success);
}

.ann-fail.active {
  background: rgba(207, 34, 46, 0.1);
  border-color: var(--danger);
  color: var(--danger);
}

.ann-accurate.active {
  background: rgba(45, 164, 78, 0.1);
  border-color: var(--success);
  color: var(--success);
}

.ann-inaccurate.active {
  background: rgba(207, 34, 46, 0.1);
  border-color: var(--danger);
  color: var(--danger);
}

.ann-unconfirmed.active {
  background: rgba(210, 168, 44, 0.1);
  border-color: var(--warning);
  color: var(--warning);
}

.annotation-row-note {
  align-items: flex-start;
}

.annotation-input {
  flex: 1;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid var(--border-subtle);
  background: var(--bg);
  color: var(--text-primary);
  font-size: 13px;
  outline: none;
  transition: border-color 0.15s;
  min-height: 60px;
  resize: vertical;
  font-family: inherit;
}

.annotation-input:focus {
  border-color: var(--accent);
}

.annotation-footer {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
</style>
