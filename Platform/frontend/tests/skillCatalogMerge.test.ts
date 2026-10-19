import { describe, expect, it } from 'vitest'
import { combineCatalogSkills, mergeMatrixCatalog } from '../src/features/skills/catalogMerge'

const seed = {
  name: 'hmos-hyperstartup-adaptation',
  description: 'Curated description',
  homepage: 'https://gitcode.com/openharmony-skills/hmos-hyperstartup-adaptation',
  categoryName: 'HarmonyOS',
  categoryKey: 'matrix:hmos-hyperstartup-adaptation',
  tags: ['DFX', '性能优化'],
  capability: 'DFX Skills',
  isExternal: true,
  viewCount: undefined as number | undefined,
}

describe('Skill catalog merging', () => {
  it('keeps curated classification when Matrix omits metadata while updating counts', () => {
    const remote = {
      ...seed,
      description: '',
      homepage: '',
      categoryName: 'Matrix',
      categoryKey: 'matrix:remote-id',
      tags: ['热门'],
      capability: '其他',
      viewCount: 42,
    }
    const [merged] = mergeMatrixCatalog([seed], [remote])
    expect(merged).toMatchObject({
      description: 'Curated description',
      homepage: seed.homepage,
      categoryName: 'HarmonyOS',
      categoryKey: seed.categoryKey,
      capability: 'DFX Skills',
      viewCount: 42,
    })
    expect(merged.tags).toEqual(['DFX', '性能优化', '热门'])
  })

  it('shows a pulled local copy and its Matrix listing only once', () => {
    const local = [{ name: 'HMOS-HyperStartup-Adaptation', source: 'local' }, { name: 'mem-optimize', source: 'local' }]
    const external = [{ name: 'hmos-hyperstartup-adaptation', source: 'matrix' }]
    expect(combineCatalogSkills(local, external)).toEqual([local[1], external[0]])
  })
})
