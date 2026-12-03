<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus/es/components/message/index'
import { ElMessageBox } from 'element-plus/es/components/message-box/index'
import { Plus, Refresh, Connection, Delete, Edit, CircleCheck, Warning, WarningFilled, Upload } from '@element-plus/icons-vue'
import { checkMcpHealth, createMcpInstance, deleteMcpInstance, getAndroidStudioMcpStatus, getHomeGraphStatus, getMcpAgentTargets, getMcpLibrary, getProjects, getScenarios, importMcpInstances, installAndroidStudioMcp, installDeveloperKnowledgeMcp, installDevecoCli, installDevecoMcp, installHomeGraph, installHomeGraphMcp, probeAndroidStudioMcp, updateMcpBinding, updateMcpInstance } from '../api'
import type { AndroidStudioMcpStatus, McpAgentTarget, McpBinding, McpInstance, McpTemplate, McpTransport, Scenario } from '../types'

const activeTab = ref('market')
const loading = ref(false)
const templates = ref<McpTemplate[]>([])
const instances = ref<McpInstance[]>([])
const bindings = ref<McpBinding[]>([])
const scenarios = ref<Scenario[]>([])
const dialogVisible = ref(false)
const devecoDialogVisible = ref(false)
const devecoInstalling = ref(false)
const knowledgeDialogVisible = ref(false)
const knowledgeInstalling = ref(false)
const androidDialogVisible = ref(false)
const androidInstalling = ref(false)
const androidStatus = ref<AndroidStudioMcpStatus>({ running: false, endpoint: '', transport: 'sse', detail: '', diagnostics: [] })
const androidConnection = reactive<{ endpoint: string; transport: AndroidStudioMcpStatus['transport'] }>({ endpoint: '', transport: 'streamable-http' })
const homegraphDialogVisible = ref(false)
const homegraphInstalling = ref(false)
const homegraphStatus = ref({ installed: false, compatible: false, version: null as string | null, detail: '' as string | null })
const agentTargets = ref<McpAgentTarget[]>([])
const projectOptions = ref<Array<{ id: string; name: string; path: string; app_type?: string; project_category?: string }>>([])
const devecoForm = reactive({ agent: 'deveco-code' as 'opencode' | 'deveco-code', scope: 'project' as 'global' | 'project', projectPath: '' })
const knowledgeForm = reactive({ agent: 'opencode' as 'opencode' | 'deveco-code', scope: 'project' as 'global' | 'project', projectPath: '' })
const androidForm = reactive({ agent: 'opencode' as 'opencode' | 'deveco-code', scope: 'project' as 'global' | 'project', projectPath: '' })
const homegraphForm = reactive({ agent: 'opencode' as 'opencode' | 'deveco-code' })
const devecoCompatibility = computed(() => agentTargets.value[0] ? { ready: agentTargets.value[0].devecoReady, detail: agentTargets.value[0].devecoDetail } : null)
const devecoCliInstalled = computed(() => agentTargets.value[0]?.devecoCliInstalled ?? true)
const compatibilityVersions = computed(() => {
  const detail = devecoCompatibility.value?.detail || ''
  const match = detail.match(/version is ([\d.]+).*minimum required version ([\d.]+)/i)
  return { current: match?.[1] || '当前版本', required: match?.[2] || '6.1.0' }
})
const editingId = ref('')
const envRows = ref<{ key: string; value: string }[]>([])
const importDialogVisible = ref(false)
const importing = ref(false)
const importOverwrite = ref(false)
const importScope = ref<'global' | 'project' | 'scenario'>('global')
const importText = ref('')

const form = reactive({
  templateId: null as string | null,
  name: '', description: '', transport: 'stdio' as McpTransport,
  command: '', argsText: '', url: '', enabled: true,
  scope: 'global' as 'global' | 'project' | 'scenario',
})

const enabledCount = computed(() => (instances.value || []).filter(item => item.enabled).length)
const readyCount = computed(() => (instances.value || []).filter(item => ['ready', 'configured'].includes(item.healthStatus)).length)
const marketTemplates = computed(() => (templates.value || []).filter(item => ['deveco-cli', 'harmonyos-developer-knowledge', 'android-studio', 'homegraph'].includes(item.id)))
const devecoTools = computed(() => (templates.value || []).find(item => item.id === 'deveco-cli')?.tools || [])
const knowledgeTools = computed(() => (templates.value || []).find(item => item.id === 'harmonyos-developer-knowledge')?.tools || [])
const androidTools = computed(() => (templates.value || []).find(item => item.id === 'android-studio')?.tools || [])
const homegraphTools = computed(() => (templates.value || []).find(item => item.id === 'homegraph')?.tools || [])
const androidProjectOptions = computed(() => (projectOptions.value || []).filter(project => project.app_type === 'AOS'))
const knowledgeProjectOptions = computed(() => (projectOptions.value || []).filter(project => !['AOS', 'IOS'].includes(project.app_type || '')))

onMounted(loadData)

async function loadData() {
  loading.value = true
  try {
    // Use absolute URL with explicit port to bypass any proxy/cache issues
    const baseUrl = `${window.location.protocol}//${window.location.hostname}:21002`
    const res = await fetch(`${baseUrl}/api/mcp-library`, { headers: { 'Accept': 'application/json' } })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const libraryRes = await res.json()
    templates.value = libraryRes?.templates || []
    instances.value = libraryRes?.instances || []
    bindings.value = libraryRes?.bindings || []
    const scenarioResult = await getScenarios().catch(() => ({ data: [] as any[] }))
    scenarios.value = scenarioResult.data || []
  } catch (e) {
    console.error('[MCP] loadData error:', e)
    ElMessage.error('MCP 库加载失败')
  } finally { loading.value = false }
}

function resetForm() {
  editingId.value = ''
  Object.assign(form, { templateId: null, name: '', description: '', transport: 'stdio', command: '', argsText: '', url: '', enabled: true, scope: 'global' })
  envRows.value = []
}

function openTemplate(template: McpTemplate) {
  if (template.id === 'deveco-cli') {
    openDevecoSetup()
    return
  }
  if (template.id === 'harmonyos-developer-knowledge') {
    openKnowledgeSetup()
    return
  }
  if (template.id === 'android-studio') {
    openAndroidSetup()
    return
  }
  if (template.id === 'homegraph') {
    openHomeGraphSetup()
    return
  }
  resetForm()
  Object.assign(form, { templateId: template.id, name: template.name, description: template.description, transport: template.transport, command: template.command, argsText: template.args.join('\n'), url: template.url || '' })
  envRows.value = template.envKeys.map(key => ({ key, value: '' }))
  dialogVisible.value = true
}

