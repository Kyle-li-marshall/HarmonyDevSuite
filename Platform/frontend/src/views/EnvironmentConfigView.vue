<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { getEnvironmentConfig, updateEnvironmentConfig } from '../api'
import type { EnvironmentConfig, ModelRuntimeConfig } from '../types'

const loading = ref(false)
const saving = ref(false)

const form = reactive<EnvironmentConfig>({
  platform: {
    tools: {
      hdc_path: '',
      hos_scrcpy_jar: '',
    },
    autotest: {
      hypium_mcp_startup_timeout_seconds: 60,
    },
    ui_visual_alignment: {
      multimodal_model: {
        enabled: true,
        name: '',
        base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        api_key: '',
        provider: 'openai',
        temperature: 0.1,
        max_tokens: 4096,
      },
    },
  },
  autotest: {
    agent_mode: 'single',
    unified_model: {
      name: '',
      base_url: '',
      api_key: '',
      provider: 'openai',
      temperature: 0.1,
      top_p: 0.9,
      frequency_penalty: 0.5,
    },
    decision_model: {
      name: '',
      base_url: '',
      api_key: '',
      provider: 'openai',
      temperature: 0,
      top_p: 0.1,
      frequency_penalty: 1,
    },
    execute_model: {
      name: '',
      base_url: '',
      api_key: '',
      provider: 'mai-ui',
      max_steps: 3,
    },
  },
  paths: {
    runtime: '',
    autotest: '',
  },
})

function assignConfig(data: EnvironmentConfig) {
  Object.assign(form.platform.tools, data.platform.tools)
  Object.assign(form.platform.autotest, data.platform.autotest)
  if (data.platform.ui_visual_alignment?.multimodal_model) {
    form.platform.ui_visual_alignment ||= {
      multimodal_model: {
        enabled: true,
        name: '',
        base_url: '',
        api_key: '',
        provider: 'openai',
        temperature: 0.1,
        max_tokens: 4096,
      },
    }
    Object.assign(form.platform.ui_visual_alignment.multimodal_model, data.platform.ui_visual_alignment.multimodal_model)
  }
  form.autotest.agent_mode = data.autotest.agent_mode
  Object.assign(form.autotest.unified_model, data.autotest.unified_model)
  Object.assign(form.autotest.decision_model, data.autotest.decision_model)
  Object.assign(form.autotest.execute_model, data.autotest.execute_model)
  if (data.paths) {
    form.paths = data.paths
  }
}

async function loadConfig() {
  loading.value = true
  try {
    const res = await getEnvironmentConfig()
    assignConfig(res.data)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '加载配置失败')
  } finally {
    loading.value = false
  }
}

async function saveConfig() {
  saving.value = true
  try {
    const res = await updateEnvironmentConfig(JSON.parse(JSON.stringify(form)))
    assignConfig(res.data)
    ElMessage.success('配置已保存')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '保存配置失败')
  } finally {
    saving.value = false
  }
}

function apiKeyPlaceholder(model: ModelRuntimeConfig) {
  return model.api_key_configured ? '留空保存将保持原值' : '未配置'
}

onMounted(loadConfig)
</script>

