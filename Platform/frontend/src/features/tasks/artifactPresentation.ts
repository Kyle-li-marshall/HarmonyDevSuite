export type MigrationArtifactFamily = 'arkts' | 'kmp' | 'default'

export function migrationArtifactFamily(
  scenarioId: string | null | undefined,
): MigrationArtifactFamily {
  const normalized = String(scenarioId || '').trim().toLowerCase()
  if (/(^|-)arkts($|-)/.test(normalized)) return 'arkts'
  if (/(^|-)kmp($|-)/.test(normalized)) return 'kmp'
  return 'default'
}
