import { describe, expect, it } from 'vitest'

import { normalizeFeatureTree } from '../src/utils/featureTree'


describe('normalizeFeatureTree', () => {
  it('normalizes app-testcase payloads with L-prefixed levels', () => {
    const nodes = normalizeFeatureTree({
      app_name: 'NewPipe',
      tree: [
        {
          name: '下载',
          level: 'L1',
          children: [
            {
              name: '更多',
              level: 'L2',
              source_files: [],
              children: [
                {
                  name: 'MD5',
                  level: 'L3',
                  source_file: 'app/src/main/res/menu/mission.xml',
                  raw_identifier: 'md5',
                },
              ],
            },
          ],
        },
      ],
    })

    expect(nodes).toHaveLength(1)
    expect(nodes[0].label).toBe('下载')
    expect(nodes[0].level).toBe(1)
    expect(nodes[0].children[0].level).toBe(2)
    expect(nodes[0].children[0].children[0].sourceFile).toBe(
      'app/src/main/res/menu/mission.xml',
    )
  })

  it('accepts common imported wrapper shapes', () => {
    const fromFeatureTreeKey = normalizeFeatureTree({
      feature_tree: {
        children: [
          {
            title: '搜索',
            children: [
              {
                label: '富文本清理',
                source_files: [{ path: 'SearchFragment.java' }],
              },
            ],
          },
        ],
      },
    })
    const fromFeaturesKey = normalizeFeatureTree({
      features: [
        { name: '播放', child_features: [{ name: '小窗播放' }] },
      ],
    })

    expect(fromFeatureTreeKey[0].label).toBe('搜索')
    expect(fromFeatureTreeKey[0].children[0].sourceFiles[0]).toBe(
      'SearchFragment.java',
    )
    expect(fromFeaturesKey[0].children[0].label).toBe('小窗播放')
  })
})
