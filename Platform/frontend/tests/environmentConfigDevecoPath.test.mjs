import assert from 'node:assert/strict'
import fs from 'node:fs'
import test from 'node:test'

const view = fs.readFileSync(new URL('../src/views/EnvironmentConfigView.vue', import.meta.url), 'utf8')
const types = fs.readFileSync(new URL('../src/types/index.ts', import.meta.url), 'utf8')
const zh = fs.readFileSync(new URL('../src/locales/zh.ts', import.meta.url), 'utf8')
const en = fs.readFileSync(new URL('../src/locales/en.ts', import.meta.url), 'utf8')

test('environment config exposes a DevEco path used as the HDC fallback', () => {
  assert.match(view, /deveco_path:\s*''/)
  assert.match(view, /v-model="form\.platform\.tools\.deveco_path"/)
  assert.match(view, /envConfig\.devecoPathHelp/)
  assert.match(types, /deveco_path:\s*string/)
  for (const locale of [zh, en]) {
    assert.match(locale, /devecoPath:/)
    assert.match(locale, /devecoPathPlaceholder:/)
    assert.match(locale, /devecoPathHelp:/)
  }
})
