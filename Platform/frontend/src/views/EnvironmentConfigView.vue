<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'
import { ArrowRight, CircleCheckFilled, Refresh, Tools, WarningFilled } from '@element-plus/icons-vue'
import {
  getAgentStatusAll,
  getAndroidStudioMcpStatus,
  getDevices,
  getEnvironmentConfig,
  getHomeGraphStatus,
  getMcpLibrary,
  getSkills,
  installHomeGraph,
  updateEnvironmentConfig,
} from '../api'
import {
  assignEnvironmentConfig,
  autotestModelKeys,
  createEnvironmentConfigForm,
} from '../features/environment/environmentConfigModel'
import { buildEnvironmentReadiness, countOnlineDevices } from '../features/environment/environmentReadiness'
import type { ReadinessCheck, ScenarioReadiness } from '../features/environment/environmentReadiness'
import type { AgentStatus, EnvironmentConfig, McpInstance, ModelRuntimeConfig } from '../types'
import { Document } from '@element-plus/icons-vue'
import CangjieSetupGuideDrawer from '../components/CangjieSetupGuideDrawer.vue'

const { t } = useI18n()
const router = useRouter()
const loading = ref(false)
const saving = ref(false)
const installingHomeGraph = ref(false)
const selectedScenarioId = ref('arkts')
const agents = ref<AgentStatus[]>([])
const skillNames = ref(new Set<string>())
const homegraphReady = ref(false)
const homegraphVersion = ref<string | null>(null)
const mcpInstances = ref<McpInstance[]>([])
const androidStudioMcpRunning = ref(false)
const hdcAvailable = ref(false)
const connectedDevices = ref(0)
const advancedSections = ref<string[]>([])
const visionSection = ref<HTMLElement | null>(null)
const autotestSection = ref<HTMLElement | null>(null)
const figmaSection = ref<HTMLElement | null>(null)
const toolsSection = ref<HTMLElement | null>(null)
const cangjieGuideVisible = ref(false)

const form = reactive<EnvironmentConfig>(createEnvironmentConfigForm())
const visibleAutotestModelKeys = computed(() => autotestModelKeys(form.autotest.agent_mode))

function assignConfig(data: EnvironmentConfig) {
  assignEnvironmentConfig(form, data)
}

const readiness = computed(() => buildEnvironmentReadiness({
  config: form,
  agents: agents.value,
  skillNames: skillNames.value,
  homegraphReady: homegraphReady.value,
  mcpInstances: mcpInstances.value,
  androidStudioMcpRunning: androidStudioMcpRunning.value,
  hdcAvailable: hdcAvailable.value,
  connectedDevices: connectedDevices.value,
}))

const selectedScenario = computed(() => (
  readiness.value.scenarios.find(item => item.id === selectedScenarioId.value)
  || readiness.value.scenarios[0]
))

const selectedPendingChecks = computed(() => (
  selectedScenario.value?.checks.filter(item => item.state !== 'ready') || []
))

const selectedReadyCount = computed(() => (
  selectedScenario.value?.checks.filter(item => item.state === 'ready').length || 0
))

const selectedReadyChecks = computed(() => (
  selectedScenario.value?.checks.filter(item => item.state === 'ready') || []
))

async function loadConfig() {
  loading.value = true
  try {
    const [configResult, agentResult, skillResult, homegraphResult, mcpResult, androidStudioResult, deviceResult] = await Promise.allSettled([
      getEnvironmentConfig(),
      getAgentStatusAll(),
      getSkills(),
      getHomeGraphStatus(),
      getMcpLibrary(),
      getAndroidStudioMcpStatus(),
      getDevices(),
    ])
    if (configResult.status !== 'fulfilled') throw configResult.reason
    assignConfig(configResult.value.data)
    agents.value = agentResult.status === 'fulfilled' ? agentResult.value.data : []
    if (skillResult.status === 'fulfilled') {
      const names = new Set<string>()
      for (const category of Object.values(skillResult.value.data.categories || {})) {
        for (const skill of (category as any).skills || []) names.add(String(skill.name))
      }
      skillNames.value = names
    } else {
      skillNames.value = new Set()
    }
    if (homegraphResult.status === 'fulfilled') {
      homegraphReady.value = Boolean(homegraphResult.value.data.installed && homegraphResult.value.data.compatible !== false)
      homegraphVersion.value = homegraphResult.value.data.version
    }
    mcpInstances.value = mcpResult.status === 'fulfilled' ? mcpResult.value.data.instances : []
    androidStudioMcpRunning.value = androidStudioResult.status === 'fulfilled' && androidStudioResult.value.data.running
    if (deviceResult.status === 'fulfilled') {
      hdcAvailable.value = deviceResult.value.data.hdc_available
      connectedDevices.value = countOnlineDevices(deviceResult.value.data.devices)
    }
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || t('envConfig.loadFailed'))
  } finally {
    loading.value = false
  }
}

