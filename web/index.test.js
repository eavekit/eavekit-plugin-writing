import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readdirSync } from 'node:fs'
import { register } from 'node:module'
import { test } from 'node:test'

// 检查时不装 eavekit-web，给最小的替身。认不认得由框架那边拿真的再查一遍
const stub = 'data:text/javascript,' + encodeURIComponent('export const definePlugin = x => x')
// 取文字的那份用 vendor 里真的
const vendor = new URL('../vendor/', import.meta.url), file = readdirSync(vendor).filter(x => x.startsWith('eavekit-web-')).sort().at(-1)
const i18n = 'data:text/javascript,' + encodeURIComponent(execFileSync('tar', ['-xzOf', file, 'package/i18n.js'], { cwd: vendor, encoding: 'utf8' }))
const fake = JSON.stringify({ 'eavekit-web': stub, 'eavekit-web/i18n.js': i18n })
register('data:text/javascript,' + encodeURIComponent(`const fake = ${fake}; export const resolve = (name, at, next) => fake[name] ? { url: fake[name], shortCircuit: true } : next(name, at)`))
const { createData, createEditor, createImages, createForms, createPosts, createSays, createStore, createWords, together, wrap, writingPlugin } = await import('./index.js')
const { fill } = await import('./fields.js')

const meta = { title: '甲' }
const post = more => ({ id: 'a', live: { meta, body: '旧' }, draft: null, base: 'v1', now: 'v1', rev: 0, images: [], ...more })

