import { describe, expect, it } from 'vitest'

import { getTestReviewArtifactUrl } from '../src/api'
import { originalFailureReason, reviewObservation } from '../src/features/tasks/testResultReview'

describe('test result review presentation', () => {
  it('keeps the raw execution failure reason as the primary reason', () => {
    expect(originalFailureReason({
      status: 'FAIL',
      reason: '设备断开',
      original_reason: '设备断开',
      review_reason: '服务端返回错误',
    })).toBe('设备断开')
  })

  it('exposes reviewer observation separately', () => {
    expect(reviewObservation({
      review_reason: '服务端返回错误',
      root_cause: { observation: '更具体的审查观察' },
    })).toBe('服务端返回错误')
  })

  it('builds a path-safe URL for review artifacts', () => {
    expect(getTestReviewArtifactUrl('task-1', 'run-1', 'review/evidence-packages/case 1.json'))
      .toBe('/api/tasks/task-1/test-execution/reports/run-1/review/evidence-packages/case%201.json')
  })
})
