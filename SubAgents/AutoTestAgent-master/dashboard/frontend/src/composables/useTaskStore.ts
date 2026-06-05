import { reactive, computed } from 'vue'
import { listTasks, listTasksPaginated, createTask as apiCreateTask, deleteTask as apiDeleteTask, cancelTask as apiCancelTask, batchDeleteTasks as apiBatchDeleteTasks } from '@/api'
import type { TaskStatus, TaskRequest } from '@/types'

export interface TaskFilters {
  status: string
  search: string
  taskType: string
}

const state = reactive({
  tasks: [] as TaskStatus[],
  loading: false,
  total: 0,
  currentPage: 1,
  pageSize: 20,
  filters: { status: '', search: '', taskType: '' } as TaskFilters,
})

const sortedTasks = computed(() =>
  [...state.tasks].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
)

const recentTasks = computed(() => sortedTasks.value.slice(0, 5))

const runningCount = computed(() => state.tasks.filter(t => t.status === 'running').length)
const pendingCount = computed(() => state.tasks.filter(t => t.status === 'pending').length)
const completedCount = computed(() => state.tasks.filter(t => t.status === 'completed').length)
const failedCount = computed(() => state.tasks.filter(t => t.status === 'cancelled' || t.status === 'failed').length)

// 判断标准：cases.length <= 1 为单用例，> 1 为多用例（与后端 routes/tasks.py 对齐）
const singleCaseCount = computed(() => state.tasks.filter(t => (t.cases?.length ?? 0) <= 1 && !t.source_plans?.length).length)
const multiCaseCount = computed(() => state.tasks.filter(t => (t.cases?.length ?? 0) > 1 && !t.source_plans?.length).length)
const singlePlanCount = computed(() => state.tasks.filter(t => t.source_plans?.length === 1).length)
const multiPlanCount = computed(() => state.tasks.filter(t => (t.source_plans?.length ?? 0) > 1).length)

const hasRunning = computed(() => state.tasks.some(t => t.status === 'running' || t.status === 'pending'))

const totalPages = computed(() => Math.max(1, Math.ceil(state.total / state.pageSize)))

async function fetchTasks() {
  state.loading = true
  try {
    state.tasks = await listTasks()
    state.total = state.tasks.length
  } finally {
    state.loading = false
  }
}

async function fetchTasksPaginated(page?: number) {
  if (page !== undefined) state.currentPage = page
  state.loading = true
  try {
    const result = await listTasksPaginated({
      page: state.currentPage,
      page_size: state.pageSize,
      status: state.filters.status || undefined,
      search: state.filters.search || undefined,
      task_type: state.filters.taskType || undefined,
    })
    state.tasks = result.items
    state.total = result.total
  } finally {
    state.loading = false
  }
}

function setFilters(newFilters: Partial<TaskFilters>) {
  Object.assign(state.filters, newFilters)
  state.currentPage = 1
}

async function createTask(request: TaskRequest): Promise<TaskStatus> {
  const result = await apiCreateTask(request)
  state.tasks.unshift(result)
  state.total += 1
  return result
}

async function deleteTask(taskId: string) {
  await apiDeleteTask(taskId)
  state.tasks = state.tasks.filter(t => t.task_id !== taskId)
  state.total = Math.max(0, state.total - 1)
}

async function cancelTask(taskId: string) {
  await apiCancelTask(taskId)
}

async function batchDeleteTasks(taskIds: string[]): Promise<string[]> {
  const { deleted } = await apiBatchDeleteTasks(taskIds)
  state.tasks = state.tasks.filter(t => !deleted.includes(t.task_id))
  state.total = Math.max(0, state.total - deleted.length)
  return deleted
}

function addTask(task: TaskStatus) {
  state.tasks.unshift(task)
  state.total += 1
}

export function useTaskStore() {
  return {
    get tasks() { return state.tasks },
    set tasks(v) { state.tasks = v },
    get loading() { return state.loading },
    set loading(v) { state.loading = v },
    get total() { return state.total },
    set total(v) { state.total = v },
    get currentPage() { return state.currentPage },
    set currentPage(v) { state.currentPage = v },
    get pageSize() { return state.pageSize },
    set pageSize(v) { state.pageSize = v },
    get filters() { return state.filters },
    set filters(v) { state.filters = v },

    get totalPages() { return totalPages.value },
    get sortedTasks() { return sortedTasks.value },
    get recentTasks() { return recentTasks.value },
    get runningCount() { return runningCount.value },
    get pendingCount() { return pendingCount.value },
    get completedCount() { return completedCount.value },
    get failedCount() { return failedCount.value },
    get singleCaseCount() { return singleCaseCount.value },
    get multiCaseCount() { return multiCaseCount.value },
    get singlePlanCount() { return singlePlanCount.value },
    get multiPlanCount() { return multiPlanCount.value },
    get hasRunning() { return hasRunning.value },

    fetchTasks,
    fetchTasksPaginated,
    setFilters,
    createTask,
    deleteTask,
    cancelTask,
    batchDeleteTasks,
    addTask,
  }
}
