export interface TestResultReviewCase {
  status?: string
  reason?: string
  original_status?: string
  original_reason?: string
  review_reason?: string
  review_error?: string
  root_cause?: { observation?: string }
}

export function originalFailureReason(caseResult: TestResultReviewCase): string {
  return String(caseResult.original_reason || caseResult.reason || '').trim()
}

export function reviewObservation(caseResult: TestResultReviewCase): string {
  return String(
    caseResult.review_reason
      || caseResult.root_cause?.observation
      || caseResult.review_error
      || '',
  ).trim()
}
