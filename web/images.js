// 文章里的图片：多大，谁在用。unread 是没读到的几份，有的话就说不准谁没用到，也删不了。删掉和换掉都要排队发布，地址不变
import { t } from './time.js'

export const createImages = ({ api }, { reactive = x => x } = {}) => {
  const s = reactive({ items: null, total: 0, unread: [] })
  const load = async () => { Object.assign(s, await api.get('/admin/images')) }
  const act = async (path, body) => {
    try { return (await api.post(path, body)).queued } finally { await load() }
  }
  return {
    s, load,
    unused: () => s.unread.length ? [] : (s.items || []).filter(x => !x.used.length),
    remove: items => act('/admin/images/remove', { items: items.map(({ path, version }) => ({ path, version })) }),
    replace: ({ path, version }, blob) => act(`/admin/images/replace?${new URLSearchParams({ path, version })}`, blob)
  }
}

export const KINDS = { png: 'image/png', webp: 'image/webp', jpeg: 'image/jpeg' }

/** 换图前重画成和原来一样的格式，拍摄信息也就没了。动图重画会不动，原样交上去 */
export const redraw = async (file, kind) => {
  if (!KINDS[kind]) return file
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }), cv = document.createElement('canvas')
  cv.width = bmp.width; cv.height = bmp.height; cv.getContext('2d').drawImage(bmp, 0, 0)
  return new Promise((ok, no) => cv.toBlob(b => b ? ok(b) : no(new Error(t('image.failed'))), KINDS[kind], .88))
}
