/**
 * 任务类型分类测试 — Bug 修复回归测试
 *
 * Bug 描述：用例界面选择单个用例执行时，任务管理显示为"多用例"。
 * 根因：原代码使用 `cases?.length` 作为 truthy 判断，当 cases 长度为 1 时
 *       `1` 为 truthy，被错误归类为多用例。
 * 修复：统一改为 `(cases?.length ?? 0) > 1` 判断多用例，`<= 1` 判断单用例。
 *
 * 判断标准（与后端 routes/tasks.py 对齐）：
 * | 条件                                                     | 类型     |
 * |----------------------------------------------------------|----------|
 * | cases null/undefined/空/长度≤1，无 source_plans/comparison | 单用例   |
 * | cases 长度 > 1，无 source_plans                            | 多用例   |
 * | source_plans 长度 === 1                                    | 单计划   |
 * | source_plans 长度 > 1                                      | 多计划   |
 * | comparison_group_id 存在                                   | 对比组   |
 */

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import TaskView from '@/views/TaskView.vue'
import type { TaskStatus } from '@/types'

// ── Mock 设置 ──────────────────────────────────────────────────────────

const {
  mockListTasks,
  mockListTasksPaginated,
  mockCreateTask,
  mockDeleteTask,
  mockCancelTask,
  mockBatchDeleteTasks,
  mockConfirm,
  mockToast,
} = vi.hoisted(() => ({
  mockListTasks: vi.fn().mockResolvedValue([]),
  mockListTasksPaginated: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  mockCreateTask: vi.fn(),
  mockDeleteTask: vi.fn(),
  mockCancelTask: vi.fn(),
  mockBatchDeleteTasks: vi.fn(),
  mockConfirm: vi.fn().mockResolvedValue(true),
  mockToast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() },
}))

vi.mock('@/api', () => ({
  listTasks: (...args: any[]) => mockListTasks(...args),
  listTasksPaginated: (...args: any[]) => mockListTasksPaginated(...args),
  createTask: (...args: any[]) => mockCreateTask(...args),
  deleteTask: (...args: any[]) => mockDeleteTask(...args),
  cancelTask: (...args: any[]) => mockCancelTask(...args),
  batchDeleteTasks: (...args: any[]) => mockBatchDeleteTasks(...args),
}))

vi.mock('@/ui', () => ({
  UiButton: {
    name: 'UiButton',
    props: ['type', 'size', 'loading', 'disabled', 'text'],
    template: '<button :class="[$attrs.class]" :disabled="disabled"><slot /></button>',
  },
  UiInput: {
    name: 'UiInput',
    props: ['modelValue', 'type', 'rows', 'placeholder'],
    emits: ['update:modelValue'],
    template: '<input />',
  },
  UiCheckbox: {
    name: 'UiCheckbox',
    props: ['modelValue'],
    template: '<div class="ui-checkbox" />',
  },
  UiModal: {
    name: 'UiModal',
    props: ['modelValue', 'width', 'closeOnClickModal'],
    emits: ['update:modelValue', 'close'],
    template: '<div v-if="modelValue" class="ui-modal"><slot name="header" /><slot /><slot name="footer" /></div>',
  },
  UiPagination: {
    name: 'UiPagination',
    props: ['total', 'pageSize', 'currentPage'],
    template: '<div class="ui-pagination" />',
  },
  Toast: mockToast,
  confirm: (...args: any[]) => mockConfirm(...args),
}))

vi.mock('@/components/ComparisonCreateDialog.vue', () => ({
  default: {
    name: 'ComparisonCreateDialog',
    props: ['modelValue'],
    emits: ['update:modelValue', 'created'],
    template: '<div v-if="modelValue" class="comparison-dialog" />',
  },
}))

// ── 辅助函数 ──────────────────────────────────────────────────────────

function makeTask(overrides: Partial<TaskStatus> = {}): TaskStatus {
  return {
    task_id: 't-' + Math.random().toString(36).slice(2, 8),
    task: '测试任务',
    status: 'completed',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '',
    ...overrides,
  }
}

function createTestRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/tasks', name: 'tasks', component: TaskView },
      { path: '/tasks/:id', name: 'task-detail', component: { template: '<div>TaskDetail</div>' } },
      { path: '/comparison/:groupId', name: 'comparison-report', component: { template: '<div>Comparison</div>' } },
    ],
  })
}

async function mountTaskView(tasks: TaskStatus[] = []) {
  mockListTasks.mockResolvedValue(tasks)
  mockListTasksPaginated.mockResolvedValue({ items: tasks, total: tasks.length })

  const router = createTestRouter()
  router.push('/tasks')
  await router.isReady()
  const wrapper = mount(TaskView, {
    global: { plugins: [router] },
  })
  await flushPromises()
  return wrapper
}

// ── 测试用例 ──────────────────────────────────────────────────────────

describe('任务类型分类 — Bug 修复回归测试', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mockListTasks.mockResolvedValue([])
    mockListTasksPaginated.mockResolvedValue({ items: [], total: 0 })
    mockCreateTask.mockResolvedValue(makeTask())
  })

  describe('Source Badge 渲染（模板层）', () => {
    it('cases 为 undefined 时应显示"单用例"标签', async () => {
      const tasks = [makeTask({ task_id: 't1', cases: undefined })]
      const wrapper = await mountTaskView(tasks)
      const badges = wrapper.findAll('.source-badge')
      expect(badges.length).toBeGreaterThanOrEqual(1)
      expect(badges[0].classes()).toContain('source-single')
      expect(badges[0].text()).toBe('单用例')
    })

    it('cases 为 null 时应显示"单用例"标签', async () => {
      const tasks = [makeTask({ task_id: 't2', cases: null })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-single')
      expect(badge.text()).toBe('单用例')
    })

    it('cases 为空数组 [] 时应显示"单用例"标签', async () => {
      const tasks = [makeTask({ task_id: 't3', cases: [] })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-single')
      expect(badge.text()).toBe('单用例')
    })

    it('cases 长度为 1 时应显示"单用例"标签（核心 Bug 修复场景）', async () => {
      const tasks = [makeTask({
        task_id: 't4',
        cases: [{ case_name: '打开设置', test_steps: '步骤1' }],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      // 修复前：这里会显示"多用例"（因为 cases.length === 1 是 truthy）
      // 修复后：应显示"单用例"（因为 (1 ?? 0) <= 1）
      expect(badge.classes()).toContain('source-single')
      expect(badge.text()).toBe('单用例')
    })

    it('cases 长度为 2 时应显示"多用例"标签', async () => {
      const tasks = [makeTask({
        task_id: 't5',
        cases: [
          { case_name: '用例1', test_steps: '步骤1' },
          { case_name: '用例2', test_steps: '步骤2' },
        ],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-multi')
      expect(badge.text()).toBe('多用例')
    })

    it('cases 长度为 3 时应显示"多用例"标签', async () => {
      const tasks = [makeTask({
        task_id: 't6',
        cases: [
          { case_name: '用例1' },
          { case_name: '用例2' },
          { case_name: '用例3' },
        ],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-multi')
      expect(badge.text()).toBe('多用例')
    })

    it('有 source_plans（长度1）时应显示"单计划"标签，忽略 cases', async () => {
      const tasks = [makeTask({
        task_id: 't7',
        cases: [{ case_name: '用例1' }, { case_name: '用例2' }],
        source_plans: ['plan1.jsonl'],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-splan')
      expect(badge.text()).toBe('单计划')
    })

    it('有 source_plans（长度>1）时应显示"多计划"标签', async () => {
      const tasks = [makeTask({
        task_id: 't8',
        source_plans: ['plan1.jsonl', 'plan2.jsonl'],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-mplan')
      expect(badge.text()).toBe('多计划')
    })

    it('有 comparison_group_id 时应显示"对比组"标签', async () => {
      const tasks = [makeTask({
        task_id: 't9',
        comparison_group_id: 'cg-001',
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-comparison')
      expect(badge.text()).toBe('对比组')
    })

    it('同时有 comparison_group_id 和 source_plans 时，对比组优先级最高', async () => {
      const tasks = [makeTask({
        task_id: 't10',
        comparison_group_id: 'cg-002',
        source_plans: ['plan1.jsonl'],
        cases: [{ case_name: '用例1' }],
      })]
      const wrapper = await mountTaskView(tasks)
      const badge = wrapper.find('.source-badge')
      expect(badge.classes()).toContain('source-comparison')
    })
  })

  describe('Type Counts 统计（筛选芯片计数）', () => {
    it('应正确统计各类型任务数量', async () => {
      const tasks = [
        // 单用例：cases null/undefined/空/长度1
        makeTask({ task_id: 's1', cases: undefined }),
        makeTask({ task_id: 's2', cases: null }),
        makeTask({ task_id: 's3', cases: [] }),
        makeTask({ task_id: 's4', cases: [{ case_name: '单用例' }] }),
        // 多用例：cases 长度 > 1
        makeTask({ task_id: 'm1', cases: [{ case_name: 'a' }, { case_name: 'b' }] }),
        makeTask({ task_id: 'm2', cases: [{ case_name: 'a' }, { case_name: 'b' }, { case_name: 'c' }] }),
        // 单计划
        makeTask({ task_id: 'sp1', source_plans: ['plan1.jsonl'] }),
        // 多计划
        makeTask({ task_id: 'mp1', source_plans: ['plan1.jsonl', 'plan2.jsonl'] }),
        // 对比组
        makeTask({ task_id: 'cg1', comparison_group_id: 'cg-001' }),
      ]
      const wrapper = await mountTaskView(tasks)

      const chips = wrapper.findAll('.type-chip')
      // chips[0] = "全部"（无 .chip-count）
      // chips[1] = "单用例"
      // chips[2] = "多用例"
      // chips[3] = "单计划"
      // chips[4] = "多计划"
      // chips[5] = "对比组"

      // 跳过 chips[0]（"全部"没有 .chip-count 元素）
      const getChipCount = (idx: number) => {
        const el = chips[idx].find('.chip-count')
        return el.exists() ? el.text() : null
      }
      expect(getChipCount(1)).toBe('4')  // 单用例：s1, s2, s3, s4
      expect(getChipCount(2)).toBe('2')  // 多用例：m1, m2
      expect(getChipCount(3)).toBe('1')  // 单计划：sp1
      expect(getChipCount(4)).toBe('1')  // 多计划：mp1
      expect(getChipCount(5)).toBe('1')  // 对比组：cg1
    })

    it('cases 长度为 1 的任务不应被计入多用例（核心 Bug 修复验证）', async () => {
      const tasks = [
        makeTask({ task_id: 'only1', cases: [{ case_name: '唯一用例' }] }),
      ]
      const wrapper = await mountTaskView(tasks)

      const chips = wrapper.findAll('.type-chip')
      const singleCaseChipCount = chips[1].find('.chip-count').text()
      const multiCaseChipCount = chips[2].find('.chip-count').text()

      expect(singleCaseChipCount).toBe('1')  // 应计入单用例
      expect(multiCaseChipCount).toBe('0')     // 不应计入多用例
    })
  })

  describe('Stats Counts（状态统计卡片 — 按类型筛选后）', () => {
    it('筛选"单用例"时应只包含 cases 长度 ≤ 1 的任务', async () => {
      const tasks = [
        makeTask({ task_id: 'sc1', status: 'completed', cases: [{ case_name: '单' }] }),
        makeTask({ task_id: 'sc2', status: 'running', cases: [{ a: 1 }, { b: 2 }] }),
        makeTask({ task_id: 'sc3', status: 'completed', cases: undefined }),
      ]
      const wrapper = await mountTaskView(tasks)

      // 点击"单用例"芯片进行筛选
      const chips = wrapper.findAll('.type-chip')
      await chips[1].trigger('click') // 单用例
      await flushPromises()

      // 验证 API 被调用时传入了正确的 task_type 筛选参数
      const paginatedCalls = mockListTasksPaginated.mock.calls
      const lastCall = paginatedCalls[paginatedCalls.length - 1][0]
      expect(lastCall.task_type).toBe('single-case')
    })
  })

  describe('handleRerun 分支逻辑', () => {
    it('单用例任务重新执行时应创建简单任务（不含 cases）', async () => {
      const singleCaseTask = makeTask({
        task_id: 'rerun1',
        task: '打开设置',
        task_name: '单用例测试',
        status: 'completed',
        cases: [{ case_name: '唯一用例' }], // 长度 1 → 单用例
      })
      mockCreateTask.mockResolvedValue(makeTask({ task_id: 'new-1' }))
      const wrapper = await mountTaskView([singleCaseTask])

      // 找到重新执行按钮并点击
      const rerunBtn = wrapper.find('.row-action-btn:not(.action-danger)')
      await rerunBtn.trigger('click')
      await flushPromises()

      // 验证 createTask 被调用时没有传 cases（单用例走简单路径）
      expect(mockCreateTask).toHaveBeenCalledWith({
        task: '打开设置',
        task_name: '单用例测试',
      })
    })

    it('多用例任务重新执行时应创建批量任务（含 cases）', async () => {
      const multiCaseTask = makeTask({
        task_id: 'rerun2',
        task: '批量测试',
        task_name: '多用例测试',
        status: 'completed',
        cases: [{ case_name: '用例1' }, { case_name: '用例2' }], // 长度 2 → 多用例
        source_plans: ['plan.jsonl'],
        source_cases: ['case1', 'case2'],
      })
      mockCreateTask.mockResolvedValue(makeTask({ task_id: 'new-2' }))
      const wrapper = await mountTaskView([multiCaseTask])

      const rerunBtn = wrapper.find('.row-action-btn:not(.action-danger)')
      await rerunBtn.trigger('click')
      await flushPromises()

      // 验证 createTask 被调用时传入了 cases（多用例走批量路径）
      expect(mockCreateTask).toHaveBeenCalledWith({
        task: '批量测试',
        task_name: '多用例测试',
        cases: [{ case_name: '用例1' }, { case_name: '用例2' }],
        source_plans: ['plan.jsonl'],
        source_cases: ['case1', 'case2'],
      })
    })
  })

  describe('混合场景 — 多任务列表中的分类正确性', () => {
    it('各种 cases 长度的任务混合时，每个 badge 类型正确', async () => {
      const tasks = [
        makeTask({ task_id: 'mix1', cases: undefined }),
        makeTask({ task_id: 'mix2', cases: [] }),
        makeTask({ task_id: 'mix3', cases: [{ a: 1 }] }),
        makeTask({ task_id: 'mix4', cases: [{ a: 1 }, { b: 2 }] }),
        makeTask({ task_id: 'mix5', cases: [{ a: 1 }, { b: 2 }, { c: 3 }] }),
        makeTask({ task_id: 'mix6', source_plans: ['p1'] }),
        makeTask({ task_id: 'mix7', source_plans: ['p1', 'p2'] }),
        makeTask({ task_id: 'mix8', comparison_group_id: 'cg-1' }),
      ]
      const wrapper = await mountTaskView(tasks)

      const badges = wrapper.findAll('.source-badge')
      expect(badges.length).toBe(8)

      // 逐个验证 badge 类型
      expect(badges[0].classes()).toContain('source-single')      // undefined → 单用例
      expect(badges[1].classes()).toContain('source-single')      // [] → 单用例
      expect(badges[2].classes()).toContain('source-single')      // length=1 → 单用例（Bug 修复核心）
      expect(badges[3].classes()).toContain('source-multi')       // length=2 → 多用例
      expect(badges[4].classes()).toContain('source-multi')       // length=3 → 多用例
      expect(badges[5].classes()).toContain('source-splan')       // 单计划
      expect(badges[6].classes()).toContain('source-mplan')       // 多计划
      expect(badges[7].classes()).toContain('source-comparison')  // 对比组
    })
  })
})
