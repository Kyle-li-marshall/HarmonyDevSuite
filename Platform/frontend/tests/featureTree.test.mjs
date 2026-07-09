import test from 'node:test'
import assert from 'node:assert/strict'
import { Buffer } from 'node:buffer'
import { readFile } from 'node:fs/promises'
import ts from 'typescript'

async function loadFeatureTreeModule() {
  const source = await readFile(new URL('../src/utils/featureTree.ts', import.meta.url), 'utf8')
  const output = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ES2022,
      target: ts.ScriptTarget.ES2020,
    },
  }).outputText
  return import(`data:text/javascript;base64,${Buffer.from(output).toString('base64')}`)
}

test('normalizes app-testcase feature tree payloads with L-prefixed levels', async () => {
  const { normalizeFeatureTree } = await loadFeatureTreeModule()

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

  assert.equal(nodes.length, 1)
  assert.equal(nodes[0].label, '下载')
  assert.equal(nodes[0].level, 1)
  assert.equal(nodes[0].children[0].level, 2)
  assert.equal(nodes[0].children[0].children[0].sourceFile, 'app/src/main/res/menu/mission.xml')
})

test('accepts common imported feature tree wrapper shapes', async () => {
  const { normalizeFeatureTree } = await loadFeatureTreeModule()

  const fromFeatureTreeKey = normalizeFeatureTree({
    feature_tree: {
      children: [
        { title: '搜索', children: [{ label: '富文本清理', source_files: [{ path: 'SearchFragment.java' }] }] },
      ],
    },
  })
  const fromFeaturesKey = normalizeFeatureTree({
    features: [
      { name: '播放', child_features: [{ name: '小窗播放' }] },
    ],
  })

  assert.equal(fromFeatureTreeKey[0].label, '搜索')
  assert.equal(fromFeatureTreeKey[0].children[0].sourceFiles[0], 'SearchFragment.java')
  assert.equal(fromFeaturesKey[0].children[0].label, '小窗播放')
})
