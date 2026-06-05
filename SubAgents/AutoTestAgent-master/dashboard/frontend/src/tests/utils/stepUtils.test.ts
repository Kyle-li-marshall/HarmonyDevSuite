import { describe, it, expect } from 'vitest'
import { toolLabel, buildStepNameMap, parseTestSteps } from '@/utils/stepUtils'
import type { ReportEvent } from '@/types'

describe('stepUtils - toolLabel', () => {
  it('应从 ACTION_MAP 返回已知 action 的中文标签', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '2026-01-01T00:00:00Z',
      content: 'Called: click',
      step_number: 1,
      data: { action: 'click', tool_name: 'harmony_click' },
    }
    expect(toolLabel(ev)).toBe('点击')
  })

  it('应从 ACTION_MAP 返回所有已映射的 action', () => {
    const actions = {
      click: '点击',
      swipe: '滑动',
      input_text: '输入',
      start_app: '启动应用',
      go_home: '回主屏',
      unlock_screen: '解锁',
      get_current_app: '获取应用',
      double_click: '双击',
      long_press: '长按',
      back: '返回',
      screenshot: '截图',
    }
    for (const [action, expected] of Object.entries(actions)) {
      const ev: ReportEvent = {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: '',
        step_number: 1,
        data: { action },
      }
      expect(toolLabel(ev)).toBe(expected)
    }
  })

  it('未知 action 应直接返回 action 字符串本身', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: '',
      step_number: 1,
      data: { action: 'custom_action' },
    }
    expect(toolLabel(ev)).toBe('custom_action')
  })

  it('无 action 时应返回 tool_name 作为标签', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: '',
      step_number: 1,
      data: { tool_name: 'harmony_adapter' },
    }
    expect(toolLabel(ev)).toBe('harmony_adapter')
  })

  it('content 以 "Called: " 开头时应去除前缀作为标签', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: 'Called: some_tool',
      step_number: 1,
      data: null,
    }
    expect(toolLabel(ev)).toBe('some_tool')
  })

  it('content 不以 "Called: " 开头时应直接使用 content', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: 'raw_content_text',
      step_number: 1,
      data: null,
    }
    expect(toolLabel(ev)).toBe('raw_content_text')
  })

  it('action 优先级高于 tool_name 和 content', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: 'Called: other_name',
      step_number: 1,
      data: { action: 'click', tool_name: 'harmony_click' },
    }
    // ACTION_MAP 有 click → '点击'
    expect(toolLabel(ev)).toBe('点击')
  })

  it('data 中 arguments.action 也应被识别', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: '',
      step_number: 1,
      data: { arguments: { action: 'swipe' } },
    }
    expect(toolLabel(ev)).toBe('滑动')
  })

  it('无 data 时应从 content 提取标签', () => {
    const ev: ReportEvent = {
      event_type: 'planner_tool_call',
      timestamp: '',
      content: 'Called: mcp_tool',
      step_number: 1,
      data: undefined,
    }
    expect(toolLabel(ev)).toBe('mcp_tool')
  })
})

