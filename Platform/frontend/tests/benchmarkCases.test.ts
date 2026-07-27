import { describe, expect, it } from 'vitest'

import {
  benchmarkCases,
  findBenchmarkCase,
} from '../src/features/scenarios/benchmarkCases'


describe('benchmark case options', () => {
  it('exposes the Mifos XML to KMP case', () => {
    expect(
      findBenchmarkCase('mifos-mobile-accounts-list-detail-nav'),
    ).toEqual({
      id: 'mifos-mobile-accounts-list-detail-nav',
      name: 'Mifos Mobile · XML accounts → CMP/KMP',
    })
  })

  it('exposes the NewPipe Live to live-detail case without duplicate IDs', () => {
    expect(findBenchmarkCase('newpipe-live-list-live-detail')?.name).toBe(
      'NewPipe · Live → live detail',
    )
    expect(new Set(benchmarkCases.map(item => item.id)).size).toBe(
      benchmarkCases.length,
    )
  })
})
