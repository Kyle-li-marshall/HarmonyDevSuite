<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, watch, nextTick } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElForm, ElFormItem, ElInput, ElButton, ElDialog, ElMessage, ElTag, ElTree, ElSelect, ElOption, ElOptionGroup, ElTable, ElTableColumn, ElRadioGroup, ElRadio, ElTooltip } from 'element-plus'
import { Refresh, QuestionFilled, ArrowUp, FolderOpened } from '@element-plus/icons-vue'
import type { TableInstance } from 'element-plus'
import { getScenarioGroups, createTask, startTask, previewPrompt, getFeatureTreeSource, getFeatureTreeFromProject, getTask, getTaskArtifact, getEnvironmentConfig, getDevices, getHomeGraphStatus, installHomeGraph } from '../api'
import type { DeviceInfo } from '../api'
import axios from 'axios'
import type { ScenarioGroup, CodingAgentType, AgentStatus, PromptPreviewItem } from '../types'
import AgentStatusBar from '../components/AgentStatusBar.vue'
import TestDesignDialog from '../components/TestDesignDialog.vue'
import { normalizeFeatureTree } from '../utils/featureTree'
import type { FeatureTreeNode } from '../utils/featureTree'

const { t, locale } = useI18n()
const router = useRouter()
const route = useRoute()
const groups = ref<ScenarioGroup[]>([])
const selectedScenario = ref<any>(null)
const showDialog = ref(false)
const drawerFullscreen = ref(false)
const showTestDesignDialog = ref(false)
const loading = ref(true)
const selectedAgent = ref<CodingAgentType>('opencode')
const agentStatuses = ref<AgentStatus[]>([])
const promptPreviewItems = ref<PromptPreviewItem[]>([])
const promptPreviewLoading = ref(false)
const agentAvailable = ref(false)
const agentPath = ref<string | null>(null)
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
const figmaScreenshotFileInput = ref<HTMLInputElement | null>(null)
const figmaLayoutTreeFileInput = ref<HTMLInputElement | null>(null)
const harmonyScreenshotFileInput = ref<HTMLInputElement | null>(null)
const harmonyInspectorTreeFileInput = ref<HTMLInputElement | null>(null)
const heapSnapshotFileInput = ref<HTMLInputElement | null>(null)
const nativeOomFileInput = ref<HTMLInputElement | null>(null)
const jsCrashFileInput = ref<HTMLInputElement | null>(null)
const cppCrashFileInput = ref<HTMLInputElement | null>(null)
const appFreezeFileInput = ref<HTMLInputElement | null>(null)
const sourceCodeFileInput = ref<HTMLInputElement | null>(null)
const sourcemapFileInput = ref<HTMLInputElement | null>(null)
const folderPickerVisible = ref(false)
const browsePath = ref('')
const browseItems = ref<{name: string; path: string; is_dir: boolean}[]>([])
const browseParent = ref('')
const browseLoading = ref(false)
const folderPickerTarget = ref<'heap_snapshot' | 'native_oom' | 'js_crash' | 'cppcrash' | 'appfreeze' | 'source_code' | 'sourcemap'>('heap_snapshot')
const deviceList = ref<DeviceInfo[]>([])
const deviceLoading = ref(false)
// Whether the HarmonyOS Emulator CLI is available (for surfacing setup hints).
const emulatorAvailable = ref(false)
const emulatorDetail = ref('')
const generatingFeatureTree = ref(false)
const homeGraphLoading = ref(false)
const homeGraphInstalling = ref(false)
const homeGraphInstalled = ref(false)
const homeGraphVersion = ref<string | null>(null)
const homeGraphError = ref('')
const generatedTaskId = ref<string | null>(null)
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
  'dfx': t('groupLabels.dfx'),
  'custom': t('groupLabels.custom'),
}))

