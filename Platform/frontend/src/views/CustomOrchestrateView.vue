<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElButton, ElDialog, ElTag, ElMessage, ElForm, ElFormItem, ElInput } from 'element-plus'
import { createCustomTask, startTask } from '../api'
import type { CustomNodeTemplate, CodingAgentType, AgentStatus } from '../types'
import NodeLibrary from '../components/NodeLibrary.vue'
import AgentStatusBar from '../components/AgentStatusBar.vue'

const { t, locale } = useI18n()
const router = useRouter()
const customNodes = ref<CustomNodeTemplate[]>([])
const selectedNode = ref<CustomNodeTemplate | null>(null)
const showConfigDialog = ref(false)
const selectedAgent = ref<CodingAgentType>('opencode')
const agentStatuses = ref<AgentStatus[]>([])

const availableSkills = [
  'hmos-spec-generate', 'hmos-resources-convert', 'hmos-batch-ui-align',
  'hmos-incremental-ui-align', 'hmos-fix-build-errors', 'hmos-convert-pipeline',
  'hmos-integration-test', 'android-project-analyst-team', 'android-to-kmp-migrator-team',
  'kmp-test-validator-team',
]
const availableSubagents = ['AutoTestAgent']

const nodeTemplates: CustomNodeTemplate[] = [
  { id: 'spec-generate', name: 'Spec Generate', skill: 'hmos-spec-generate', subagent_type: null, description: 'Analyze Android project, generate spec', is_loop: false, max_rounds: 1 },
  { id: 'resources-convert', name: 'Resources Convert', skill: 'hmos-resources-convert', subagent_type: null, description: 'Convert resource files', is_loop: false, max_rounds: 1 },
  { id: 'ui-align', name: 'UI Align & Convert', skill: 'hmos-batch-ui-align', subagent_type: null, description: 'UI mapping and conversion', is_loop: false, max_rounds: 1 },
  { id: 'build-fix', name: 'Build Fix', skill: 'hmos-fix-build-errors', subagent_type: null, description: 'Fix build errors', is_loop: false, max_rounds: 1 },
  { id: 'review-loop', name: 'Review Loop', skill: null, subagent_type: null, description: 'Review → Fix → Rebuild loop', is_loop: true, max_rounds: 2 },
  { id: 'test-loop', name: 'Test Loop', skill: null, subagent_type: 'AutoTestAgent', description: 'Test → Fix → Rebuild loop', is_loop: true, max_rounds: 2 },
  { id: 'analyze', name: 'Analyze (KMP)', skill: 'android-project-analyst-team', subagent_type: null, description: '7-role parallel analysis', is_loop: false, max_rounds: 1 },
  { id: 'migrate', name: 'Migrate (KMP)', skill: 'android-to-kmp-migrator-team', subagent_type: null, description: '10-role migration pipeline', is_loop: false, max_rounds: 1 },
  { id: 'validate', name: 'Validate (KMP)', skill: 'kmp-test-validator-team', subagent_type: null, description: '9-role validation pipeline', is_loop: false, max_rounds: 1 },
  { id: 'auto-test', name: 'Auto Test', skill: null, subagent_type: 'AutoTestAgent', description: 'Automated testing execution', is_loop: false, max_rounds: 1 },
]

const form = ref({
  android_project_path: '',
  target_project_path: '',
  assets_output_path: '',
})

const isAgentReady = computed(() => {
  const status = agentStatuses.value.find(s => s.agent_type === selectedAgent.value)
  return status?.ready ?? false
})

function addNode(template: CustomNodeTemplate) {
  customNodes.value.push({ ...template, id: `${template.id}-${Date.now()}` })
}

function removeNode(index: number) {
  customNodes.value.splice(index, 1)
}

function onAgentSelect(agentType: CodingAgentType) {
  selectedAgent.value = agentType
}

function onStatusUpdated(statuses: AgentStatus[]) {
  agentStatuses.value = statuses
}

