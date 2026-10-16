import { describe, expect, it } from 'vitest'
import { getSummaryHtmlUrl } from '../src/api'

describe('summary HTML report URL', () => {
  it('encodes task and execution IDs as path segments', () => {
    expect(getSummaryHtmlUrl('task/1', 'exec #2')).toContain(
      '/tasks/task%2F1/test-execution/reports/exec%20%232/summary/html',
    )
  })
})
