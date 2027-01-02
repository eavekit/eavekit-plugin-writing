import { t } from './time.js'

/** 每样是 [代号, 名称]。名称用到时才取，跟着站点的语言变 */
export const TOOLS = ['b', 'h', 'link', 'code', 'quote', 'note'].map(kind => Object.defineProperty([kind], 1, { enumerable: true, get: () => t(`tool.${kind}`) }))

const put = (area, text, from, to) => {
  const at = area.selectionStart
  area.focus(); area.setRangeText(text, at, area.selectionEnd, 'end'); if (to) area.setSelectionRange(at + from, at + to)
  area.dispatchEvent(new Event('input', { bubbles: true }))
}

/** 在光标处加排版，选中的字留在里面 */
export const wrap = (area, kind) => {
  const s = area.value.slice(area.selectionStart, area.selectionEnd), line = !area.selectionStart || area.value[area.selectionStart - 1] === '\n' ? '' : '\n'
  const [l, mid, r] = {
    b: ['**', s || t('sample.b'), '**'], h: [line + '## ', s || t('sample.h'), '\n'], link: ['[', s || t('sample.link'), '](https://)'],
    code: s && !s.includes('\n') ? ['`', s, '`'] : [line + '```cpp\n', s || 'int main() {}', '\n```\n'],
    quote: [line + '> ', s || t('sample.quote'), '\n'], note: [line + '{% note %}\n', s || t('sample.note'), '\n{% endnote %}\n']
  }[kind]
  put(area, l + mid + r, l.length, l.length + mid.length)
}
export const insert = put

/** 缩到 1600 像素以内的 WebP。重新画一遍，拍摄位置也就没了 */
export const shrink = async file => {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }), k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height)), cv = document.createElement('canvas')
  cv.width = bmp.width * k; cv.height = bmp.height * k; cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  return new Promise((ok, no) => cv.toBlob(b => b ? ok(b) : no(new Error(t('image.failed'))), 'image/webp', .84))
}
