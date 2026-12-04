<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, watch, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { QuestionFilled, ArrowUp, FolderOpened, Document, RefreshLeft } from '@element-plus/icons-vue'
import type { TableInstance } from 'element-plus'
import api, {
  createTask,
  getAndroidStudioMcpStatus,
  getDevices,
  getEnvironmentConfig,
  getFeatureTreeFromProject,
  getFeatureTreeSource,
  getHomeGraphStatus,
  getMcpLibrary,
  getScenarioGroups,
  getSkills,
  getTask,
  getTaskArtifact,
  pullSkillStream,
  startTask,
} from '../api'
import type { DeviceInfo } from '../api'
import type { AgentStatus, CodingAgentType, EnvironmentConfig, McpInstance, PromptPreviewItem, Scenario, ScenarioGroup } from '../types'
import AgentStatusBar from '../components/AgentStatusBar.vue'
import TestDesignDialog from '../components/TestDesignDialog.vue'
import WorkflowInputForm from '../components/WorkflowInputForm.vue'
import CangjieSetupGuideDrawer from '../components/CangjieSetupGuideDrawer.vue'
import { benchmarkCases } from '../features/scenarios/benchmarkCases'
import { isScenarioAvailable, isScenarioGroupVisible } from '../features/scenarios/availability'
import { createEnvironmentConfigForm } from '../features/environment/environmentConfigModel'
import {
  buildEnvironmentReadiness,
  countOnlineDevices,
  environmentScenarioIdFor,
} from '../features/environment/environmentReadiness'
import {
  hasScenarioSpecialComponent,
  specialComponentForKey,
  scenarioUsesGenericForm,
  projectPathSelectProps,
} from '../features/scenarios/specialComponents'
import {
  createWorkflowInputValues,
  normalizeWorkflowInputValues,
  validateWorkflowInputValues,
} from '../features/scenarios/workflowForm'
import {
  assertTaskAgentSelection,
  buildStaticPromptPreview,
  withReportLanguage,
} from '../features/tasks/taskRequest'
import { normalizeFeatureTree } from '../utils/featureTree'
import type { FeatureTreeNode } from '../utils/featureTree'

const props = withDefaults(defineProps<{
  embedded?: boolean
  scenario?: Scenario | null
  preferredAgent?: CodingAgentType
}>(), {
  embedded: false,
  scenario: null,
  preferredAgent: 'opencode',
})
const emit = defineEmits<{
  closed: []
  'agent-selected': [agentType: CodingAgentType]
}>()

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const groups = ref<ScenarioGroup[]>([])
const selectedScenario = ref<any>(null)
const showDialog = ref(false)
const drawerContentReady = ref(false)
const drawerFullscreen = ref(false)
const showTestDesignDialog = ref(false)
const loading = ref(true)
const selectedAgent = ref<CodingAgentType>(props.preferredAgent)
const agentStatuses = ref<AgentStatus[]>([])
const promptPreviewItems = ref<PromptPreviewItem[]>([])
const promptPreviewLoading = ref(false)
const agentAvailable = ref(false)
const agentPath = ref<string | null>(null)
const availableSkills = ref<Array<{ name: string; description: string; source: string }>>([])
const localSkillNames = ref<Set<string>>(new Set())
const skillFilterQuery = ref('')
const pullProgress = ref<{ visible: boolean; percent: number; message: string; skillName: string }>({
  visible: false, percent: 0, message: '', skillName: '',
})

watch(() => props.preferredAgent, (agentType) => {
  if (agentType !== selectedAgent.value) selectedAgent.value = agentType
})

watch(selectedAgent, (agentType) => {
  emit('agent-selected', agentType)
})

const matrixSkillSeeds = [
  { name: 'hmos-arkui-develop-skill', description: '编写、审查或改进 ArkUI 代码，覆盖状态管理、组件结构、布局、动画和导航等开发场景。', homepage: 'https://gitcode.com/openharmony-skills/hmos-arkui-develop-skill' },
  { name: 'hmos-arkts-knowledge-retriever', description: '检索 ArkTS 语言指南，为代码开发、审查和调试提供可追溯的语法与 API 参考。', homepage: 'https://gitcode.com/openharmony-skills/hmos-arkts-knowledge-retriever' },
  { name: 'hmos-jscrash-analysis', description: '分析 HarmonyOS/OpenHarmony 应用的 JS Crash 日志，定位 ArkTS/JS 层闪退根因并给出修复建议。', homepage: 'https://gitcode.com/openharmony-skills/hmos-jscrash-analysis' },
  { name: 'hmos-cppcrash-analysis', description: '分析 Native 层 CppCrash 故障日志，结合信号、寄存器和调用栈定位根因。', homepage: 'https://gitcode.com/openharmony-skills/hmos-cppcrash-analysis' },
  { name: 'hmos-appfreeze-analysis', description: '自动分析 HarmonyOS Freeze 故障日志和线程堆栈，输出卡死问题的完整证据链。', homepage: 'https://gitcode.com/openharmony-skills/hmos-appfreeze-analysis' },
  { name: 'deveco-studio-codelinter', description: '运行 DevEco Studio CodeLinter，解读 HarmonyOS 静态检查结果并提供修复建议。', homepage: 'https://gitcode.com/openharmony-skills/deveco-studio-codelinter' },
  { name: 'hypersnap-stage2', description: '分析冷启动性能trace数据，定位启动各阶段瓶颈并输出优化建议。', homepage: 'https://gitcode.com/openharmony-skills/hypersnap-stage2' },
  { name: 'hmos-hyperstartup-adaptation', description: '执行 HarmonyOS HyperStartup 快启适配，覆盖风险分析、代码适配、构建验证和收益评估。', homepage: 'https://gitcode.com/openharmony-skills/hmos-hyperstartup-adaptation' },
]

async function loadSkills() {
  try {
    const res = await getSkills()
    const skills: Array<{ name: string; description: string; source: string }> = []
    const localNames = new Set<string>()
    // 本地 skill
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
    // Matrix 预设 skill（仅添加尚未拉取到本地的）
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

async function ensureRemoteSkillsPulled(skillInputs: Record<string, unknown>): Promise<boolean> {
  const notInstalled: Array<{ name: string; homepage: string }> = []
  const alreadyInstalled: Array<{ name: string; homepage: string }> = []
  for (const value of Object.values(skillInputs)) {
    const skillName = String(value || '')
    if (!skillName) continue
    const seed = matrixSkillSeeds.find(s => s.name === skillName)
    if (!seed?.homepage) continue
    if (localSkillNames.value.has(skillName)) {
      alreadyInstalled.push({ name: seed.name, homepage: seed.homepage })
    } else {
      notInstalled.push({ name: seed.name, homepage: seed.homepage })
    }
  }

  // Skills that need first-time pull
  if (notInstalled.length > 0) {
    const skillList = notInstalled.map(s => `「${s.name}」`).join('、')
    try {
      await ElMessageBox.confirm(
        `选中的 Skill ${skillList} 尚未安装到本地，需要从 Matrix 平台拉取后才能执行。\n\n`
        + '点击"拉取并启动"将自动下载并安装这些 Skill，然后启动任务。',
        '安装远端 Skill',
        {
          confirmButtonText: '拉取并启动',
          cancelButtonText: '取消',
          type: 'info',
        },
      )
    } catch {
      return false
    }
  }

  // Already-installed skills: ask whether to re-pull
  const toRepull: Array<{ name: string; homepage: string }> = []
  if (alreadyInstalled.length > 0) {
    const skillList = alreadyInstalled.map(s => `「${s.name}」`).join('、')
    try {
      await ElMessageBox.confirm(
        `选中的 Skill ${skillList} 已安装到本地。\n\n`
        + '是否重新拉取以更新到最新版本？\n'
        + '选择「重新拉取」将覆盖本地已有版本；选择「使用现有」则保持当前版本直接启动。',
        'Skill 已安装',
        {
          confirmButtonText: '重新拉取',
          cancelButtonText: '使用现有',
          type: 'warning',
          distinguishCancelAndClose: true,
        },
      )
      toRepull.push(...alreadyInstalled)
    } catch (action) {
      // User chose "使用现有" (cancel) or closed dialog — proceed without re-pulling
      if (action === 'close') {
        // User closed the dialog (X button) — abort the whole operation
        return false
      }
    }
  }

  // Pull all skills that need pulling (first-time + re-pull)
  const allToPull = [...notInstalled, ...toRepull]
  if (allToPull.length === 0) return true

  for (const { name, homepage } of allToPull) {
    const isRepull = toRepull.some(s => s.name === name)
    try {
      pullProgress.value = { visible: true, percent: 0, message: '准备中...', skillName: name }
      await pullSkillStream(
        { platform: 'matrix', name, repository: homepage, force: isRepull },
        {
          onProgress: (pct, msg) => {
            pullProgress.value = { visible: true, percent: pct, message: msg, skillName: name }
          },
        },
      )
    } catch (e: any) {
      const detail = e?.message || '未知错误'
      ElMessage.error(`拉取「${name}」失败: ${detail}`)
      pullProgress.value = { visible: false, percent: 0, message: '', skillName: '' }
      return false
    }
  }
  pullProgress.value = { visible: false, percent: 0, message: '', skillName: '' }
  ElMessage.success(`${allToPull.length} 个 Skill 已成功拉取到本地`)
  await loadSkills()
  return true
}
const promptDialogVisible = ref(false)
const currentPromptItem = ref<PromptPreviewItem | null>(null)
const e2ePrompt = ref('')
const e2ePromptEdited = ref(false)
const selectedNodeIds = ref<Set<string>>(new Set())
const nodeTableRef = ref<TableInstance | null>(null)
const featureTreeLoading = ref(false)
const featureTreeError = ref('')
const featureTreeSourcePath = ref('')
const featureTreeAppName = ref('')
const featureTreeModifiedTime = ref<string | null>(null)
const featureTreeNodes = ref<FeatureTreeNode[]>([])
const featureNodeMap = ref<Map<string, FeatureTreeNode>>(new Map())
const selectedFeatureKeys = ref<string[]>([])
const defaultExpandedFeatureKeys = ref<string[]>([])
const featureTreeFileInput = ref<HTMLInputElement | null>(null)
const batchTestCaseFileInput = ref<HTMLInputElement | null>(null)
const heapSnapshotFileInput = ref<HTMLInputElement | null>(null)
const nativeOomFileInput = ref<HTMLInputElement | null>(null)
const jsCrashFileInput = ref<HTMLInputElement | null>(null)
const cppCrashFileInput = ref<HTMLInputElement | null>(null)
const appFreezeFileInput = ref<HTMLInputElement | null>(null)
const coldStartFileInput = ref<HTMLInputElement | null>(null)
const traceConvertFileInput = ref<HTMLInputElement | null>(null)
const traceAnalysisFileInput = ref<HTMLInputElement | null>(null)
const sourceCodeFileInput = ref<HTMLInputElement | null>(null)
const sourcemapFileInput = ref<HTMLInputElement | null>(null)
const folderPickerVisible = ref(false)
const browsePath = ref('')
const browseItems = ref<{name: string; path: string; is_dir: boolean}[]>([])
const browseParent = ref('')
const browseLoading = ref(false)
const folderPickerTarget = ref<'heap_snapshot' | 'native_oom' | 'js_crash' | 'cppcrash' | 'appfreeze' | 'cold_start' | 'source_code' | 'sourcemap' | 'fidelity' | 'skill'>('heap_snapshot')
const skillPickerNodeId = ref<string | null>(null)
// File-picker mode: list files too and select a file path instead of a directory
const filePickerMode = ref(false)
const fidelityFileField = ref<'figma_screenshot' | 'figma_layout_tree' | 'harmony_screenshot' | 'harmony_inspector_tree'>('figma_screenshot')
const deviceList = ref<DeviceInfo[]>([])
const deviceLoading = ref(false)
// Whether the HarmonyOS Emulator CLI is available (for surfacing setup hints).
const emulatorAvailable = ref(false)
const emulatorDetail = ref('')
const generatingFeatureTree = ref(false)
const environmentConfig = ref<EnvironmentConfig>(createEnvironmentConfigForm())
const environmentReadinessLoading = ref(false)
const homeGraphReady = ref(false)
const mcpInstances = ref<McpInstance[]>([])
const androidStudioMcpRunning = ref(false)
const hdcAvailable = ref(false)
const generatedTaskId = ref<string | null>(null)
const workflowInputValues = ref<Record<string, unknown>>({})
// Cangjie spec single-select (#17): user enters a spec directory, we list its
// *.md files via /projects/browse (include_files), the user picks one and it
// fills selected_spec_file. No pre-submit preview — artifacts/file requires a
// task_id, so preview is left to NodeOutputBrowser after the task runs.
const specBrowseDir = ref('')
const specFiles = ref<Array<{ name: string; path: string }>>([])
const specBrowseLoading = ref(false)
let featureTreePollTimer: ReturnType<typeof setInterval> | null = null
let featureTreeLoadTimer: ReturnType<typeof setTimeout> | null = null
let featureTreeLoadSeq = 0

const isAgentReady = computed(() => {
  const status = agentStatuses.value.find(s => s.agent_type === selectedAgent.value)
  return status?.ready ?? false
})

const groupLabels = computed<Record<string, string>>(() => ({
  'full-migration': t('groupLabels.full-migration'),
  'incremental-migration': t('groupLabels.incremental-migration'),
  'incremental-feature': t('groupLabels.incremental-feature'),
  'd2c': t('groupLabels.d2c'),
  'evaluation': t('groupLabels.evaluation'),
  'e2e-test': t('groupLabels.e2e-test'),
  'dfx-stability': t('groupLabels.dfx-stability'),
  'dfx-performance': t('groupLabels.dfx-performance'),
  'custom': t('groupLabels.custom'),
}))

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

function scenarioDesc(s: any): string {
  if (!s?.id) return s?.description || ''
  return t(`scenarioData.${s.id}.description`, s.description || '')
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

const form = ref({
  android_project_path: '',
  android_source_project_path: '',
  target_project_path: '',
  assets_output_path: '',
  report_output_path: '',
  enable_result_review: true,
  single_test_case: '',
  batch_test_cases: '',
  device_sn: '',
  device_sns: [] as string[],
  memory_playback: false,
  max_rounds_review: 2,
  max_rounds_test: 2,
  skip_test: false,
  benchmark_id: 'headline-duel-full-small-app',
  // eval-ui-fidelity scenario fields
  figma_url: '',
  figma_token: '',
  figma_screenshot: '',
  figma_layout_tree: '',
  harmony_screenshot: '',
  harmony_inspector_tree: '',
  workspace_path: '',
  heap_snapshot_path: '',
  source_code_path: '',
  sourcemap_path: '',
  native_oom_data_path: '',
  js_crash_log_path: '',
  cppcrash_log_path: '',
  appfreeze_log_path: '',
  cold_start_trace_path: '',
  app_package: '',
  trace_file_path: '',
  memory_app_package: '',
})

const benchmarkWorkspaceRoot = ref('Platform/backend/data/kmp-benchmark-runs')
const DeviceSelectorInput = specialComponentForKey('device-selector')
const isBenchmarkScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'benchmark-case-selector',
))
const isUiVisualAlignScenario = computed(() => selectedScenario.value?.id === 'kmp-ui-visual-align-debug')
const isTestExecutionScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'test-execution-input',
))
const isMultiDeviceExecution = computed(() => form.value.device_sns.length > 1)

