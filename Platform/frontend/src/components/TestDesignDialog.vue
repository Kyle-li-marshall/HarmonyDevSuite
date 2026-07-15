<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElDrawer, ElForm, ElFormItem, ElInput, ElButton, ElTag, ElDialog, ElTable, ElTableColumn, ElMessage, ElSelect, ElOption } from 'element-plus'
import type { TableInstance } from 'element-plus'
import { createTask, startTask, previewPrompt } from '../api'
import axios from 'axios'
import type { Scenario, CodingAgentType, AgentStatus, PromptPreviewItem } from '../types'

const { t, locale } = useI18n()
const props = defineProps<{
  modelValue: boolean
  scenario: Scenario | null
  selectedAgent: CodingAgentType
  agentStatuses: AgentStatus[]
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void
  (e: 'update:selectedAgent', v: CodingAgentType): void
}>()

const router = useRouter()
const creating = ref(false)
const drawerFullscreen = ref(false)
const androidPath = ref('')
const selectedProjectId = ref<string>('')
const projectList = ref<{ id: string; name: string; path: string }[]>([])
const projectLoading = ref(false)
const selectedNodeIds = ref<Set<string>>(new Set())
const nodeTableRef = ref<TableInstance | null>(null)
const promptPreviewItems = ref<PromptPreviewItem[]>([])
const promptPreviewLoading = ref(false)
const promptDialogVisible = ref(false)
const currentPromptItem = ref<PromptPreviewItem | null>(null)
const e2ePrompt = ref('')
const e2ePromptEdited = ref(false)
const agentAvailable = ref(false)
const agentPath = ref<string | null>(null)

// 当前选中的安卓工程
const selectedProject = computed(() => {
  return projectList.value.find(p => p.id === selectedProjectId.value) || null
})

// 基于已有的 agentStatuses prop 计算实时可用性，避免 preview API 未调用时显示误报
const agentReady = computed(() => {
  const status = props.agentStatuses.find(s => s.agent_type === props.selectedAgent)
  return status?.ready ?? false
})
const agentResolvedPath = computed(() => {
  const status = props.agentStatuses.find(s => s.agent_type === props.selectedAgent)
  return status?.path ?? null
})

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v),
})

const agentLabels = computed<Record<string, string>>(() => ({
  'opencode': t('agentLabels.opencode'),
  'jiuwenswarm': t('agentLabels.jiuwenswarm'),
  'deveco-coder': t('agentLabels.deveco-coder'),
}))

function scenarioName(s: any): string {
  if (!s?.id) return s?.name || ''
  return t(`scenarioData.${s.id}.name`, s.name || '')
}

function nodeName(node: any): string {
  if (node?.name) return node.name
  if (!node?.id) return ''
  return t(`nodeData.${node.id}.name`)
}

function nodeDesc(node: any): string {
  if (node?.description) return node.description
  if (!node?.id) return ''
  return t(`nodeData.${node.id}.description`)
}

let previewTimer: ReturnType<typeof setTimeout> | null = null

// 加载安卓工程列表
async function loadProjects() {
  projectLoading.value = true
  try {
    const res = await axios.get('/api/projects')
    projectList.value = res.data.map((p: any) => ({
      id: p.id,
      name: p.name,
      path: p.path,
    }))
  } catch (e) {
    projectList.value = []
  } finally {
    projectLoading.value = false
  }
}

// 选中安卓工程时同步 androidPath
function onProjectChange() {
  const proj = selectedProject.value
  if (proj) {
    androidPath.value = proj.path
  } else {
    androidPath.value = ''
  }
}

function schedulePromptPreview() {
  if (previewTimer) clearTimeout(previewTimer)
  previewTimer = setTimeout(() => doFetchPromptPreview(), 300)
}

