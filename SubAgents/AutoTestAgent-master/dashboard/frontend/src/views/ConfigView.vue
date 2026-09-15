<template>
  <div class="config-page">
    <header class="config-header">
      <div class="header-left">
        <h1 class="page-title">系统配置</h1>
        <span class="config-hint">变更保存至 config.local.yaml</span>
      </div>
      <div class="header-actions">
        <UiButton @click="resetForm">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-right:4px"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
          重置
        </UiButton>
        <UiButton type="primary" :loading="saving" @click="saveForm">
          <svg v-if="!saving" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="margin-right:4px"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17,21 17,13 7,13 7,21"/><polyline points="7,3 7,8 15,8"/></svg>
          {{ saving ? '保存中...' : '保存配置' }}
        </UiButton>
      </div>
    </header>

    <div class="config-grid">
      <section class="config-section">
        <div class="section-head">
          <div class="section-icon model-icon">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M12 1v4m0 14v4M4.22 4.22l2.83 2.83m9.9 9.9l2.83 2.83M1 12h4m14 0h4M4.22 19.78l2.83-2.83m9.9-9.9l2.83-2.83"/></svg>
          </div>
          <div>
            <h2 class="section-title">决策模型</h2>
            <p class="section-desc">Planner 使用的模型与推理参数</p>
          </div>
        </div>
        <div class="section-body">
          <div class="ui-form-item">
            <label class="ui-form-label">模型名称</label>
            <UiInput v-model="dm.name" placeholder="qwen3.7-plus" />
          </div>
          <div class="ui-form-item">
            <label class="ui-form-label">API 地址</label>
            <UiInput v-model="dm.base_url" placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1" />
          </div>
          <div class="ui-form-item">
            <label class="ui-form-label">API Key</label>
            <div class="input-with-action">
              <UiInput v-model="dm.api_key" :type="showDecisionKey ? 'text' : 'password'" placeholder="sk-..." />
              <button class="input-action" @click="showDecisionKey = !showDecisionKey" type="button">
                <svg v-if="showDecisionKey" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>
                <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
              </button>
            </div>
          </div>
          <div class="ui-form-item">
            <label class="ui-form-label">API Version</label>
            <UiInput v-model="dm.api_version" placeholder="Azure OpenAI 可选" />
          </div>
          <div class="slider-group">
            <label class="slider-field">
              <div class="slider-head">
                <span class="field-label">Temperature</span>
                <span class="slider-value">{{ (dm.temperature ?? 0).toFixed(1) }}</span>
              </div>
              <input type="range" v-model.number="dm.temperature" min="0" max="2" step="0.1" class="range-slider" />
            </label>
            <label class="slider-field">
              <div class="slider-head">
                <span class="field-label">Top P</span>
                <span class="slider-value">{{ (dm.top_p ?? 0).toFixed(2) }}</span>
              </div>
              <input type="range" v-model.number="dm.top_p" min="0" max="1" step="0.05" class="range-slider" />
            </label>
            <label class="slider-field">
              <div class="slider-head">
                <span class="field-label">Frequency Penalty</span>
                <span class="slider-value">{{ (dm.frequency_penalty ?? 0).toFixed(1) }}</span>
              </div>
              <input type="range" v-model.number="dm.frequency_penalty" min="-2" max="2" step="0.1" class="range-slider" />
            </label>
          </div>
        </div>
      </section>

      <div class="config-right">
        <section class="config-section">
          <div class="section-head">
            <div class="section-icon model-icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a10 10 0 1 0 10 10"/><path d="M12 12l6-6"/><circle cx="12" cy="12" r="2"/></svg>
            </div>
            <div>
              <h2 class="section-title">执行模型</h2>
              <p class="section-desc">设备操作 Agent 使用的模型</p>
            </div>
          </div>
          <div class="section-body">
            <div class="ui-form-item">
              <label class="ui-form-label">模型名称</label>
              <UiInput v-model="em.name" placeholder="qwen3.7-plus" />
            </div>
            <div class="ui-form-item">
              <label class="ui-form-label">API 地址</label>
              <UiInput v-model="em.base_url" placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1" />
            </div>
            <div class="ui-form-item">
              <label class="ui-form-label">API Key</label>
              <div class="input-with-action">
                <UiInput v-model="em.api_key" :type="showExecuteKey ? 'text' : 'password'" placeholder="sk-..." />
                <button class="input-action" @click="showExecuteKey = !showExecuteKey" type="button">
                  <svg v-if="showExecuteKey" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>
                  <svg v-else width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
                </button>
              </div>
            </div>
            <div class="field-row">
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">提供商</label>
                <UiSelect v-model="em.provider" placeholder="选择提供商" :options="providerOptions" />
              </div>
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">API Version</label>
                <UiInput v-model="em.api_version" placeholder="可选" />
              </div>
            </div>
          </div>
        </section>

        <section class="config-section">
          <div class="section-head">
            <div class="section-icon device-icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="5" y="2" width="14" height="20" rx="2" ry="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>
            </div>
            <div>
              <h2 class="section-title">设备</h2>
              <p class="section-desc">HarmonyOS 设备连接</p>
            </div>
          </div>
          <div class="section-body">
            <div class="ui-form-item">
              <label class="ui-form-label">设备序列号</label>
              <UiInput :model-value="dv.device_sn ?? ''" @update:model-value="dv.device_sn = ($event as string) || null" placeholder="留空自动检测" />
            </div>
            <div class="field-row">
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">IP 地址</label>
                <UiInput v-model="dv.ip" placeholder="127.0.0.1" />
              </div>
              <div class="ui-form-item field-short">
                <label class="ui-form-label">端口</label>
                <UiInputNumber v-model="dv.port" :min="1" placeholder="8710" />
              </div>
            </div>
          </div>
        </section>

        <section class="config-section">
          <div class="section-head">
            <div class="section-icon agent-icon">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2m16 0h2"/><circle cx="9" cy="14" r="1"/><circle cx="15" cy="14" r="1"/></svg>
            </div>
            <div>
              <h2 class="section-title">Agent</h2>
              <p class="section-desc">执行策略与行为控制</p>
            </div>
          </div>
          <div class="section-body">
            <div class="field-row">
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">语言</label>
                <UiSelect v-model="ag.lang" :options="langOptions" />
              </div>
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">最大步数</label>
                <UiInputNumber v-model="ag.max_steps" :min="1" placeholder="100" />
              </div>
            </div>
            <div class="field-row">
              <div class="ui-form-item flex-1">
                <label class="ui-form-label">任务超时（秒）</label>
                <UiInputNumber v-model="ag.task_timeout" :min="1" placeholder="1800" />
              </div>
            </div>
            <div class="toggle-row">
              <label class="toggle-field" @click.prevent="ag.verbose = !ag.verbose">
                <span class="toggle-label">详细日志</span>
                <span :class="['toggle', { on: ag.verbose }]">
                  <span class="toggle-thumb"></span>
                </span>
              </label>
            </div>
            <label class="slider-field">
              <div class="slider-head">
                <span class="field-label">截图高度 (px)</span>
                <span class="slider-value">{{ screenshotHeight }}</span>
              </div>
              <input type="range" v-model.number="screenshotHeight" min="100" max="600" step="10" class="range-slider" @change="saveScreenshotHeight" />
            </label>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { getConfig, getLocalConfig, updateLocalConfig } from '@/api'
