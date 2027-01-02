// 现成的写作页，在后台安装时由插件管理加载：文章、资料、图片，和网站自己说有哪些字段的表单。站点也可以不用它，照 index.js 自己写。预览要用网站自己的排版，由站点给
import { h, nextTick, reactive, watch } from 'vue'
import { asPicture, createSays, createStore as makeStore, FILES, insert, redraw, shrink, TOOLS, wrap, writingPlugin } from './index.js'
import { FIELDS, fill, nameOf, START } from './fields.js'
import { changes, inZone, page, size, t } from './parts.js'
import { Paint, small } from './pixels.js'
import { together } from './shelf.js'
import { words } from './text.js'
import { stamp, when } from './time.js'

const cut = (text, by) => text.split(by).map(x => x.trim()).filter(Boolean)
const local = at => stamp(at).replace(' ', 'T')

const BLANK = { fresh: null, form: null, parts: null, reread: false, sent: false }

export { createSays }
/** 站点要自己接快捷键和链接时，先建一份，再交给 createPage。failed、clash 见 store.js */
export const createStore = (host, options) => makeStore(host, { reactive, ...options })

/** 都可以不写：
 * tabs 这一页放哪几栏：posts、images、desk（资料的目录，资料、表单、单页都在里面）。分成几页的，用同一份 store。
 *   不要目录、想平铺的，还能写 pages、data、forms（网站的全部表单）
 * path 这一页的地址，写了的话，store.open、show 会自己过来
 * preview(文章) 返回正文排好的 HTML，或者它的 Promise。会执行的东西由站点先去掉
 * picture(图片) 返回缩略图的地址，图片有 path 和 url */
