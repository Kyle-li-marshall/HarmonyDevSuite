<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { ProcessInfo } from '../types'
import { killTaskProcess } from '../api'

const props = defineProps<{
  taskId: string
  processes: ProcessInfo[]
}>()

const emit = defineEmits<{
  (e: 'killed'): void
}>()

const killing = ref(false)

// Tick every second so uptime display auto-refreshes while the page stays open
const now = ref(Date.now())
let uptimeTimer: ReturnType<typeof setInterval> | null = null

const runningProcesses = computed(() =>
  props.processes.filter(p => p.status === 'running')
)

const hasProcesses = computed(() => props.processes.length > 0)

function formatUptime(startedAt: string): string {
  const start = new Date(startedAt).getTime()
  const seconds = Math.floor((now.value - start) / 1000)
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  const secs = seconds % 60
  if (minutes < 60) return `${minutes}m ${secs}s`
  const hours = Math.floor(minutes / 60)
  return `${hours}h ${minutes % 60}m`
}

function statusIcon(status: string): string {
  switch (status) {
    case 'running': return '🟢'
    case 'terminated': return '⚫'
    case 'killed': return '🔴'
    default: return '⚪'
  }
}

function agentTypeLabel(type: string): string {
  switch (type) {
    case 'e2e': return 'E2E'
    case 'skill': return 'Skill'
    case 'subagent': return 'SubAgent'
    default: return type
  }
}

async function handleKill() {
  if (killing.value || runningProcesses.value.length === 0) return
  killing.value = true
  try {
    await killTaskProcess(props.taskId)
    emit('killed')
  } catch (e) {
    console.error('Failed to kill process:', e)
  } finally {
    killing.value = false
  }
}

onMounted(() => {
  uptimeTimer = setInterval(() => { now.value = Date.now() }, 1000)
})

onUnmounted(() => {
  if (uptimeTimer) { clearInterval(uptimeTimer); uptimeTimer = null }
})
</script>

<template>
  <div class="process-monitor">
    <div v-if="!hasProcesses" class="empty-state">
      <span class="text-white/25">No agent processes</span>
    </div>
    <div v-else class="process-list">
      <div v-for="proc in processes" :key="proc.pid" class="process-row">
        <div class="proc-pid font-mono text-[#00d2ff]">{{ proc.pid }}</div>
        <div class="proc-type">
          <span class="type-badge" :class="'type-' + proc.agent_type">{{ agentTypeLabel(proc.agent_type) }}</span>
        </div>
        <div class="proc-status">
          <span class="status-indicator">{{ statusIcon(proc.status) }}</span>
          <span class="status-text">{{ proc.status }}</span>
        </div>
        <div class="proc-uptime text-white/40">{{ formatUptime(proc.started_at) }}</div>
        <div class="proc-action">
          <button
            v-if="proc.status === 'running'"
            class="kill-btn"
            :disabled="killing"
            @click="handleKill"
          >
            {{ killing ? 'Killing...' : 'Kill' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.process-monitor {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
}

.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 8px 16px;
}

.process-list {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.process-row {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 4px 12px;
  transition: background 0.15s;
}

.process-row:hover {
  background: rgba(255, 255, 255, 0.04);
}

.proc-pid {
  min-width: 60px;
  font-size: 11px;
}

.proc-type {
  min-width: 70px;
}

.type-badge {
  display: inline-block;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
}

.type-e2e {
  background: rgba(0, 210, 255, 0.12);
  color: #00d2ff;
}

.type-skill {
  background: rgba(168, 85, 247, 0.12);
  color: #a855f7;
}

.type-subagent {
  background: rgba(249, 115, 22, 0.12);
  color: #f97316;
}

.proc-status {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 90px;
}

.status-indicator {
  font-size: 10px;
}

.status-text {
  font-size: 11px;
}

.proc-uptime {
  font-family: monospace;
  font-size: 11px;
  min-width: 60px;
}

.proc-action {
  margin-left: auto;
}

.kill-btn {
  background: rgba(239, 68, 68, 0.15);
  color: #ef4444;
  border: 1px solid rgba(239, 68, 68, 0.3);
  border-radius: 4px;
  padding: 2px 10px;
  font-size: 11px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s;
}

.kill-btn:hover:not(:disabled) {
  background: rgba(239, 68, 68, 0.25);
  border-color: rgba(239, 68, 68, 0.5);
}

.kill-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
</style>