import type { AppConfig, LocalConfig } from '@/types'
import { UiButton, UiInput, UiInputNumber, UiSelect, Toast } from '@/ui'

const saving = ref(false)
const showDecisionKey = ref(false)
const showExecuteKey = ref(false)
const screenshotHeight = ref(parseInt(localStorage.getItem('screenshotHeight') || '280'))

function saveScreenshotHeight() {
  localStorage.setItem('screenshotHeight', String(screenshotHeight.value))
}

const providerOptions = [
  { label: 'OpenAI', value: 'openai' },
  { label: 'Mai-UI', value: 'mai-ui' },
  { label: 'GLM', value: 'glm' },
  { label: 'Azure OpenAI', value: 'azure' },
]

const langOptions = [
  { label: '中文', value: 'zh' },
  { label: 'English', value: 'en' },
]

const defaultForm: LocalConfig = {
  decision_model: { name: '', base_url: '', api_key: '', api_version: '', temperature: 0.1, top_p: 0.9, frequency_penalty: 0, max_token: 8192 },
  execute_model: { name: '', base_url: '', api_key: '', api_version: '', provider: '' },
  device: { device_sn: '', ip: '127.0.0.1', port: 8710 },
  agent: { max_steps: 100, lang: 'zh', verbose: false, task_timeout: 1800 },
}

