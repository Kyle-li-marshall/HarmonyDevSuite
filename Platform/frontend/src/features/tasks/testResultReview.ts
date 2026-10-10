import type {
  TestCaseResult,
  CandidateDeviation,
  EvidenceChainItem,
  MacroJudgment,
  AgentOperationFindings,
  T95SpotCheck,
  RootCause,
  FailureLocalization,
} from '../../types'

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

export function hasAttributionData(c: TestCaseResult): boolean {
  return !!(c.root_cause || c.failure_localization || c.evidence_chain || c.agent_operation_findings)
}

export function rootCause(c: TestCaseResult): RootCause | null {
  return c.root_cause ?? null
}

export function multiCauseChain(c: TestCaseResult): NonNullable<RootCause['multi_cause_chain']> {
  return c.root_cause?.multi_cause_chain ?? []
}

export function failureLocalization(c: TestCaseResult): FailureLocalization | null {
  return c.failure_localization ?? null
}

export function deviationSteps(c: TestCaseResult): CandidateDeviation[] {
  return c.failure_localization?.candidate_deviations ?? []
}

export function stateComparison(c: TestCaseResult): { expected: string; actual: string } | null {
  const loc = c.failure_localization
  if (!loc || (!loc.expected_state && !loc.actual_state)) return null
  return { expected: loc.expected_state || '', actual: loc.actual_state || '' }
}

export function evidenceRows(c: TestCaseResult): EvidenceChainItem[] {
  return c.evidence_chain ?? []
}

export function macroJudgments(c: TestCaseResult): MacroJudgment | null {
  return c.macro_judgment ?? null
}

export function agentFindings(c: TestCaseResult): AgentOperationFindings | null {
  return c.agent_operation_findings ?? null
}

export function t95Checks(c: TestCaseResult): T95SpotCheck[] {
  return c.t95_spot_checks ?? []
}