function onTestExecutionDevicesChange(value: string | string[]): void {
  form.value.device_sns = Array.isArray(value) ? value : []
  // Multi-device collaborative execution does not support memory playback
  if (form.value.device_sns.length > 1) {
    form.value.memory_playback = false
  }
}
const isUiFidelityScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'fidelity-input',
))
const isD2cFigmaToArkuiScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'figma-input',
))
const isArktsOomScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'heap-snapshot-input',
))
const isArktsOomSourceScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'heap-snapshot-source-input',
))
const isArktsOomLikeScenario = computed(() => isArktsOomScenario.value || isArktsOomSourceScenario.value)
const isNativeOomScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'native-oom-input',
))
const isJsCrashScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'js-crash-input',
))
const isCppCrashScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'cpp-crash-input',
))
const isAppFreezeScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'app-freeze-input',
))
const isColdStartScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'cold-start-input',
))
const isTraceConvertScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'trace-convert-input',
))
const isTraceAnalysisScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'trace-analysis-input',
))
const isMemoryPeakScenario = computed(() => hasScenarioSpecialComponent(
  selectedScenario.value?.id,
  'memory-peak-input',
))
const usesGenericWorkflowForm = computed(
  () => scenarioUsesGenericForm(selectedScenario.value?.id),
)

// Figma input mode: 'url' (figma url + token) or 'manual' (screenshot + layout tree)
const figmaInputMode = ref<'url' | 'manual'>('url')

// Sample JSON for Harmony Inspector View Tree (shown in label tooltip)
const inspectorTreeSampleJson = `{
  "$type": "root",
  "width": "1320.000000",
  "height": "2856.000000",
  "$resolution": "3.500000",
  "$children": [
    {
      "$type": "Stack",
      "$ID": 620,
      "type": "build-in",
      "$rect": "[0.00, 0.00],[1320.00,2856.00]",
      "$debugLine": "",
      "$attrs": { "...": "..." },
      "$children": [
        {
          "$type": "Column",
          "$ID": 621,
          "$rect": "[0.00, 0.00],[1320.00,2856.00]",
          "$attrs": { "...": "..." },
          "$children": []
        }
      ]
    }
  ]
}`

// Sample JSON for Figma layout tree (shown in label tooltip)
const figmaLayoutTreeSampleJson = `{
  "id": "8:16229",
  "name": "消息页",
  "type": "FRAME",
  "scrollBehavior": "SCROLLS",
  "children": [
    {
      "id": "8:16232",
      "name": "消息页列表",
      "type": "INSTANCE",
      "scrollBehavior": "SCROLLS",
      "componentId": "8:15569",
      "overrides": [
        { "id": "8:16232", "overriddenFields": ["height", "width"] }
      ],
      "children": [
        {
          "id": "I8:16232;926:42436",
          "name": "用户名",
          "type": "TEXT",
          "scrollBehavior": "SCROLLS",
          "children": []
        }
      ]
    }
  ]
}`
const isAndroidToArktsScenario = computed(() => [
  'full-migration-android-to-arkts',
  'full-migration-android-to-arkts-benchmark',
  'incremental-android-to-arkts',
].includes(selectedScenario.value?.id))
const isIncrementalArktsScenario = computed(
  () => selectedScenario.value?.id === 'incremental-android-to-arkts',
)
const isCangjieScenario = computed(() => [
  'full-migration-android-to-cangjie',
  'incremental-android-to-cangjie',
].includes(selectedScenario.value?.id))
// Cangjie setup guide drawer (opened from the scenario-config drawer header
// when a Cangjie scenario is selected).
const cangjieGuideVisible = ref(false)
// Cangjie: selected_spec_file is only needed when this task runs logic-coding.
// Backend dependency_closure pulls logic-coding in when any of its downstream
// (build/review-loop/test-loop) is selected, so "will run logic-coding" is
// detected by checking any of the four ids in the user's raw selection.
// Mirrors backend _validate_cangjie_spec_for_logic_coding (pipeline_service.py).
const CANGJIE_SPEC_CONSUMERS = new Set(['logic-coding', 'build', 'review-loop', 'test-loop'])
const needCangjieSpec = computed(() => {
  if (!isCangjieScenario.value) return false
  for (const id of CANGJIE_SPEC_CONSUMERS) {
    if (selectedNodeIds.value.has(id)) return true
  }
  return false
})
// Conditional rendering of the selected_spec_file workflow input field (the
// "选中的迁移规格文件" text box rendered by WorkflowInputForm). When a spec
// is not needed, drop the field from the inputs copy passed to the form so
// the form does not render it. Keeps the value in workflowInputValues (so
// re-toggling logic-coding restores the prior value) — only visibility changes.
// NOTE: pair with the SpecFilePicker v-if below; both gate on needCangjieSpec.
const cangjieWorkflowInputs = computed(() => {
  const inputs = selectedScenario.value?.pipeline?.inputs || {}
  if (!isCangjieScenario.value || needCangjieSpec.value) return inputs
  const { selected_spec_file, ...rest } = inputs as Record<string, any>
  return rest
})

const requiredEnvironmentSkills = computed(() => {
  const required = new Set<string>()
  const inputs = selectedScenario.value?.pipeline?.inputs || {}
  for (const node of selectedScenario.value?.pipeline?.nodes || []) {
    if (!selectedNodeIds.value.has(node.id) || node.type !== 'agent') continue
    let skill = workflowInputValues.value[`${node.id}_skill`]
    if (!skill && typeof node.agent?.skill === 'string') {
      const match = node.agent.skill.match(/^\$\{workflow\.inputs\.([^}]+)\}$/)
      skill = match
        ? (workflowInputValues.value[match[1]] ?? inputs[match[1]]?.default)
        : node.agent.skill
    }
    if (typeof skill === 'string' && skill.trim()) required.add(skill.trim())
  }
  return [...required]
})

const selectedEnvironmentReadiness = computed(() => {
  const readinessId = environmentScenarioIdFor(selectedScenario.value?.id)
  if (!readinessId) return null
  const readiness = buildEnvironmentReadiness({
    config: environmentConfig.value,
    agents: agentStatuses.value,
    skillNames: localSkillNames.value,
    homegraphReady: homeGraphReady.value,
    mcpInstances: mcpInstances.value,
    androidStudioMcpRunning: androidStudioMcpRunning.value,
    hdcAvailable: hdcAvailable.value,
    connectedDevices: countOnlineDevices(deviceList.value),
    selectedAgentType: selectedAgent.value,
    requiredSkillNames: requiredEnvironmentSkills.value,
  })
  return readiness.scenarios.find(item => item.id === readinessId) || null
})

const environmentPendingChecks = computed(() => (
  selectedEnvironmentReadiness.value?.checks.filter(item => item.state !== 'ready') || []
))

const environmentStartBlocked = computed(() => (
  selectedEnvironmentReadiness.value?.primaryState === 'missing'
))

function isPrimaryEnvironmentCheck(checkId: string): boolean {
  return selectedEnvironmentReadiness.value?.primaryCheckIds.includes(checkId) ?? false
}

async function refreshEnvironmentReadiness() {
  environmentReadinessLoading.value = true
  try {
    const [configResult, homegraphResult, mcpResult, androidStudioResult, deviceResult] = await Promise.allSettled([
      getEnvironmentConfig(),
      getHomeGraphStatus(),
      getMcpLibrary(),
      getAndroidStudioMcpStatus(),
      getDevices(),
    ])
    if (configResult.status === 'fulfilled') environmentConfig.value = configResult.value.data
    homeGraphReady.value = homegraphResult.status === 'fulfilled'
      && homegraphResult.value.data.installed
      && (homegraphResult.value.data.compatible ?? true)
    mcpInstances.value = mcpResult.status === 'fulfilled' ? mcpResult.value.data.instances : []
    androidStudioMcpRunning.value = androidStudioResult.status === 'fulfilled'
      && androidStudioResult.value.data.running
    if (deviceResult.status === 'fulfilled') {
      hdcAvailable.value = deviceResult.value.data.hdc_available
      const realDevices = (deviceResult.value.data.devices || []).map(device => ({
        ...device,
        is_emulator: device.is_emulator ?? false,
      }))
      const emulators = (deviceResult.value.data.emulators || []).filter(
        emulator => !realDevices.some(device => device.device_sn === emulator.device_sn),
      )
      deviceList.value = [...realDevices, ...emulators]
      emulatorAvailable.value = !!deviceResult.value.data.emulator_available
      emulatorDetail.value = deviceResult.value.data.emulator_detail || ''
    } else {
      hdcAvailable.value = false
    }
    await loadSkills()
  } finally {
    environmentReadinessLoading.value = false
  }
}

function openEnvironmentConfig() {
  showDialog.value = false
  router.push({ name: 'config' })
}

function handleScenarioDrawerClosed() {
  if (props.embedded && route.name === 'dashboard') {
    emit('closed')
    return
  }
  if (route.name === 'scenarios') {
    router.replace({ name: 'dashboard' })
  }
}

function handleScenarioDrawerOpened() {
  window.requestAnimationFrame(() => {
    if (!showDialog.value) return
    drawerContentReady.value = true
    schedulePromptPreview()
    void refreshEnvironmentReadiness()
  })
}

// Project list from project management
interface ProjectOption {
  id: string
  name: string
  path: string
  project_category: string
}
const projectList = ref<ProjectOption[]>([])
const sourceProjects = computed(() => projectList.value.filter(p => p.project_category === 'source'))
const transformedProjects = computed(() => projectList.value.filter(p => p.project_category === 'transformed'))

// Check if the current scenario uses the project dropdown (KMP / ArkTS migration scenarios)
const useProjectDropdown = computed(() => {
  const id = selectedScenario.value?.id
  if (!id) return false
  return [
    'full-migration-android-to-kmp',
    'full-migration-android-to-kmp-validate-loop',
    'full-migration-android-to-arkts',
    'incremental-android-to-kmp',
    'incremental-android-to-arkts',
    'android-to-kmp-e2e',
  ].includes(id)
})

async function loadProjectList() {
  try {
    const res = await api.get('/projects')
    projectList.value = res.data.map((p: any) => ({
      id: p.id,
      name: p.name,
      path: p.path,
      project_category: p.project_category || 'source',
    }))
  } catch {
    projectList.value = []
  }
}

function onSourceProjectChange(val: string) {
  form.value.android_project_path = val || ''
}

function onTargetProjectChange(val: string) {
  form.value.target_project_path = val || ''
}

function benchmarkPendingBase() {
  const root = benchmarkWorkspaceRoot.value.replace(/\/+$/, '')
  return `${root}/${form.value.benchmark_id}/_pending`
}

function initSelectedNodes(scenario: any) {
  selectedNodeIds.value = new Set()
  nextTick(() => {
    const table = nodeTableRef.value
    if (!table) return
    table.clearSelection()

    // For eval-ui-fidelity: default-select all nodes except figma-baseline (auto-managed by figmaInputMode)
    if (scenario.id === 'eval-ui-fidelity') {
      const autoNodeIds = new Set<string>()
      for (const node of scenario.pipeline.nodes) {
        if (node.id === 'figma-baseline') {
          // figma-baseline is only needed in URL mode (fetches via API)
          if (figmaInputMode.value === 'url') autoNodeIds.add(node.id)
        } else {
          autoNodeIds.add(node.id)
        }
      }
      // Apply selection via table API
      for (const node of scenario.pipeline.nodes) {
        if (autoNodeIds.has(node.id)) {
          table.toggleRowSelection(node, true)
        }
      }
      selectedNodeIds.value = autoNodeIds
    } else {
      table.toggleAllSelection()
    }
  })
}

function toggleNode(nodeId: string) {
  const table = nodeTableRef.value
  if (!table || !selectedScenario.value) return
  // figma-baseline in eval-ui-fidelity is auto-managed, cannot be toggled manually
  if (selectedScenario.value.id === 'eval-ui-fidelity' && nodeId === 'figma-baseline') return
  const node = selectedScenario.value.pipeline.nodes.find((n: any) => n.id === nodeId)
  if (!node) return
  const isSelected = selectedNodeIds.value.has(nodeId)
  table.toggleRowSelection(node, !isSelected)
}

