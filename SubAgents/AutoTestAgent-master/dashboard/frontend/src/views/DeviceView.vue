<template>
  <div class="device-page">
    <div class="page-header">
      <div class="header-left">
        <h1 class="page-title">设备管理</h1>
        <span class="count-tag">{{ deviceStore.devices.length }} devices</span>
      </div>
      <div class="header-right">
        <UiButton class="refresh-btn" :loading="deviceStore.loading" @click="fetchDevices">
          <svg width="15" height="15" viewBox="0 0 15 15" fill="none"><path d="M1.5 7.5a6 6 0 0 1 10.2-4.3M13.5 7.5a6 6 0 0 1-10.2 4.3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><path d="M11.7 1v2.2H9.5M3.3 14v-2.2h2.2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </UiButton>
      </div>
    </div>

    <div class="hdc-status" :class="deviceStore.hdcAvailable ? 'hdc-ok' : 'hdc-warn'">
      <span class="hdc-dot"></span>
      <span>HDC 工具: {{ deviceStore.hdcAvailable ? '可用' : '不可用' }}</span>
      <span v-if="deviceStore.hdcDetail && !deviceStore.hdcAvailable" class="hdc-detail">{{ deviceStore.hdcDetail }}</span>
    </div>

    <div v-if="deviceStore.loading && deviceStore.devices.length === 0" class="loading-state">
      <div class="loading-spinner"></div>
      <p>检测设备中...</p>
    </div>

    <div v-else-if="deviceStore.devices.length > 0" class="device-grid">
      <div v-for="d in deviceStore.devices" :key="d.device_sn" :class="['device-card', { 'is-current': d.is_current, 'is-offline': d.status === 'offline' }]">
        <div class="dc-top">
          <div class="dc-icon" :class="`dc-icon-${d.status}`">
            <svg width="22" height="22" viewBox="0 0 22 22" fill="none"><rect x="5" y="1" width="12" height="20" rx="2.5" stroke="currentColor" stroke-width="1.5"/><path d="M9 18h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
          </div>
          <div class="dc-info">
            <h3 class="dc-sn">{{ d.device_sn }}</h3>
            <span class="dc-model" v-if="d.model">{{ d.model }}</span>
          </div>
          <span :class="['dc-badge', `badge-${d.status}`]">
            {{ d.status === 'online' ? '在线' : d.status === 'offline' ? '离线' : '未知' }}
          </span>
        </div>

        <div class="dc-details">
          <div class="dc-row" v-if="d.ip">
            <span class="dc-label">IP</span>
            <span class="dc-val">{{ d.ip }}:{{ d.port }}</span>
          </div>
          <div class="dc-row" v-if="d.detail">
            <span class="dc-label">状态</span>
            <span class="dc-val dc-warn">{{ d.detail }}</span>
          </div>
        </div>

        <div class="dc-actions">
          <UiButton
            v-if="!d.is_current && d.status === 'online'"
            type="primary"
            size="small"
            :loading="selecting === d.device_sn"
            @click="doSelect(d.device_sn)"
          >
            切换到此设备
          </UiButton>
          <span v-else-if="d.is_current" class="dc-current-label">当前设备</span>
          <span v-else class="dc-current-label dc-offline-label">不可用</span>
        </div>
      </div>
    </div>

    <div v-else class="empty-state">
      <div class="empty-icon">
        <svg width="28" height="28" viewBox="0 0 22 22" fill="none"><rect x="5" y="1" width="12" height="20" rx="2.5" stroke="currentColor" stroke-width="1.5"/><path d="M9 18h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      </div>
      <p class="empty-title">未检测到设备</p>
      <p class="empty-desc">请确保 HDC 工具已安装且设备已连接</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { UiButton, Toast } from '@/ui'
import { useDeviceStore } from '@/composables/useDeviceStore'

const deviceStore = useDeviceStore()
const selecting = ref<string | null>(null)

async function fetchDevices() {
  try {
    await deviceStore.fetchDevices()
  } catch (err) {
    console.error('加载设备列表失败:', err)
    Toast.error('加载设备列表失败')
  }
}

async function doSelect(sn: string) {
  selecting.value = sn
  try {
    await deviceStore.selectDevice(sn)
    Toast.success(`已切换到设备 ${sn}`)
  } catch (err: any) {
    Toast.error(err?.response?.data?.detail || '切换设备失败')
  } finally {
    selecting.value = null
  }
}

