<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { ElButton, ElMessage } from 'element-plus'
import { getAgentStatusAll, installAgent, validateAgent } from '../api'
import type { AgentStatus, CodingAgentType } from '../types'

const agentStatuses = ref<AgentStatus[]>([])
const loading = ref<Record<CodingAgentType, boolean>>({ opencode: false, jiuwenswarm: false, claude: false })
const installing = ref<Record<CodingAgentType, boolean>>({ opencode: false, jiuwenswarm: false, claude: false })

const emit = defineEmits<{
  (e: 'select', agentType: CodingAgentType): void
  (e: 'status-updated', statuses: AgentStatus[]): void
}>()

const props = defineProps<{
  selectedAgent: CodingAgentType
}>()

async function refreshStatus() {
  try {
    const res = await getAgentStatusAll()
    agentStatuses.value = res.data
    emit('status-updated', agentStatuses.value)
  } catch {
    agentStatuses.value = [
      { agent_type: 'opencode', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
      { agent_type: 'jiuwenswarm', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
      { agent_type: 'claude', installed: false, ready: false, version: null, path: null, error: 'Failed to check' },
    ]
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
    ElMessage.error(`Failed to install ${agentType}: ${e.message}`)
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
  return '🟣'
}

function agentLabel(type: CodingAgentType): string {
  if (type === 'opencode') return 'OpenCode'
  if (type === 'jiuwenswarm') return 'JiuwenSwarm'
  return 'Claude'
}

onMounted(() => {
  refreshStatus()
})
</script>

<template>
  <div class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-sm)]">
    <div class="px-4 py-2.5 border-b border-[var(--border-subtle)]">
      <h3 class="text-[13px] font-semibold text-[var(--text-primary)]">Coding Agent</h3>
      <p class="text-[10px] text-[var(--text-muted)] mt-0.5">Select and verify the coding agent before execution</p>
    </div>
    <div class="p-3 grid grid-cols-3 gap-3">
      <div v-for="type in (['opencode', 'jiuwenswarm', 'claude'] as CodingAgentType[])" :key="type"
        :class="[
          'rounded-lg border-2 transition-all duration-150 p-3',
          selectedAgent === type
            ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/[0.03]'
            : 'border-[var(--border-card)] hover:border-[var(--text-muted)]',
        ]"
        @click="emit('select', type)"
      >
        <div class="flex items-center gap-2 mb-2">
          <div :class="[
            'w-7 h-7 rounded-md flex items-center justify-center text-base shrink-0',
            selectedAgent === type ? 'bg-[var(--accent-blue)] text-white' : 'bg-[var(--bg-page)] text-[var(--text-secondary)]',
          ]">{{ agentIcon(type) }}</div>
          <div class="flex-1 min-w-0">
            <div class="text-[12px] font-semibold text-[var(--text-primary)]">{{ agentLabel(type) }}</div>
            <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).version"
              class="text-[10px] text-[var(--text-muted)]">v{{ getStatus(agentStatuses.find(s => s.agent_type === type)).version }}</div>
          </div>
          <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).ready"
            class="flex items-center gap-1 text-[10px] font-medium text-[var(--accent-green)]">
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-green)]"></span>
            Ready
          </div>
          <div v-else-if="getStatus(agentStatuses.find(s => s.agent_type === type)).installed"
            class="flex items-center gap-1 text-[10px] font-medium text-[var(--accent-orange)]">
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-orange)]"></span>
            Installed
          </div>
          <div v-else
            class="flex items-center gap-1 text-[10px] font-medium text-[var(--accent-red)]">
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-red)]"></span>
            Not Found
          </div>
        </div>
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
          <el-button size="small" @click.stop="refreshStatus">
            Refresh
          </el-button>
          <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).path"
            class="text-[9px] text-[var(--text-muted)] truncate ml-1">
            {{ getStatus(agentStatuses.find(s => s.agent_type === type)).path }}
          </div>
        </div>
        <div v-if="getStatus(agentStatuses.find(s => s.agent_type === type)).error"
          class="text-[10px] text-[var(--accent-red)] mt-1.5">
          {{ getStatus(agentStatuses.find(s => s.agent_type === type)).error }}
        </div>
      </div>
    </div>
  </div>
</template>