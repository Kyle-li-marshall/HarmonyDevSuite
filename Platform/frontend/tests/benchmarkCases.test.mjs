import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

test('benchmark selector exposes the Mifos XML to KMP case', async () => {
  const source = await readFile(
    new URL('../src/views/ScenarioSelectView.vue', import.meta.url),
    'utf8',
  )

  assert.match(source, /id: 'mifos-mobile-accounts-list-detail-nav'/)
  assert.match(source, /Mifos Mobile/)
})

test('benchmark selector exposes the NewPipe Live to live-detail case', async () => {
  const source = await readFile(
    new URL('../src/views/ScenarioSelectView.vue', import.meta.url),
    'utf8',
  )
  assert.match(source, /id: 'newpipe-live-list-live-detail'/)
  assert.match(source, /NewPipe · Live → live detail/)
})