async function openKnowledgeSetup() {
  knowledgeDialogVisible.value = true
  try {
    const [agents, projects] = await Promise.all([getMcpAgentTargets(), getProjects()])
    agentTargets.value = agents.data
    projectOptions.value = projects.data
    const preferred = agentTargets.value.find(item => item.id === 'opencode' && item.installed)
      || agentTargets.value.find(item => item.installed)
    if (preferred) knowledgeForm.agent = preferred.id
    if (!knowledgeForm.projectPath && knowledgeProjectOptions.value.length) knowledgeForm.projectPath = knowledgeProjectOptions.value[0].path
  } catch {
    ElMessage.error('自动检测 Code Agent 或项目失败')
  }
}

async function installKnowledge() {
  const target = agentTargets.value.find(item => item.id === knowledgeForm.agent)
  if (!target?.installed) return ElMessage.warning(`未检测到 ${target?.name || '目标 Code Agent'}`)
  if (knowledgeForm.scope === 'project' && !knowledgeForm.projectPath) return ElMessage.warning('请选择项目')
  knowledgeInstalling.value = true
  try {
    const result = await installDeveloperKnowledgeMcp({ ...knowledgeForm })
    knowledgeDialogVisible.value = false
    ElMessage.success(`鸿蒙开发者知识 MCP 已配置到 ${target.name}`)
    await loadData(); activeTab.value = 'instances'
    return result
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || '鸿蒙开发者知识 MCP 配置失败')
  } finally { knowledgeInstalling.value = false }
}

async function openHomeGraphSetup() {
  homegraphDialogVisible.value = true
  try {
    const [agents, status] = await Promise.all([getMcpAgentTargets(), getHomeGraphStatus()])
    agentTargets.value = agents.data
    homegraphStatus.value = { ...status.data, compatible: status.data.compatible ?? true, detail: status.data.detail || '' }
    const preferred = agentTargets.value.find(item => item.id === 'opencode' && item.installed)
      || agentTargets.value.find(item => item.installed)
    if (preferred) homegraphForm.agent = preferred.id
  } catch {
    ElMessage.error('自动检测 HomeGraph 或 Agent 失败')
  }
}

async function installMissingHomeGraph() {
  homegraphInstalling.value = true
  try {
    await installHomeGraph()
    const status = await getHomeGraphStatus()
    homegraphStatus.value = { ...status.data, compatible: status.data.compatible ?? true, detail: status.data.detail || '' }
    if (homegraphStatus.value.compatible) ElMessage.success('HomeGraph CLI 已更新，可以继续配置 MCP')
    else ElMessage.warning(homegraphStatus.value.detail || '升级完成，但当前版本仍不可用')
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'HomeGraph CLI 安装失败')
  } finally { homegraphInstalling.value = false }
}

async function configureHomeGraph() {
  const target = agentTargets.value.find(item => item.id === homegraphForm.agent)
  if (!target?.installed) return ElMessage.warning(`未检测到 ${target?.name || '目标 Agent'}`)
  if (!homegraphStatus.value.compatible) return ElMessage.warning('请先升级 HomeGraph CLI')
  homegraphInstalling.value = true
  try {
    const result = await installHomeGraphMcp({ ...homegraphForm })
    homegraphDialogVisible.value = false
    if (result.data.healthStatus === 'ready') ElMessage.success(`${target.name} 已连接 HomeGraph MCP`)
    else ElMessage.warning(`配置已写入，但 MCP 尚不可用：${result.data.healthDetail}`)
    await loadData(); activeTab.value = 'instances'
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'HomeGraph MCP 配置失败')
  } finally { homegraphInstalling.value = false }
}

function handleHomeGraphPrimaryAction() {
  if (!homegraphStatus.value.installed || !homegraphStatus.value.compatible) return installMissingHomeGraph()
  return configureHomeGraph()
}

async function openAndroidSetup() {
  androidDialogVisible.value = true
  androidInstalling.value = true
  try {
    const [agents, projects, status] = await Promise.all([getMcpAgentTargets(), getProjects(), getAndroidStudioMcpStatus()])
    agentTargets.value = agents.data
    projectOptions.value = projects.data
    applyAndroidStatus(status.data)
    const preferred = agentTargets.value.find(item => item.id === 'opencode' && item.installed)
      || agentTargets.value.find(item => item.installed)
    if (preferred) androidForm.agent = preferred.id
    if (!androidForm.projectPath && androidProjectOptions.value.length) androidForm.projectPath = androidProjectOptions.value[0].path
  } catch {
    ElMessage.error('自动检测 Android Studio MCP、Agent 或项目失败')
  } finally { androidInstalling.value = false }
}

function applyAndroidStatus(status: AndroidStudioMcpStatus) {
  androidStatus.value = status
  if (status.running) {
    androidConnection.endpoint = status.endpoint
    androidConnection.transport = status.transport
  }
}

function invalidateAndroidConnection() {
  androidStatus.value = { ...androidStatus.value, running: false, endpoint: '', detail: '地址或协议已变更，请重新验证', diagnostics: [] }
}

async function detectAndroidStudioMcp() {
  androidInstalling.value = true
  try {
    applyAndroidStatus((await getAndroidStudioMcpStatus()).data)
    if (androidStatus.value.running) ElMessage.success('已检测到 Android Studio MCP 服务')
    else ElMessage.warning(androidStatus.value.detail || '未检测到 Android Studio MCP 服务')
  } catch {
    ElMessage.error('Android Studio MCP 检测失败')
  } finally { androidInstalling.value = false }
}

async function verifyAndroidStudioMcp() {
  if (!androidConnection.endpoint.trim()) return ElMessage.warning('请填写 IDE 服务端提供的 MCP 地址')
  androidInstalling.value = true
  invalidateAndroidConnection()
  try {
    applyAndroidStatus((await probeAndroidStudioMcp({ ...androidConnection, endpoint: androidConnection.endpoint.trim() })).data)
    if (androidStatus.value.running) ElMessage.success(androidStatus.value.detail)
    else ElMessage.warning(androidStatus.value.detail)
  } catch {
    ElMessage.error('MCP 地址验证失败，请检查后端连接后重试')
  } finally { androidInstalling.value = false }
}

