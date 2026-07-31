export function presentAgentLogLine(rawLine: string): string | null {
  const line = String(rawLine || '')
  let value: any
  try {
    value = JSON.parse(line)
  } catch {
    return line
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) return line

  const type = String(value.type || '').toLowerCase()
  const part = value.part && typeof value.part === 'object' ? value.part : {}
  if (type === 'text') {
    const text = String(part.text || value.text || '').trim()
    return text || null
  }
  if (type === 'tool_use') {
    const state = part.state && typeof part.state === 'object' ? part.state : {}
    const status = String(state.status || 'running').toLowerCase()
    const marker = ['completed', 'success'].includes(status)
      ? '✓'
      : ['failed', 'error'].includes(status)
        ? '✗'
        : '→'
    const tool = String(part.tool || value.tool || 'tool').trim()
    const title = String(
      state.title || state.description || part.title || '',
    ).trim()
    return `${marker} ${tool}${title ? ` · ${title}` : ''}`
  }
  if (type === 'error' || type === 'failed') {
    const message = typeof value.error === 'object'
      ? value.error?.message || value.error?.name
      : value.error
    return `[ERROR] ${String(message || value.message || 'Agent error')}`
  }
  if (type === 'progress' || (value.phase && value.message)) {
    const phase = value.phase ? `[${value.phase}] ` : ''
    return `${phase}${String(value.message || '').trim()}`.trim() || null
  }
  return null
}
