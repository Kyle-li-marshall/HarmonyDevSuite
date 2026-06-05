import { describe, it, expect } from 'vitest'
import type { CaseItem } from '@/types'

describe('Cases sort state management', () => {
  type SortBy = 'pass_rate' | 'total_runs' | 'avg_duration' | null
  type SortOrder = 'asc' | 'desc'

  function cycleSortOrder(sortBy: SortBy, sortOrder: SortOrder): { sortBy: SortBy; sortOrder: SortOrder } {
    if (!sortBy) {
      return { sortBy: 'pass_rate', sortOrder: 'desc' }
    } else if (sortOrder === 'desc') {
      return { sortBy, sortOrder: 'asc' }
    } else {
      return { sortBy: null, sortOrder: 'desc' }
    }
  }

  function setSortBy(field: SortBy, currentSortBy: SortBy, currentSortOrder: SortOrder): { sortBy: SortBy; sortOrder: SortOrder } {
    if (currentSortBy === field) {
      return { sortBy: field, sortOrder: currentSortOrder === 'desc' ? 'asc' : 'desc' }
    } else {
      return { sortBy: field, sortOrder: 'desc' }
    }
  }

  function applySort(cases: CaseItem[], history: Record<string, any>, sortBy: SortBy, sortOrder: SortOrder): CaseItem[] {
    const result = cases.map(c => {
      const hist = history[c.test_steps]
      return {
        ...c,
        pass_rate: hist ? hist.pass_rate : -1,
        total_runs: hist ? hist.total_runs : 0,
        avg_duration: hist ? hist.avg_duration : 0,
      }
    })

    if (!sortBy) return result

    const reverse = sortOrder !== 'asc'
    return [...result].sort((a, b) => {
      const va = a[sortBy] ?? -1
      const vb = b[sortBy] ?? -1
      return reverse ? (vb as number) - (va as number) : (va as number) - (vb as number)
    })
  }

  const mockHistory: Record<string, any> = {
    '步骤A': { pass_rate: 80, total_runs: 5, avg_duration: 30 },
    '步骤B': { pass_rate: 100, total_runs: 3, avg_duration: 10 },
    '步骤C': { pass_rate: 50, total_runs: 10, avg_duration: 60 },
  }

  const mockCases: CaseItem[] = [
    { app_name: 'AppA', bundle_name: 'com.a', original_content: 'A', test_steps: '步骤A', domain: 'AICoding' },
    { app_name: 'AppB', bundle_name: 'com.b', original_content: 'B', test_steps: '步骤B', domain: 'AICoding' },
    { app_name: 'AppC', bundle_name: 'com.c', original_content: 'C', test_steps: '步骤C', domain: 'arkweb' },
    { app_name: 'AppD', bundle_name: 'com.d', original_content: 'D', test_steps: '步骤D', domain: 'AICoding' },
  ]

  it('cycleSortOrder: null -> pass_rate desc', () => {
    const result = cycleSortOrder(null, 'desc')
    expect(result.sortBy).toBe('pass_rate')
    expect(result.sortOrder).toBe('desc')
  })

  it('cycleSortOrder: pass_rate desc -> pass_rate asc', () => {
    const result = cycleSortOrder('pass_rate', 'desc')
    expect(result.sortBy).toBe('pass_rate')
    expect(result.sortOrder).toBe('asc')
  })

  it('cycleSortOrder: pass_rate asc -> null (clear)', () => {
    const result = cycleSortOrder('pass_rate', 'asc')
    expect(result.sortBy).toBeNull()
    expect(result.sortOrder).toBe('desc')
  })

  it('setSortBy: new field sets desc', () => {
    const result = setSortBy('total_runs', 'pass_rate', 'desc')
    expect(result.sortBy).toBe('total_runs')
    expect(result.sortOrder).toBe('desc')
  })

  it('setSortBy: same field toggles order', () => {
    const result = setSortBy('pass_rate', 'pass_rate', 'desc')
    expect(result.sortBy).toBe('pass_rate')
    expect(result.sortOrder).toBe('asc')
  })

  it('applySort: pass_rate desc puts 100 first, -1 last', () => {
    const sorted = applySort(mockCases, mockHistory, 'pass_rate', 'desc')
    expect(sorted[0].pass_rate).toBe(100)
    expect(sorted[1].pass_rate).toBe(80)
    expect(sorted[2].pass_rate).toBe(50)
    expect(sorted[3].pass_rate).toBe(-1)
  })

  it('applySort: pass_rate asc puts -1 first, 100 last', () => {
    const sorted = applySort(mockCases, mockHistory, 'pass_rate', 'asc')
    expect(sorted[0].pass_rate).toBe(-1)
    expect(sorted[3].pass_rate).toBe(100)
  })

  it('applySort: total_runs desc', () => {
    const sorted = applySort(mockCases, mockHistory, 'total_runs', 'desc')
    expect(sorted[0].total_runs).toBe(10)
    expect(sorted[3].total_runs).toBe(0)
  })

  it('applySort: avg_duration desc', () => {
    const sorted = applySort(mockCases, mockHistory, 'avg_duration', 'desc')
    expect(sorted[0].avg_duration).toBe(60)
    expect(sorted[3].avg_duration).toBe(0)
  })

  it('applySort: null sortBy preserves order', () => {
    const sorted = applySort(mockCases, mockHistory, null, 'desc')
    expect(sorted.map(c => c.test_steps)).toEqual(['步骤A', '步骤B', '步骤C', '步骤D'])
  })

  it('applySort: empty cases returns empty', () => {
    const sorted = applySort([], mockHistory, 'pass_rate', 'desc')
    expect(sorted).toEqual([])
  })

  it('applySort: no history assigns default values', () => {
    const sorted = applySort(mockCases, {}, 'pass_rate', 'desc')
    sorted.forEach(c => {
      expect(c.pass_rate).toBe(-1)
      expect(c.total_runs).toBe(0)
      expect(c.avg_duration).toBe(0)
    })
  })
})