function toggleAllNodes() {
  const table = nodeTableRef.value
  if (!table || !selectedScenario.value) return
  const allIds = selectedScenario.value.pipeline.nodes.map((n: any) => n.id)
  const allSelected = allIds.every((id: string) => selectedNodeIds.value.has(id))
  if (allSelected) {
    table.clearSelection()
  } else {
    table.toggleAllSelection()
  }
}

function onTableSelectionChange(selection: any[]) {
  selectedNodeIds.value = new Set(selection.map((row: any) => row.id))
}

function getPromptItem(nodeId: string): PromptPreviewItem | undefined {
  return promptPreviewItems.value.find(item => item.node_id === nodeId)
}

function openPromptDialog(nodeId: string) {
  const node = selectedScenario.value?.pipeline.nodes.find((n: any) => n.id === nodeId)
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

function updateNodeSkill(nodeId: string, skillName: string) {
  workflowInputValues.value = {
    ...workflowInputValues.value,
    [`${nodeId}_skill`]: skillName,
  }
}

// 初始 Skill 值快照，用于"恢复默认"
const initialNodeSkills = ref<Record<string, string>>({})

// YAML 中声明的默认 Skill（排除 ${} 引用型）
const nodeDefaultSkill = computed<Record<string, string>>(() => {
  const map: Record<string, string> = {}
  for (const node of selectedScenario.value?.pipeline?.nodes ?? []) {
    const skill = node?.agent?.skill
    if (typeof skill === 'string' && skill && !skill.includes('${')) {
      map[node.id] = skill
    }
  }
  return map
})

function resetNodeSkill(nodeId: string) {
  const def = nodeDefaultSkill.value[nodeId]
    || initialNodeSkills.value[nodeId]
  if (def) updateNodeSkill(nodeId, def)
}

const allNodesSelected = computed(() => {
  if (!selectedScenario.value) return false
  return selectedScenario.value.pipeline.nodes.every((n: any) => selectedNodeIds.value.has(n.id))
})

const showFeatureTreePicker = computed(() => {
  const enabled = hasScenarioSpecialComponent(
    selectedScenario.value?.id,
    'feature-tree',
  )
  if (!enabled) return false
  return isIncrementalArktsScenario.value
    || selectedNodeIds.value.has('scope-bind')
})

const featureTreeAndroidProjectPath = computed(() => {
  if (usesGenericWorkflowForm.value) {
    return String(workflowInputValues.value.android_project_path ?? '').trim()
  }
  return form.value.android_project_path?.trim() || ''
})

const featureTreeProps = { label: 'label', children: 'children' }

const selectedFeatureNodes = computed(() => {
  return selectedFeatureKeys.value
    .map(id => featureNodeMap.value.get(id))
    .filter((node): node is FeatureTreeNode => Boolean(node))
})

function collectLeafFeatures(node: FeatureTreeNode, out: Map<string, FeatureTreeNode>) {
  if (!node.children?.length) {
    out.set(node.id, node)
    return
  }
  for (const child of node.children) collectLeafFeatures(child, out)
}

const selectedLeafFeatures = computed(() => {
  const leaves = new Map<string, FeatureTreeNode>()
  for (const node of selectedFeatureNodes.value) collectLeafFeatures(node, leaves)
  return Array.from(leaves.values())
})

const selectedSourceFiles = computed(() => {
  const files = new Set<string>()
  for (const node of selectedLeafFeatures.value) {
    if (node.sourceFile) files.add(node.sourceFile)
    for (const f of node.sourceFiles || []) files.add(f)
  }
  return Array.from(files).sort()
})

const selectedScopeTooBroad = computed(() => selectedLeafFeatures.value.length > 30)

/** Derive a working directory from a snapshot path (parent dir for files, itself for directories). */
function deriveSnapshotWorkDir(path: string): string {
  if (!path) return ''
  const cleaned = path.replace(/\/+$/, '')
  // If the last path component has a file extension, treat as a file and
  // return its parent directory.
  const lastSlash = cleaned.lastIndexOf('/')
  const lastComponent = lastSlash >= 0 ? cleaned.substring(lastSlash + 1) : cleaned
  if (lastComponent.includes('.')) {
    return lastSlash > 0 ? cleaned.substring(0, lastSlash) : '/'
  }
  return cleaned
}

function rebuildFeatureNodeMap(nodes: FeatureTreeNode[]) {
  const map = new Map<string, FeatureTreeNode>()
  const visit = (node: FeatureTreeNode) => {
    map.set(node.id, node)
    for (const child of node.children || []) visit(child)
  }
  for (const node of nodes) visit(node)
  featureNodeMap.value = map
}

function applyFeatureTreeData(data: any, sourcePath: string, modifiedTime?: string | null) {
  const nodes = normalizeFeatureTree(data)
  if (!nodes.length) {
    throw new Error(t('scenarios.emptyNodes'))
  }
  featureTreeSourcePath.value = sourcePath
  featureTreeAppName.value = String(data?.app_name || '')
  featureTreeModifiedTime.value = modifiedTime ?? null
  featureTreeNodes.value = nodes
  selectedFeatureKeys.value = []
  defaultExpandedFeatureKeys.value = nodes.map(node => node.id)
  rebuildFeatureNodeMap(nodes)
  featureTreeError.value = ''
}

function resetFeatureTreeState() {
  featureTreeNodes.value = []
  featureTreeModifiedTime.value = null
  featureTreeSourcePath.value = ''
  featureTreeAppName.value = ''
  featureTreeError.value = ''
}

function scheduleFeatureTreeLoad(force = false, delay = 500) {
  const scheduledSeq = ++featureTreeLoadSeq
  if (featureTreeLoadTimer) {
    clearTimeout(featureTreeLoadTimer)
    featureTreeLoadTimer = null
  }
  featureTreeLoadTimer = setTimeout(() => {
    featureTreeLoadTimer = null
    loadFeatureTree(force, scheduledSeq)
  }, delay)
}

async function loadFeatureTree(force = false, requestedSeq?: number) {
  if (!showFeatureTreePicker.value) return
  if (!force && featureTreeNodes.value.length) return
  const loadSeq = requestedSeq ?? ++featureTreeLoadSeq
  featureTreeLoading.value = true
  featureTreeError.value = ''
  try {
    // Prefer the Android project path if provided — search test_pipeline_outputs for the latest feature_tree.json
    const androidPath = featureTreeAndroidProjectPath.value
    if (androidPath) {
      try {
        const res = await getFeatureTreeFromProject(androidPath, locale.value)
        if (loadSeq !== featureTreeLoadSeq) return
        applyFeatureTreeData(res.data.data || {}, res.data.source_path, res.data.modified_time)
        return
      } catch (e: any) {
        if (loadSeq !== featureTreeLoadSeq) return
        // 404 means no feature_tree.json yet under the project — fall through to runtime config
        if (e.response?.status !== 404) {
          throw e
        }
        // No feature_tree.json found under project; clear any stale data and show hint
        resetFeatureTreeState()
        featureTreeError.value = t('scenarios.notFoundHint')
        return
      }
    }
    // Fallback: runtime-configured source
    const res = await getFeatureTreeSource(locale.value)
    if (loadSeq !== featureTreeLoadSeq) return
    applyFeatureTreeData(res.data.data || {}, res.data.source_path, res.data.modified_time)
  } catch (e: any) {
    if (loadSeq !== featureTreeLoadSeq) return
    // Suppress the "not configured" / "not found" errors — just leave the panel empty
    const detail = e.response?.data?.detail || ''
    if (e.response?.status === 404 || detail.includes('not configured') || detail.includes('not found')) {
      featureTreeError.value = ''
    } else {
      featureTreeError.value = detail || t('scenarios.loadFailed')
    }
  } finally {
    if (loadSeq === featureTreeLoadSeq) featureTreeLoading.value = false
  }
}

// Watch locale: reload feature tree when language switches (EN/ZH feature_tree.json)
watch(locale, () => {
  if (showFeatureTreePicker.value && featureTreeAndroidProjectPath.value) {
    scheduleFeatureTreeLoad(true, 0)
  }
})

// Watch android_project_path: reload feature tree for incremental migration scenarios.
watch(featureTreeAndroidProjectPath, (newPath) => {
  if (!showFeatureTreePicker.value) return
  if (!newPath?.trim()) {
    // Path cleared — reset tree state
    featureTreeLoadSeq++
    resetFeatureTreeState()
    featureTreeLoading.value = false
    return
  }
  scheduleFeatureTreeLoad(true)
})

function triggerFeatureTreeImport() {
  featureTreeFileInput.value?.click()
}

function stopFeatureTreePolling() {
  if (featureTreePollTimer) {
    clearInterval(featureTreePollTimer)
    featureTreePollTimer = null
  }
}

async function generateFeatureTree() {
  const androidPath = featureTreeAndroidProjectPath.value
  const project = sourceProjects.value.find(item => item.path === androidPath)
  if (!project) {
    ElMessage.warning(t('scenarios.selectSourceProjectFirst'))
    return
  }

  stopFeatureTreePolling()
  generatingFeatureTree.value = true
  featureTreeError.value = ''
  try {
    const response = await api.post(`/projects/${project.id}/generate-tree`)
    generatedTaskId.value = response.data?.function_tree_task_id || null
    if (!generatedTaskId.value) throw new Error(t('scenarios.generateTreeFailed'))
    ElMessage.success(t('scenarios.generateTreeStarted'))

    featureTreePollTimer = setInterval(async () => {
      if (!generatedTaskId.value) return
      try {
        const taskResponse = await getTask(generatedTaskId.value)
        const status = taskResponse.data?.status
        if (status === 'completed') {
          stopFeatureTreePolling()
          generatingFeatureTree.value = false
          await loadFeatureTree(true)
          ElMessage.success(t('scenarios.generateTreeCompleted'))
        } else if (['failed', 'cancelled'].includes(status)) {
          stopFeatureTreePolling()
          generatingFeatureTree.value = false
          featureTreeError.value = t('scenarios.generateTreeFailed')
          ElMessage.error(featureTreeError.value)
        }
      } catch (error: any) {
        stopFeatureTreePolling()
        generatingFeatureTree.value = false
        featureTreeError.value = error?.response?.data?.detail || error?.message || t('scenarios.generateTreeFailed')
        ElMessage.error(featureTreeError.value)
      }
    }, 1500)
  } catch (error: any) {
    generatingFeatureTree.value = false
    featureTreeError.value = error?.response?.data?.detail || error?.message || t('scenarios.generateTreeFailed')
    ElMessage.error(featureTreeError.value)
  }
}

async function onBatchTestCaseFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    const text = await file.text()
    const ext = file.name.toLowerCase().split('.').pop()
    if (ext === 'json') {
      // Parse JSON: could be array of strings, or array of objects with description field
      const data = JSON.parse(text)
      const items = Array.isArray(data) ? data : [data]
      const lines = items.map((item: any) => {
        if (typeof item === 'string') return item
        if (item.description) return item.description
        if (item.name) return item.name
        return JSON.stringify(item)
      })
      form.value.batch_test_cases = lines.join('\n')
    } else {
      // txt / csv / markdown: use raw text
      form.value.batch_test_cases = text
    }
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(e?.message || t('scenarios.importFailed'))
  }
}

async function onFeatureTreeFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  try {
    const text = await file.text()
    const data = JSON.parse(text)
    applyFeatureTreeData(data, `imported:${file.name}`, null)
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    featureTreeError.value = e?.message || t('scenarios.importFailed')
    ElMessage.error(featureTreeError.value)
  }
}

async function onHeapSnapshotFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.heap_snapshot_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.heap_snapshot_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function openFolderPicker(target: 'heap_snapshot' | 'native_oom' | 'js_crash' | 'cppcrash' | 'appfreeze' | 'cold_start' | 'source_code' | 'sourcemap') {
  folderPickerTarget.value = target
  filePickerMode.value = false
  await browseTo('')
  folderPickerVisible.value = true
}

async function openSkillFolderPicker(nodeId: string) {
  folderPickerTarget.value = 'skill'
  skillPickerNodeId.value = nodeId
  filePickerMode.value = false
  await browseTo('')
  folderPickerVisible.value = true
}

// Open the picker in file mode for eval-ui-fidelity file fields (no upload)
async function openFidelityFilePicker(field: 'figma_screenshot' | 'figma_layout_tree' | 'harmony_screenshot' | 'harmony_inspector_tree') {
  folderPickerTarget.value = 'fidelity'
  filePickerMode.value = true
  fidelityFileField.value = field
  await browseTo('')
  folderPickerVisible.value = true
}

// Cangjie spec single-select: list *.md under the given directory.
async function browseSpecFiles() {
  const dir = specBrowseDir.value?.trim()
  if (!dir) { specFiles.value = []; return }
  specBrowseLoading.value = true
  try {
    const res = await api.get('/projects/browse', { params: { path: dir, include_files: true } })
    specFiles.value = (res.data.items || [])
      .filter((item: { name: string; path: string; is_dir: boolean }) => !item.is_dir && item.name.toLowerCase().endsWith('.md'))
      .map((item: { name: string; path: string }) => ({ name: item.name, path: item.path }))
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || t('scenarios.browseFailed') || '无法访问路径')
    specFiles.value = []
  } finally {
    specBrowseLoading.value = false
  }
}

function pickSpec(path: string) {
  workflowInputValues.value = {
    ...workflowInputValues.value,
    selected_spec_file: path,
  }
}

async function browseTo(path: string) {
  browseLoading.value = true
  try {
    const res = await api.get('/projects/browse', { params: { path, include_files: filePickerMode.value } })
    browsePath.value = res.data.current || ''
    browseItems.value = res.data.items || []
    browseParent.value = res.data.parent || ''
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || t('scenarios.browseFailed') || '无法访问路径')
  } finally {
    browseLoading.value = false
  }
}