async function installAndroidStudio() {
  const target = agentTargets.value.find(item => item.id === androidForm.agent)
  if (!target?.installed) return ElMessage.warning(`未检测到 ${target?.name || '目标 Agent'}`)
  if (!androidStatus.value.running || !androidStatus.value.endpoint) return ElMessage.warning('请先开启并检测 Android Studio MCP 服务')
  if (androidForm.scope === 'project' && !androidForm.projectPath) return ElMessage.warning('请选择 Android 项目')
  androidInstalling.value = true
  try {
    const result = await installAndroidStudioMcp({ ...androidForm, endpoint: androidStatus.value.endpoint, transport: androidStatus.value.transport })
    androidDialogVisible.value = false
    if (result.data.healthStatus === 'ready') ElMessage.success(`已配置到 ${target.name}，连接检查通过`)
    else ElMessage.warning(`配置已写入，但 MCP 尚不可用：${result.data.healthDetail}`)
    await loadData(); activeTab.value = 'instances'
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'Android Studio MCP 配置失败')
  } finally { androidInstalling.value = false }
}

async function openDevecoSetup() {
  devecoDialogVisible.value = true
  try {
    const [agents, projects] = await Promise.all([getMcpAgentTargets(), getProjects()])
    agentTargets.value = agents.data
    projectOptions.value = projects.data
      .filter(project => !['AOS', 'IOS'].includes(project.app_type || ''))
      .sort((left, right) => Number(right.project_category === 'transformed') - Number(left.project_category === 'transformed'))
    const preferred = agentTargets.value.find(item => item.id === 'deveco-code' && item.installed)
      || agentTargets.value.find(item => item.installed)
    if (preferred) devecoForm.agent = preferred.id
    if (!devecoForm.projectPath && projectOptions.value.length) devecoForm.projectPath = projectOptions.value[0].path
  } catch {
    ElMessage.error('自动检测 Agent 或项目失败')
  }
}

async function installDeveco() {
  const target = agentTargets.value.find(item => item.id === devecoForm.agent)
  if (!target?.installed) return ElMessage.warning(`未检测到 ${target?.name || '目标 Agent'}`)
  if (devecoForm.scope === 'project' && !devecoForm.projectPath) return ElMessage.warning('请选择 HarmonyOS 项目')
  devecoInstalling.value = true
  try {
    const result = await installDevecoMcp({ ...devecoForm })
    devecoDialogVisible.value = false
    if (result.data.healthStatus === 'ready') ElMessage.success(`已配置到 ${target.name}，启动检查通过`)
    else ElMessage.warning(`配置已写入，但 MCP 未能启动：${result.data.healthDetail}`)
    await loadData(); activeTab.value = 'instances'
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'DevEco MCP 配置失败')
  } finally { devecoInstalling.value = false }
}

async function installMissingDevecoCli() {
  devecoInstalling.value = true
  try {
    const result = await installDevecoCli()
    const agents = await getMcpAgentTargets()
    agentTargets.value = agents.data
    if (result.data.compatible) ElMessage.success('DevEco CLI 安装完成，可以继续配置 MCP')
    else ElMessage.warning(`DevEco CLI 已安装，但工具链暂不可用：${result.data.detail}`)
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'DevEco CLI 安装失败')
  } finally { devecoInstalling.value = false }
}

function handleDevecoPrimaryAction() {
  if (!devecoCliInstalled.value) return installMissingDevecoCli()
  return installDeveco()
}

function openCustom() { resetForm(); dialogVisible.value = true }

function openJsonImport() {
  importOverwrite.value = false
  importScope.value = 'global'
  importText.value = `{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "/path/to/project"],
      "env": {}
    }
  }
}`
  importDialogVisible.value = true
}

async function importJson() {
  let config: Record<string, any>
  try {
    config = JSON.parse(importText.value)
  } catch (error: any) {
    return ElMessage.error(`JSON 格式错误：${error?.message || '无法解析'}`)
  }
  importing.value = true
  try {
    const result = await importMcpInstances({
      config,
      scope: importScope.value,
      overwrite: importOverwrite.value,
    })
    const { created, updated, skipped } = result.data
    const parts = [
      created.length ? `新增 ${created.length} 个` : '',
      updated.length ? `更新 ${updated.length} 个` : '',
      skipped.length ? `跳过 ${skipped.length} 个同名实例` : '',
    ].filter(Boolean)
    ElMessage.success(parts.join('，') || '没有需要导入的实例')
    importDialogVisible.value = false
    await loadData()
    activeTab.value = 'instances'
  } catch (error: any) {
    ElMessage.error(error?.response?.data?.detail || 'JSON 导入失败')
  } finally {
    importing.value = false
  }
}

function openEdit(instance: McpInstance) {
  editingId.value = instance.id
  Object.assign(form, { templateId: instance.templateId || null, name: instance.name, description: instance.description, transport: instance.transport, command: instance.command, argsText: instance.args.join('\n'), url: instance.url, enabled: instance.enabled, scope: instance.scope })
  const keys = new Set([...Object.keys(instance.env || {}), ...(instance.configuredEnvKeys || [])])
  envRows.value = [...keys].map(key => ({ key, value: instance.env?.[key] || '••••••••' }))
  dialogVisible.value = true
}

function payload() {
  return {
    templateId: form.templateId, name: form.name.trim(), description: form.description,
    transport: form.transport, command: form.command.trim(),
    args: form.argsText.split('\n').map(item => item.trim()).filter(Boolean), url: form.url.trim(),
    env: Object.fromEntries(envRows.value.filter(row => row.key.trim()).map(row => [row.key.trim(), row.value])),
    enabled: form.enabled, scope: form.scope,
  }
}

async function saveInstance() {
  if (!form.name.trim()) return ElMessage.warning('请输入实例名称')
  if (form.transport === 'stdio' && !form.command.trim()) return ElMessage.warning('请输入启动命令')
  if (form.transport !== 'stdio' && !form.url.trim()) return ElMessage.warning('请输入服务 URL')
  try {
    if (editingId.value) await updateMcpInstance(editingId.value, payload())
    else await createMcpInstance(payload())
    dialogVisible.value = false
    ElMessage.success(editingId.value ? 'MCP 实例已更新' : 'MCP 实例已创建')
    await loadData(); activeTab.value = 'instances'
  } catch { ElMessage.error('保存失败') }
}

async function removeInstance(instance: McpInstance) {
  await ElMessageBox.confirm(`确认删除“${instance.name}”？`, '删除 MCP 实例', { type: 'warning' })
  await deleteMcpInstance(instance.id); ElMessage.success('已删除'); await loadData()
}

async function toggleInstance(instance: McpInstance) {
  const data = { ...instance, enabled: !instance.enabled }
  delete (data as any).id; delete (data as any).healthStatus; delete (data as any).healthDetail; delete (data as any).lastCheckedAt; delete (data as any).configuredEnvKeys
  await updateMcpInstance(instance.id, data as any); await loadData()
}

async function health(instance: McpInstance) {
  try { await checkMcpHealth(instance.id); await loadData(); ElMessage.success('检查完成') }
  catch { ElMessage.error('健康检查失败') }
}

