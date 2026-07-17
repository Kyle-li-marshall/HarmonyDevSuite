<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { FolderOpened, VideoPlay, Loading, CircleClose } from '@element-plus/icons-vue'

const VIBE_PORT = 21300
const vibeStarting = ref(false)
const vibeReady = ref(false)
const vibeError = ref('')
const vibePort = ref(VIBE_PORT)
const vibePid = ref<number | null>(null)
const targetPath = ref('')
const vibeAgent = ref('DevEco Code')

const vibeWebUrl = computed(() => `http://127.0.0.1:${vibePort.value}`)

async function selectFolder() {
  // Prompt user for path via window.prompt as fallback
  const path = window.prompt('输入项目路径 (Project path):', targetPath.value)
  if (path) {
    targetPath.value = path.trim()
    vibeError.value = ''
  }
}

async function startVibe() {
  if (vibeStarting.value || vibeReady.value) return
  if (!targetPath.value) {
    ElMessage.warning('请先输入项目路径')
    return
  }
  vibeStarting.value = true
  vibeError.value = ''
  try {
    const res = await axios.post('/api/vibe-coding/start', {
      port: VIBE_PORT,
      target_path: targetPath.value,
    })
    if (res.data.status === 'ok') {
      vibePort.value = res.data.port || VIBE_PORT
      vibePid.value = res.data.pid || null
      vibeAgent.value = res.data.agent || 'DevEco Code'
      vibeReady.value = true
    } else {
      vibeError.value = res.data.detail || '启动失败'
    }
  } catch (e: any) {
    vibeError.value = e?.response?.data?.detail || e?.message || '启动失败'
  } finally {
    vibeStarting.value = false
  }
}

async function stopVibe() {
  try {
    await axios.post('/api/vibe-coding/stop', {})
  } catch {}
  vibeReady.value = false
  vibePid.value = null
}

onMounted(async () => {
  // Check if already running
  try {
    const res = await axios.get('/api/vibe-coding/status')
    targetPath.value = res.data.default_target_path || ''
    if (res.data.status === 'running') {
      vibePort.value = res.data.port || VIBE_PORT
      vibePid.value = res.data.pid || null
      vibeAgent.value = res.data.agent || 'DevEco Code'
      vibeReady.value = true
      return
    }
  } catch {}
  // Auto-start deveco serve with default path
  await startVibe()
})

onUnmounted(() => {
  // Don't stop on unmount — keep running in background
})
</script>

<template>
  <div class="h-full flex flex-col bg-[#1a1a2e]">
    <!-- Toolbar -->
    <div class="flex items-center gap-3 px-4 py-2.5 border-b border-white/10 bg-[#0f0f1e] flex-shrink-0">
      <!-- Server info -->
      <div class="flex items-center gap-2 flex-shrink-0">
        <span class="text-[#00d2ff] text-sm font-semibold">VibeCoding</span>
        <span class="text-white/30 text-xs">|</span>
        <span class="text-white/80 text-xs font-medium">{{ vibeAgent }}</span>
        <span v-if="vibePid" class="text-white/40 text-[11px]">PID: {{ vibePid }}</span>
        <span v-if="vibeReady" class="text-green-400/80 text-[11px]">:{{ vibePort }}</span>
      </div>
      <button
        v-if="!vibeReady"
        class="min-w-0 max-w-[420px] flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-white/5 text-white/60 hover:bg-white/10 transition-colors"
        :title="targetPath || '选择项目目录'"
        @click="selectFolder"
      >
        <el-icon :size="13" class="flex-shrink-0"><FolderOpened /></el-icon>
        <span class="text-xs truncate">{{ targetPath || '选择项目目录' }}</span>
      </button>
      <div class="flex-1" />
      <!-- Status -->
      <span v-if="vibeStarting" class="text-amber-400 text-xs flex items-center gap-1">
        <el-icon class="animate-spin"><Loading /></el-icon>
        启动中...
      </span>
      <span v-else-if="vibeReady" class="text-green-400 text-xs">已连接</span>
      <span v-else-if="vibeError" class="text-red-400 text-xs truncate max-w-[200px]" :title="vibeError">{{ vibeError }}</span>
      <!-- Start/Stop button -->
      <button
        v-if="!vibeReady && !vibeStarting"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
        @click="startVibe"
      >
        <el-icon :size="13"><VideoPlay /></el-icon>
        启动
      </button>
      <button
        v-if="vibeReady"
        class="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium bg-red-500/20 text-red-400 hover:bg-red-500/30 transition-colors"
        @click="stopVibe"
      >
        <el-icon :size="13"><CircleClose /></el-icon>
        停止
      </button>
    </div>

    <!-- Content area -->
    <div class="flex-1 relative overflow-hidden">
      <!-- Error state -->
      <div v-if="vibeError && !vibeReady" class="absolute inset-0 flex flex-col items-center justify-center text-white/40 px-8">
        <el-icon :size="48" class="text-red-400/60 mb-3"><CircleClose /></el-icon>
        <p class="text-sm mb-2 text-red-400/80">VibeCoding 暂不可用</p>
        <p class="text-xs text-white/30 mb-4 text-center max-w-md">{{ vibeError }}</p>
        <button
          class="px-4 py-2 rounded text-xs bg-[#00d2ff]/20 text-[#00d2ff] hover:bg-[#00d2ff]/30 transition-colors"
          @click="startVibe"
        >
          重试
        </button>
      </div>
      <!-- Idle state -->
      <div v-else-if="!vibeReady && !vibeStarting" class="absolute inset-0 flex flex-col items-center justify-center text-white/30">
        <el-icon :size="48" class="text-white/20 mb-3"><VideoPlay /></el-icon>
        <p class="text-sm mb-1 text-white/50">VibeCoding</p>
        <p class="text-xs text-white/20">输入项目路径后点击"启动"开始交互式编码</p>
      </div>
      <!-- iframe -->
      <iframe
        v-if="vibeReady"
        :src="vibeWebUrl"
        class="w-full h-full border-0"
        allow="clipboard-read; clipboard-write; fullscreen"
      ></iframe>
    </div>
  </div>
</template>
