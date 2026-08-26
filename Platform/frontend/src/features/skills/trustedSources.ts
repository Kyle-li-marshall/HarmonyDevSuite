export interface ExternalSkillSourceIdentity {
  developer?: string | null
  externalId?: string | null
  repository?: string | null
}

export const TRUSTED_EXTERNAL_SKILL_PUBLISHERS = [
  'openharmony',
  'openharmony-skills',
  'openharmony-sig',
  'harmonyos',
  'hmos',
] as const

const trustedPublishers = new Set<string>(TRUSTED_EXTERNAL_SKILL_PUBLISHERS)

function normalizePublisher(value: string | null | undefined): string {
  return String(value || '')
    .trim()
    .replace(/^@/, '')
    .toLowerCase()
}

function externalIdPublisher(externalId: string | null | undefined): string {
  return normalizePublisher(String(externalId || '').split('/')[0])
}

export function repositoryPublisher(repository: string | null | undefined): string {
  const value = String(repository || '').trim()
  if (!value) return ''

  try {
    const url = new URL(value)
    return normalizePublisher(url.pathname.split('/').filter(Boolean)[0])
  } catch {
    const scpStyle = value.match(/^[^@\s]+@[^:\s]+:([^/\s]+)\//)
    return normalizePublisher(scpStyle?.[1])
  }
}

export function isTrustedExternalSkillSource(
  identity: ExternalSkillSourceIdentity,
): boolean {
  const publishers = [
    normalizePublisher(identity.developer),
    externalIdPublisher(identity.externalId),
    repositoryPublisher(identity.repository),
  ]
  return publishers.some(publisher => trustedPublishers.has(publisher))
}
