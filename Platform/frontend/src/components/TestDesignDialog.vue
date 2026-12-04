<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus/es/components/message/index'
import { RefreshLeft } from '@element-plus/icons-vue'
import type { TableInstance } from 'element-plus'
import {
  createTask,
  getSkills,
  pullSkillStream,
  startTask,
} from '../api'
import {
  assertTaskAgentSelection,
  buildStaticPromptPreview,
  withReportLanguage,
} from '../features/tasks/taskRequest'
import {
  createWorkflowInputValues,
} from '../features/scenarios/workflowForm'
import api from '../api'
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

// Skill 下拉选择支持
const availableSkills = ref<Array<{ name: string; description: string; source: string }>>([])
const localSkillNames = ref<Set<string>>(new Set())
const skillFilterQuery = ref('')
const workflowInputValues = ref<Record<string, unknown>>({})
const initialNodeSkills = ref<Record<string, string>>({})

// Matrix 预设 skill（与 ScenarioSelectView 保持一致）
const matrixSkillSeeds = [
  { name: 'feature-checklist-gen', description: '从 Android 源码逆向生成功能树并输出功能清单。', homepage: 'https://gitcode.com/openharmony-skills/feature-checklist-gen' },
  { name: 'testcase-gen', description: '基于功能清单生成测试意图并分流为四组。', homepage: 'https://gitcode.com/openharmony-skills/testcase-gen' },
]

async function loadSkills() {
  try {
    const res = await getSkills()
    const skills: Array<{ name: string; description: string; source: string }> = []
    const localNames = new Set<string>()
    for (const cat of Object.values(res.data.categories || {})) {
      for (const skill of (cat as any).skills || []) {
        skills.push({
          name: skill.name,
          description: skill.description || '',
          source: skill.source === 'matrix' ? 'Matrix' : skill.source === 'modelscope' ? 'ModelScope' : '本地',
        })
        localNames.add(skill.name)
      }
    }
    localSkillNames.value = localNames
    for (const seed of matrixSkillSeeds) {
      if (!localNames.has(seed.name)) {
        skills.push({ ...seed, source: 'Matrix' })
      }
    }
    availableSkills.value = skills
  } catch {
    localSkillNames.value = new Set()
    availableSkills.value = matrixSkillSeeds.map(s => ({ ...s, source: 'Matrix' }))
  }
}

const filteredSkills = computed(() => {
  const q = skillFilterQuery.value.toLowerCase().trim()
  if (!q) return availableSkills.value
  return availableSkills.value.filter(s =>
    s.name.toLowerCase().includes(q) ||
    s.description.toLowerCase().includes(q) ||
    s.source.toLowerCase().includes(q),
  )
})

function filterSkills(query: string) {
  skillFilterQuery.value = query
}

// YAML 中声明的默认 Skill（排除 ${} 引用型）
const nodeDefaultSkill = computed<Record<string, string>>(() => {
  const map: Record<string, string> = {}
  for (const node of props.scenario?.pipeline?.nodes ?? []) {
    const skill = node?.agent?.skill
    if (typeof skill === 'string' && skill && !skill.includes('${')) {
      map[node.id] = skill
    }
  }
  return map
})

function updateNodeSkill(nodeId: string, skillName: string) {
  workflowInputValues.value = {
    ...workflowInputValues.value,
    [`${nodeId}_skill`]: skillName,
  }
}

function resetNodeSkill(nodeId: string) {
  const def = nodeDefaultSkill.value[nodeId]
    || initialNodeSkills.value[nodeId]
  if (def) updateNodeSkill(nodeId, def)
}

// 从 pipeline.inputs 中收集 skill-select 类型的输入
const skillSelectInputs = computed(() => {
  const inputs = props.scenario?.pipeline?.inputs || {}
  return Object.entries(inputs).filter(
    ([, spec]) => (spec as any)?.ui?.component === 'skill-select',
  )
})