async function submitCustomTask() {
  if (!form.value.android_project_path || !form.value.target_project_path) {
    ElMessage.warning(t('scenarios.fillPathsWarn'))
    return
  }
  if (customNodes.value.length === 0) {
    ElMessage.warning(t('orchestrate.addNodeWarn'))
    return
  }
  if (!isAgentReady.value) {
    ElMessage.warning(t('orchestrate.agentNotReady', { agent: selectedAgent.value === 'opencode' ? 'OpenCode' : 'JiuwenSwarm' }))
    return
  }
  try {
    const res = await createCustomTask({
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      nodes: customNodes.value,
      coding_agent_type: selectedAgent.value,
      report_language: locale.value === 'en' ? 'en' : 'zh',
    })
    // Close dialog and navigate immediately for better UX
    showConfigDialog.value = false
    ElMessage.success(t('scenarios.taskCreated'))
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
    // Start task in background - pipeline view will show progress via WebSocket
    startTask(res.data.id).catch(e => console.error('Failed to start task:', e))
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || t('scenarios.createFailed'))
  }
}
</script>

<template>
  <div class="p-8 max-w-[1200px] mx-auto animate-fade-in">
    <div class="mb-6">
      <h2 class="text-xl font-semibold text-[var(--text-primary)]">{{ t('orchestrate.title') }}</h2>
      <p class="text-sm text-[var(--text-secondary)] mt-1">{{ t('orchestrate.description') }}</p>
    </div>

    <div class="mb-6">
      <AgentStatusBar :selected-agent="selectedAgent" @select="onAgentSelect" @status-updated="onStatusUpdated" />
    </div>

    <div class="flex gap-6">
      <div class="w-[220px] shrink-0">
        <NodeLibrary :templates="nodeTemplates" :available-skills="availableSkills" :available-subagents="availableSubagents" @add="addNode" />
      </div>
      <div class="flex-1 min-w-0">
        <div class="bg-white rounded-xl border border-[var(--border-card)] shadow-[var(--shadow-sm)] p-5 min-h-[400px]">
          <div class="flex items-center gap-2 mb-4">
            <span class="text-[12px] font-semibold text-[var(--text-secondary)] uppercase tracking-wider">{{ t('orchestrate.pipeline') }}</span>
            <span class="text-[11px] text-[var(--text-muted)]">— {{ customNodes.length }} {{ t('scenarios.nodes') }}</span>
            <span v-if="customNodes.length > 0" class="ml-auto text-[11px] px-2 py-0.5 rounded-full"
              :class="isAgentReady ? 'bg-green-50 text-[var(--accent-green)]' : 'bg-red-50 text-[var(--accent-red)]'">
              {{ isAgentReady ? `Agent: ${selectedAgent === 'opencode' ? 'OpenCode' : 'JiuwenSwarm'} ✓` : `Agent: ${selectedAgent === 'opencode' ? 'OpenCode' : 'JiuwenSwarm'} ✗` }}
            </span>
          </div>
          <div v-if="customNodes.length === 0" class="text-center py-16 text-[var(--text-muted)]">
            <div class="text-3xl mb-3 opacity-40">↓</div>
            <p class="text-[13px]">{{ t('orchestrate.addNodesHint') }}</p>
          </div>
          <div v-else class="space-y-2">
            <div v-for="(node, index) in customNodes" :key="node.id"
              @click="selectedNode = node"
              :class="[
                'flex items-center gap-3 px-4 py-3 rounded-lg border transition-all cursor-pointer',
                selectedNode?.id === node.id
                  ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5 shadow-sm'
                  : 'border-[var(--border-subtle)] hover:border-[var(--accent-blue)]/40 hover:shadow-sm',
              ]"
            >
              <div :class="[
                'w-7 h-7 rounded-lg flex items-center justify-center text-white text-[12px] font-bold',
                node.is_loop ? 'bg-[var(--accent-purple)]' : node.subagent_type ? 'bg-[var(--accent-orange)]' : 'bg-[var(--accent-blue)]',
              ]">{{ index + 1 }}</div>
              <div class="flex-1 min-w-0">
                <div class="text-[13px] font-medium text-[var(--text-primary)]">{{ node.name }}</div>
                <div class="text-[11px] text-[var(--text-muted)] truncate">{{ node.description }}</div>
              </div>
              <el-tag v-if="node.is_loop" size="small" type="warning">Loop</el-tag>
              <el-tag v-if="node.subagent_type" size="small" type="info">{{ node.subagent_type }}</el-tag>
              <el-button size="small" circle @click.stop="removeNode(index)">✕</el-button>
            </div>
          </div>
          <div v-if="customNodes.length > 0" class="mt-5 flex justify-end">
            <el-button type="primary" @click="showConfigDialog = true"
              :disabled="!isAgentReady">
              {{ t('orchestrate.createTask') }} ({{ customNodes.length }} {{ t('scenarios.nodes') }})
            </el-button>
          </div>
        </div>
      </div>
    </div>
    <el-drawer v-model="showConfigDialog" :title="t('orchestrate.configureTitle')" direction="rtl" size="800px" :close-on-click-modal="false" class="custom-config-drawer">
      <el-form label-position="top">
        <el-form-item :label="t('scenarios.androidPath')" required>
          <el-input v-model="form.android_project_path" placeholder="/path/to/android" />
        </el-form-item>
        <el-form-item :label="t('scenarios.targetPath')" required>
          <el-input v-model="form.target_project_path" placeholder="/path/to/target" />
        </el-form-item>
        <el-form-item :label="t('scenarios.outputPath')">
          <el-input v-model="form.assets_output_path" placeholder="/path/to/output (optional)" />
        </el-form-item>
        <el-form-item :label="t('scenarios.agentType')">
          <div class="flex gap-3">
            <div :class="[
              'px-4 py-2 rounded-lg border-2 cursor-pointer transition-all',
              selectedAgent === 'opencode' ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5' : 'border-[var(--border-card)]',
            ]" @click="selectedAgent = 'opencode'">
              <span class="text-[13px] font-medium">⚡ OpenCode</span>
            </div>
            <div :class="[
              'px-4 py-2 rounded-lg border-2 cursor-pointer transition-all',
              selectedAgent === 'jiuwenswarm' ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5' : 'border-[var(--border-card)]',
            ]" @click="selectedAgent = 'jiuwenswarm'">
              <span class="text-[13px] font-medium">🐝 JiuwenSwarm</span>
            </div>
            <div :class="[
              'px-4 py-2 rounded-lg border-2 cursor-pointer transition-all',
              selectedAgent === 'deveco-coder' ? 'border-[var(--accent-blue)] bg-[var(--accent-blue)]/5' : 'border-[var(--border-card)]',
            ]" @click="selectedAgent = 'deveco-coder'">
              <span class="text-[13px] font-medium">🔧 DevEco Code</span>
            </div>
          </div>
        </el-form-item>
      </el-form>
      <div class="mb-4">
        <h4 class="text-[13px] font-medium text-[var(--text-secondary)] mb-2">{{ t('orchestrate.nodeSequence') }}</h4>
        <div class="flex flex-wrap gap-2">
          <el-tag v-for="node in customNodes" :key="node.id" size="small">{{ node.name }}</el-tag>
        </div>
      </div>
      <template #footer>
        <el-button @click="showConfigDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="submitCustomTask" :disabled="!isAgentReady">{{ t('scenarios.createStart') }}</el-button>
      </template>
    </el-drawer>
  </div>
</template>

<style scoped>
.custom-config-drawer :deep(.el-drawer__body) { padding: 16px 20px; overflow-y: auto; }
.custom-config-drawer :deep(.el-drawer__footer) { border-top: 1px solid var(--border-subtle); padding: 12px 20px; }
</style>
