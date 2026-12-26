export const TOOLS = [['b', '加粗'], ['h', '标题'], ['link', '链接'], ['code', '代码'], ['quote', '引用'], ['note', '提示框']]

const put = (t, text, from, to) => {
  const at = t.selectionStart
  t.focus(); t.setRangeText(text, at, t.selectionEnd, 'end'); if (to) t.setSelectionRange(at + from, at + to)
  t.dispatchEvent(new Event('input', { bubbles: true }))
}

/** 在光标处加排版，选中的字留在里面 */
export const wrap = (t, kind) => {
  const s = t.value.slice(t.selectionStart, t.selectionEnd), line = !t.selectionStart || t.value[t.selectionStart - 1] === '\n' ? '' : '\n'
  const [l, mid, r] = {
    b: ['**', s || '重点', '**'], h: [line + '## ', s || '小标题', '\n'], link: ['[', s || '文字', '](https://)'],
    code: s && !s.includes('\n') ? ['`', s, '`'] : [line + '```cpp\n', s || 'int main() {}', '\n```\n'],
    quote: [line + '> ', s || '引用', '\n'], note: [line + '{% note %}\n', s || '提示', '\n{% endnote %}\n']
  }[kind]
  put(t, l + mid + r, l.length, l.length + mid.length)
}
export const insert = put

/** 缩到 1600 像素以内的 WebP。重新画一遍，拍摄位置也就没了 */
export const shrink = async file => {
  const bmp = await createImageBitmap(file, { imageOrientation: 'from-image' }), k = Math.min(1, 1600 / Math.max(bmp.width, bmp.height)), cv = document.createElement('canvas')
  cv.width = bmp.width * k; cv.height = bmp.height * k; cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height)
  return new Promise((ok, no) => cv.toBlob(b => b ? ok(b) : no(new Error('图片处理失败')), 'image/webp', .84))
}
