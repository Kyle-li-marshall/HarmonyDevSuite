import { describe, it, expect } from 'vitest'
import type { PlanResource, PlanResourceDetail, TestCaseItem, CreatePlanResourceRequest } from '@/types'

describe('Types', () => {
  it('PlanResource should have required fields', () => {
    const resource: PlanResource = {
      filename: 'webview.json',
      category: 'webview',
      total_cases: 50,
      bundles: ['com.example.app'],
    }
    expect(resource.filename).toBe('webview.json')
    expect(resource.category).toBe('webview')
    expect(resource.total_cases).toBe(50)
    expect(resource.bundles).toHaveLength(1)
  })

  it('PlanResourceDetail should contain cases array', () => {
    const detail: PlanResourceDetail = {
      filename: 'webview.json',
      category: 'webview',
      cases: [],
      total_cases: 0,
    }
    expect(Array.isArray(detail.cases)).toBe(true)
  })

  it('TestCaseItem should have required fields', () => {
    const item: TestCaseItem = {
      app_name: 'MyApp',
      bundle_name: 'com.example.app',
      original_content: 'test original content',
      test_steps: 'step 1, step 2',
      domain: 'webview',
    }
    expect(item.app_name).toBeDefined()
    expect(item.test_steps).toBeDefined()
  })

  it('CreatePlanResourceRequest should accept category and cases', () => {
    const request: CreatePlanResourceRequest = {
      category: 'webview',
      cases: [],
    }
    expect(request.category).toBe('webview')
    expect(Array.isArray(request.cases)).toBe(true)
  })
})