async function ensureRemoteSkillsPulled(skillInputs: Record<string, unknown>): Promise<boolean> {
  const notInstalled: Array<{ name: string; homepage: string }> = []
  for (const value of Object.values(skillInputs)) {
    const skillName = String(value || '')
    if (!skillName) continue
    const seed = matrixSkillSeeds.find(s => s.name === skillName)
    if (!seed?.homepage) continue
    if (!localSkillNames.value.has(skillName)) {
      notInstalled.push({ name: seed.name, homepage: seed.homepage })
    }
  }
  if (notInstalled.length === 0) return true
  for (const { name, homepage } of notInstalled) {
    try {
      await pullSkillStream(
        { platform: 'matrix', name, repository: homepage, force: false },
        { onProgress: () => {} },
      )
    } catch (e: any) {
      ElMessage.error(`拉取「${name}」失败: ${e?.message || '未知错误'}`)
      return false
    }
  }
  ElMessage.success(`${notInstalled.length} 个 Skill 已成功拉取到本地`)
  await loadSkills()
  return true
}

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
  'copilot': t('agentLabels.copilot'),
  'dsh': t('agentLabels.dsh'),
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
  // 对于 agent 节点，如果用户选择了 skill，优先显示 skill 描述
  if (node?.type === 'agent' && node?.id) {
    const skillName = workflowInputValues.value[node.id + '_skill'] as string
    if (skillName) {
      const skill = availableSkills.value.find(s => s.name === skillName)
      if (skill?.description) return skill.description
    }
  }
  if (node?.description) return node.description
  if (!node?.id) return ''
  return t(`nodeData.${node.id}.description`)
}

let previewTimer: ReturnType<typeof setTimeout> | null = null