async function installHomeGraphTool() {
  installingHomeGraph.value = true
  try {
    await installHomeGraph()
    ElMessage.success('HomeGraph 安装完成，正在重新检测')
    await loadConfig()
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || 'HomeGraph 安装失败')
  } finally {
    installingHomeGraph.value = false
  }
}

function statusLabel(state: ScenarioReadiness['primaryState'], missing: number, mode: 'primary' | 'complete') {
  if (state === 'ready') return mode === 'primary' ? '基础项就绪' : '完整项就绪'
  return missing > 0 ? `缺少 ${missing} 项` : '需检查'
}

function checkStatusLabel(check: ReadinessCheck) {
  if (check.state === 'ready') return '已就绪'
  if (check.action === 'devices') return '未连接'
  if (check.state === 'warning') return '建议配置'
  return '需配置'
}

async function scrollTo(section: HTMLElement | null) {
  advancedSections.value = ['advanced']
  await nextTick()
  await new Promise(resolve => window.setTimeout(resolve, 180))
  section?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

async function runCheckAction(check: ReadinessCheck) {
  if (check.action === 'homegraph') {
    installHomeGraphTool()
    return
  }
  if (check.action === 'mcp') {
    router.push({ name: 'mcp-library' })
    return
  }
  if (check.action === 'agent') {
    router.push({ name: 'scenarios' })
    return
  }
  if (check.action === 'devices') {
    await loadConfig()
    return
  }
  if (check.action === 'vision') scrollTo(visionSection.value)
  if (check.action === 'autotest') scrollTo(autotestSection.value)
  if (check.action === 'figma') scrollTo(figmaSection.value)
  if (check.action === 'tools') scrollTo(toolsSection.value)
}

function actionLabel(check: ReadinessCheck) {
  if (check.action === 'homegraph') return '安装'
  if (check.action === 'mcp') return '前往 MCP 库'
  if (check.action === 'agent') return '查看 Agent'
  if (check.action === 'devices') return '重新检测'
  return '去配置'
}

async function saveConfig() {
  saving.value = true
  try {
    const res = await updateEnvironmentConfig(JSON.parse(JSON.stringify(form)))
    assignConfig(res.data)
    ElMessage.success(t('envConfig.saveSuccess'))
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || t('envConfig.saveFailed'))
  } finally {
    saving.value = false
  }
}

function apiKeyPlaceholder(model: ModelRuntimeConfig) {
  return model.api_key_configured ? t('envConfig.apiKeyKeepHint') : t('envConfig.apiKeyNotConfigured')
}

function figmaTokenPlaceholder() {
  return form.platform.figma?.token_configured ? t('envConfig.apiKeyKeepHint') : t('envConfig.apiKeyNotConfigured')
}

function cangjieKeyPlaceholder(configured?: boolean) {
  return configured ? t('envConfig.apiKeyKeepHint') : t('envConfig.apiKeyNotConfigured')
}

function displayConfigPath(value?: string) {
  if (!value) return ''
  const normalized = value.replace(/\\/g, '/')
  const markers = [
    'Platform/backend/config/runtime.yaml',
    'SubAgents/AutoTestAgent-master/AutoTest/config/config.local.yaml',
  ]
  const marker = markers.find(item => normalized.includes(item))
  return marker || value
}

onMounted(loadConfig)
</script>

