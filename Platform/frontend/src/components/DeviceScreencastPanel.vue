<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { ElSelect, ElOption, ElTag, ElEmpty } from 'element-plus'
import { getDevices, createScreencastWsUrl, type DeviceInfo } from '../api'

const props = defineProps<{ expanded: boolean }>()
const emit = defineEmits<{ (e: 'update:expanded', val: boolean): void }>()

const expandedRef = computed({
  get: () => props.expanded,
  set: (v) => emit('update:expanded', v)
})

const devices = ref<DeviceInfo[]>([])
const loading = ref(false)
const selectedDevice = ref<string | null>(null)
const hdcAvailable = ref(false)
const hdcDetail = ref('')

const canvasARef = ref<HTMLCanvasElement | null>(null)
const canvasBRef = ref<HTMLCanvasElement | null>(null)
const activeLayer = ref<'A' | 'B'>('A')
const hasFrame = ref(false)
const wsConnected = ref(false)
const wsError = ref('')
const displayFps = ref(0)
let ws: WebSocket | null = null
let currentBitmap: ImageBitmap | null = null
let fpsFrameCount = 0
let fpsStartTime = 0

async function fetchDevices() {
  loading.value = true
  try {
    const res = await getDevices()
    devices.value = res.data.devices
    hdcAvailable.value = res.data.hdc_available
    hdcDetail.value = res.data.hdc_detail || ''
    if (devices.value.length > 0 && !selectedDevice.value) {
      const first = devices.value[0]
      selectedDevice.value = first.device_sn
      nextTick(() => connectWs(first.device_sn))
    }
  } catch (e) {
    console.error(e)
  } finally {
    loading.value = false
  }
}

function drawBitmapToLayer(bitmap: ImageBitmap, layer: 'A' | 'B') {
  const canvas = layer === 'A' ? canvasARef.value : canvasBRef.value
  if (!canvas) return

  if (canvas.width !== bitmap.width || canvas.height !== bitmap.height) {
    canvas.width = bitmap.width
    canvas.height = bitmap.height
  }

  const ctx = canvas.getContext('2d')
  if (ctx) {
    ctx.drawImage(bitmap, 0, 0)
  }
}

function updateFps() {
  fpsFrameCount++
  const now = performance.now()
  if (fpsStartTime === 0) fpsStartTime = now
  const elapsed = now - fpsStartTime
  if (elapsed >= 2000) {
    displayFps.value = Math.round(fpsFrameCount / (elapsed / 1000))
    fpsFrameCount = 0
    fpsStartTime = now
  }
}

function connectWs(deviceSn: string) {
  disconnectWs()
  wsError.value = ''
  hasFrame.value = false
  wsConnected.value = false
  activeLayer.value = 'A'
  fpsFrameCount = 0
  fpsStartTime = 0
  displayFps.value = 0

  const url = createScreencastWsUrl(deviceSn)
  ws = new WebSocket(url)
  ws.binaryType = 'blob'

  ws.onopen = () => {
    wsConnected.value = true
  }

  ws.onmessage = async (event) => {
    if (event.data instanceof Blob) {
      try {
        if (currentBitmap) {
          currentBitmap.close()
          currentBitmap = null
        }
        const bitmap = await createImageBitmap(event.data)
        currentBitmap = bitmap

        const nextLayer = activeLayer.value === 'A' ? 'B' : 'A'
        drawBitmapToLayer(bitmap, nextLayer)
        activeLayer.value = nextLayer
        hasFrame.value = true
        wsError.value = ''
        updateFps()
      } catch {
        try {
          const url = URL.createObjectURL(event.data)
          const img = new Image()
          img.onload = () => {
            const nextLayer = activeLayer.value === 'A' ? 'B' : 'A'
            const canvas = nextLayer === 'A' ? canvasARef.value : canvasBRef.value
            if (canvas) {
              canvas.width = img.naturalWidth
              canvas.height = img.naturalHeight
              const ctx = canvas.getContext('2d')
              ctx?.drawImage(img, 0, 0)
              activeLayer.value = nextLayer
              hasFrame.value = true
              updateFps()
            }
            URL.revokeObjectURL(url)
          }
          img.src = url
          wsError.value = ''
        } catch { }
      }
    } else if (typeof event.data === 'string') {
      try {
        const msg = JSON.parse(event.data)
        if (msg.type === 'error') {
          wsError.value = msg.message
        } else if (msg.type === 'fatal_error') {
          wsError.value = msg.message
          disconnectWs()
        }
      } catch { }
    }
  }

  ws.onerror = () => {
    wsError.value = 'WebSocket 连接失败'
    wsConnected.value = false
  }

  ws.onclose = () => {
    wsConnected.value = false
  }
}

function disconnectWs() {
  if (ws) {
    ws.close()
    ws = null
  }
  wsConnected.value = false
  if (currentBitmap) {
    currentBitmap.close()
    currentBitmap = null
  }
  hasFrame.value = false
}

function onDeviceChange(sn: string) {
  selectedDevice.value = sn
  if (sn) {
    nextTick(() => connectWs(sn))
  } else {
    disconnectWs()
  }
}

function displayModel(model: string | undefined, fallback: string): string {
  if (!model || model.includes('inaccessible') || model.includes('not found')) return fallback
  return model
}

