import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import CaseNavigator from '@/components/debug/CaseNavigator.vue'
import type { BatchCaseResult } from '@/types'

function makeCases(items: Partial<BatchCaseResult>[] = []): BatchCaseResult[] {
  return items.map((item, i) => ({
    exec_index: item.exec_index ?? i + 1,
    uuid: item.uuid ?? `uuid-${i + 1}`,
    case_name: item.case_name ?? `用例${i + 1}`,
    category: 'smoke',
    test_steps: '打开应用',
    status: item.status ?? 'pending',
    duration_seconds: 0,
    reason: '',
    ...item,
  }))
}

describe('CaseNavigator', () => {
  describe('用例列表渲染', () => {
    it('应渲染所有用例项', () => {
      const cases = makeCases([
        { exec_index: 1, case_name: '登录测试', status: 'PASS' },
        { exec_index: 2, case_name: '搜索测试', status: 'FAIL' },
        { exec_index: 3, case_name: '退出测试', status: 'pending' },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      const items = wrapper.findAll('.navigator-item')
      expect(items.length).toBe(3)
    })

    it('应显示用例名称', () => {
      const cases = makeCases([
        { exec_index: 1, case_name: '登录测试' },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      expect(wrapper.find('.item-name').text()).toBe('登录测试')
    })

    it('应显示格式化的用例索引（三位数补零）', () => {
      const cases = makeCases([
        { exec_index: 1 },
        { exec_index: 12 },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      const indices = wrapper.findAll('.item-index')
      expect(indices[0].text()).toBe('001')
      expect(indices[1].text()).toBe('012')
    })

    it('应显示用例总数', () => {
      const cases = makeCases([
        { exec_index: 1 },
        { exec_index: 2 },
        { exec_index: 3 },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      expect(wrapper.find('.navigator-count').text()).toBe('3 个')
    })
  })

  describe('状态统计', () => {
    it('应正确统计通过和失败数量', () => {
      const cases = makeCases([
        { status: 'PASS' },
        { status: 'PASS' },
        { status: 'FAIL' },
        { status: 'pending' },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      const statNums = wrapper.findAll('.stat-num')
      expect(statNums[0].text()).toBe('2')
      expect(statNums[1].text()).toBe('1')
    })

    it('有待执行用例时显示待执行统计', () => {
      const cases = makeCases([
        { status: 'PASS' },
        { status: 'pending' },
        { status: 'running' },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      expect(wrapper.find('.stat-pending').exists()).toBe(true)
      const pendingStat = wrapper.find('.stat-pending .stat-num')
      expect(pendingStat.text()).toBe('2')
    })

    it('无待执行用例时隐藏待执行统计', () => {
      const cases = makeCases([
        { status: 'PASS' },
        { status: 'FAIL' },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      expect(wrapper.find('.stat-pending').exists()).toBe(false)
    })
  })

  describe('状态指示器', () => {
    it('PASS 用例显示 status-pass 类', () => {
      const cases = makeCases([{ status: 'PASS' }])
      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })
      expect(wrapper.find('.item-status-dot').classes()).toContain('status-pass')
    })

    it('FAIL 用例显示 status-fail 类', () => {
      const cases = makeCases([{ status: 'FAIL' }])
      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })
      expect(wrapper.find('.item-status-dot').classes()).toContain('status-fail')
    })

    it('running 用例显示 status-running 类', () => {
      const cases = makeCases([{ status: 'running' }])
      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })
      expect(wrapper.find('.item-status-dot').classes()).toContain('status-running')
    })

    it('pending 用例显示 status-pending 类', () => {
      const cases = makeCases([{ status: 'pending' }])
      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })
      expect(wrapper.find('.item-status-dot').classes()).toContain('status-pending')
    })
  })

  describe('选中状态', () => {
    it('当前选中用例应有 is-active 类', () => {
      const cases = makeCases([
        { exec_index: 1 },
        { exec_index: 2 },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 2 },
      })

      const items = wrapper.findAll('.navigator-item')
      expect(items[0].classes()).not.toContain('is-active')
      expect(items[1].classes()).toContain('is-active')
    })
  })

  describe('点击导航', () => {
    it('点击用例项应触发 selectCase 事件', async () => {
      const cases = makeCases([
        { exec_index: 1 },
        { exec_index: 2 },
      ])

      const wrapper = mount(CaseNavigator, {
        props: { taskId: 'task-1', cases, currentIndex: 1 },
      })

      await wrapper.findAll('.navigator-item')[1].trigger('click')
      expect(wrapper.emitted('selectCase')).toBeTruthy()
      expect(wrapper.emitted('selectCase')![0]).toEqual([2])
    })
  })
})
