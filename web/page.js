// 现成的写作页，在后台安装时由插件管理加载：文章、资料、图片，和网站自己说有哪些字段的表单。站点也可以不用它，照 index.js 自己写。预览要用网站自己的排版，由站点给
import { h, nextTick, reactive, watch } from 'vue'
import { asPicture, createSays, createStore as makeStore, FILES, insert, redraw, shrink, TOOLS, wrap, writingPlugin } from './index.js'
import { FIELDS, fill, nameOf, START } from './fields.js'
import { changes, page, size } from './parts.js'
import { Paint, small } from './pixels.js'
import { together } from './shelf.js'
import { stamp, when } from './time.js'

const cut = (text, by) => text.split(by).map(x => x.trim()).filter(Boolean)
const local = t => stamp(t).replace(' ', 'T')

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
  const { posts, data, images, forms, editor, desk: map } = store
  const has = tab => !tabs || tabs.includes(tab) || tabs.includes('forms') && tab.startsWith('form:')
  const mine = { path, has }
  store.pages.push(mine)
  const own = () => Object.keys(FILES).filter(key => !forms.s.items.some(x => x.name === key)) // 网站自己放了表单的，用那一栏改
  const bar = () => {
    const all = { posts: [['posts', '文章']], desk: [['desk', '资料']], pages: [['pages', '单页']], data: own().length ? [['data', '资料']] : [], forms: forms.s.items.map(x => [`form:${x.name}`, x.title]), images: [['images', '图片']] }
    return (tabs ?? ['posts', 'desk', 'images']).flatMap(t => all[t] ?? all.forms.filter(([key]) => key === t))
  }
  const now = () => { const keys = bar().map(([key]) => key); return store.s.tabs.find(t => keys.includes(t)) ?? keys[0] }
  const writing = () => editor.s.post && has(store.home(editor.s.post.id))
  const load = async () => {
    await forms.load().catch(() => {}) // 表单读不到，别的栏照常
    const tab = now()
    if (!writing() && tab && !forms.s.items.find(x => `form:${x.name}` === tab)?.unread) await store.load(tab)
  }
  const area = () => document.querySelector('[data-plugin="writing"] .body')

  /* 列表 */
  const off = p => p.hidden && p.type && '已隐藏'
  const state = p => p.unread ? '无法读取' : p.broken ? '草稿无法解密' : !p.published ? '草稿' : p.edited ? '已修改' : p.locked ? '加密' : ''
  const mark = p => [p.sticky && '置顶', off(p), state(p)].filter(Boolean).join('，')
  const show = k => { const { post } = editor.s; if (!post) return; const { meta } = post; Object.assign(k.s, { clash: false, review: null, history: null, at: '', cats: meta.categories?.join(' / ') ?? '', tags: meta.tags?.join('，') ?? '', look: false }); paint(); if (!posts.s.all && meta.categories) posts.once().catch(() => {}) }
  const open = (k, id) => () => store.open(id)
  const item = (k, p) => k.row(p.id, p.title || '无标题', [[p.date?.slice(0, 10), p.categories?.join(' / ')].filter(Boolean).join('　'), mark(p), p.unread, p.warn && h('small', { class: 'bad' }, p.warn)], p.unread ? [] : p.broken
    ? k.sure(p.id, '放弃草稿', p.published ? '已发布的版本不受影响' : '放弃后无法恢复', '放弃', async () => { await posts.drop(p.id); await load() }) : k.act('编辑', open(k, p.id)))
  const list = k => {
    const rows = posts.rows()
    return [
      h('div', { class: 'acts' }, k.main('写文章', store.write)),
      h('input', { id: 'find', type: 'search', maxlength: 100, placeholder: '搜索标题和正文', 'aria-label': '搜索标题和正文', value: posts.s.words, onInput: e => { posts.s.words = e.target.value; posts.seek(x => { k.s.wrong = x.message }) } }),
      k.tabs(posts.s.tab, [['all', '全部'], ['draft', '未发布']], tab => { posts.s.tab = tab }),
      rows?.length ? h('ul', rows.map(p => item(k, p))) : k.none(posts.s.found ? '未找到匹配的文章' : posts.s.tab === 'draft' ? '暂无未发布的文章' : '暂无文章')
    ]
  }

  /* 单页，和网站自己说有哪几种的特殊类型 */
  const born = k => e => {
    e.preventDefault()
    const { type, title, name } = k.s.fresh
    k.run(async () => { await editor.createPage({ type, title: title.trim(), name: name.trim() }); k.s.fresh = null })
  }
  const newPage = k => {
    const { fresh } = k.s, type = posts.s.types.find(t => t.type === fresh.type), set = key => e => { fresh[key] = e.target.value }
    return h('form', { class: 'sheet', onSubmit: born(k) }, [
      h('h3', `添加${type.name}`), type.help && h('p', type.help),
      k.field('标题', { value: fresh.title, required: true, maxlength: 200, onInput: set('title') }),
      k.field('文件名（用于网址，创建后不能更改）', { value: fresh.name, required: true, maxlength: 60, pattern: '[a-z0-9]+(-[a-z0-9]+)*', title: '小写字母、数字和横线', autocapitalize: 'none', spellcheck: false, onInput: set('name') }),
      h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '保存'), k.button('取消', () => { k.s.fresh = null })])
    ])
  }
  const papers = (k, only) => {
    if (k.s.fresh) return newPage(k)
    const groups = posts.groups().filter(g => !only || g.type === only)
    return [
      posts.s.typesUnread && h('p', { class: 'bad' }, posts.s.typesUnread),
      ...groups.map(g => (g.type || g.pages.length > 0) && h('section', { key: g.type, class: 'group', 'aria-label': g.name || '单页' }, [
        g.name && h('div', { class: 'acts' }, [h('h3', g.name), g.type && k.button(`新建${g.name}`, () => { k.s.fresh = { type: g.type, title: '', name: '' } })]),
        g.pages.length ? h('ul', g.pages.map(p => item(k, { published: true, ...p }))) : k.none('暂无内容')])),
      !groups.some(g => g.type || g.pages.length) && k.none('暂无单页，请检查设置中的“单页目录”')
    ]
  }

  /* 预览。边打字边画，后来的盖掉先前的 */
  const look = reactive({ html: '', wrong: '' })
  let turn = 0, timer
  const paint = async () => {
    clearTimeout(timer)
    const me = ++turn, { post } = editor.s
    if (!preview || !post) return
    try { const html = await preview(post); if (me === turn) Object.assign(look, { html, wrong: '' }) } catch (e) { if (me === turn) Object.assign(look, { html: '', wrong: `预览失败：${e.message}` }) }
  }
  const touch = () => { editor.touch(); if (preview) { clearTimeout(timer); timer = setTimeout(paint, 250) } }
  const paper = ({ meta }) => h('article', { class: 'look', 'aria-label': '预览' }, [h('h1', meta.title || '无标题'), meta.date && h('p', h('time', meta.date.slice(0, 10))),
    look.wrong ? h('p', { class: 'bad' }, look.wrong) : h('div', { class: 'paper', innerHTML: look.html })])

  /* 编辑 */
  const close = async () => { await editor.keep(); editor.s.post = null; posts.forget(); await load() }
  const publish = (k, got, at) => async () => {
    const { title } = editor.s.post.meta, queued = await editor.publish(got, at)
    const name = title || '此页面'
    k.say(at ? `${name} 将于 ${stamp(at)} 发布` : queued ? `${name} 已加入发布队列` : `${name} 已发布`)
  }
  const review = k => async () => {
    const { meta, body } = editor.s.post
    const named = meta.title.trim() || editor.s.post.live?.meta.title === '' // 单页原来就没标题的不逼着写
    if (!named || !body.trim()) throw new Error(named ? '请输入正文' : '请输入标题')
    const got = await editor.changes()
    if (got) k.s.review = got; else k.say('没有更改')
  }
  const tool = (k, kind) => { k.s.look = false; nextTick(() => wrap(area(), kind)) }
  const addPicture = k => e => {
    const file = e.target.files[0]
    e.target.value = ''
    k.s.look = false
    if (file) k.run(async () => {
      const blob = await shrink(file).catch(() => { throw new Error('无法打开图片，请使用 JPG 或 PNG 格式') }), src = await editor.addImage(blob)
      if (src && area()) insert(area(), `\n![${file.name.replace(/\.[^.]+$/, '').replace(/[[\]]/g, '')}](${src})\n`)
      k.say(`图片已从 ${size(file.size)} 压缩到 ${size(blob.size)}，并移除拍摄位置`)
    })
  }
  // 页面里的图和正文的图一样，先挂在草稿上
  const drawn = {}, sheetBox = { src: v => drawn[v] ?? (v && picture?.({ url: v, path: `public${v}` })) ?? '', take: async file => {
    const blob = await shrink(file).catch(() => { throw new Error('无法打开图片，请使用 JPG 或 PNG 格式') }), src = await editor.addImage(blob)
    if (src) drawn[src] = URL.createObjectURL(blob)
    return src
  } }
  const desk = k => {
    const { post } = editor.s, { meta } = post, { s } = k, typed = set => e => { set(e.target.value); s.review = null; touch() }
    const text = (name, value, set, more) => k.field(name, { value, onInput: typed(set), ...more }), fresh = !post.live
    return h('div', { key: editor.s.turn, class: { desk: true, two: preview, looking: s.look } }, [h('div', [
      h('div', { class: 'acts' }, [k.act('返回', close), h('span', { class: 'none', role: 'status' }, post.note), k.main('发布', review(k)), k.act('历史版本', async () => { s.history = await editor.history() })]),
      s.clash && h('div', { class: 'acts bad' }, ['这篇内容已在其他窗口保存。', k.act('保留当前内容', async () => { await editor.insist(); s.clash = false }), k.act('使用其他窗口的内容', open(k, post.id))]),
      post.warn && h('p', { class: 'bad' }, `${post.warn}。修正后才能发布`),
      post.stale && h('p', { class: 'bad' }, '这篇内容在别处有更新，发布前请核对差异'),
      s.review && h('section', { class: 'sheet', 'aria-label': '确认发布' }, [
        changes([s.review]), careful([s.review]), s.review.stale && h('p', { class: 'bad' }, '现在发布，标红的行将被删除'),
        k.field('发布时间（留空则立即发布）', { type: 'datetime-local', value: s.at, min: local(Date.now()), onInput: e => { s.at = e.target.value } }),
        h('div', { class: 'acts' }, [k.main(s.at ? '定时发布' : '发布', () => publish(k, s.review, s.at ? when(s.at) : undefined)()), k.button('继续编辑', () => { s.review = null })])
      ]),
      s.history && h('section', { class: 'sheet' }, [s.history.length ? h('ul', s.history.map(x => k.row(x.id, stamp(x.at), x.title, k.act('恢复此版本', async () => { await editor.restore(x.id); k.say('已恢复，恢复前的内容也已保留') })))) : k.none('暂无历史版本'), k.button('收起', () => { s.history = null })]),
      text('标题', meta.title, v => { meta.title = v }, { id: 'f-title', maxlength: 200 }),
      'sticky' in meta && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: meta.sticky, onChange: e => { meta.sticky = e.target.checked; s.review = null; editor.touch() } }), '置顶']),
      meta.type && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: !meta.hidden, onChange: e => { meta.hidden = !e.target.checked; s.review = null; editor.touch() } }), '在网站上显示']),
      !meta.date && text('简介', meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
      post.type?.fields.length > 0 && meta.fields && h('section', { class: 'sheet', 'aria-label': post.type.name }, [h('h3', post.type.name), post.type.help && h('p', post.type.help),
        ...post.type.fields.map(f => say(k, sheetBox, f, meta.fields[f.key], v => { if (post !== editor.s.post) return; post.meta.fields[f.key] = v; s.review = null; editor.touch() }, false, meta.fields))]),
      meta.date && h('details', [h('summary', '日期、分类、标签、摘要'),
        meta.date && text('日期', `${meta.date.slice(0, 10)}T${(meta.date.slice(11) || '08:00').slice(0, 5)}`, v => { if (v) meta.date = `${v.replace('T', ' ')}:00` }, { type: 'datetime-local' }),
        meta.categories && text('分类（用 / 分隔）', s.cats, v => { s.cats = v; meta.categories = cut(v, '/') }, { list: 'cats' }), meta.categories && h('datalist', { id: 'cats' }, posts.categories().map(c => h('option', { key: c, value: c }))),
        meta.tags && text('标签（用逗号分隔）', s.tags, v => { s.tags = v; meta.tags = cut(v, /[,，、]/) }),
        text('摘要', meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
        meta.tags && h('label', [h('input', { type: 'checkbox', role: 'switch', checked: !meta.hidden, onChange: e => { meta.hidden = !e.target.checked; editor.touch() } }), '在网站上显示'])]),
      h('div', { class: 'acts tools', role: 'toolbar', 'aria-label': '排版' }, [...TOOLS.map(([kind, name]) => h('button', { type: 'button', onClick: () => tool(k, kind) }, name)), h('label', { class: 'file' }, ['图片', h('input', { type: 'file', accept: 'image/*', disabled: s.busy, onChange: addPicture(k) })]), preview && k.button('预览', () => { s.look = !s.look; paint() }, { class: 'see', 'aria-pressed': s.look })]),
      h('textarea', { id: 'f-body', class: 'body', onKeydown: e => { if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'b') { e.preventDefault(); tool(k, 'b') } }, 'aria-label': '正文', spellcheck: false, placeholder: '输入正文', value: post.body, onInput: typed(v => { post.body = v }) }),
      post.saved && k.sure('discard', fresh ? '删除草稿' : '放弃更改', fresh ? '删除后无法恢复' : '将恢复为已发布的版本', fresh ? '删除' : '放弃', async () => { await editor.discard(); posts.forget(); if (!editor.s.post) await load(); k.say(fresh ? '已删除草稿' : '已放弃更改') })
    ]), preview && paper(post)])
  }

  const careful = parts => {
    const found = [...new Set(parts.flatMap(p => p.private ?? []))]
    return found.length > 0 && h('p', { class: 'bad', role: 'alert' }, `新增内容可能包含${found.join('和')}，发布后所有人可见。请确认可以公开后再发布`)
  }
  const swaps = parts => parts.flatMap(p => p.images ?? []).map(x => h('section', { class: 'swap', 'aria-label': `更换${x.name}` }, [h('p', x.name), h('div', [
    h('figure', [h('figcaption', '当前'), x.old ? h('img', { src: x.old, alt: `当前${x.name}` }) : h('p', { class: x.had ? 'bad' : 'none' }, x.had ? '无法预览，请到网站上查看' : '暂无')]),
    h('figure', [h('figcaption', '替换为'), h('img', { src: x.new, alt: `替换后的${x.name}` })])])]))

  /* 资料和表单发布前都先看一眼 */
  const check = (k, name, box, done = '') => h('section', { class: 'sheet' }, [swaps(k.s.parts), changes(k.s.parts), careful(k.s.parts), k.s.parts.some(p => p.careful?.length) && h('p', `更换${k.s.parts.flatMap(p => p.careful ?? []).join('、')}，发布时需要验证身份`), h('div', { class: 'acts' }, [
    k.main('发布', async () => { const wait = await box.publish(); k.s.parts = null; k.s.sent = true; k.say(`${name}${wait ? '已加入发布队列' : '已发布'}${done}`) }), k.button('继续编辑', () => { k.s.parts = null })])])
  const ready = (k, name, box) => [box.dirty().length > 0 && k.main(`发布${name}更改`, async () => {
    try { k.s.parts = await box.changes() } catch (e) { if (e.status === 409) k.s.reread = true; throw e }
  }), k.s.reread && k.sure('reread', '重新加载', '未发布的更改将丢失', '重新加载', async () => { await box.reread(); k.s.reread = false })]

  /* 资料 */
  const put = k => e => {
    e.preventDefault()
    const { kind, index, now } = k.s.form, next = fill(kind, index < 0 ? {} : data.s.files[kind].items[index], now)
    if (next.id && data.s.files[kind].items.some((x, i) => i !== index && x.id === next.id)) { k.s.wrong = '标识已被使用'; return }
    k.s.wrong = ''
    const undo = data.change(kind, items => { if (index < 0) items.push(next); else items[index] = next })
    k.s.form = null
    k.say(`${index < 0 ? '已添加' : '已修改'}${nameOf(next)}，尚未发布`, undo)
  }
  const form = k => {
    const { kind, index, now } = k.s.form
    return h('form', { class: 'sheet', onSubmit: put(k) }, [
      h('h3', `${index < 0 ? '添加' : '编辑'}${FILES[kind]}`),
      ...FIELDS[kind].map(([key, name, { pick, pixels, ...more } = {}]) => pixels
        ? h('div', { class: 'pic' }, [h('small', name), h(Paint, { name, art: now[key], color: now[pixels], size: 11, onDraw: v => { now[key] = v } })])
        : pick ? k.field(name, { value: now[key] ?? '', onChange: e => { now[key] = e.target.value } }, 'select', [...new Set(['', ...pick.map(p => p[0]), now[key] ?? ''])].map(v => h('option', { value: v }, pick.find(p => p[0] === v)?.[1] ?? (v || '未设置'))))
        : k.field(name, { maxlength: 200, ...more, value: now[key] ?? '', onInput: e => { now[key] = e.target.value } })),
      h('div', { class: 'acts' }, [h('button', { class: 'main' }, '保存'), k.button('取消', () => { k.s.form = null }),
        index >= 0 && k.button('删除此条目', () => { const was = nameOf(data.s.files[kind].items[index]), undo = data.change(kind, items => items.splice(index, 1)); k.s.form = null; k.say(`已删除${was}，尚未发布`, undo) })])
    ])
  }
  const facts = (k, only) => {
    const { s } = data, kinds = own().filter(key => s.files[key] && (!only || key === only)), kind = kinds.includes(s.tab) ? s.tab : kinds[0]
    const edit = i => { k.s.form = { kind, index: i, now: { ...i < 0 ? START[kind] : s.files[kind].items[i] } } }
    if (k.s.form) return form(k)
    if (k.s.parts) return check(k, '资料', data)
    return [
      !only && k.tabs(kind, kinds.map(key => [key, FILES[key]]), tab => { s.tab = tab }),
      kinds.length ? [
        h('div', { class: 'acts' }, [k.button('添加', () => edit(-1)), ...ready(k, '资料', data)]),
        h('ul', s.files[kind].items.map((x, i) => k.row(i, x.icon ? h('span', [small(x.icon, x.day), ' ', nameOf(x)]) : nameOf(x), [x.date ?? x.since, x.tagline ?? x.text ?? x.prize].filter(Boolean).map(String), k.button('编辑', () => edit(i)))))
      ] : k.none('暂无资料')
    ]
  }

  /* 网站自己说有哪些字段的表单：网站文字、赞助这些 */
  const pick = (k, set, take = asPicture) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const got = await take(file); if (got) set(got) })
  }
  const say = (k, box, item, now, set, odd, row = {}) => {
    const { kind } = item, type = e => set(e.target.value), name = item.must ? `${item.name}（必填）` : item.name
    const notes = [item.help, odd && h('b', { class: 'bad' }, '网站中的当前值格式错误，请重新填写')].filter(Boolean).map(t => h('small', t))
    if (kind === 'switch') return h('label', [h('input', { type: 'checkbox', role: 'switch', checked: now ?? item.default === true, onChange: e => set(e.target.checked) }), name, notes])
    if (kind === 'pixels') return h('div', { class: 'pic' }, [h('small', name), h(Paint, { name: item.name, art: now, color: row[item.color], size: item.size, onDraw: set }), notes])
    if (kind === 'image') return h('div', { class: 'pic' }, [h('small', name), now && (box.src(now) ? h('img', { src: box.src(now), alt: item.name }) : h('p', { class: 'none' }, '图片无法预览')),
      h('div', { class: 'acts' }, [h('label', { class: 'file' }, [now ? '更换图片' : '选择图片', h('input', { type: 'file', accept: 'image/*', 'aria-label': item.name, disabled: k.s.busy, onChange: pick(k, set, box.take) })]), now && k.button('移除', () => set(null))]), notes])
    const hint = item.default == null ? '' : [item.default].flat().join('\n'), more = { value: now ?? '', placeholder: hint, onInput: type }
    return h('label', [h('span', kind === 'lines' ? `${name}，每行一句` : name),
      kind === 'long' ? h('textarea', { ...more, rows: 4, spellcheck: false })
        : kind === 'lines' ? h('textarea', { ...more, rows: 4, value: now?.join('\n') ?? '', onInput: e => set(e.target.value.split('\n')) })
          : kind === 'pick' ? h('select', { value: now ?? '', onChange: type }, ['', ...item.choices].map(v => h('option', { value: v }, v || (hint ? `未设置，默认为${hint}` : '未设置'))))
            : h('input', { ...more, ...kind === 'date' ? { type: 'date' } : { type: 'text' }, ...kind === 'number' ? { inputmode: 'numeric' } : {}, ...kind === 'when' && !hint ? { placeholder: '2026、2026-12 或 2026-12-25' } : {}, ...kind === 'color' && !hint ? { placeholder: '#6f86ea' } : {} }), notes])
  }
  /** 一组字段，少用的收进“更多”。里面有要改的，一打开就展开 */
  const some = (key, fields, draw, hot) => {
    const less = fields.filter(f => f.more), names = less.map(f => f.name)
    return [...fields.filter(f => !f.more).map(draw), less.length > 0 && h('details', { key: `more ${key}`, class: 'more', onVnodeMounted: ({ el }) => { el.open = less.some(hot) } }, [h('summary', `更多：${names.slice(0, 4).join('、')}${names.length > 4 ? '等' : ''}`), ...less.map(draw)])]
  }
  const blank = v => v == null || v === ''
  const called = (item, row, skip) => item.fields.filter(f => f.kind === 'line' && f.key !== skip).map(f => row[f.key]).find(Boolean) || '未命名'
  const also = (item, row) => { const [, ...rest] = item.fields.filter(f => ['line', 'when', 'date', 'pick', 'number'].includes(f.kind) && row[f.key]).sort((a, b) => (b.kind === 'line') - (a.kind === 'line')); return rest.slice(0, 3).map(f => String(row[f.key])).join('　') }
  // only 是只看写着某一个的那几条：{ key, value }。open(条) 给的话，点开去别处改
  const rows = (k, box, whole, { only, open } = {}) => {
    const fields = whole.fields.filter(f => f.key !== only?.key), item = { ...whole, fields }, by = box.s.each?.key
    const list = box.s.values[item.key], { form } = k.s, seen = (list ?? []).map((x, i) => i).filter(i => !only || list[i][only.key] === only.value), edit = (index, now) => { k.s.form = { box: box.name, key: item.key, index, now } }
    const change = (said, f) => () => { k.s.sent = false; k.say(said, box.change(item.key, f)) }
    if (box.s.odd.includes(item.key)) return h('p', { class: 'bad' }, `${item.name}在仓库中的格式错误，请先在仓库中修正`)
    if (form?.key === item.key && form.box === box.name) {
      const { index, now } = form, name = called(item, now, by), wrong = f => box.s.odd.includes(`${item.key}.${now.at}.${f.key}`)
      return h('form', { class: 'sheet', onSubmit: e => { e.preventDefault(); k.s.form = null; change(`${index < 0 ? '已添加' : '已修改'}${name}，尚未发布`, l => { if (index < 0) l.push(now); else l[index] = now })() } }, [
        h('h3', index < 0 ? '添加条目' : '编辑条目'), ...some(`${item.key} ${now.at}`, fields, f => say(k, box, f, now[f.key], v => { now[f.key] = v }, wrong(f) && now[f.key] === undefined, now), f => wrong(f) || f.must && blank(now[f.key])),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '保存'), k.button('取消', () => { k.s.form = null }), index >= 0 && k.button('删除此条目', () => { k.s.form = null; change(`已删除${name}，尚未发布`, l => l.splice(index, 1))() })])])
    }
    const move = (i, to, n) => change(`${called(item, list[i], by)}已移动到第 ${n + 1} 位，尚未发布`, l => l.splice(to, 0, ...l.splice(i, 1))), off = !!form
    const told = [!only && box.s.groups.every(g => g.group !== item.name) && item.name, item.help].filter(Boolean).join('，') // 标题已经是这个名字的，不再说一遍
    return [told && h('small', told),
      seen.length ? h('ul', seen.map((i, n) => [list[i], i, n]).map(([x, i, n]) => h('li', { key: `${x.at ?? 'new'}-${i}` }, [
        ...item.fields.filter(f => f.kind === 'pixels' && x[f.key]).map(f => small(x[f.key], x[f.color])),
        ...item.fields.filter(f => f.kind === 'image' && box.src(x[f.key])).map(f => h('img', { src: box.src(x[f.key]), alt: `${called(item, x, by)}的${f.name}` })),
        h('div', { class: 'what' }, [h('b', called(item, x, by)), h('small', also(item, x)), ...item.fields.filter(f => f.kind === 'switch' && !(x[f.key] ?? f.default === true)).map(f => h('small', `“${f.name}”未启用`))]),
        h('div', { class: 'acts' }, [k.button('上移', move(i, seen[n - 1], n - 1), { disabled: off || !n, 'aria-label': `${called(item, x, by)}上移` }), k.button('下移', move(i, seen[n + 1], n + 1), { disabled: off || n === seen.length - 1, 'aria-label': `${called(item, x, by)}下移` }), open?.(x) ? k.button('编辑', open(x), { disabled: off }) : k.button('编辑', () => edit(i, { ...x }), { disabled: off })])]))) : k.none('暂无内容'),
      h('div', { class: 'acts' }, k.button('添加', () => edit(-1, only ? { [only.key]: only.value } : {}), { disabled: off || (list?.length ?? 0) >= item.most }))]
  }
  const LOOK = {
    note: (box, fields) => {
      const get = (...kinds) => fields.filter(f => kinds.includes(f.kind)).map(box.seen).flat().filter(x => typeof x === 'string' && x.trim()), [url] = get('url'), line = get('line'), text = [...get('long', 'lines'), ...fields.some(f => f.kind === 'url') ? [] : line] // 有地址的，那一行是链接上的字
      if (!text.length) return h('p', { class: 'none' }, '暂无内容，网站上不显示')
      return [fields.some(f => f.kind === 'switch' && box.seen(f) !== true) && h('small', '已停用，网站上不显示'), h('div', { class: 'note' }, [text.join('\n'), url && [' ', h('u', { title: url }, line[0] ?? '查看')]])]
    },
    console: (box, fields) => h('pre', { class: 'term', tabindex: 0 }, fields.filter(f => ['line', 'long', 'lines'].includes(f.kind)).map(box.seen).flat().filter(Boolean).join('\n') || ' ')
  }
  const part = (k, box, g, named = true) => [named && h('h3', g.group), ...some(g.group, g.fields, f => f.kind === 'list' ? rows(k, box, f, box.s.each ? { open: whole(k, box) } : {}) : say(k, box, f, box.s.values[f.key], v => { box.s.values[f.key] = v; k.s.sent = false }, box.s.odd.includes(f.key), box.s.values), f => box.s.odd.includes(f.key) || f.must && blank(box.s.values[f.key])),
    LOOK[g.look] && [h('small', '预览'), LOOK[g.look](box, g.fields)]]
  const live = k => k.s.sent && host.go && host.has?.('deploy') && k.button('查看上线状态', () => host.go('deploy'))
  const sheet = (k, { name, title, unread }, only = '') => {
    const box = forms.open(name)
    if (unread) return h('p', { class: 'bad' }, unread)
    if (k.s.parts) return check(k, title, box, '，上线后生效')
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
  const tile = (k, x) => h('button', { key: x.go, type: 'button', class: 'go', disabled: k.s.busy, onClick: () => visit(k, x.go) }, [h('b', x.name), h('small', { class: changed(x.go) || x.unread ? 'bad' : '' }, changed(x.go) ? '有未发布的更改' : x.note)])
  const index = k => {
    const { s } = map
    return [
      h('input', { id: 'find-desk', type: 'search', maxlength: 100, placeholder: '搜索名称或内容', 'aria-label': '搜索资料', value: s.words, onInput: e => { s.words = e.target.value; map.seek(x => { k.s.wrong = x.message }) } }),
      s.unread && h('p', { class: 'bad' }, s.unread),
      s.found ? s.found.length ? h('div', { class: 'found' }, s.found.map(x => h('button', { key: x.go, type: 'button', class: 'go', disabled: k.s.busy, onClick: () => visit(k, x.go) }, [h('b', x.name), ...x.lines.map(t => h('small', t))]))) : k.none('未找到匹配的内容')
        : (s.groups ?? []).map((g, i) => { const tiles = h('div', { class: { grid: true, top: !i } }, g.items.map(x => tile(k, x))); return g.fold ? h('details', { key: g.name, class: 'fold' }, [h('summary', g.name), tiles]) : h('section', { key: g.name, 'aria-label': g.name }, [h('h3', g.name), tiles]) })
    ]
  }

  /* 一整个东西，像一个项目：它那一条、正文、专门的一份表单、别处写着它的几条，都在这里改，一次发布 */
  const whole = (k, box) => row => row[box.s.each.key] && !k.s.form && (() => visit(k, `${box.name}#${row[box.s.each.key]}`))
  const folds = {} // 哪几块展开着，看完改动、换一个项目回来还是那样
  const one = (k, box, title, mine) => {
    const { each, values, odd } = box.s, item = box.s.groups[0].fields[0], at = values[item.key]?.findIndex(x => x[each.key] === mine) ?? -1, row = values[item.key]?.[at]
    if (!row) return k.none(`${title}中已没有 ${mine}`)
    const has = name => forms.s.items.some(x => x.name === name && !x.unread), fresh = row.at === undefined
    const own = each.form?.replace('{id}', mine), extra = own && has(own) && own !== box.name ? forms.open(own) : null
    const lists = Object.entries(each.lists).filter(([name]) => has(name)).flatMap(([name, key]) => { const other = forms.open(name); return other.s.groups.flatMap(g => g.fields).filter(f => f.kind === 'list' && f.fields.some(x => x.key === key)).map(f => ({ other, f, only: { key, value: mine } })) })
    const page = each.page ? `page:${each.page.replace('{id}', mine)}` : '', text = page && store.body(page)
    const all = together([box, ...extra ? [extra] : [], ...new Set(lists.map(x => x.other)), ...text ? [text] : []]), name = called(item, row, each.key)
    if (k.s.parts) return check(k, name, all, '，上线后生效')
    const fold = (key, name, note, inside, open = false) => h('details', { key: `${mine} ${key}`, class: 'sheet', onVnodeMounted: ({ el }) => { el.open = folds[key] ?? open }, onToggle: e => { if (e.target.isConnected) folds[key] = e.target.open } }, [h('summary', [h('b', name), note && h('small', note)]), inside])
    const wrong = f => odd.includes(`${item.key}.${row.at}.${f.key}`)
    const count = ({ other, f, only }) => (other.s.values[f.key] ?? []).filter(x => x[only.key] === mine).length
    const drop = () => {
      const undo = [box.change(item.key, l => l.splice(at, 1)), ...lists.filter(count).map(({ other, f, only }) => other.change(f.key, l => l.splice(0, l.length, ...l.filter(x => x[only.key] !== mine))))]
      move(box.name); k.say(`已删除${name}，尚未发布${text?.s.there ? '，正文文件已保留' : ''}`, () => undo.forEach(f => f()))
    }
    return [
      h('div', { class: 'who' }, [...item.fields.filter(f => f.kind === 'pixels' && row[f.key]).map(f => small(row[f.key], row[f.color])), h('div', [h('h3', name), h('small', mine)])]),
      fold('row', '基本信息', '', some(`${mine} row`, item.fields.filter(f => f.key !== each.key), f => say(k, box, f, row[f.key], v => { row[f.key] = v; k.s.sent = false }, wrong(f) && row[f.key] === undefined, row), f => wrong(f) || f.must && blank(row[f.key])), true),
      extra && fold('extra', '页面文字', '', extra.s.groups.map(g => part(k, extra, g, extra.s.groups.length > 1))),
      ...lists.map(x => fold(`${x.other.name} ${x.f.key}`, x.f.name, count(x) ? `${count(x)} 条` : '暂无', rows(k, x.other, x.f, { only: x.only }))),
      text && (text.s.there || !extra) && fold('text', '正文', text.s.saved ? text.s.live ? '已修改' : '草稿' : text.s.there ? '' : '未编写', [
        fresh && !text.s.there ? k.none(`请先发布${name}，再编写正文`) : h('div', { class: 'acts' }, text.s.there ? k.button(text.s.saved ? '继续编辑' : '打开', () => visit(k, page)) : k.act('编写正文', async () => { await editor.createPage({ type: '', title: name, name: page.slice(5) }) })),
        text.s.saved && h('label', [h('input', { type: 'checkbox', checked: text.s.on, onChange: e => { text.s.on = e.target.checked } }), '与以上更改一起发布'])]),
      !k.s.form && h('div', { class: 'acts bar' }, [...ready(k, name, all), !all.dirty().length && live(k)]),
      !k.s.form && k.sure('drop', `删除${name}`, `相关按钮和问答将一并删除，发布后生效`, '删除', async () => drop())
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
    return [h('p', { class: 'crumb' }, [link('资料', ''), ' › ', mine && [link(root, form), ' › '], h('span', { 'aria-current': 'page' }, here)]), h('div', { key: at }, inside)]
  }

  /* 图片 */
  const swap = (k, x) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const wait = await images.replace(x, await redraw(file, x.path.split('.').pop().toLowerCase().replace('jpg', 'jpeg'))); k.say(wait ? '图片替换已加入发布队列' : '图片已替换') })
  }
  const jump = u => async () => { if (u.id.startsWith('data:')) await store.show(u.id.slice(5)); else await store.open(u.id) }
  const users = (k, x) => {
    const all = x.used.filter((u, i) => x.used.findIndex(v => v.id === u.id) === i), some = all.slice(0, 3), link = u => /\//.test(u.id) ? u.title : k.act(u.title, jump(u), { class: 'link' }) // 编号是文件位置的，后台里没有地方改
    return x.waiting ? '正在发布' : some.length ? h('small', [some.flatMap((u, i) => [i > 0 && '、', link(u)]), all.length > 3 && ` 等 ${all.length} 处`, '在用']) : images.s.unread.length ? '使用情况未知' : '未使用'
  }
  const gallery = k => {
    if (!images.s.items) return null
    const { items, total, unread } = images.s, idle = images.unused(), all = k.s.only && idle.length ? idle : items, rows = all.slice(0, k.s.shown)
    const remove = some => async () => { const wait = await images.remove(some); k.say(wait ? '图片删除已加入发布队列' : '图片已删除') }
    if (!items.length) return k.none('暂无图片')
    return [
      h('p', `${items.length} 张，共 ${size(total)}`),
      unread.length > 0 && h('p', { class: 'bad' }, `${unread.slice(0, 3).map(u => `“${u.title}”`).join('、')}${unread.length > 3 ? ` 等 ${unread.length} 份` : ''}读取失败，无法确认图片是否被使用，暂不能删除`),
      idle.length > 0 && h('div', { class: 'acts' }, [h('label', [h('input', { type: 'checkbox', checked: k.s.only, onChange: e => { k.s.only = e.target.checked } }), `仅显示未使用的 ${idle.length} 张`]),
        k.sure('idle', `删除未使用的 ${Math.min(idle.length, 100)} 张`, `可释放 ${size(idle.slice(0, 100).reduce((n, x) => n + x.size, 0))}，删除后网站上将无法显示这些图片`, '删除', remove(idle.slice(0, 100)))]),
      h('ul', rows.map(x => {
        const name = x.path.split('/').pop(), src = !x.waiting && picture?.(x)
        return h('li', { key: x.path }, [src && h('img', { key: `${src} ${x.version}`, src, alt: name, loading: 'lazy', onError: e => { e.target.style.visibility = 'hidden' } }),
          h('div', { class: 'what' }, [h('b', name), h('small', size(x.size)), [users(k, x)].map(u => typeof u === 'string' ? h('small', u) : u)]),
          !x.waiting && h('div', { class: 'acts' }, [['png', 'webp', 'jpeg', 'gif'].includes(x.kind) && h('label', { class: 'file' }, ['更换图片', h('input', { type: 'file', accept: 'image/*', 'aria-label': `更换图片 ${name}`, disabled: k.s.busy, onChange: swap(k, x) })]),
            !x.used.length && !unread.length && k.sure(x.path, '删除', '删除后网站上将无法显示此图片', '删除', remove([x]), { 'aria-label': `删除 ${name}` })])])
      })),
      rows.length < all.length && h('p', k.button('加载更多', () => { k.s.shown += 30 }))
    ]
  }
  const VIEW = { desk: shelf, posts: list, pages: papers, data: facts, images: gallery }
  return page('writing', !tabs ? '写作' : tabs.includes('posts') ? '文章' : ['desk', 'data', 'forms'].some(t => tabs.includes(t)) ? '资料' : '写作', {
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

export default (host, options) => writingPlugin({ blocks: [{ id: 'all', path: '/writing', title: '写作', component: createPage(host, { path: '/writing', ...options }), perm: 'writing:edit', fits: ['page'] }] })
