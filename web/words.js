// 网站文字：公告、控制台里的话这些。有哪些字段由网站说，改动先留在这里，点发布才写
const flat = v => JSON.stringify(Array.isArray(v) ? v.filter(x => x.trim()) : v || v === false ? v : []).replace(/^""$/, '[]')

export const createWords = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ groups: [], values: {}, old: {}, odd: [], base: '' })
  const dirty = () => Object.keys(s.values).filter(k => flat(s.values[k]) !== flat(s.old[k]))
  const read = async () => {
    try {
      const { groups, values, odd, base } = await api.get('/admin/words')
      Object.assign(s, { groups, values, old: { ...values }, odd, base })
    } catch (e) {
      if (e.status !== 404) throw e
      Object.assign(s, { groups: [], values: {}, old: {}, odd: [], base: '' }) // 网站没有说有哪些字段
    }
  }
  const send = check => {
    const values = Object.fromEntries(dirty().map(k => [k, s.values[k]]))
    return api.post(`/admin/words${check ? '?check=1' : ''}`, { base: s.base, values }).then(got => ({ got, values }))
  }
  return {
    s, dirty,
    async load() { if (!dirty().length) await read() },
    reread: read,
    changes: async () => [(await send(true)).got],
    async publish() {
      const { got: { base, queued }, values } = await send()
      Object.assign(s, { base, old: { ...s.old, ...values }, odd: s.odd.filter(k => !(k in values)) })
      return queued
    },
    /** 预览用：填了的，没填就是网站自己用的 */
    seen: item => flat(s.values[item.key]) === '[]' ? item.default ?? null : s.values[item.key]
  }
}
