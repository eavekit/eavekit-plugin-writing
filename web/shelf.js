// 资料的目录：能改的都在哪、现在看着哪一样，和“一整个东西”（像一个项目）的几份内容怎么合在一起发

import { t } from './time.js'

/** s.at 是现在看着的：空的是目录，表单、表单/组名、type:类型，或者 projects#某一个 */
export const createDesk = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ groups: null, inside: {}, types: [], unread: '', words: '', found: null, at: '' })
  let timer
  const search = async () => {
    const q = s.words.trim(), got = q ? (await api.get('/admin/desk', { q })).found : null
    if (q === s.words.trim()) s.found = got
  }
  return {
    s, search,
    async load() { const { groups, inside, types, unread } = await api.get('/admin/desk'); Object.assign(s, { groups, inside, types, unread }); if (s.words.trim()) await search() },
    seek(failed) { clearTimeout(timer); timer = setTimeout(() => search().catch(failed), 250) },
    /** 目录里叫什么 */
    name: go => s.groups?.flatMap(g => g.items).find(x => x.go === go)?.name,
    /** 拆开：{ form, group, mine }，不是表单的 form 是空的 */
    parts(go = s.at) { const [, form = '', group = '', mine = ''] = go.match(/^([a-z][a-z0-9-]*)(?:\/([^]+)|#([^]+))?$/) ?? []; return { form, group, mine } }
  }
}

/** 几份一起看改动、一起发。只碰改过的 */
export const together = boxes => {
  const mine = () => boxes.filter(box => box.dirty().length)
  return {
    dirty: () => mine().flatMap(box => box.dirty()),
    changes: async () => (await Promise.all(mine().map(box => box.changes()))).flat(),
    async publish() { let wait = false; for (const box of mine()) wait = await box.publish() || wait; return wait },
    async reread() { for (const box of boxes) await box.reread() }
  }
}

/** 某一个的正文。草稿在编辑器里写，这里只看有没有、一起发。on 关掉就这次不发 */
export const createBody = ({ api }, id, { reactive = x => x } = {}) => {
  const s = reactive({ there: false, live: false, saved: false, on: true, rev: 0 }), url = `/admin/posts/${encodeURIComponent(id)}`
  const load = async (there = true) => { // 目录里没有的不用去问
    try {
      if (!there) throw Object.assign(new Error(t('none')), { status: 404 })
      const { live, draft, rev } = await api.get(url); Object.assign(s, { there: true, live: Boolean(live), saved: Boolean(draft), rev })
    } catch (e) {
      if (e.status !== 404) throw e
      Object.assign(s, { there: false, live: false, saved: false, rev: 0 })
    }
  }
  return {
    s, id, load, reread: () => load(),
    dirty: () => s.saved && s.on ? [id] : [],
    async changes() {
      const got = await api.get(`${url}/changes`)
      if (got.stale) throw new Error(t('text.stale'))
      s.rev = got.rev
      return [got]
    },
    async publish() { const { queued } = await api.post(`${url}/publish`, { rev: s.rev }); await load(); return queued }
  }
}
