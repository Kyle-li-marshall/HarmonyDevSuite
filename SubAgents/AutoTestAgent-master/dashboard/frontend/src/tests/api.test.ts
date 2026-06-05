import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'

vi.mock('axios', () => {
  const mockInstance = {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
    interceptors: {
      response: { use: vi.fn() },
    },
  }
  const mockAxios = {
    create: () => mockInstance,
  }
  return { default: mockAxios }
})

vi.mock('@/ui', () => ({
  Toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn(), info: vi.fn() },
}))

describe('API module structure', () => {
  it('should export all API functions', async () => {
    const api = await import('@/api')
    const functionNames = Object.keys(api)

    expect(functionNames).toContain('createTask')
    expect(functionNames).toContain('listTasks')
    expect(functionNames).toContain('getTask')
    expect(functionNames).toContain('deleteTask')
    expect(functionNames).toContain('getTaskLog')
    expect(functionNames).toContain('getConfig')
    expect(functionNames).toContain('getLocalConfig')
    expect(functionNames).toContain('updateLocalConfig')
    expect(functionNames).toContain('getReportUrl')
    expect(functionNames).toContain('createBatchPlan')
    expect(functionNames).toContain('listBatchPlans')
    expect(functionNames).toContain('getBatchPlan')
    expect(functionNames).toContain('getBatchPlanLog')
    expect(functionNames).toContain('deleteBatchPlan')
    expect(functionNames).toContain('getBatchReportUrl')
    expect(functionNames).toContain('listPlanResources')
    expect(functionNames).toContain('getPlanResource')
    expect(functionNames).toContain('createPlanResource')
  })

  it('getReportUrl should return correct URL pattern', async () => {
    const { getReportUrl } = await import('@/api')
    const url = getReportUrl('abc123')
    expect(url).toBe('/api/tasks/abc123/report')
  })

  it('getBatchReportUrl should return correct URL pattern', async () => {
    const { getBatchReportUrl } = await import('@/api')
    const url = getBatchReportUrl('plan456')
    expect(url).toBe('/api/batch/plans/plan456/report')
  })
})