onMounted(() => fetchDevices())
</script>

<style>
.device-page { padding: 28px 32px; min-height: 100vh; animation: fadeInPage 0.3s ease; }
.device-page .page-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
.device-page .header-left { display: flex; align-items: baseline; gap: 12px; }
.device-page .header-right { display: flex; align-items: center; gap: 10px; }
.device-page .page-title { font-size: 22px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.5px; }
.device-page .count-tag { font-size: 14px; color: var(--text-muted); background: var(--hover-bg); padding: 3px 10px; border-radius: 20px; }
.device-page .refresh-btn { width: 34px; height: 34px; padding: 0; display: flex; align-items: center; justify-content: center; border-color: var(--border-subtle); background: var(--card-bg); border-radius: 8px; color: var(--text-muted); transition: all 0.2s; }
.device-page .refresh-btn:hover { border-color: var(--accent); color: var(--accent); }

.hdc-status { display: inline-flex; align-items: center; gap: 8px; padding: 8px 16px; border-radius: 8px; font-size: 13px; font-weight: 600; margin-bottom: 20px; }
.hdc-ok { background: rgba(45, 164, 78, 0.08); color: var(--success); }
.hdc-warn { background: rgba(212, 167, 44, 0.08); color: var(--warning); }
.hdc-dot { width: 8px; height: 8px; border-radius: 50%; }
.hdc-ok .hdc-dot { background: var(--success); box-shadow: 0 0 6px var(--success); }
.hdc-warn .hdc-dot { background: var(--warning); }
.hdc-detail { font-weight: 400; font-size: 12px; margin-left: 8px; opacity: 0.85; }

.device-page .loading-state { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 100px 0; color: var(--text-muted); gap: 14px; }
.device-page .loading-spinner { width: 28px; height: 28px; border: 3px solid var(--border-subtle); border-top-color: var(--accent); border-radius: 50%; animation: spin 0.7s linear infinite; }

.device-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
.device-card { background: var(--card-bg); border: 1px solid var(--border-subtle); border-radius: 14px; padding: 20px; display: flex; flex-direction: column; gap: 16px; transition: all 0.2s; }
.device-card:hover { box-shadow: 0 4px 16px rgba(0,0,0,0.06); }
.device-card.is-current { border-color: var(--accent); box-shadow: 0 0 0 2px var(--accent-soft); }
.device-card.is-offline { opacity: 0.6; }

.dc-top { display: flex; align-items: center; gap: 14px; }
.dc-icon { width: 44px; height: 44px; border-radius: 12px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }
.dc-icon-online { background: rgba(45, 164, 78, 0.1); color: var(--success); }
.dc-icon-offline { background: rgba(207, 34, 46, 0.1); color: var(--danger); }
.dc-icon-unknown { background: var(--hover-bg); color: var(--text-muted); }
.dc-info { flex: 1; min-width: 0; }
.dc-sn { font-size: 16px; font-weight: 700; color: var(--text-primary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dc-model { font-size: 13px; color: var(--text-muted); }
.dc-badge { font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 20px; flex-shrink: 0; }
.badge-online { background: rgba(45, 164, 78, 0.1); color: var(--success); }
.badge-offline { background: rgba(207, 34, 46, 0.1); color: var(--danger); }
.badge-unknown { background: var(--hover-bg); color: var(--text-muted); }

.dc-details { display: flex; flex-direction: column; gap: 6px; }
.dc-row { display: flex; align-items: center; gap: 10px; font-size: 13px; }
.dc-label { color: var(--text-muted); width: 40px; flex-shrink: 0; }
.dc-val { color: var(--text-primary); font-family: var(--font-mono); font-size: 13px; }
.dc-warn { color: var(--warning); }

.dc-actions { display: flex; align-items: center; padding-top: 12px; border-top: 1px solid var(--border-subtle); }
.dc-current-label { font-size: 13px; font-weight: 600; color: var(--accent); }
.dc-offline-label { color: var(--text-muted); }

.device-page .empty-state { padding: 80px 32px; text-align: center; }
.device-page .empty-icon { width: 60px; height: 60px; border-radius: 16px; background: var(--accent-soft); color: var(--accent); display: flex; align-items: center; justify-content: center; margin: 0 auto 20px; }
.device-page .empty-title { font-size: 16px; font-weight: 600; color: var(--text-primary); margin-bottom: 6px; }
.device-page .empty-desc { font-size: 14px; color: var(--text-muted); }
</style>
