<script setup lang="ts">
import { ref, watch, onBeforeUnmount, nextTick } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElSelect, ElOption, ElTag, ElButton } from 'element-plus'
import { getDevices, createScreencastWsUrl, type DeviceInfo } from '../api'

const { t } = useI18n()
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
const wsStatus = ref('')
const displayFps = ref(0)
let ws: WebSocket | null = null
let wsDeviceSn: string | null = null
let currentBitmap: ImageBitmap | null = null
let fpsFrameCount = 0
let fpsStartTime = 0

let pendingBlob: Blob | null = null
let rendering = false
let rafId: number | null = null
let refreshTimer: number | null = null
let videoDecoder: any = null
let streamMode: 'h264' | 'jpeg' = 'jpeg'
let videoTimestamp = 0
let waitingForKeyframe = true
let h264BootstrapChunks: Uint8Array[] = []
let decoderFallbackStarted = false

function supportsH264WebCodecs(): boolean {
  return 'VideoDecoder' in window && 'EncodedVideoChunk' in window
}

function isH264Keyframe(data: Uint8Array): boolean {
  for (let i = 0; i + 4 < data.length; i++) {
    let nalOffset = -1
    if (data[i] === 0 && data[i + 1] === 0 && data[i + 2] === 1) nalOffset = i + 3
    if (data[i] === 0 && data[i + 1] === 0 && data[i + 2] === 0 && data[i + 3] === 1) nalOffset = i + 4
    if (nalOffset >= 0 && (data[nalOffset] & 0x1f) === 5) return true
  }
  return false
}

function drawVideoFrame(frame: any) {
  const nextLayer = activeLayer.value === 'A' ? 'B' : 'A'
  const canvas = nextLayer === 'A' ? canvasARef.value : canvasBRef.value
  if (canvas) {
    if (canvas.width !== frame.displayWidth || canvas.height !== frame.displayHeight) {
      canvas.width = frame.displayWidth
      canvas.height = frame.displayHeight
    }
    canvas.getContext('2d')?.drawImage(frame, 0, 0)
    activeLayer.value = nextLayer
    hasFrame.value = true
    updateFps()
  }
  frame.close()
}

function fallbackToJpeg(deviceSn: string) {
  if (decoderFallbackStarted || streamMode === 'jpeg') return
  decoderFallbackStarted = true
  disconnectWs()
  connectWs(deviceSn, 'jpeg')
}

function initVideoDecoder(deviceSn: string, codec: string) {
  const Decoder = (window as any).VideoDecoder
  videoDecoder = new Decoder({
    output: drawVideoFrame,
    error: () => fallbackToJpeg(deviceSn),
  })
  videoDecoder.configure({ codec: codec || 'avc1.42E01E', optimizeForLatency: true })
}

async function decodeH264Blob(blob: Blob, deviceSn: string) {
  if (!videoDecoder || videoDecoder.state === 'closed') return
  const data = new Uint8Array(await blob.arrayBuffer())
  const keyframe = isH264Keyframe(data)
  if (waitingForKeyframe) {
    h264BootstrapChunks.push(data)
    if (!keyframe) return
    const length = h264BootstrapChunks.reduce((sum, chunk) => sum + chunk.length, 0)
    const bootstrap = new Uint8Array(length)
    let offset = 0
    for (const chunk of h264BootstrapChunks) {
      bootstrap.set(chunk, offset)
      offset += chunk.length
    }
    h264BootstrapChunks = []
    waitingForKeyframe = false
    videoDecoder.decode(new (window as any).EncodedVideoChunk({ type: 'key', timestamp: videoTimestamp, data: bootstrap }))
  } else {
    videoDecoder.decode(new (window as any).EncodedVideoChunk({
      type: keyframe ? 'key' : 'delta',
      timestamp: videoTimestamp,
      data,
    }))
  }
  videoTimestamp += 16_667
}

async function fetchDevices(showLoading = true) {
  if (showLoading) loading.value = true
  try {
    const res = await getDevices()
    devices.value = res.data.devices
    hdcAvailable.value = res.data.hdc_available
    hdcDetail.value = res.data.hdc_detail || ''
    const selectedExists = !!selectedDevice.value && devices.value.some((device) => device.device_sn === selectedDevice.value)
    if (selectedDevice.value && !selectedExists) {
      disconnectWs(t('deviceScreencast.deviceDisconnected'))
    }
    if (devices.value.length > 0 && (!selectedDevice.value || !selectedExists)) {
      const first = devices.value[0]
      selectedDevice.value = first.device_sn
      nextTick(() => connectWs(first.device_sn))
    }
  } catch (e) {
    console.error(e)
  } finally {
    if (showLoading) loading.value = false
  }
}

