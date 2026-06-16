<script setup lang="ts">
import { computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElIcon } from 'element-plus'
import {
  HomeFilled, Grid, EditPen, Document, Collection,
} from '@element-plus/icons-vue'
import { toggleLocale } from './locales'

const router = useRouter()
const route = useRoute()
const { t, locale } = useI18n()
const activeMenu = computed(() => route.name as string)

const navItems = computed(() => [
  { name: 'dashboard', icon: HomeFilled, label: t('nav.dashboard') },
  { name: 'scenarios', icon: Grid, label: t('nav.scenarios') },
  { name: 'orchestrate', icon: EditPen, label: t('nav.orchestrate') },
  { name: 'skills', icon: Collection, label: t('nav.skills') },
  { name: 'history', icon: Document, label: t('nav.history') },
])

function navigate(name: string) {
  router.push({ name })
}

function switchLang() {
  toggleLocale()
}
</script>

<template>
  <div class="flex h-screen overflow-hidden bg-[var(--bg-page)]">
    <aside class="w-[240px] shrink-0 bg-white border-r border-[var(--border-subtle)] flex flex-col">
      <div class="px-6 py-5">
        <div class="flex items-center gap-2.5">
          <div class="w-8 h-8 rounded-lg bg-[var(--accent-blue)] flex items-center justify-center text-white text-sm font-bold">H</div>
          <div>
            <h1 class="text-[13px] font-semibold text-[var(--text-primary)] tracking-tight whitespace-nowrap">Harmony AI Native SUITE</h1>
            <p class="text-[9px] text-[var(--text-muted)] mt-0.5 opacity-70">Smart-Universal-Integrated-Total-Efficient</p>
          </div>
        </div>
      </div>

      <nav class="flex-1 px-3 py-2 space-y-0.5">
        <div
          v-for="item in navItems"
          :key="item.name"
          @click="navigate(item.name)"
          :class="[
            'flex items-center gap-2.5 px-4 py-2.5 rounded-[8px] cursor-pointer transition-all duration-150 text-[13px]',
            activeMenu === item.name
              ? 'bg-[var(--accent-blue)]/[0.08] text-[var(--accent-blue)] font-medium'
              : 'text-[var(--text-secondary)] hover:bg-[var(--bg-page)] hover:text-[var(--text-primary)]',
          ]"
        >
          <el-icon :size="16"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </div>
      </nav>

      <div class="px-4 py-3 border-t border-[var(--border-subtle)] space-y-2">
        <button
          class="lang-btn w-full flex items-center justify-center gap-2 px-3 py-2 rounded-[6px] text-[12px] cursor-pointer transition-all duration-150"
          @click="switchLang"
        >
          <span>{{ locale === 'zh' ? '🌐 English' : '🌐 中文' }}</span>
        </button>
        <div class="flex items-center gap-2 text-[11px] text-[var(--text-muted)] px-2">
          <span class="w-5 h-5 rounded-full bg-green-100 flex items-center justify-center">
            <span class="w-2 h-2 rounded-full bg-green-500"></span>
          </span>
          {{ t('common.online') }}
        </div>
      </div>
    </aside>

    <main class="flex-1 overflow-auto">
      <router-view />
    </main>
  </div>
</template>

<style scoped>
.lang-btn {
  background: var(--bg-page, #f5f5f5);
  color: var(--text-secondary, #666);
  border: 1px solid var(--border-subtle, #e5e5e5);
}
.lang-btn:hover {
  background: var(--accent-blue, #0066ff);
  color: white;
  border-color: var(--accent-blue, #0066ff);
}
</style>