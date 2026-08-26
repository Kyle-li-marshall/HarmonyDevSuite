import { describe, expect, it } from 'vitest'

import {
  isTrustedExternalSkillSource,
  repositoryPublisher,
} from '../src/features/skills/trustedSources'

describe('trusted external Skill sources', () => {
  it('accepts official publishers from developer, namespace, or repository owner', () => {
    expect(isTrustedExternalSkillSource({ developer: 'OpenHarmony' })).toBe(true)
    expect(isTrustedExternalSkillSource({ externalId: '@hmos/device-test' })).toBe(true)
    expect(isTrustedExternalSkillSource({
      repository: 'https://gitcode.com/openharmony-skills/hmos-jscrash-analysis.git',
    })).toBe(true)
    expect(isTrustedExternalSkillSource({
      repository: 'git@gitcode.com:openharmony-sig/example-skill.git',
    })).toBe(true)
  })

  it('rejects keyword lookalikes and untrusted personal accounts', () => {
    expect(isTrustedExternalSkillSource({
      developer: 'community-user',
      externalId: '@community-user/openharmony-helper',
      repository: 'https://gitcode.com/community-user/hmos-helper',
    })).toBe(false)
    expect(isTrustedExternalSkillSource({ developer: 'OpenHarmonyFans' })).toBe(false)
    expect(isTrustedExternalSkillSource({})).toBe(false)
  })

  it('extracts owners from supported repository URL styles', () => {
    expect(repositoryPublisher('https://github.com/HarmonyOS/demo')).toBe('harmonyos')
    expect(repositoryPublisher('git@gitcode.com:HMOS/demo.git')).toBe('hmos')
    expect(repositoryPublisher('not-a-repository')).toBe('')
  })
})
