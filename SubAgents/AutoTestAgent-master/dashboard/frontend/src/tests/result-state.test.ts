import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import CaseTimeline from '@/components/case/CaseTimeline.vue'
import CaseStepSidebar from '@/components/case/CaseStepSidebar.vue'

function computeResultState(status: string): 'pass' | 'fail' | 'unknown' {
  if (status === 'PASS') return 'pass'
  if (status === 'UNKNOWN' || status === 'completed') return 'unknown'
  return 'fail'
}

describe('resultState computed logic', () => {
  it('should return unknown for status completed (legacy data without case_result)', () => {
    expect(computeResultState('completed')).toBe('unknown')
  })

  it('should return pass for status PASS', () => {
    expect(computeResultState('PASS')).toBe('pass')
  })

  it('should return unknown for status UNKNOWN', () => {
    expect(computeResultState('UNKNOWN')).toBe('unknown')
  })

  it('should return fail for status FAIL', () => {
    expect(computeResultState('FAIL')).toBe('fail')
  })

  it('should return fail for status failed', () => {
    expect(computeResultState('failed')).toBe('fail')
  })

  it('should return fail for status cancelled', () => {
    expect(computeResultState('cancelled')).toBe('fail')
  })

  it('should return fail for unknown status values', () => {
    expect(computeResultState('')).toBe('fail')
    expect(computeResultState('error')).toBe('fail')
  })
})

describe('CaseTimeline three-state rendering', () => {
  const baseProps = {
    steps: [],
    isRunning: false,
    finalResult: '任务完成',
    lastObservation: null,
    screenshotHeight: 280,
    isImageFailed: () => false,
  }

  it('should show pass styles when resultState is pass', () => {
    const wrapper = mount(CaseTimeline, {
      props: { ...baseProps, resultState: 'pass' as const },
    })
    expect(wrapper.find('.timeline-success').exists()).toBe(true)
    expect(wrapper.find('.node-ok').exists()).toBe(true)
    expect(wrapper.find('.final-ok').exists()).toBe(true)
    expect(wrapper.text()).toContain('通过')
  })

  it('should show fail styles when resultState is fail', () => {
    const wrapper = mount(CaseTimeline, {
      props: { ...baseProps, resultState: 'fail' as const },
    })
    expect(wrapper.find('.timeline-fail').exists()).toBe(true)
    expect(wrapper.find('.node-fail').exists()).toBe(true)
    expect(wrapper.find('.final-err').exists()).toBe(true)
    expect(wrapper.text()).toContain('失败')
  })

  it('should show unknown styles when resultState is unknown', () => {
    const wrapper = mount(CaseTimeline, {
      props: { ...baseProps, resultState: 'unknown' as const },
    })
    expect(wrapper.find('.timeline-unknown').exists()).toBe(true)
    expect(wrapper.find('.node-unknown').exists()).toBe(true)
    expect(wrapper.find('.final-unknown').exists()).toBe(true)
    expect(wrapper.text()).toContain('未知')
  })

  it('should not show final result node when finalResult is null', () => {
    const wrapper = mount(CaseTimeline, {
      props: { ...baseProps, resultState: 'pass' as const, finalResult: null },
    })
    expect(wrapper.find('.tl-final').exists()).toBe(false)
  })
})

describe('CaseStepSidebar three-state rendering', () => {
  const baseProps = {
    steps: [{ step: 1, beforeScreenshot: null, afterScreenshot: null, observationScreenshot: null }],
    activeStep: 0,
    isRunning: false,
    finalResult: '任务完成',
  }

  it('should show pass styles for final result when resultState is pass', () => {
    const wrapper = mount(CaseStepSidebar, {
      props: { ...baseProps, resultState: 'pass' as const },
    })
    expect(wrapper.find('.sidebar-final-ok').exists()).toBe(true)
    expect(wrapper.find('.num-ok').exists()).toBe(true)
  })

  it('should show fail styles for final result when resultState is fail', () => {
    const wrapper = mount(CaseStepSidebar, {
      props: { ...baseProps, resultState: 'fail' as const },
    })
    expect(wrapper.find('.sidebar-final-fail').exists()).toBe(true)
    expect(wrapper.find('.num-fail').exists()).toBe(true)
  })

  it('should show unknown styles for final result when resultState is unknown', () => {
    const wrapper = mount(CaseStepSidebar, {
      props: { ...baseProps, resultState: 'unknown' as const },
    })
    expect(wrapper.find('.sidebar-final-unknown').exists()).toBe(true)
    expect(wrapper.find('.num-unknown').exists()).toBe(true)
  })

  it('should not show final result item when finalResult is null', () => {
    const wrapper = mount(CaseStepSidebar, {
      props: { ...baseProps, resultState: 'pass' as const, finalResult: null },
    })
    expect(wrapper.find('.sidebar-final-ok').exists()).toBe(false)
    expect(wrapper.find('.sidebar-final-fail').exists()).toBe(false)
    expect(wrapper.find('.sidebar-final-unknown').exists()).toBe(false)
  })
})
