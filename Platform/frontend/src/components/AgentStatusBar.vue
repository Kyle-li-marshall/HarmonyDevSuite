<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { getAgentStatusAll, installAgent, validateAgent } from '../api'
import type { AgentStatus, CodingAgentType } from '../types'

const agentStatuses = ref<AgentStatus[]>([])
const statusLoading = ref(true)
const loading = ref<Record<CodingAgentType, boolean>>({ opencode: false, jiuwenswarm: false, 'deveco-coder': false })
const installing = ref<Record<CodingAgentType, boolean>>({ opencode: false, jiuwenswarm: false, 'deveco-coder': false })

const emit = defineEmits<{
  (e: 'select', agentType: CodingAgentType): void
  (e: 'status-updated', statuses: AgentStatus[]): void
}>()

const props = defineProps<{
  selectedAgent: CodingAgentType
}>()

async function refreshStatus() {
  statusLoading.value = true
  try {
    const res = await getAgentStatusAll()
    agentStatuses.value = res.data
    emit('status-updated', agentStatuses.value)
  } catch {
    agentStatuses.value = [
      { agent_type: 'opencode', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
      { agent_type: 'jiuwenswarm', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
      { agent_type: 'deveco-coder', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
    ]
  } finally {
    statusLoading.value = false
  }
}

async function handleInstall(agentType: CodingAgentType) {
  installing.value[agentType] = true
  try {
    const res = await installAgent(agentType)
    agentStatuses.value = agentStatuses.value.map(s =>
      s.agent_type === agentType ? res.data : s
    )
    if (res.data.ready) {
      ElMessage.success(`${agentType} installed and ready`)
    } else {
      ElMessage.warning(`${agentType} installed but not ready: ${res.data.error || 'unknown'}`)
    }
    emit('status-updated', agentStatuses.value)
  } catch (e: any) {
    const detail = e.response?.data?.detail || e.message || 'unknown error'
    ElMessage.error(`Failed to install ${agentType}: ${detail}`)
  } finally {
    installing.value[agentType] = false
  }
}

async function handleValidate(agentType: CodingAgentType) {
  loading.value[agentType] = true
  try {
    const res = await validateAgent(agentType)
    agentStatuses.value = agentStatuses.value.map(s =>
      s.agent_type === agentType ? res.data : s
    )
    if (res.data.ready) {
      ElMessage.success(`${agentType} is ready (v${res.data.version})`)
    } else {
      ElMessage.warning(`${agentType} not ready`)
    }
    emit('status-updated', agentStatuses.value)
  } catch {
    ElMessage.error('Validation failed')
  } finally {
    loading.value[agentType] = false
  }
}

function getStatus(status: AgentStatus | undefined): AgentStatus {
  return status || { agent_type: 'opencode', installed: false, ready: false, version: null, path: null, error: null }
}

function agentIcon(type: CodingAgentType): string {
  if (type === 'opencode') return '⚡'
  if (type === 'jiuwenswarm') return '🐝'
  return '🔧'
}

function agentLabel(type: CodingAgentType): string {
  if (type === 'opencode') return 'OpenCode'
  if (type === 'jiuwenswarm') return 'JiuwenSwarm'
  return 'DevEco Code'
}

onMounted(() => {
  refreshStatus()
})
</script>

<template>
  <div class="bg-white rounded-lg border border-[var(--border-card)] overflow-hidden">
    <div class="px-5 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
      <div>
        <h3 class="text-[13px] font-semibold text-[var(--text-primary)]">Coding Agent</h3>
        <p class="text-[11px] text-[var(--text-muted)] mt-0.5">Select and verify the coding agent before execution</p>
      </div>
      <button
        @click="refreshStatus"
        class="text-[11px] text-[var(--accent-blue)] hover:underline cursor-pointer"
      >
        Refresh
      </button>
    </div>
    <!-- Skeleton loading -->
    <div v-if="statusLoading" class="p-4 grid grid-cols-3 gap-3">
      <div
        v-for="i in 3"
        :key="i"
        class="relative rounded-lg border border-[var(--border-card)] p-4 animate-pulse"
      >
        <div class="flex items-center gap-2.5 mb-2.5">
          <div class="w-8 h-8 rounded-md bg-[#f2f3f5]"></div>
          <div class="flex-1 min-w-0 space-y-1.5">
            <div class="h-3 w-20 rounded bg-[#e8eaed]"></div>
            <div class="h-2 w-12 rounded bg-[#eef0f2]"></div>
          </div>
        </div>
        <div class="mb-2.5">
          <div class="h-3 w-16 rounded bg-[#e8eaed]"></div>
        </div>
        <div class="flex items-center gap-1.5">
          <div class="h-7 w-16 rounded bg-[#e8eaed]"></div>
        </div>
        <div class="h-2 w-full rounded bg-[#eef0f2] mt-2"></div>
      </div>
    </div>

    <div v-else class="p-4 grid grid-cols-3 gap-3">
      <div
        v-for="type in (['opencode', 'jiuwenswarm', 'deveco-coder'] as CodingAgentType[])"
        :key="type"
        @click="emit('select', type)"
        :class="[
          'relative rounded-lg border transition-all duration-150 p-4 cursor-pointer',
          selectedAgent === type
            ? 'border-[var(--accent-blue)] bg-[var(--bg-active)]'
            : 'border-[var(--border-card)] hover:border-[#c9cdd4]',
        ]"
      >
        <div class="flex items-center gap-2.5 mb-2.5">
          <div class="w-8 h-8 rounded-md flex items-center justify-center text-base shrink-0 bg-[#f2f3f5]">
            {{ agentIcon(type) }}
          </div>
          <div class="flex-1 min-w-0">
            <div class="text-[13px] font-semibold text-[var(--text-primary)]">{{ agentLabel(type) }}</div>
            <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).version"
              class="text-[10px] text-[var(--text-muted)] font-mono">v{{ getStatus(agentStatuses.find(s => s.agent_type === type)).version }}</div>
          </div>
        </div>

        <!-- Status badge -->
        <div class="mb-2.5">
          <span
            v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).ready"
            class="inline-flex items-center gap-1 text-[11px] text-[var(--accent-green)]"
          >
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-green)]" />
            Ready
          </span>
          <span
            v-else-if="getStatus(agentStatuses.find(s => s.agent_type === type)).installed"
            class="inline-flex items-center gap-1 text-[11px] text-[var(--accent-orange)]"
          >
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-orange)]" />
            Installed
          </span>
          <span
            v-else
            class="inline-flex items-center gap-1 text-[11px] text-[var(--accent-red)]"
          >
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-red)]" />
            Not Found
          </span>
        </div>

        <!-- Actions -->
        <div class="flex items-center gap-1.5">
          <el-button v-if="!getStatus(agentStatuses.find(s => s.agent_type === type)).installed"
            size="small" type="primary"
            :loading="installing[type]"
            @click.stop="handleInstall(type)">
            Install
          </el-button>
          <el-button v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).installed && !getStatus(agentStatuses.find(s => s.agent_type === type)).ready"
            size="small" type="warning"
            :loading="installing[type]"
            @click.stop="handleInstall(type)">
            Reinstall
          </el-button>
          <el-button v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).installed"
            size="small"
            :loading="loading[type]"
            @click.stop="handleValidate(type)">
            Validate
          </el-button>
        </div>

        <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).path"
          class="text-[10px] text-[var(--text-muted)] truncate mt-2 font-mono">
          {{ getStatus(agentStatuses.find(s => s.agent_type === type)).path }}
        </div>

        <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).error"
          class="text-[11px] text-[var(--accent-red)] mt-1.5">
          {{ getStatus(agentStatuses.find(s => s.agent_type === type)).error }}
        </div>
      </div>
    </div>
  </div>
</template>