describe('stepUtils - buildStepNameMap', () => {
  it('应从 planner_tool_call 事件提取 stepNumber → stepName 映射', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: 1,
        data: { action: 'click', arguments: { log: '点击搜索按钮' } },
      },
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: swipe',
        step_number: 2,
        data: { action: 'swipe', arguments: { log: '滑动到页面底部' } },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.get(1)).toBe('点击搜索按钮')
    expect(map.get(2)).toBe('滑动到页面底部')
    expect(map.size).toBe(2)
  })

  it('无 log 时应使用 toolLabel 作为名称', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: 1,
        data: { action: 'click' },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.get(1)).toBe('点击')
  })

  it('log 为空字符串时应使用 toolLabel 作为名称', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: 1,
        data: { action: 'click', arguments: { log: '' } },
      },
    ]
    const map = buildStepNameMap(events)
    // log='' → falsy, fall back to toolLabel → '点击'
    expect(map.get(1)).toBe('点击')
  })

  it('应跳过非 planner_tool_call 事件类型', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'model_response',
        timestamp: '',
        content: 'thinking...',
        step_number: 1,
        data: { action: 'click' },
      },
      {
        event_type: 'tool_result',
        timestamp: '',
        content: 'result data',
        step_number: 2,
        data: {},
      },
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: start_app',
        step_number: 3,
        data: { action: 'start_app' },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.size).toBe(1)
    expect(map.get(3)).toBe('启动应用')
    expect(map.has(1)).toBe(false)
    expect(map.has(2)).toBe(false)
  })

  it('应跳过 step_number 为 null 的事件', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: null,
        data: { action: 'click' },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.size).toBe(0)
  })

  it('应跳过 step_number 为 undefined 的事件', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        // step_number omitted → undefined
        data: { action: 'click' },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.size).toBe(0)
  })

  it('应正确处理 step_number=0 的步骤名称', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: start_app',
        step_number: 0,
        data: { action: 'start_app', arguments: { log: '启动抖音' } },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.get(0)).toBe('启动抖音')
    expect(map.size).toBe(1)
  })

  it('同一 step_number 有多个事件时，最后一个覆盖前面的', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: 1,
        data: { action: 'click', arguments: { log: '第一次点击' } },
      },
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: swipe',
        step_number: 1,
        data: { action: 'swipe', arguments: { log: '第二次滑动' } },
      },
    ]
    const map = buildStepNameMap(events)
    expect(map.get(1)).toBe('第二次滑动')
    expect(map.size).toBe(1)
  })

  it('空事件列表应返回空 Map', () => {
    const map = buildStepNameMap([])
    expect(map.size).toBe(0)
  })

  it('log 和 toolLabel 都为空字符串时，应存储空字符串', () => {
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: '',
        step_number: 5,
        data: { arguments: { log: '' } },
      },
    ]
    const map = buildStepNameMap(events)
    // log='' → '', toolLabel from content='' → '', name = '' || '' || '' = ''
    // 但 buildStepNameMap 中: const name = log || toolLabel(ev) || ''
    // '' || '' || '' → '' (all falsy, returns last fallback '')
    expect(map.get(5)).toBe('')
    // 注意: 在 ApiTestView 中 stepName='' 会被降级为 `Step ${stepNumber}`
  })
})

describe('stepUtils - parseTestSteps', () => {
  it('应解析标准格式的 test_steps 字符串', () => {
    const testSteps = '1.打开设置应用\n2.等待页面加载\n3.验证WLAN功能正常'
    const map = parseTestSteps(testSteps)
    expect(map.get(1)).toBe('打开设置应用')
    expect(map.get(2)).toBe('等待页面加载')
    expect(map.get(3)).toBe('验证WLAN功能正常')
    expect(map.size).toBe(3)
  })

  it('空字符串应返回空 Map', () => {
    const map = parseTestSteps('')
    expect(map.size).toBe(0)
  })

  it('应跳过空行', () => {
    const testSteps = '1.步骤一\n\n2.步骤二\n\n\n3.步骤三'
    const map = parseTestSteps(testSteps)
    expect(map.size).toBe(3)
    expect(map.get(2)).toBe('步骤二')
  })

  it('buildStepNameMap 传入 testSteps 时优先使用 testSteps 名称', () => {
    const testSteps = '1.打开设置\n2.等待加载\n3.验证WLAN'
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: start_app',
        step_number: 1,
        data: { action: 'start_app', arguments: { log: '点击WLAN选项' } },
      },
    ]
    const map = buildStepNameMap(events, testSteps)
    expect(map.get(1)).toBe('打开设置')
    expect(map.get(2)).toBe('等待加载')
    expect(map.get(3)).toBe('验证WLAN')
  })

  it('buildStepNameMap 传入 testSteps 时，testSteps 未覆盖的步骤由 planner_tool_call 补充', () => {
    const testSteps = '1.打开设置\n2.等待加载'
    const events: ReportEvent[] = [
      {
        event_type: 'planner_tool_call',
        timestamp: '',
        content: 'Called: click',
        step_number: 3,
        data: { action: 'click', arguments: { log: '点击WLAN选项' } },
      },
    ]
    const map = buildStepNameMap(events, testSteps)
    expect(map.get(1)).toBe('打开设置')
    expect(map.get(2)).toBe('等待加载')
    expect(map.get(3)).toBe('点击WLAN选项')
  })
})