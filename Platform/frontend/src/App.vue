<script setup lang="ts">
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElIcon } from 'element-plus'
import {
  HomeFilled, FolderOpened, Grid, EditPen, Document, Collection, Setting, Cpu, Connection,
} from '@element-plus/icons-vue'
import { toggleLocale } from './locales'

const router = useRouter()
const route = useRoute()
const { t, locale } = useI18n()
const activeMenu = computed(() => route.name as string)

const navItems = computed(() => [
  { name: 'dashboard', icon: HomeFilled, label: t('nav.dashboard'), disabled: false },
  { name: 'project-management', icon: FolderOpened, label: t('nav.projectManagement'), disabled: false },
  { name: 'scenarios', icon: Grid, label: t('nav.scenarios'), disabled: false },
  { name: 'vibe-coding', icon: Cpu, label: t('nav.vibeCoding'), disabled: false },
  { name: 'skills', icon: Collection, label: t('nav.skills'), disabled: false },
  { name: 'mcp-library', icon: Connection, label: t('nav.mcpLibrary'), disabled: false },
  { name: 'orchestrate', icon: EditPen, label: t('nav.orchestrate'), disabled: true },
  { name: 'history', icon: Document, label: t('nav.history'), disabled: false },
  { name: 'config', icon: Setting, label: t('nav.config'), disabled: false },
])

function navigate(name: string, disabled?: boolean) {
  if (disabled) return
  router.push({ name })
}

function switchLang() {
  toggleLocale()
}
</script>

<template>
  <div class="flex h-screen overflow-hidden bg-[var(--bg-page)]">
    <!-- Sidebar -->
    <aside class="w-[220px] shrink-0 bg-white border-r border-[var(--border-subtle)] flex flex-col">
      <!-- Logo -->
      <div class="px-5 py-4 border-b border-[var(--border-subtle)]">
        <div class="flex items-center gap-2.5">
          <div class="w-7 h-7 rounded-md bg-[var(--accent-blue)] flex items-center justify-center text-white text-[11px] font-bold">H</div>
          <div>
            <h1 class="text-[13px] font-semibold text-[var(--text-primary)] tracking-tight">HARMONY SUITE</h1>
            <p class="text-[10px] text-[var(--text-muted)]">AI Native Platform</p>
          </div>
        </div>
      </div>

      <!-- Navigation -->
      <nav class="flex-1 px-3 py-3">
        <div class="mb-2 px-2">
          <span class="text-[10px] font-medium text-[var(--text-muted)] uppercase tracking-wider">Navigation</span>
        </div>
        <div
          v-for="item in navItems"
          :key="item.name"
          @click="navigate(item.name, item.disabled)"
          :class="[
            'flex items-center gap-2.5 px-3 py-2 rounded-md transition-all duration-150 text-[13px] mb-0.5',
            item.disabled
              ? 'opacity-40 cursor-not-allowed text-[var(--text-muted)]'
              : activeMenu === item.name
                ? 'bg-[var(--bg-active)] text-[var(--accent-blue)] font-medium cursor-pointer'
                : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer',
          ]"
        >
          <el-icon :size="15"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </div>
      </nav>

      <!-- Footer -->
      <div class="px-3 py-3 border-t border-[var(--border-subtle)]">
        <button
          class="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-md text-[12px] cursor-pointer transition-all duration-150 bg-[var(--bg-hover)] text-[var(--text-secondary)] hover:bg-[var(--bg-active)] hover:text-[var(--accent-blue)]"
          @click="switchLang"
        >
          <span>{{ locale === 'zh' ? '🌐 English' : '🌐 中文' }}</span>
        </button>
        <div class="flex items-center gap-2 text-[11px] text-[var(--text-muted)] px-2 mt-2">
          <span class="w-4 h-4 rounded-full bg-green-50 flex items-center justify-center">
            <span class="w-1.5 h-1.5 rounded-full bg-[var(--accent-green)]"></span>
          </span>
          {{ t('common.online') }}
        </div>
      </div>
    </aside>

    <!-- Main content -->
    <main class="flex-1 overflow-auto">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
</style>
