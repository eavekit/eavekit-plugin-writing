// 写作页用的一整套：文章、资料、图片、表单、编辑器，和正看着哪一栏。站点拿它接快捷键、地址栏里的链接和“还没存”的提醒
import { createData, FILES } from './data.js'
import { createEditor } from './editor.js'
import { createForms } from './forms.js'
import { createImages } from './images.js'
import { createPosts } from './posts.js'
import { createBody, createDesk } from './shelf.js'
import { inZone, stamp, t } from './time.js'

const TOP = ['posts', 'pages', 'images', 'data', 'desk']
const clock = () => stamp(Date.now()).slice(11)

/** failed(错误) 草稿没存上，clash() 别的窗口先存过，不给就由页面自己说。reactive 是 Vue 的 */
export const createStore = (host, { failed, clash, reactive = x => x } = {}) => {
  inZone(host)
  const tell = { failed, clash }, use = { reactive }, open = [] // open 是现在开着的写作页
  const s = reactive({ tabs: [] }) // 看过哪几栏，最近的在前。每一页显示自己有的里面最近的
  const pages = []
  const posts = createPosts(host, use), data = createData(host, use), images = createImages(host, use), forms = createForms(host, use), desk = createDesk(host, use)
  const editor = createEditor(host, { ...use, clock, failed: e => tell.failed?.(e), clash: () => tell.clash?.() })

  const sent = async () => { try { await host.emit?.('site.published') } catch { /* 听的那边出错，不算没发布 */ } }
  /** 发布成功就说一声，网站上线那边好接着做 */
  const loud = (box, name, now = () => true) => {
    const act = box[name]
    box[name] = async (...got) => { const queued = await act(...got); if (now(...got)) await sent(); return queued }
  }
  loud(editor, 'publish', (_, at) => !at); loud(data, 'publish'); loud(images, 'remove'); loud(images, 'replace')
  const box = forms.open, made = {}
  forms.open = name => { if (!made[name]) loud(made[name] = box(name), 'publish'); return made[name] }

  /** 某一页的正文，和一起要发的放在一处 */
  const bodies = {}, body = id => { if (!bodies[id]) loud(bodies[id] = createBody(host, id, use), 'publish'); return bodies[id] }
  /** 资料的目录，或者打开着的那一样 */
  const loadDesk = async () => {
    await desk.load()
    const { form, mine } = desk.parts()
    if (desk.s.at.startsWith('type:')) return posts.loadPages()
    if (!form) return
    await forms.load()
    const has = name => forms.s.items.some(x => x.name === name && !x.unread)
    if (!has(form)) { if (form in FILES) { data.s.tab = form; await data.load() } return }
    const box = forms.open(form), each = (await box.load(), box.s.each)
    if (!each) return
    const put = text => text?.replace('{id}', mine) ?? ''
    await Promise.all([...Object.keys(each.lists), mine && put(each.form)].filter(has).map(name => forms.open(name).load()))
    const page = `page:${put(each.page)}`
    if (mine && each.page) await body(page).load(page in desk.s.inside)
  }

  const LOAD = { desk: loadDesk, posts: () => posts.load(), pages: () => posts.loadPages(), data: () => data.load(), images: () => images.load() }
  const load = tab => (LOAD[tab] ?? forms.open(tab.slice(5)).load)()
  /** 要去的那一页没开着，又知道它的地址，就过去 */
  const go = tab => { if (!open.some(p => p.has(tab))) { const to = pages.find(p => p.path && p.has(tab)); if (to) host.go?.(to.path) } }
  const tidy = () => pages.some(p => p.has('desk')) // 有目录的，资料、表单和单页都在那里改
  /** 编辑器开在哪一栏 */
  const home = id => id.startsWith('page:') && tidy() ? 'desk' : 'posts'
  const put = tab => { s.tabs = [tab, ...s.tabs.filter(x => x !== tab)]; go(tab) }

  // 切走这个窗口时先存一份
  globalThis.document?.addEventListener?.('visibilitychange', () => { if (document.hidden) editor.keep().catch(() => {}) })

  return {
    s, posts, data, images, forms, editor, desk, body, load, home, pages, opened: open,
    /** 没人管的提醒交给页面 */
    hear(page) { tell.failed = failed ?? page.failed; tell.clash = clash ?? page.clash },
    async open(id) { await editor.open(id); const tab = home(id); if (tab === 'desk') put(tab); else go(tab) },
    async write() { await editor.create(); go('posts') },
    /** 看哪一栏：posts、pages、images，或者一份资料、一份表单的名字，links、form:sponsor 这样 */
    async show(which) {
      let tab = which
      if (tidy() && !['posts', 'images'].includes(which)) {
        const name = TOP.includes(which) ? '' : which.replace(/^form:/, ''), { form } = desk.parts(name)
        await desk.load()
        if (form) await forms.load()
        if (form && !(form in desk.s.inside) && !desk.name(form) && !forms.s.items.some(x => x.name === form)) throw new Error(t('gone'))
        desk.s.at = desk.s.inside[name] ?? name
        tab = 'desk'
      } else if (!TOP.includes(which)) {
        const name = which.replace(/^form:/, '')
        await forms.load()
        if (forms.s.items.some(x => x.name === name)) tab = `form:${name}`
        else if (name in FILES) { data.s.tab = name; tab = 'data' } else throw new Error(t('gone'))
      }
      if (!forms.s.items.find(x => `form:${x.name}` === tab)?.unread) await load(tab)
      if (editor.s.post && pages.some(p => p.has(home(editor.s.post.id)) && p.has(tab))) { await editor.keep(); editor.s.post = null }
      put(tab)
    },
    unsaved: () => Boolean(editor.s.post?.dirty || editor.s.post?.busy || data.dirty().length || Object.values(made).some(f => f.dirty().length))
  }
}

/** 操作记录里写作的动作怎么说：{ 动作: 记录 => 一句话 } */
export const createSays = ({ posts, forms }) => ({
  'post.new': () => t('say.new'), 'post.discard': () => t('say.discard'), 'page.new': l => t('say.page', { name: l.target.replace('page:', '') }),
  'post.publish': l => t('say.publish', { what: l.target.startsWith('page:') ? 'page' : 'post', name: posts.s.pages?.find(p => p.id === l.target)?.title || posts.title(l.target) || l.target }),
  'image.remove': l => t('say.remove', { n: l.detail?.text ?? t('say.some') }), 'image.replace': () => t('say.replace'),
  'words.save': () => t('say.words'), 'form.save': l => t('say.form', { name: forms.s.items.find(x => x.name === l.target)?.title || l.target || t('say.site') }),
  'data.save': l => t('say.data', { name: FILES[l.target] || l.target })
})
