// 编辑器的逻辑：停手 0.6 秒存一次，没连上每 5 秒再试，别的窗口先存过就问留哪份
import { t } from './time.js'

const copy = v => JSON.parse(JSON.stringify(v))

// clock() 给出现在的时间文字，failed(错误) 没存上时调，clash() 别的窗口先存过时调
export const createEditor = ({ api }, { reactive = x => x, clock, failed, clash }) => {
  const s = reactive({ post: null, turn: 0 }) // turn 每打开一次加一，页面据此整个重画
  const url = (post, what) => `/admin/posts/${encodeURIComponent(post.id)}${what ? '/' + what : ''}`
  const read = id => api.get(`/admin/posts/${encodeURIComponent(id)}`)
  let timer
  const show = got => {
    s.post = { ...got, ...copy(got.draft || got.live), saved: Boolean(got.draft), dirty: false, busy: null, note: got.draft ? (got.live ? t('note.edited') : t('note.draft')) : t('note.live') }
    s.turn++
    return s.post
  }
  const later = (ms = 600) => { clearTimeout(timer); timer = setTimeout(() => keep().catch(() => {}), ms) }

  const keep = async () => {
    clearTimeout(timer)
    if (s.post?.busy) await s.post.busy.catch(() => {})
    const post = s.post
    if (!post?.dirty) return
    post.dirty = false; post.note = t('note.saving')
    post.busy = api.post(url(post, 'draft'), { base: post.base, rev: post.rev, meta: post.meta, body: post.body })
    try {
      post.rev = (await post.busy).rev; post.busy = null; post.saved = true
      if (!post.dirty) post.note = t('note.saved.at', { at: clock() })
    } catch (e) {
      post.dirty = true; post.busy = null
      if (post === s.post) {
        if (e.status === 409) { post.note = t('note.clash'); clash() } else { post.note = t('note.failed'); if (e.status) failed(e); else later(5000) }
      }
      throw e
    }
  }
  return {
    s, keep,
    touch() { s.post.dirty = true; s.post.note = t('note.unsaved'); later() },
    open: async id => show(await read(id)),
    async create() { show(await api.post('/admin/posts', { title: t('untitled') })).meta.title = '' },
    /** 新建一页特殊类型的：{ type, title, name }，name 是文件名 */
    createPage: async what => show(await api.post('/admin/pages', what)),
    async insist() { s.post.rev = (await read(s.post.id)).rev; await keep(); s.post.note = t('note.saved') },
    async discard() {
      const post = s.post
      clearTimeout(timer); post.dirty = false; await post.busy?.catch(() => {})
      await api.post(url(post, 'discard'))
      if (post.live) show(await read(post.id)); else s.post = null
    },
    async addImage(blob) {
      const post = s.post
      if (!post.saved) post.dirty = true // 新图片要挂在草稿上，还没有就先存一份
      await keep()
      const { name, url: at } = await api.post(url(post, 'images'), blob)
      if (post !== s.post) return null
      post.images.push(name)
      return at
    },
    async changes() { await keep(); return s.post.saved ? api.get(url(s.post, 'changes')) : null },
    // 以前的样子，新的在前；挑一份换回来，换之前的也会留着
    history: async () => (await api.get(url(s.post, 'history'))).items,
    async restore(id) {
      const post = s.post
      await keep()
      const { meta, body } = await api.get(url(post, `history/${id}`))
      if (post !== s.post) return
      Object.assign(post, { meta, body, dirty: true }); s.turn++
      await keep()
    },
    // got 是刚给人看过的那份改动：只发布看过的这一版。at 是定好什么时候发，毫秒，不给就是马上
    async publish(got, at) {
      const post = s.post
      let { rev } = got
      if (got.stale) {
        const { now } = await read(post.id)
        post.base = now
        rev = post.rev = (await api.post(url(post, 'draft'), { base: now, rev, meta: post.meta, body: post.body })).rev
      }
      const { queued } = await api.post(url(post, 'publish'), at ? { rev, at } : { rev })
      show(await read(post.id))
      if (queued) s.post.note = at ? t('note.timed') : t('note.queued')
      return queued
    }
  }
}
