<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { useI18n } from 'vue-i18n'
import { getTestExecutionStatus, cancelTestExecution, getTestExecutionStdout } from '../api'
import type { TestExecutionStatus } from '../types'
import { ElDialog } from 'element-plus'
import { usePipelineStream } from '../composables/usePipelineStream'

const { t } = useI18n()
const props = defineProps<{ modelValue: boolean; taskId: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', val: boolean): void }>()

const taskIdRef = computed(() => props.taskId)
const { testExecutionProgress: wsProgress, testExecutionCompleted: wsCompleted, testExecutionLines: wsLines } = usePipelineStream(taskIdRef)

const loading = ref(false)
const phase = ref<'running' | 'completed' | 'failed' | 'idle'>('idle')
const execStatus = ref<TestExecutionStatus | null>(null)
const execLines = ref<string[]>([])
const pollTimer = ref<ReturnType<typeof setInterval> | null>(null)
const logContentRef = ref<HTMLElement | null>(null)

const progressPercent = computed(() => {
  if (!execStatus.value || execStatus.value.total_cases === 0) return 0
  const p = execStatus.value.progress
  return Math.round(((p.executed) / execStatus.value.total_cases) * 100)
})

watch(wsProgress, (progress) => {
  if (progress && phase.value === 'running' && execStatus.value) {
    execStatus.value.progress = progress
  }
})

watch(wsCompleted, (completed) => {
  if (completed && phase.value === 'running') {
    phase.value = 'completed'
    stopPolling()
    getTestExecutionStdout(props.taskId).then(res => {
      execLines.value = res.data.lines
    }).catch(() => {})
  }
})

watch(wsLines, () => {
  nextTick(() => {
    if (logContentRef.value) {
      logContentRef.value.scrollTop = logContentRef.value.scrollHeight
    }
  })
}, { deep: true })

watch(() => props.modelValue, async (visible) => {
  if (visible && props.taskId) {
    loading.value = true
    execStatus.value = null
    execLines.value = []
    phase.value = 'idle'
    try {
      const statusRes = await getTestExecutionStatus(props.taskId)
      if (statusRes.data.status === 'running') {
        phase.value = 'running'
        execStatus.value = statusRes.data
        startPolling()
      } else if (statusRes.data.status === 'completed') {
        phase.value = 'completed'
        execStatus.value = statusRes.data
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      } else if (statusRes.data.status === 'failed') {
        phase.value = 'failed'
        execStatus.value = statusRes.data
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      }
    } catch (e: any) {
      if (e.response?.status !== 404) {
        console.error(e)
      }
    } finally {
      loading.value = false
    }
  } else {
    stopPolling()
  }
})

async function handleCancel() {
  try {
    await cancelTestExecution(props.taskId)
    stopPolling()
    phase.value = 'failed'
  } catch (e) {
    console.error(e)
  }
}

function startPolling() {
  stopPolling()
  pollTimer.value = setInterval(async () => {
    try {
      const res = await getTestExecutionStatus(props.taskId)
      execStatus.value = res.data
      if (res.data.status === 'completed') {
        phase.value = 'completed'
        stopPolling()
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      } else if (res.data.status === 'failed') {
        phase.value = 'failed'
        stopPolling()
        const stdoutRes = await getTestExecutionStdout(props.taskId)
        execLines.value = stdoutRes.data.lines
      }
    } catch (e) {
      console.error(e)
    }
  }, 2000)
}

function stopPolling() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
}
</script>

