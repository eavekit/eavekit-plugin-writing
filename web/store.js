// 写作页用的一整套：文章、资料、图片、表单、编辑器，和正看着哪一栏。站点拿它接快捷键、地址栏里的链接和“还没存”的提醒
import { createData, FILES } from './data.js'
import { createEditor } from './editor.js'
import { createForms } from './forms.js'
import { createImages } from './images.js'
import { createPosts } from './posts.js'

const TOP = ['posts', 'pages', 'images', 'data']
const two = n => String(n).padStart(2, '0'), clock = () => { const d = new Date(); return `${two(d.getHours())}:${two(d.getMinutes())}` }

/** failed(错误) 草稿没存上，clash() 别的窗口先存过，不给就由页面自己说。reactive 是 Vue 的 */
export const createStore = (host, { failed, clash, reactive = x => x } = {}) => {
  const tell = { failed, clash }, use = { reactive }, open = [] // open 是现在开着的写作页
  const s = reactive({ tabs: [] }) // 看过哪几栏，最近的在前。每一页显示自己有的里面最近的
  const pages = []
  const posts = createPosts(host, use), data = createData(host, use), images = createImages(host, use), forms = createForms(host, use)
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

  const LOAD = { posts: () => posts.load(), pages: () => posts.loadPages(), data: () => data.load(), images: () => images.load() }
  const load = tab => (LOAD[tab] ?? forms.open(tab.slice(5)).load)()
  /** 要去的那一页没开着，又知道它的地址，就过去 */
  const go = tab => { if (!open.some(p => p.has(tab))) { const to = pages.find(p => p.path && p.has(tab)); if (to) host.go?.(to.path) } }
  const put = tab => { s.tabs = [tab, ...s.tabs.filter(t => t !== tab)]; go(tab) }

  // 切走这个窗口时先存一份
  globalThis.document?.addEventListener?.('visibilitychange', () => { if (document.hidden) editor.keep().catch(() => {}) })

  return {
    s, posts, data, images, forms, editor, load, pages, opened: open,
    /** 没人管的提醒交给页面 */
    hear(page) { tell.failed = failed ?? page.failed; tell.clash = clash ?? page.clash },
    async open(id) { await editor.open(id); go('posts') },
    async write() { await editor.create(); go('posts') },
    /** 看哪一栏：posts、pages、images，或者一份资料、一份表单的名字，links、form:sponsor 这样 */
    async show(which) {
      let tab = which
      if (!TOP.includes(which)) {
        const name = which.replace(/^form:/, '')
        await forms.load()
        if (forms.s.items.some(x => x.name === name)) tab = `form:${name}`
        else if (name in FILES) { data.s.tab = name; tab = 'data' } else throw new Error('网站里没有这份内容')
      }
      if (!forms.s.items.find(x => `form:${x.name}` === tab)?.unread) await load(tab)
      if (editor.s.post && pages.some(p => p.has('posts') && p.has(tab))) { await editor.keep(); editor.s.post = null }
      put(tab)
    },
    unsaved: () => Boolean(editor.s.post?.dirty || editor.s.post?.busy || data.dirty().length || Object.values(made).some(f => f.dirty().length))
  }
}

/** 操作记录里写作的动作怎么说：{ 动作: 记录 => 一句话 } */
export const createSays = ({ posts, forms }) => ({
  'post.new': () => '新建了一篇草稿', 'post.discard': () => '放弃了一份草稿', 'page.new': l => `新建了一页：${l.target.replace('page:', '')}`,
  'post.publish': l => `发布${l.target.startsWith('page:') ? '单页' : '文章'}：${posts.s.pages?.find(p => p.id === l.target)?.title || posts.title(l.target) || l.target}`,
  'image.remove': l => `删了 ${l.detail?.text ?? '几'} 张没用到的图片`, 'image.replace': () => '换了一张图片',
  'words.save': () => '发布网站文字', 'form.save': l => `发布${forms.s.items.find(x => x.name === l.target)?.title || l.target || '网站内容'}`,
  'data.save': l => `发布资料：${FILES[l.target] || l.target}`
})
