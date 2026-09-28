<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { TestCaseResult } from '../types'
import {
  originalFailureReason,
  hasAttributionData,
  rootCause,
  multiCauseChain,
  failureLocalization,
  deviationSteps,
  stateComparison,
  evidenceRows,
  macroJudgments,
  agentFindings,
  t95Checks,
} from '../features/tasks/testResultReview'

const { t } = useI18n()
const props = defineProps<{
  caseResult: TestCaseResult
  reviewArtifactUrl: (path: string | null | undefined) => string
}>()

const rc = computed(() => rootCause(props.caseResult))
const chain = computed(() => multiCauseChain(props.caseResult))
const loc = computed(() => failureLocalization(props.caseResult))
const deviations = computed(() => deviationSteps(props.caseResult))
const stateCmp = computed(() => stateComparison(props.caseResult))
const evidence = computed(() => evidenceRows(props.caseResult))
const macro = computed(() => macroJudgments(props.caseResult))
const findings = computed(() => agentFindings(props.caseResult))
const t95 = computed(() => t95Checks(props.caseResult))
const hasAttribution = computed(() => hasAttributionData(props.caseResult))

const shouldShowOrigReason = computed(() => {
  const reason = originalFailureReason(props.caseResult)
  if (!reason) return false
  return (props.caseResult.original_status || '').toUpperCase() === 'FAIL'
})

const rcParagraphs = computed(() => splitSentences(rc.value?.observation || ''))

function splitSentences(text: string): string[] {
  const parts = String(text || '').split(/(?<=[。！？；])/).map(s => s.trim()).filter(Boolean)
  return parts.length > 0 ? parts : (text ? [text] : [])
}

const REVIEW_SIGNAL_MAP: Record<string, string> = {
  mismatched_pass: '存疑通过',
  mismatched_fail: '存疑失败',
  false_pass_suspected: '疑似误判通过',
  false_fail_suspected: '疑似误判失败',
  consistent_pass: '一致通过',
  consistent_fail: '一致失败',
}

function reviewSignalLabel(signal: string): string {
  return REVIEW_SIGNAL_MAP[signal] || signal
}

const DEVIATION_TYPE_MAP: Record<string, string> = {
  tool_failed: '工具调用失败',
  wrong_target: '选错目标',
  false_verification: '错误放行',
  assertion_false_negative: '断言漏检',
  tool_result_mismatch: '工具结果不符',
  step_skipped: '跳过步骤',
}

function deviationTypeLabel(code: string): string {
  return DEVIATION_TYPE_MAP[code] || code
}

const ANCHOR_MAP: Record<string, string> = {
  root_cause_step: '根因步骤复核',
  unchecked_screenshot: '遗漏截图复核',
}

function anchorLabel(anchor: string): string {
  return ANCHOR_MAP[anchor] || ''
}

function humanizeEvidenceRef(ref: string): string {
  let s = String(ref || '').trim()
  if (!s) return ''
  s = s.replace(/tool_calls\[(\d+)\]/g, '工具调用$1')
  s = s.replace(/screenshots?\[([\d,\s]+)\]/g, (_m, g: string) => `截图${String(g).replace(/\s*/g, '').replace(/,/g, '、')}`)
  s = s.replace(/agent_log\[step=([\d,\s]+)\]/g, (_m, g: string) => `智能体日志 Step${String(g).trim()}`)
  s = s.replace(/agent_log\[([^\]]+)\]/g, '智能体日志$1')
  s = s.replace(/;/g, '；')
  return s
}

function humanizeEvidenceRefs(refs: string[] | undefined): string {
  if (!refs?.length) return ''
  return refs.map(humanizeEvidenceRef).filter(Boolean).join('；')
}

function hasMethodOrImage(ref: string): boolean {
  const s = String(ref || '')
  if (/screenshot|tool_calls|agent_log|step/i.test(s)) return true
  if (/delegate_skill|app-launch|verify|[\u4e00-\u9fa5]{2,}/.test(s)) return true
  return false
}

function deviationDotClass(type: string): string {
  if (type === 'tool_failed') return 'dev-dot warn'
  if (type === 'assertion_false_negative') return 'dev-dot block'
  return 'dev-dot warn'
}

function trustClass(trust: string): string {
  return trust === 'observed' ? 'evid-trust observed' : 'evid-trust agent_claim'
}

