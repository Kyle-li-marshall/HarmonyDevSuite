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
</script>

<template>
  <div
    @click="emit('click')"
    :class="[
      'group relative rounded-lg cursor-pointer transition-all duration-200 border bg-white',
      selected
        ? 'border-[var(--accent-blue)] shadow-[0_0_0_1px_var(--accent-blue)]'
        : 'border-[var(--border-card)] hover:border-[#c9cdd4] hover:shadow-[var(--shadow-sm)]',
    ]"
  >
    <div class="p-4">
      <!-- Icon + Name -->
      <div class="flex items-center gap-3 mb-2.5">
        <div
          class="w-9 h-9 rounded-lg flex items-center justify-center shrink-0 text-base"
          :style="{ background: scenario.color + '10', color: scenario.color }"
        >
          {{ scenario.icon }}
        </div>
        <div class="min-w-0 flex-1">
          <h3 class="text-[13px] font-semibold text-[var(--text-primary)] truncate leading-tight">{{ scenario.name }}</h3>
          <span class="text-[11px] text-[var(--text-muted)]">{{ scenario.category }}</span>
        </div>
      </div>

      <!-- Description -->
      <p class="text-[12px] text-[var(--text-secondary)] leading-relaxed line-clamp-2 mb-3">{{ scenario.description }}</p>

      <!-- Pipeline indicator -->
      <div class="flex items-center gap-1.5 pt-2.5 border-t border-[var(--border-subtle)]">
        <span class="text-[11px] text-[var(--text-muted)]">
          {{ nodeCount }} nodes
        </span>
        <span v-if="scenario.pipeline.custom" class="text-[10px] px-1.5 py-0.5 rounded bg-[#f7f8fa] text-[var(--accent-purple)] font-medium ml-auto">
          Custom
        </span>
        <div v-else class="flex gap-0.5 ml-auto">
          <div
            v-for="node in scenario.pipeline.nodes.slice(0, 6)"
            :key="node.id"
            :class="[
              'w-3 h-3 rounded-sm flex items-center justify-center text-[7px]',
              node.remediation ? 'bg-purple-50 text-purple-400' : 'bg-[#f2f3f5] text-[#c9cdd4]',
            ]"
            :title="node.name"
          >
            {{ node.remediation ? '↻' : '·' }}
          </div>
          <span v-if="nodeCount > 6" class="text-[9px] text-[var(--text-muted)]">+{{ nodeCount - 6 }}</span>
        </div>
      </div>
    </div>
  </div>
</template>