<template>
  <div class="p-6 max-w-[1180px] mx-auto animate-fade-in">
    <div class="mb-5 flex items-center justify-between">
      <div>
        <h2 class="text-[20px] font-semibold text-[var(--text-primary)]">环境配置</h2>
        <p class="text-[13px] text-[var(--text-secondary)] mt-1">集中管理本地工具路径、AutoTest 模型和真机测试运行参数</p>
      </div>
      <div class="flex items-center gap-2">
        <el-button @click="loadConfig" :loading="loading">刷新</el-button>
        <el-button type="primary" @click="saveConfig" :loading="saving">保存</el-button>
      </div>
    </div>

    <el-skeleton v-if="loading" :rows="10" animated />

    <div v-else class="space-y-4">
      <section class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)]">
          <h3 class="text-[15px] font-semibold">平台工具</h3>
          <p v-if="form.paths?.runtime" class="text-[11px] text-[var(--text-muted)] mt-1 font-mono">{{ form.paths.runtime }}</p>
        </div>
        <div class="p-5 grid grid-cols-1 gap-4">
          <el-form label-position="top">
            <el-form-item label="HDC 路径">
              <el-input v-model="form.platform.tools.hdc_path" placeholder="/Applications/DevEco-Studio.app/.../hdc" />
            </el-form-item>
            <el-form-item label="真机投屏 JAR">
              <el-input v-model="form.platform.tools.hos_scrcpy_jar" placeholder="hosScrcpy jar path" />
            </el-form-item>
            <el-form-item label="Hypium MCP 启动等待时间（秒）">
              <el-input-number v-model="form.platform.autotest.hypium_mcp_startup_timeout_seconds" :min="5" :max="180" :step="5" />
            </el-form-item>
          </el-form>
        </div>
      </section>

      <section class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div>
            <h3 class="text-[15px] font-semibold">UI视觉对齐多模态模型</h3>
            <p class="text-[12px] text-[var(--text-muted)] mt-1">仅用于截图语义检查和视觉问题选择，不影响普通转码文本模型</p>
          </div>
          <el-switch v-model="form.platform.ui_visual_alignment!.multimodal_model.enabled" active-text="启用" inactive-text="关闭" />
        </div>
        <div class="p-5">
          <el-form label-position="top">
            <div class="grid grid-cols-1 xl:grid-cols-2 gap-4">
              <el-form-item label="模型名">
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

      <section class="bg-white border border-[var(--border-card)] rounded-lg shadow-sm">
        <div class="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div>
            <h3 class="text-[15px] font-semibold">AutoTest 模型</h3>
            <p v-if="form.paths?.autotest" class="text-[11px] text-[var(--text-muted)] mt-1 font-mono">{{ form.paths.autotest }}</p>
          </div>
          <el-radio-group v-model="form.autotest.agent_mode" size="small">
            <el-radio-button label="single">Single</el-radio-button>
            <el-radio-button label="layered">Layered</el-radio-button>
          </el-radio-group>
        </div>

        <div class="p-5 grid grid-cols-1 xl:grid-cols-3 gap-4">
          <div class="model-panel">
            <div class="model-title">统一模型</div>
            <el-form label-position="top">
              <el-form-item label="模型名"><el-input v-model="form.autotest.unified_model.name" placeholder="glm-5.2" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.unified_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.unified_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.unified_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.unified_model.provider" /></el-form-item>
            </el-form>
          </div>

          <div class="model-panel">
            <div class="model-title">规划模型</div>
            <el-form label-position="top">
              <el-form-item label="模型名"><el-input v-model="form.autotest.decision_model.name" placeholder="glm-5.2" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.decision_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.decision_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.decision_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.decision_model.provider" /></el-form-item>
            </el-form>
          </div>

          <div class="model-panel">
            <div class="model-title">执行模型</div>
            <el-form label-position="top">
              <el-form-item label="模型名"><el-input v-model="form.autotest.execute_model.name" placeholder="gui-plus-2026-02-26" /></el-form-item>
              <el-form-item label="Base URL"><el-input v-model="form.autotest.execute_model.base_url" /></el-form-item>
              <el-form-item label="API Key"><el-input v-model="form.autotest.execute_model.api_key" type="password" show-password :placeholder="apiKeyPlaceholder(form.autotest.execute_model)" /></el-form-item>
              <el-form-item label="Provider"><el-input v-model="form.autotest.execute_model.provider" /></el-form-item>
              <el-form-item label="最大步数"><el-input-number v-model="form.autotest.execute_model.max_steps" :min="1" :max="50" /></el-form-item>
            </el-form>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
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
