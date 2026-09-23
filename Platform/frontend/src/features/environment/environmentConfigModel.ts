import type { EnvironmentConfig } from '../../types'

export type AutotestModelKey = 'unified_model' | 'decision_model' | 'execute_model'

export function autotestModelKeys(agentMode: string): AutotestModelKey[] {
  return agentMode === 'layered'
    ? ['unified_model', 'decision_model', 'execute_model']
    : ['unified_model']
}

export function createEnvironmentConfigForm(): EnvironmentConfig {
  return {
    platform: {
      tools: {
        hdc_path: '',
        deveco_path: '',
      },
      autotest: {
        hypium_mcp_startup_timeout_seconds: 60,
      },
      ui_visual_alignment: {
        multimodal_model: {
          enabled: true,
          name: '',
          base_url: '',
          api_key: '',
          provider: 'openai',
          temperature: 0.1,
          max_tokens: 4096,
        },
      },
      figma: {
        token: '',
      },
    },
    autotest: {
      agent_mode: 'single',
      unified_model: {
        name: '',
        base_url: '',
        api_key: '',
        provider: 'openai',
        temperature: 0.1,
        top_p: 0.9,
        frequency_penalty: 0.5,
      },
      decision_model: {
        name: '',
        base_url: '',
        api_key: '',
        provider: 'openai',
        temperature: 0,
        top_p: 0.1,
        frequency_penalty: 1,
      },
      execute_model: {
        name: '',
        base_url: '',
        api_key: '',
        provider: 'mai-ui',
        max_steps: 3,
      },
      verify_model: {
        name: '',
        base_url: '',
        api_key: '',
        provider: 'openai',
        video_enable: true,
      },
    },
    paths: {
      runtime: '',
      autotest: '',
    },
  }
}

export function assignEnvironmentConfig(
  target: EnvironmentConfig,
  source: EnvironmentConfig,
): void {
  Object.assign(target.platform.tools, source.platform.tools)
  Object.assign(target.platform.autotest, source.platform.autotest)
  if (source.platform.ui_visual_alignment?.multimodal_model) {
    target.platform.ui_visual_alignment ||= {
      multimodal_model: createEnvironmentConfigForm()
        .platform
        .ui_visual_alignment!
        .multimodal_model,
    }
    Object.assign(
      target.platform.ui_visual_alignment.multimodal_model,
      source.platform.ui_visual_alignment.multimodal_model,
    )
  }
  if (source.platform.figma) {
    target.platform.figma = {
      ...source.platform.figma,
      token: source.platform.figma.token || '',
    }
  }
  if (source.platform.cangjie) {
    target.platform.cangjie = {
      ...source.platform.cangjie,
      // Masked secrets arrive as empty literals; keep them blank so the
      // password placeholder reflects the *_configured flag, not a stale value.
      context7_api_key: '',
      autotest_api_key: '',
      glm_api_key: '',
    }
  }
  target.autotest.agent_mode = source.autotest.agent_mode
  Object.assign(target.autotest.unified_model, source.autotest.unified_model)
  Object.assign(target.autotest.decision_model, source.autotest.decision_model)
  Object.assign(target.autotest.execute_model, source.autotest.execute_model)
  Object.assign(target.autotest.verify_model, source.autotest.verify_model)
  if (source.paths) target.paths = { ...source.paths }
}
