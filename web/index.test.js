import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createData, createEditor, createPosts, wrap, writingPlugin } from './index.js'

const meta = { title: '甲' }
const post = more => ({ id: 'a', live: { meta, body: '旧' }, draft: null, base: 'v1', now: 'v1', rev: 0, images: [], ...more })

test('报名字、版本和菜单', () => {
  assert.deepEqual(writingPlugin(), { name: 'writing', protocol: '0.1', requires: [], menus: [] })
})

test('编辑器：改了就存，没改不存', async () => {
  const sent = []
  const api = { get: async () => post(), post: async (path, body) => { sent.push([path, body.rev, body.body]); return { rev: body.rev + 1 } } }
  const ed = createEditor({ api }, { clock: () => '08:00', failed: assert.fail, clash: assert.fail })
  await ed.open('a')
  await ed.keep()
  ed.s.post.body = '新'
  ed.touch()
  await ed.keep()
  assert.deepEqual(sent, [['/admin/posts/a/draft', 0, '新']])
  assert.equal(ed.s.post.rev, 1)
  assert.equal(ed.s.post.note, '已保存 08:00')
})

test('编辑器：别的窗口先存过，问留哪份，坚持就用新的 rev 再存', async () => {
  let asked = 0, taken = true
  const sent = []
  const api = {
    get: async () => post({ rev: 5, draft: { meta, body: '那边的' } }),
    post: async (_, body) => { sent.push(body.rev); if (taken) throw Object.assign(new Error('冲突'), { status: 409 }); return { rev: 6 } }
  }
  const ed = createEditor({ api }, { clock: () => '', failed: assert.fail, clash: () => asked++ })
  await ed.open('a')
  Object.assign(ed.s.post, { rev: 4, body: '我的' })
  ed.touch()
  await assert.rejects(ed.keep())
  assert.equal(asked, 1)
  taken = false
  await ed.insist()
  assert.deepEqual(sent, [4, 5])
})

test('资料：只发改过的那几种', async () => {
  const sent = []
  const api = { get: async path => ({ base: 'v', items: [{ name: path }] }), post: async (path, body) => { sent.push([path, body.items.length]); return { base: 'w', queued: true } } }
  const data = createData({ api })
  await data.load()
  const undo = data.change('links', items => items.push({ name: '乙' }))
  assert.deepEqual(data.dirty(), ['links'])
  undo()
  assert.deepEqual(data.dirty(), [])
  data.change('links', items => items.push({ name: '乙' }))
  assert.equal(await data.publish(), true)
  assert.deepEqual(sent, [['/admin/data/links', 2]])
  assert.deepEqual(data.dirty(), [])
})

test('列表：草稿一栏，搜的结果过期了不算', async () => {
  const api = { get: async (_, params) => ({ items: params ? [{ id: params.q }] : [{ id: 'a', published: true, categories: ['x'] }, { id: 'b', published: false, categories: ['x'] }] }) }
  const posts = createPosts({ api })
  await posts.load()
  posts.s.tab = 'draft'
  assert.deepEqual(posts.rows().map(p => p.id), ['b'])
  assert.deepEqual(posts.categories(), ['x'])
  posts.s.words = '一'
  const late = posts.search()
  posts.s.words = '二'
  await late
  assert.equal(posts.s.found, null)
})

test('加粗时留下选中的字', () => {
  const box = { value: '你好', selectionStart: 0, selectionEnd: 2, focus() {}, dispatchEvent() {}, setSelectionRange() {}, setRangeText(text) { this.value = text } }
  wrap(box, 'b')
  assert.equal(box.value, '**你好**')
})
