import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'


const here = path.dirname(fileURLToPath(import.meta.url))
const src = path.resolve(here, '../src')

function read(relativePath) {
  return fs.readFileSync(path.join(src, relativePath), 'utf8')
}

test('task API types accept a locked report language', () => {
  const api = read('api/index.ts')
  const types = read('types/index.ts')
  const declarations = api.match(/report_language(?:\?)?:\s*'zh'\s*\|\s*'en'/g) || []
  assert.equal(declarations.length, 3, 'standard, custom, and preview APIs must type report_language')
  assert.match(types, /interface TaskExecution[\s\S]*?report_language:\s*'zh'\s*\|\s*'en'/)
})

test('scenario task creation sends the current locale in every payload', () => {
  const source = read('views/ScenarioSelectView.vue')
  const taskCalls = source.match(/createTask\(\{[\s\S]*?\}\)/g) || []
  assert.ok(taskCalls.length > 0)
  for (const call of taskCalls) {
    assert.match(call, /report_language:\s*locale\.value\s*===\s*'en'/)
  }
})

test('test design and custom orchestration send the current locale', () => {
  for (const relativePath of [
    'components/TestDesignDialog.vue',
    'views/CustomOrchestrateView.vue',
  ]) {
    const source = read(relativePath)
    assert.match(source, /const\s*\{\s*t,\s*locale\s*\}\s*=\s*useI18n\(\)/)
    assert.match(source, /report_language:\s*locale\.value\s*===\s*'en'/)
  }
})

test('prompt previews use the current locale', () => {
  for (const relativePath of [
    'components/TestDesignDialog.vue',
    'views/ScenarioSelectView.vue',
  ]) {
    const source = read(relativePath)
    const previewCalls = source.match(/previewPrompt\(\{[\s\S]*?\}\)/g) || []
    assert.ok(previewCalls.length > 0)
    for (const call of previewCalls) {
      assert.match(call, /report_language:\s*locale\.value\s*===\s*'en'/)
    }
  }
})