function bindingIds(scenarioId: string): string[] {
  return bindings.value.find(item => item.scenarioId === scenarioId)?.instanceIds || []
}

async function saveBinding(scenarioId: string, value: string[]) {
  await updateMcpBinding(scenarioId, value); await loadData(); ElMessage.success('绑定已保存')
}

function statusType(status: string) { return ['ready', 'configured'].includes(status) ? 'success' : status === 'unavailable' ? 'danger' : 'info' }
</script>

<template>
  <div class="page" v-loading="loading">
    <header class="header">
      <div><h1>MCP 库</h1><p>统一管理工具连接器、运行实例和场景绑定</p></div>
      <div class="header-actions">
        <el-button :icon="Upload" @click="openJsonImport">JSON 导入</el-button>
        <el-button type="primary" :icon="Plus" @click="openCustom">新建 MCP</el-button>
      </div>
    </header>

    <div class="stats">
      <div class="stat"><span>模板</span><strong>{{ marketTemplates.length }}</strong></div>
      <div class="stat"><span>实例</span><strong>{{ instances.length }}</strong></div>
      <div class="stat"><span>已启用</span><strong>{{ enabledCount }}</strong></div>
      <div class="stat"><span>可用</span><strong class="green">{{ readyCount }}</strong></div>
    </div>

    <el-tabs v-model="activeTab" class="tabs">
      <el-tab-pane label="MCP 市场" name="market">
        <div class="card-grid">
          <article v-for="item in marketTemplates" :key="item.id" class="template-card">
            <div class="card-top"><span class="template-icon">{{ item.icon }}</span><el-tag size="small" effect="plain">{{ item.category }}</el-tag></div>
            <h3>{{ item.name }}</h3><p>{{ item.description }}</p>
            <div class="meta"><span>{{ item.transport === 'sse' ? 'SSE' : item.transport === 'streamable-http' ? 'HTTP' : item.transport }}</span><span>{{ item.toolCount || item.tools?.length || 0 }} 个工具</span></div>
            <el-button plain type="primary" @click="openTemplate(item)">{{ ['deveco-cli', 'harmonyos-developer-knowledge', 'android-studio', 'homegraph'].includes(item.id) ? '快速配置' : '配置实例' }}</el-button>
          </article>
        </div>
      </el-tab-pane>

      <el-tab-pane :label="`我的 MCP (${instances.length})`" name="instances">
        <el-empty v-if="!instances.length" description="还没有 MCP 实例"><el-button type="primary" @click="activeTab = 'market'">从模板创建</el-button></el-empty>
        <div v-else class="instance-list">
          <article v-for="item in instances" :key="item.id" class="instance-row">
            <div class="instance-icon"><Connection /></div>
            <div class="instance-main"><div class="instance-title"><strong>{{ item.name }}</strong><el-tag v-if="item.agentType" size="small" effect="plain">{{ item.agentType === 'deveco-code' ? 'DevEco Code' : 'OpenCode' }}</el-tag><el-tag size="small" :type="statusType(item.healthStatus)">{{ item.healthStatus }}</el-tag><el-tag v-if="!item.enabled" size="small" type="info">已停用</el-tag></div><p>{{ item.projectPath || (item.scope === 'global' ? '所有项目（全局）' : item.description || '暂无描述') }}</p><p v-if="item.healthStatus === 'unavailable'" class="health-error">{{ item.healthDetail }}</p><code>{{ item.configPath || (item.transport === 'stdio' ? [item.command, ...item.args].join(' ') : item.url) }}</code></div>
            <div class="instance-actions"><el-switch v-if="!item.agentType" :model-value="item.enabled" @change="toggleInstance(item)"/><el-button circle :icon="Refresh" title="健康检查" @click="health(item)"/><el-button v-if="!item.agentType" circle :icon="Edit" @click="openEdit(item)"/><el-button circle type="danger" plain :icon="Delete" @click="removeInstance(item)"/></div>
          </article>
        </div>
      </el-tab-pane>

      <el-tab-pane label="绑定关系" name="bindings">
        <div class="binding-panel"><div class="binding-head"><div><h3>场景 MCP 绑定</h3><p>任务执行时只向对应场景注入已启用的 MCP。</p></div><el-icon size="22"><CircleCheck /></el-icon></div>
          <div v-for="scenario in scenarios" :key="scenario.id" class="binding-row"><div><strong>{{ scenario.name }}</strong><p>{{ scenario.id }}</p></div><el-select :model-value="bindingIds(scenario.id)" multiple collapse-tags placeholder="选择 MCP 实例" style="width: 420px" @change="saveBinding(scenario.id, $event)"><el-option v-for="item in instances.filter(i => i.enabled)" :key="item.id" :label="item.name" :value="item.id"/></el-select></div>
          <el-empty v-if="!scenarios.length" description="暂无场景" />
        </div>
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="knowledgeDialogVisible" title="配置鸿蒙开发者知识 MCP" width="640px" class="quick-setup-dialog">
      <p class="dialog-subtitle">将鸿蒙官方开发者文档检索能力写入所选 Code Agent。</p>

      <section class="setup-section">
        <div class="section-heading"><strong>目标 Code Agent</strong><span>选择要写入 MCP 配置的客户端</span></div>
        <el-radio-group v-model="knowledgeForm.agent" class="agent-options">
          <el-radio v-for="agent in agentTargets" :key="agent.id" :value="agent.id" border :disabled="!agent.installed">
            <span class="agent-name">{{ agent.name }}</span><span class="agent-status" :class="{ offline: !agent.installed }"><i/>{{ agent.installed ? '本机可用' : '本机未找到' }}</span>
          </el-radio>
        </el-radio-group>
      </section>

      <section class="setup-section">
        <div class="section-heading"><strong>生效范围</strong><span>{{ knowledgeForm.scope === 'project' ? '仅影响所选项目' : '适用于该 Code Agent 的所有项目' }}</span></div>
        <el-radio-group v-model="knowledgeForm.scope" class="scope-options">
          <el-radio-button value="project">项目级 <small>推荐</small></el-radio-button>
          <el-radio-button value="global">全局</el-radio-button>
        </el-radio-group>
        <div v-if="knowledgeForm.scope === 'project'" class="project-picker">
          <el-select v-model="knowledgeForm.projectPath" filterable placeholder="选择项目" style="width:100%">
            <el-option v-for="project in knowledgeProjectOptions" :key="project.id" :label="project.name" :value="project.path"><span>{{ project.name }}</span><span class="project-path">{{ project.path }}</span></el-option>
          </el-select>
          <div v-if="!knowledgeProjectOptions.length" class="field-hint">工程管理中暂无可选项目，请先导入项目。</div>
        </div>
      </section>

      <div class="setup-summary knowledge-summary"><span><small>服务类型</small><code>远程 HTTP</code></span><span><small>认证</small><code>无需密钥</code></span><span><small>安全策略</small><code>冲突时不覆盖</code></span></div>

      <section class="tool-section">
        <div class="section-heading"><strong>开发者知识工具</strong><span>内容与鸿蒙开发者官网准实时同步</span></div>
        <div v-for="tool in knowledgeTools" :key="tool.name" class="tool-row">
          <div><code>{{ tool.name }}</code><span>{{ tool.description }}</span></div>
        </div>
      </section>
      <template #footer><el-button @click="knowledgeDialogVisible=false">取消</el-button><el-button type="primary" :loading="knowledgeInstalling" @click="installKnowledge">配置并启用</el-button></template>
    </el-dialog>

    <el-dialog v-model="devecoDialogVisible" title="配置 DevEco MCP" width="640px" class="quick-setup-dialog">
      <p class="dialog-subtitle">选择使用位置，其余参数由平台自动完成。</p>

      <div v-if="!devecoCliInstalled" class="compatibility-card missing-cli-card">
        <span class="compatibility-icon"><el-icon><WarningFilled /></el-icon></span>
        <div class="compatibility-copy"><strong>未安装 DevEco CLI</strong><p>需要先安装命令行工具，安装完成后再配置 MCP。</p></div>
      </div>
      <div v-else-if="devecoCompatibility && !devecoCompatibility.ready" class="compatibility-card">
        <span class="compatibility-icon"><el-icon><WarningFilled /></el-icon></span>
        <div class="compatibility-copy"><strong>DevEco Studio 版本过低</strong><p>当前 {{ compatibilityVersions.current }}，需要 {{ compatibilityVersions.required }} 或更高版本。配置可保存，升级前 MCP 无法启动。</p></div>
        <a href="https://developer.huawei.com/consumer/cn/download/" target="_blank" rel="noreferrer">前往升级</a>
      </div>

      <section class="setup-section">
        <div class="section-heading"><strong>目标 Agent</strong><span>选择要写入 MCP 配置的客户端</span></div>
        <el-radio-group v-model="devecoForm.agent" class="agent-options">
          <el-radio v-for="agent in agentTargets" :key="agent.id" :value="agent.id" border :disabled="!agent.installed">
            <span class="agent-name">{{ agent.name }}</span><span class="agent-status" :class="{ offline: !agent.installed }"><i/>{{ agent.installed ? '本机可用' : '本机未找到' }}</span>
          </el-radio>
        </el-radio-group>
      </section>

      <section class="setup-section">
        <div class="section-heading"><strong>生效范围</strong><span>{{ devecoForm.scope === 'project' ? '仅影响所选项目' : '适用于该 Agent 的所有项目' }}</span></div>
        <el-radio-group v-model="devecoForm.scope" class="scope-options">
          <el-radio-button value="project">项目级 <small>推荐</small></el-radio-button>
          <el-radio-button value="global">全局</el-radio-button>
        </el-radio-group>
        <div v-if="devecoForm.scope === 'project'" class="project-picker">
          <el-select v-model="devecoForm.projectPath" filterable placeholder="选择 HarmonyOS 项目" style="width:100%">
            <el-option v-for="project in projectOptions" :key="project.id" :label="project.name" :value="project.path"><span>{{ project.name }}</span><span class="project-path">{{ project.path }}</span></el-option>
          </el-select>
          <div v-if="!projectOptions.length" class="field-hint">工程管理中暂无 HarmonyOS 项目，请先导入项目。</div>
        </div>
      </section>

      <div class="setup-summary"><span><small>启动方式</small><code>devecocli serve mcp</code></span><span><small>内存</small><code>8192 MB</code></span><span><small>安全策略</small><code>冲突时不覆盖</code></span></div>

      <section class="tool-section">
        <div class="section-heading"><strong>MCP 工具</strong></div>
        <div v-for="tool in devecoTools" :key="tool.name" class="tool-row">
          <div><code>{{ tool.name }}</code><span>{{ tool.description }}</span></div>
          <small>输入 {{ tool.input }} · 支持 {{ tool.fileTypes?.join('、') }}</small>
        </div>
      </section>
      <template #footer><el-button @click="devecoDialogVisible=false">取消</el-button><el-button type="primary" :loading="devecoInstalling" @click="handleDevecoPrimaryAction">{{ devecoCliInstalled ? '配置并启用' : '安装 DevEco CLI' }}</el-button></template>
    </el-dialog>

    <el-dialog v-model="androidDialogVisible" title="配置 Android Studio IDE MCP" width="640px" class="quick-setup-dialog">
      <p class="dialog-subtitle">将当前 Android Studio 工程的 IDE 能力提供给所选 Agent。</p>

      <div v-if="!androidStatus.running" class="compatibility-card">
        <span class="compatibility-icon"><el-icon><WarningFilled /></el-icon></span>
        <div class="compatibility-copy"><strong>尚未验证到外部 IDE MCP 服务</strong><p>{{ androidStatus.detail || '正在检查 Android Studio 的本机服务地址…' }}</p></div>
        <el-button text type="warning" :loading="androidInstalling" @click="detectAndroidStudioMcp">重新检测</el-button>
      </div>

      <section class="setup-section">
        <div class="section-heading"><strong>IDE 服务连接</strong><span>自动发现 /sse、/mcp 和 /stream</span></div>
        <p class="android-connection-help">AI → MCP Servers / Use MCP 是 IDE 内部 Agent 的客户端设置，不会开启外部 IDE 服务。需要兼容当前 IDE 的 MCP 服务端，并使用其提供的连接地址；内部会话服务不能直接替代。</p>
        <el-form label-position="top">
          <el-form-item label="服务端提供的本机 MCP 地址">
            <el-input v-model="androidConnection.endpoint" :disabled="androidInstalling" placeholder="http://127.0.0.1:端口/mcp" @input="invalidateAndroidConnection"/>
          </el-form-item>
          <el-form-item label="连接协议">
            <el-radio-group v-model="androidConnection.transport" :disabled="androidInstalling" @change="invalidateAndroidConnection">
              <el-radio-button value="streamable-http">Streamable HTTP</el-radio-button>
              <el-radio-button value="sse">SSE</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-button :loading="androidInstalling" :disabled="!androidConnection.endpoint.trim()" @click="verifyAndroidStudioMcp">验证地址</el-button>
        </el-form>
        <details v-if="androidStatus.diagnostics?.length" class="android-diagnostics">
          <summary>查看检测详情</summary>
          <ul><li v-for="detail in androidStatus.diagnostics" :key="detail">{{ detail }}</li></ul>
        </details>
      </section>

      <section class="setup-section">
        <div class="section-heading"><strong>目标 Agent</strong><span>选择要写入 MCP 配置的客户端</span></div>
        <el-radio-group v-model="androidForm.agent" class="agent-options">
          <el-radio v-for="agent in agentTargets" :key="agent.id" :value="agent.id" border :disabled="!agent.installed">
            <span class="agent-name">{{ agent.name }}</span><span class="agent-status" :class="{ offline: !agent.installed }"><i/>{{ agent.installed ? '本机可用' : '本机未找到' }}</span>
          </el-radio>
        </el-radio-group>
      </section>

      <section class="setup-section">
        <div class="section-heading"><strong>生效范围</strong><span>{{ androidForm.scope === 'project' ? '仅影响所选项目' : '适用于该 Agent 的所有项目' }}</span></div>
        <el-radio-group v-model="androidForm.scope" class="scope-options">
          <el-radio-button value="project">项目级 <small>推荐</small></el-radio-button>
          <el-radio-button value="global">全局</el-radio-button>
        </el-radio-group>
        <div v-if="androidForm.scope === 'project'" class="project-picker">
          <el-select v-model="androidForm.projectPath" filterable placeholder="选择 Android 项目" style="width:100%">
            <el-option v-for="project in androidProjectOptions" :key="project.id" :label="project.name" :value="project.path"><span>{{ project.name }}</span><span class="project-path">{{ project.path }}</span></el-option>
          </el-select>
          <div v-if="!androidProjectOptions.length" class="field-hint">工程管理中暂无 Android 项目，请先导入项目。</div>
        </div>
      </section>

      <div class="setup-summary android-summary"><span><small>验证通过的 IDE 服务</small><code>{{ androidStatus.endpoint || '未验证' }}</code></span><span><small>协议握手</small><code :class="{ 'status-offline': !androidStatus.running }">{{ androidStatus.running ? '已通过' : '未通过' }}</code></span><span><small>保存策略</small><code>验证后固定</code></span></div>

      <section class="tool-section">
        <div class="section-heading"><strong>IDE 工具示例</strong><span>以下为模板示例，实际工具由连接的服务端决定</span></div>
        <div class="android-tools">
          <span v-for="tool in androidTools" :key="tool.name"><code>{{ tool.name }}</code><small>{{ tool.description }}</small></span>
        </div>
      </section>
      <template #footer><el-button @click="androidDialogVisible=false">取消</el-button><el-button type="primary" :loading="androidInstalling" :disabled="androidInstalling || !androidStatus.running" @click="installAndroidStudio">配置并启用</el-button></template>
    </el-dialog>

    <el-dialog v-model="homegraphDialogVisible" title="配置 HomeGraph MCP" width="640px" class="quick-setup-dialog">
      <p class="dialog-subtitle">将 HomeGraph 代码图谱工具提供给所选 Agent。工程索引在工程管理中维护。</p>

      <div v-if="!homegraphStatus.installed" class="compatibility-card missing-cli-card">
        <span class="compatibility-icon"><el-icon><WarningFilled /></el-icon></span>
        <div class="compatibility-copy"><strong>未安装 HomeGraph CLI</strong><p>需要先安装本地索引和 MCP 服务程序。</p></div>
      </div>
      <div v-else-if="!homegraphStatus.compatible" class="compatibility-card">
        <span class="compatibility-icon"><el-icon><WarningFilled /></el-icon></span>
        <div class="compatibility-copy"><strong>HomeGraph CLI 版本过低</strong><p>当前 {{ homegraphStatus.version || '未知' }}，建议升级到 1.4.0 或更高版本。</p></div>
        <el-button type="warning" plain size="small" :loading="homegraphInstalling" @click="installMissingHomeGraph">立即升级</el-button>
      </div>

      <section class="setup-section">
        <div class="section-heading"><strong>目标 Agent</strong><span>选择要写入 MCP 配置的客户端</span></div>
        <el-radio-group v-model="homegraphForm.agent" class="agent-options">
          <el-radio v-for="agent in agentTargets" :key="agent.id" :value="agent.id" border :disabled="!agent.installed">
            <span class="agent-name">{{ agent.name }}</span><span class="agent-status" :class="{ offline: !agent.installed }"><i/>{{ agent.installed ? '本机可用' : '本机未找到' }}</span>
          </el-radio>
        </el-radio-group>
      </section>

      <div class="setup-summary"><span><small>MCP 启动</small><code>homegraph serve --mcp</code></span><span><small>CLI 版本</small><code>{{ homegraphStatus.version || '未安装' }}</code></span><span><small>配置范围</small><code>Agent 全局</code></span></div>

      <section class="tool-section">
        <div class="section-heading"><strong>代码图谱工具</strong><span>调用时由迁移任务携带 Android 工程路径</span></div>
        <div class="android-tools">
          <span v-for="tool in homegraphTools" :key="tool.name"><code>{{ tool.name }}</code><small>{{ tool.description }}</small></span>
        </div>
      </section>
      <template #footer><el-button @click="homegraphDialogVisible=false">取消</el-button><el-button type="primary" :loading="homegraphInstalling" :disabled="homegraphStatus.installed && !homegraphStatus.compatible" @click="handleHomeGraphPrimaryAction">{{ !homegraphStatus.installed ? '安装 HomeGraph CLI' : !homegraphStatus.compatible ? '请先升级' : '配置并启用' }}</el-button></template>
    </el-dialog>

    <el-dialog
      v-model="importDialogVisible"
      width="720px"
      class="import-json-dialog"
      align-center
      destroy-on-close
    >
      <template #header>
        <div class="import-dialog-header">
          <span class="import-dialog-icon"><el-icon><Upload /></el-icon></span>
          <div>
            <h3>通过 JSON 导入 MCP</h3>
            <p>粘贴已有配置，一次创建多个 MCP 实例</p>
          </div>
        </div>
      </template>

      <div class="format-strip">
        <span>支持格式</span>
        <code>mcpServers</code>
        <code>OpenCode / DevEco mcp</code>
        <code>服务映射</code>
      </div>

      <div class="import-section">
        <div class="import-section-head">
          <div><strong>MCP 配置</strong><span>JSON</span></div>
          <small>支持 stdio、SSE 与 Streamable HTTP</small>
        </div>
        <el-input
          v-model="importText"
          class="json-import-editor"
          type="textarea"
          :rows="10"
          resize="none"
          spellcheck="false"
          placeholder='{"mcpServers":{"my-server":{"command":"npx","args":["-y","package"]}}}'
        />
      </div>

      <div class="import-options">
        <div class="import-option-card">
          <div class="option-copy">
            <strong>作用域</strong>
            <span>导入后应用到哪里</span>
          </div>
          <el-select v-model="importScope" class="option-control">
            <el-option label="全局" value="global"/>
            <el-option label="项目" value="project"/>
            <el-option label="场景" value="scenario"/>
          </el-select>
        </div>
        <div class="import-option-card">
          <div class="option-copy">
            <strong>同名实例</strong>
            <span>{{ importOverwrite ? '使用导入配置覆盖' : '保留现有配置并跳过' }}</span>
          </div>
          <el-switch
            v-model="importOverwrite"
            class="option-control overwrite-switch"
            inline-prompt
            active-text="覆盖"
            inactive-text="跳过"
            style="--el-switch-on-color:#2563eb;--el-switch-off-color:#94a3b8"
          />
        </div>
      </div>

      <el-alert
        class="import-alert"
        title="环境变量会安全保存在本机，接口返回时自动隐藏敏感值。"
        type="info"
        :closable="false"
        show-icon
      />
      <template #footer>
        <div class="import-dialog-footer">
          <span>导入前会校验每个服务的命令和 URL</span>
          <div>
            <el-button @click="importDialogVisible=false">取消</el-button>
            <el-button type="primary" :loading="importing" :icon="Upload" @click="importJson">导入 MCP</el-button>
          </div>
        </div>
      </template>
    </el-dialog>

    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑 MCP 实例' : '配置 MCP 实例'" width="640px">
      <el-form label-position="top">
        <div class="form-grid"><el-form-item label="实例名称"><el-input v-model="form.name"/></el-form-item><el-form-item label="作用域"><el-select v-model="form.scope" style="width:100%"><el-option label="全局" value="global"/><el-option label="项目" value="project"/><el-option label="场景" value="scenario"/></el-select></el-form-item></div>
        <el-form-item label="描述"><el-input v-model="form.description"/></el-form-item>
        <el-form-item label="传输方式"><el-radio-group v-model="form.transport"><el-radio-button value="stdio">stdio</el-radio-button><el-radio-button value="sse">SSE</el-radio-button><el-radio-button value="streamable-http">HTTP</el-radio-button></el-radio-group></el-form-item>
        <template v-if="form.transport === 'stdio'"><el-form-item label="启动命令"><el-input v-model="form.command" placeholder="node / npx / executable"/></el-form-item><el-form-item label="参数（每行一个）"><el-input v-model="form.argsText" type="textarea" :rows="3"/></el-form-item></template>
        <el-form-item v-else label="服务 URL"><el-input v-model="form.url" placeholder="http://127.0.0.1:3000/mcp"/></el-form-item>
        <el-form-item label="环境变量"><div class="env-list"><div v-for="(row,index) in envRows" :key="index" class="env-row"><el-input v-model="row.key" placeholder="KEY"/><el-input v-model="row.value" type="password" show-password placeholder="VALUE"/><el-button :icon="Delete" @click="envRows.splice(index,1)"/></div><el-button text type="primary" :icon="Plus" @click="envRows.push({key:'',value:''})">添加环境变量</el-button></div></el-form-item>
        <el-alert :icon="Warning" title="密钥仅保存在本机配置中，接口返回时会自动掩码。" type="info" :closable="false" show-icon/>
      </el-form>
      <template #footer><el-button @click="dialogVisible=false">取消</el-button><el-button type="primary" @click="saveInstance">保存</el-button></template>
    </el-dialog>
  </div>