async function doFetchPromptPreview() {
  if (!props.scenario) {
    promptPreviewItems.value = []
    e2ePrompt.value = ''
    return
  }
  // 路径为空时用占位符预览，让用户能立即看到提示词模板
  const pathForPreview = androidPath.value || '/path/to/android'
  promptPreviewLoading.value = true
  try {
    const res = await previewPrompt({
      android_project_path: pathForPreview,
      target_project_path: pathForPreview,
      coding_agent_type: props.selectedAgent,
      nodes: props.scenario.pipeline.nodes,
      report_language: locale.value === 'en' ? 'en' : 'zh',
    })
    promptPreviewItems.value = res.data.prompts
    agentAvailable.value = res.data.agent_available
    agentPath.value = res.data.agent_path
    if (!e2ePromptEdited.value) e2ePrompt.value = res.data.e2e_prompt || ''
  } catch (e) {
    promptPreviewItems.value = []
    e2ePrompt.value = ''
  } finally {
    promptPreviewLoading.value = false
  }
}

function onE2ePromptInput() { e2ePromptEdited.value = true }
function resetE2ePrompt() { e2ePromptEdited.value = false; doFetchPromptPreview() }

// 打开时初始化
watch(visible, (v) => {
  if (v && props.scenario) {
    selectedNodeIds.value = new Set()
    selectedProjectId.value = ''
    androidPath.value = ''
    e2ePromptEdited.value = false
    promptPreviewItems.value = []
    e2ePrompt.value = ''
    // 加载项目空间站列表
    loadProjects()
    // 打开时立即预览提示词（用占位路径）
    schedulePromptPreview()
    nextTick(() => {
      const table = nodeTableRef.value
      if (!table || !props.scenario) return
      table.clearSelection()
      table.toggleAllSelection()
    })
  } else {
    promptPreviewItems.value = []
    e2ePrompt.value = ''
    e2ePromptEdited.value = false
  }
})

watch([androidPath, () => props.selectedAgent], () => {
  if (visible.value) {
    e2ePromptEdited.value = false
    schedulePromptPreview()
  }
})

function toggleNode(nodeId: string) {
  const table = nodeTableRef.value
  if (!table || !props.scenario) return
  const node = props.scenario.pipeline.nodes.find(n => n.id === nodeId)
  if (!node) return
  const isSelected = selectedNodeIds.value.has(nodeId)
  table.toggleRowSelection(node, !isSelected)
}

const allNodesSelected = computed(() => {
  if (!props.scenario) return false
  return props.scenario.pipeline.nodes.every(n => selectedNodeIds.value.has(n.id))
})

function toggleAllNodes() {
  const table = nodeTableRef.value
  if (!table || !props.scenario) return
  if (allNodesSelected.value) {
    table.clearSelection()
  } else {
    table.toggleAllSelection()
  }
}

function onTableSelectionChange(selection: any[]) {
  selectedNodeIds.value = new Set(selection.map((row: any) => row.id))
}

function onAgentClick(agent: string) {
  emit('update:selectedAgent', agent as CodingAgentType)
}

function getPromptItem(nodeId: string): PromptPreviewItem | undefined {
  return promptPreviewItems.value.find(item => item.node_id === nodeId)
}

function openPromptDialog(nodeId: string) {
  const node = props.scenario?.pipeline.nodes.find(n => n.id === nodeId)
  // 没有 skill 的节点禁用提示词详情
  if (!node?.skill) return
  const item = getPromptItem(nodeId)
  if (item) {
    currentPromptItem.value = item
    promptDialogVisible.value = true
  } else if (promptPreviewLoading.value) {
    currentPromptItem.value = null
    promptDialogVisible.value = true
  }
}

function canOpenPrompt(row: any): boolean {
  return Boolean(row.skill)
}

