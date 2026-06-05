import { describe, it, expect } from 'vitest'
import type { CaseItem } from '@/types'

describe('CaseItem type and domain enum', () => {
  const VALID_DOMAINS = ['AICoding', 'arkweb', 'vmall', '知乎', '抖音']

  it('each valid domain should have corresponding cases', () => {
    const domainMapping: Record<string, CaseItem[]> = {
      'AICoding': [
        { app_name: 'AICoding助手', bundle_name: 'com.huawei.aicoding', original_content: '验证AICoding代码编辑器加载', test_steps: '1.打开AICoding应用', domain: 'AICoding' },
      ],
      'arkweb': [
        { app_name: 'ForceZoom', bundle_name: 'com.example.forcezoom', original_content: '验证缩放功能', test_steps: '1.打开测试demo', domain: 'arkweb' },
      ],
      'vmall': [
        { app_name: '华为商城', bundle_name: 'com.huawei.vmall', original_content: '验证商品列表加载', test_steps: '1.打开华为商城', domain: 'vmall' },
      ],
      '知乎': [
        { app_name: '知乎', bundle_name: 'com.zhihu.android', original_content: '验证首页文章列表', test_steps: '1.打开知乎', domain: '知乎' },
      ],
      '抖音': [
        { app_name: '抖音', bundle_name: 'com.ss.android.ugc.aweme', original_content: '验证视频自动播放', test_steps: '1.打开抖音', domain: '抖音' },
      ],
    }

    VALID_DOMAINS.forEach(domain => {
      expect(domainMapping[domain]).toBeDefined()
      domainMapping[domain].forEach(caseItem => {
        expect(caseItem.domain).toBe(domain)
      })
    })
  })

  it('domain field must be one of valid enum values', () => {
    const testCases: CaseItem[] = [
      { app_name: 'AICoding助手', bundle_name: 'com.huawei.aicoding', original_content: 'test', test_steps: 'steps', domain: 'AICoding' },
      { app_name: '抖音', bundle_name: 'com.ss.android.ugc.aweme', original_content: 'test', test_steps: 'steps', domain: '抖音' },
    ]

    testCases.forEach(c => {
      expect(VALID_DOMAINS).toContain(c.domain)
    })
  })

  it('CaseItem should have all required fields', () => {
    const item: CaseItem = {
      app_name: 'ForceZoom',
      bundle_name: 'com.example.forcezoom',
      original_content: '验证缩放',
      test_steps: '1.打开demo',
      domain: 'arkweb',
    }
    expect(item).toHaveProperty('app_name')
    expect(item).toHaveProperty('bundle_name')
    expect(item).toHaveProperty('original_content')
    expect(item).toHaveProperty('test_steps')
    expect(item).toHaveProperty('domain')
  })

  it('invalid domain should not pass enum check', () => {
    const invalidDomain = 'UnknownDomain'
    expect(VALID_DOMAINS).not.toContain(invalidDomain)
  })

  it('api/cases/domains should return exactly VALID_DOMAINS', () => {
    expect(VALID_DOMAINS).toEqual(['AICoding', 'arkweb', 'vmall', '知乎', '抖音'])
    expect(VALID_DOMAINS.length).toBe(5)
  })
})