import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'


const source = readFileSync(
  new URL('../src/views/ScenarioSelectView.vue', import.meta.url),
  'utf8',
)

assert.match(
  source,
  /\['incremental-android-to-kmp',\s*'incremental-android-to-arkts'\]\.includes\(selectedScenario\.value\?\.id\)/,
  'KMP and HomeTrans incremental scenarios should share the feature-tree picker',
)

assert.match(
  source,
  /if \(\['incremental-android-to-kmp',\s*'incremental-android-to-arkts'\]\.includes\(s\.id\)\) scheduleFeatureTreeLoad/,
  'selecting either incremental scenario should load feature_tree.json',
)

assert.match(source, /@click="triggerFeatureTreeImport"/, 'feature-tree panel should expose import')
assert.match(source, /@click="generateFeatureTree"/, 'feature-tree panel should expose generation')
assert.match(source, /ref="featureTreeFileInput"/, 'feature-tree import should mount a file input')
assert.match(source, /async function generateFeatureTree\(\)/, 'generation button should start a project task')
assert.match(source, /\/generate-tree`/, 'generation should call the project generate-tree endpoint')
assert.match(source, /function stopFeatureTreePolling\(\)/, 'generation polling should be cleaned up')

const projectPathSelectors = source.match(/<el-select[\s\S]*?<\/el-select>/g) || []
const migrationPathSelectors = projectPathSelectors.filter(selector =>
  selector.includes('form.android_project_path') || selector.includes('form.target_project_path'),
)
assert.equal(migrationPathSelectors.length, 2, 'migration dialog should render source and target project selectors')
for (const selector of migrationPathSelectors) {
  assert.match(selector, /\ballow-create\b/, 'migration project selectors should accept pasted paths')
  assert.match(selector, /\bdefault-first-option\b/, 'pasted paths should be committed consistently')
}

console.log('HomeTrans feature-tree UI contract validated')