const agentLabels = computed<Record<string, string>>(() => ({
  'opencode': t('agentLabels.opencode'),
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
  single_test_case: '',
  batch_test_cases: '',
  device_sn: '',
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
})

const benchmarkWorkspaceRoot = ref('Platform/backend/data/kmp-benchmark-runs')
const benchmarkCases = [
  { id: 'headline-duel-full-small-app', name: 'Headline Duel · full small app' },
  { id: 'sdk-newpipe-extractor-core', name: 'NewPipeExtractor · SDK core' },
  { id: 'newpipe-live-list-live-detail', name: 'NewPipe · Live → live detail' },
  { id: 'jetcaster-home-detail', name: 'Jetcaster · home/detail' },
  { id: 'jetcaster-player-flow', name: 'Jetcaster · player flow' },
  { id: 'nia-topic-bookmark-slice', name: 'NowInAndroid · topic/bookmark' },
  { id: 'mifos-mobile-accounts-list-detail-nav', name: 'Mifos Mobile · XML accounts → CMP/KMP' },
  { id: 'goodweather-home-weather', name: 'GoodWeather · 首页' },
  { id: 'funnytranslation-basic-translate-settings', name: 'FunnyTranslation · translate/settings' },
]

const isBenchmarkScenario = computed(() => selectedScenario.value?.id === 'full-migration-android-to-kmp-benchmark')
const isUiVisualAlignScenario = computed(() => selectedScenario.value?.id === 'kmp-ui-visual-align-debug')
const isTestExecutionScenario = computed(() => selectedScenario.value?.id === 'e2e-test-execution')
const isUiFidelityScenario = computed(() => selectedScenario.value?.id === 'eval-ui-fidelity')
const isD2cFigmaToArkuiScenario = computed(() => selectedScenario.value?.id === 'd2c-figma-to-arkui')
const isArktsOomScenario = computed(() => selectedScenario.value?.id === 'dfx-arkts-oom')
const isArktsOomSourceScenario = computed(() => selectedScenario.value?.id === 'dfx-arkts-oom-source')
const isArktsOomLikeScenario = computed(() => isArktsOomScenario.value || isArktsOomSourceScenario.value)
const isNativeOomScenario = computed(() => selectedScenario.value?.id === 'dfx-native-oom')
const isJsCrashScenario = computed(() => selectedScenario.value?.id === 'dfx-jscrash')
const isCppCrashScenario = computed(() => selectedScenario.value?.id === 'dfx-cppcrash')
const isAppFreezeScenario = computed(() => selectedScenario.value?.id === 'dfx-appfreeze')

// Figma input mode: 'url' (figma url + token) or 'manual' (screenshot + layout tree)
const figmaInputMode = ref<'url' | 'manual'>('url')
// Whether the Figma token is already configured in the environment config page.
const figmaTokenConfiguredInEnv = ref(false)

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
const usesHomeGraphScenario = computed(() => [
  'full-migration-android-to-kmp',
  'full-migration-android-to-kmp-validate-loop',
  'full-migration-android-to-kmp-benchmark',
  'incremental-android-to-kmp',
  'android-to-kmp-e2e',
  'full-migration-android-to-arkts',
  'full-migration-android-to-arkts-benchmark',
  'incremental-android-to-arkts',
].includes(selectedScenario.value?.id))

async function checkHomeGraph() {
  if (!usesHomeGraphScenario.value) return
  homeGraphLoading.value = true
  homeGraphError.value = ''
  try {
    const res = await getHomeGraphStatus()
    homeGraphInstalled.value = res.data.installed && (res.data.compatible ?? true)
    homeGraphVersion.value = res.data.version
    homeGraphError.value = res.data.detail || ''
  } catch (e: any) {
    homeGraphInstalled.value = false
    const detail = e.response?.data?.detail
    homeGraphError.value = detail && detail !== 'Not Found' ? detail : ''
  } finally {
    homeGraphLoading.value = false
  }
}

async function installHomeGraphTool() {
  homeGraphInstalling.value = true
  homeGraphError.value = ''
  try {
    await installHomeGraph()
    await checkHomeGraph()
    ElMessage.success('HomeGraph 安装成功')
  } catch (e: any) {
    homeGraphError.value = e.response?.data?.detail || 'HomeGraph 安装失败'
    ElMessage.error(homeGraphError.value)
  } finally {
    homeGraphInstalling.value = false
  }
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
    const res = await axios.get('/api/projects')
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

const allNodesSelected = computed(() => {
  if (!selectedScenario.value) return false
  return selectedScenario.value.pipeline.nodes.every((n: any) => selectedNodeIds.value.has(n.id))
})

const showFeatureTreePicker = computed(() => {
  return ['incremental-android-to-kmp', 'incremental-android-to-arkts'].includes(selectedScenario.value?.id)
    && selectedNodeIds.value.has('scope-bind')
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

function buildPreviewRequest() {
  if (!selectedScenario.value) return null
  const benchmarkBase = isBenchmarkScenario.value ? benchmarkPendingBase() : ''
  // D2C Figma-to-ArkUI 场景：没有 Android/Target 路径，用 workspace_path 占位
  const d2cWorkspace = isD2cFigmaToArkuiScenario.value
    ? (form.value.workspace_path?.trim() || '')
    : ''
  // ArkTS OOM 场景：用 heap_snapshot_path 作为 android_project_path（source data），
  // 从快照路径派生工作目录作为 target_project_path
  const arktsOomSnapshotPath = isArktsOomLikeScenario.value
    ? (form.value.heap_snapshot_path?.trim() || '')
    : ''
  const arktsOomTargetPath = isArktsOomLikeScenario.value
    ? deriveSnapshotWorkDir(form.value.heap_snapshot_path?.trim() || '')
    : ''
  // Native OOM 场景：用 native_oom_data_path 作为 android_project_path（source data），
  // 从数据路径派生工作目录作为 target_project_path
  const nativeOomDataPath = isNativeOomScenario.value
    ? (form.value.native_oom_data_path?.trim() || '')
    : ''
  const nativeOomTargetPath = isNativeOomScenario.value
    ? deriveSnapshotWorkDir(form.value.native_oom_data_path?.trim() || '')
    : ''
  // JS Crash 场景：用 js_crash_log_path 作为 android_project_path（source data），
  // 从日志路径派生工作目录作为 target_project_path
  const jsCrashLogPath = isJsCrashScenario.value
    ? (form.value.js_crash_log_path?.trim() || '')
    : ''
  const jsCrashTargetPath = isJsCrashScenario.value
    ? deriveSnapshotWorkDir(form.value.js_crash_log_path?.trim() || '')
    : ''
  // CPP Crash 场景
  const cppCrashLogPath = isCppCrashScenario.value
    ? (form.value.cppcrash_log_path?.trim() || '')
    : ''
  const cppCrashTargetPath = isCppCrashScenario.value
    ? deriveSnapshotWorkDir(form.value.cppcrash_log_path?.trim() || '')
    : ''
  // AppFreeze 场景
  const appFreezeLogPath = isAppFreezeScenario.value
    ? (form.value.appfreeze_log_path?.trim() || '')
    : ''
  const appFreezeTargetPath = isAppFreezeScenario.value
    ? deriveSnapshotWorkDir(form.value.appfreeze_log_path?.trim() || '')
    : ''
  return {
    android_project_path: isBenchmarkScenario.value
      ? `${benchmarkBase}/source`
      : (isD2cFigmaToArkuiScenario.value ? d2cWorkspace : (isArktsOomLikeScenario.value ? arktsOomSnapshotPath : (isNativeOomScenario.value ? nativeOomDataPath : (isJsCrashScenario.value ? jsCrashLogPath : (isCppCrashScenario.value ? cppCrashLogPath : (isAppFreezeScenario.value ? appFreezeLogPath : form.value.android_project_path)))))),
    target_project_path: isBenchmarkScenario.value
      ? `${benchmarkBase}/target`
      : (isD2cFigmaToArkuiScenario.value ? d2cWorkspace : (isArktsOomLikeScenario.value ? arktsOomTargetPath : (isNativeOomScenario.value ? nativeOomTargetPath : (isJsCrashScenario.value ? jsCrashTargetPath : (isCppCrashScenario.value ? cppCrashTargetPath : (isAppFreezeScenario.value ? appFreezeTargetPath : form.value.target_project_path)))))),
    assets_output_path: isD2cFigmaToArkuiScenario.value
      ? (d2cWorkspace || undefined)
      : (isArktsOomLikeScenario.value || isNativeOomScenario.value || isJsCrashScenario.value || isCppCrashScenario.value || isAppFreezeScenario.value ? undefined : (form.value.assets_output_path || undefined)),
    coding_agent_type: selectedAgent.value,
    nodes: selectedScenario.value.pipeline.nodes,
  }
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
    const androidPath = form.value.android_project_path?.trim()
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
  if (showFeatureTreePicker.value && form.value.android_project_path?.trim()) {
    scheduleFeatureTreeLoad(true, 0)
  }
})

// Watch android_project_path: reload feature tree for incremental migration scenarios.
watch(() => form.value.android_project_path, (newPath) => {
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
  const androidPath = form.value.android_project_path?.trim()
  const project = sourceProjects.value.find(item => item.path === androidPath)
  if (!project) {
    ElMessage.warning(t('scenarios.selectSourceProjectFirst'))
    return
  }

  stopFeatureTreePolling()
  generatingFeatureTree.value = true
  featureTreeError.value = ''
  try {
    const response = await axios.post(`/api/projects/${project.id}/generate-tree`)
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
      // txt / csv: use raw text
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

// Unified file picker for eval-ui-fidelity scenario fields
// Uploads the file to the backend and stores the returned absolute path
async function onFidelityFileChange(event: Event, target: 'figma_screenshot' | 'harmony_screenshot' | 'figma_layout_tree' | 'harmony_inspector_tree') {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  // If Electron file.path is available, use it directly (no upload needed)
  if ((file as any).path) {
    form.value[target] = (file as any).path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
    return
  }

  // Browser mode: upload to backend and get the stored file path
  try {
    const formData = new FormData()
    formData.append('file', file)
    const res = await axios.post('/api/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value[target] = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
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
    const res = await axios.post('/api/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.heap_snapshot_path = res.data.path
    ElMessage.success(t('scenarios.imported', { name: file.name }))
  } catch (e: any) {
    ElMessage.error(t('scenarios.importFailed') || `Upload failed: ${e.response?.data?.detail || e.message}`)
  }
}

async function openFolderPicker(target: 'heap_snapshot' | 'native_oom' | 'js_crash' | 'cppcrash' | 'appfreeze' | 'source_code' | 'sourcemap') {
  folderPickerTarget.value = target
  await browseTo('')
  folderPickerVisible.value = true
}

async function browseTo(path: string) {
  browseLoading.value = true
  try {
    const res = await axios.get('/api/projects/browse', { params: { path } })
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
  } else if (folderPickerTarget.value === 'source_code') {
    form.value.source_code_path = path
  } else if (folderPickerTarget.value === 'sourcemap') {
    form.value.sourcemap_path = path
  } else {
    form.value.js_crash_log_path = path
  }
  ElMessage.success(t('scenarios.imported', { name: path.split('/').pop() || path }))
  folderPickerVisible.value = false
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
    const res = await axios.post('/api/upload/fidelity', formData, {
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
    const res = await axios.post('/api/upload/fidelity', formData, {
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
    const res = await axios.post('/api/upload/fidelity', formData, {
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
    const res = await axios.post('/api/upload/fidelity', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    form.value.appfreeze_log_path = res.data.path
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
    notes: 'Generated by HarmonyAINativeSUITE feature tree picker. Use this as the authoritative incremental KMP migration scope.',
  }
  return [
    '',
    '',
    'FEATURE TREE SELECTION (UI SELECTED SCOPE):',
    '```json',
    JSON.stringify(contract, null, 2),
    '```',
    '',
    'Use selectedSubtrees as the migration intent: include ancestorContext as required page/navigation/container context, and implement/validate every descendant leaf listed in expandedFeatures. Do not migrate unrelated sibling leaves unless they are required shared dependencies.',
  ].join('\n')
}

function buildSubmitPrompt() {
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
  const uiFidelityPrompt = isUiFidelityScenario.value
    ? [
        'UI_FIDELITY_INPUT:',
        `FIGMA_INPUT_MODE: ${figmaInputMode.value}`,
        figmaInputMode.value === 'url'
          ? [
              `FIGMA_URL: ${form.value.figma_url}`,
              form.value.figma_token ? `FIGMA_TOKEN: ${form.value.figma_token}` : '',
            ].filter(Boolean).join('\n')
          : [
              `FIGMA_SCREENSHOT: ${form.value.figma_screenshot}`,
              form.value.figma_layout_tree ? `FIGMA_LAYOUT_TREE: ${form.value.figma_layout_tree}` : '',
            ].filter(Boolean).join('\n'),
        `HARMONY_SCREENSHOT: ${form.value.harmony_screenshot}`,
        form.value.harmony_inspector_tree ? `HARMONY_INSPECTOR_TREE: ${form.value.harmony_inspector_tree}` : '',
        form.value.workspace_path ? `WORKSPACE_PATH: ${form.value.workspace_path}` : '',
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
  const devicePrompt = isTestExecutionScenario.value && form.value.device_sn
    ? `device_sn: ${form.value.device_sn}\n`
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
  return `${benchmarkPrompt}${visualAlignPrompt}${uiFidelityPrompt}${d2cFigmaToArkuiPrompt}${arktsOomPrompt}${nativeOomPrompt}${jsCrashPrompt}${cppCrashPrompt}${appFreezePrompt}${testExecPrompt}${devicePrompt}${testCasePromptWithNewline}${e2ePrompt.value || ''}${buildFeatureSelectionPrompt()}`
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
      report_language: locale.value === 'en' ? 'en' : 'zh',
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

watch(showFeatureTreePicker, (visible) => {
  if (visible) loadFeatureTree()
})

// Auto-sync figma-baseline node selection when figmaInputMode changes (eval-ui-fidelity scenario)
watch(figmaInputMode, (mode) => {
  if (!isUiFidelityScenario.value || !selectedScenario.value) return
  const table = nodeTableRef.value
  if (!table) return
  const node = selectedScenario.value.pipeline.nodes.find((n: any) => n.id === 'figma-baseline')
  if (!node) return
  if (mode === 'url') {
    // Auto-select figma-baseline (needed to fetch via API)
    if (!selectedNodeIds.value.has('figma-baseline')) {
      table.toggleRowSelection(node, true)
    }
  } else {
    // Auto-deselect figma-baseline (manual mode — no API fetch needed)
    if (selectedNodeIds.value.has('figma-baseline')) {
      table.toggleRowSelection(node, false)
    }
  }
})

watch(showDialog, (v) => {
  if (v) { e2ePromptEdited.value = false; schedulePromptPreview() }
  else { promptPreviewItems.value = []; e2ePrompt.value = ''; e2ePromptEdited.value = false }
})

onUnmounted(() => {
  stopFeatureTreeLoadingTimer()
  stopFeatureTreePolling()
  featureTreeLoadSeq++
})

onMounted(async () => {
  try {
    const [scenarioRes, configRes] = await Promise.all([
      getScenarioGroups(),
      getEnvironmentConfig().catch(() => null),
      loadProjectList(),
    ])
    groups.value = scenarioRes.data
    const configuredRoot = configRes?.data?.platform?.kmp_benchmark?.workspace_root
    if (configuredRoot) benchmarkWorkspaceRoot.value = configuredRoot
    const figmaTokenConfigured = configRes?.data?.platform?.figma?.token_configured
    figmaTokenConfiguredInEnv.value = !!figmaTokenConfigured
    const selectId = route.query.select as string
    if (selectId) {
      for (const g of groups.value) {
        const s = g.scenarios.find(sc => sc.id === selectId)
        if (s) { selectScenario(s); break }
      }
    }
    loadDevices()
  } catch (e) { console.error(e) }
  finally { loading.value = false }
})

// Disabled scenario ids — these cards are not clickable
const disabledScenarioIds = new Set([
  'kmp-ui-visual-align-debug',
  'eval-functional-completeness',
  'eval-quality',
  'incremental-feature-kmp',
  'incremental-feature-arkts',
  'd2c-figma-to-composeui',
  'android-to-kmp-e2e',
  'mixed',
])

function isScenarioDisabled(s: any): boolean {
  return disabledScenarioIds.has(s.id)
}

function selectScenario(s: any) {
  if (isScenarioDisabled(s)) return
  selectedScenario.value = s
  if (s.pipeline.custom) { router.push({ name: 'orchestrate' }); return }
  if (s.id === 'e2e-test-design') {
    showTestDesignDialog.value = true
    return
  }
  // Stop any in-progress feature tree loading when switching scenarios
  stopFeatureTreeLoadingTimer()
  featureTreeLoadSeq++
  initSelectedNodes(s)
  selectedFeatureKeys.value = []
  resetFeatureTreeState()
  featureTreeLoading.value = false
  if (['incremental-android-to-kmp', 'incremental-android-to-arkts'].includes(s.id)) scheduleFeatureTreeLoad(false, 0)
  showDialog.value = true
  if (usesHomeGraphScenario.value) checkHomeGraph()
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
    emulatorAvailable.value = !!res.data.emulator_available
    emulatorDetail.value = res.data.emulator_detail || ''
    // Surface emulator CLI failures so the user knows why the list may be empty.
    const emuDetail = res.data.emulator_detail
    if (emuDetail && !res.data.emulator_available && !res.data.hdc_available) {
      ElMessage.warning(emuDetail)
    }
  } catch { deviceList.value = [] }
  finally { deviceLoading.value = false }
}

// Device list partitioned by source for grouped dropdown display.
const realDeviceList = computed(() => deviceList.value.filter((d) => !d.is_emulator))
const emulatorList = computed(() => deviceList.value.filter((d) => d.is_emulator))

async function onDeviceDropdownVisible(visible: boolean) {
  if (visible) {
    await loadDevices()
  }
}

async function submitTask() {
  if (!selectedScenario.value) return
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
  if (!isTestExecutionScenario.value && !isUiFidelityScenario.value && !isD2cFigmaToArkuiScenario.value && !isArktsOomLikeScenario.value && !isNativeOomScenario.value && !isJsCrashScenario.value && !isCppCrashScenario.value && !isAppFreezeScenario.value && (!form.value.android_project_path || !form.value.target_project_path)) {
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
  if (isUiFidelityScenario.value) {
    if (figmaInputMode.value === 'url' && !form.value.figma_url) {
      ElMessage.warning(t('scenarios.figmaUrlRequired')); return
    }
    if (figmaInputMode.value === 'manual' && !form.value.figma_screenshot) {
      ElMessage.warning(t('scenarios.figmaScreenshotRequired')); return
    }
    if (!form.value.harmony_screenshot) {
      ElMessage.warning(t('scenarios.harmonyScreenshotRequired')); return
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
    const allIds = selectedScenario.value.pipeline.nodes.map((n: any) => n.id)
    const isAllSelected = allIds.every((id: string) => selectedNodeIds.value.has(id))
    const selected_nodes = isAllSelected ? undefined : Array.from(selectedNodeIds.value)
    const res = await createTask({
      scenario_id: selectedScenario.value.id,
      android_project_path: form.value.android_project_path,
      target_project_path: form.value.target_project_path,
      assets_output_path: form.value.assets_output_path || undefined,
      report_output_path: form.value.report_output_path || undefined,
      single_test_case: form.value.single_test_case || undefined,
      batch_test_cases: form.value.batch_test_cases || undefined,
      device_sn: form.value.device_sn || undefined,
      max_rounds_review: form.value.max_rounds_review,
      max_rounds_test: form.value.max_rounds_test,
      skip_test: form.value.skip_test,
      coding_agent_type: selectedAgent.value,
      custom_prompt: buildSubmitPrompt() || undefined,
      selected_nodes,
      report_language: locale.value === 'en' ? 'en' : 'zh',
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
                      :style="{ background: node.is_loop ? '#9C27B0' : s.color + '60' }"
                      :title="nodeName(node) + (node.is_loop ? ' (loop)' : '')" />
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

    <el-drawer v-model="showDialog" :title="t('scenarios.configure', { name: scenarioName(selectedScenario) })" direction="rtl" :size="drawerFullscreen ? '100%' : '800px'" :close-on-click-modal="true" class="scenario-config-drawer">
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
      <el-form label-width="220px">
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

          <!-- 模式1: Figma URL + Token -->
          <template v-if="figmaInputMode === 'url'">
            <el-form-item :label="t('scenarios.figmaUrl')" required>
              <el-input v-model="form.figma_url" :placeholder="t('scenarios.figmaUrlPlaceholder')" />
            </el-form-item>
            <el-form-item :label="t('scenarios.figmaToken')">
              <el-input
                v-model="form.figma_token"
                :placeholder="figmaTokenConfiguredInEnv ? t('scenarios.figmaTokenPlaceholderConfigured') : t('scenarios.figmaTokenPlaceholder')"
                show-password
              />
              <p v-if="figmaTokenConfiguredInEnv" class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.figmaTokenHintConfigured') }}</p>
            </el-form-item>
          </template>

          <!-- 模式2: Figma 截图 + 布局树 -->
          <template v-else>
            <el-form-item :label="t('scenarios.figmaScreenshot')" required>
              <div class="w-full flex gap-2 items-center">
                <el-input v-model="form.figma_screenshot" class="flex-1" :placeholder="t('scenarios.figmaScreenshotPlaceholder')" />
                <el-button size="small" @click="figmaScreenshotFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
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
                <el-button size="small" @click="figmaLayoutTreeFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
              </div>
            </el-form-item>
          </template>

          <!-- 鸿蒙渲染图 -->
          <el-form-item :label="t('scenarios.harmonyScreenshot')" required>
            <div class="w-full flex gap-2 items-center">
              <el-input v-model="form.harmony_screenshot" class="flex-1" :placeholder="t('scenarios.harmonyScreenshotPlaceholder')" />
              <el-button size="small" @click="harmonyScreenshotFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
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
              <el-button size="small" @click="harmonyInspectorTreeFileInput?.click()">{{ t('scenarios.selectFile') }}</el-button>
            </div>
          </el-form-item>

          <!-- 空间站路径（可选） -->
          <el-form-item :label="t('scenarios.workspacePath')">
            <el-input v-model="form.workspace_path" :placeholder="t('scenarios.workspacePathPlaceholder')" />
          </el-form-item>

          <!-- Hidden file inputs for eval-ui-fidelity -->
          <input ref="figmaScreenshotFileInput" type="file" accept=".png,.jpg,.jpeg,.webp" class="hidden" @change="(e: Event) => onFidelityFileChange(e, 'figma_screenshot')" />
          <input ref="figmaLayoutTreeFileInput" type="file" accept=".json,.txt" class="hidden" @change="(e: Event) => onFidelityFileChange(e, 'figma_layout_tree')" />
          <input ref="harmonyScreenshotFileInput" type="file" accept=".png,.jpg,.jpeg,.webp" class="hidden" @change="(e: Event) => onFidelityFileChange(e, 'harmony_screenshot')" />
          <input ref="harmonyInspectorTreeFileInput" type="file" accept=".json,.txt" class="hidden" @change="(e: Event) => onFidelityFileChange(e, 'harmony_inspector_tree')" />
        </template>
        <template v-else-if="isD2cFigmaToArkuiScenario">
          <!-- Figma URL -->
          <el-form-item :label="t('scenarios.figmaUrl')" required>
            <el-input v-model="form.figma_url" :placeholder="t('scenarios.figmaUrlPlaceholder')" />
          </el-form-item>
          <!-- Figma Token（可在配置页面配置） -->
          <el-form-item :label="t('scenarios.figmaToken')">
            <el-input
              v-model="form.figma_token"
              :placeholder="figmaTokenConfiguredInEnv ? t('scenarios.figmaTokenPlaceholderConfigured') : t('scenarios.figmaTokenPlaceholder')"
              show-password
            />
            <p v-if="figmaTokenConfiguredInEnv" class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.figmaTokenHintConfigured') }}</p>
          </el-form-item>
          <!-- 空间站路径（可选，后续 agent 在该目录下工作） -->
          <el-form-item :label="t('scenarios.workspacePath')">
            <el-input v-model="form.workspace_path" :placeholder="t('scenarios.workspacePathPlaceholder')" />
          </el-form-item>
          <!-- 手机设备：真机 + 鸿蒙模拟器（含未启动的） -->
          <el-form-item :label="t('scenarios.deviceSelect')">
            <div class="flex gap-2 w-full">
              <el-select
                v-model="form.device_sn"
                :placeholder="t('scenarios.deviceSelectPlaceholder')"
                filterable
                :loading="deviceLoading"
                class="flex-1"
                @visible-change="onDeviceDropdownVisible"
              >
                <el-option-group v-if="realDeviceList.length" :label="t('scenarios.deviceGroupReal')">
                  <el-option
                    v-for="d in realDeviceList"
                    :key="d.device_sn"
                    :label="`${d.model || d.device_sn} (${d.device_sn})`"
                    :value="d.device_sn"
                  />
                </el-option-group>
                <el-option-group v-if="emulatorList.length" :label="t('scenarios.deviceGroupEmulator')">
                  <el-option
                    v-for="d in emulatorList"
                    :key="d.device_sn"
                    :label="`${d.model || d.device_sn}${d.status === 'online' ? '' : ' (' + t('scenarios.emulatorOffline') + ')'}`"
                    :value="d.device_sn"
                  />
                </el-option-group>
              </el-select>
              <el-button :icon="Refresh" :loading="deviceLoading" @click="loadDevices" />
            </div>
            <p v-if="!realDeviceList.length && !emulatorList.length && emulatorDetail" class="text-[12px] text-[var(--text-muted)] mt-1">{{ emulatorDetail }}</p>
            <p v-else-if="emulatorList.length" class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('scenarios.emulatorHint') }}</p>
          </el-form-item>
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
        <template v-else>
          <el-form-item v-if="!isTestExecutionScenario" :label="t('scenarios.androidPath')" required>
            <el-select
              v-if="useProjectDropdown"
              v-model="form.android_project_path"
              :placeholder="t('scenarios.androidPathPlaceholder')"
              filterable
              allow-create
              default-first-option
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
          <el-form-item v-if="!isTestExecutionScenario" :label="isUiVisualAlignScenario ? t('scenarios.kmpProjectPath') : t('scenarios.targetPath')" required>
            <el-select
              v-if="useProjectDropdown"
              v-model="form.target_project_path"
              :placeholder="t('scenarios.targetPathPlaceholder')"
              filterable
              allow-create
              default-first-option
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
                accept=".txt,.json,.csv"
                class="hidden"
                @change="onBatchTestCaseFileChange"
              />
            </div>
          </el-form-item>
          <el-form-item v-if="isTestExecutionScenario" :label="t('scenarios.deviceSelect')">
            <div class="flex gap-2 w-full">
              <el-select
                v-model="form.device_sn"
                :placeholder="t('scenarios.deviceSelectPlaceholderRealOnly')"
                filterable
                :loading="deviceLoading"
                class="flex-1"
                @visible-change="onDeviceDropdownVisible"
              >
                <el-option
                  v-for="d in realDeviceList"
                  :key="d.device_sn"
                  :label="`${d.model || d.device_sn} (${d.device_sn})`"
                  :value="d.device_sn"
                />
              </el-select>
              <el-button :icon="Refresh" :loading="deviceLoading" @click="loadDevices" />
            </div>
          </el-form-item>
        </template>
        <el-form-item :label="t('scenarios.agentType')">
          <div class="flex gap-2">
            <div v-for="agent in (selectedScenario?.supported_agents || ['opencode'])" :key="agent"
              :class="['flex items-center gap-1.5 px-2.5 py-1 rounded-md border cursor-pointer transition-all', selectedAgent === agent ? 'border-[var(--accent-blue)] bg-[var(--bg-active)]' : 'border-[var(--border-card)] hover:border-[#c9cdd4]']"
              @click="selectedAgent = agent as CodingAgentType">
              <span class="text-[12px] font-medium">{{ agentLabels[agent] || agent }}</span>
              <span v-if="agentStatuses.find(s => s.agent_type === agent)?.ready" class="text-[9px] text-[var(--accent-green)]">●</span>
            </div>
          </div>
        </el-form-item>
        <el-form-item v-if="usesHomeGraphScenario" label="工程分析工具">
          <div class="w-full min-h-12 rounded-md border border-[var(--border-card)] bg-white px-3 py-2 flex items-center gap-3">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 leading-none">
                <span class="w-2 h-2 rounded-full shrink-0" :class="homeGraphInstalled ? 'bg-[var(--accent-green)]' : homeGraphLoading ? 'bg-[#94a3b8] animate-pulse' : 'bg-[#f59e0b]'" />
                <span class="text-[12px] font-medium text-[var(--text-primary)]">HomeGraph</span>
                <span class="text-[10px] text-[var(--text-muted)]">
                  {{ homeGraphLoading ? '检查中' : homeGraphInstalled ? (homeGraphVersion || '已安装') : '未安装' }}
                </span>
              </div>
              <div class="text-[10px] text-[var(--text-muted)] mt-1.5 leading-relaxed">
                分析工程结构、调用链和业务关系，提升 KMP / ArkTS 转换准确度
              </div>
              <div v-if="homeGraphError" class="text-[10px] text-red-500 mt-1 truncate" :title="homeGraphError">{{ homeGraphError }}</div>
            </div>
            <el-button v-if="!homeGraphInstalled && !homeGraphLoading" size="small" plain :loading="homeGraphInstalling" @click="installHomeGraphTool">
              安装
            </el-button>
            <el-button v-else-if="homeGraphInstalled" text size="small" :loading="homeGraphLoading" @click="checkHomeGraph">重新检查</el-button>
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
      </el-form>

      <!-- 功能树选择面板（全宽，与执行节点表格同布局） -->
      <Transition name="feature-tree-panel">
      <div v-if="showFeatureTreePicker" class="mt-4">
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
          <el-table-column type="selection" width="40" :selectable="(row: any) => !(isUiFidelityScenario && row.id === 'figma-baseline')" />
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
              <template v-if="row.sub_nodes?.length">
                <div v-for="sn in row.sub_nodes" :key="sn.id" class="text-[10px] text-[var(--text-secondary)] mt-0.5">
                  └ {{ nodeName(sn) }}
                  <el-tag v-if="sn.skill" size="small" type="info" class="text-[9px]">{{ sn.skill }}</el-tag>
                </div>
              </template>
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

      <template #footer>
        <el-button @click="showDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="submitTask">{{ t('scenarios.createStart') }}</el-button>
      </template>
    </el-drawer>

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
      :title="t('scenarios.selectDirectory')"
      width="600px"
      class="!rounded-xl"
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
            @click="browseTo(item.path)"
          >
            <el-icon class="text-blue-400"><FolderOpened /></el-icon>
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
        <el-button type="primary" :disabled="!browsePath" @click="selectAndCloseFolder">{{ t('scenarios.selectDirectory') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.scenario-config-drawer :deep(.el-drawer__body) { padding: 16px 20px; overflow-y: auto; }
.scenario-config-drawer :deep(.el-drawer__footer) { border-top: 1px solid var(--border-subtle); padding: 12px 20px; }
.node-table :deep(.el-table__row) { cursor: pointer; }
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
</style>
const isAndroidToArktsScenario = computed(() => [
  'full-migration-android-to-arkts',
  'full-migration-android-to-arkts-benchmark',
  'incremental-android-to-arkts',
].includes(selectedScenario.value?.id))
