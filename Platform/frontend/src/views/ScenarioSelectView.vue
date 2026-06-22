<script setup lang="ts">
import { ref, onMounted, computed, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElForm, ElFormItem, ElInput, ElButton, ElDialog, ElMessage, ElCollapse, ElCollapseItem, ElTag, ElCheckbox } from 'element-plus'
import { getScenarioGroups, createTask, startTask, previewPrompt } from '../api'
import type { ScenarioGroup, CodingAgentType, AgentStatus, PromptPreviewItem } from '../types'
import AgentStatusBar from '../components/AgentStatusBar.vue'

const { t } = useI18n()
const router = useRouter()
const route = useRoute()
const groups = ref<ScenarioGroup[]>([])
const selectedScenario = ref<any>(null)
const showDialog = ref(false)
const loading = ref(true)
const selectedAgent = ref<CodingAgentType>('opencode')
const agentStatuses = ref<AgentStatus[]>([])
const promptPreviewItems = ref<PromptPreviewItem[]>([])
const promptPreviewLoading = ref(false)
const agentAvailable = ref(false)
const agentPath = ref<string | null>(null)
const expandedPromptNodes = ref<string[]>([])
const e2ePrompt = ref('')
const e2ePromptEdited = ref(false)
const selectedNodeIds = ref<Set<string>>(new Set())

const isAgentReady = computed(() => {
  const status = agentStatuses.value.find(s => s.agent_type === selectedAgent.value)
  return status?.ready ?? false
})

const groupLabels: Record<string, string> = {
  'full-migration': '全量迁移',
  'incremental-migration': '增量迁移',
  'incremental-feature': '增量功能生成',
  'd2c': 'D2C',
  'evaluation': '评测场景',
  'e2e-test': 'E2E测试',
  'dfx': 'DFX智能定位&修复',
  'custom': '自主编排',
}

const agentLabels: Record<string, string> = {
  'opencode': '⚡ OpenCode',
  'jiuwenswarm': '🐝 JiuwenSwarm',
  'deveco-coder': '🔧 Deveco Coder',
}

const form = ref({
  android_project_path: '',
  target_project_path: '',
  assets_output_path: '',
  max_rounds_review: 2,
  max_rounds_test: 2,
  skip_test: false,
})

function initSelectedNodes(scenario: any) {
  const ids = new Set<string>()
  for (const node of scenario.pipeline.nodes) {
    ids.add(node.id)
  }
  selectedNodeIds.value = ids
}

function toggleNode(nodeId: string) {
  const next = new Set(selectedNodeIds.value)
  if (next.has(nodeId)) next.delete(nodeId)
  else next.add(nodeId)
  selectedNodeIds.value = next
}

function toggleAllNodes() {
  if (!selectedScenario.value) return
  const allIds = selectedScenario.value.pipeline.nodes.map((n: any) => n.id)
  const allSelected = allIds.every((id: string) => selectedNodeIds.value.has(id))
  selectedNodeIds.value = allSelected ? new Set() : new Set(allIds)
}

const allNodesSelected = computed(() => {
  if (!selectedScenario.value) return false
  return selectedScenario.value.pipeline.nodes.every((n: any) => selectedNodeIds.value.has(n.id))
})

function buildPreviewRequest() {
  if (!selectedScenario.value) return null
  const filteredNodes = selectedScenario.value.pipeline.nodes.filter((n: any) => selectedNodeIds.value.has(n.id))
  return {
    android_project_path: form.value.android_project_path,
    target_project_path: form.value.target_project_path,
    assets_output_path: form.value.assets_output_path || undefined,
    coding_agent_type: selectedAgent.value,
    nodes: filteredNodes,
  }
}

let previewTimer: ReturnType<typeof setTimeout> | null = null

function schedulePromptPreview() {
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = setTimeout(() => doFetchPromptPreview(), 300)
}

