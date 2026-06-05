import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { nextTick } from 'vue'

const {
  mockGetTaskCases,
  mockGetTaskSessionHistory,
  mockReadSessionFile,
} = vi.hoisted(() => ({
  mockGetTaskCases: vi.fn().mockResolvedValue([]),
  mockGetTaskSessionHistory: vi.fn().mockResolvedValue({ history: [] }),
  mockReadSessionFile: vi.fn().mockResolvedValue({ history: [] }),
}))

vi.mock('@/api', () => ({
  getTaskCases: (...args: any[]) => mockGetTaskCases(...args),
  getTaskSessionHistory: (...args: any[]) => mockGetTaskSessionHistory(...args),
  readSessionFile: (...args: any[]) => mockReadSessionFile(...args),
}))

vi.mock('@/ui', () => ({
  UiButton: {
    name: 'UiButton',
    props: ['type', 'size', 'loading', 'disabled', 'text'],
    template: '<button :disabled="disabled" :data-type="type"><slot /></button>',
  },
  IconArrowLeft: { template: '<i />' },
  IconLoading: { template: '<i />' },
  IconWarning: { template: '<i />' },
  Toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('@/components/SessionViewer.vue', () => ({
  default: {
    name: 'SessionViewer',
    props: ['taskId', 'execIndex', 'dbPath'],
    template: '<div class="session-viewer" />',
  },
}))

import DebugSessionView from '@/views/DebugSessionView.vue'

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/sessions/:taskId?/:execIndex?',
        name: 'debug-session',
        component: DebugSessionView,
        props: true,
      },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' }, props: true },
      { path: '/', name: 'home', component: { template: '<div>Home</div>' } },
    ],
  })
}

function makeBatchCases(items: Array<Partial<{ exec_index: number; status: string; case_name: string }>> = []) {
  return items.map((item, i) => ({
    exec_index: item.exec_index ?? i + 1,
    uuid: `uuid-${i + 1}`,
    case_name: item.case_name ?? `用例${i + 1}`,
    category: 'smoke',
    test_steps: '打开应用',
    status: item.status ?? 'pending',
    duration_seconds: 0,
    reason: '',
  }))
}

async function mountView(taskId?: string, execIndex?: string) {
  const router = createTestRouter()
  const path = taskId
    ? (execIndex ? `/sessions/${taskId}/${execIndex}` : `/sessions/${taskId}`)
    : '/sessions'
  router.push(path)
  await router.isReady()
  const wrapper = mount(DebugSessionView, {
    props: { taskId, execIndex },
    global: { plugins: [router] },
  })
  await flushPromises()
  return { wrapper, router }
}

