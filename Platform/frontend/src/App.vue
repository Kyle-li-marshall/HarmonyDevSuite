<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMenu, ElMenuItem, ElIcon } from 'element-plus'
import {
  HomeFilled, Grid, VideoPlay, EditPen, Document, Setting,
} from '@element-plus/icons-vue'

const router = useRouter()
const route = useRoute()
const activeMenu = computed(() => route.name as string)

function navigate(name: string) {
  router.push({ name })
}
</script>

<template>
  <div class="flex h-screen overflow-hidden">
    <!-- Sidebar -->
    <aside class="w-[220px] bg-gradient-to-b from-[#1a1a2e] to-[#16213e] text-white flex flex-col shadow-lg">
      <!-- Logo -->
      <div class="px-5 py-4 border-b border-white/10">
        <h1 class="text-lg font-bold tracking-tight">HarmonyAgentic</h1>
        <p class="text-xs text-white/50 mt-1">E2ELoop Platform</p>
      </div>

      <!-- Navigation -->
      <nav class="flex-1 py-3">
        <div
          v-for="item in [
            { name: 'dashboard', icon: HomeFilled, label: '仪表盘' },
            { name: 'scenarios', icon: Grid, label: '转换场景' },
            { name: 'orchestrate', icon: EditPen, label: '自主编排' },
            { name: 'history', icon: Document, label: '历史记录' },
          ]"
          :key="item.name"
          @click="navigate(item.name)"
          :class="[
            'flex items-center gap-3 px-5 py-3 cursor-pointer transition-all duration-200',
            activeMenu === item.name
              ? 'bg-white/15 text-white font-medium border-l-3 border-[#00d2ff]'
              : 'text-white/60 hover:bg-white/5 hover:text-white/80',
          ]"
        >
          <el-icon :size="18"><component :is="item.icon" /></el-icon>
          <span class="text-sm">{{ item.label }}</span>
        </div>
      </nav>

      <!-- Footer -->
      <div class="px-5 py-3 border-t border-white/10 text-xs text-white/40">
        v1.0.0 &middot; Skills + SubAgents
      </div>
    </aside>

    <!-- Main Content -->
    <main class="flex-1 overflow-auto">
      <router-view />
    </main>
  </div>
</template>