async function doFetchPromptPreview() {
  const req = buildPreviewRequest()
  if (!req) { promptPreviewItems.value = []; e2ePrompt.value = ''; return }
  promptPreviewLoading.value = true
  try {
    const res = await previewPrompt({
      android_project_path: req.android_project_path || '(not set)',
      target_project_path: req.target_project_path || '(not set)',
      assets_output_path: req.assets_output_path,
      coding_agent_type: req.coding_agent_type,
      nodes: req.nodes,
    })
    promptPreviewItems.value = res.data.prompts
    agentAvailable.value = res.data.agent_available
    agentPath.value = res.data.agent_path
    if (!e2ePromptEdited.value) e2ePrompt.value = res.data.e2e_prompt || ''
  } catch (e) { promptPreviewItems.value = []; e2ePrompt.value = '' }
  finally { promptPreviewLoading.value = false }
}

function onE2ePromptInput() { e2ePromptEdited.value = true }
function resetE2ePrompt() { e2ePromptEdited.value = false; doFetchPromptPreview() }

watch([form, selectedAgent, selectedNodeIds], () => {
  if (showDialog.value) { e2ePromptEdited.value = false; schedulePromptPreview() }
}, { deep: true })

watch(showDialog, (v) => {
  if (v) { e2ePromptEdited.value = false; schedulePromptPreview() }
  else { promptPreviewItems.value = []; e2ePrompt.value = ''; e2ePromptEdited.value = false }
})

