<template>
  <div class="app-shell">
    <div v-show="!hideSidebar" class="sidebar-panel">
      <div class="brand-area">
        <div class="brand-mark">AT</div>
        <span class="brand-text">AutoTest</span>
      </div>
      <nav class="sidebar-menu">
        <router-link to="/home" :class="['nav-item', { 'is-active': isActive('/home') }]">
          <IconHome :size="18" />
          <span>首页</span>
        </router-link>
        <router-link to="/tasks" :class="['nav-item', { 'is-active': isActive('/tasks') }]">
          <IconDocument :size="18" />
          <span>任务管理</span>
        </router-link>
        <router-link to="/cases" :class="['nav-item', { 'is-active': isActive('/cases') }]">
          <IconFolder :size="18" />
          <span>测试用例</span>
        </router-link>
        <router-link to="/plans" :class="['nav-item', { 'is-active': isActive('/plans') }]">
          <IconList :size="18" />
          <span>执行计划</span>
        </router-link>
        <router-link to="/analytics" :class="['nav-item', { 'is-active': isActive('/analytics') }]">
          <IconChart :size="18" />
          <span>数据分析</span>
        </router-link>
        <router-link to="/sessions" :class="['nav-item', { 'is-active': isActive('/sessions') }]">
          <IconChat :size="18" />
          <span>调试会话</span>
        </router-link>
        <router-link to="/devices" :class="['nav-item', { 'is-active': isActive('/devices') }]">
          <IconMonitor :size="18" />
          <span>设备管理</span>
        </router-link>
        <router-link to="/prompts" :class="['nav-item', { 'is-active': isActive('/prompts') }]">
          <IconPrompt :size="18" />
          <span>Prompt管理</span>
        </router-link>
        <router-link to="/api-test" :class="['nav-item', { 'is-active': isActive('/api-test') }]">
          <IconApi :size="18" />
          <span>API测试</span>
        </router-link>
        <router-link to="/config" :class="['nav-item', { 'is-active': isActive('/config') }]">
          <IconSetting :size="18" />
          <span>系统配置</span>
        </router-link>
      </nav>
      <div class="sidebar-footer">
        <div :class="['sidebar-dot', { 'sidebar-dot-offline': !wsConnected }]"></div>
        <span class="sidebar-status-text">{{ wsConnected ? '实时连接' : '重连中...' }}</span>
      </div>
    </div>
    <div class="main-area">
      <ErrorBoundary>
        <router-view v-slot="{ Component }">
          <transition name="page-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </ErrorBoundary>
    </div>
  </div>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
import { defineComponent, h, computed } from 'vue'
import { IconHome, IconDocument, IconFolder, IconList, IconSetting, IconMonitor, IconChat, IconPrompt, Toast } from '@/ui'
import { useWebSocket } from '@/composables/useWebSocket'

const IconChart = defineComponent({
  name: 'IconChart',
  props: { size: { type: [Number, String], default: 16 } },
  setup(props) {
    return () => h('svg', { width: props.size, height: props.size, viewBox: '0 0 24 24', fill: 'none', innerHTML: '<path d="M4 20h16M4 20V10m4 10V4m4 16v-8m4 8V8m4 12v-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' })
  }
})

const IconApi = defineComponent({
  name: 'IconApi',
  props: { size: { type: [Number, String], default: 16 } },
  setup(props) {
    return () => h('svg', { width: props.size, height: props.size, viewBox: '0 0 24 24', fill: 'none', innerHTML: '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>' })
  }
})

const route = useRoute()
const { connected: wsConnected, on, notify } = useWebSocket()

const hideSidebar = computed(() => !!route.meta.hideSidebar)

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(path + '/')
}

on('task_completed', (d) => {
  Toast.success(`任务完成: ${d.task_name || d.task_id}`)
  notify('任务完成', d.task_name || d.task_id)
})
on('task_failed', (d) => {
  Toast.error(`任务失败: ${d.task_name || d.task_id}`)
  notify('任务失败', `${d.task_name || d.task_id}: ${d.result?.slice(0, 100) || ''}`)
})
on('plan_completed', (d) => {
  Toast.success(`计划完成: ${d.category} (${d.pass_count}/${d.total_cases} 通过)`)
  notify('执行计划完成', `${d.category}: ${d.pass_count}/${d.total_cases} 通过`)
})
on('plan_failed', (d) => {
  Toast.error(`计划失败: ${d.category}`)
  notify('执行计划失败', d.category)
})
on('case_completed', (d) => {
  if (d.status === 'FAIL') {
    Toast.error(`用例失败: ${d.case_name} [${d.exec_index}/${d.total_cases}]`)
  }
})
</script>

<style>
.sidebar-panel {
  background: var(--sidebar-bg);
  border-right: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  width: 180px;
}
.brand-area {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 20px 16px;
  border-bottom: 1px solid var(--border-subtle);
}
.brand-mark {
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: var(--accent);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 14px;
  letter-spacing: -0.5px;
}
.brand-text {
  font-weight: 700;
  font-size: 16px;
  color: var(--text-primary);
  letter-spacing: -0.3px;
}
.sidebar-menu {
  border: none;
  flex: 1;
  background: transparent;
  padding-top: 8px;
  display: flex;
  flex-direction: column;
}
.sidebar-menu .nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  height: 44px;
  line-height: 44px;
  margin: 2px 8px;
  padding: 0 16px;
  border-radius: 8px;
  color: var(--text-muted);
  font-size: 15px;
  transition: all 0.2s ease;
  text-decoration: none;
  cursor: pointer;
}
.sidebar-menu .nav-item:hover {
  background: var(--hover-bg);
  color: var(--text-primary);
}
.sidebar-menu .nav-item.is-active {
  background: var(--accent-soft);
  color: var(--accent);
}
.sidebar-footer {
  padding: 16px;
  border-top: 1px solid var(--border-subtle);
  display: flex;
  align-items: center;
  gap: 8px;
}
.sidebar-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--success);
  box-shadow: 0 0 6px var(--success);
  transition: background 0.3s, box-shadow 0.3s;
}
.sidebar-dot-offline {
  background: var(--warning);
  box-shadow: 0 0 6px var(--warning);
}
.sidebar-status-text {
  font-size: 13px;
  color: var(--text-muted);
}
.app-shell {
  height: 100vh;
  overflow: hidden;
  display: flex;
}
.main-area {
  flex: 1;
  background: var(--bg);
  padding: 0;
  overflow-y: auto;
}
.page-fade-enter-active,
.page-fade-leave-active {
  transition: opacity 0.15s ease;
}
.page-fade-enter-from,
.page-fade-leave-to {
  opacity: 0;
}
</style>