function goUp() {
  if (!browseParent.value) return
  if (browseParent.value === '__root__') {
    browseTo('')
  } else {
    browseTo(browseParent.value)
  }
}

function selectAndCloseFolder() {
  const path = browsePath.value
  if (!path) return
  if (folderPickerTarget.value === 'heap_snapshot') {
    form.value.heap_snapshot_path = path
  } else if (folderPickerTarget.value === 'native_oom') {
    form.value.native_oom_data_path = path
  } else if (folderPickerTarget.value === 'cppcrash') {
    form.value.cppcrash_log_path = path
  } else if (folderPickerTarget.value === 'appfreeze') {
    form.value.appfreeze_log_path = path
  } else if (folderPickerTarget.value === 'cold_start') {
    form.value.cold_start_trace_path = path
  } else if (folderPickerTarget.value === 'source_code') {
    form.value.source_code_path = path
  } else if (folderPickerTarget.value === 'sourcemap') {
    form.value.sourcemap_path = path
  } else if (folderPickerTarget.value === 'fidelity') {
    ;(form.value as any)[fidelityFileField.value] = path
  } else if (folderPickerTarget.value === 'skill') {
    if (skillPickerNodeId.value) {
      updateNodeSkill(skillPickerNodeId.value, path)
    }
    skillPickerNodeId.value = null
  } else {
    form.value.js_crash_log_path = path
  }
  ElMessage.success(t('scenarios.imported', { name: path.split('/').pop() || path.split('\\').pop() || path }))
  folderPickerVisible.value = false
  filePickerMode.value = false
}

// In file-picker mode: clicking a file selects it; clicking a dir navigates into it
function onBrowseItemClick(item: { name: string; path: string; is_dir: boolean }) {
  if (filePickerMode.value && !item.is_dir) {
    browsePath.value = item.path
    return
  }
  browseTo(item.path)
}

async function onNativeOomFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.native_oom_data_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.native_oom_data_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onJsCrashFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.js_crash_log_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.js_crash_log_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onCppCrashFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.cppcrash_log_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.cppcrash_log_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onAppFreezeFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.appfreeze_log_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.appfreeze_log_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onColdStartFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.cold_start_trace_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.cold_start_trace_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onTraceConvertFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.trace_file_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.trace_file_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onTraceAnalysisFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.trace_file_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await api.post('/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.trace_file_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function onSourceCodeFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.source_code_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  }
}

async function onSourceMapFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if ((file as any).path) {
    form.value.sourcemap_path = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  }
}

function formatModifiedTime(ts: string | null): string {
  if (!ts) return ''
  try {
    const d = new Date(ts)
    if (isNaN(d.getTime())) return ts
    const pad = (n: number) => String(n).padStart(2, '0')
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  } catch {
    return ts
  }
}

function stopFeatureTreeLoadingTimer() {
  if (featureTreeLoadTimer) {
    clearTimeout(featureTreeLoadTimer)
    featureTreeLoadTimer = null
  }
}

function onFeatureCheck(_node: FeatureTreeNode, checked: any) {
  selectedFeatureKeys.value = (checked?.checkedKeys || []) as string[]
  if (showDialog.value) {
    e2ePromptEdited.value = false
    schedulePromptPreview()
  }
}

function buildFeatureSelectionPrompt() {
  if (!showFeatureTreePicker.value || selectedFeatureNodes.value.length === 0) return ''
  const ancestorContext = Array.from(new Set(
    selectedFeatureNodes.value.flatMap(node =>
      node.path.slice(0, -1).map((_, index) => node.path.slice(0, index + 1).join(' > '))
    )
  ))
  const contract = {
    featureTreePath: featureTreeSourcePath.value || '',
    selectedPaths: selectedFeatureNodes.value.map(node => node.path.join(' > ')),
    selectedSubtrees: selectedFeatureNodes.value.map(node => ({
      path: node.path.join(' > '),
      includeAncestorContext: true,
      includeDescendantLeaves: true,
    })),
    ancestorContext,
    selectionMode: 'ui-multi-select',
    expandedFeatures: selectedLeafFeatures.value.map(node => ({
      path: node.path.join(' > '),
      name: node.label,
      raw_identifier: node.rawIdentifier,
      source_file: node.sourceFile,
      source_files: node.sourceFiles,
      source_section: node.sourceSection,
    })),
    sourceFiles: selectedSourceFiles.value,
    featureCount: selectedLeafFeatures.value.length,
    notes: isIncrementalArktsScenario.value
      ? 'Generated by HarmonyAINativeSUITE feature tree picker. Use this as the authoritative incremental ArkTS migration scope.'
      : 'Generated by HarmonyAINativeSUITE feature tree picker. Use this as the authoritative incremental KMP migration scope.',
  }
  return [
    '',
    '',
    'FEATURE TREE SELECTION (UI SELECTED SCOPE):',
    '```json',
    JSON.stringify(contract, null, 2),
    '```',
    '',
    isIncrementalArktsScenario.value
      ? 'Use selectedSubtrees as the strict ArkTS migration intent. Limit UI, resources, SPEC, logic changes, and validation to expandedFeatures plus required ancestor/shared context. Do not reinitialize the existing HarmonyOS project or migrate unrelated sibling features.'
      : 'Use selectedSubtrees as the migration intent: include ancestorContext as required page/navigation/container context, and implement/validate every descendant leaf listed in expandedFeatures. Do not migrate unrelated sibling leaves unless they are required shared dependencies.',
  ].join('\n')
}

