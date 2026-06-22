<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount, nextTick } from 'vue'
import { ElDialog, ElButton, ElMessage, ElEmpty, ElTag } from 'element-plus'
import { getDevices, createScreencastWsUrl, type DeviceInfo } from '../api'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const visible = computed({
  get: () => props.modelValue,
  set: (v) => emit('update:modelValue', v)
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
  } catch (e: any) {
    ElMessage.error('获取设备列表失败: ' + (e.response?.data?.detail || e.message))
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

function selectDevice(sn: string) {
  selectedDevice.value = sn
  nextTick(() => connectWs(sn))
}

function displayModel(model: string | undefined, fallback: string): string {
  if (!model || model.includes('inaccessible') || model.includes('not found')) return fallback
  return model
}

watch(visible, (val) => {
  if (val) {
    selectedDevice.value = null
    hasFrame.value = false
    wsError.value = ''
    fetchDevices()
  } else {
    disconnectWs()
  }
})

onBeforeUnmount(() => {
  disconnectWs()
})
</script>

<template>
  <el-dialog v-model="visible" title="远程真机投屏" width="680px" :close-on-click-modal="false" @close="disconnectWs">
    <div v-if="loading" class="flex justify-center py-8">
      <span class="text-sm text-gray-500">正在检测设备...</span>
    </div>
    <div v-else>
      <div v-if="!hdcAvailable" class="py-6">
        <div class="text-center text-red-500 mb-2">
          <svg class="w-12 h-12 mx-auto mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
          </svg>
          <span class="text-sm font-medium">HDC 工具不可用</span>
        </div>
        <p class="text-xs text-gray-500 text-center">{{ hdcDetail || '请确保已安装 HarmonyOS SDK 并配置环境变量' }}</p>
      </div>
      <div v-else-if="devices.length === 0" class="py-6">
        <el-empty description="未检测到已连接的设备" :image-size="80">
          <template #description>
            <p class="text-sm text-gray-500">未检测到已连接的设备</p>
            <p class="text-xs text-gray-400 mt-1">请确保鸿蒙手机已通过 USB 连接并开启开发者模式</p>
          </template>
        </el-empty>
      </div>
      <div v-else>
        <div v-if="!selectedDevice" class="space-y-2 max-h-[300px] overflow-y-auto">
          <p class="text-sm text-gray-600 mb-2">请选择要投屏的设备：</p>
          <div
            v-for="device in devices"
            :key="device.device_sn"
            @click="selectDevice(device.device_sn)"
            class="flex items-center justify-between p-3 rounded-lg border-2 cursor-pointer transition-all hover:border-blue-400 hover:bg-blue-50 border-gray-200"
          >
            <div class="flex items-center gap-3">
              <div class="w-10 h-10 rounded-lg bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center">
                <svg class="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 18h.01M8 21h8a2 2 0 002-2V5a2 2 0 00-2-2H8a2 2 0 00-2 2v14a2 2 0 002 2z" />
                </svg>
              </div>
              <div>
                <div class="text-sm font-medium text-gray-900">{{ displayModel(device.model, device.device_sn) }}</div>
                <div class="text-xs text-gray-500 font-mono">{{ device.device_sn }}</div>
              </div>
            </div>
            <el-tag :type="device.status === 'online' ? 'success' : 'danger'" size="small">
              {{ device.status === 'online' ? '在线' : '离线' }}
            </el-tag>
          </div>
        </div>
        <div v-else>
          <div class="flex items-center justify-between mb-3">
            <div class="flex items-center gap-2">
              <el-button size="small" @click="selectedDevice = null; disconnectWs()">返回设备列表</el-button>
              <span class="text-xs text-gray-500">{{ displayModel(devices.find(d => d.device_sn === selectedDevice)?.model, selectedDevice) }}</span>
            </div>
            <div class="flex items-center gap-2">
              <el-tag :type="wsConnected ? 'success' : 'danger'" size="small">
                {{ wsConnected ? '已连接' : '未连接' }}
              </el-tag>
              <span v-if="hasFrame && displayFps > 0" class="text-xs text-gray-400">{{ displayFps }} FPS</span>
            </div>
          </div>
          <div class="flex justify-center bg-gray-900 rounded-lg overflow-hidden screencast-viewport" style="min-height: 400px;">
            <canvas
              ref="canvasARef"
              :class="['screencast-canvas', activeLayer === 'A' ? 'layer-active' : 'layer-hidden']"
            />
            <canvas
              ref="canvasBRef"
              :class="['screencast-canvas', activeLayer === 'B' ? 'layer-active' : 'layer-hidden']"
            />
            <div v-if="!hasFrame" class="flex flex-col items-center justify-center w-full py-12 absolute inset-0">
              <svg v-if="wsError" class="w-8 h-8 text-red-400 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
              <span class="text-sm text-gray-400">{{ wsError || (wsConnected ? '初始化中...' : '正在连接...') }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.screencast-viewport {
  position: relative;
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
</style>
