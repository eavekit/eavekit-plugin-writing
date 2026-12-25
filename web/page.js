// 现成的写作页，在后台安装时由插件管理加载：文章、资料、图片，和网站自己说有哪些字段的表单。站点也可以不用它，照 index.js 自己写。预览要用网站自己的排版，所以这里没有
import { h, reactive } from 'vue'
import { definePlugin } from 'eavekit-web'
import { asPicture, createData, createEditor, createForms, createImages, createPosts, FILES, insert, redraw, shrink, TOOLS, wrap, writingPlugin } from './index.js'
import { FIELDS, fill, nameOf, START } from './fields.js'
import { changes, page, size, stamp } from './parts.js'

const cut = (text, by) => text.split(by).map(x => x.trim()).filter(Boolean)
const local = t => stamp(t).replace(' ', 'T')

export const createPage = host => {
  let it // 这一页，load 时才有
  const posts = createPosts(host, { reactive }), data = createData(host, { reactive }), images = createImages(host, { reactive }), forms = createForms(host, { reactive })
  const editor = createEditor(host, { reactive, clock: () => stamp(Date.now()).slice(11), failed: e => { it.s.wrong = e.message }, clash: () => { it.s.clash = true } })
  const LOAD = { posts: () => posts.load(), pages: () => posts.loadPages(), data: () => data.load(), images: () => images.load() }
  const fetch = tab => (LOAD[tab] ?? forms.open(tab.slice(5)).load)()
  const load = async k => { it = k; await Promise.all([fetch(k.s.tab), forms.load().catch(() => {})]) } // 表单读不到，别的栏照常
  const area = () => document.querySelector('[data-plugin="writing"] .body')

  /* 列表 */
  const off = p => p.hidden && p.type && '停用'
  const state = p => p.unread ? '读不出来' : p.broken ? '草稿解不开' : !p.published ? '草稿' : p.edited ? '有改动' : p.locked ? '加密' : ''
  const mark = p => [p.sticky && '置顶', off(p), state(p)].filter(Boolean).join('，')
  const show = k => { const { meta } = editor.s.post; Object.assign(k.s, { clash: false, review: null, history: null, at: '', cats: meta.categories?.join(' / ') ?? '', tags: meta.tags?.join('，') ?? '' }) }
  const open = (k, id) => async () => { await editor.open(id); show(k) }
  const item = (k, p) => k.row(p.id, p.title || '没有标题', [[p.date?.slice(0, 10), p.categories?.join(' / ')].filter(Boolean).join('　'), mark(p), p.unread], p.unread ? [] : p.broken
    ? k.sure(p.id, '丢弃草稿', p.published ? '发布过的那版还在' : '丢弃以后找不回来', '丢弃', async () => { await posts.drop(p.id); await load(k) }) : k.act('打开', open(k, p.id)))
  const list = k => {
    const rows = posts.rows()
    return [
      h('div', { class: 'acts' }, k.main('写文章', async () => { await editor.create(); show(k) })),
      h('input', { type: 'search', maxlength: 100, placeholder: '搜标题和正文', 'aria-label': '搜标题和正文', value: posts.s.words, onInput: e => { posts.s.words = e.target.value; posts.seek(x => { k.s.wrong = x.message }) } }),
      k.tabs(posts.s.tab, [['all', '全部'], ['draft', '没发布的']], tab => { posts.s.tab = tab }),
      rows?.length ? h('ul', rows.map(p => item(k, p))) : k.none(posts.s.found ? '没找到' : posts.s.tab === 'draft' ? '都发布了' : '还没有文章')
    ]
  }

  /* 单页，和网站自己说有哪几种的特殊类型 */
  const born = k => e => {
    e.preventDefault()
    const { type, title, name } = k.s.fresh
    k.run(async () => { await editor.createPage({ type, title: title.trim(), name: name.trim() }); k.s.fresh = null; show(k) })
  }
  const newPage = k => {
    const { fresh } = k.s, type = posts.s.types.find(t => t.type === fresh.type), set = key => e => { fresh[key] = e.target.value }
    return h('form', { class: 'sheet', onSubmit: born(k) }, [
      h('h3', `新建${type.name}`), type.help && h('p', type.help),
      k.field('标题', { value: fresh.title, required: true, maxlength: 200, onInput: set('title') }),
      k.field('文件名，用在网址里，定了不能改', { value: fresh.name, required: true, maxlength: 60, pattern: '[a-z0-9]+(-[a-z0-9]+)*', title: '小写字母、数字和横线', autocapitalize: 'none', spellcheck: false, onInput: set('name') }),
      h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '新建'), k.button('取消', () => { k.s.fresh = null })])
    ])
  }
  const papers = k => {
    if (k.s.fresh) return newPage(k)
    const groups = posts.groups()
    return [
      posts.s.typesUnread && h('p', { class: 'bad' }, posts.s.typesUnread),
      ...groups.map(g => (g.type || g.pages.length > 0) && h('section', { key: g.type, class: 'group', 'aria-label': g.name || '单页' }, [
        g.type && h('div', { class: 'acts' }, [h('h3', g.name), k.button(`新建${g.name}`, () => { k.s.fresh = { type: g.type, title: '', name: '' } })]),
        g.pages.length ? h('ul', g.pages.map(p => item(k, { published: true, ...p }))) : k.none('还没有')])),
      !groups.some(g => g.type || g.pages.length) && k.none('没有单页，看看设置里“单页在哪”对不对')
    ]
  }

  /* 编辑 */
  const close = async () => { await editor.keep(); editor.s.post = null; await load(it) }
  const publish = (k, got, at) => async () => {
    const { title } = editor.s.post.meta, queued = await editor.publish(got, at)
    show(k)
    const name = title || '这一页'
    k.say(at ? `${name} 定在 ${stamp(at)} 发` : queued ? `${name} 排队发布了` : `${name} 发布了`)
  }
  const review = k => async () => {
    const { meta, body } = editor.s.post
    const named = meta.title.trim() || editor.s.post.live?.meta.title === '' // 单页原来就没标题的不逼着写
    if (!named || !body.trim()) throw new Error(named ? '还没写正文' : '还没写标题')
    const got = await editor.changes()
    if (got) k.s.review = got; else k.say('没有改动')
  }
  const picture = k => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => {
      const blob = await shrink(file).catch(() => { throw new Error('这张图打不开，换成 JPG 或 PNG 试试') }), src = await editor.addImage(blob)
      if (src && area()) insert(area(), `\n![${file.name.replace(/\.[^.]+$/, '').replace(/[[\]]/g, '')}](${src})\n`)
      k.say(`图片从 ${size(file.size)} 压到 ${size(blob.size)}，拍摄位置去掉了`)
    })
  }
  // 页面里的图和正文的图一样，先挂在草稿上
  const drawn = {}, paper = { src: v => drawn[v] ?? '', take: async file => {
    const blob = await shrink(file).catch(() => { throw new Error('这张图打不开，换成 JPG 或 PNG 试试') }), src = await editor.addImage(blob)
    if (src) drawn[src] = URL.createObjectURL(blob)
    return src
  } }
  const desk = k => {
    const { post } = editor.s, { meta } = post, { s } = k, typed = set => e => { set(e.target.value); s.review = null; editor.touch() }
    const text = (name, value, set, more) => k.field(name, { value, onInput: typed(set), ...more }), fresh = !post.live
    return h('div', { key: editor.s.turn }, [
      h('div', { class: 'acts' }, [k.act('返回', close), h('span', { class: 'none', role: 'status' }, post.note), k.main('发布', review(k)), k.act('以前的样子', async () => { s.history = await editor.history() })]),
      s.clash && h('div', { class: 'acts bad' }, ['别的窗口先存过这篇。', k.act('留这里的', async () => { await editor.insist(); s.clash = false }), k.act('用那边的', open(k, post.id))]),
      post.stale && h('p', { class: 'bad' }, '这篇在别处也改过了，发布前看清楚差别'),
      s.review && h('section', { class: 'sheet', 'aria-label': '发布前看一眼' }, [
        changes([s.review]), careful([s.review]), s.review.stale && h('p', { class: 'bad' }, '现在发布，红色的行会被去掉'),
        k.field('什么时候发，空着就是现在', { type: 'datetime-local', value: s.at, min: local(Date.now()), onInput: e => { s.at = e.target.value } }),
        h('div', { class: 'acts' }, [k.main(s.at ? '定时发布' : '发布', () => publish(k, s.review, s.at ? new Date(s.at).getTime() : undefined)()), k.button('再改改', () => { s.review = null })])
      ]),
      s.history && h('section', { class: 'sheet' }, [s.history.length ? h('ul', s.history.map(x => k.row(x.id, stamp(x.at), x.title, k.act('换回这份', async () => { await editor.restore(x.id); show(k); k.say('换回来了，刚才那份也留着') })))) : k.none('还没有以前的样子'), k.button('收起', () => { s.history = null })]),
      text('标题', meta.title, v => { meta.title = v }, { maxlength: 200 }),
      'sticky' in meta && h('label', [h('input', { type: 'checkbox', checked: meta.sticky, onChange: e => { meta.sticky = e.target.checked; s.review = null; editor.touch() } }), '置顶']),
      meta.type && h('label', [h('input', { type: 'checkbox', checked: !!meta.hidden, onChange: e => { meta.hidden = e.target.checked; s.review = null; editor.touch() } }), '停用，网站上先不放这一页']),
      !meta.date && text('简介', meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
      post.type?.fields.length > 0 && meta.fields && h('section', { class: 'sheet', 'aria-label': post.type.name }, [h('h3', post.type.name), post.type.help && h('p', post.type.help),
        ...post.type.fields.map(f => say(k, paper, f, meta.fields[f.key], v => { if (post !== editor.s.post) return; post.meta.fields[f.key] = v; s.review = null; editor.touch() }))]),
      meta.date && h('details', [h('summary', '日期、分类、标签、摘要'),
        meta.date && text('日期', `${meta.date.slice(0, 10)}T${(meta.date.slice(11) || '08:00').slice(0, 5)}`, v => { if (v) meta.date = `${v.replace('T', ' ')}:00` }, { type: 'datetime-local' }),
        meta.categories && text('分类，用 / 隔开', s.cats, v => { s.cats = v; meta.categories = cut(v, '/') }),
        meta.tags && text('标签，用逗号隔开', s.tags, v => { s.tags = v; meta.tags = cut(v, /[,，、]/) }),
        text('摘要', meta.description ?? '', v => { meta.description = v }, { maxlength: 500 }),
        meta.tags && h('label', [h('input', { type: 'checkbox', checked: !!meta.hidden, onChange: e => { meta.hidden = e.target.checked; editor.touch() } }), '网站上先不显示'])]),
      h('div', { class: 'acts tools', role: 'toolbar', 'aria-label': '排版' }, [...TOOLS.map(([kind, name]) => h('button', { type: 'button', onClick: () => wrap(area(), kind) }, name)), h('label', { class: 'file' }, ['图片', h('input', { type: 'file', accept: 'image/*', disabled: s.busy, onChange: picture(k) })])]),
      h('textarea', { class: 'body', 'aria-label': '正文', spellcheck: false, placeholder: '写点什么', value: post.body, onInput: typed(v => { post.body = v }) }),
      post.saved && k.sure('discard', fresh ? '删除草稿' : '放弃改动', fresh ? '删掉后找不回来' : '会回到已发布的样子', fresh ? '删除' : '放弃', async () => { await editor.discard(); if (editor.s.post) show(k); else await load(k); k.say(fresh ? '草稿删掉了' : '改动放弃了') })
    ])
  }

  const careful = parts => {
    const found = [...new Set(parts.flatMap(p => p.private ?? []))]
    return found.length > 0 && h('p', { class: 'bad', role: 'alert' }, `新加的内容里好像有${found.join('和')}，发布以后别人看得到。确定要公开再发`)
  }
  const swaps = parts => parts.flatMap(p => p.images ?? []).map(x => h('section', { class: 'swap', 'aria-label': `换${x.name}` }, [h('p', x.name), h('div', [
    h('figure', [h('figcaption', '现在的'), x.old ? h('img', { src: x.old, alt: `现在的${x.name}` }) : h('p', { class: x.had ? 'bad' : 'none' }, x.had ? '读不到，对照网站上的看' : '还没有')]),
    h('figure', [h('figcaption', '换成'), h('img', { src: x.new, alt: `要换成的${x.name}` })])])]))

  /* 资料和表单发布前都先看一眼 */
  const check = (k, name, box, done = '') => h('section', { class: 'sheet' }, [swaps(k.s.parts), changes(k.s.parts), careful(k.s.parts), k.s.parts.some(p => p.careful?.length) && h('p', `换${k.s.parts.flatMap(p => p.careful ?? []).join('、')}，发布时要再验证一次身份`), h('div', { class: 'acts' }, [
    k.main('发布', async () => { const wait = await box.publish(); k.s.parts = null; k.s.sent = true; k.say(`${name}${wait ? '排队' : ''}发布了${done}`) }), k.button('再改改', () => { k.s.parts = null })])])
  const ready = (k, name, box) => [box.dirty().length > 0 && k.main(`发布${name}的改动`, async () => {
    try { k.s.parts = await box.changes() } catch (e) { if (e.status === 409) k.s.reread = true; throw e }
  }), k.s.reread && k.sure('reread', '读新的', '这里没发布的改动会丢掉', '读新的', async () => { await box.reread(); k.s.reread = false })]

  /* 资料 */
  const put = k => e => {
    e.preventDefault()
    const { kind, index, now } = k.s.form, next = fill(kind, index < 0 ? {} : data.s.files[kind].items[index], now)
    if (next.id && data.s.files[kind].items.some((x, i) => i !== index && x.id === next.id)) { k.s.wrong = '这个短名用过了'; return }
    k.s.wrong = ''
    const undo = data.change(kind, items => { if (index < 0) items.push(next); else items[index] = next })
    k.s.form = null
    k.say(`${index < 0 ? '加了' : '改了'}${nameOf(next)}，还没发布`, undo)
  }
  const form = k => {
    const { kind, index, now } = k.s.form
    return h('form', { class: 'sheet', onSubmit: put(k) }, [
      h('h3', `${index < 0 ? '加一条' : '改'}${FILES[kind]}`),
      ...FIELDS[kind].map(([key, name, { pick, ...more } = {}]) => pick
        ? k.field(name, { value: now[key] ?? '', onChange: e => { now[key] = e.target.value } }, 'select', [...new Set(['', ...pick.map(p => p[0]), now[key] ?? ''])].map(v => h('option', { value: v }, pick.find(p => p[0] === v)?.[1] ?? (v || '不写'))))
        : k.field(name, { maxlength: 200, ...more, value: now[key] ?? '', onInput: e => { now[key] = e.target.value } })),
      h('div', { class: 'acts' }, [h('button', { class: 'main' }, '好'), k.button('取消', () => { k.s.form = null }),
        index >= 0 && k.button('删掉这条', () => { const was = nameOf(data.s.files[kind].items[index]), undo = data.change(kind, items => items.splice(index, 1)); k.s.form = null; k.say(`删了${was}，还没发布`, undo) })])
    ])
  }
  const mine = () => Object.entries(FILES).filter(([key]) => data.s.files[key] && !forms.s.items.some(x => x.name === key)) // 网站自己放了表单的，用那一栏改
  const facts = k => {
    const { s } = data, edit = i => { k.s.form = { kind: s.tab, index: i, now: { ...i < 0 ? START[s.tab] : s.files[s.tab].items[i] } } }
    const own = mine()
    if (own.length && !own.some(([key]) => key === s.tab)) s.tab = own[0][0]
    if (k.s.form) return form(k)
    if (k.s.parts) return check(k, '资料', data)
    return [
      k.tabs(s.tab, own, tab => { s.tab = tab }),
      own.length ? [
        h('div', { class: 'acts' }, [k.button('加一条', () => edit(-1)), ...ready(k, '资料', data)]),
        h('ul', s.files[s.tab].items.map((x, i) => k.row(i, nameOf(x), [x.date ?? x.since, x.tagline ?? x.text ?? x.prize].filter(Boolean).map(String), k.button('改', () => edit(i)))))
      ] : k.none(forms.s.items.length ? '网站的资料都有自己的一栏了' : '网站里没有这几份资料')
    ]
  }

  /* 网站自己说有哪些字段的表单：网站文字、赞助这些 */
  const pick = (k, set, take = asPicture) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const got = await take(file); if (got) set(got) })
  }
  const say = (k, box, item, now, set, odd) => {
    const { kind } = item, type = e => set(e.target.value), name = item.must ? `${item.name}，要填` : item.name
    const notes = [item.help, odd && h('b', { class: 'bad' }, '网站里现在写的不合要求，在这里填一个换掉它')].filter(Boolean).map(t => h('small', t))
    if (kind === 'switch') return h('label', [h('input', { type: 'checkbox', checked: now ?? item.default === true, onChange: e => set(e.target.checked) }), name, notes])
    if (kind === 'image') return h('div', { class: 'pic' }, [h('small', name), now && (box.src(now) ? h('img', { src: box.src(now), alt: item.name }) : h('p', { class: 'none' }, '有图，这里读不到')),
      h('div', { class: 'acts' }, [h('label', { class: 'file' }, [now ? '换一张' : '选一张', h('input', { type: 'file', accept: 'image/*', 'aria-label': item.name, disabled: k.s.busy, onChange: pick(k, set, box.take) })]), now && k.button('去掉', () => set(null))]), notes])
    const hint = item.default == null ? '' : [item.default].flat().join('\n'), more = { value: now ?? '', placeholder: hint, onInput: type }
    return h('label', [h('span', kind === 'lines' ? `${name}，一行一句` : name),
      kind === 'long' ? h('textarea', { ...more, rows: 4, spellcheck: false })
        : kind === 'lines' ? h('textarea', { ...more, rows: 4, value: now?.join('\n') ?? '', onInput: e => set(e.target.value.split('\n')) })
          : kind === 'pick' ? h('select', { value: now ?? '', onChange: type }, ['', ...item.choices].map(v => h('option', { value: v }, v || (hint ? `不写，就是${hint}` : '不写'))))
            : h('input', { ...more, ...kind === 'date' ? { type: 'date' } : { type: 'text' }, ...kind === 'number' ? { inputmode: 'numeric' } : {}, ...kind === 'when' && !hint ? { placeholder: '2026、2026-12 或 2026-12-25' } : {}, ...kind === 'color' && !hint ? { placeholder: '#6f86ea' } : {} }), notes])
  }
  const called = (item, row) => item.fields.filter(f => f.kind === 'line').map(f => row[f.key]).find(Boolean) || '没写名字'
  const also = (item, row) => { const [, ...rest] = item.fields.filter(f => ['line', 'when', 'date', 'pick', 'number'].includes(f.kind) && row[f.key]).sort((a, b) => (b.kind === 'line') - (a.kind === 'line')); return rest.slice(0, 3).map(f => String(row[f.key])).join('　') }
  const rows = (k, box, item) => {
    const list = box.s.values[item.key], { form } = k.s, edit = (index, now) => { k.s.form = { key: item.key, index, now } }
    const change = (said, f) => () => { k.s.sent = false; k.say(said, box.change(item.key, f)) }
    if (box.s.odd.includes(item.key)) return h('p', { class: 'bad' }, `${item.name}在仓库里写的格式不对，先去那边改好`)
    if (form?.key === item.key) {
      const { index, now } = form, name = called(item, now)
      return h('form', { class: 'sheet', onSubmit: e => { e.preventDefault(); k.s.form = null; change(`${index < 0 ? '加了' : '改了'}${name}，还没发布`, l => { if (index < 0) l.push(now); else l[index] = now })() } }, [
        h('h3', index < 0 ? '加一条' : '改这一条'), ...item.fields.map(f => say(k, box, f, now[f.key], v => { now[f.key] = v }, box.s.odd.includes(`${item.key}.${now.at}.${f.key}`) && now[f.key] === undefined)),
        h('div', { class: 'acts' }, [h('button', { class: 'main', disabled: k.s.busy }, '好'), k.button('取消', () => { k.s.form = null }), index >= 0 && k.button('删掉这条', () => { k.s.form = null; change(`删了${name}，还没发布`, l => l.splice(index, 1))() })])])
    }
    const move = (i, to) => change(`${called(item, list[i])}挪到第 ${to + 1} 个，还没发布`, l => l.splice(to, 0, ...l.splice(i, 1))), off = !!form
    const told = [box.s.groups.every(g => g.group !== item.name) && item.name, item.help].filter(Boolean).join('，') // 标题已经是这个名字的，不再说一遍
    return [told && h('small', told),
      list?.length ? h('ul', list.map((x, i) => h('li', { key: `${x.at ?? 'new'}-${i}` }, [
        ...item.fields.filter(f => f.kind === 'image' && box.src(x[f.key])).map(f => h('img', { src: box.src(x[f.key]), alt: `${called(item, x)}的${f.name}` })),
        h('div', { class: 'what' }, [h('b', called(item, x)), h('small', also(item, x)), ...item.fields.filter(f => f.kind === 'switch' && !(x[f.key] ?? f.default === true)).map(f => h('small', `没开“${f.name}”`))]),
        h('div', { class: 'acts' }, [k.button('↑', move(i, i - 1), { disabled: off || !i, 'aria-label': `${called(item, x)}往前挪` }), k.button('↓', move(i, i + 1), { disabled: off || i === list.length - 1, 'aria-label': `${called(item, x)}往后挪` }), k.button('改', () => edit(i, { ...x }), { disabled: off })])]))) : k.none('还没有'),
      h('div', { class: 'acts' }, k.button('加一条', () => edit(-1, {}), { disabled: off || (list?.length ?? 0) >= item.most }))]
  }
  const LOOK = {
    note: (box, fields) => {
      const get = (...kinds) => fields.filter(f => kinds.includes(f.kind)).map(box.seen).flat().filter(x => typeof x === 'string' && x.trim()), [url] = get('url'), line = get('line'), text = [...get('long', 'lines'), ...fields.some(f => f.kind === 'url') ? [] : line] // 有地址的，那一行是链接上的字
      if (!text.length) return h('p', { class: 'none' }, '还没写内容，网站上不显示')
      return [fields.some(f => f.kind === 'switch' && box.seen(f) !== true) && h('small', '开关关着，网站上先不显示'), h('div', { class: 'note' }, [text.join('\n'), url && [' ', h('u', { title: url }, line[0] ?? '看看')]])]
    },
    console: (box, fields) => h('pre', { class: 'term', tabindex: 0 }, fields.filter(f => ['line', 'long', 'lines'].includes(f.kind)).map(box.seen).flat().filter(Boolean).join('\n') || ' ')
  }
  const sheet = (k, { name, title, unread }) => {
    const box = forms.open(name)
    if (unread) return h('p', { class: 'bad' }, unread)
    if (k.s.parts) return check(k, title, box, '，下次上线后生效')
    return [
      h('p', '在这里改，发布以后，网站下次上线才看得到。'),
      ...box.s.groups.map(g => h('section', { key: g.group, class: 'sheet', 'aria-label': g.group }, [h('h3', g.group),
        ...g.fields.map(f => f.kind === 'list' ? rows(k, box, f) : say(k, box, f, box.s.values[f.key], v => { box.s.values[f.key] = v; k.s.sent = false }, box.s.odd.includes(f.key))),
        LOOK[g.look] && [h('small', '预览'), LOOK[g.look](box, g.fields)]])),
      !k.s.form && h('div', { class: 'acts' }, [...ready(k, title, box), k.s.sent && !box.dirty().length && host.go && host.has?.('deploy') && k.button('去上线', () => host.go('deploy'))])
    ]
  }

  /* 图片 */
  const swap = (k, x) => e => {
    const file = e.target.files[0]
    e.target.value = ''
    if (file) k.run(async () => { const wait = await images.replace(x, await redraw(file, x.path.split('.').pop().toLowerCase().replace('jpg', 'jpeg'))); k.say(wait ? '换图排队发布了' : '图换好了') })
  }
  const gallery = k => {
    const { items, total, unread } = images.s, idle = images.unused()
    return [
      h('p', `${items.length} 张，一共 ${size(total)}`),
      unread.length > 0 && h('p', { class: 'bad' }, `有 ${unread.length} 份内容没读到，说不准哪张没人用，先不能删`),
      idle.length > 0 && k.sure('idle', `删掉没人用的 ${Math.min(idle.length, 100)} 张`, '网站上就没有这些图了', '删掉', async () => { const wait = await images.remove(idle.slice(0, 100)); k.say(wait ? '删图排队发布了' : '删掉了') }),
      h('ul', items.map(x => k.row(x.path, x.path.split('/').pop(), [size(x.size), x.used.length ? `${x.used.length} 处在用` : '没人用'], h('label', { class: 'file' }, ['换一张', h('input', { type: 'file', accept: 'image/*', disabled: k.s.busy, onChange: swap(k, x) })]))))
    ]
  }
  const VIEW = { posts: list, pages: papers, data: facts, images: gallery }
  return page('writing', '写作', {
    state: { tab: 'posts', clash: false, review: null, history: null, at: '', cats: '', tags: '', form: null, fresh: null, parts: null, reread: false, sent: false }, load, leave: () => { editor.keep().catch(() => {}) },
    view: k => editor.s.post ? desk(k) : [
      k.tabs(k.s.tab, [['posts', '文章'], ['pages', '单页'], ['data', '资料'], ...forms.s.items.map(x => [`form:${x.name}`, x.title]), ['images', '图片']], tab => k.run(async () => { await fetch(tab); Object.assign(k.s, { tab, form: null, fresh: null, parts: null, reread: false, sent: false }) })),
      VIEW[k.s.tab]?.(k) ?? sheet(k, forms.s.items.find(x => `form:${x.name}` === k.s.tab) ?? { name: k.s.tab.slice(5), title: '', unread: '网站里没有这份表单了' })
    ]
  })
}

export default host => definePlugin(writingPlugin({ menus: [{ path: '/writing', title: '写作', component: createPage(host) }] }))
