import type { ReportEvent } from '@/types'

const ACTION_MAP: Record<string, string> = {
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

export function toolLabel(ev: ReportEvent): string {
  const name = ev.data?.tool_name || ev.content.replace(/^Called:\s*/, '')
  const action = ev.data?.action || ev.data?.arguments?.action
  const label = ACTION_MAP[action] || action || name
  return label
}

export function buildStepNameMap(events: ReportEvent[], testSteps?: string): Map<number, string> {
  const map = new Map<number, string>()
  const fromTestSteps = testSteps ? parseTestSteps(testSteps) : new Map<number, string>()
  for (const [num, name] of fromTestSteps) {
    map.set(num, name)
  }
  for (const ev of events) {
    if (ev.event_type !== 'planner_tool_call') continue
    if (ev.step_number == null) continue
    if (fromTestSteps.has(ev.step_number)) continue
    const log = ev.data?.arguments?.log
    const name = log || toolLabel(ev) || ''
    map.set(ev.step_number, name)
  }
  return map
}

export function parseTestSteps(testSteps: string): Map<number, string> {
  const map = new Map<number, string>()
  if (!testSteps) return map
  const lines = testSteps.split('\n')
  let stepNum = 0
  for (const line of lines) {
    const trimmed = line.trim()
    if (!trimmed) continue
    const match = trimmed.match(/^(\d+)\.\s*(.+)$/)
    if (match) {
      stepNum = parseInt(match[1])
      map.set(stepNum, match[2].trim())
    } else if (stepNum > 0) {
      map.set(stepNum, map.get(stepNum) + ' ' + trimmed)
    }
  }
  return map
}