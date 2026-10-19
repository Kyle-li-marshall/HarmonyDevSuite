interface CatalogSkill {
  name: string
  description: string
  homepage?: string
  categoryName: string
  categoryKey: string
  tags: string[]
  capability: string
  isExternal: boolean
}

export function mergeMatrixCatalog<T extends CatalogSkill>(seeds: T[], remoteSkills: T[]): T[] {
  const byName = new Map(seeds.map(skill => [skill.name.toLowerCase(), skill]))
  for (const remote of remoteSkills) {
    const seed = byName.get(remote.name.toLowerCase())
    byName.set(remote.name.toLowerCase(), seed ? {
      ...seed,
      ...remote,
      description: remote.description || seed.description,
      homepage: remote.homepage || seed.homepage,
      categoryName: seed.categoryName,
      categoryKey: seed.categoryKey,
      tags: [...new Set([...seed.tags, ...remote.tags])],
      capability: seed.capability,
      isExternal: seed.isExternal,
    } : remote)
  }
  return [...byName.values()]
}

export function combineCatalogSkills<T extends { name: string }>(local: T[], external: T[]): T[] {
  const externalNames = new Set(external.map(skill => skill.name.toLowerCase()))
  return [...local.filter(skill => !externalNames.has(skill.name.toLowerCase())), ...external]
}
