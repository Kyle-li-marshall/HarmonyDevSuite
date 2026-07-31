import { describe, expect, it } from 'vitest'

import { migrationArtifactFamily } from '../src/features/tasks/artifactPresentation'


describe('migrationArtifactFamily', () => {
  it('distinguishes ArkTS and KMP workflows', () => {
    expect(migrationArtifactFamily('full-migration-android-to-arkts')).toBe('arkts')
    expect(migrationArtifactFamily('incremental-feature-arkts')).toBe('arkts')
    expect(migrationArtifactFamily('full-migration-android-to-kmp')).toBe('kmp')
    expect(migrationArtifactFamily('android-to-kmp-e2e')).toBe('kmp')
  })

  it('keeps unrelated workflows generic', () => {
    expect(migrationArtifactFamily('e2e-test-design')).toBe('default')
    expect(migrationArtifactFamily(undefined)).toBe('default')
  })
})