onMounted(async () => {
  try {
    const res = await getScenarioGroups()
    groups.value = res.data
    const selectId = route.query.select as string
    if (selectId) {
      for (const g of groups.value) {
        const s = g.scenarios.find(sc => sc.id === selectId)
        if (s) { selectScenario(s); break }
      }
    }
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

function selectScenario(s: any) {
  selectedScenario.value = s
  if (s.pipeline.custom) { router.push({ name: 'orchestrate' }); return }
  initSelectedNodes(s)
  showDialog.value = true
}

function onAgentSelect(agentType: CodingAgentType) { selectedAgent.value = agentType }
function onStatusUpdated(statuses: AgentStatus[]) { agentStatuses.value = statuses }

async function submitTask() {
  if (!selectedScenario.value) return
  if (!form.value.android_project_path || !form.value.target_project_path) {
    ElMessage.warning(t('scenarios.fillPathsWarn')); return
  }
  if (selectedNodeIds.value.size === 0) {
    ElMessage.warning(t('scenarios.selectAtLeastOneNode')); return
  }
  try {
    const allIds = selectedScenario.value.pipeline.nodes.map((n: any) => n.id)
    const isAllSelected = allIds.every((id: string) => selectedNodeIds.value.has(id))
    const selected_nodes = isAllSelected ? undefined : Array.from(selectedNodeIds.value)
    const res = await createTask({
      scenario_id: selectedScenario.value.id,
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      max_rounds_review: form.value.max_rounds_review,
      max_rounds_test: form.value.max_rounds_test,
      skip_test: form.value.skip_test,
      coding_agent_type: selectedAgent.value,
      custom_prompt: e2ePrompt.value || undefined,
      selected_nodes,
    })
    showDialog.value = false
    ElMessage.success(t('scenarios.taskCreated'))
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
    startTask(res.data.id).catch(e => console.error('Failed to start task:', e))
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || t('scenarios.createFailed'))
  }
}
</script>

<template>
  <div class="p-8 max-w-[1400px] mx-auto animate-fade-in">
    <div class="mb-8">
      <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">{{ t('scenarios.title') }}</h2>
      <p class="text-[13px] text-[var(--text-secondary)] mt-1">{{ t('scenarios.description') }}</p>
    </div>

    <AgentStatusBar :selected-agent="selectedAgent" @select="onAgentSelect" @status-updated="onStatusUpdated" />

    <div v-if="loading" class="text-center py-24 text-[var(--text-muted)]">
      <div class="inline-block w-5 h-5 border-2 border-[var(--accent-blue)] border-t-transparent rounded-full animate-spin mb-3" />
      <p class="text-[13px]">{{ t('common.loading') }}</p>
    </div>
    <div v-else>
      <section v-for="g in groups" :key="g.group" class="mb-8 mt-8">
        <div class="flex items-center justify-between mb-4">
          <h3 class="text-[15px] font-semibold text-[var(--text-primary)]">{{ groupLabels[g.group] || g.category }}</h3>
          <span class="text-[12px] text-[var(--text-muted)]">{{ g.scenarios.length }} scenarios</span>
        </div>
        <div class="grid grid-cols-4 gap-3">
          <div
            v-for="s in g.scenarios" :key="s.id"
            @click="selectScenario(s)"
            :class="['group relative rounded-lg cursor-pointer transition-all duration-200 border bg-white overflow-visible', selectedScenario?.id === s.id ? 'border-[var(--accent-blue)] shadow-[0_0_0_1px_var(--accent-blue)]' : 'border-[var(--border-card)] hover:border-[var(--accent-blue)] hover:shadow-[var(--shadow-md)]']"
          >
            <div class="p-3 flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg flex items-center justify-center shrink-0 text-base leading-none overflow-hidden" :style="{ background: s.color + '15', color: s.color }">{{ s.icon }}</div>
              <div class="min-w-0 flex-1">
                <h4 class="text-[12px] font-semibold text-[var(--text-primary)] truncate leading-tight mb-0.5">{{ s.name }}</h4>
                <div class="flex items-center gap-1">
                  <span class="text-[10px] text-[var(--text-muted)]">{{ s.pipeline.nodes.length }} nodes</span>
                  <div class="flex gap-0.5 ml-auto">
                    <span v-for="(node, i) in s.pipeline.nodes.slice(0, 6)" :key="i"
                      class="w-1.5 h-1.5 rounded-full"
                      :style="{ background: node.is_loop ? '#9C27B0' : s.color + '60' }"
                      :title="node.name + (node.is_loop ? ' (loop)' : '')" />
                    <span v-if="s.pipeline.nodes.length > 6" class="text-[8px] text-[var(--text-muted)]">+{{ s.pipeline.nodes.length - 6 }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="absolute left-0 right-0 top-full z-20 mt-1 hidden group-hover:block">
              <div class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-md)] p-3 text-left">
                <p class="text-[11px] text-[var(--text-secondary)] leading-relaxed mb-2">{{ s.description }}</p>
                <div class="flex flex-wrap gap-1 mb-1">
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#f0f4ff] text-[var(--accent-blue)]">输入: {{ s.inputs.join(', ') || '-' }}</span>
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#f0fff4] text-[var(--accent-green)]">输出: {{ s.outputs.join(', ') || '-' }}</span>
                </div>
                <div class="flex flex-wrap gap-0.5 mt-1">
                  <span v-for="agent in s.supported_agents" :key="agent" class="text-[9px] px-1 py-0.5 rounded bg-[#f7f8fa] text-[var(--text-muted)]">{{ agentLabels[agent] || agent }}</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>

    <el-dialog v-model="showDialog" :title="t('scenarios.configure', { name: selectedScenario?.name || '' })" width="820px" :close-on-click-modal="false">
      <el-form label-position="top">
        <el-form-item :label="t('scenarios.androidPath')" required>
          <el-input v-model="form.android_project_path" placeholder="/path/to/android" />
        </el-form-item>
        <el-form-item :label="t('scenarios.targetPath')" required>
          <el-input v-model="form.target_project_path" placeholder="/path/to/harmonyos" />
        </el-form-item>
        <el-form-item :label="t('scenarios.outputPath')">
          <el-input v-model="form.assets_output_path" placeholder="/path/to/output (optional)" />
        </el-form-item>
        <el-form-item :label="t('scenarios.agentType')">
          <div class="flex gap-3">
            <div v-for="agent in (selectedScenario?.supported_agents || ['opencode'])" :key="agent"
              :class="['flex items-center gap-2 px-4 py-2.5 rounded-lg border cursor-pointer transition-all', selectedAgent === agent ? 'border-[var(--accent-blue)] bg-[var(--bg-active)]' : 'border-[var(--border-card)] hover:border-[#c9cdd4]']"
              @click="selectedAgent = agent as CodingAgentType">
              <span class="text-[13px] font-medium">{{ agentLabels[agent] || agent }}</span>
              <span v-if="agentStatuses.find(s => s.agent_type === agent)?.ready" class="text-[10px] text-[var(--accent-green)]">●</span>
            </div>
          </div>
        </el-form-item>
        <div v-if="selectedScenario?.id === 'full-migration-android-to-arkts'" class="grid grid-cols-2 gap-4 mt-2">
          <el-form-item :label="t('scenarios.reviewRounds')">
            <el-input v-model.number="form.max_rounds_review" type="number" :min="1" />
          </el-form-item>
          <el-form-item :label="t('scenarios.testRounds')">
            <el-input v-model.number="form.max_rounds_test" type="number" :min="1" />
          </el-form-item>
        </div>
        <el-form-item :label="t('scenarios.selectNodes')" v-if="selectedScenario?.pipeline.nodes?.length">
          <div class="w-full">
            <div class="flex items-center gap-2 mb-2">
              <button class="text-[12px] text-[var(--accent-blue)] hover:underline cursor-pointer" @click="toggleAllNodes">
                {{ allNodesSelected ? t('scenarios.deselectAll') : t('scenarios.selectAll') }}
              </button>
              <span class="text-[11px] text-[var(--text-muted)]">{{ selectedNodeIds.size }}/{{ selectedScenario?.pipeline.nodes.length }}</span>
            </div>
            <div class="space-y-1 border border-[var(--border-card)] rounded-lg p-3 max-h-[240px] overflow-y-auto">
              <div v-for="(node, index) in selectedScenario?.pipeline.nodes" :key="node.id"
                :class="['flex items-start gap-3 px-3 py-2.5 rounded-md cursor-pointer transition-colors', selectedNodeIds.has(node.id) ? 'bg-[var(--bg-active)]' : 'hover:bg-[var(--bg-hover)]']"
                @click="toggleNode(node.id)">
                <div class="mt-0.5">
                  <el-checkbox :model-value="selectedNodeIds.has(node.id)" @click.stop @change="toggleNode(node.id)" />
                </div>
                <div class="flex-1 min-w-0">
                  <div class="flex items-center gap-2">
                    <span class="text-[12px] text-[var(--text-muted)] font-mono w-5 shrink-0">{{ index + 1 }}</span>
                    <span class="text-[13px] font-medium text-[var(--text-primary)] truncate">{{ node.name }}</span>
                    <el-tag v-if="node.skill" size="small" type="info" class="text-[10px] shrink-0">{{ node.skill }}</el-tag>
                    <el-tag v-if="node.is_loop" size="small" type="warning" class="text-[10px] shrink-0">Loop ×{{ node.max_rounds }}</el-tag>
                  </div>
                  <p v-if="node.description" class="text-[11px] text-[var(--text-muted)] mt-0.5 ml-7 truncate">{{ node.description }}</p>
                  <div v-if="node.sub_nodes?.length" class="mt-1 ml-7 space-y-0.5">
                    <div v-for="sn in node.sub_nodes" :key="sn.id" class="flex items-center gap-1.5">
                      <span class="w-3 h-px bg-[var(--border-card)]" />
                      <span class="text-[11px] text-[var(--text-secondary)]">{{ sn.name }}</span>
                      <el-tag v-if="sn.skill" size="small" type="info" class="text-[9px]">{{ sn.skill }}</el-tag>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </el-form-item>
      </el-form>

      <div v-if="showDialog" class="mt-4 border border-[var(--border-subtle)] rounded-lg">
        <div class="px-3 py-2 bg-[#1e1e2e] text-white/80 text-[12px] flex items-center justify-between rounded-t-lg">
          <span class="flex items-center gap-2">
            <span class="text-white/60 font-medium">{{ t('scenarios.e2ePrompt') }}</span>
            <span class="text-[10px] text-white/40 font-mono">{{ selectedAgent }} {{ agentAvailable ? t('scenarios.available') : t('scenarios.notFound') }}</span>
            <span v-if="agentPath" class="text-[10px] text-white/30 font-mono">{{ agentPath }}</span>
          </span>
          <span class="flex items-center gap-2">
            <span v-if="e2ePromptEdited" class="text-[10px] text-yellow-400 flex items-center gap-1">
              {{ t('scenarios.edited') }}
              <span class="text-[10px] text-[var(--accent-cyan)] cursor-pointer hover:underline" @click="resetE2ePrompt">{{ t('scenarios.reset') }}</span>
            </span>
            <span v-if="promptPreviewLoading" class="text-[10px] text-[var(--accent-cyan)] animate-pulse">{{ t('scenarios.generating') }}</span>
            <span v-else-if="e2ePrompt" class="text-[10px] text-white/40 font-mono">{{ e2ePrompt.length }} chars · {{ e2ePrompt.split('\n').length }} lines</span>
          </span>
        </div>
        <div v-if="!e2ePrompt && !promptPreviewLoading" class="px-4 py-8 text-center text-[12px] text-[var(--text-muted)]">{{ t('scenarios.fillPaths') }}</div>
        <div v-else-if="e2ePrompt || promptPreviewLoading" class="p-0">
          <textarea v-model="e2ePrompt" @input="onE2ePromptInput" :disabled="promptPreviewLoading"
            class="w-full bg-[#1a1a2e] text-[#e0e0e0] text-[11px] leading-[1.6] font-mono p-3 rounded-b-lg border-0 outline-none resize-y min-h-[200px] max-h-[400px] overflow-auto"
            :placeholder="promptPreviewLoading ? t('scenarios.generating') : t('scenarios.editPrompt')" spellcheck="false"></textarea>
        </div>
      </div>

      <div v-if="promptPreviewItems.length > 0" class="mt-3 border border-[var(--border-subtle)] rounded-lg">
        <el-collapse v-model="expandedPromptNodes" class="prompt-collapse">
          <el-collapse-item :title="t('scenarios.perNodePrompt')" name="__header__">
            <template #title>
              <div class="flex items-center gap-2 text-[12px] text-[var(--text-muted)] px-1">
                <span>{{ t('scenarios.perNodePrompt') }}</span>
                <span class="text-[10px]">({{ promptPreviewItems.length }} {{ t('scenarios.nodes') }})</span>
              </div>
            </template>
            <el-collapse v-model="expandedPromptNodes" class="prompt-collapse">
              <el-collapse-item v-for="item in promptPreviewItems" :key="item.node_id" :name="item.node_id">
                <template #title>
                  <div class="flex items-center gap-2 text-[12px]">
                    <span class="font-medium">{{ item.node_name }}</span>
                    <el-tag v-if="item.skill" size="small" type="info" class="text-[10px]">{{ item.skill }}</el-tag>
                    <el-tag v-if="item.subagent_type" size="small" type="warning" class="text-[10px]">{{ item.subagent_type }}</el-tag>
                    <span class="text-[10px] text-[var(--text-muted)] font-mono">{{ item.prompt.length }} chars</span>
                  </div>
                </template>
                <pre class="text-[11px] text-[var(--text-secondary)] whitespace-pre-wrap break-all bg-[#f8f9fa] p-3 rounded font-mono max-h-[300px] overflow-y-auto">{{ item.prompt }}</pre>
              </el-collapse-item>
            </el-collapse>
          </el-collapse-item>
        </el-collapse>
      </div>

      <template #footer>
        <el-button @click="showDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="submitTask">{{ t('scenarios.createStart') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.prompt-collapse :deep(.el-collapse-item__header) { height: auto !important; line-height: 1.5 !important; padding: 4px 0 !important; }
.prompt-collapse :deep(.el-collapse-item__wrap) { border-bottom: none !important; }
.prompt-collapse :deep(.el-collapse-item__content) { padding: 0 8px 8px !important; }
textarea { scrollbar-width: thin; scrollbar-color: #444 #1a1a2e; }
textarea::-webkit-scrollbar { width: 6px; }
textarea::-webkit-scrollbar-thumb { background: #444; border-radius: 3px; }
textarea::-webkit-scrollbar-track { background: #1a1a2e; }
</style>
