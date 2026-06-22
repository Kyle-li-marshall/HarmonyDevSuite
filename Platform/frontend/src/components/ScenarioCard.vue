<script setup lang="ts">
import { computed } from 'vue'
import type { Scenario } from '../types'

const props = defineProps<{
  scenario: Scenario
  selected?: boolean
}>()

const emit = defineEmits<{
  (e: 'click'): void
}>()

const nodeCount = computed(() => props.scenario.pipeline.nodes.length)

const categoryIcon: Record<string, string> = {
  '前端转换': 'layout',
  '逻辑转换': 'code',
  '自主编排': 'merge',
}
</script>

<template>
  <div
    @click="emit('click')"
    :class="[
      'group relative rounded-lg p-3 cursor-pointer transition-all duration-200 border',
      selected
        ? 'border-[var(--accent-blue)] shadow-md bg-white'
        : 'border-[var(--border-card)] bg-white hover:border-[var(--text-muted)] hover:shadow-sm',
    ]"
  >
    <div class="h-8 px-1.5 rounded-lg flex items-center justify-center text-base shrink-0 mx-auto whitespace-nowrap"
      :style="{ backgroundColor: scenario.color + '15', color: scenario.color }">
      {{ scenario.icon }}
    </div>
    <h3 class="text-[13px] font-semibold text-[var(--text-primary)] mt-2 text-center truncate">{{ scenario.name }}</h3>
    <p class="text-[11px] text-[var(--text-secondary)] mt-1 leading-relaxed line-clamp-2 text-center h-[33px]">{{ scenario.description }}</p>
    <div class="flex items-center justify-between mt-3 pt-2 border-t border-[var(--border-subtle)]">
      <span class="text-[10px] text-[var(--text-muted)] flex items-center gap-1">
        <span class="w-1.5 h-1.5 rounded-full" :style="{ backgroundColor: scenario.color }" />
        {{ scenario.category }}
      </span>
      <span v-if="scenario.pipeline.custom" class="text-[10px] text-[var(--accent-purple)] font-medium">Custom</span>
      <span v-else class="text-[10px] text-[var(--text-muted)]">{{ nodeCount }} nodes</span>
    </div>
    <div v-if="!scenario.pipeline.custom" class="flex gap-1 mt-2 justify-center">
      <div v-for="node in scenario.pipeline.nodes.slice(0, 5)" :key="node.id"
        :class="[
          'w-4 h-4 rounded flex items-center justify-center text-[9px]',
          node.is_loop ? 'bg-purple-50 text-purple-500' : 'bg-gray-50 text-gray-400',
        ]"
        :title="node.name"
      >
        {{ node.is_loop ? '↻' : '→' }}
      </div>
      <span v-if="nodeCount > 5" class="text-[9px] text-[var(--text-muted)] ml-0.5">+{{ nodeCount - 5 }}</span>
    </div>
  </div>
</template>