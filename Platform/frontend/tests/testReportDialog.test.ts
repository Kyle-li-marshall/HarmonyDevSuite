import { mount, flushPromises } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'

import TestReportDialog from '../src/components/TestReportDialog.vue'
import * as api from '../src/api'
import en from '../src/locales/en'
import zh from '../src/locales/zh'

vi.mock('../src/api', () => ({
  getTestExecutionStatus: vi.fn(),
  cancelTestExecution: vi.fn(),
  listTestReports: vi.fn(),
  getTestReportDetail: vi.fn(),
  getCaseHtmlUrl: vi.fn(),
  getSummaryHtmlUrl: vi.fn(),
}))

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  messages: {
    en: {
      common: { loading: 'Loading', cancel: 'Cancel' },
      pipeline: { completed: 'Completed', failed: 'Failed' },
      testExecution: { passed: 'Passed', failed: 'Failed', unknown: 'Unknown' },
      testReport: {
        title: 'Test Report',
        executionHistory: 'History',
        noExecutionRecords: 'No records',
        noReportTitle: 'No report',
        noReportDesc: 'No report',
        executionReport: 'Execution Report',
        passRate: 'Pass Rate',
        total: 'Total',
        running: 'Running',
        caseDetails: 'Case Details',
        caseCount: '{count} cases',
        loadingCases: 'Loading cases...',
        viewReport: 'View Report',
        viewSummaryReport: 'View Summary Report',
        summaryReport: 'Summary Report',
        noCaseData: 'No case data',
      },
    },
  },
})

describe('TestReportDialog', () => {
  it('has translated labels for the summary report in both locales', () => {
    expect(en.testReport.viewSummaryReport).toBe('View summary report')
    expect(en.testReport.summaryReport).toBe('Summary Report')
    expect(zh.testReport.viewSummaryReport).toBe('查看汇总报告')
    expect(zh.testReport.summaryReport).toBe('汇总报告')
  })

  beforeEach(() => {
    vi.mocked(api.getTestExecutionStatus).mockResolvedValue({
      data: { status: 'completed', total_cases: 2, progress: { executed: 2 } },
    })
    vi.mocked(api.cancelTestExecution).mockResolvedValue({ data: {} })
    vi.mocked(api.listTestReports).mockResolvedValue({
      data: [{
        exec_id: 'exec-1',
        timestamp: '2026_09_17_10_00_00',
        total_cases: 2,
        pass_count: 1,
        fail_count: 1,
        unknown_count: 0,
        pass_rate: '50.00%',
        start_time: '2026-09-17 10:00:00',
        end_time: '2026-09-17 10:02:00',
        avg_duration: 60,
        category: 'intent-test',
        case_count: 2,
        status: 'completed',
      }],
    })
    vi.mocked(api.getTestReportDetail).mockResolvedValue({
      data: {
        exec_id: 'exec-1',
        summary: {},
        cases: [],
        summary_html_available: true,
      },
    })
    vi.mocked(api.getCaseHtmlUrl).mockReturnValue('/case-html')
    vi.mocked(api.getSummaryHtmlUrl).mockReturnValue('/summary-html')
  })

  it('opens the generated summary HTML in the report viewer', async () => {
    const wrapper = mount(TestReportDialog, {
      props: { modelValue: false, taskId: 'task-1' },
      global: { plugins: [i18n] },
    })

    await wrapper.setProps({ modelValue: true })
    await flushPromises()
    await wrapper.get('.summary-report-btn').trigger('click')
    await nextTick()

    expect(api.getSummaryHtmlUrl).toHaveBeenCalledWith('task-1', 'exec-1')
    expect(document.querySelector('iframe')?.getAttribute('src')).toBe('/summary-html')

    wrapper.unmount()
  })
})