function clearCanvases() {
  for (const canvas of [canvasARef.value, canvasBRef.value]) {
    if (!canvas) continue
    const ctx = canvas.getContext('2d')
    ctx?.clearRect(0, 0, canvas.width, canvas.height)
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

async function renderFrame() {
  const blob = pendingBlob
  pendingBlob = null
  if (!blob) {
    rendering = false
    return
  }

  try {
    if (currentBitmap) {
      currentBitmap.close()
      currentBitmap = null
    }
    const bitmap = await createImageBitmap(blob)
    currentBitmap = bitmap

    const nextLayer = activeLayer.value === 'A' ? 'B' : 'A'
    drawBitmapToLayer(bitmap, nextLayer)
    activeLayer.value = nextLayer
    if (!hasFrame.value) hasFrame.value = true
    updateFps()
  } catch {
    try {
      const url = URL.createObjectURL(blob)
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
          if (!hasFrame.value) hasFrame.value = true
          updateFps()
        }
        URL.revokeObjectURL(url)
      }
      img.src = url
    } catch { }
  }

  if (pendingBlob) {
    rafId = requestAnimationFrame(renderFrame)
  } else {
    rendering = false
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

function connectWs(deviceSn: string, requestedMode?: 'h264' | 'jpeg') {
  if (ws && wsDeviceSn === deviceSn && ws.readyState !== WebSocket.CLOSING && ws.readyState !== WebSocket.CLOSED) {
    return
  }
  disconnectWs()
  wsError.value = ''
  wsStatus.value = ''
  hasFrame.value = false
  wsConnected.value = false
  activeLayer.value = 'A'
  fpsFrameCount = 0
  fpsStartTime = 0
  displayFps.value = 0
  pendingBlob = null
  rendering = false
  streamMode = requestedMode || (supportsH264WebCodecs() ? 'h264' : 'jpeg')
  decoderFallbackStarted = streamMode === 'jpeg'
  waitingForKeyframe = true
  h264BootstrapChunks = []
  videoTimestamp = 0
  clearCanvases()

  const baseUrl = createScreencastWsUrl(deviceSn)
  const url = streamMode === 'h264' ? `${baseUrl}?mode=h264` : `${baseUrl}?mode=jpeg`
  ws = new WebSocket(url)
  wsDeviceSn = deviceSn
  ws.binaryType = 'blob'

  ws.onopen = () => {
    wsConnected.value = true
  }

  ws.onmessage = (event) => {
    if (event.data instanceof Blob) {
      if (streamMode === 'h264') {
        decodeH264Blob(event.data, deviceSn).catch(() => fallbackToJpeg(deviceSn))
        return
      }
      pendingBlob = event.data
      if (!rendering) {
        rendering = true
        rafId = requestAnimationFrame(renderFrame)
      }
    } else if (typeof event.data === 'string') {
      try {
        const msg = JSON.parse(event.data)
        if (msg.type === 'stream_info') {
          streamMode = msg.mode === 'h264' ? 'h264' : 'jpeg'
          if (streamMode === 'h264' && !videoDecoder) initVideoDecoder(deviceSn, msg.codec)
        } else if (msg.type === 'error') {
          wsError.value = msg.message
        } else if (msg.type === 'fatal_error') {
          wsError.value = msg.message
          disconnectWs(msg.message)
        } else if (msg.type === 'device_disconnected') {
          disconnectWs(msg.message || t('deviceScreencast.deviceDisconnected'))
          fetchDevices(false)
        } else if (msg.type === 'status') {
          wsStatus.value = msg.message
        }
      } catch { }
    }
  }

  ws.onerror = () => {
    wsError.value = t('deviceScreencast.wsFailed')
    wsConnected.value = false
  }

  ws.onclose = () => {
    wsConnected.value = false
    if (wsDeviceSn === deviceSn && !wsError.value) {
      wsStatus.value = hasFrame.value ? t('deviceScreencast.disconnected') : wsStatus.value
    }
  }
}

function disconnectWs(message = '') {
  if (ws) {
    ws.close()
    ws = null
  }
  wsDeviceSn = null
  wsConnected.value = false
  wsStatus.value = ''
  if (message) wsError.value = message
  if (rafId !== null) {
    cancelAnimationFrame(rafId)
    rafId = null
  }
  rendering = false
  pendingBlob = null
  if (currentBitmap) {
    currentBitmap.close()
    currentBitmap = null
  }
  if (videoDecoder) {
    try { videoDecoder.close() } catch { }
    videoDecoder = null
  }
  hasFrame.value = false
  displayFps.value = 0
  clearCanvases()
}

function onDeviceChange(sn: string) {
  selectedDevice.value = sn
  if (sn) {
    nextTick(() => connectWs(sn))
  } else {
    disconnectWs()
  }
}

async function reconnect() {
  const sn = selectedDevice.value
  disconnectWs()
  await fetchDevices(true)
  const target = sn && devices.value.some((device) => device.device_sn === sn) ? sn : devices.value[0]?.device_sn
  if (target) {
    selectedDevice.value = target
    nextTick(() => connectWs(target))
  } else {
    wsError.value = t('deviceScreencast.noDevice')
  }
}

function displayModel(model: string | undefined, fallback: string): string {
  if (!model || model.includes('inaccessible') || model.includes('not found')) return fallback
  return model
}

watch(selectedDevice, (sn) => {
  if (sn && !wsConnected.value && wsDeviceSn !== sn) {
    nextTick(() => connectWs(sn))
  }
})

// Fetch devices on mount
fetchDevices(true)
refreshTimer = window.setInterval(() => {
  fetchDevices(false)
}, 3000)

onBeforeUnmount(() => {
  disconnectWs()
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
})
</script>

<template>
  <div class="screencast-panel">
    <div class="panel-header">
      <span class="panel-title">
        <span class="panel-icon">📱</span>
        {{ t('deviceScreencast.title') }}
      </span>
    </div>
    <div class="panel-body">
      <div v-if="loading" class="panel-loading">
        <span class="text-xs text-gray-500">{{ t('deviceScreencast.detecting') }}</span>
      </div>
      <div v-else-if="!hdcAvailable" class="panel-empty">
        <p class="empty-text error">{{ t('deviceScreencast.hdcUnavailable') }}</p>
        <p class="empty-sub">{{ hdcDetail || t('deviceScreencast.installSdkHint') }}</p>
      </div>
      <div v-else-if="devices.length === 0" class="panel-empty">
        <p class="empty-text">{{ t('deviceScreencast.noDevice') }}</p>
        <p class="empty-sub">{{ t('deviceScreencast.connectPhoneHint') }}</p>
        <el-button size="small" class="reconnect-btn" @click="reconnect">{{ t('deviceScreencast.checkDevice') }}</el-button>
      </div>
      <div v-else class="screencast-content">
        <div class="device-selector">
          <el-select
            :model-value="selectedDevice"
            @update:model-value="onDeviceChange"
            :placeholder="t('deviceScreencast.selectDevice')"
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
              <span style="float: right; font-size: 11px; opacity: 0.6">{{ device.status === 'online' ? t('common.online') : t('common.offline') }}</span>
            </el-option>
          </el-select>
          <el-tag v-if="selectedDevice" :type="wsConnected ? 'success' : 'danger'" size="small" effect="plain">
            {{ wsConnected ? t('deviceScreencast.connected') : t('deviceScreencast.notConnected') }}
          </el-tag>
          <el-button size="small" class="reconnect-btn" @click="reconnect">{{ t('deviceScreencast.reconnect') }}</el-button>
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
            <div class="placeholder-content">
              <span class="placeholder-text">{{ wsError || wsStatus || (wsConnected ? t('deviceScreencast.initializing') : t('deviceScreencast.connecting')) }}</span>
              <el-button v-if="wsError" size="small" class="placeholder-action" @click="reconnect">{{ t('deviceScreencast.reconnect') }}</el-button>
            </div>
          </div>
          <div v-if="hasFrame && displayFps > 0" class="fps-badge">{{ displayFps }} FPS</div>
        </div>
        <div v-else class="screencast-idle">
          <span class="idle-text">{{ t('deviceScreencast.selectToStart') }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.screencast-panel {
  background: var(--bg-card, #fff);
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  flex: 1;
}

.panel-header {
  display: flex;
  align-items: center;
  padding: 6px 10px;
  user-select: none;
  background: var(--bg-page, #f9fafb);
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  flex-shrink: 0;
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

.panel-body {
  padding: 6px 8px 8px;
  display: flex;
  flex-direction: column;
  gap: 6px;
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

.reconnect-btn {
  flex-shrink: 0;
}

.panel-empty .reconnect-btn {
  margin-top: 8px;
}

.screencast-content {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 0;
  flex: 1;
}

.device-selector {
  display: flex;
  align-items: center;
  gap: 5px;
}

.device-select {
  flex: 1;
}

.screencast-viewport {
  position: relative;
  background: #1e1e2e;
  border-radius: 5px;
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
  background: #1e1e2e;
  z-index: 4;
}

.placeholder-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.placeholder-text {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.4);
}

.placeholder-action {
  opacity: 0.9;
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