<template>
  <ElDialog
    :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)"
    :title="t('testReport.title')"
    width="80%"
    top="5vh"
    :close-on-click-modal="false"
    class="test-report-dialog"
  >
    <div v-if="loading" class="flex items-center justify-center py-12">
      <div class="loading-spinner"></div>
      <span class="ml-3 text-[var(--text-muted)]">{{ t('common.loading') }}</span>
    </div>

    <div v-else-if="phase === 'idle'" class="empty-state">
      <div class="empty-icon">📋</div>
      <p class="text-[var(--text-secondary)]">{{ t('testReport.noReport') }}</p>
    </div>

    <div v-else-if="phase === 'running'" class="running-phase">
      <div class="exec-status-card">
        <div class="exec-header">
          <span class="exec-icon pulse">🚀</span>
          <span class="exec-title">{{ t('testExecution.executing') }}</span>
          <span class="exec-count">{{ execStatus?.progress.executed || 0 }} / {{ execStatus?.total_cases || 0 }}</span>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar" :style="{ width: progressPercent + '%' }"></div>
        </div>
        <div class="progress-stats">
          <span class="stat-pass">✓ {{ execStatus?.progress.pass || 0 }}</span>
          <span class="stat-fail">✗ {{ execStatus?.progress.fail || 0 }}</span>
          <span class="stat-unknown">? {{ execStatus?.progress.unknown || 0 }}</span>
        </div>
      </div>
      <div v-if="wsLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content" ref="logContentRef">
          <div v-for="(line, idx) in wsLines" :key="idx" class="log-line">{{ line }}</div>
        </div>
      </div>
      <div class="exec-actions">
        <button class="cancel-btn" @click="handleCancel">{{ t('common.cancel') }}</button>
      </div>
    </div>

    <div v-else-if="phase === 'completed'" class="completed-phase">
      <div class="exec-status-card completed">
        <div class="exec-header">
          <span class="exec-icon">✅</span>
          <span class="exec-title">{{ t('testExecution.executionCompleted') }}</span>
        </div>
        <div class="final-stats">
          <div class="final-stat stat-pass">
            <span class="final-num">{{ execStatus?.progress.pass || 0 }}</span>
            <span class="final-label">{{ t('testExecution.passed') }}</span>
          </div>
          <div class="final-stat stat-fail">
            <span class="final-num">{{ execStatus?.progress.fail || 0 }}</span>
            <span class="final-label">{{ t('testExecution.failed') }}</span>
          </div>
          <div class="final-stat stat-unknown">
            <span class="final-num">{{ execStatus?.progress.unknown || 0 }}</span>
            <span class="final-label">{{ t('testExecution.unknown') }}</span>
          </div>
        </div>
        <div class="progress-bar-wrap">
          <div class="progress-bar progress-complete" :style="{ width: '100%' }"></div>
        </div>
      </div>
      <div v-if="execLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content">
          <div v-for="(line, idx) in execLines.slice(-50)" :key="idx" class="log-line">{{ line }}</div>
        </div>
      </div>
    </div>

    <div v-else-if="phase === 'failed'" class="failed-phase">
      <div class="exec-status-card failed">
        <div class="exec-header">
          <span class="exec-icon">❌</span>
          <span class="exec-title">{{ t('testExecution.executionFailed') }}</span>
        </div>
        <div v-if="execStatus" class="final-stats">
          <div class="final-stat stat-pass">
            <span class="final-num">{{ execStatus.progress.pass }}</span>
            <span class="final-label">{{ t('testExecution.passed') }}</span>
          </div>
          <div class="final-stat stat-fail">
            <span class="final-num">{{ execStatus.progress.fail }}</span>
            <span class="final-label">{{ t('testExecution.failed') }}</span>
          </div>
        </div>
      </div>
      <div v-if="execLines.length > 0" class="exec-log">
        <div class="log-header">{{ t('testExecution.executionLog') }}</div>
        <div class="log-content">
          <div v-for="(line, idx) in execLines.slice(-50)" :key="idx" class="log-line log-error">{{ line }}</div>
        </div>
      </div>
    </div>
  </ElDialog>
</template>

<style scoped>
.test-report-dialog :deep(.el-dialog__body) {
  max-height: 70vh;
  overflow-y: auto;
  padding: 16px 20px;
}

.loading-spinner {
  width: 24px;
  height: 24px;
  border: 2px solid var(--border-subtle);
  border-top-color: var(--accent-blue);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 48px 0;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
  opacity: 0.5;
}

.exec-status-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 16px;
}

.exec-status-card.completed {
  border-color: rgba(52, 199, 89, 0.3);
}

.exec-status-card.failed {
  border-color: rgba(239, 68, 68, 0.3);
}

.exec-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.exec-icon {
  font-size: 20px;
}

.exec-icon.pulse {
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.exec-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.exec-count {
  margin-left: auto;
  font-family: 'JetBrains Mono', monospace;
  font-size: 14px;
  font-weight: 700;
  color: var(--accent-blue);
}

.progress-bar-wrap {
  height: 6px;
  background: var(--bg-page);
  border-radius: 3px;
  overflow: hidden;
  margin-bottom: 8px;
}

.progress-bar {
  height: 100%;
  background: var(--accent-blue);
  border-radius: 3px;
  transition: width 0.3s ease;
}

.progress-complete {
  background: var(--accent-green);
}

.progress-stats {
  display: flex;
  gap: 16px;
  font-size: 13px;
  font-weight: 600;
}

.stat-pass { color: var(--accent-green); }
.stat-fail { color: var(--accent-red); }
.stat-unknown { color: var(--text-muted); }

.final-stats {
  display: flex;
  gap: 24px;
  margin-bottom: 12px;
}

.final-stat {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.final-num {
  font-size: 24px;
  font-weight: 700;
}

.final-label {
  font-size: 11px;
  color: var(--text-muted);
}

.exec-actions {
  display: flex;
  justify-content: center;
  margin-top: 16px;
  gap: 12px;
}

.cancel-btn {
  background: rgba(239, 68, 68, 0.1);
  color: var(--accent-red);
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: var(--radius-sm);
  padding: 6px 20px;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s;
}

.cancel-btn:hover {
  background: rgba(239, 68, 68, 0.2);
}

.exec-log {
  margin-top: 16px;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.log-header {
  padding: 6px 12px;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  background: var(--bg-page);
  border-bottom: 1px solid var(--border-subtle);
}

.log-content {
  max-height: 400px;
  overflow-y: auto;
  padding: 8px 12px;
  background: #1e1e2e;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  line-height: 1.6;
}

.log-line {
  color: rgba(255, 255, 255, 0.7);
  white-space: pre-wrap;
  word-break: break-all;
}

.log-error {
  color: rgba(239, 68, 68, 0.9);
}
</style>
