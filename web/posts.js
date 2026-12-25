// 文章列表：取、搜、丢草稿
export const createPosts = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ pages: null, all: null, found: null, words: '', tab: 'all' })
  let timer
  const load = async () => { s.all = (await api.get('/admin/posts')).items }
  const search = async () => {
    const q = s.words.trim(), got = q ? (await api.get('/admin/posts', { q })).items : null
    if (q === s.words.trim()) s.found = got
  }
  return {
    s, load,
    async loadPages() { s.pages = (await api.get('/admin/pages')).items }, // 单页，编号拿去给编辑器打开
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
