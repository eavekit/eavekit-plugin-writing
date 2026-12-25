import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createExample, examplePlugin } from './index.js'

test('报名字、版本和菜单', () => {
  assert.deepEqual(examplePlugin({ menus: [{ path: '/example' }] }), { name: 'example', protocol: '0.1', requires: [], menus: [{ path: '/example' }] })
})
test('写的内容会转义', async () => {
  const asked = [], host = { api: { get: async () => ({ rows: [1] }), post: async path => asked.push(path) } }
  const it = createExample(host)
  await it.add('a&b')
  assert.deepEqual([await it.list(), asked], [[1], ['/example?text=a%26b']])
})