export const createPage = (host, { store = createStore(host), tabs, path, preview, picture } = {}) => {
  inZone(host)
  const { posts, data, images, forms, editor, desk: map } = store
  const has = tab => !tabs || tabs.includes(tab) || tabs.includes('forms') && tab.startsWith('form:')
  const mine = { path, has }
  store.pages.push(mine)
  const own = () => Object.keys(FILES).filter(key => !forms.s.items.some(x => x.name === key)) // 网站自己放了表单的，用那一栏改
  const bar = () => {
    const all = { posts: [['posts', t('posts')]], desk: [['desk', t('data')]], pages: [['pages', t('pages')]], data: own().length ? [['data', t('data')]] : [], forms: forms.s.items.map(x => [`form:${x.name}`, x.title]), images: [['images', t('images')]] }
    return (tabs ?? ['posts', 'desk', 'images']).flatMap(x => all[x] ?? all.forms.filter(([key]) => key === x))
  }
  const now = () => { const keys = bar().map(([key]) => key); return store.s.tabs.find(x => keys.includes(x)) ?? keys[0] }
  const writing = () => editor.s.post && has(store.home(editor.s.post.id))
  const load = async () => {
    await forms.load().catch(() => {}) // 表单读不到，别的栏照常
    const tab = now()
    if (!writing() && tab && !forms.s.items.find(x => `form:${x.name}` === tab)?.unread) await store.load(tab)
  }
  const area = () => document.querySelector('[data-plugin="writing"] .body')

  /* 列表 */
  const off = p => p.hidden && p.type && t('hidden')
  const state = p => p.unread ? t('unread') : p.broken ? t('undecrypted') : !p.published ? t('note.draft') : p.edited ? t('note.edited') : p.locked ? t('locked') : ''
  const mark = p => [p.sticky && t('sticky'), off(p), state(p)].filter(Boolean).join(t('comma'))
  const show = k => { const { post } = editor.s; if (!post) return; const { meta } = post; Object.assign(k.s, { clash: false, review: null, history: null, at: '', cats: meta.categories?.join(' / ') ?? '', tags: meta.tags?.join(t('comma')) ?? '', look: false }); paint(); if (!posts.s.all && meta.categories) posts.once().catch(() => {}) }
  const open = (k, id) => () => store.open(id)
  const item = (k, p) => k.row(p.id, p.title || t('untitled'), [[p.date?.slice(0, 10), p.categories?.join(' / ')].filter(Boolean).join('　'), mark(p), p.unread, p.warn && h('small', { class: 'bad' }, p.warn)], p.unread ? [] : p.broken
    ? k.sure(p.id, t('drop'), p.published ? t('drop.live') : t('drop.lost'), t('drop.do'), async () => { await posts.drop(p.id); await load() }) : k.act(t('edit'), open(k, p.id)))
  const list = k => {
    const rows = posts.rows()
    return [
      h('div', { class: 'acts' }, k.main(t('write'), store.write)),
      h('input', { id: 'find', type: 'search', maxlength: 100, placeholder: t('find'), 'aria-label': t('find'), value: posts.s.words, onInput: e => { posts.s.words = e.target.value; posts.seek(x => { k.s.wrong = x.message }) } }),
      k.tabs(posts.s.tab, [['all', t('all')], ['draft', t('unpublished')]], tab => { posts.s.tab = tab }),
      rows?.length ? h('ul', rows.map(p => item(k, p))) : k.none(posts.s.found ? t('none.found') : posts.s.tab === 'draft' ? t('none.draft') : t('none.posts'))
    ]
  }

  /* 单页，和网站自己说有哪几种的特殊类型 */
  const born = k => e => {
    e.preventDefault()
    const { type, title, name } = k.s.fresh
    k.run(async () => { await editor.createPage({ type, title: title.trim(), name: name.trim() }); k.s.fresh = null })
  }
  const newPage = k => {
    const { fresh } = k.s, type = posts.s.types.find(x => x.type === fresh.type), set = key => e => { fresh[key] = e.target.value }
    return h('form', { class: 'sheet', onSubmit: born(k) }, [
      h('h3', t('add.type', { name: type.name })), type.help && h('p', type.help),
      k.field(t('f.title'), { value: fresh.title, required: true, maxlength: 200, onInput: set('title') }),
      k.field(t('file.name'), { value: fresh.name, required: true, maxlength: 60, pattern: '[a-z0-9]+(-[a-z0-9]+)*', title: t('file.rule'), autocapitalize: 'none', spellcheck: false, onInput: set('name') }),
      h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, t('save')), k.button(t('cancel'), () => { k.s.fresh = null })])
    ])
  }
  const papers = (k, only) => {
    if (k.s.fresh) return newPage(k)
    const groups = posts.groups().filter(g => !only || g.type === only)
    return [
      posts.s.typesUnread && h('p', { class: 'bad' }, posts.s.typesUnread),
      ...groups.map(g => (g.type || g.pages.length > 0) && h('section', { key: g.type, class: 'group', 'aria-label': g.name || t('pages') }, [
        g.name && h('div', { class: 'acts' }, [h('h3', g.name), g.type && k.button(t('new.type', { name: g.name }), () => { k.s.fresh = { type: g.type, title: '', name: '' } })]),
        g.pages.length ? h('ul', g.pages.map(p => item(k, { published: true, ...p }))) : k.none(t('none.content'))])),
      !groups.some(g => g.type || g.pages.length) && k.none(t('none.pages'))
    ]
  }

  /* 预览。边打字边画，后来的盖掉先前的 */
  const look = reactive({ html: '', wrong: '' })
  let turn = 0, timer
  const paint = async () => {
    clearTimeout(timer)
    const me = ++turn, { post } = editor.s
    if (!preview || !post) return
    try { const html = await preview(post); if (me === turn) Object.assign(look, { html, wrong: '' }) } catch (e) { if (me === turn) Object.assign(look, { html: '', wrong: t('look.failed', { why: e.message }) }) }
  }
  const touch = () => { editor.touch(); if (preview) { clearTimeout(timer); timer = setTimeout(paint, 250) } }
  const paper = ({ meta }) => h('article', { class: 'look', 'aria-label': t('look') }, [h('h1', meta.title || t('untitled')), meta.date && h('p', h('time', meta.date.slice(0, 10))),
    look.wrong ? h('p', { class: 'bad' }, look.wrong) : h('div', { class: 'paper', innerHTML: look.html })])

  /* 编辑 */
  const close = async () => { await editor.keep(); editor.s.post = null; posts.forget(); await load() }
  const publish = (k, got, at) => async () => {
    const { title } = editor.s.post.meta, queued = await editor.publish(got, at)
    const name = title || t('this')
    k.say(at ? t('will', { name, at: stamp(at) }) : queued ? t('queued', { name }) : t('published', { name }))
  }
  const review = k => async () => {
    const { meta, body } = editor.s.post
    const named = meta.title.trim() || editor.s.post.live?.meta.title === '' // 单页原来就没标题的不逼着写
    if (!named || !body.trim()) throw new Error(named ? t('need.body') : t('need.title'))
    const got = await editor.changes()
    if (got) k.s.review = got; else k.say(t('same'))
  }
  const tool = (k, kind) => { k.s.look = false; nextTick(() => wrap(area(), kind)) }
  const addPicture = k => e => {
    const file = e.target.files[0]
    e.target.value = ''
    k.s.look = false
    if (file) k.run(async () => {
      const blob = await shrink(file).catch(() => { throw new Error(t('image.open')) }), src = await editor.addImage(blob)
      if (src && area()) insert(area(), `\n![${file.name.replace(/\.[^.]+$/, '').replace(/[[\]]/g, '')}](${src})\n`)
      k.say(t('shrunk', { was: size(file.size), now: size(blob.size) }))
    })
  }
  // 页面里的图和正文的图一样，先挂在草稿上
  const drawn = {}, sheetBox = { src: v => drawn[v] ?? (v && picture?.({ url: v, path: `public${v}` })) ?? '', take: async file => {
    const blob = await shrink(file).catch(() => { throw new Error(t('image.open')) }), src = await editor.addImage(blob)
    if (src) drawn[src] = URL.createObjectURL(blob)
    return src
  } }
  const desk = k => {
    const { post } = editor.s, { meta } = post, { s } = k, typed = set => e => { set(e.target.value); s.review = null; touch() }
    const text = (name, value, set, more) => k.field(name, { value, onInput: typed(set), ...more }), fresh = !post.live
    return h('div', { key: editor.s.turn, class: { desk: true, two: preview, looking: s.look } }, [h('div', [
      h('div', { class: 'acts' }, [k.act(t('back'), close), h('span', { class: 'none', role: 'status' }, post.note), k.main(t('publish'), review(k)), k.act(t('history'), async () => { s.history = await editor.history() })]),
      s.clash && h('div', { class: 'acts bad' }, [t('clash'), k.act(t('clash.mine'), async () => { await editor.insist(); s.clash = false }), k.act(t('clash.theirs'), open(k, post.id))]),
      post.warn && h('p', { class: 'bad' }, t('warn', { why: post.warn })),
      post.stale && h('p', { class: 'bad' }, t('stale')),
      s.review && h('section', { class: 'sheet', 'aria-label': t('confirm') }, [
        changes([s.review]), careful([s.review]), s.review.stale && h('p', { class: 'bad' }, t('confirm.red')),
        k.field(t('at'), { type: 'datetime-local', value: s.at, min: local(Date.now()), onInput: e => { s.at = e.target.value } }),
        h('div', { class: 'acts' }, [k.main(s.at ? t('schedule') : t('publish'), () => publish(k, s.review, s.at ? when(s.at) : undefined)()), k.button(t('keep'), () => { s.review = null })])
      ]),
      s.history && h('section', { class: 'sheet' }, [s.history.length ? h('ul', s.history.map(x => k.row(x.id, stamp(x.at), x.title, k.act(t('restore'), async () => { await editor.restore(x.id); k.say(t('restored')) })))) : k.none(t('none.history')), k.button(t('close'), () => { s.history = null })]),
      text(t('f.title'), meta.title, v => { meta.title = v }, { id: 'f-title', maxlength: 200 }),
      'sticky' in meta && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: meta.sticky, onChange: e => { meta.sticky = e.target.checked; s.review = null; editor.touch() } }), t('sticky')]),
      meta.type && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: !meta.hidden, onChange: e => { meta.hidden = !e.target.checked; s.review = null; editor.touch() } }), t('on.site')]),
      !meta.date && text(t('f.text'), meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
      post.type?.fields.length > 0 && meta.fields && h('section', { class: 'sheet', 'aria-label': post.type.name }, [h('h3', post.type.name), post.type.help && h('p', post.type.help),
        ...post.type.fields.map(f => say(k, sheetBox, f, meta.fields[f.key], v => { if (post !== editor.s.post) return; post.meta.fields[f.key] = v; s.review = null; editor.touch() }, false, meta.fields))]),
      meta.date && h('details', [h('summary', t('more.meta')),
        meta.date && text(t('f.date'), `${meta.date.slice(0, 10)}T${(meta.date.slice(11) || '08:00').slice(0, 5)}`, v => { if (v) meta.date = `${v.replace('T', ' ')}:00` }, { type: 'datetime-local' }),
        meta.categories && text(t('cats'), s.cats, v => { s.cats = v; meta.categories = cut(v, '/') }, { list: 'cats' }), meta.categories && h('datalist', { id: 'cats' }, posts.categories().map(c => h('option', { key: c, value: c }))),
        meta.tags && text(t('tags'), s.tags, v => { s.tags = v; meta.tags = cut(v, /[,，、]/) }),
        text(t('summary'), meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
        meta.tags && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: !meta.hidden, onChange: e => { meta.hidden = !e.target.checked; editor.touch() } }), t('on.site')])]),
      h('div', { class: 'acts tools', role: 'toolbar', 'aria-label': t('tools') }, [...TOOLS.map(([kind, name]) => h('button', { type: 'button', onClick: () => tool(k, kind) }, name)), h('label', { class: 'file' }, [t('tool.image'), h('input', { type: 'file', accept: 'image/*', disabled: s.busy, onChange: addPicture(k) })]), preview && k.button(t('look'), () => { s.look = !s.look; paint() }, { class: 'see', 'aria-pressed': s.look })]),
      h('textarea', { id: 'f-body', class: 'body', onKeydown: e => { if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'b') { e.preventDefault(); tool(k, 'b') } }, 'aria-label': t('body'), spellcheck: false, placeholder: t('body.hint'), value: post.body, onInput: typed(v => { post.body = v }) }),
      post.saved && k.sure('discard', fresh ? t('delete.draft') : t('discard'), fresh ? t('delete.why') : t('discard.why'), fresh ? t('delete') : t('drop.do'), async () => { await editor.discard(); posts.forget(); if (!editor.s.post) await load(); k.say(fresh ? t('deleted.draft') : t('discarded')) })
    ]), preview && paper(post)])
  }

  const careful = parts => {
    const found = [...new Set(parts.flatMap(p => p.private ?? []))]
    return found.length > 0 && h('p', { class: 'bad', role: 'alert' }, t('private', { what: found.length > 1 ? t('and', { a: found[0], b: found[1] }) : found[0] }))
  }
  const swaps = parts => parts.flatMap(p => p.images ?? []).map(x => h('section', { class: 'swap', 'aria-label': t('swap', { name: x.name }) }, [h('p', x.name), h('div', [
    h('figure', [h('figcaption', t('now')), x.old ? h('img', { src: x.old, alt: t('now.of', { name: x.name }) }) : h('p', { class: x.had ? 'bad' : 'none' }, x.had ? t('no.look') : t('none'))]),
    h('figure', [h('figcaption', t('becomes')), h('img', { src: x.new, alt: t('becomes.of', { name: x.name }) })])])]))

  /* 资料和表单发布前都先看一眼 */
  const check = (k, name, box, live = false) => h('section', { class: 'sheet' }, [swaps(k.s.parts), changes(k.s.parts), careful(k.s.parts), k.s.parts.some(p => p.careful?.length) && h('p', t('verify', { what: k.s.parts.flatMap(p => p.careful ?? []) })), h('div', { class: 'acts' }, [
    k.main(t('publish'), async () => { const wait = await box.publish(); k.s.parts = null; k.s.sent = true; k.say(t('sent', { name, wait: wait ? 'yes' : 'no', live: live ? 'yes' : 'no' })) }), k.button(t('keep'), () => { k.s.parts = null })])])
  const ready = (k, name, box) => [box.dirty().length > 0 && k.main(t('publish.changes', { name }), async () => {
    try { k.s.parts = await box.changes() } catch (e) { if (e.status === 409) k.s.reread = true; throw e }
  }), k.s.reread && k.sure('reread', t('reload'), t('reload.why'), t('reload'), async () => { await box.reread(); k.s.reread = false })]

  /* 资料 */
  const put = k => e => {
    e.preventDefault()
    const { kind, index, now } = k.s.form, next = fill(kind, index < 0 ? {} : data.s.files[kind].items[index], now)
    if (next.id && data.s.files[kind].items.some((x, i) => i !== index && x.id === next.id)) { k.s.wrong = t('id.taken'); return }
    k.s.wrong = ''
    const undo = data.change(kind, items => { if (index < 0) items.push(next); else items[index] = next })
    k.s.form = null
    k.say(index < 0 ? t('added', { name: nameOf(next) }) : t('edited', { name: nameOf(next) }), undo)
  }
  const form = k => {
    const { kind, index, now } = k.s.form
    return h('form', { class: 'sheet', onSubmit: put(k) }, [
      h('h3', index < 0 ? t('add.of', { name: FILES[kind] }) : t('edit.of', { name: FILES[kind] })),
      ...FIELDS[kind].map(([key, name, { pick, pixels, ...more } = {}]) => pixels
        ? h('div', { class: 'pic' }, [h('small', name), h(Paint, { name, art: now[key], color: now[pixels], size: 11, onDraw: v => { now[key] = v } })])
        : pick ? k.field(name, { value: now[key] ?? '', onChange: e => { now[key] = e.target.value } }, 'select', [...new Set(['', ...pick.map(p => p[0]), now[key] ?? ''])].map(v => h('option', { value: v }, pick.find(p => p[0] === v)?.[1] ?? (v || t('unset')))))
        : k.field(name, { maxlength: 200, ...more, value: now[key] ?? '', onInput: e => { now[key] = e.target.value } })),
      h('div', { class: 'acts' }, [h('button', { class: 'main' }, t('save')), k.button(t('cancel'), () => { k.s.form = null }),
        index >= 0 && k.button(t('delete.item'), () => { const was = nameOf(data.s.files[kind].items[index]), undo = data.change(kind, items => items.splice(index, 1)); k.s.form = null; k.say(t('removed', { name: was }), undo) })])
    ])
  }
  const facts = (k, only) => {
    const { s } = data, kinds = own().filter(key => s.files[key] && (!only || key === only)), kind = kinds.includes(s.tab) ? s.tab : kinds[0]
    const edit = i => { k.s.form = { kind, index: i, now: { ...i < 0 ? START[kind] : s.files[kind].items[i] } } }
    if (k.s.form) return form(k)
    if (k.s.parts) return check(k, t('data'), data)
    return [
      !only && k.tabs(kind, kinds.map(key => [key, FILES[key]]), tab => { s.tab = tab }),
      kinds.length ? [
        h('div', { class: 'acts' }, [k.button(t('add'), () => edit(-1)), ...ready(k, t('data'), data)]),
        h('ul', s.files[kind].items.map((x, i) => k.row(i, x.icon ? h('span', [small(x.icon, x.day), ' ', nameOf(x)]) : nameOf(x), [x.date ?? x.since, x.tagline ?? x.text ?? x.prize].filter(Boolean).map(String), k.button(t('edit'), () => edit(i)))))
      ] : k.none(t('none.data'))
    ]
  }

  /* 网站自己说有哪些字段的表单：网站文字、赞助这些 */
  const pick = (k, set, take = asPicture) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const got = await take(file); if (got) set(got) })
  }
  const say = (k, box, item, now, set, odd, row = {}) => {
    const { kind } = item, type = e => set(e.target.value), name = item.must ? t('must', { name: item.name }) : item.name
    const notes = [item.help, odd && h('b', { class: 'bad' }, t('odd'))].filter(Boolean).map(x => h('small', x))
    if (kind === 'switch') return h('label', [h('input', { type: 'checkbox', role: 'switch', checked: now ?? item.default === true, onChange: e => set(e.target.checked) }), name, notes])
    if (kind === 'pixels') return h('div', { class: 'pic' }, [h('small', name), h(Paint, { name: item.name, art: now, color: row[item.color], size: item.size, onDraw: set }), notes])
    if (kind === 'image') return h('div', { class: 'pic' }, [h('small', name), now && (box.src(now) ? h('img', { src: box.src(now), alt: item.name }) : h('p', { class: 'none' }, t('image.none'))),
      h('div', { class: 'acts' }, [h('label', { class: 'file' }, [now ? t('image.swap') : t('image.pick'), h('input', { type: 'file', accept: 'image/*', 'aria-label': item.name, disabled: k.s.busy, onChange: pick(k, set, box.take) })]), now && k.button(t('remove'), () => set(null))]), notes])
    const hint = item.default == null ? '' : [item.default].flat().join('\n'), more = { value: now ?? '', placeholder: hint, onInput: type }
    return h('label', [h('span', kind === 'lines' ? t('each.line', { name }) : name),
      kind === 'long' ? h('textarea', { ...more, rows: 4, spellcheck: false })
        : kind === 'lines' ? h('textarea', { ...more, rows: 4, value: now?.join('\n') ?? '', onInput: e => set(e.target.value.split('\n')) })
          : kind === 'pick' ? h('select', { value: now ?? '', onChange: type }, ['', ...item.choices].map(v => h('option', { value: v }, v || (hint ? t('unset.default', { what: hint }) : t('unset')))))
            : h('input', { ...more, ...kind === 'date' ? { type: 'date' } : { type: 'text' }, ...kind === 'number' ? { inputmode: 'numeric' } : {}, ...kind === 'when' && !hint ? { placeholder: t('f.when.rule') } : {}, ...kind === 'color' && !hint ? { placeholder: '#6f86ea' } : {} }), notes])
  }
  /** 一组字段，少用的收进“更多”。里面有要改的，一打开就展开 */
  const some = (key, fields, draw, hot) => {
    const less = fields.filter(f => f.more), names = less.map(f => f.name)
    return [...fields.filter(f => !f.more).map(draw), less.length > 0 && h('details', { key: `more ${key}`, class: 'more', onVnodeMounted: ({ el }) => { el.open = less.some(hot) } }, [h('summary', t('more', { names: names.slice(0, 4), many: names.length > 4 ? 'yes' : 'no' })), ...less.map(draw)])]
  }
  const blank = v => v == null || v === ''
  const called = (item, row, skip) => item.fields.filter(f => f.kind === 'line' && f.key !== skip).map(f => row[f.key]).find(Boolean) || t('unnamed')
  const also = (item, row) => { const [, ...rest] = item.fields.filter(f => ['line', 'when', 'date', 'pick', 'number'].includes(f.kind) && row[f.key]).sort((a, b) => (b.kind === 'line') - (a.kind === 'line')); return rest.slice(0, 3).map(f => String(row[f.key])).join('　') }
  // only 是只看写着某一个的那几条：{ key, value }。open(条) 给的话，点开去别处改
  const rows = (k, box, whole, { only, open } = {}) => {
    const fields = whole.fields.filter(f => f.key !== only?.key), item = { ...whole, fields }, by = box.s.each?.key
    const list = box.s.values[item.key], { form } = k.s, seen = (list ?? []).map((x, i) => i).filter(i => !only || list[i][only.key] === only.value), edit = (index, now) => { k.s.form = { box: box.name, key: item.key, index, now } }
    const change = (said, f) => () => { k.s.sent = false; k.say(said, box.change(item.key, f)) }
    if (box.s.odd.includes(item.key)) return h('p', { class: 'bad' }, t('odd.repo', { name: item.name }))
    if (form?.key === item.key && form.box === box.name) {
      const { index, now } = form, name = called(item, now, by), wrong = f => box.s.odd.includes(`${item.key}.${now.at}.${f.key}`)
      return h('form', { class: 'sheet', onSubmit: e => { e.preventDefault(); k.s.form = null; change(index < 0 ? t('added', { name }) : t('edited', { name }), l => { if (index < 0) l.push(now); else l[index] = now })() } }, [
        h('h3', index < 0 ? t('add.item') : t('edit.item')), ...some(`${item.key} ${now.at}`, fields, f => say(k, box, f, now[f.key], v => { now[f.key] = v }, wrong(f) && now[f.key] === undefined, now), f => wrong(f) || f.must && blank(now[f.key])),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, t('save')), k.button(t('cancel'), () => { k.s.form = null }), index >= 0 && k.button(t('delete.item'), () => { k.s.form = null; change(t('removed', { name }), l => l.splice(index, 1))() })])])
    }
    const move = (i, to, n) => change(t('moved', { name: called(item, list[i], by), n: n + 1 }), l => l.splice(to, 0, ...l.splice(i, 1))), off = !!form
    const told = [!only && box.s.groups.every(g => g.group !== item.name) && item.name, item.help].filter(Boolean).join(t('comma')) // 标题已经是这个名字的，不再说一遍
    return [told && h('small', told),
      seen.length ? h('ul', seen.map((i, n) => [list[i], i, n]).map(([x, i, n]) => h('li', { key: `${x.at ?? 'new'}-${i}` }, [
        ...item.fields.filter(f => f.kind === 'pixels' && x[f.key]).map(f => small(x[f.key], x[f.color])),
        ...item.fields.filter(f => f.kind === 'image' && box.src(x[f.key])).map(f => h('img', { src: box.src(x[f.key]), alt: t('of', { who: called(item, x, by), what: f.name }) })),
        h('div', { class: 'what' }, [h('b', called(item, x, by)), h('small', also(item, x)), ...item.fields.filter(f => f.kind === 'switch' && !(x[f.key] ?? f.default === true)).map(f => h('small', t('is.off', { name: f.name })))]),
        h('div', { class: 'acts' }, [k.button(t('up'), move(i, seen[n - 1], n - 1), { disabled: off || !n, 'aria-label': t('up.of', { name: called(item, x, by) }) }), k.button(t('down'), move(i, seen[n + 1], n + 1), { disabled: off || n === seen.length - 1, 'aria-label': t('down.of', { name: called(item, x, by) }) }), open?.(x) ? k.button(t('edit'), open(x), { disabled: off }) : k.button(t('edit'), () => edit(i, { ...x }), { disabled: off })])]))) : k.none(t('none.content')),
      h('div', { class: 'acts' }, k.button(t('add'), () => edit(-1, only ? { [only.key]: only.value } : {}), { disabled: off || (list?.length ?? 0) >= item.most }))]
  }
  const LOOK = {
    note: (box, fields) => {
      const get = (...kinds) => fields.filter(f => kinds.includes(f.kind)).map(box.seen).flat().filter(x => typeof x === 'string' && x.trim()), [url] = get('url'), line = get('line'), text = [...get('long', 'lines'), ...fields.some(f => f.kind === 'url') ? [] : line] // 有地址的，那一行是链接上的字
      if (!text.length) return h('p', { class: 'none' }, t('note.empty'))
      return [fields.some(f => f.kind === 'switch' && box.seen(f) !== true) && h('small', t('note.off')), h('div', { class: 'note' }, [text.join('\n'), url && [' ', h('u', { title: url }, line[0] ?? t('see'))]])]
    },
    console: (box, fields) => h('pre', { class: 'term', tabindex: 0 }, fields.filter(f => ['line', 'long', 'lines'].includes(f.kind)).map(box.seen).flat().filter(Boolean).join('\n') || ' ')
  }
  const part = (k, box, g, named = true) => [named && h('h3', g.group), ...some(g.group, g.fields, f => f.kind === 'list' ? rows(k, box, f, box.s.each ? { open: whole(k, box) } : {}) : say(k, box, f, box.s.values[f.key], v => { box.s.values[f.key] = v; k.s.sent = false }, box.s.odd.includes(f.key), box.s.values), f => box.s.odd.includes(f.key) || f.must && blank(box.s.values[f.key])),
    LOOK[g.look] && [h('small', t('look')), LOOK[g.look](box, g.fields)]]
  const live = k => k.s.sent && host.go && host.has?.('deploy') && k.button(t('live'), () => host.go('deploy'))
  const sheet = (k, { name, title, unread }, only = '') => {
    const box = forms.open(name)
    if (unread) return h('p', { class: 'bad' }, unread)
    if (k.s.parts) return check(k, title, box, true)
    return [
      ...box.s.groups.filter(g => !only || g.group === only).map(g => h('section', { key: g.group, class: 'sheet', 'aria-label': g.group }, part(k, box, g, g.group !== (only || title)))),
      !k.s.form && h('div', { class: 'acts bar' }, [...ready(k, title, box), !box.dirty().length && live(k)])
    ]
  }

  /* 资料的目录 */
  const move = go => { map.s.at = go; history.pushState({ writing: go }, ''); deep++ }
  const visit = (k, go) => k.run(async () => {
    if (go.startsWith('page:')) { history.pushState({ writing: map.s.at }, ''); deep++; return store.open(go) }
    move(go); await store.load('desk'); scrollTo(0, 0)
  })
  let deep = 0
  // 手机上按返回，先回上一层，不离开这一页
  const back = k => async e => {
    const to = e.state?.writing
    if (!deep || !has('desk') || to === undefined && location.hash.slice(1) !== here) return
    deep--
    if (editor.s.post) { await editor.keep().catch(() => {}); editor.s.post = null }
    map.s.at = to ?? from
    k.run(() => store.load('desk'))
  }
  let here = '', from = '', stop
  const changed = go => {
    const { form, group } = map.parts(go)
    return Object.entries(forms.made).some(([name, box]) => {
      const keys = box.dirty(), mine = box.s.groups.find(g => g.group === group)?.fields.map(f => f.key)
      return keys.length > 0 && (name === form ? !mine || keys.some(x => mine.includes(x)) : map.s.inside[name]?.split('#')[0] === form)
    }) || data.dirty().includes(form) && !forms.made[form]
  }
  const tile = (k, x) => h('button', { key: x.go, type: 'button', class: 'go', disabled: k.s.busy, onClick: () => visit(k, x.go) }, [h('b', x.name), h('small', { class: changed(x.go) || x.unread ? 'bad' : '' }, changed(x.go) ? t('dirty') : x.note)])
  const index = k => {
    const { s } = map
    return [
      h('input', { id: 'find-desk', type: 'search', maxlength: 100, placeholder: t('find.desk'), 'aria-label': t('find.data'), value: s.words, onInput: e => { s.words = e.target.value; map.seek(x => { k.s.wrong = x.message }) } }),
      s.unread && h('p', { class: 'bad' }, s.unread),
      s.found ? s.found.length ? h('div', { class: 'found' }, s.found.map(x => h('button', { key: x.go, type: 'button', class: 'go', disabled: k.s.busy, onClick: () => visit(k, x.go) }, [h('b', x.name), ...x.lines.map(line => h('small', line))]))) : k.none(t('none.match'))
        : (s.groups ?? []).map((g, i) => { const tiles = h('div', { class: { grid: true, top: !i } }, g.items.map(x => tile(k, x))); return g.fold ? h('details', { key: g.name, class: 'fold' }, [h('summary', g.name), tiles]) : h('section', { key: g.name, 'aria-label': g.name }, [h('h3', g.name), tiles]) })
    ]
  }

  /* 一整个东西，像一个项目：它那一条、正文、专门的一份表单、别处写着它的几条，都在这里改，一次发布 */
  const whole = (k, box) => row => row[box.s.each.key] && !k.s.form && (() => visit(k, `${box.name}#${row[box.s.each.key]}`))
  const folds = {} // 哪几块展开着，看完改动、换一个项目回来还是那样
  const one = (k, box, title, mine) => {
    const { each, values, odd } = box.s, item = box.s.groups[0].fields[0], at = values[item.key]?.findIndex(x => x[each.key] === mine) ?? -1, row = values[item.key]?.[at]
    if (!row) return k.none(t('gone.of', { title, name: mine }))
    const has = name => forms.s.items.some(x => x.name === name && !x.unread), fresh = row.at === undefined
    const own = each.form?.replace('{id}', mine), extra = own && has(own) && own !== box.name ? forms.open(own) : null
    const lists = Object.entries(each.lists).filter(([name]) => has(name)).flatMap(([name, key]) => { const other = forms.open(name); return other.s.groups.flatMap(g => g.fields).filter(f => f.kind === 'list' && f.fields.some(x => x.key === key)).map(f => ({ other, f, only: { key, value: mine } })) })
    const page = each.page ? `page:${each.page.replace('{id}', mine)}` : '', text = page && store.body(page)
    const all = together([box, ...extra ? [extra] : [], ...new Set(lists.map(x => x.other)), ...text ? [text] : []]), name = called(item, row, each.key)
    if (k.s.parts) return check(k, name, all, true)
    const fold = (key, name, note, inside, open = false) => h('details', { key: `${mine} ${key}`, class: 'sheet', onVnodeMounted: ({ el }) => { el.open = folds[key] ?? open }, onToggle: e => { if (e.target.isConnected) folds[key] = e.target.open } }, [h('summary', [h('b', name), note && h('small', note)]), inside])
    const wrong = f => odd.includes(`${item.key}.${row.at}.${f.key}`)
    const count = ({ other, f, only }) => (other.s.values[f.key] ?? []).filter(x => x[only.key] === mine).length
    const drop = () => {
      const undo = [box.change(item.key, l => l.splice(at, 1)), ...lists.filter(count).map(({ other, f, only }) => other.change(f.key, l => l.splice(0, l.length, ...l.filter(x => x[only.key] !== mine))))]
      move(box.name); k.say(text?.s.there ? t('removed.text', { name }) : t('removed', { name }), () => undo.forEach(f => f()))
    }
    return [
      h('div', { class: 'who' }, [...item.fields.filter(f => f.kind === 'pixels' && row[f.key]).map(f => small(row[f.key], row[f.color])), h('div', [h('h3', name), h('small', mine)])]),
      fold('row', t('basics'), '', some(`${mine} row`, item.fields.filter(f => f.key !== each.key), f => say(k, box, f, row[f.key], v => { row[f.key] = v; k.s.sent = false }, wrong(f) && row[f.key] === undefined, row), f => wrong(f) || f.must && blank(row[f.key])), true),
      extra && fold('extra', t('page.words'), '', extra.s.groups.map(g => part(k, extra, g, extra.s.groups.length > 1))),
      ...lists.map(x => fold(`${x.other.name} ${x.f.key}`, x.f.name, count(x) ? t('count', { n: count(x) }) : t('none'), rows(k, x.other, x.f, { only: x.only }))),
      text && (text.s.there || !extra) && fold('text', t('body'), text.s.saved ? text.s.live ? t('note.edited') : t('note.draft') : text.s.there ? '' : t('unwritten'), [
        fresh && !text.s.there ? k.none(t('first', { name })) : h('div', { class: 'acts' }, text.s.there ? k.button(text.s.saved ? t('keep') : t('open'), () => visit(k, page)) : k.act(t('write.body'), async () => { await editor.createPage({ type: '', title: name, name: page.slice(5) }) })),
        text.s.saved && h('label', [h('input', { type: 'checkbox', checked: text.s.on, onChange: e => { text.s.on = e.target.checked } }), t('together')])]),
      !k.s.form && h('div', { class: 'acts bar' }, [...ready(k, name, all), !all.dirty().length && live(k)]),
      !k.s.form && k.sure('drop', t('delete.of', { name }), t('delete.of.why'), t('delete'), async () => drop())
    ]
  }
  const shelf = k => {
    const { at } = map.s, { form, group, mine } = map.parts()
    if (!at) return index(k)
    const it = forms.s.items.find(x => x.name === form), title = map.name(at) ?? group ?? it?.title, root = mine ? map.name(form) ?? it?.title : ''
    const row = mine && forms.made[form]?.s.values.rows?.find(x => x[forms.made[form].s.each?.key] === mine)
    const link = (name, go) => k.button(name, () => visit(k, go), { class: 'link' })
    const here = mine ? row && it ? called(forms.made[form].s.groups[0].fields[0], row, forms.made[form].s.each.key) : mine : title || it?.title || FILES[form]
    const inside = at.startsWith('type:') ? papers(k, at.slice(5)) : !it ? facts(k, form) : it.unread ? h('p', { class: 'bad' }, it.unread) : mine ? one(k, forms.open(form), root, mine) : sheet(k, { ...it, title: here }, group)
    return [h('p', { class: 'crumb' }, [link(t('data'), ''), ' › ', mine && [link(root, form), ' › '], h('span', { 'aria-current': 'page' }, here)]), h('div', { key: at }, inside)]
  }

  /* 图片 */
  const swap = (k, x) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const wait = await images.replace(x, await redraw(file, x.path.split('.').pop().toLowerCase().replace('jpg', 'jpeg'))); k.say(wait ? t('swapped.queued') : t('swapped')) })
  }
  const jump = u => async () => { if (u.id.startsWith('data:')) await store.show(u.id.slice(5)); else await store.open(u.id) }
  const users = (k, x) => {
    const all = x.used.filter((u, i) => x.used.findIndex(v => v.id === u.id) === i), some = all.slice(0, 3), link = u => /\//.test(u.id) ? u.title : k.act(u.title, jump(u), { class: 'link' }) // 编号是文件位置的，后台里没有地方改
    return x.waiting ? t('going') : some.length ? h('small', [t('used.by'), some.flatMap((u, i) => [i > 0 && t('list.comma'), link(u)]), all.length > 3 && t('used.more', { n: all.length })]) : images.s.unread.length ? t('unknown') : t('unused')
  }
  const gallery = k => {
    if (!images.s.items) return null
    const { items, total, unread } = images.s, idle = images.unused(), all = k.s.only && idle.length ? idle : items, rows = all.slice(0, k.s.shown)
    const remove = some => async () => { const wait = await images.remove(some); k.say(wait ? t('gone.queued') : t('image.gone')) }
    if (!items.length) return k.none(t('none.images'))
    return [
      h('p', t('total', { n: items.length, size: size(total) })),
      unread.length > 0 && h('p', { class: 'bad' }, t('blind', { names: unread.slice(0, 3).map(u => t('quoted', { name: u.title })), n: unread.length > 3 ? unread.length : 0 })),
      idle.length > 0 && h('div', { class: 'acts' }, [h('label', [h('input', { type: 'checkbox', checked: k.s.only, onChange: e => { k.s.only = e.target.checked } }), t('only', { n: idle.length })]),
        k.sure('idle', t('idle', { n: Math.min(idle.length, 100) }), t('idle.why', { size: size(idle.slice(0, 100).reduce((n, x) => n + x.size, 0)) }), t('delete'), remove(idle.slice(0, 100)))]),
      h('ul', rows.map(x => {
        const name = x.path.split('/').pop(), src = !x.waiting && picture?.(x)
        return h('li', { key: x.path }, [src && h('img', { key: `${src} ${x.version}`, src, alt: name, loading: 'lazy', onError: e => { e.target.style.visibility = 'hidden' } }),
          h('div', { class: 'what' }, [h('b', name), h('small', size(x.size)), [users(k, x)].map(u => typeof u === 'string' ? h('small', u) : u)]),
          !x.waiting && h('div', { class: 'acts' }, [['png', 'webp', 'jpeg', 'gif'].includes(x.kind) && h('label', { class: 'file' }, [t('image.swap'), h('input', { type: 'file', accept: 'image/*', 'aria-label': t('swap.image', { name }), disabled: k.s.busy, onChange: swap(k, x) })]),
            !x.used.length && !unread.length && k.sure(x.path, t('delete'), t('delete.image'), t('delete'), remove([x]), { 'aria-label': t('delete.named', { name }) })])])
      })),
      rows.length < all.length && h('p', k.button(t('load.more'), () => { k.s.shown += 30 }))
    ]
  }
  const VIEW = { desk: shelf, posts: list, pages: papers, data: facts, images: gallery }
  return page('writing', () => tabs?.includes('posts') ? t('posts') : tabs && ['desk', 'data', 'forms'].some(x => tabs.includes(x)) ? t('data') : t('page.title'), {
    state: { ...BLANK, clash: false, review: null, history: null, at: '', cats: '', tags: '', look: false, only: false, shown: 30 }, load,
    enter: k => {
      store.opened.push(mine)
      if (has('posts') || has('desk')) store.hear({ failed: e => { k.s.wrong = e.message }, clash: () => { k.s.clash = true } })
      here = location.hash.slice(1); from = map.s.at; deep = 0
      const turn = back(k)
      addEventListener('popstate', turn); stop = () => removeEventListener('popstate', turn)
      watch([now, () => map.s.at], () => { Object.assign(k.s, BLANK) })
      watch(() => editor.s.turn, async () => { show(k); await nextTick(); if (editor.s.post && !editor.s.post.live && !editor.s.post.meta.title) document.getElementById('f-title')?.focus() }, { immediate: true })
    },
    leave: () => { store.opened.splice(store.opened.indexOf(mine), 1); clearTimeout(timer); stop?.(); if (has('posts') || has('desk')) { editor.keep().catch(() => {}); posts.forget() } },
    view: k => {
      if (writing()) return desk(k)
      const tab = now(), items = bar()
      return [
        items.length > 1 && k.tabs(tab, items, to => k.run(() => store.show(to))),
        tab && (VIEW[tab] ? VIEW[tab](k) : sheet(k, forms.s.items.find(x => `form:${x.name}` === tab)))
      ]
    }
  })
}

// 下面的 title 给旧版框架看，新版用 label，跟着语言变
export default (host, options) => writingPlugin({ blocks: [{ id: 'all', path: '/writing', title: '写作', label: () => words(host)('page.title'), component: createPage(host, { path: '/writing', ...options }), perm: 'writing:edit', fits: ['page'] }] }) // i18n: 旧版框架只认 title