async function submit() {
  if (!props.scenario) return
  if (!selectedProjectId.value) {
    ElMessage.warning(t('scenarios.selectProjectRequired'))
    return
  }
  if (!androidPath.value) {
    ElMessage.warning(t('scenarios.androidPathRequired'))
    return
  }
  if (selectedNodeIds.value.size === 0) {
    ElMessage.warning(t('scenarios.selectNodeRequired'))
    return
  }
  creating.value = true
  try {
    const allIds = props.scenario.pipeline.nodes.map(n => n.id)
    const isAllSelected = allIds.every(id => selectedNodeIds.value.has(id))
    const selected_nodes = isAllSelected ? undefined : Array.from(selectedNodeIds.value)
    const res = await createTask({
      scenario_id: props.scenario.id,
      android_project_path: androidPath.value,
      target_project_path: androidPath.value, // 后端必填，复用同一路径
      coding_agent_type: props.selectedAgent,
      custom_prompt: e2ePrompt.value || undefined,
      selected_nodes,
      project_id: selectedProjectId.value,
      report_language: locale.value === 'en' ? 'en' : 'zh',
    })
    visible.value = false
    ElMessage.success(t('scenarios.taskCreated'))
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
    startTask(res.data.id).catch(e => console.error('Failed to start task:', e))
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || t('scenarios.createFailed'))
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <el-drawer v-model="visible" :title="scenarioName(scenario)" direction="rtl" :size="drawerFullscreen ? '100%' : '800px'" :close-on-click-modal="true" class="test-design-drawer">
    <template #header>
      <div class="flex items-center justify-between w-full pr-2">
        <span class="text-[16px] font-medium text-[var(--text-primary)] truncate">{{ scenarioName(scenario) }}</span>
        <el-button text size="small" @click="drawerFullscreen = !drawerFullscreen" class="!p-1 !h-7">
          <svg v-if="!drawerFullscreen" viewBox="0 0 1024 1024" width="14" height="14" fill="currentColor"><path d="M928 64H672c-19.2 0-32 12.8-32 32s12.8 32 32 32h176L553.6 412.8c-12.8 12.8-12.8 32 0 44.8s32 12.8 44.8 0L892.8 176v176c0 19.2 12.8 32 32 32s32-12.8 32-32V96c0-19.2-12.8-32-32-32zM176 892.8L412.8 656c12.8-12.8 32-12.8 44.8 0s12.8 32 0 44.8L220.8 937.6H396.8c19.2 0 32 12.8 32 32s-12.8 32-32 32H96c-19.2 0-32-12.8-32-32V624c0-19.2 12.8-32 32-32s32 12.8 32 32v176L336 656z"/></svg>
          <svg v-else viewBox="0 0 1024 1024" width="14" height="14" fill="currentColor"><path d="M672 64h176c19.2 0 32 12.8 32 32v176l-236.8 236.8c-12.8 12.8-12.8 32 0 44.8s32 12.8 44.8 0L924.8 176v176c0 19.2 12.8 32 32 32s32-12.8 32-32V96c0-19.2-12.8-32-32-32H672c-19.2 0-32 12.8-32 32s12.8 32 32 32zM176 937.6L412.8 700.8c12.8-12.8 32-12.8 44.8 0s12.8 32 0 44.8L220.8 937.6H396.8c19.2 0 32 12.8 32 32s-12.8 32-32 32H96c-19.2 0-32-12.8-32-32V624c0-19.2 12.8-32 32-32s32 12.8 32 32v176z"/></svg>
        </el-button>
      </div>
    </template>
    <el-form label-width="180px">
      <el-form-item :label="t('scenarios.selectProject')" required>
        <el-select
          v-model="selectedProjectId"
          :placeholder="t('scenarios.selectProjectPlaceholder')"
          :loading="projectLoading"
          class="w-full"
          filterable
          @change="onProjectChange"
        >
          <el-option
            v-for="item in projectList"
            :key="item.id"
            :label="item.name + ' (' + item.path + ')'"
            :value="item.id"
          />
        </el-select>
      </el-form-item>
      <el-form-item :label="t('scenarios.codingAgent')">
        <div class="flex gap-2">
          <div v-for="agent in (scenario?.supported_agents || ['opencode'])" :key="agent"
            :class="['flex items-center gap-1.5 px-2.5 py-1 rounded-md border cursor-pointer transition-all', selectedAgent === agent ? 'border-[var(--accent-blue)] bg-[var(--bg-active)]' : 'border-[var(--border-card)] hover:border-[#c9cdd4]']"
            @click.stop="onAgentClick(agent)">
            <span class="text-[12px] font-medium">{{ agentLabels[agent] || agent }}</span>
            <span v-if="agentStatuses.find(s => s.agent_type === agent)?.ready" class="text-[9px] text-[var(--accent-green)]">●</span>
          </div>
        </div>
      </el-form-item>
    </el-form>

    <!-- 执行节点表格 -->
    <div v-if="scenario?.pipeline.nodes?.length" class="mt-4">
      <div class="flex items-center gap-2 mb-2">
        <span class="text-[13px] font-medium text-[var(--text-primary)]">{{ t('scenarios.executionNodes') }}</span>
        <span class="text-[11px] text-[var(--text-muted)]">{{ selectedNodeIds.size }}/{{ scenario?.pipeline.nodes.length }}</span>
      </div>
      <el-table ref="nodeTableRef" :data="scenario?.pipeline.nodes || []" max-height="280" size="small" border row-key="id" @row-click="(row: any) => toggleNode(row.id)" @selection-change="onTableSelectionChange" class="node-table">
        <el-table-column type="selection" width="40" :selectable="() => true" />
        <el-table-column type="index" :label="t('scenarios.nodeIndex')" width="55" align="center" />
        <el-table-column prop="name" :label="t('scenarios.nodeName')" min-width="120" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="text-[12px] font-medium text-[var(--text-primary)]">{{ nodeName(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="skill" label="Skill" width="140" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="text-[11px] text-[var(--text-secondary)]">{{ row.skill }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="description" :label="t('scenarios.nodeDesc')" min-width="200" show-overflow-tooltip>
          <template #default="{ row }">
            <span class="text-[11px] text-[var(--text-muted)]">{{ nodeDesc(row) }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="t('scenarios.operation')" width="100" fixed="right">
          <template #default="{ row }">
            <span
              :class="['text-[11px] whitespace-nowrap', canOpenPrompt(row) ? 'text-[var(--accent-blue)] hover:underline cursor-pointer' : 'text-[var(--text-muted)] cursor-not-allowed opacity-50']"
              @click.stop="canOpenPrompt(row) && openPromptDialog(row.id)">
              {{ t('scenarios.promptDetail') }}
            </span>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- E2E 提示词 -->
    <div v-if="visible" class="mt-4 border border-[var(--border-subtle)] rounded-lg">
      <div class="px-3 py-2 bg-[#1e1e2e] text-white/80 text-[12px] flex items-center justify-between rounded-t-lg">
        <span class="flex items-center gap-2">
          <span class="text-white/60 font-medium">{{ t('scenarios.e2ePrompt') }}</span>
          <span class="text-[10px] text-white/40 font-mono">{{ props.selectedAgent }} {{ (agentReady || agentAvailable) ? t('scenarios.available') : t('scenarios.notFound') }}</span>
          <span v-if="agentResolvedPath || agentPath" class="text-[10px] text-white/30 font-mono">{{ agentResolvedPath || agentPath }}</span>
        </span>
        <span class="flex items-center gap-2">
          <span v-if="e2ePromptEdited" class="text-[10px] text-yellow-400 flex items-center gap-1">
            {{ t('scenarios.edited') }}
            <span class="text-[10px] text-[var(--accent-cyan)] cursor-pointer hover:underline" @click.stop="resetE2ePrompt">{{ t('scenarios.reset') }}</span>
          </span>
          <span v-if="promptPreviewLoading" class="text-[10px] text-[var(--accent-cyan)] animate-pulse">{{ t('scenarios.generating') }}</span>
          <span v-else-if="e2ePrompt" class="text-[10px] text-white/40 font-mono">{{ e2ePrompt.length }} chars · {{ e2ePrompt.split('\n').length }} lines</span>
        </span>
      </div>
      <div v-if="!e2ePrompt && !promptPreviewLoading" class="px-4 py-8 text-center text-[12px] text-[var(--text-muted)]">{{ t('scenarios.generating') }}</div>
      <div v-else-if="e2ePrompt || promptPreviewLoading" class="p-0">
        <textarea v-model="e2ePrompt" @input="onE2ePromptInput" :disabled="promptPreviewLoading"
          class="w-full bg-[#1a1a2e] text-[#e0e0e0] text-[11px] leading-[1.6] font-mono p-3 rounded-b-lg border-0 outline-none resize-y min-h-[200px] max-h-[400px] overflow-auto"
          :placeholder="promptPreviewLoading ? t('scenarios.generating') : t('scenarios.editPrompt')" spellcheck="false"></textarea>
      </div>
    </div>
    <!-- 提示词详情弹窗 -->
    <el-dialog v-model="promptDialogVisible" :title="currentPromptItem?.node_name || t('scenarios.promptDetail')" width="720px" :close-on-click-modal="true" class="prompt-detail-dialog" append-to-body>
      <div v-if="currentPromptItem" class="flex items-center gap-2 mb-2">
        <el-tag v-if="currentPromptItem.skill" size="small" type="info" class="text-[10px]">{{ currentPromptItem.skill }}</el-tag>
        <el-tag v-if="currentPromptItem.subagent_type" size="small" type="warning" class="text-[10px]">{{ currentPromptItem.subagent_type }}</el-tag>
        <span class="text-[10px] text-[var(--text-muted)] font-mono">{{ currentPromptItem.prompt.length }} chars</span>
      </div>
      <pre v-if="currentPromptItem" class="text-[11px] text-[var(--text-secondary)] whitespace-pre-wrap break-all bg-[#f8f9fa] p-3 rounded font-mono max-h-[500px] overflow-y-auto">{{ currentPromptItem.prompt }}</pre>
      <div v-else class="px-4 py-12 text-center text-[12px] text-[var(--text-muted)]">
        <div class="inline-block w-4 h-4 border-2 border-[var(--accent-blue)] border-t-transparent rounded-full animate-spin mb-2 align-middle" />
        <span>{{ t('scenarios.promptGenerating') }}</span>
      </div>
    </el-dialog>

    <template #footer>
      <el-button @click="visible = false">{{ t('scenarios.cancel') }}</el-button>
      <el-button type="primary" :loading="creating" @click="submit">{{ t('scenarios.createAndStart') }}</el-button>
    </template>
  </el-drawer>
</template>

<style scoped>
.test-design-drawer :deep(.el-drawer__body) { padding: 16px 20px; overflow-y: auto; }
.test-design-drawer :deep(.el-drawer__footer) { border-top: 1px solid var(--border-subtle); padding: 12px 20px; }
.node-table :deep(.el-table__row) { cursor: pointer; }
.prompt-collapse :deep(.el-collapse-item__header) { height: auto !important; line-height: 1.5 !important; padding: 4px 0 !important; }
.prompt-collapse :deep(.el-collapse-item__wrap) { border-bottom: none !important; }
.prompt-collapse :deep(.el-collapse-item__content) { padding: 0 8px 8px !important; }
textarea { scrollbar-width: thin; scrollbar-color: #444 #1a1a2e; }
textarea::-webkit-scrollbar { width: 6px; }
textarea::-webkit-scrollbar-thumb { background: #444; border-radius: 3px; }
textarea::-webkit-scrollbar-track { background: #1a1a2e; }
</style>