function findingDotClass(val: boolean): string {
  return val ? 'finding-dot true' : 'finding-dot false'
}

function findingValClass(val: boolean): string {
  return val ? 'finding-val yes' : 'finding-val no'
}

function findingLabel(val: boolean): string {
  return val ? t('testReport.yes') : t('testReport.no')
}

function chainRoleLabel(idx: number, total: number): string {
  if (total <= 1) return '原因'
  if (idx === 0) return '起因'
  if (idx === total - 1) return '结果'
  return '传导'
}

interface T95FlagView {
  title: string
  body: string
}

function toT95FlagViews(flags: unknown): T95FlagView[] {
  if (!Array.isArray(flags)) return []
  const views: T95FlagView[] = []
  for (const flag of flags) {
    if (typeof flag === 'string') {
      const label = DEVIATION_TYPE_MAP[flag] || flag
      if (label) views.push({ title: '复核标记', body: label })
      continue
    }
    if (flag && typeof flag === 'object') {
      const obj = flag as Record<string, unknown>
      const code = typeof obj.code === 'string' ? (DEVIATION_TYPE_MAP[obj.code] || obj.code) : ''
      const message = typeof obj.message === 'string' ? obj.message : ''
      if (code || message) {
        views.push({ title: code || '复核标记', body: message || code })
        continue
      }
      const discrepancy = typeof obj.discrepancy === 'string' ? obj.discrepancy : ''
      const anchor = typeof obj.anchor === 'string' ? anchorLabel(obj.anchor) : ''
      if (discrepancy) {
        views.push({ title: anchor ? `复核提示 · ${anchor}` : '复核提示', body: discrepancy })
        continue
      }
      const type = typeof obj.type === 'string' ? obj.type : ''
      const detail = typeof obj.detail === 'string' ? obj.detail : ''
      if (type || detail) {
        views.push({ title: type || '复核标记', body: detail || type })
        continue
      }
    }
  }
  return views
}

const t95FlagViews = computed(() => toT95FlagViews(props.caseResult.t95_flags))
</script>