</template>

<style scoped>
.android-connection-help,.android-diagnostics{font-size:12px;line-height:1.6;color:var(--text-secondary)}.android-diagnostics{margin-top:12px;overflow-wrap:anywhere}.android-summary code{white-space:normal;overflow-wrap:anywhere}
.page{padding:28px 32px;min-height:100%;background:var(--bg-page)}.header{display:flex;justify-content:space-between;align-items:center;margin-bottom:22px}.header-actions{display:flex;gap:10px}.header h1{font-size:24px;margin:0;color:var(--text-primary)}.header p,.binding-head p{margin:6px 0 0;color:var(--text-muted);font-size:13px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:20px}.stat{background:white;border:1px solid var(--border-subtle);border-radius:10px;padding:16px 18px;display:flex;justify-content:space-between;align-items:center}.stat span{font-size:13px;color:var(--text-muted)}.stat strong{font-size:22px}.green{color:var(--accent-green)}.tabs{background:white;border:1px solid var(--border-subtle);border-radius:10px;padding:0 20px 22px}.card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}.template-card{border:1px solid var(--border-subtle);border-radius:9px;padding:17px;display:flex;flex-direction:column;min-height:195px}.card-top{display:flex;justify-content:space-between}.template-icon{font-size:25px}.template-card h3{margin:13px 0 6px;font-size:15px}.template-card p{font-size:12px;color:var(--text-secondary);line-height:1.5;flex:1}.meta{display:flex;gap:12px;color:var(--text-muted);font-size:11px;margin-bottom:13px}.instance-list{display:flex;flex-direction:column;gap:10px}.instance-row{display:flex;align-items:center;border:1px solid var(--border-subtle);border-radius:9px;padding:14px}.instance-icon{width:38px;height:38px;border-radius:9px;background:var(--bg-active);color:var(--accent-blue);display:flex;align-items:center;justify-content:center;margin-right:13px}.instance-main{flex:1;min-width:0}.instance-title{display:flex;align-items:center;gap:8px}.instance-main p{margin:5px 0;color:var(--text-secondary);font-size:12px}.instance-main code{font-size:11px;color:var(--text-muted)}.instance-actions{display:flex;align-items:center;gap:8px}.binding-panel{border:1px solid var(--border-subtle);border-radius:9px}.binding-head,.binding-row{display:flex;align-items:center;justify-content:space-between;padding:16px 18px}.binding-head{background:var(--bg-hover);border-bottom:1px solid var(--border-subtle)}.binding-head h3{margin:0;font-size:15px}.binding-row{border-bottom:1px solid var(--border-subtle)}.binding-row:last-child{border-bottom:0}.binding-row p{margin:4px 0 0;font-size:11px;color:var(--text-muted)}.form-grid{display:grid;grid-template-columns:2fr 1fr;gap:14px}.env-list{width:100%}.env-row{display:grid;grid-template-columns:1fr 1.5fr auto;gap:8px;margin-bottom:8px}
.dialog-subtitle{margin:-8px 0 18px;color:var(--text-muted);font-size:13px}.compatibility-card{display:flex;align-items:center;gap:12px;padding:12px 14px;margin-bottom:20px;border:1px solid #f3d2a6;background:#fff9f0;border-radius:10px}.compatibility-icon{width:32px;height:32px;flex:0 0 32px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:#fff0d6;color:#d97706;font-size:17px}.compatibility-copy{flex:1;min-width:0}.compatibility-copy strong{display:block;font-size:14px;color:#7c4a03;margin-bottom:3px}.compatibility-copy p{margin:0;color:#8a6330;font-size:12px;line-height:1.5}.compatibility-card a{flex:none;color:#b86400;font-size:12px;text-decoration:none;font-weight:600}.compatibility-card a:hover{text-decoration:underline}.setup-section{margin-bottom:20px}.section-heading{display:flex;align-items:baseline;gap:10px;margin-bottom:10px}.section-heading strong{font-size:14px;color:var(--text-primary)}.section-heading span{font-size:12px;color:var(--text-muted)}.agent-options{display:grid;grid-template-columns:1fr 1fr;width:100%;gap:10px}.agent-options :deep(.el-radio){margin:0;height:50px;padding:0 14px;border-radius:9px}.agent-options :deep(.el-radio__label){display:flex;align-items:center;justify-content:space-between;width:100%;padding-left:10px}.agent-name{font-weight:600}.agent-status{display:inline-flex;align-items:center;gap:5px;font-size:11px;color:#40916c}.agent-status i{width:6px;height:6px;border-radius:50%;background:#52b788}.agent-status.offline{color:var(--text-muted)}.agent-status.offline i{background:#b5b8bf}.scope-options :deep(.el-radio-button__inner){padding:9px 18px}.scope-options small{margin-left:4px;font-size:10px;opacity:.8}.project-picker{margin-top:10px}.project-path{float:right;margin-left:18px;color:var(--text-muted);font-size:11px}.field-hint{font-size:12px;color:var(--text-muted);margin-top:6px}.setup-summary{display:grid;grid-template-columns:1.5fr .8fr 1fr;gap:0;background:#f7f8fa;border:1px solid var(--border-subtle);border-radius:9px;padding:11px 14px}.setup-summary span{display:flex;flex-direction:column;gap:4px;padding:0 13px;border-right:1px solid var(--border-subtle)}.setup-summary span:first-child{padding-left:0}.setup-summary span:last-child{border-right:0;padding-right:0}.setup-summary small{font-size:10px;color:var(--text-muted)}.setup-summary code{font-size:11px;color:var(--text-primary);white-space:nowrap}.health-error{color:var(--el-color-danger)!important;white-space:normal;max-width:760px}
.tool-section{margin:18px 0 0}.tool-row{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:10px 0;border-top:1px solid var(--border-subtle);border-bottom:1px solid var(--border-subtle)}.tool-row>div{display:flex;align-items:center;gap:10px;min-width:0}.tool-row code{font-size:12px;font-weight:600;color:var(--text-primary)}.tool-row span{font-size:12px;color:var(--text-secondary)}.tool-row small{flex:none;font-size:10px;color:var(--text-muted)}
.android-summary{grid-template-columns:1.6fr .7fr 1fr}.status-offline{color:var(--el-color-warning)!important}.android-tools{display:grid;grid-template-columns:1fr 1fr;border-top:1px solid var(--border-subtle)}.android-tools>span{display:flex;flex-direction:column;gap:3px;padding:9px 10px;border-bottom:1px solid var(--border-subtle)}.android-tools>span:nth-child(odd){padding-left:0;border-right:1px solid var(--border-subtle)}.android-tools code{font-size:11px;color:var(--text-primary)}.android-tools small{font-size:10px;color:var(--text-muted)}
.import-dialog-header{display:flex;align-items:center;gap:12px}.import-dialog-icon{width:38px;height:38px;border-radius:10px;display:flex;align-items:center;justify-content:center;background:#eaf3ff;color:#2563eb;font-size:18px}.import-dialog-header h3{margin:0;color:var(--text-primary);font-size:18px;line-height:1.35}.import-dialog-header p{margin:3px 0 0;color:var(--text-muted);font-size:12px}.format-strip{display:flex;align-items:center;gap:7px;margin-bottom:16px;padding:9px 11px;border:1px solid #e5eaf1;border-radius:9px;background:#f8fafc}.format-strip span{margin-right:2px;color:#64748b;font-size:11px}.format-strip code{padding:3px 7px;border:1px solid #dbe5f0;border-radius:5px;background:white;color:#475569;font-size:10px}.import-section{margin-bottom:14px}.import-section-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:8px}.import-section-head>div{display:flex;align-items:center;gap:7px}.import-section-head strong{font-size:13px;color:var(--text-primary)}.import-section-head span{padding:2px 6px;border-radius:4px;background:#eef2ff;color:#4f46e5;font-size:9px;font-weight:700;letter-spacing:.05em}.import-section-head small{color:var(--text-muted);font-size:10px}.json-import-editor :deep(textarea){padding:13px 14px;border:0;background:#111827;color:#d7e1ee;box-shadow:inset 0 0 0 1px #273548;font-family:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;font-size:11px;line-height:1.55;tab-size:2}.json-import-editor :deep(textarea:focus){box-shadow:inset 0 0 0 1px #3b82f6}.import-options{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:12px}.import-option-card{min-height:64px;display:flex;align-items:center;justify-content:space-between;gap:16px;padding:11px 13px;border:1px solid #e5eaf1;border-radius:9px;background:#fbfcfe}.option-copy{display:flex;min-width:0;flex-direction:column;gap:3px}.option-copy strong{color:var(--text-primary);font-size:12px}.option-copy span{overflow:hidden;color:var(--text-muted);font-size:10px;white-space:nowrap;text-overflow:ellipsis}.option-control{width:104px;flex:0 0 104px}.overwrite-switch{width:auto;flex-basis:auto}.import-alert{margin-top:0}.import-dialog-footer{width:100%;display:flex;align-items:center;justify-content:space-between}.import-dialog-footer>span{color:var(--text-muted);font-size:10px}
:global(.import-json-dialog){border-radius:14px;overflow:hidden;box-shadow:0 24px 70px rgba(15,23,42,.24)}:global(.import-json-dialog .el-dialog__header){padding:18px 22px 14px;margin:0;border-bottom:1px solid #edf0f4}:global(.import-json-dialog .el-dialog__headerbtn){top:15px;right:17px;width:32px;height:32px}:global(.import-json-dialog .el-dialog__body){padding:16px 22px 14px}:global(.import-json-dialog .el-dialog__footer){padding:13px 22px;border-top:1px solid #edf0f4;background:#fbfcfe}
</style>