<template>
  <div class="p-6 max-w-[1180px] mx-auto animate-fade-in">
    <div class="mb-5 flex items-center justify-between">
      <div>
        <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">环境准备</h2>
        <p class="text-[13px] text-[var(--text-secondary)] mt-1">一次检查 Agent、Skills、MCP、开发工具和模型，配置完成后所有场景自动复用</p>
      </div>
      <div class="flex items-center gap-2">
        <el-button @click="loadConfig" :loading="loading">
          <el-icon class="mr-1"><Refresh /></el-icon>重新检测
        </el-button>
        <el-button type="primary" @click="saveConfig" :loading="saving">{{ t('envConfig.save') }}</el-button>
      </div>
    </div>

    <el-skeleton v-if="loading" :rows="10" animated />

    <div v-else class="space-y-4">
      <section class="environment-overview">
        <div class="overview-heading">
          <div>
            <h3>能力就绪状态</h3>
            <p>仅检查本机环境；基础项就绪不代表具体任务输入、目标工程和验收条件全部满足。</p>
          </div>
          <span class="readiness-live"><i></i> 检测完成</span>
        </div>

        <div class="capability-list">
          <div class="capability-header" aria-hidden="true">
            <span></span><span>能力</span><span>基础模式</span><span>完整模式</span><span></span>
          </div>
          <button
            v-for="scenario in readiness.scenarios"
            :key="scenario.id"
            class="capability-row"
            :class="{ active: selectedScenarioId === scenario.id }"
            @click="selectedScenarioId = scenario.id"
          >
            <span class="scenario-icon">{{ scenario.icon }}</span>
            <span class="capability-copy">
              <strong>{{ scenario.name }}</strong>
              <small>{{ scenario.description }}</small>
            </span>
            <span class="mode-status">
              <small>{{ scenario.primaryLabel }}</small>
              <span class="status-pill" :class="scenario.primaryState">{{ statusLabel(scenario.primaryState, scenario.primaryMissing, 'primary') }}</span>
            </span>
            <span class="mode-status complete-mode">
              <small>{{ scenario.completeLabel }}</small>
              <span class="status-pill" :class="scenario.completeState">{{ statusLabel(scenario.completeState, scenario.completeMissing, 'complete') }}</span>
            </span>
            <el-icon class="row-arrow"><ArrowRight /></el-icon>
          </button>
        </div>

        <div v-if="selectedScenario" class="selected-readiness">
          <div class="selected-readiness-title">
            <div>
              <strong>{{ selectedScenario.name }}</strong>
              <span v-if="selectedPendingChecks.length">部分就绪 · 尚需处理 {{ selectedPendingChecks.length }} 项</span>
              <span v-else class="all-ready">全部环境项已就绪</span>
            </div>
            <small><CircleCheckFilled /> 已通过 {{ selectedReadyCount }} 项检查</small>
          </div>

          <div v-if="selectedPendingChecks.length" class="pending-list">
            <div v-for="check in selectedPendingChecks" :key="check.id" class="pending-row">
              <el-icon :class="['check-icon', check.state]"><WarningFilled /></el-icon>
              <div class="min-w-0 flex-1">
                <div class="flex items-center gap-2">
                  <span class="text-[13px] font-medium text-[var(--text-primary)]">{{ check.label }}</span>
                  <span class="check-state" :class="check.state">{{ checkStatusLabel(check) }}</span>
                </div>
                <p class="text-[11px] text-[var(--text-muted)] mt-0.5" :title="check.detail">{{ check.detail }}</p>
              </div>
              <el-button
                v-if="check.action"
                text
                type="primary"
                size="small"
                :loading="check.action === 'homegraph' && installingHomeGraph"
                @click="runCheckAction(check)"
              >{{ actionLabel(check) }}</el-button>
            </div>
          </div>

          <div v-else class="ready-message">
            <CircleCheckFilled /> 当前能力的基础与完整环境均已准备完成。
          </div>

          <div v-if="selectedReadyChecks.length" class="passed-checks">
            <span class="passed-checks-label">已通过</span>
            <span
              v-for="check in selectedReadyChecks"
              :key="check.id"
              class="passed-check-chip"
              :title="check.detail"
            >
              <CircleCheckFilled /> {{ check.label }}
            </span>
          </div>
        </div>
      </section>

      <el-collapse v-model="advancedSections" class="advanced-config-collapse">
        <el-collapse-item name="advanced">
          <template #title>
            <div class="flex items-center gap-2">
              <el-icon><Tools /></el-icon>
              <span class="font-semibold">高级配置</span>
              <span class="text-[11px] text-[var(--text-muted)] font-normal">工具路径、模型参数和其他场景配置</span>
            </div>
          </template>
          <div class="space-y-4 pt-2">
      <section ref="toolsSection" class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm scroll-mt-4">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)]">
          <h3 class="text-[15px] font-semibold">{{ t('envConfig.platformTools') }}</h3>
          <p v-if="form.paths?.runtime" class="text-[11px] text-[var(--text-muted)] mt-1 font-mono">{{ displayConfigPath(form.paths.runtime) }}</p>
        </div>
        <div class="p-5 grid grid-cols-1 gap-4">
          <el-form label-position="top">
            <el-form-item :label="t('envConfig.hdcPath')">
              <el-input v-model="form.platform.tools.hdc_path" :placeholder="t('envConfig.hdcPathPlaceholder')" />
            </el-form-item>
            <el-form-item :label="t('envConfig.devecoPath')">
              <el-input v-model="form.platform.tools.deveco_path" :placeholder="t('envConfig.devecoPathPlaceholder')" />
              <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.devecoPathHelp') }}</p>
            </el-form-item>
            <el-form-item :label="t('envConfig.hypiumTimeout')">
              <el-input-number v-model="form.platform.autotest.hypium_mcp_startup_timeout_seconds" :min="5" :max="180" :step="5" />
            </el-form-item>
          </el-form>
        </div>
      </section>

      <section ref="visionSection" class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm scroll-mt-4">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div>
            <h3 class="text-[15px] font-semibold">{{ t('envConfig.uiVisualModel') }}</h3>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.uiVisualModelDesc') }}</p>
          </div>
          <el-switch v-model="form.platform.ui_visual_alignment!.multimodal_model.enabled" :active-text="t('envConfig.enable')" :inactive-text="t('envConfig.disable')" />
        </div>
        <div class="p-5">
          <el-form label-position="top">
            <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
              <el-form-item :label="t('envConfig.modelName')">
                <el-input v-model="form.platform.ui_visual_alignment!.multimodal_model.name" placeholder="qwen-vl-max / gpt-4.1 / glm-4v-plus" />
              </el-form-item>
              <el-form-item label="Provider">
                <el-input v-model="form.platform.ui_visual_alignment!.multimodal_model.provider" placeholder="openai" />
              </el-form-item>
              <el-form-item label="Base URL">
                <el-input v-model="form.platform.ui_visual_alignment!.multimodal_model.base_url" />
              </el-form-item>
              <el-form-item label="API Key">
                <el-input
                  v-model="form.platform.ui_visual_alignment!.multimodal_model.api_key"
                  type="password"
                  show-password
                  :placeholder="apiKeyPlaceholder(form.platform.ui_visual_alignment!.multimodal_model)"
                />
              </el-form-item>
              <el-form-item label="Temperature">
                <el-input-number v-model="form.platform.ui_visual_alignment!.multimodal_model.temperature" :min="0" :max="2" :step="0.1" />
              </el-form-item>
              <el-form-item label="Max Tokens">
                <el-input-number v-model="form.platform.ui_visual_alignment!.multimodal_model.max_tokens" :min="512" :max="32768" :step="512" />
              </el-form-item>
            </div>
          </el-form>
        </div>
      </section>

      <section ref="figmaSection" class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm scroll-mt-4">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)]">
          <h3 class="text-[15px] font-semibold">{{ t('envConfig.figmaTokenTitle') }}</h3>
          <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.figmaTokenDesc') }}</p>
        </div>
        <div class="p-5">
          <el-form label-position="top">
            <el-form-item :label="t('envConfig.figmaToken')">
              <el-input
                v-model="form.platform.figma!.token"
                type="password"
                show-password
                :placeholder="figmaTokenPlaceholder()"
              />
              <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.figmaTokenHelp') }}</p>
            </el-form-item>
          </el-form>
        </div>
      </section>

      <section v-if="form.platform.cangjie" class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div>
            <h3 class="text-[15px] font-semibold">{{ t('envConfig.cangjieTitle') }}</h3>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.cangjieDesc') }}</p>
          </div>
          <el-button text size="small" @click="cangjieGuideVisible = true">
            <el-icon class="mr-1"><Document /></el-icon>{{ t('envConfig.cangjieSetupGuide') }}
          </el-button>
        </div>
        <div class="p-5">
          <el-form label-position="top">
            <div class="grid grid-cols-1 xl:grid-cols-2 gap-x-4">
              <el-form-item :label="t('envConfig.cangjieDevecoHome')">
                <el-input v-model="form.platform.cangjie!.deveco_home" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieDevecoCangjiePath')">
                <el-input v-model="form.platform.cangjie!.deveco_cangjie_path" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieStdxPath')">
                <el-input v-model="form.platform.cangjie!.cangjie_stdx_path" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieContext7ApiKey')">
                <el-input
                  v-model="form.platform.cangjie!.context7_api_key"
                  type="password"
                  show-password
                  :placeholder="cangjieKeyPlaceholder(form.platform.cangjie!.context7_api_key_configured)"
                />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieAutotestApiKey')">
                <el-input
                  v-model="form.platform.cangjie!.autotest_api_key"
                  type="password"
                  show-password
                  :placeholder="cangjieKeyPlaceholder(form.platform.cangjie!.autotest_api_key_configured)"
                />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieGlmApiKey')">
                <el-input
                  v-model="form.platform.cangjie!.glm_api_key"
                  type="password"
                  show-password
                  :placeholder="cangjieKeyPlaceholder(form.platform.cangjie!.glm_api_key_configured)"
                />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieGlmBaseUrl')">
                <el-input v-model="form.platform.cangjie!.glm_base_url" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieGlmModelName')">
                <el-input v-model="form.platform.cangjie!.glm_model_name" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieAdbPath')">
                <el-input v-model="form.platform.cangjie!.adb_path" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieGradleJavaHome')">
                <el-input v-model="form.platform.cangjie!.gradle_java_home" />
                <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.cangjieGradleJavaHomeHelp') }}</p>
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieHometransToolPath')">
                <el-input v-model="form.platform.cangjie!.hometrans_tool_path" />
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjiePluginRoot')">
                <el-input v-model="form.platform.cangjie!.plugin_root" />
                <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.cangjiePluginRootHelp') }}</p>
              </el-form-item>
              <el-form-item :label="t('envConfig.cangjieDeviceSn')">
                <el-input v-model="form.platform.cangjie!.device_sn" />
              </el-form-item>
            </div>
          </el-form>
        </div>
      </section>

      <section ref="autotestSection" class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm scroll-mt-4">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div>
            <h3 class="text-[15px] font-semibold">{{ t('envConfig.autotestModel') }}</h3>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">{{ t('envConfig.autotestModelDesc') }}</p>
            <p v-if="form.paths?.autotest" class="text-[11px] text-[var(--text-muted)] mt-1 font-mono">{{ displayConfigPath(form.paths.autotest) }}</p>
          </div>
          <el-radio-group v-model="form.autotest.agent_mode" size="small">
            <el-radio-button label="single">Single</el-radio-button>
            <el-radio-button label="layered">Layered</el-radio-button>
          </el-radio-group>
        </div>

        <div class="p-5 grid grid-cols-1 xl:grid-cols-2 gap-4">
          <div v-if="visibleAutotestModelKeys.includes('unified_model') && form.autotest.agent_mode === 'single'" class="model-panel">
            <div class="model-title">{{ t('envConfig.unifiedModel') }}</div>
            <el-form label-position="top">
              <el-form-item :label="t('envConfig.modelName')"><el-input v-model="form.autotest.unified_model.name" placeholder="glm-5.2" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.unified_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.unified_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.unified_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.unified_model.provider" /></el-form-item>
            </el-form>
          </div>

          <div v-if="visibleAutotestModelKeys.includes('unified_model') && form.autotest.agent_mode === 'layered'" class="model-panel">
            <div class="model-title">{{ t('envConfig.resultReviewModel') }}</div>
            <p class="text-[12px] text-[var(--text-muted)] mb-3">{{ t('envConfig.resultReviewModelDesc') }}</p>
            <el-form label-position="top">
              <el-form-item :label="t('envConfig.modelName')"><el-input v-model="form.autotest.unified_model.name" placeholder="glm-5.2" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.unified_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.unified_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.unified_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.unified_model.provider" /></el-form-item>
            </el-form>
          </div>

          <div v-if="visibleAutotestModelKeys.includes('decision_model')" class="model-panel">
            <div class="model-title">{{ t('envConfig.decisionModel') }}</div>
            <el-form label-position="top">
              <el-form-item :label="t('envConfig.modelName')"><el-input v-model="form.autotest.decision_model.name" placeholder="glm-5.2" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.decision_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.decision_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.decision_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.decision_model.provider" /></el-form-item>
            </el-form>
          </div>

          <div v-if="visibleAutotestModelKeys.includes('execute_model')" class="model-panel">
            <div class="model-title">{{ t('envConfig.executeModel') }}</div>
            <el-form label-position="top">
              <el-form-item :label="t('envConfig.modelName')"><el-input v-model="form.autotest.execute_model.name" placeholder="gui-plus-2026-02-26" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.execute_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.execute_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.execute_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.execute_model.provider" /></el-form-item>
              <el-form-item :label="t('envConfig.maxSteps')"><el-input-number v-model="form.autotest.execute_model.max_steps" :min="1" :max="50" /></el-form-item>
            </el-form>
          </div>

          <div class="model-panel">
            <div class="model-title">{{ t('envConfig.verifyModel') }}</div>
            <el-form label-position="top">
              <el-form-item :label="t('envConfig.modelName')"><el-input v-model="form.autotest.verify_model.name" placeholder="qwen3.8-max" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.verify_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.verify_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.verify_model)" /></el-form-item>
              <el-form-item :label="t('envConfig.videoVerification')"><el-switch v-model="form.autotest.verify_model.video_enable" /></el-form-item>
            </el-form>
          </div>
        </div>
      </section>
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
    <CangjieSetupGuideDrawer v-model:visible="cangjieGuideVisible" />
  </div>