function buildStructuredPrompt() {
  const benchmarkPrompt = isBenchmarkScenario.value ? `benchmark_id: ${form.value.benchmark_id}\n` : ''
  const visualAlignPrompt = isUiVisualAlignScenario.value
    ? [
        'UI_VISUAL_ALIGN_INPUT:',
        `android_reference_screenshot_path: ${form.value.android_project_path}`,
        form.value.android_source_project_path ? `android_source_project_path: ${form.value.android_source_project_path}` : '',
        `kmp_project_path: ${form.value.target_project_path}`,
        form.value.assets_output_path ? `suite_output_path: ${form.value.assets_output_path}` : '',
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  // D2C Figma-to-ArkUI 场景：仅需 Figma URL + Token（Token 可在配置页配置）+ 空间站路径（可选）+ 手机设备（可选）
  const d2cFigmaToArkuiPrompt = isD2cFigmaToArkuiScenario.value
    ? [
        'D2C_FIGMA_TO_ARKUI_INPUT:',
        `FIGMA_URL: ${form.value.figma_url}`,
        form.value.figma_token ? `FIGMA_TOKEN: ${form.value.figma_token}` : '',
        form.value.workspace_path ? `WORKSPACE_PATH: ${form.value.workspace_path}` : '',
        form.value.device_sn ? `DEVICE_SN: ${form.value.device_sn}` : '',
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const testExecPrompt = isTestExecutionScenario.value && form.value.report_output_path
    ? `report_output_path: ${form.value.report_output_path}\n`
    : ''
  const resultReviewPrompt = isTestExecutionScenario.value
    ? `enable_result_review: ${form.value.enable_result_review !== false}\n`
    : ''
  const devicePrompt = isTestExecutionScenario.value
    ? (form.value.device_sns.length > 1
        ? `devices: ${form.value.device_sns.join(',')}\n`
        : form.value.device_sns.length === 1
          ? `device_sn: ${form.value.device_sns[0]}\n`
          : '')
    : ''
  const testCasePrompt = isTestExecutionScenario.value
    ? [
        form.value.single_test_case ? `single_test_case: ${form.value.single_test_case}` : '',
        form.value.batch_test_cases ? `batch_test_cases:\n${form.value.batch_test_cases}` : '',
      ].filter(Boolean).join('\n')
    : ''
  const testCasePromptWithNewline = testCasePrompt ? testCasePrompt + '\n' : ''
  const arktsOomPrompt = isArktsOomLikeScenario.value
    ? [
        'ARKTS_OOM_DIAGNOSIS_INPUT:',
        `HEAP_SNAPSHOT_PATH: ${form.value.heap_snapshot_path}`,
        isArktsOomSourceScenario.value && form.value.source_code_path?.trim()
          ? `SOURCE_CODE_PATH: ${form.value.source_code_path.trim()}` : '',
        isArktsOomSourceScenario.value && form.value.sourcemap_path?.trim()
          ? `SOURCEMAP_PATH: ${form.value.sourcemap_path.trim()}` : '',
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const nativeOomPrompt = isNativeOomScenario.value
    ? [
        'NATIVE_OOM_DIAGNOSIS_INPUT:',
        `NATIVE_DATA_PATH: ${form.value.native_oom_data_path}`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const jsCrashPrompt = isJsCrashScenario.value
    ? [
        'JSCRASH_DIAGNOSIS_INPUT:',
        `JSCRASH_DATA_PATH: ${form.value.js_crash_log_path}`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const cppCrashPrompt = isCppCrashScenario.value
    ? [
        'CPPCRASH_DIAGNOSIS_INPUT:',
        `CPPCRASH_DATA_PATH: ${form.value.cppcrash_log_path}`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const appFreezePrompt = isAppFreezeScenario.value
    ? [
        'APPFREEZE_DIAGNOSIS_INPUT:',
        `APPFREEZE_DATA_PATH: ${form.value.appfreeze_log_path}`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const coldStartPrompt = isColdStartScenario.value
    ? [
        'COLD_START_ANALYSIS_INPUT:',
        form.value.app_package ? `APP_PACKAGE: ${form.value.app_package}` : null,
        form.value.cold_start_trace_path ? `TRACE_DATA_PATH: ${form.value.cold_start_trace_path}` : null,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const traceConvertPrompt = isTraceConvertScenario.value
    ? [
        'TRACE_CONVERT_INPUT:',
        `TRACE_FILE_PATH: ${form.value.trace_file_path}`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const traceAnalysisPrompt = isTraceAnalysisScenario.value
    ? [
        'TRACE_ANALYSIS_INPUT:',
        `TRACE_FILE_PATH: ${form.value.trace_file_path}`,
        form.value.app_package ? `APP_PACKAGE: ${form.value.app_package}` : null,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  const memoryPeakPrompt = isMemoryPeakScenario.value
    ? [
        'MEMORY_PEAK_ANALYSIS_INPUT:',
        `APP_PACKAGE: ${form.value.memory_app_package}`,
        `CAPTURE_MODE: event (statistics_interval=0)`,
        `CAPTURE_DURATION: 60s`,
        '',
      ].filter(Boolean).join('\n') + '\n'
    : ''
  return `${benchmarkPrompt}${visualAlignPrompt}${d2cFigmaToArkuiPrompt}${arktsOomPrompt}${nativeOomPrompt}${jsCrashPrompt}${cppCrashPrompt}${appFreezePrompt}${coldStartPrompt}${traceConvertPrompt}${traceAnalysisPrompt}${memoryPeakPrompt}${testExecPrompt}${resultReviewPrompt}${devicePrompt}${testCasePromptWithNewline}${buildFeatureSelectionPrompt()}`
}

let previewTimer: ReturnType<typeof setTimeout> | null = null

function schedulePromptPreview() {
  if (previewTimer) clearTimeout(previewTimer)
  promptPreviewLoading.value = true
  previewTimer = setTimeout(() => doFetchPromptPreview(), 300)
}

function doFetchPromptPreview() {
  const scenario = selectedScenario.value
  const preview = buildStaticPromptPreview(
    scenario,
    selectedAgent.value,
    agentStatuses.value,
    workflowInputValues.value,
  )
  promptPreviewItems.value = preview.items
  agentAvailable.value = preview.agentAvailable
  agentPath.value = preview.agentPath
  if (!e2ePromptEdited.value) {
    e2ePrompt.value = buildStructuredPrompt()
  }
  promptPreviewLoading.value = false
}

function onE2ePromptInput() { e2ePromptEdited.value = true }
function resetE2ePrompt() {
  e2ePrompt.value = ''
  e2ePromptEdited.value = false
  doFetchPromptPreview()
}

watch([form, selectedAgent, selectedNodeIds, workflowInputValues], () => {
  if (showDialog.value) { e2ePromptEdited.value = false; schedulePromptPreview() }
}, { deep: true })

// Cangjie scenario: when the user selects ui-migrate in the same task
// (full-chain mode), the backend auto-injects ui_migrate_result_path from the
// in-run ui-migrate output; clear any stale hand-filled value and notify. In
// segmented mode (ui-migrate not selected) the user fills it from the prior run.
watch(selectedNodeIds, (nodes) => {
  if (!isCangjieScenario.value) return
  const set = nodes as Set<string>
  if (set.has('ui-migrate')) {
    if (workflowInputValues.value.ui_migrate_result_path) {
      workflowInputValues.value = {
        ...workflowInputValues.value,
        ui_migrate_result_path: '',
      }
      ElMessage.info('已勾选 ui-migrate，UI迁移产物路径将由后端自动注入')
    }
  }
})

// Cangjie: when the spec picker is no longer needed (user deselected
// logic-coding and its downstream), clear the stale browse state so that
// re-toggling logic-coding does not show a file list for an old directory.
// workflowInputValues.selected_spec_file itself is intentionally kept (so
// re-toggling restores the picked value); only the directory listing cache
// is cleared.
watch(needCangjieSpec, (need) => {
  if (!need) {
    specFiles.value = []
    specBrowseDir.value = ''
  }
})

watch(showFeatureTreePicker, (visible) => {
  if (visible) loadFeatureTree()
})

// Auto-sync figma-baseline node selection when figmaInputMode changes (eval-ui-fidelity scenario)
watch(figmaInputMode, () => {
  if (!isUiFidelityScenario.value || !selectedScenario.value) return
  const table = nodeTableRef.value
  if (!table) return
  // 两种模式都选 figma-baseline：url 模式调 CLI，manual 模式做文件复制（command 节点秒完成）
  for (const n of selectedScenario.value.pipeline.nodes) {
    if (!selectedNodeIds.value.has(n.id)) {
      table.toggleRowSelection(n, true)
    }
  }
})

watch(showDialog, (v) => {
  if (v) {
    drawerContentReady.value = false
    e2ePromptEdited.value = false
  } else {
    drawerContentReady.value = false
    promptPreviewItems.value = []
    e2ePrompt.value = ''
    e2ePromptEdited.value = false
  }
})

watch(showTestDesignDialog, (visible, wasVisible) => {
  if (props.embedded && wasVisible && !visible && route.name === 'dashboard') {
    emit('closed')
  }
})

watch(() => props.scenario, (scenario) => {
  if (scenario) {
    if (scenario.id !== selectedScenario.value?.id || !showDialog.value) {
      selectScenario(scenario, false)
    }
  } else if (showDialog.value) {
    showDialog.value = false
  }
}, { immediate: true })

onUnmounted(() => {
  stopFeatureTreeLoadingTimer()
  stopFeatureTreePolling()
  featureTreeLoadSeq++
})

onMounted(async () => {
  try {
    const [scenarioRes] = await Promise.all([
      props.embedded ? Promise.resolve(null) : getScenarioGroups(),
      loadProjectList(),
    ])
    if (scenarioRes) groups.value = scenarioRes.data.filter(group => isScenarioGroupVisible(group.group))
    await refreshEnvironmentReadiness()
    const configuredRoot = environmentConfig.value.platform.kmp_benchmark?.workspace_root
    if (configuredRoot) benchmarkWorkspaceRoot.value = configuredRoot
    const selectId = route.query.select as string
    if (!props.scenario && selectId) {
      for (const g of groups.value) {
        const s = g.scenarios.find(sc => sc.id === selectId)
        if (s) { selectScenario(s); break }
      }
    }
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

function isScenarioDisabled(s: any): boolean {
  return !isScenarioAvailable(s)
}

function selectScenario(s: any, refreshReadiness = true) {
  if (isScenarioDisabled(s)) return
  selectedScenario.value = s
  if (s.id === 'e2e-test-design') {
    showTestDesignDialog.value = true
    return
  }
  // Stop any in-progress feature tree loading when switching scenarios
  stopFeatureTreeLoadingTimer()
  featureTreeLoadSeq++
  initSelectedNodes(s)
  selectedFeatureKeys.value = []
  const baseValues = createWorkflowInputValues(
    s.pipeline?.inputs || {},
    {
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      custom_prompt: '',
    },
  )
  // Pre-fill per-node Skill selects with the literal agent.skill declared
  // in YAML so the dropdown reflects the authored contract by default.
  // Skills expressed as ${workflow.inputs.<name>} references are resolved
  // by the backend and left untouched here.
  const nodeSkillDefaults: Record<string, string> = {}
  for (const node of s.pipeline?.nodes ?? []) {
    const skill = node?.agent?.skill
    if (typeof skill === 'string' && skill && !skill.includes('${')) {
      nodeSkillDefaults[`${node.id}_skill`] = skill
    }
  }
  workflowInputValues.value = { ...baseValues, ...nodeSkillDefaults }
  // 快照初始 Skill 值，用于"恢复默认"
  const skillSnap: Record<string, string> = {}
  for (const node of s.pipeline?.nodes ?? []) {
    const val = workflowInputValues.value[`${node.id}_skill`] as string | undefined
    if (val) skillSnap[node.id] = val
  }
  initialNodeSkills.value = skillSnap
  resetFeatureTreeState()
  featureTreeLoading.value = false
  if (hasScenarioSpecialComponent(s.id, 'feature-tree')) {
    scheduleFeatureTreeLoad(false, 0)
  }
  showDialog.value = true
  if (refreshReadiness) void refreshEnvironmentReadiness()
}

function onAgentSelect(agentType: CodingAgentType) { selectedAgent.value = agentType }
function onStatusUpdated(statuses: AgentStatus[]) { agentStatuses.value = statuses }

async function loadDevices() {
  deviceLoading.value = true
  try {
    const res = await getDevices()
    const realDevices = (res.data.devices || []).map((d) => ({ ...d, is_emulator: d.is_emulator ?? false }))
    const emulators = (res.data.emulators || []).filter(
      (e) => !realDevices.some((d) => d.device_sn === e.device_sn),
    )
    deviceList.value = [...realDevices, ...emulators]
    hdcAvailable.value = res.data.hdc_available
    emulatorAvailable.value = !!res.data.emulator_available
    emulatorDetail.value = res.data.emulator_detail || ''
    // Surface emulator CLI failures so the user knows why the list may be empty.
    const emuDetail = res.data.emulator_detail
    if (emuDetail && !res.data.emulator_available && !res.data.hdc_available) {
      ElMessage.warning(emuDetail)
    }
  } catch {
    deviceList.value = []
    hdcAvailable.value = false
  }
  finally { deviceLoading.value = false }
}

async function submitTask() {
  if (!selectedScenario.value) return
  if (usesGenericWorkflowForm.value) {
    const validationErrors = validateWorkflowInputValues(
      selectedScenario.value.pipeline?.inputs || {},
      workflowInputValues.value,
    )
    // Cangjie: yaml declares selected_spec_file required:false (so ui-migrate+
    // spec-generate-only runs can submit), but when logic-coding or its
    // downstream is selected the spec is mandatory. Mirror the backend gate
    // (_validate_cangjie_spec_for_logic_coding) for early UX feedback.
    if (isCangjieScenario.value && needCangjieSpec.value) {
      const spec = String(workflowInputValues.value.selected_spec_file ?? '').trim()
      if (!spec) {
        validationErrors.unshift('请选择“选中的迁移规格文件”（从 spec 目录单选一个 -SPEC.md）')
      }
    }
    if (validationErrors.length) {
      ElMessage.warning(validationErrors[0])
      return
    }
    form.value.android_project_path = String(
      workflowInputValues.value.android_project_path ?? '',
    ).trim()
    form.value.target_project_path = String(
      workflowInputValues.value.target_project_path ?? '',
    ).trim()
  }
  if (isBenchmarkScenario.value) {
    const base = benchmarkPendingBase()
    form.value.android_project_path = `${base}/source`
    form.value.target_project_path = `${base}/target`
    form.value.assets_output_path = ''
  }
  if (isArktsOomLikeScenario.value) {
    form.value.android_project_path = form.value.heap_snapshot_path?.trim() || ''
    form.value.target_project_path = deriveSnapshotWorkDir(form.value.heap_snapshot_path?.trim() || '')
    form.value.assets_output_path = ''
  }
  if (isNativeOomScenario.value) {
    form.value.android_project_path = form.value.native_oom_data_path?.trim() || ''
    form.value.target_project_path = deriveSnapshotWorkDir(form.value.native_oom_data_path?.trim() || '')
    form.value.assets_output_path = ''
  }
  if (isJsCrashScenario.value) {
    form.value.android_project_path = form.value.js_crash_log_path?.trim() || ''
    form.value.target_project_path = deriveSnapshotWorkDir(form.value.js_crash_log_path?.trim() || '')
    form.value.assets_output_path = ''
  }
  if (isCppCrashScenario.value) {
    form.value.android_project_path = form.value.cppcrash_log_path?.trim() || ''
    form.value.target_project_path = deriveSnapshotWorkDir(form.value.cppcrash_log_path?.trim() || '')
    form.value.assets_output_path = ''
  }
  if (isAppFreezeScenario.value) {
    form.value.android_project_path = form.value.appfreeze_log_path?.trim() || ''
    form.value.target_project_path = deriveSnapshotWorkDir(form.value.appfreeze_log_path?.trim() || '')
    form.value.assets_output_path = ''
  }
  if (!usesGenericWorkflowForm.value && !isTestExecutionScenario.value && !isUiFidelityScenario.value && !isD2cFigmaToArkuiScenario.value && !isArktsOomLikeScenario.value && !isNativeOomScenario.value && !isJsCrashScenario.value && !isCppCrashScenario.value && !isAppFreezeScenario.value && !isColdStartScenario.value && !isTraceConvertScenario.value && !isTraceAnalysisScenario.value && !isMemoryPeakScenario.value && (!form.value.android_project_path || !form.value.target_project_path)) {
    ElMessage.warning(t('scenarios.fillPathsWarn')); return
  }
  if (isArktsOomLikeScenario.value && !form.value.heap_snapshot_path) {
    ElMessage.warning(t('scenarios.heapSnapshotRequired')); return
  }
  if (isNativeOomScenario.value && !form.value.native_oom_data_path) {
    ElMessage.warning(t('scenarios.nativeOomDataRequired')); return
  }
  if (isJsCrashScenario.value && !form.value.js_crash_log_path) {
    ElMessage.warning(t('scenarios.jsCrashLogRequired')); return
  }
  if (isCppCrashScenario.value && !form.value.cppcrash_log_path) {
    ElMessage.warning(t('scenarios.cppCrashLogRequired')); return
  }
  if (isAppFreezeScenario.value && !form.value.appfreeze_log_path) {
    ElMessage.warning(t('scenarios.appFreezeLogRequired')); return
  }
  if (isColdStartScenario.value && !form.value.app_package && !form.value.cold_start_trace_path) {
    ElMessage.warning(t('scenarios.coldStartInputRequired')); return
  }
  if (isTraceConvertScenario.value && !form.value.trace_file_path) {
    ElMessage.warning(t('scenarios.traceFileRequired')); return
  }
  if (isTraceAnalysisScenario.value && !form.value.trace_file_path) {
    ElMessage.warning(t('scenarios.traceFileRequired')); return
  }
  if (isMemoryPeakScenario.value && !form.value.memory_app_package) {
    ElMessage.warning(t('scenarios.memoryPeakPackageRequired')); return
  }
  if (isUiFidelityScenario.value) {
    if (figmaInputMode.value === 'url' && !form.value.figma_url) {
      ElMessage.warning(t('scenarios.figmaUrlRequired')); return
    }
    if (figmaInputMode.value === 'manual' && !form.value.figma_screenshot) {
      ElMessage.warning(t('scenarios.figmaScreenshotRequired')); return
    }
    if (figmaInputMode.value === 'manual' && !form.value.figma_layout_tree) {
      ElMessage.warning(t('scenarios.figmaLayoutTreeRequired')); return
    }
    if (!form.value.harmony_screenshot) {
      ElMessage.warning(t('scenarios.harmonyScreenshotRequired')); return
    }
    if (!form.value.harmony_inspector_tree) {
      ElMessage.warning(t('scenarios.harmonyInspectorTreeRequired')); return
    }
  }
  if (isD2cFigmaToArkuiScenario.value && !form.value.figma_url) {
    ElMessage.warning(t('scenarios.figmaUrlRequired')); return
  }
  if (selectedNodeIds.value.size === 0) {
    ElMessage.warning(t('scenarios.selectAtLeastOneNode')); return
  }
  if (showFeatureTreePicker.value && selectedFeatureKeys.value.length === 0) {
    ElMessage.warning('请选择要增量迁移的页面或功能'); return
  }
  try {
    const requestedAgent = selectedAgent.value
    const allIds = selectedScenario.value.pipeline.nodes.map((n: any) => n.id)
    const isAllSelected = allIds.every((id: string) => selectedNodeIds.value.has(id))
    const selected_nodes = isAllSelected ? undefined : Array.from(selectedNodeIds.value)
    const pipelineInputs = selectedScenario.value.pipeline?.inputs || {}
    const skillInputs: Record<string, unknown> = {}
    for (const [name, spec] of Object.entries(pipelineInputs)) {
      if ((spec as any)?.ui?.component === 'skill-select' && workflowInputValues.value[name]) {
        skillInputs[name] = workflowInputValues.value[name]
      }
    }
    if (!(await ensureRemoteSkillsPulled(skillInputs))) return
    const genericPrompt = usesGenericWorkflowForm.value
      ? String(workflowInputValues.value.custom_prompt ?? '').trim()
      : ''
    // e2ePrompt.value contains structured prompt + user edits (filled by preview);
    // for generic-form scenarios, it holds any additional text the user typed
    const customPrompt = [genericPrompt, e2ePrompt.value || buildStructuredPrompt()]
      .filter(Boolean)
      .join('\n')
    const res = await createTask(withReportLanguage({
      scenario_id: selectedScenario.value.id,
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      report_output_path: form.value.report_output_path || undefined,
      single_test_case: form.value.single_test_case || undefined,
      batch_test_cases: form.value.batch_test_cases || undefined,
      device_sn: form.value.device_sns[0] || form.value.device_sn || undefined,
      device_sns: form.value.device_sns.length ? form.value.device_sns : undefined,
      max_rounds_review: form.value.max_rounds_review,
      max_rounds_test: form.value.max_rounds_test,
      skip_test: form.value.skip_test,
      coding_agent_type: requestedAgent,
      custom_prompt: customPrompt || undefined,
      selected_nodes,
      workflow_inputs: {
        ...(usesGenericWorkflowForm.value
          ? normalizeWorkflowInputValues(
              pipelineInputs,
              workflowInputValues.value,
            )
          : isUiFidelityScenario.value
            ? {
                figma_url: form.value.figma_url || '',
                figma_screenshot: form.value.figma_screenshot || '',
                figma_layout_tree: form.value.figma_layout_tree || '',
                harmony_screenshot: form.value.harmony_screenshot || '',
                harmony_inspector_tree: form.value.harmony_inspector_tree || '',
              }
            : isColdStartScenario.value
              ? {
                  app_package: form.value.app_package || '',
                  cold_start_trace_path: form.value.cold_start_trace_path || '',
                }
              : isTraceConvertScenario.value
                ? {
                    trace_file_path: form.value.trace_file_path || '',
                  }
                : isTraceAnalysisScenario.value
                  ? {
                      trace_file_path: form.value.trace_file_path || '',
                      app_package: form.value.app_package || '',
                    }
                  : isMemoryPeakScenario.value
                  ? {
                      app_package: form.value.memory_app_package || '',
                    }
                  : isTestExecutionScenario.value
                    ? {
                        enable_result_review: form.value.enable_result_review !== false,
                      }
                    : {}),
        // 测试执行场景：记忆回放开关（YAML 声明的 memory_playback 输入）
        ...(isTestExecutionScenario.value
          ? { memory_playback: form.value.memory_playback ? 'true' : 'false' }
          : {}),
        ...skillInputs,
      },
    }, locale.value))
    assertTaskAgentSelection(requestedAgent, res.data)
    showDialog.value = false
    ElMessage.success(t('scenarios.taskCreated'))
    router.push({ name: 'pipeline', params: { taskId: res.data.id } })
    startTask(res.data.id).catch(e => console.error('Failed to start task:', e))
  } catch (e: any) {
    const detail = e.response?.data?.detail
    if (detail && typeof detail === 'string' && detail.length > 80) {
      ElMessageBox.alert(
        detail.replace(/; ?/g, '\n').replace(/; /g, '\n'),
        t('scenarios.createFailed'),
        { type: 'error', customClass: 'task-error-dialog' },
      )
    } else {
      ElMessage.error(detail || e.message || t('scenarios.createFailed'))
    }
  }
}
</script>

<template>
  <AgentStatusBar
    v-if="embedded && scenario"
    class="hidden"
    :selected-agent="selectedAgent"
    @select="onAgentSelect"
    @status-updated="onStatusUpdated"
  />

  <div :class="embedded ? '' : 'p-8 max-w-[1400px] mx-auto animate-fade-in'">
    <template v-if="!embedded">
    <div class="mb-8">
      <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">{{ t('scenarios.title') }}</h2>
      <p class="text-[13px] text-[var(--text-secondary)] mt-1">{{ t('scenarios.description') }}</p>
    </div>

    <AgentStatusBar :selected-agent="selectedAgent" @select="onAgentSelect" @status-updated="onStatusUpdated" />

    <div v-if="loading" class="animate-pulse mt-8">
      <!-- Skeleton scenario groups -->
      <div class="mb-8">
        <div class="flex items-center justify-between mb-4">
          <div class="h-4 w-32 rounded bg-[#e8eaed]"></div>
          <div class="h-3 w-20 rounded bg-[#eef0f2]"></div>
        </div>
        <div class="grid grid-cols-4 gap-3">
          <div v-for="i in 8" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] p-3">
            <div class="flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg bg-[#f2f3f5]"></div>
              <div class="flex-1 space-y-1.5">
                <div class="h-3 w-20 rounded bg-[#e8eaed]"></div>
                <div class="h-2 w-12 rounded bg-[#eef0f2]"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="mb-8">
        <div class="flex items-center justify-between mb-4">
          <div class="h-4 w-28 rounded bg-[#e8eaed]"></div>
          <div class="h-3 w-20 rounded bg-[#eef0f2]"></div>
        </div>
        <div class="grid grid-cols-4 gap-3">
          <div v-for="i in 4" :key="i" class="bg-white rounded-lg border border-[var(--border-card)] p-3">
            <div class="flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg bg-[#f2f3f5]"></div>
              <div class="flex-1 space-y-1.5">
                <div class="h-3 w-16 rounded bg-[#e8eaed]"></div>
                <div class="h-2 w-10 rounded bg-[#eef0f2]"></div>
              </div>
            </div>
          </div>
        </div>
      </div>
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
            :class="['group relative rounded-lg transition-all duration-200 border bg-white overflow-visible', isScenarioDisabled(s) ? 'opacity-40 cursor-not-allowed border-[var(--border-card)]' : selectedScenario?.id === s.id ? 'border-[var(--accent-blue)] shadow-[0_0_0_1px_var(--accent-blue)] cursor-pointer' : 'border-[var(--border-card)] hover:border-[var(--accent-blue)] hover:shadow-[var(--shadow-md)] cursor-pointer']"
          >
            <div class="p-3 flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg flex items-center justify-center shrink-0 text-base leading-none overflow-hidden" :style="{ background: s.color + '15', color: s.color }">{{ s.icon }}</div>
              <div class="min-w-0 flex-1">
                <h4 class="text-[12px] font-semibold text-[var(--text-primary)] truncate leading-tight mb-0.5">{{ scenarioName(s) }}</h4>
                <div class="flex items-center gap-1">
                  <span class="text-[10px] text-[var(--text-muted)]">{{ s.pipeline.nodes.length }} nodes</span>
                  <div class="flex gap-0.5 ml-auto">
                    <span v-for="(node, i) in s.pipeline.nodes.slice(0, 6)" :key="i"
                      class="w-1.5 h-1.5 rounded-full"
                      :style="{ background: node.remediation ? '#9C27B0' : s.color + '60' }"
                      :title="nodeName(node) + (node.remediation ? ' (loop)' : '')" />
                    <span v-if="s.pipeline.nodes.length > 6" class="text-[8px] text-[var(--text-muted)]">+{{ s.pipeline.nodes.length - 6 }}</span>
                  </div>
                </div>
              </div>
            </div>
            <div class="absolute left-0 right-0 top-full z-20 mt-1 hidden group-hover:block">
              <div class="bg-white rounded-lg border border-[var(--border-card)] shadow-[var(--shadow-md)] p-3 text-left">
                <p class="text-[11px] text-[var(--text-secondary)] leading-relaxed mb-2">{{ scenarioDesc(s) }}</p>
                <div class="flex flex-wrap gap-1 mb-1">
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#f0f4ff] text-[var(--accent-blue)]">{{ t('scenarios.input') }}: {{ s.inputs.join(', ') || '-' }}</span>
                  <span class="text-[9px] px-1 py-0.5 rounded bg-[#0fff4] text-[var(--accent-green)]">{{ t('scenarios.output') }}: {{ s.outputs.join(', ') || '-' }}</span>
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
    </template>

    <el-drawer v-model="showDialog" :title="t('scenarios.configure', { name: scenarioName(selectedScenario) })" direction="rtl" :size="drawerFullscreen ? '100%' : '800px'" :close-on-click-modal="true" class="scenario-config-drawer" @opened="handleScenarioDrawerOpened" @closed="handleScenarioDrawerClosed">
      <template #header>
        <div class="flex items-center justify-between w-full pr-2">
          <span class="text-[16px] font-medium text-[var(--text-primary)] truncate">{{ t('scenarios.configure', { name: scenarioName(selectedScenario) }) }}</span>
          <el-button text size="small" @click="drawerFullscreen = !drawerFullscreen" class="!p-1 !h-7">
            <svg
              v-if="!drawerFullscreen"
              viewBox="0 0 16 16"
              width="16"
              height="16"
              fill="none"
              stroke="currentColor"
              stroke-width="1.45"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path d="M9.2 2.8h4v4" />
              <path d="M13 3 9 7" />
              <path d="M6.8 13.2h-4v-4" />
              <path d="M3 13 7 9" />
            </svg>
            <svg
              v-else
              viewBox="0 0 16 16"
              width="16"
              height="16"
              fill="none"
              stroke="currentColor"
              stroke-width="1.45"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path d="M13.2 6.8h-4v-4" />
              <path d="M9.3 6.7 13 3" />
              <path d="M2.8 9.2h4v4" />
              <path d="M6.7 9.3 3 13" />
            </svg>
          </el-button>
        </div>
      </template>
      <div v-if="!drawerContentReady" class="h-full min-h-[360px] flex items-center justify-center text-[12px] text-[var(--text-muted)]">
        <span class="inline-block w-4 h-4 mr-2 border-2 border-[var(--accent-blue)] border-t-transparent rounded-full animate-spin" />
        {{ t('common.loading') || '加载配置…' }}
      </div>
      <div v-else>
      <div v-if="isCangjieScenario" class="mb-4">
        <el-button text size="small" @click="cangjieGuideVisible = true">
          <el-icon class="mr-1"><Document /></el-icon>{{ t('envConfig.cangjieSetupGuide') }}
        </el-button>
      </div>
      <el-form label-width="220px">
        <div v-if="selectedScenario?.hint" class="rounded-lg border border-[var(--border-card)] bg-[#f8f9fb] p-3 mb-4">
          <div class="text-[12px] text-[var(--text-secondary)] leading-relaxed">{{ selectedScenario.hint }}</div>
        </div>
        <template v-if="isBenchmarkScenario">
          <el-form-item :label="t('scenarios.benchmarkCase')" required>
            <el-select v-model="form.benchmark_id" class="w-full" :placeholder="t('scenarios.benchmarkPlaceholder')">
              <el-option v-for="item in benchmarkCases" :key="item.id" :label="item.name" :value="item.id" />
            </el-select>
          </el-form-item>
          <div class="rounded-lg border border-[var(--border-card)] bg-[#f8f9fb] p-3 mb-4">
            <div class="text-[12px] font-medium text-[var(--text-primary)] mb-1">{{ t('scenarios.autoWorkspace') }}</div>
            <div class="text-[11px] text-[var(--text-secondary)] leading-relaxed">
              {{ benchmarkWorkspaceRoot }}/{{ form.benchmark_id }}/&lt;task-id&gt;
            </div>
            <div class="text-[11px] text-[var(--text-muted)] mt-1">
              {{ t('scenarios.autoWorkspaceDesc') }}
            </div>
          </div>
        </template>
        <template v-else-if="isUiFidelityScenario">
          <!-- Figma 输入模式切换 -->
          <el-form-item :label="t('scenarios.figmaInputMode')" required>
            <el-radio-group v-model="figmaInputMode">
              <el-radio value="url">{{ t('scenarios.figmaModeUrl') }}</el-radio>
              <el-radio value="manual">{{ t('scenarios.figmaModeManual') }}</el-radio>
            </el-radio-group>
          </el-form-item>

          <!-- 模式1: Figma URL -->
          <template v-if="figmaInputMode === 'url'">
            <el-form-item :label="t('scenarios.figmaUrl')" required>
              <el-input v-model="form.figma_url" :placeholder="t('scenarios.figmaUrlPlaceholder')" />
            </el-form-item>
          </template>

          <!-- 模式2: Figma 截图 + 布局树 -->
          <template v-else>
            <el-form-item :label="t('scenarios.figmaScreenshot')" required>
              <div class="w-full flex gap-2 items-center">
                <el-input v-model="form.figma_screenshot" class="flex-1" :placeholder="t('scenarios.figmaScreenshotPlaceholder')" />
                <el-button size="small" @click="openFidelityFilePicker('figma_screenshot')">{{ t('scenarios.selectFile') }}</el-button>
              </div>
            </el-form-item>
            <el-form-item>
              <template #label>
                <span class="inline-flex items-center gap-1">
                  {{ t('scenarios.figmaLayoutTree') }}
                  <el-tooltip placement="top" effect="light" :show-after="200">
                    <template #content>
                      <pre class="text-[11px] leading-[1.5] font-mono whitespace-pre m-0">{{ figmaLayoutTreeSampleJson }}</pre>
                    </template>
                    <el-icon class="text-[var(--text-muted)] cursor-help"><QuestionFilled /></el-icon>
                  </el-tooltip>
                </span>
              </template>
              <div class="w-full flex gap-2 items-center">
                <el-input v-model="form.figma_layout_tree" class="flex-1" :placeholder="t('scenarios.figmaLayoutTreePlaceholder')" />
                <el-button size="small" @click="openFidelityFilePicker('figma_layout_tree')">{{ t('scenarios.selectFile') }}</el-button>
              </div>
            </el-form-item>
          </template>

          <!-- 鸿蒙渲染图 -->
          <el-form-item :label="t('scenarios.harmonyScreenshot')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.harmony_screenshot" class="flex-1" :placeholder="t('scenarios.harmonyScreenshotPlaceholder')" />
              <el-button size="small" @click="openFidelityFilePicker('harmony_screenshot')">{{ t('scenarios.selectFile') }}</el-button>
            </div>
          </el-form-item>

          <!-- 鸿蒙 Inspector View Tree -->
          <el-form-item label-width="220px">
            <template #label>
              <span class="inline-flex items-center gap-1">
                {{ t('scenarios.harmonyInspectorTree') }}
                <el-tooltip placement="top" effect="light" :show-after="200">
                  <template #content>
                    <pre class="text-[11px] leading-[1.5] font-mono whitespace-pre m-0">{{ inspectorTreeSampleJson }}</pre>
                  </template>
                  <el-icon class="text-[var(--text-muted)] cursor-help"><QuestionFilled /></el-icon>
                </el-tooltip>
              </span>
            </template>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.harmony_inspector_tree" class="flex-1" :placeholder="t('scenarios.harmonyInspectorTreePlaceholder')" />
              <el-button size="small" @click="openFidelityFilePicker('harmony_inspector_tree')">{{ t('scenarios.selectFile') }}</el-button>
            </div>
          </el-form-item>
        </template>
        <template v-else-if="isD2cFigmaToArkuiScenario" style="display:none">
          <!-- d2c-figma-to-arkui now uses generic WorkflowInputForm (figma_url only).
               This branch is kept as a dead guard so isD2cFigmaToArkuiScenario
               references in script remain valid but never render. -->
        </template>
        <template v-else-if="isArktsOomLikeScenario">
          <input ref="heapSnapshotFileInput" type="file" accept=".rawheap,.heapsnapshot,.log,.json" class="hidden" @change="onHeapSnapshotFileChange" />
          <el-form-item :label="t('scenarios.heapSnapshotPath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.heap_snapshot_path" class="flex-1" :placeholder="t('scenarios.heapSnapshotPlaceholder')" />
              <el-button size="small" @click="heapSnapshotFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('heap_snapshot')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.oomDiagnosisHint') }}</p>
          </el-form-item>
          <template v-if="isArktsOomSourceScenario">
            <input ref="sourceCodeFileInput" type="file" webkitdirectory class="hidden" @change="onSourceCodeFileChange" />
            <input ref="sourcemapFileInput" type="file" accept=".js,.map,.json" class="hidden" @change="onSourceMapFileChange" />
            <el-form-item :label="t('scenarios.sourceCodePath')">
              <div class="w-full flex gap-2 items-center">
                <el-input v-model="form.source_code_path" class="flex-1" :placeholder="t('scenarios.sourceCodePlaceholder')" />
                <el-button size="small" @click="openFolderPicker('source_code')">{{ t('scenarios.selectDirectory') }}</el-button>
              </div>
              <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.sourceCodeHint') }}</p>
            </el-form-item>
            <el-form-item :label="t('scenarios.sourcemapPath')">
              <div class="w-full flex gap-2 items-center">
                <el-input v-model="form.sourcemap_path" class="flex-1" :placeholder="t('scenarios.sourcemapPlaceholder')" />
                <el-button size="small" @click="sourcemapFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              </div>
              <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.sourcemapHint') }}</p>
            </el-form-item>
          </template>
        </template>
        <template v-else-if="isNativeOomScenario">
          <input ref="nativeOomFileInput" type="file" accept=".txt,.json,.log" class="hidden" @change="onNativeOomFileChange" />
          <el-form-item :label="t('scenarios.nativeOomDataPath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.native_oom_data_path" class="flex-1" :placeholder="t('scenarios.nativeOomDataPlaceholder')" />
              <el-button size="small" @click="nativeOomFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('native_oom')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.nativeOomDiagnosisHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isJsCrashScenario">
          <input ref="jsCrashFileInput" type="file" accept=".txt,.log,.json" class="hidden" @change="onJsCrashFileChange" />
          <el-form-item :label="t('scenarios.jsCrashLogPath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.js_crash_log_path" class="flex-1" :placeholder="t('scenarios.jsCrashLogPlaceholder')" />
              <el-button size="small" @click="jsCrashFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('js_crash')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.jsCrashDiagnosisHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isCppCrashScenario">
          <input ref="cppCrashFileInput" type="file" accept=".txt,.log,.json" class="hidden" @change="onCppCrashFileChange" />
          <el-form-item :label="t('scenarios.cppCrashLogPath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.cppcrash_log_path" class="flex-1" :placeholder="t('scenarios.cppCrashLogPlaceholder')" />
              <el-button size="small" @click="cppCrashFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('cppcrash')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.cppCrashDiagnosisHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isAppFreezeScenario">
          <input ref="appFreezeFileInput" type="file" accept=".txt,.log,.json" class="hidden" @change="onAppFreezeFileChange" />
          <el-form-item :label="t('scenarios.appFreezeLogPath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.appfreeze_log_path" class="flex-1" :placeholder="t('scenarios.appFreezeLogPlaceholder')" />
              <el-button size="small" @click="appFreezeFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('appfreeze')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.appFreezeDiagnosisHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isColdStartScenario">
          <input ref="coldStartFileInput" type="file" accept=".trace,.json,.txt,.log" class="hidden" @change="onColdStartFileChange" />
          <el-form-item :label="t('scenarios.appPackage')">
            <el-input v-model="form.app_package" class="w-full" :placeholder="t('scenarios.appPackagePlaceholder')" />
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.appPackageHint') }}</p>
          </el-form-item>
          <el-form-item :label="t('scenarios.coldStartTracePath')">
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.cold_start_trace_path" class="flex-1" :placeholder="t('scenarios.coldStartTracePlaceholder')" />
              <el-button size="small" @click="coldStartFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              <el-button size="small" @click="openFolderPicker('cold_start')">{{ t('scenarios.selectDirectory') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.coldStartDiagnosisHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isTraceConvertScenario">
          <input ref="traceConvertFileInput" type="file" accept=".htrace,.ftrace,.trace" class="hidden" @change="onTraceConvertFileChange" />
          <el-form-item :label="t('scenarios.traceFilePath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.trace_file_path" class="flex-1" :placeholder="t('scenarios.traceFilePlaceholder')" />
              <el-button size="small" @click="traceConvertFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.traceFileHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isTraceAnalysisScenario">
          <input ref="traceAnalysisFileInput" type="file" accept=".htrace,.ftrace,.trace,.db" class="hidden" @change="onTraceAnalysisFileChange" />
          <el-form-item :label="t('scenarios.traceFilePath')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.trace_file_path" class="flex-1" :placeholder="t('scenarios.traceFilePlaceholder')" />
              <el-button size="small" @click="traceAnalysisFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
            </div>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.traceAnalysisHint') }}</p>
          </el-form-item>
          <el-form-item :label="t('scenarios.appPackage')">
            <el-input v-model="form.app_package" class="w-full" :placeholder="t('scenarios.appPackagePlaceholder')" />
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.traceAnalysisAppPackageHint') }}</p>
          </el-form-item>
        </template>
        <template v-else-if="isMemoryPeakScenario">
          <el-form-item :label="t('scenarios.appPackage')" required>
            <el-input v-model="form.memory_app_package" class="w-full" :placeholder="t('scenarios.appPackagePlaceholder')" />
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.memoryPeakHint') }}</p>
          </el-form-item>
        </template>
        <template v-else>
          <template v-if="usesGenericWorkflowForm">
            <WorkflowInputForm
              v-model="workflowInputValues"
              :inputs="cangjieWorkflowInputs"
            />
            <el-form-item
              v-if="isCangjieScenario && needCangjieSpec"
              label="选择迁移规格文件（从 spec 目录单选一个 -SPEC.md）"
            >
              <div class="w-full flex gap-2 items-center mb-2">
                <el-input
                  v-model="specBrowseDir"
                  class="flex-1"
                  placeholder="spec 产出目录绝对路径（如 .../nodes/spec-generate/outputs/specs）"
                  @keyup.enter="browseSpecFiles"
                />
                <el-button size="small" :loading="specBrowseLoading" @click="browseSpecFiles">列出 .md</el-button>
              </div>
              <div v-if="specFiles.length" class="spec-file-list">
                <el-radio-group
                  :model-value="String(workflowInputValues.selected_spec_file ?? '')"
                  @update:model-value="pickSpec(String($event))"
                >
                  <el-radio
                    v-for="f in specFiles"
                    :key="f.path"
                    :value="f.path"
                    class="spec-file-radio"
                  >{{ f.name }}</el-radio>
                </el-radio-group>
              </div>
              <p class="text-[12px] text-[var(--text-muted)] mt-1">选中后将填入"选中的迁移规格文件"字段；预览请等任务跑起来后在节点产物浏览器查看。</p>
            </el-form-item>
          </template>
          <template v-else>
          <el-form-item v-if="!isTestExecutionScenario && !isCangjieScenario" :label="t('scenarios.androidPath')" required>
            <el-select
              v-if="useProjectDropdown"
              v-model="form.android_project_path"
              :placeholder="t('scenarios.androidPathPlaceholder')"
              v-bind="projectPathSelectProps"
              class="w-full"
              @change="onSourceProjectChange"
            >
              <el-option
                v-for="p in sourceProjects"
                :key="p.id"
                :label="`${p.name} (${p.path})`"
                :value="p.path"
              />
            </el-select>
            <el-input
              v-else
              v-model="form.android_project_path"
              :placeholder="isUiVisualAlignScenario ? t('scenarios.androidScreenshotPlaceholder') : t('scenarios.androidPathPlaceholder')"
            />
          </el-form-item>
          <el-form-item v-if="isUiVisualAlignScenario" :label="t('scenarios.androidSourcePath')">
            <el-input v-model="form.android_source_project_path" :placeholder="t('scenarios.androidSourcePlaceholder')" />
          </el-form-item>
          <el-form-item v-if="!isTestExecutionScenario && !isCangjieScenario" :label="isUiVisualAlignScenario ? t('scenarios.kmpProjectPath') : t('scenarios.targetPath')" required>
            <el-select
              v-if="useProjectDropdown"
              v-model="form.target_project_path"
              :placeholder="t('scenarios.targetPathPlaceholder')"
              v-bind="projectPathSelectProps"
              class="w-full"
              @change="onTargetProjectChange"
            >
              <el-option
                v-for="p in transformedProjects"
                :key="p.id"
                :label="`${p.name} (${p.path})`"
                :value="p.path"
              />
            </el-select>
            <el-input
              v-else
              v-model="form.target_project_path"
              :placeholder="isUiVisualAlignScenario ? t('scenarios.kmpProjectPlaceholder') : t('scenarios.targetPathPlaceholder')"
            />
          </el-form-item>
          <el-form-item v-if="!isTestExecutionScenario" :label="t('scenarios.outputPath')">
            <el-input v-model="form.assets_output_path" :placeholder="t('scenarios.outputPathPlaceholder')" />
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.reportOutputPath')">
            <el-input v-model="form.report_output_path" :placeholder="t('scenarios.reportOutputPathPlaceholder')" />
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('testExecution.resultReview')">
            <el-checkbox v-model="form.enable_result_review">
              {{ t('testExecution.enableResultReview') }}
            </el-checkbox>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('testExecution.resultReviewHint') }}</p>
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.singleTestCase')">
            <el-input
              v-model="form.single_test_case"
              type="textarea"
              :rows="2"
              :placeholder="t('scenarios.singleTestCasePlaceholder')"
            />
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.batchTestCases')">
            <div class="w-full flex gap-2 items-center">
              <el-input
                v-model="form.batch_test_cases"
                type="textarea"
                :rows="4"
                :placeholder="t('scenarios.batchTestCasesPlaceholder')"
                readonly
                class="flex-1"
              />
              <el-button size="small" @click="batchTestCaseFileInput?.click()">{{ t('scenarios.importTestCases') }}</el-button>
              <input
                ref="batchTestCaseFileInput"
                type="file"
                accept=".txt,.json,.csv,.md,.markdown"
                class="hidden"
                @change="onBatchTestCaseFileChange"
              />
            </div>
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.deviceSelect')">
            <component
              :is="DeviceSelectorInput"
              :model-value="form.device_sns"
              :devices="deviceList"
              :loading="deviceLoading"
              mode="real-only"
              multiple
              @update:model-value="onTestExecutionDevicesChange"
              @refresh="loadDevices"
            />
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.memoryPlayback')">
            <el-checkbox
              v-model="form.memory_playback"
              :disabled="isMultiDeviceExecution"
            >
              {{ t('scenarios.memoryPlaybackHint') }}
            </el-checkbox>
            <p v-if="isMultiDeviceExecution" class="text-[12px] text-[var(--text-muted)] mt-1 mb-0">
              {{ t('scenarios.memoryPlaybackMultiDisabled') }}
            </p>
          </el-form-item>
          </template>
        </template>
        <el-form-item :label="t('scenarios.agentType')" class="agent-config-item">
          <div class="flex gap-2">
            <div v-for="agent in (selectedScenario?.supported_agents || ['opencode'])" :key="agent"
              :class="['flex items-center gap-1.5 px-2.5 py-1 rounded-md border cursor-pointer transition-all', selectedAgent === agent ? 'border-[var(--accent-blue)] bg-[var(--bg-active)]' : 'border-[var(--border-card)] hover:border-[#c9cdd4]']"
              @click="selectedAgent = agent as CodingAgentType">
              <span class="text-[12px] font-medium">{{ agentLabels[agent] || agent }}</span>
              <span v-if="agentStatuses.find(s => s.agent_type === agent)?.ready" class="text-[9px] text-[var(--accent-green)]">●</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item v-if="selectedEnvironmentReadiness" label="运行环境">
          <div class="w-full rounded-lg border border-[var(--border-card)] bg-white overflow-hidden">
            <div class="flex items-center justify-between gap-3 px-3 py-2.5 bg-[#f8fafc]">
              <div class="flex items-center gap-2 min-w-0">
                <span
                  class="w-2 h-2 rounded-full shrink-0"
                  :class="environmentStartBlocked ? 'bg-red-500' : environmentPendingChecks.length ? 'bg-[#f59e0b]' : 'bg-[var(--accent-green)]'"
                />
                <span class="text-[12px] font-medium text-[var(--text-primary)]">
                  {{ environmentReadinessLoading ? '正在检测环境' : environmentStartBlocked ? `缺少 ${selectedEnvironmentReadiness.primaryMissing} 个启动必需项` : environmentPendingChecks.length ? '基础环境已就绪，完整验收仍需配置' : '运行环境已就绪' }}
                </span>
              </div>
              <div class="flex items-center gap-1 shrink-0">
                <el-button text size="small" :loading="environmentReadinessLoading" @click="refreshEnvironmentReadiness">重新检测</el-button>
                <el-button v-if="environmentPendingChecks.length" text type="primary" size="small" @click="openEnvironmentConfig">去配置</el-button>
              </div>
            </div>
            <div v-if="environmentPendingChecks.length" class="divide-y divide-[var(--border-subtle)]">
              <div v-for="check in environmentPendingChecks" :key="check.id" class="flex items-start gap-2 px-3 py-2">
                <span
                  class="mt-1 w-1.5 h-1.5 rounded-full shrink-0"
                  :class="isPrimaryEnvironmentCheck(check.id) ? 'bg-red-500' : 'bg-[#f59e0b]'"
                />
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-2">
                    <span class="text-[11px] font-medium text-[var(--text-primary)]">{{ check.label }}</span>
                    <span class="text-[9px] px-1.5 py-0.5 rounded" :class="isPrimaryEnvironmentCheck(check.id) ? 'bg-red-50 text-red-600' : 'bg-amber-50 text-amber-700'">
                      {{ isPrimaryEnvironmentCheck(check.id) ? '启动必需' : '完整验收' }}
                    </span>
                  </div>
                  <div class="text-[10px] text-[var(--text-muted)] mt-0.5">{{ check.detail }}</div>
                </div>
              </div>
            </div>
            <div v-else class="px-3 py-2 text-[10px] text-[var(--text-muted)]">
              Coding Agent、Skills、开发工具和验收能力均已通过检测。
            </div>
          </div>
        </el-form-item>
      </el-form>

      <!-- 功能树选择面板（全宽，与执行节点表格同布局） -->
      <Transition name="feature-tree-panel">
      <div v-if="showFeatureTreePicker" class="mt-4" data-testid="feature-tree-picker">
        <div class="flex items-center justify-between gap-2 mb-2">
          <div class="flex items-center gap-2">
            <span class="text-[13px] font-medium text-[var(--text-primary)]">{{ t('scenarios.selectMigrationPages') }}</span>
            <span class="text-[11px] text-[var(--text-muted)]">{{ t('scenarios.selectedCount', { selected: selectedFeatureNodes.length, leaves: selectedLeafFeatures.length }) }}</span>
          </div>
          <div class="flex items-center gap-2">
            <el-button size="small" @click="triggerFeatureTreeImport">{{ t('scenarios.importFeatureTree') }}</el-button>
            <el-button size="small" type="primary" :loading="generatingFeatureTree" @click="generateFeatureTree">
              {{ t('scenarios.autoGenerateFeatureTree') }}
            </el-button>
            <input ref="featureTreeFileInput" type="file" accept=".json,application/json" class="hidden" @change="onFeatureTreeFileChange" />
          </div>
        </div>
        <div class="border border-[var(--border-card)] rounded-lg overflow-hidden bg-white">
          <div class="px-3 py-2 border-b border-[var(--border-subtle)] bg-[#f8f9fb]">
            <div class="flex items-center gap-2">
              <span class="text-[13px] font-medium text-[var(--text-primary)] truncate">{{ featureTreeAppName || t('scenarios.featureTree') }}</span>
              <el-tag v-if="featureTreeModifiedTime" size="small" type="info" class="text-[10px]">{{ t('scenarios.generatedAt', { time: formatModifiedTime(featureTreeModifiedTime) }) }}</el-tag>
            </div>
          </div>
          <div v-if="selectedScopeTooBroad" class="px-3 py-2 border-b border-amber-200 bg-amber-50 text-[12px] text-amber-700">
            {{ t('scenarios.scopeTooBroad', { count: selectedLeafFeatures.length }) }}
          </div>
          <div v-if="featureTreeLoading" class="h-[360px] flex items-center justify-center text-[12px] text-[var(--text-muted)]">{{ t('scenarios.loadingFeatureTree') }}</div>
          <div v-else-if="featureTreeError && !featureTreeNodes.length" class="h-[360px] flex items-center justify-center text-[12px] text-red-500">{{ featureTreeError }}</div>
          <div v-else-if="!featureTreeNodes.length" class="h-[360px] flex items-center justify-center text-[12px] text-[var(--text-muted)]">{{ t('scenarios.fillAndroidHint') }}</div>
          <div v-else class="grid grid-cols-[minmax(0,1fr)_280px] h-[360px] min-h-0 overflow-hidden">
            <div class="min-h-0 overflow-y-auto overflow-x-hidden p-3 border-r border-[var(--border-subtle)]">
              <el-tree
                :data="featureTreeNodes"
                :props="featureTreeProps"
                node-key="id"
                show-checkbox
                :default-expanded-keys="defaultExpandedFeatureKeys"
                :expand-on-click-node="false"
                @check="onFeatureCheck"
                class="feature-tree"
              >
                <template #default="{ data }">
                  <div class="flex items-center gap-2 min-w-0 pr-2">
                    <span class="text-[12px] text-[var(--text-primary)] truncate flex-1 min-w-0">{{ data.label }}</span>
                    <el-tag v-if="!data.children?.length" size="small" type="success" class="text-[9px] shrink-0">{{ t('scenarios.leafTag') }}</el-tag>
                    <span v-if="data.sourceFile" class="text-[10px] text-[var(--text-muted)] truncate shrink-0 max-w-[180px]" :title="data.sourceFile">{{ data.sourceFile }}</span>
                  </div>
                </template>
              </el-tree>
            </div>
            <div class="min-h-0 overflow-y-auto p-3 bg-[#fbfcfd]">
              <div class="text-[12px] font-medium text-[var(--text-primary)] mb-2">{{ t('scenarios.selectSummary') }}</div>
              <div v-if="selectedFeatureNodes.length === 0" class="text-[12px] text-[var(--text-muted)] leading-relaxed">
                {{ t('scenarios.selectFromLeft') }}
              </div>
              <div v-else class="space-y-3">
                <div class="text-[11px] text-[var(--text-muted)] leading-relaxed bg-white border border-[var(--border-subtle)] rounded px-2 py-1">
                  {{ t('scenarios.midLevelHint') }}
                </div>
                <div>
                  <div class="text-[11px] text-[var(--text-muted)] mb-1">{{ t('scenarios.selectedPaths') }}</div>
                  <div class="space-y-1">
                    <div v-for="node in selectedFeatureNodes" :key="node.id" class="text-[11px] text-[var(--text-secondary)] leading-relaxed bg-white border border-[var(--border-subtle)] rounded px-2 py-1">
                      {{ node.path.join(' > ') }}
                    </div>
                  </div>
                </div>
                <div>
                  <div class="text-[11px] text-[var(--text-muted)] mb-1">{{ t('scenarios.sourceFiles') }} {{ selectedSourceFiles.length }}</div>
                  <div class="space-y-1 max-h-[130px] overflow-auto">
                    <div v-for="file in selectedSourceFiles" :key="file" class="text-[10px] text-[var(--text-secondary)] font-mono truncate bg-white border border-[var(--border-subtle)] rounded px-2 py-1" :title="file">
                      {{ file }}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      </Transition>

      <!-- 执行节点表格 -->
      <div v-if="selectedScenario?.pipeline.nodes?.length" class="mt-4">
        <div class="flex items-center gap-2 mb-2">
          <span class="text-[13px] font-medium text-[var(--text-primary)]">{{ t('scenarios.selectNodes') }}</span>
          <span class="text-[11px] text-[var(--text-muted)]">{{ selectedNodeIds.size }}/{{ selectedScenario?.pipeline.nodes.length }}</span>
        </div>
        <el-table ref="nodeTableRef" :data="selectedScenario?.pipeline.nodes || []" max-height="280" size="small" border row-key="id" @row-click="(row: any) => toggleNode(row.id)" @selection-change="onTableSelectionChange" class="node-table">
          <el-table-column type="selection" width="40" />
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
                    <el-tooltip placement="right" effect="light" :show-after="200" :hide-after="0" :offset="16" :disabled="!skill.description" popper-class="skill-desc-popper" :gpu-performance="false">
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
                <el-button size="small" text class="skill-action-btn" @click.stop="openSkillFolderPicker(row.id)" title="浏览本地 Skill 目录">
                  <el-icon><FolderOpened /></el-icon>
                </el-button>
              </div>
              <span v-else class="text-[11px] text-[var(--text-muted)]">—</span>
            </template>
          </el-table-column>
          <el-table-column prop="description" :label="t('scenarios.nodeDesc')" min-width="200" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="text-[11px] text-[var(--text-muted)]">{{ nodeDesc(row) }}</span>
              <el-tag v-if="row.remediation" size="small" type="warning" class="ml-2 text-[9px]">↻ {{ row.remediation.label || 'remediation' }}</el-tag>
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

    <!-- 提示词详情弹窗 -->
    <el-dialog v-model="promptDialogVisible" :title="currentPromptItem?.node_name || t('scenarios.promptDetail')" width="720px" :close-on-click-modal="true" append-to-body>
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
      </div>

      <template #footer>
        <el-button @click="showDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :disabled="environmentStartBlocked" @click="submitTask">{{ t('scenarios.createStart') }}</el-button>
      </template>
    </el-drawer>

    <CangjieSetupGuideDrawer v-model:visible="cangjieGuideVisible" />

    <TestDesignDialog
      v-model="showTestDesignDialog"
      :scenario="selectedScenario"
      :selected-agent="selectedAgent"
      :agent-statuses="agentStatuses"
      @update:selectedAgent="onAgentSelect"
    />

    <!-- Folder Picker Dialog -->
    <el-dialog
      v-model="folderPickerVisible"
      :title="filePickerMode ? t('scenarios.selectFile') : t('scenarios.selectDirectory')"
      width="600px"
      class="!rounded-xl"
      @closed="filePickerMode = false"
    >
      <div v-loading="browseLoading" class="folder-picker">
        <div class="flex items-center gap-2 mb-3 px-1">
          <el-button size="small" :icon="ArrowUp" @click="goUp" :disabled="!browseParent" text />
          <span class="font-mono text-[12px] text-[var(--text-muted)] truncate flex-1">{{ browsePath || '/' }}</span>
        </div>
        <div class="border border-[var(--border-light)] rounded-lg overflow-hidden max-h-[400px] overflow-y-auto">
          <div
            v-if="browseParent"
            class="flex items-center gap-2 px-3 py-2 hover:bg-blue-50 dark:hover:bg-blue-950 cursor-pointer transition-colors border-b border-[var(--border-light)]"
            @click="goUp"
          >
            <el-icon class="text-[var(--text-muted)]"><FolderOpened /></el-icon>
            <span class="text-[13px] text-[var(--text-muted)] italic">..</span>
          </div>
          <div
            v-for="item in browseItems"
            :key="item.path"
            class="flex items-center gap-2 px-3 py-2 cursor-pointer transition-colors border-b border-[var(--border-light)] last:border-0"
            :class="browsePath === item.path ? 'bg-blue-50 dark:bg-blue-950' : 'hover:bg-[var(--bg-hover)]'"
            @click="onBrowseItemClick(item)"
          >
            <el-icon :class="item.is_dir ? 'text-blue-400' : 'text-[var(--text-muted)]'">
              <FolderOpened v-if="item.is_dir" />
              <Document v-else />
            </el-icon>
            <span class="text-[13px] text-[var(--text-primary)] flex-1">{{ item.name }}</span>
            <span
              v-if="browsePath === item.path"
              class="text-[11px] text-blue-500 font-medium"
            >{{ t('scenarios.selected') }}</span>
          </div>
          <div v-if="browseItems.length === 0 && !browseLoading" class="py-8 text-center text-[12px] text-[var(--text-muted)]">
            {{ t('scenarios.noSubdirectories') }}
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="folderPickerVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :disabled="!browsePath" @click="selectAndCloseFolder">
          {{ filePickerMode ? t('scenarios.selectFile') : t('scenarios.selectDirectory') }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Skill 拉取进度对话框 -->
    <el-dialog
      v-model="pullProgress.visible"
      :show-close="false"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
      width="480px"
      title="正在拉取 Skill"
      align-center
    >
      <div style="text-align: center; padding: 10px 0;">
        <p style="margin-bottom: 16px; color: #606266;">{{ pullProgress.skillName }}</p>
        <el-progress
          :percentage="pullProgress.percent"
          :stroke-width="20"
          :text-inside="true"
          striped
          striped-flow
          :status="pullProgress.percent >= 100 ? 'success' : ''"
        />
        <p style="margin-top: 16px; color: #909399; font-size: 13px;">{{ pullProgress.message }}</p>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.scenario-config-drawer :deep(.el-drawer__body) { padding: 16px 20px; overflow-y: auto; }
.scenario-config-drawer :deep(.el-drawer__footer) { border-top: 1px solid var(--border-subtle); padding: 12px 20px; }
.agent-config-item { margin-top: 26px; padding-top: 20px; border-top: 1px solid var(--border-subtle); }
.node-table :deep(.el-table__row) { cursor: pointer; }
.skill-cell .skill-action-btn { margin-left: 0 !important; padding: 5px 3px !important; }
/* 下拉选项内 tooltip trigger 撑满 */
:deep(.el-select-dropdown__item .el-tooltip__trigger) { display: block; }
.prompt-collapse :deep(.el-collapse-item__header) { height: auto !important; line-height: 1.5 !important; padding: 4px 0 !important; }
.prompt-collapse :deep(.el-collapse-item__wrap) { border-bottom: none !important; }
.prompt-collapse :deep(.el-collapse-item__content) { padding: 0 8px 8px !important; }
.feature-tree :deep(.el-tree-node__content) {
  height: 28px;
}
/* 功能树面板显示/隐藏过渡动画 */
.feature-tree-panel-enter-active,
.feature-tree-panel-leave-active {
  transition: opacity 0.3s ease, transform 0.3s ease, max-height 0.3s ease;
  max-height: 500px;
  overflow: hidden;
}
.feature-tree-panel-enter-from,
.feature-tree-panel-leave-to {
  opacity: 0;
  transform: translateY(-8px);
  max-height: 0;
}
textarea { scrollbar-width: thin; scrollbar-color: #444 #1a1a2e; }
textarea::-webkit-scrollbar { width: 6px; }
textarea::-webkit-scrollbar-thumb { background: #444; border-radius: 3px; }
textarea::-webkit-scrollbar-track { background: #1a1a2e; }
.spec-file-list { max-height: 200px; overflow-y: auto; border: 1px solid var(--border-card); border-radius: 8px; padding: 10px 12px; background: #f8f9fb; }
.spec-file-radio { display: flex; margin: 0 0 6px 0; height: auto; line-height: 1.4; }
.spec-file-radio:last-child { margin-bottom: 0; }
</style>

<style>
/* 全局样式：限制提示框宽度（teleport 内容在 scoped 外） */
.skill-desc-popper { max-width: 280px !important; }
.skill-desc-popper .el-popper__content { max-width: 260px !important; word-break: break-word; }
.el-popper.is-dark { max-width: 400px !important; word-break: break-word; }
/* Skill 下拉选项 padding 缩小，消除左侧大间距 */
.el-select-dropdown__item { padding-left: 8px !important; padding-right: 8px !important; }
</style>
