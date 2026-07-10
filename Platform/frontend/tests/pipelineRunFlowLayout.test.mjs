import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

test('renders the pipeline execution flow inline without floating controls', async () => {
  const source = await readFile(new URL('../src/views/PipelineRunView.vue', import.meta.url), 'utf8')

  assert.match(source, /class="execution-flow-panel/)
  assert.match(source, /class="execution-flow-body/)
  assert.match(source, /<PipelineFlow\s+fullscreen/)
  assert.match(source, /@node-click="selectNode"/)
  assert.doesNotMatch(source, /flowPanelOpen/)
  assert.doesNotMatch(source, /flow-floating-panel/)
  assert.doesNotMatch(source, /mini-node-chip/)
})