</template>

<style scoped>
.environment-overview {
  overflow: hidden;
  border: 1px solid var(--border-card);
  border-radius: 10px;
  background: #fff;
  box-shadow: var(--shadow-sm);
}

.overview-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 18px;
  border-bottom: 1px solid var(--border-subtle);
}

.overview-heading h3 {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}

.overview-heading p {
  margin-top: 3px;
  font-size: 11px;
  color: var(--text-muted);
}

.readiness-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border-radius: 999px;
  background: #ecfdf3;
  color: #16834a;
  font-size: 10px;
  font-weight: 600;
}

.readiness-live i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #22a861;
}

.capability-list { padding: 6px; }

.capability-header {
  display: grid;
  grid-template-columns: 34px minmax(220px, 1fr) minmax(150px, 0.65fr) minmax(170px, 0.75fr) 18px;
  gap: 12px;
  padding: 4px 12px 7px;
  color: var(--text-muted);
  font-size: 9px;
}

.capability-row {
  display: grid;
  grid-template-columns: 34px minmax(220px, 1fr) minmax(150px, 0.65fr) minmax(170px, 0.75fr) 18px;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border-radius: 7px;
  color: var(--text-secondary);
  text-align: left;
  transition: background 0.15s ease;
}

.capability-row + .capability-row { border-top: 1px solid var(--border-subtle); }
.capability-row:hover { background: var(--bg-hover); }
.capability-row.active { background: var(--bg-active); }

