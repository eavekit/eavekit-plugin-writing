// 文章列表：取、搜、丢草稿
import { t } from './time.js'

export const createPosts = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ pages: null, types: [], typesUnread: '', all: null, found: null, words: '', tab: 'all' })
  let timer
  const load = async () => { s.all = (await api.get('/admin/posts')).items }
  const search = async () => {
    const q = s.words.trim(), got = q ? (await api.get('/admin/posts', { q })).items : null
    if (q === s.words.trim()) s.found = got
  }
  return {
    s, load,
    /** 单页，编号拿去给编辑器打开。types 是网站有哪几种特殊类型，typesUnread 是没读出来的原因 */
    async loadPages() { const { items, types = [], unread = '' } = await api.get('/admin/pages'); Object.assign(s, { pages: items, types, typesUnread: unread }) },
    /** 分好组的单页：普通的一组，再每种类型一组。普通的平时没有名字，有哪种类型也叫“单页”时才写上，好分清 */
    groups: () => [{ type: '', name: s.types.some(x => x.name === t('pages')) ? t('pages.other') : '' }, ...s.types].map(x => ({ ...x, pages: (s.pages ?? []).filter(p => (p.type ?? '') === x.type) })),
    once: () => s.all || load(),
    async drop(id) { await api.post(`/admin/posts/${encodeURIComponent(id)}/discard`, {}); await load() },
    forget() { s.all = null },
    title: id => s.all?.find(p => p.id === id)?.title,
    rows: () => (s.found || s.all)?.filter(p => s.tab !== 'draft' || p.edited || !p.published),
    categories: () => [...new Set((s.all || []).flatMap(p => p.categories))],
    search,
    seek(failed) { clearTimeout(timer); timer = setTimeout(() => search().catch(failed), 250) }
  }
}