const form = ref<LocalConfig>(JSON.parse(JSON.stringify(defaultForm)))
const original = ref<LocalConfig>(JSON.parse(JSON.stringify(defaultForm)))
const dm = computed(() => form.value.decision_model!)
const em = computed(() => form.value.execute_model!)
const dv = computed(() => form.value.device!)
const ag = computed(() => form.value.agent!)

function mergeIntoForm(effective: AppConfig, local: LocalConfig) {
  const f: LocalConfig = JSON.parse(JSON.stringify(defaultForm))
  f.decision_model = { ...effective.decision_model }
  if (local.decision_model) Object.assign(f.decision_model!, local.decision_model)
  f.execute_model = { ...effective.execute_model }
  if (local.execute_model) Object.assign(f.execute_model!, local.execute_model)
  f.device = { ...effective.device } as any
  if (local.device) Object.assign(f.device!, local.device)
  f.agent = { ...effective.agent } as any
  if (local.agent) Object.assign(f.agent!, local.agent)
  form.value = f
  original.value = JSON.parse(JSON.stringify(f))
}

function buildDiffPayload(): LocalConfig {
  const payload: LocalConfig = {}
  const dmDiff: Record<string, any> = {}
  const origDm = original.value.decision_model!
  const curDm = form.value.decision_model!
  for (const k of Object.keys(curDm)) {
    if (curDm[k as keyof typeof curDm] !== origDm[k as keyof typeof origDm]) dmDiff[k] = curDm[k as keyof typeof curDm]
  }
  if (Object.keys(dmDiff).length > 0) payload.decision_model = dmDiff as any
  const emDiff: Record<string, any> = {}
  const origEm = original.value.execute_model!
  const curEm = form.value.execute_model!
  for (const k of Object.keys(curEm)) {
    if (curEm[k as keyof typeof curEm] !== origEm[k as keyof typeof origEm]) emDiff[k] = curEm[k as keyof typeof curEm]
  }
  if (Object.keys(emDiff).length > 0) payload.execute_model = emDiff as any
  const dvDiff: Record<string, any> = {}
  const origDv = original.value.device!
  const curDv = form.value.device!
  for (const k of Object.keys(curDv)) {
    if (curDv[k as keyof typeof curDv] !== origDv[k as keyof typeof origDv]) dvDiff[k] = curDv[k as keyof typeof curDv]
  }
  if (Object.keys(dvDiff).length > 0) payload.device = dvDiff as any
  const agDiff: Record<string, any> = {}
  const origAg = original.value.agent!
  const curAg = form.value.agent!
  for (const k of Object.keys(curAg)) {
    if (curAg[k as keyof typeof curAg] !== origAg[k as keyof typeof origAg]) agDiff[k] = curAg[k as keyof typeof curAg]
  }
  if (Object.keys(agDiff).length > 0) payload.agent = agDiff as any
  return payload
}