// 加载安卓工程列表
async function loadProjects() {
  projectLoading.value = true
  try {
    const res = await api.get('/projects')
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

function doFetchPromptPreview() {
  const preview = buildStaticPromptPreview(
    props.scenario,
    props.selectedAgent,
    props.agentStatuses,
  )
  promptPreviewItems.value = preview.items
  agentAvailable.value = preview.agentAvailable
  agentPath.value = preview.agentPath
  promptPreviewLoading.value = false
}

function onE2ePromptInput() { e2ePromptEdited.value = true }
function resetE2ePrompt() {
  e2ePrompt.value = ''
  e2ePromptEdited.value = false
  doFetchPromptPreview()
}

// 打开时初始化
watch(visible, (v) => {
  if (v && props.scenario) {
    selectedNodeIds.value = new Set()
    selectedProjectId.value = ''
    androidPath.value = ''
    e2ePromptEdited.value = false
    promptPreviewItems.value = []
    e2ePrompt.value = ''
    // 初始化 workflow inputs（含 skill-select 默认值）
    const pipelineInputs = props.scenario.pipeline?.inputs || {}
    const baseValues = createWorkflowInputValues(pipelineInputs)
    // 为 agent 节点填充 ${} 引用型 skill 的默认值
    const nodeSkillDefaults: Record<string, string> = {}
    for (const node of props.scenario.pipeline?.nodes ?? []) {
      const skill = node?.agent?.skill
      if (typeof skill === 'string' && skill && !skill.includes('${')) {
        nodeSkillDefaults[`${node.id}_skill`] = skill
      }
    }
    workflowInputValues.value = { ...baseValues, ...nodeSkillDefaults }
    // 快照初始 Skill 值，用于"恢复默认"
    const skillSnap: Record<string, string> = {}
    for (const node of props.scenario.pipeline?.nodes ?? []) {
      const val = workflowInputValues.value[`${node.id}_skill`] as string | undefined
      if (val) skillSnap[node.id] = val
    }
    initialNodeSkills.value = skillSnap
    // 加载 Skills 列表
    loadSkills()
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
  // 没有 agent.skill 的节点禁用提示词详情
  if (!node?.agent?.skill) return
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
  return row.type === 'agent' && Boolean(row.agent?.skill)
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
    const requestedAgent = props.selectedAgent
    const allIds = props.scenario.pipeline.nodes.map(n => n.id)
    const isAllSelected = allIds.every(id => selectedNodeIds.value.has(id))
    const selected_nodes = isAllSelected ? undefined : Array.from(selectedNodeIds.value)
    // 收集 skill-select 类型的输入值
    const pipelineInputs = props.scenario.pipeline?.inputs || {}
    const skillInputs: Record<string, unknown> = {}
    for (const [name, spec] of Object.entries(pipelineInputs)) {
      if ((spec as any)?.ui?.component === 'skill-select' && workflowInputValues.value[name]) {
        skillInputs[name] = workflowInputValues.value[name]
      }
    }
    if (!(await ensureRemoteSkillsPulled(skillInputs))) return
    const res = await createTask(withReportLanguage({
      scenario_id: props.scenario.id,
      android_project_path: androidPath.value,
      target_project_path: androidPath.value, // 后端必填，复用同一路径
      coding_agent_type: requestedAgent,
      custom_prompt: e2ePrompt.value || undefined,
      selected_nodes,
      project_id: selectedProjectId.value,
      workflow_inputs: { ...skillInputs },
    }, locale.value))
    assertTaskAgentSelection(requestedAgent, res.data)
    visible.value = false
    ElMessage.success(t('scenarios.taskCreated'))
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
    startTask(res.data.id).catch(e => console.error('Failed to start task:', e))
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || e.message || t('scenarios.createFailed'))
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
        <el-table-column label="Skill" width="230">
          <template #default="{ row }">
            <div v-if="row.type === 'agent' && row.agent?.skill" class="flex items-center skill-cell">
              <el-select
                :model-value="(workflowInputValues[row.id + '_skill'] as string) || ''"
                size="small"
                filterable
                fit-input-width
                :filter-method="filterSkills"
                placeholder="搜索 Skill"
                style="width: 180px"
                @update:model-value="(v: string) => updateNodeSkill(row.id, v)"
                @visible-change="(v: boolean) => { if (!v) skillFilterQuery = '' }"
                @click.stop
              >
                <el-option
                  v-for="skill in filteredSkills"
                  :key="skill.name"
                  :label="skill.name"
                  :value="skill.name"
                >
                  <el-tooltip placement="right" effect="light" :show-after="200" :hide-after="0" :offset="16" :disabled="!skill.description" popper-class="skill-desc-popper">
                    <template #content>
                      <div style="max-width: 260px; font-size: 11px; line-height: 1.5; word-break: break-word;">{{ skill.description }}</div>
                    </template>
                    <div class="flex items-center" style="width: 150px; height: 100%;">
                      <span class="text-[12px] truncate text-[var(--text-primary)]" style="max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">{{ skill.name }}</span>
                      <span class="ml-auto text-[7px] text-[var(--text-muted)] whitespace-nowrap">{{ skill.source }}</span>
                    </div>
                  </el-tooltip>
                </el-option>
              </el-select>
              <el-button
                size="small"
                text
                class="skill-action-btn"
                title="恢复默认 Skill"
                @click.stop="resetNodeSkill(row.id)"
              >
                <el-icon><RefreshLeft /></el-icon>
              </el-button>
            </div>
            <span v-else class="text-[11px] text-[var(--text-muted)]">—</span>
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
.skill-action-btn { padding: 4px; }
.skill-cell { gap: 2px; }
</style>

<style>
/* 全局样式：限制提示框宽度（teleport 内容在 scoped 外） */
.skill-desc-popper { max-width: 280px !important; }
.skill-desc-popper .el-popper__content { max-width: 260px !important; word-break: break-word; }
.el-select-dropdown__item { padding-left: 8px !important; padding-right: 8px !important; }
</style>
