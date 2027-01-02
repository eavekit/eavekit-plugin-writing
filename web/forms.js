// 后台的表单：网站文字、赞助这些。有哪些字段由网站说，改动先留在这里，点发布才写
import { t } from './time.js'

const none = v => v == null || v === '' || Array.isArray(v) && !v.some(x => typeof x !== 'string' || x.trim())
const plain = (k, v) => typeof v === 'number' && k !== 'at' ? String(v) : v // 数字和年份，填的时候是文字
// 空着的和没写的一样，写的先后也不算
const tidy = (k, v) => Array.isArray(v) ? v.filter(x => typeof x !== 'string' || x.trim()) : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).filter(([, x]) => !none(x)).sort(([a], [b]) => a < b ? -1 : 1)) : plain(k, v)
const flat = v => none(v) ? '' : JSON.stringify(v, tidy)
const copy = v => JSON.parse(JSON.stringify(v))

/** 一份表单。name 是网站仓库里 名字.form.yml 的名字 */
export const createForm = ({ api }, name, { reactive = x => x } = {}) => {
  const s = reactive({ each: null, groups: [], values: {}, old: {}, odd: [], pictures: {}, base: '' }), url = `/admin/forms/${name}`
  const dirty = () => Object.keys(s.values).filter(k => flat(s.values[k]) !== flat(s.old[k]))
  const read = async () => {
    try {
      const { each = null, groups, values, odd, base, pictures = {} } = await api.get(url)
      Object.assign(s, { each, groups, values, old: copy(values), odd, base, pictures })
    } catch (e) {
      if (e.status !== 404) throw e
      Object.assign(s, { each: null, groups: [], values: {}, old: {}, odd: [], base: '', pictures: {} }) // 网站没有说有哪些字段
    }
  }
  const send = check => api.post(`${url}${check ? '?check=1' : ''}`, { base: s.base, values: Object.fromEntries(dirty().map(k => [k, s.values[k]])) })
  return {
    s, name, dirty,
    async load() { if (!dirty().length) await read() },
    reread: read,
    changes: async () => [await send(true)],
    /** 发完重读一遍：新图有了网址，列表里每条排第几也变了 */
    async publish() { const { queued } = await send(); s.old = copy(s.values); await read(); return queued },
    /** 改列表，返回怎么撤销 */
    change(key, edit) { const before = copy(s.values[key] ?? []), now = copy(before); edit(now); s.values[key] = now; return () => { s.values[key] = before } },
    /** 预览用：填了的，没填就是网站自己用的 */
    seen: item => none(s.values[item.key]) ? item.default ?? null : s.values[item.key],
    /** 图片的 src：新选的，或者仓库里的，读不到就是空的 */
    src: v => v?.new ? `data:image/${v.new.startsWith('iVBOR') ? 'png' : 'webp'};base64,${v.new}` : s.pictures[v] ?? ''
  }
}
export const createWords = (host, options) => createForm(host, 'words', options)

/** 网站有哪几份表单，用到哪份再建哪份 */
export const createForms = (host, { reactive = x => x } = {}) => {
  const s = reactive({ items: [] }), made = {}
  return {
    s, made,
    load: async () => { s.items = (await host.api.get('/admin/forms')).items },
    open: name => made[name] ??= createForm(host, name, { reactive })
  }
}

/** 选的图变成表单要的样子。重画一遍，拍摄位置就没了；用 PNG，二维码的边才不会糊，太大了才换 WebP */
export const asPicture = async file => {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }).catch(() => { throw new Error(t('image.open')) })
  const k = Math.min(1, 1200 / Math.max(bmp.width, bmp.height)), cv = document.createElement('canvas')
  cv.width = Math.round(bmp.width * k); cv.height = Math.round(bmp.height * k); cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  const out = (kind, q) => new Promise((ok, no) => cv.toBlob(b => b ? ok(b) : no(new Error(t('image.failed'))), kind, q))
  let blob = await out('image/png')
  if (blob.size > 700000) blob = await out('image/webp', .92)
  const text = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => no(new Error(t('image.read'))); r.readAsDataURL(blob) })
  return { new: text.slice(text.indexOf(',') + 1) }
}