test('报名字、版本和菜单', () => {
  assert.deepEqual(writingPlugin(), { name: 'writing', protocol: '0.1', blocks: [] })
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

test('编辑器：翻回以前的，定时发布', async () => {
  const sent = []
  const api = {
    get: async path => path.endsWith('/history') ? { items: [{ id: 3 }] } : path.endsWith('/history/3') ? { meta, body: '以前的' } : post(),
    post: async (path, body) => { sent.push([path, body.body || body.at]); return { rev: 1, queued: true } }
  }
  const ed = createEditor({ api }, { clock: () => '', failed: assert.fail, clash: assert.fail })
  await ed.open('a')
  assert.equal((await ed.history())[0].id, 3)
  await ed.restore(3)
  await ed.publish({ rev: 1 }, 99)
  assert.deepEqual(sent, [['/admin/posts/a/draft', '以前的'], ['/admin/posts/a/publish', 99]])
  assert.equal(ed.s.post.note, '已定时发布')
})

test('图片：挑出未使用的，删和换都带上看到的版本', async () => {
  const sent = [], items = [{ path: 'public/甲 1.png', version: 'v', used: [] }, { path: 'b', version: 'w', used: [{ id: 'a' }] }]
  const api = { get: async () => ({ items, total: 9 }), post: async (...x) => { sent.push(x); return { queued: true } } }
  const images = createImages({ api })
  await images.load()
  assert.equal(await images.remove(images.unused()), true)
  await images.replace(items[0], 'blob')
  assert.deepEqual(sent, [['/admin/images/remove', { items: [{ path: 'public/甲 1.png', version: 'v' }] }], [`/admin/images/replace?path=${encodeURIComponent('public/甲').replace('%20', '+')}+1.png&version=v`, 'blob']])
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

test('资料：网站里没有的那份不影响别的', async () => {
  const api = { get: async path => { if (path.endsWith('projects')) throw Object.assign(new Error('未找到匹配的内容'), { status: 404 }); return { base: 'v', items: [] } } }
  const data = createData({ api })
  await data.load()
  assert.deepEqual([Object.keys(data.s.files).sort(), data.s.tab, data.dirty()], [['awards', 'links', 'moments'], 'links', []])
  api.get = async () => { throw Object.assign(new Error('没连上'), { status: 0 }) }
  await assert.rejects(data.load(), /没连上/)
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

test('网站文字：只送改了的，发完记住新的版本，没发的不被盖掉', async () => {
  const sent = [], item = { key: 'link', default: '看看' }
  let server = { groups: [{ group: '公告', fields: [item] }], values: { on: false, note: '旧', link: null, hints: null }, odd: ['link'], base: 'v1' }
  const api = { get: async () => server, post: async (path, body) => { sent.push([path, body]); if (path.endsWith('check=1')) return { path: 'words.yml', lines: [] }; server = { ...server, base: 'v2', values: { on: true, note: null, link: '去' }, odd: [] }; return { base: 'v2', queued: true } } }
  const words = createWords({ api })
  await words.load()
  assert.deepEqual(words.dirty(), [])
  Object.assign(words.s.values, { link: '', hints: ['', ' '] }) // 空着和没写一样
  assert.deepEqual([words.dirty(), words.seen(item)], [[], '看看'])
  Object.assign(words.s.values, { on: true, note: '', link: '去' })
  server = { ...server, values: { on: false, note: '别人的' } }
  await words.load()
  assert.deepEqual([words.dirty(), words.seen(item)], [['on', 'note', 'link'], '去'])
  await words.changes()
  assert.equal(await words.publish(), true)
  const body = { base: 'v1', values: { on: true, note: '', link: '去' } }
  assert.deepEqual(sent, [['/admin/forms/words?check=1', body], ['/admin/forms/words', body]])
  assert.deepEqual([words.dirty(), words.s.base, words.s.odd], [[], 'v2', []])
  api.get = async () => { throw Object.assign(new Error('未找到匹配的内容'), { status: 404 }) }
  await words.load()
  assert.deepEqual(words.s.groups, [])
})

test('表单：列表能改、能撤销，换回原样就不算改过，新图当场看得到', async () => {
  const api = { get: async path => path.endsWith('forms') ? { items: [{ name: 'sponsor', title: '赞助' }] } : { groups: [], values: { ways: [{ at: 0, name: '甲', image: '/a.png' }, { at: 1, name: '乙' }] }, odd: [], base: 'v', pictures: { '/a.png': 'data:旧' } } }
  const forms = createForms({ api })
  await forms.load()
  const box = forms.open(forms.s.items[0].name)
  assert.equal(box, forms.open('sponsor'))
  await box.load()
  const undo = box.change('ways', l => l.reverse())
  assert.deepEqual([box.dirty(), box.s.values.ways[0].at], [['ways'], 1])
  undo()
  assert.deepEqual(box.dirty(), [])
  box.change('ways', l => { l[0].image = { new: 'iVBORw0' } })
  assert.deepEqual([box.dirty(), box.src(box.s.values.ways[0].image), box.src('/a.png'), box.src('/读取失败.png')], [['ways'], 'data:image/png;base64,iVBORw0', 'data:旧', ''])
})

test('单页：按类型分组，新建后直接打开', async () => {
  const sent = [], types = [{ type: 'project', name: '项目介绍', fields: [] }]
  const api = { get: async () => ({ items: [{ id: 'page:a', type: '' }, { id: 'page:b', type: 'project' }], types, unread: '' }), post: async (path, body) => { sent.push([path, body]); return post({ id: 'page:c', live: null, draft: { meta: { title: '丙' }, body: '' } }) } }
  const posts = createPosts({ api }), ed = createEditor({ api }, { clock: () => '' })
  await posts.loadPages()
  assert.deepEqual(posts.groups().map(g => [g.name, g.pages.map(p => p.id)]), [['', ['page:a']], ['项目介绍', ['page:b']]])
  await ed.createPage({ type: 'project', title: '丙', name: 'c' })
  assert.deepEqual([sent, ed.s.post.meta.title], [[['/admin/pages', { type: 'project', title: '丙', name: 'c' }]], '丙'])
  types[0].name = '单页'
  assert.deepEqual(posts.groups().map(g => g.name), ['其他单页', '单页'])
  api.get = async () => ({ items: [{ id: 'page:a' }] }) // 旧的后端没有类型
  await posts.loadPages()
  assert.deepEqual(posts.groups().map(g => g.pages.length), [1])
})

test('表单：年份填回一样的不算改过', async () => {
  const api = { get: async () => ({ groups: [], values: { year: 2025, rows: [{ at: 0, date: 2025 }] }, odd: [], base: 'v' }) }
  const box = createForms({ api }).open('awards')
  await box.load()
  Object.assign(box.s.values, { year: '2025', rows: [{ at: 0, date: '2025' }] })
  assert.deepEqual(box.dirty(), [])
  box.s.values.year = '2024'
  assert.deepEqual(box.dirty(), ['year'])
})

const site = () => {
  const went = [], heard = []
  const api = {
    get: async path => path === '/admin/forms' ? { items: [{ name: 'sponsor', title: '赞助' }, { name: 'links', title: '友链' }] }
      : path.startsWith('/admin/forms/') ? { groups: [], values: { a: '1' }, odd: [], base: 'v' }
        : path.startsWith('/admin/data/') ? { items: [], base: 'v' } : path === '/admin/images' ? { items: [], total: 0, unread: [] }
          : path.startsWith('/admin/posts/') ? post() : { items: [] },
    post: async path => path === '/admin/posts' ? post({ live: null, draft: { meta: { title: '无标题' }, body: '' } }) : { rev: 1, queued: false }
  }
  return { host: { api, go: to => went.push(to), emit: name => { heard.push(name); throw new Error('听的那边坏了') } }, went, heard }
}

test('一整套：去哪一栏，那一页没开着就过去', async () => {
  const { host, went } = site(), store = createStore(host)
  const posts = { path: '/posts', has: t => ['posts', 'pages', 'images'].includes(t) }, facts = { path: '/data', has: t => t === 'data' || t.startsWith('form:') }
  store.pages.push(posts, facts)
  store.opened.push(posts)
  await store.show('images')
  assert.deepEqual([store.s.tabs, went], [['images'], []])
  await store.open('a')
  for (const [which, tab] of [['form:sponsor', 'form:sponsor'], ['sponsor', 'form:sponsor'], ['links', 'form:links'], ['awards', 'data']]) {
    await store.show(which)
    assert.equal(store.s.tabs[0], tab)
  }
  assert.equal(store.data.s.tab, 'awards')
  assert.deepEqual(went, ['/data', '/data', '/data', '/data'])
  assert.ok(store.editor.s.post, '在另一页看资料，正写着的文章还开着')
  await assert.rejects(store.show('nope'))
  await store.show('pages')
  assert.equal(store.editor.s.post, null)
})

test('一整套：没存的会说，发布了通知站点，那边出错也不算没发布', async () => {
  const { host, heard } = site(), store = createStore(host)
  await store.write()
  assert.equal(store.editor.s.post.meta.title, '')
  assert.equal(store.unsaved(), false)
  store.editor.s.post.dirty = true
  assert.ok(store.unsaved())
  store.editor.s.post.dirty = false
  await store.show('sponsor')
  const form = store.forms.open('sponsor')
  form.s.values.a = '2'
  assert.ok(store.unsaved())
  await form.publish()
  assert.deepEqual(heard, ['site.published'])
  await store.editor.publish({ rev: 1 }, 99)
  assert.equal(heard.length, 1, '定时的还没发')
  await store.editor.publish({ rev: 1 })
  assert.equal(heard.length, 2)
  const says = createSays(store)
  assert.equal(says['form.save']({ target: 'sponsor' }), '发布赞助')
  assert.equal(says['data.save']({ target: 'awards' }), '发布资料：奖项')
  assert.equal(says['image.remove']({ target: '', detail: { text: '3' } }), '删除 3 张未使用的图片')
})

test('项目：图标没重画就不动它的写法', () => {
  const was = { id: 'a', icon: '#.\n.#' }
  assert.equal(fill('projects', was, { ...was, icon: '#.\n.#\n' }).icon, was.icon)
  assert.equal(fill('projects', was, { ...was, icon: '##\n.#\n' }).icon, '##\n.#\n')
  assert.equal(fill('projects', was, { ...was, icon: '' }).icon, undefined)
})

test('资料的目录：从哪点过来都到那一处，单页也在那边写', async () => {
  const { host, went } = site(), was = host.api.get, asked = []
  host.api.get = async (path, params) => { asked.push(path); return path === '/admin/desk' ? { groups: [{ name: '常改', items: [{ go: 'sponsor', name: '赞助' }] }], inside: { dawn: 'links#dawn' }, types: [], unread: '', ...params && { found: [{ go: params.q }] } } : was(path) }
  const store = createStore(host)
  store.pages.push({ path: '/posts', has: t => ['posts', 'images'].includes(t) }, { path: '/data', has: t => t === 'desk' })
  for (const [which, at] of [['sponsor', 'sponsor'], ['form:sponsor', 'sponsor'], ['dawn', 'links#dawn'], ['links/某组', 'links/某组'], ['desk', '']]) { await store.show(which); assert.equal(store.desk.s.at, at) }
  assert.deepEqual([store.s.tabs, new Set(went)], [['desk'], new Set(['/data'])])
  assert.ok(asked.includes('/admin/forms/links'))
  await assert.rejects(store.show('nope'))
  assert.deepEqual([store.home('page:about'), store.home('a')], ['desk', 'posts'])
  await store.open('a')
  assert.equal(went.at(-1), '/posts')
  assert.deepEqual(store.desk.parts('links#dawn'), { form: 'links', group: '', mine: 'dawn' })
  store.desk.s.words = '课'
  await store.desk.search()
  assert.deepEqual(store.desk.s.found, [{ go: '课' }])
})

test('几份一起发：只碰改过的，正文能先不带', async () => {
  const sent = [], box = (name, dirty) => ({ dirty: () => dirty ? [name] : [], changes: async () => [{ path: name }], publish: async () => { sent.push(name); return name === 'b' } })
  const all = together([box('a', true), box('b', true), box('c', false)])
  assert.deepEqual([all.dirty(), (await all.changes()).map(x => x.path), await all.publish(), sent], [['a', 'b'], ['a', 'b'], true, ['a', 'b']])
  const api = { get: async path => path.endsWith('changes') ? { rev: 4, lines: [], stale } : { live: {}, draft: {}, rev: 3 }, post: async (path, body) => { sent.push([path, body]); return { queued: true } } }
  let stale = false
  const body = createStore({ api }).body('page:project-a')
  await body.load(false)
  assert.deepEqual([body.s.there, body.dirty()], [false, []])
  await body.load()
  assert.deepEqual(body.dirty(), ['page:project-a'])
  body.s.on = false
  assert.deepEqual(body.dirty(), [])
  await body.changes()
  assert.equal(await body.publish(), true)
  assert.deepEqual(sent.at(-1), ['/admin/posts/page%3Aproject-a/publish', { rev: 4 }])
  stale = true
  await assert.rejects(body.changes(), /别处/)
})

test('表单：填了又清空、键的先后换了，不算改过', async () => {
  const api = { get: async () => ({ groups: [], values: { rows: [{ at: 0, name: '甲', on: false }] }, odd: [], base: 'v' }) }
  const box = createForms({ api }).open('a')
  await box.load()
  box.s.values.rows = [{ on: false, note: '', name: '甲', at: 0 }]
  assert.deepEqual(box.dirty(), [])
  box.s.values.rows[0].name = ''
  assert.deepEqual(box.dirty(), ['rows'])
})

test('时间按站点的时区写，填的也按它算', async () => {
  const { inZone, stamp, when } = await import('./time.js')
  const host = {}, at = Date.UTC(2027, 0, 2, 0, 0)
  inZone(host)
  assert.equal(stamp(at).length, 16)
  host.zone = 'Asia/Shanghai' // 菜单读完才有
  assert.equal(stamp(at), '2027-01-02 08:00')
  assert.equal(when('2027-01-02T08:00'), at)
  host.zone = 'America/New_York'
  assert.equal(stamp(at), '2027-01-01 19:00')
  for (const text of ['2027-03-14T00:30', '2027-03-14T03:30', '2027-11-07T00:30', '2027-11-07T03:30']) assert.equal(stamp(when(text)), text.replace('T', ' ')) // 换夏令时的前后
  assert.equal(when('2027-07-01T08:00'), Date.UTC(2027, 6, 1, 12))
})