function resetForm() {
  form.value = JSON.parse(JSON.stringify(original.value))
}

async function fetchAll() {
  try {
    const effective = await getConfig()
    const local = await getLocalConfig()
    mergeIntoForm(effective, local)
  } catch (err) { console.error('获取配置失败:', err); Toast.error('获取配置失败') }
}

async function saveForm() {
  saving.value = true
  try {
    const diff = buildDiffPayload()
    if (Object.keys(diff).length === 0) {
      Toast.info('没有变更')
      saving.value = false
      return
    }
    const newEffective = await updateLocalConfig(diff)
    const local = await getLocalConfig()
    mergeIntoForm(newEffective, local)
    Toast.success('配置已保存')
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '保存失败')
  } finally { saving.value = false }
}

onMounted(() => fetchAll())
</script>

<style scoped>
.config-page {
  padding: 28px 32px;
  min-height: 100%;
}

.config-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 28px;
}
.header-left {
  display: flex;
  align-items: baseline;
  gap: 14px;
}
.page-title {
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.5px;
}
.config-hint {
  font-size: 13px;
  color: var(--text-muted);
}
.header-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.config-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  align-items: start;
}
.config-right {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.config-section {
  background: var(--card-bg);
  border: 1.5px solid var(--border-subtle);
  border-radius: 14px;
  overflow: hidden;
}
.section-head {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 20px 24px 16px;
}
.section-icon {
  width: 40px;
  height: 40px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.model-icon { background: rgba(99, 102, 241, 0.1); color: #6366f1; }
.device-icon { background: rgba(16, 185, 129, 0.1); color: #10b981; }
.agent-icon { background: rgba(245, 158, 11, 0.1); color: #f59e0b; }
.section-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--text-primary);
  margin: 0;
  letter-spacing: -0.2px;
}
.section-desc {
  font-size: 13px;
  color: var(--text-muted);
  margin: 2px 0 0;
}

.section-body {
  padding: 0 24px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  letter-spacing: 0.2px;
}

.input-with-action {
  position: relative;
}
.input-action {
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  background: none;
  border: none;
  color: var(--text-muted);
  cursor: pointer;
  padding: 4px;
  display: flex;
  align-items: center;
  border-radius: 4px;
  transition: color 0.15s;
}
.input-action:hover { color: var(--accent); }

.field-row {
  display: flex;
  gap: 12px;
}
.flex-1 { flex: 1; }
.field-short { width: 120px; flex-shrink: 0; }

.slider-group {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 4px;
}
.slider-field {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.slider-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.slider-value {
  font-size: 14px;
  font-weight: 600;
  color: var(--accent);
  min-width: 40px;
  text-align: right;
}

.range-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 6px;
  border-radius: 3px;
  background: var(--border-subtle);
  outline: none;
  cursor: pointer;
}
.range-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--accent);
  border: 3px solid var(--card-bg);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.15);
  cursor: pointer;
  transition: transform 0.15s;
}
.range-slider::-webkit-slider-thumb:hover {
  transform: scale(1.15);
}
.range-slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: var(--accent);
  border: 3px solid var(--card-bg);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.15);
  cursor: pointer;
}

.toggle-row {
  display: flex;
  gap: 24px;
  padding: 4px 0;
}
.toggle-field {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
}
.toggle-label {
  font-size: 14px;
  font-weight: 500;
  color: var(--text-primary);
}
.toggle {
  width: 40px;
  height: 22px;
  border-radius: 11px;
  background: var(--border-subtle);
  position: relative;
  transition: background 0.2s;
  flex-shrink: 0;
}
.toggle.on { background: var(--accent); }
.toggle-thumb {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15);
  transition: transform 0.2s;
}
.toggle.on .toggle-thumb { transform: translateX(18px); }

.ui-form-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ui-form-label {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-muted);
  letter-spacing: 0.2px;
}
</style>