.scenario-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: 8px;
  background: #f3f1fc;
  font-size: 15px;
}

.capability-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.capability-copy strong { font-size: 13px; color: var(--text-primary); }
.capability-copy small { margin-top: 2px; overflow: hidden; font-size: 10px; color: var(--text-muted); text-overflow: ellipsis; white-space: nowrap; }

.mode-status { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.mode-status small { font-size: 10px; color: var(--text-secondary); }
.row-arrow { color: var(--text-muted); }

.status-pill,
.check-state {
  flex: 0 0 auto;
  border-radius: 999px;
  font-size: 9px;
  font-weight: 600;
}

.status-pill { padding: 3px 7px; }
.check-state { padding: 2px 6px; }
.status-pill.ready, .check-state.ready { background: #ecfdf3; color: #16834a; }
.status-pill.warning, .check-state.warning { background: #fff7e6; color: #a86600; }
.status-pill.missing, .check-state.missing { background: #fff0f0; color: #c33d3d; }

.selected-readiness {
  margin: 0 12px 12px;
  border: 1px solid #dbe6f8;
  border-radius: 8px;
  background: #f8fbff;
}

.selected-readiness-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 11px 14px;
}

.selected-readiness-title strong { font-size: 12px; color: var(--text-primary); }
.selected-readiness-title span { margin-left: 8px; font-size: 10px; color: #a86600; }
.selected-readiness-title .all-ready { color: #16834a; }
.selected-readiness-title small { display: flex; align-items: center; gap: 5px; font-size: 10px; color: #16834a; white-space: nowrap; }
.selected-readiness-title small :deep(svg) { width: 1em; height: 1em; flex-shrink: 0; }

.pending-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); border-top: 1px solid #e3ebf7; }
.pending-row { display: flex; align-items: center; gap: 9px; min-height: 58px; padding: 10px 14px; }
.pending-row:nth-child(odd) { border-right: 1px solid #e3ebf7; }
.pending-row:nth-child(n + 3) { border-top: 1px solid #e3ebf7; }

.ready-message { display: flex; align-items: center; gap: 7px; padding: 11px 14px; border-top: 1px solid #e3ebf7; font-size: 11px; color: #16834a; }
.ready-message :deep(svg) { width: 1em; height: 1em; }

.passed-checks {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  padding: 10px 14px;
  border-top: 1px solid #e3ebf7;
  background: rgba(255, 255, 255, 0.55);
}

.passed-checks-label {
  margin-right: 2px;
  font-size: 10px;
  font-weight: 600;
  color: var(--text-muted);
}

.passed-check-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border: 1px solid #ccebd9;
  border-radius: 999px;
  background: #f1fbf5;
  color: #16834a;
  font-size: 10px;
  line-height: 1.2;
  height: 20px;
  white-space: nowrap;
}
.passed-check-chip :deep(svg) { width: 1em; height: 1em; flex-shrink: 0; }
.check-icon { font-size: 17px; }
.check-icon.ready { color: #22a861; }
.check-icon.warning { color: #d88a13; }
.check-icon.missing { color: #d95050; }

.advanced-config-collapse {
  --el-collapse-header-height: 54px;
  border: 1px solid var(--border-card);
  border-radius: 10px;
  overflow: hidden;
  background: white;
}

.advanced-config-collapse :deep(.el-collapse-item__header) {
  padding: 0 18px;
  border-bottom: 0;
}

.advanced-config-collapse :deep(.el-collapse-item__wrap) { border-bottom: 0; }
.advanced-config-collapse :deep(.el-collapse-item__content) { padding: 0 14px 14px; }

@media (max-width: 1000px) {
  .capability-row { grid-template-columns: 34px minmax(160px, 1fr) minmax(145px, .8fr) 18px; }
  .capability-header { display: none; }
  .complete-mode { display: none; }
}

@media (max-width: 720px) {
  .capability-row { grid-template-columns: 34px 1fr auto 18px; }
  .capability-copy small { display: none; }
  .mode-status small { display: none; }
  .pending-list { grid-template-columns: 1fr; }
  .pending-row:nth-child(odd) { border-right: 0; }
  .pending-row + .pending-row { border-top: 1px solid #e3ebf7; }
}

.model-panel {
  border: 1px solid var(--border-subtle);
  border-radius: 8px;
  padding: 16px;
  background: #fbfcfe;
}

.model-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
  margin-bottom: 12px;
}
</style>