describe('DebugSessionView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('空白页（无 taskId）', () => {
    it('无 taskId 时应显示拖入区域', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.find('.drop-zone').exists()).toBe(true)
    })

    it('无 taskId 时不应显示 SessionViewer', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.findComponent({ name: 'SessionViewer' }).exists()).toBe(false)
    })

    it('无 taskId 时不应显示 CaseNavigator', async () => {
      const { wrapper } = await mountView()
      expect(wrapper.findComponent({ name: 'CaseNavigator' }).exists()).toBe(false)
    })
  })

  describe('单任务模式', () => {
    it('有 taskId 无批量用例时应显示 SessionViewer', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper } = await mountView('task-single')
      expect(wrapper.findComponent({ name: 'SessionViewer' }).exists()).toBe(true)
    })

    it('SessionViewer 应接收正确的 taskId 和默认 execIndex=1', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper } = await mountView('task-single')
      const viewer = wrapper.findComponent({ name: 'SessionViewer' })
      expect(viewer.props('taskId')).toBe('task-single')
      expect(viewer.props('execIndex')).toBe(1)
    })

    it('不显示 CaseNavigator', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper } = await mountView('task-single')
      expect(wrapper.findComponent({ name: 'CaseNavigator' }).exists()).toBe(false)
    })
  })

  describe('批量任务模式', () => {
    it('有批量用例时应显示 CaseNavigator', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
      ]))
      const { wrapper } = await mountView('task-batch')
      expect(wrapper.findComponent({ name: 'CaseNavigator' }).exists()).toBe(true)
    })

    it('默认选中第一个用例', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '第一个用例' },
        { exec_index: 2, case_name: '第二个用例' },
      ]))
      const { wrapper } = await mountView('task-batch')

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      expect(navigator.props('currentIndex')).toBe(1)
    })

    it('指定 execIndex 时应选中对应用例', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
        { exec_index: 3, case_name: '用例3' },
      ]))
      const { wrapper } = await mountView('task-batch', '2')

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      expect(navigator.props('currentIndex')).toBe(2)
    })

    it('无效 execIndex 时应回退到第一个用例', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
      ]))
      const { wrapper } = await mountView('task-batch', '99')

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      expect(navigator.props('currentIndex')).toBe(1)
    })

    it('应显示当前用例名称', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '微信登录' },
      ]))
      const { wrapper } = await mountView('task-batch')
      expect(wrapper.find('.case-name-badge').text()).toBe('微信登录')
    })

    it('SessionViewer 应接收 execIndex', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
      ]))
      const { wrapper } = await mountView('task-batch')
      const viewer = wrapper.findComponent({ name: 'SessionViewer' })
      expect(viewer.props('execIndex')).toBe(1)
    })
  })

  describe('用例切换', () => {
    it('切换用例时应更新 currentIndex', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
      ]))

      const { wrapper } = await mountView('task-batch')

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      await navigator.vm.$emit('selectCase', 2)
      await flushPromises()
      await nextTick()

      expect(navigator.props('currentIndex')).toBe(2)
    })

    it('切换到相同用例不应触发更新', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
      ]))

      const { wrapper } = await mountView('task-batch')

      const viewerBefore = wrapper.findComponent({ name: 'SessionViewer' })
      const keyBefore = viewerBefore.attributes('key') || viewerBefore.vm.$.vnode.key

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      await navigator.vm.$emit('selectCase', 1)
      await flushPromises()

      expect(navigator.props('currentIndex')).toBe(1)
    })

    it('切换用例后应更新路由', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '用例1' },
        { exec_index: 2, case_name: '用例2' },
      ]))

      const { wrapper, router } = await mountView('task-batch')

      const navigator = wrapper.findComponent({ name: 'CaseNavigator' })
      await navigator.vm.$emit('selectCase', 2)
      await flushPromises()

      expect(router.currentRoute.value.params.execIndex).toBe('2')
    })
  })

  describe('导航', () => {
    it('有 taskId 时点击返回应跳转到任务详情', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper, router } = await mountView('task-1')

      const backBtn = wrapper.find('.back-btn')
      await backBtn.trigger('click')
      await flushPromises()

      expect(router.currentRoute.value.name).toBe('task-detail')
    })

    it('无 taskId 时点击返回应回退', async () => {
      const { wrapper, router } = await mountView()

      const backBtn = wrapper.find('.back-btn')
      await backBtn.trigger('click')
      await flushPromises()

      expect(router.currentRoute.value.name).toBe('home')
    })
  })

  describe('单任务统一为批量模式 — 集成测试', () => {
    it('单任务（无 cases 返回空列表）SessionViewer 接收 execIndex=1', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper } = await mountView('task-single-unified')
      const viewer = wrapper.findComponent({ name: 'SessionViewer' })
      expect(viewer.exists()).toBe(true)
      expect(viewer.props('execIndex')).toBe(1)
    })

    it('单任务 sessionId 格式为 {task_id}_1（通过 SessionViewer props 验证）', async () => {
      mockGetTaskCases.mockResolvedValue([])
      const { wrapper } = await mountView('my-task-123')
      const viewer = wrapper.findComponent({ name: 'SessionViewer' })
      expect(viewer.props('taskId')).toBe('my-task-123')
      expect(viewer.props('execIndex')).toBe(1)
    })

    it('单任务有 1 个用例时不显示 CaseNavigator（仅 1 个用例无需导航）', async () => {
      mockGetTaskCases.mockResolvedValue(makeBatchCases([
        { exec_index: 1, case_name: '唯一用例' },
      ]))
      const { wrapper } = await mountView('task-one-case')
      expect(wrapper.findComponent({ name: 'CaseNavigator' }).exists()).toBe(false)
    })
  })

  describe('API 错误处理', () => {
    it('获取用例列表失败时不应崩溃', async () => {
      mockGetTaskCases.mockRejectedValue(new Error('Network error'))
      const { wrapper } = await mountView('task-1')
      expect(wrapper.find('.debug-session-page').exists()).toBe(true)
    })
  })
})