watch(expandedRef, (val) => {
  if (val) {
    if (devices.value.length === 0 && !loading.value) {
      fetchDevices()
    } else if (selectedDevice.value && !wsConnected.value) {
      nextTick(() => connectWs(selectedDevice.value!))
    }
  } else {
    disconnectWs()
  }
}, { immediate: true })

onBeforeUnmount(() => {
  disconnectWs()
})
</script>

<template>
  <div class="screencast-panel" :class="{ collapsed: !expandedRef }">
    <div class="panel-header" @click="expandedRef = !expandedRef">
      <span class="panel-title">
        <span class="panel-icon">📱</span>
        远程真机投屏
      </span>
      <span class="expand-icon">{{ expandedRef ? '▾' : '▸' }}</span>
    </div>

    <div v-if="expandedRef" class="panel-body">
      <div v-if="loading" class="panel-loading">
        <span class="text-xs text-gray-500">正在检测设备...</span>
      </div>
      <div v-else-if="!hdcAvailable" class="panel-empty">
        <p class="empty-text error">HDC 工具不可用</p>
        <p class="empty-sub">{{ hdcDetail || '请确保已安装 HarmonyOS SDK' }}</p>
      </div>
      <div v-else-if="devices.length === 0" class="panel-empty">
        <p class="empty-text">未检测到设备</p>
        <p class="empty-sub">请确保鸿蒙手机已连接</p>
      </div>
      <div v-else class="screencast-content">
        <div class="device-selector">
          <el-select
            :model-value="selectedDevice"
            @update:model-value="onDeviceChange"
            placeholder="选择设备"
            size="small"
            class="device-select"
          >
            <el-option
              v-for="device in devices"
              :key="device.device_sn"
              :label="displayModel(device.model, device.device_sn)"
              :value="device.device_sn"
            >
              <span style="float: left">{{ displayModel(device.model, device.device_sn) }}</span>
              <span style="float: right; font-size: 11px; opacity: 0.6">{{ device.status === 'online' ? '在线' : '离线' }}</span>
            </el-option>
          </el-select>
          <el-tag v-if="selectedDevice" :type="wsConnected ? 'success' : 'danger'" size="small" effect="plain">
            {{ wsConnected ? '已连接' : '未连接' }}
          </el-tag>
        </div>

        <div v-if="selectedDevice" class="screencast-viewport">
          <canvas
            ref="canvasARef"
            :class="['screencast-canvas', activeLayer === 'A' ? 'layer-active' : 'layer-hidden']"
          />
          <canvas
            ref="canvasBRef"
            :class="['screencast-canvas', activeLayer === 'B' ? 'layer-active' : 'layer-hidden']"
          />
          <div v-if="!hasFrame" class="screencast-placeholder">
            <span class="placeholder-text">{{ wsError || (wsConnected ? '初始化中...' : '正在连接...') }}</span>
          </div>
          <div v-if="hasFrame && displayFps > 0" class="fps-badge">{{ displayFps }} FPS</div>
        </div>
        <div v-else class="screencast-idle">
          <span class="idle-text">请选择设备开始投屏</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.screencast-panel {
  background: var(--bg-card, #fff);
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.screencast-panel.collapsed {
  flex: 0 0 auto;
}

.screencast-panel:not(.collapsed) {
  min-height: 0;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  cursor: pointer;
  user-select: none;
  transition: background 0.15s;
  background: var(--bg-page, #f9fafb);
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
}

.panel-header:hover {
  background: rgba(79, 110, 255, 0.04);
}

.panel-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-primary, #111827);
}

.panel-icon {
  font-size: 14px;
}

.expand-icon {
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
}

.panel-body {
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.panel-loading,
.panel-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 20px 0;
  text-align: center;
}

.empty-text {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary, #6b7280);
  margin-bottom: 4px;
}

.empty-text.error {
  color: #ef4444;
}

.empty-sub {
  font-size: 11px;
  color: var(--text-muted, #9ca3af);
}

.screencast-content {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-height: 0;
  flex: 1;
}

.device-selector {
  display: flex;
  align-items: center;
  gap: 6px;
}

.device-select {
  flex: 1;
}

.screencast-viewport {
  position: relative;
  background: #1e1e2e;
  border-radius: 6px;
  overflow: hidden;
  min-height: 180px;
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.screencast-canvas {
  position: absolute;
  top: 0;
  left: 0;
  width: 100%;
  height: 100%;
  user-select: none;
  object-fit: contain;
  will-change: contents;
}

.layer-active {
  z-index: 2;
  visibility: visible;
}

.layer-hidden {
  z-index: 1;
  visibility: hidden;
}

.screencast-placeholder {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.placeholder-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
}

.fps-badge {
  position: absolute;
  top: 6px;
  right: 6px;
  font-size: 10px;
  font-family: 'JetBrains Mono', monospace;
  color: rgba(255, 255, 255, 0.6);
  background: rgba(0, 0, 0, 0.4);
  padding: 1px 6px;
  border-radius: 3px;
  z-index: 3;
}

.screencast-idle {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 120px;
  background: #1e1e2e;
  border-radius: 6px;
}

.idle-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.3);
}
</style>
