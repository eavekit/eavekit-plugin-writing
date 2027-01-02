// 友链、项目、奖项、节点。改动先留在这里，发布时一起写
import { t } from './time.js'

/** 用到时才取文字，跟着站点的语言变 */
export const FILES = {
  get projects() { return t('files.projects') }, get links() { return t('files.links') },
  get awards() { return t('files.awards') }, get moments() { return t('files.moments') }
}
const copy = v => JSON.parse(JSON.stringify(v))

// files 是有哪几种资料：{ 文件名: 叫什么 }
export const createData = ({ api }, { reactive = x => x, files = FILES } = {}) => {
  const s = reactive({ tab: Object.keys(files)[0], files: {} })
  const dirty = () => Object.keys(files).filter(k => s.files[k] && JSON.stringify(s.files[k].items) !== s.files[k].old)
  const load = async () => {
    const mine = dirty()
    await Promise.all(Object.keys(files).filter(k => !mine.includes(k)).map(async k => {
      try {
        const got = await api.get(`/admin/data/${k}`)
        s.files[k] = { ...got, old: JSON.stringify(got.items) }
      } catch (e) {
        if (e.status !== 404) throw e
        delete s.files[k] // 网站里没有这一份，别的照常
      }
    }))
    if (!s.files[s.tab]) s.tab = Object.keys(files).find(k => s.files[k]) ?? s.tab
  }
  const send = (k, check) => api.post(`/admin/data/${k}${check ? '?check=1' : ''}`, { base: s.files[k].base, items: s.files[k].items })
  return {
    s, load, dirty,
    change(k, edit) { const before = copy(s.files[k].items); edit(s.files[k].items); return () => { s.files[k].items = before } },
    changes: () => Promise.all(dirty().map(k => send(k, true))),
    async publish() {
      let wait = false
      for (const k of dirty()) {
        const { base, queued } = await send(k)
        wait ||= queued
        Object.assign(s.files[k], { base, old: JSON.stringify(s.files[k].items) })
      }
      return wait
    },
    reread() { s.files = {}; return load() }
  }
}