<template>
  <div class="attribution-detail">
    <!-- 区域 1: 用例头部 -->
    <div class="card case-header-card">
      <div class="case-header">
        <span class="case-title">{{ caseResult.case_name || caseResult.uuid }}</span>
        <span class="case-id">{{ caseResult.uuid }}</span>
        <span class="badge fail" v-if="caseResult.original_status === 'FAIL'">FAIL</span>
        <span class="badge pass" v-else-if="caseResult.original_status === 'PASS'">PASS</span>
        <span class="badge unknown" v-else>{{ caseResult.original_status || 'UNKNOWN' }}</span>
        <span class="badge category" v-if="caseResult.root_cause_category_level2">{{ caseResult.root_cause_category_level2 }}</span>
        <span class="badge disposition" v-if="caseResult.disposition">{{ caseResult.disposition }}</span>
      </div>
      <div class="case-signal" v-if="caseResult.review_signal">
        <span class="signal-label">复核信号：</span>
        <span class="signal-value">{{ reviewSignalLabel(caseResult.review_signal) }}</span>
      </div>
    </div>

    <!-- 区域 2: 原始失败原因（仅 FAIL 时展示，避免 PASS 下还挂失败原因） -->
    <div class="card" v-if="shouldShowOrigReason">
      <div class="card-body">
        <div class="section-label">{{ t('testReport.originalFailureReason') }}</div>
        <div class="orig-reason-box">
          <div class="orig-reason-text">{{ originalFailureReason(caseResult) }}</div>
        </div>
      </div>
    </div>

    <template v-if="hasAttribution">
      <!-- 区域 3: 根因分析（去掉字段名，大段拆句） -->
      <div class="card" v-if="rc">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.rootCauseAnalysis') }}</div>
          <div class="rc-box">
            <p class="rc-para" v-for="(p, idx) in rcParagraphs" :key="idx">{{ p }}</p>
          </div>
        </div>
      </div>

      <!-- 区域 4: 多因因果链（起因 → 传导 → 结果） -->
      <div class="card" v-if="chain.length > 0">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.causeChain') }}</div>
          <div class="chain-list">
            <template v-for="(item, idx) in chain" :key="idx">
              <div class="chain-item">
                <div class="chain-num">{{ idx + 1 }}</div>
                <div class="chain-content">
                  <span class="chain-role" :class="idx === chain.length - 1 ? 'effect' : 'cause'">{{ chainRoleLabel(idx, chain.length) }}</span>
                  <div class="chain-obs">{{ item.observation }}</div>
                  <div class="chain-evidence" v-if="hasMethodOrImage(item.evidence_ref)">{{ humanizeEvidenceRef(item.evidence_ref) }}</div>
                </div>
              </div>
              <div class="chain-arrow" v-if="idx < chain.length - 1">↓</div>
            </template>
          </div>
        </div>
      </div>

      <!-- 区域 5: 故障定位（类型中文徽标，证据中文改写） -->
      <div class="card" v-if="loc">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.failureLocalization') }}</div>
          <div class="loc-meta">
            <div class="loc-meta-item" v-if="loc.first_deviation_step">
              <span class="loc-meta-label">{{ t('testReport.firstDeviation') }}</span>
              <span class="loc-meta-value danger">Step {{ loc.first_deviation_step }}</span>
            </div>
            <div class="loc-meta-item" v-if="loc.blocking_step">
              <span class="loc-meta-label">{{ t('testReport.blockingStep') }}</span>
              <span class="loc-meta-value danger">Step {{ loc.blocking_step }}</span>
            </div>
            <div class="loc-meta-item" v-if="loc.deviation_type">
              <span class="loc-meta-label">{{ t('testReport.deviationType') }}</span>
              <span class="loc-meta-value">{{ deviationTypeLabel(loc.deviation_type) }}</span>
            </div>
          </div>

          <div class="dev-timeline" v-if="deviations.length > 0">
            <div class="dev-row" v-for="(dev, idx) in deviations" :key="idx">
              <div :class="deviationDotClass(dev.deviation_type)">{{ dev.step }}</div>
              <div class="dev-content">
                <div class="dev-summary">
                  {{ dev.summary }}
                  <span class="dev-type" :class="dev.deviation_type">{{ deviationTypeLabel(dev.deviation_type) }}</span>
                </div>
                <div class="dev-refs" v-if="humanizeEvidenceRefs(dev.evidence_refs)">{{ humanizeEvidenceRefs(dev.evidence_refs) }}</div>
              </div>
            </div>
          </div>

          <div class="state-compare" v-if="stateCmp">
            <div class="state-box exp">
              <div class="state-label">{{ t('testReport.expectedState') }}</div>
              <div class="state-text">{{ stateCmp.expected }}</div>
            </div>
            <div class="state-box act">
              <div class="state-label">{{ t('testReport.actualState') }}</div>
              <div class="state-text">{{ stateCmp.actual }}</div>
            </div>
          </div>
        </div>
      </div>

      <!-- 区域 6: 证据链 -->
      <div class="card" v-if="evidence.length > 0">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.evidenceChain') }}</div>
          <div class="evid-table-wrap">
            <table class="evid-table">
              <thead>
                <tr>
                  <th>{{ t('testReport.sourceType') }}</th>
                  <th>{{ t('testReport.sourceTrust') }}</th>
                  <th>{{ t('testReport.sourcePurpose') }}</th>
                  <th>Key</th>
                  <th>{{ t('testReport.description') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, idx) in evidence" :key="idx">
                  <td>{{ item.source_type }}</td>
                  <td><span :class="trustClass(item.source_trust)">{{ item.source_trust }}</span></td>
                  <td>{{ item.source_purpose }}</td>
                  <td class="evid-key">{{ item.key }}</td>
                  <td>{{ item.description }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <!-- 区域 7: 宏观判断 -->
      <div class="card" v-if="macro">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.macroJudgment') }}</div>
          <div class="macro-grid">
            <div class="macro-item">
              <span class="macro-icon" :class="macro.page_identity_match ? 'yes' : 'no'">{{ macro.page_identity_match ? '✓' : '✗' }}</span>
              <span class="macro-label">{{ t('testReport.pageIdentityMatch') }}</span>
            </div>
            <div class="macro-item">
              <span class="macro-icon" :class="!macro.blocking_dialog ? 'yes' : 'no'">{{ macro.blocking_dialog ? '✗' : '✓' }}</span>
              <span class="macro-label">{{ t('testReport.blockingDialog') }}</span>
            </div>
            <div class="macro-item">
              <span class="macro-icon" :class="!macro.abnormal_state ? 'yes' : 'no'">{{ macro.abnormal_state ? '✗' : '✓' }}</span>
              <span class="macro-label">{{ t('testReport.abnormalState') }}</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 区域 8: Agent 行为分析（恢复步骤有意义才展示） -->
      <div class="card" v-if="findings">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.agentFindings') }}</div>
          <div class="findings-grid">
            <div class="finding">
              <div :class="findingDotClass(findings.false_fail_suspected)"></div>
              <span class="finding-label">{{ t('testReport.falseFailSuspected') }}</span>
              <span :class="findingValClass(findings.false_fail_suspected)">{{ findingLabel(findings.false_fail_suspected) }}</span>
            </div>
            <div class="finding">
              <div :class="findingDotClass(findings.false_pass_suspected)"></div>
              <span class="finding-label">{{ t('testReport.falsePassSuspected') }}</span>
              <span :class="findingValClass(findings.false_pass_suspected)">{{ findingLabel(findings.false_pass_suspected) }}</span>
            </div>
            <div class="finding">
              <div :class="findingDotClass(findings.step_skipped)"></div>
              <span class="finding-label">{{ t('testReport.stepSkipped') }}</span>
              <span :class="findingValClass(findings.step_skipped)">{{ findingLabel(findings.step_skipped) }}</span>
            </div>
            <div class="finding">
              <div :class="findingDotClass(!findings.reasoning_sound)"></div>
              <span class="finding-label">{{ t('testReport.reasoningSound') }}</span>
              <span :class="findingValClass(findings.reasoning_sound)">{{ findingLabel(findings.reasoning_sound) }}</span>
            </div>
            <div class="finding">
              <div :class="findingDotClass(findings.pairing_anomaly)"></div>
              <span class="finding-label">{{ t('testReport.pairingAnomaly') }}</span>
              <span :class="findingValClass(findings.pairing_anomaly)">{{ findingLabel(findings.pairing_anomaly) }}</span>
            </div>
            <div class="finding">
              <div :class="findingDotClass(findings.final_judgment_corroborated)"></div>
              <span class="finding-label">{{ t('testReport.finalJudgmentCorroborated') }}</span>
              <span :class="findingValClass(findings.final_judgment_corroborated)">{{ findingLabel(findings.final_judgment_corroborated) }}</span>
            </div>
          </div>
          <div class="findings-meta" v-if="findings.wrong_target_steps?.length">
            <span class="findings-meta-item">错误目标步骤：第 {{ findings.wrong_target_steps.join('、') }} 步</span>
          </div>
          <div class="finding-notes" v-if="findings.notes">{{ findings.notes }}</div>
        </div>
      </div>

      <!-- 区域 9: T95 独立抽查（anchor 中文化，无意义小字不再直出） -->
      <div class="card" v-if="t95.length > 0">
        <div class="card-body">
          <div class="section-label">{{ t('testReport.t95SpotChecks') }}</div>
          <div class="t95-list">
            <div class="t95-item" v-for="(check, idx) in t95" :key="idx">
              <div class="t95-step">{{ check.step }}</div>
              <div class="t95-content">
                <div class="t95-anchor" v-if="anchorLabel(check.anchor)">{{ anchorLabel(check.anchor) }}</div>
                <div class="t95-found">{{ check.found }}</div>
                <span class="t95-match" :class="check.matches_t7_claim ? 'true' : 'false'">
                  {{ check.matches_t7_claim ? t('testReport.t95Match') : t('testReport.t95Mismatch') }}
                </span>
              </div>
            </div>
          </div>
          <div class="t95-flags" v-if="t95FlagViews.length > 0 || caseResult.escalate_to_human">
            <div v-for="(view, idx) in t95FlagViews" :key="idx" class="t95-flag-card">
              <div class="t95-flag-title">{{ view.title }}</div>
              <div class="t95-flag-body">{{ view.body }}</div>
            </div>
            <span v-if="caseResult.escalate_to_human" class="t95-flag-item escalate">{{ t('testReport.escalateToHuman') }}</span>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.attribution-detail {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card {
  background: var(--bg-card, #fff);
  border: 1px solid var(--border-subtle, #e5e7eb);
  border-radius: 12px;
  overflow: hidden;
}

.card-body {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.section-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted, #9ca3af);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

/* === Case header === */
.case-header-card {
  padding: 16px 20px;
}

.case-header {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.case-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary, #111827);
}

.case-id {
  font-size: 13px;
  font-weight: 400;
  color: var(--text-muted, #9ca3af);
}

.badge {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 999px;
}

.badge.fail { background: rgba(239, 68, 68, 0.1); color: #ef4444; }
.badge.pass { background: rgba(52, 199, 89, 0.1); color: #34c759; }
.badge.unknown { background: rgba(156, 163, 175, 0.1); color: #9ca3af; }
.badge.category { background: rgba(245, 158, 11, 0.1); color: #f59e0b; font-weight: 500; }
.badge.disposition { background: rgba(124, 92, 224, 0.1); color: #7c5ce0; font-weight: 500; }

.case-signal {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
}

.signal-label { margin-right: 4px; }
.signal-value {
  display: inline-block;
  padding: 1px 10px;
  border-radius: 999px;
  background: rgba(245, 158, 11, 0.1);
  color: #b45309;
  font-weight: 600;
}

/* === Original reason === */
.orig-reason-box {
  background: rgba(239, 68, 68, 0.06);
  border-radius: 8px;
  padding: 12px 16px;
  border-left: 3px solid #ef4444;
}

.orig-reason-text {
  font-size: 14px;
  color: var(--text-secondary, #4b5563);
  line-height: 1.6;
  word-break: break-word;
}

/* === Root cause === */
.rc-box {
  background: rgba(124, 92, 224, 0.06);
  border-radius: 8px;
  padding: 16px;
  border-left: 3px solid #7c5ce0;
}

.rc-para {
  font-size: 14px;
  color: var(--text-primary, #111827);
  line-height: 1.8;
  margin: 0 0 8px;
}
.rc-para:last-child { margin-bottom: 0; }

/* === Chain === */
.chain-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.chain-item {
  display: flex;
  gap: 12px;
  padding: 12px;
  border-radius: 8px;
  background: var(--bg-page, #f9fafb);
  border: 1px solid var(--border-subtle, #f0f0f0);
}

.chain-num {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #7c5ce0;
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}

.chain-arrow {
  text-align: center;
  color: #7c5ce0;
  font-weight: 700;
  line-height: 1.2;
}

.chain-content { flex: 1; }
.chain-role {
  display: inline-block;
  font-size: 11px;
  font-weight: 700;
  padding: 1px 8px;
  border-radius: 999px;
  margin-bottom: 6px;
}
.chain-role.cause { background: rgba(245, 158, 11, 0.12); color: #b45309; }
.chain-role.effect { background: rgba(239, 68, 68, 0.1); color: #dc2626; }
.chain-obs { font-size: 14px; color: var(--text-primary, #111827); margin-bottom: 4px; line-height: 1.6; }
.chain-evidence { font-size: 12px; color: var(--text-muted, #9ca3af); }

/* === Localization === */
.loc-meta {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.loc-meta-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--bg-page, #f9fafb);
  border: 1px solid var(--border-subtle, #f0f0f0);
}

.loc-meta-label { font-size: 12px; color: var(--text-muted, #9ca3af); }
.loc-meta-value { font-size: 14px; font-weight: 500; }
.loc-meta-value.danger { color: #ef4444; font-family: 'JetBrains Mono', monospace; }

.dev-timeline {
  display: flex;
  flex-direction: column;
}

.dev-row {
  display: flex;
  gap: 12px;
  padding: 12px 0;
  position: relative;
}

.dev-row:not(:last-child)::after {
  content: '';
  position: absolute;
  left: 15px;
  top: 40px;
  bottom: -4px;
  width: 2px;
  background: var(--border-subtle, #e5e7eb);
}

.dev-dot {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
  z-index: 1;
}

.dev-dot.warn { background: rgba(245, 158, 11, 0.1); color: #f59e0b; border: 2px solid #f59e0b; }
.dev-dot.block { background: rgba(239, 68, 68, 0.1); color: #ef4444; border: 2px solid #ef4444; }

.dev-content { flex: 1; }
.dev-summary { font-size: 14px; margin-bottom: 4px; color: var(--text-primary, #111827); line-height: 1.5; }

.dev-type {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 999px;
  font-weight: 500;
  margin-left: 8px;
  background: rgba(245, 158, 11, 0.1);
  color: #b45309;
}

.dev-refs { font-size: 12px; color: var(--text-muted, #9ca3af); }

.state-compare {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}

.state-box {
  border-radius: 8px;
  padding: 12px;
  border: 1px solid var(--border-subtle, #e5e7eb);
}

.state-box.exp { background: rgba(52, 199, 89, 0.04); border-color: rgba(52, 199, 89, 0.2); }
.state-box.act { background: rgba(239, 68, 68, 0.04); border-color: rgba(239, 68, 68, 0.2); }

.state-label { font-size: 12px; font-weight: 600; margin-bottom: 4px; }
.state-box.exp .state-label { color: #34c759; }
.state-box.act .state-label { color: #ef4444; }
.state-text { font-size: 14px; color: var(--text-secondary, #4b5563); line-height: 1.5; }

/* === Evidence === */
.evid-table-wrap { overflow-x: auto; }

.evid-table {
  width: 100%;
  border-collapse: collapse;
}

.evid-table th {
  text-align: left;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted, #9ca3af);
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-subtle, #e5e7eb);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}

.evid-table td {
  font-size: 12px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border-subtle, #f0f0f0);
  color: var(--text-secondary, #4b5563);
}

.evid-table td.evid-key { font-family: 'JetBrains Mono', monospace; color: #4f6ef7; }

.evid-trust {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 999px;
  font-weight: 500;
}

.evid-trust.observed { background: rgba(52, 199, 89, 0.1); color: #34c759; }
.evid-trust.agent_claim { background: rgba(245, 158, 11, 0.1); color: #f59e0b; }

/* === Macro === */
.macro-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
}

.macro-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px;
  border-radius: 8px;
  background: var(--bg-page, #f9fafb);
  border: 1px solid var(--border-subtle, #f0f0f0);
}

.macro-icon { font-size: 20px; }
.macro-icon.yes { color: #34c759; }
.macro-icon.no { color: #ef4444; }
.macro-label { font-size: 12px; color: var(--text-muted, #9ca3af); text-align: center; }

/* === Findings === */
.findings-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
}

.finding {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background: var(--bg-page, #f9fafb);
  border: 1px solid var(--border-subtle, #f0f0f0);
}

.finding-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.finding-dot.true { background: #ef4444; }
.finding-dot.false { background: #34c759; }

.finding-label { font-size: 12px; color: var(--text-secondary, #4b5563); flex: 1; }
.finding-val { font-size: 12px; font-weight: 500; }
.finding-val.yes { color: #ef4444; }
.finding-val.no { color: #34c759; }

.findings-meta {
  display: flex;
  gap: 16px;
  font-size: 12px;
  color: var(--text-muted, #9ca3af);
}

.finding-notes {
  padding: 12px;
  background: var(--bg-page, #f9fafb);
  border-radius: 8px;
  font-size: 13px;
  color: var(--text-secondary, #4b5563);
  line-height: 1.5;
}

/* === T95 === */
.t95-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.t95-item {
  display: flex;
  gap: 12px;
  padding: 12px;
  border-radius: 8px;
  background: var(--bg-page, #f9fafb);
  border: 1px solid var(--border-subtle, #f0f0f0);
}

.t95-step {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  flex-shrink: 0;
  background: rgba(79, 110, 247, 0.08);
  color: #4f6ef7;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
}

.t95-content { flex: 1; }
.t95-anchor { font-size: 12px; color: var(--text-muted, #9ca3af); margin-bottom: 4px; }
.t95-found { font-size: 14px; color: var(--text-primary, #111827); margin-bottom: 4px; line-height: 1.6; }

.t95-match {
  font-size: 11px;
  font-weight: 500;
  padding: 1px 8px;
  border-radius: 999px;
}

.t95-match.true { background: rgba(52, 199, 89, 0.1); color: #34c759; }
.t95-match.false { background: rgba(239, 68, 68, 0.1); color: #ef4444; }

.t95-flags {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.t95-flag-card {
  background: rgba(245, 158, 11, 0.06);
  border: 1px solid rgba(245, 158, 11, 0.25);
  border-radius: 8px;
  padding: 10px 12px;
}

.t95-flag-title {
  font-size: 12px;
  font-weight: 700;
  color: #b45309;
  margin-bottom: 4px;
}

.t95-flag-body {
  font-size: 13px;
  color: var(--text-secondary, #4b5563);
  line-height: 1.6;
  word-break: break-word;
  white-space: pre-wrap;
}
.t95-flag-item.escalate { color: #ef4444; font-weight: 600; font-size: 12px; }
</style>
