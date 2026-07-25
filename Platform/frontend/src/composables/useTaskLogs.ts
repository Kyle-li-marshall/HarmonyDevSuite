import { computed, ref, watch } from 'vue'
import type { Ref } from 'vue'

import type { TaskExecution } from '../types'


interface TaskLogOptions {
  task: Ref<TaskExecution | null>
  liveStatus: Ref<string>
  activeNodeId: Ref<string | null>
  nodeStatuses: Ref<Record<string, string>>
  stdoutLines: Ref<Record<string, string[]>>
  activeTab: Ref<string>
}

export function useTaskLogs(options: TaskLogOptions) {
  const unreadLogCount = ref(0)

  const activeLogIsLive = computed(() => {
    if (!options.activeNodeId.value) {
      return options.liveStatus.value === 'running'
    }
    const activeStatus = options.nodeStatuses.value[
      options.activeNodeId.value
    ] ?? options.task.value?.pipeline.nodes.find(
      node => node.id === options.activeNodeId.value,
    )?.status
    return options.liveStatus.value === 'running'
      || activeStatus === 'in_progress'
  })

  function getStdoutForNode(nodeId: string): string[] {
    return options.stdoutLines.value[nodeId] ?? []
  }

  function hydrateHistoricalLogs(task: TaskExecution): void {
    if (!['running', 'created'].includes(options.liveStatus.value)) return
    for (const node of task.pipeline.nodes) {
      if (node.stdout_lines?.length) {
        options.stdoutLines.value[node.id] = [...node.stdout_lines]
      }
      for (const subNode of node.sub_nodes ?? []) {
        if (subNode.stdout_lines?.length) {
          options.stdoutLines.value[subNode.id] = [...subNode.stdout_lines]
        }
      }
    }
  }

  watch(options.activeTab, tab => {
    if (tab === 'log') unreadLogCount.value = 0
  })

  watch(
    options.stdoutLines,
    () => {
      if (options.activeTab.value !== 'log') unreadLogCount.value++
    },
    { deep: true },
  )

  return {
    unreadLogCount,
    activeLogIsLive,
    getStdoutForNode,
    hydrateHistoricalLogs,
  }
}
