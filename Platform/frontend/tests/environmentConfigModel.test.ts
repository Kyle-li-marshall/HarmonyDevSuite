import { describe, expect, it } from 'vitest'

import {
  assignEnvironmentConfig,
  createEnvironmentConfigForm,
} from '../src/features/environment/environmentConfigModel'


describe('environment configuration model', () => {
  it('keeps a dedicated DevEco path alongside the HDC path', () => {
    const form = createEnvironmentConfigForm()

    expect(form.platform.tools).toEqual({
      hdc_path: '',
      deveco_path: '',
    })
  })

  it('applies a loaded DevEco path without dropping local defaults', () => {
    const form = createEnvironmentConfigForm()
    const loaded = createEnvironmentConfigForm()
    loaded.platform.tools.hdc_path = '/sdk/hdc'
    loaded.platform.tools.deveco_path = '/Applications/DevEco-Studio.app'

    assignEnvironmentConfig(form, loaded)

    expect(form.platform.tools.hdc_path).toBe('/sdk/hdc')
    expect(form.platform.tools.deveco_path).toBe(
      '/Applications/DevEco-Studio.app',
    )
    expect(
      form.platform.autotest.hypium_mcp_startup_timeout_seconds,
    ).toBe(60)
  })

  it('applies a loaded verify model configuration', () => {
    const form = createEnvironmentConfigForm()
    const loaded = createEnvironmentConfigForm()
    loaded.autotest.verify_model.name = 'verify-model'
    loaded.autotest.verify_model.base_url = 'https://verify.example/v1'
    loaded.autotest.verify_model.video_enable = false

    assignEnvironmentConfig(form, loaded)

    expect(form.autotest.verify_model.name).toBe('verify-model')
    expect(form.autotest.verify_model.base_url).toBe('https://verify.example/v1')
    expect(form.autotest.verify_model.video_enable).toBe(false)
  })
})
