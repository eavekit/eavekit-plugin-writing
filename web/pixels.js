// 像素图：一格一格点着画，按住能拖，键盘用方向键走、空格画。# 实，+ 半透，o 会闪，. 空着
import { h, ref, watch } from 'vue'
import { t } from './time.js'

const brushes = () => [['#', t('dot.full')], ['+', t('dot.half')], ['o', t('dot.blink')], ['.', t('dot.erase')]]
const names = () => ({ ...Object.fromEntries(brushes()), '.': t('dot.none') })
const lines = art => String(art ?? '').trim().split(/\s*\n\s*/)
const tint = color => ({ '--ink': /^#[0-9a-f]{6}$/i.test(color ?? '') ? color : 'currentColor' })

/** 小小一张，放在列表里 */
export const small = (art, color) => {
  const rows = lines(art), dots = rows.flatMap((row, y) => [...row].map((c, x) => c !== '.' && h('rect', { key: `${x} ${y}`, x, y, width: 1.02, height: 1.02, 'fill-opacity': c === '+' ? .45 : 1 })))
  return h('svg', { class: 'dots', style: tint(color), viewBox: `0 0 ${rows[0].length} ${rows.length}`, 'aria-hidden': 'true' }, dots)
}

export const Paint = {
  props: ['art', 'color', 'size', 'name', 'onDraw'],
  setup(p) {
    const grid = ref([]), brush = ref('#'), at = ref(0)
    let told = null
    const read = () => { const rows = lines(p.art); grid.value = rows[0] ? rows.map(r => [...r]) : Array.from({ length: p.size }, () => Array(p.size).fill('.')) }
    watch(() => p.art, art => { if (told === null || String(art ?? '').trim() !== told.trim()) { read(); at.value = 0 } }, { immediate: true })
    const put = next => { grid.value = next; const drawn = next.some(r => r.some(c => c !== '.')); told = drawn ? `${next.map(r => r.join('')).join('\n')}\n` : ''; p.onDraw(told) }
    const dab = n => {
      const wide = grid.value[0].length, x = n % wide, y = Math.floor(n / wide)
      if (grid.value[y]?.[x] === undefined || grid.value[y][x] === brush.value) return
      put(grid.value.map((r, i) => i === y ? r.map((c, j) => j === x ? brush.value : c) : r))
    }
    const on = el => { if (el?.dataset?.n && el.closest('.paint') === box) { at.value = Number(el.dataset.n); dab(at.value) } }
    let box
    const key = e => {
      const wide = grid.value[0].length, n = at.value, x = n % wide, move = { ArrowLeft: x ? -1 : 0, ArrowRight: x < wide - 1 ? 1 : 0, ArrowUp: -wide, ArrowDown: wide }[e.key]
      if (move === undefined) return
      e.preventDefault()
      const to = n + move
      if (to >= 0 && to < wide * grid.value.length) { at.value = to; box.querySelector(`[data-n="${to}"]`).focus() }
    }
    return () => {
      const wide = grid.value[0].length, called = names()
      return h('div', { role: 'group', 'aria-label': p.name }, [
        h('div', { class: 'acts' }, [...brushes().map(([c, name]) => h('button', { type: 'button', 'aria-pressed': brush.value === c, onClick: () => { brush.value = c } }, name)),
          h('button', { type: 'button', onClick: () => put(grid.value.map(r => r.map(() => '.'))) }, t('dot.clear'))]),
        h('div', { ref: el => { box = el }, class: 'paint', style: { ...tint(p.color), '--wide': wide }, onKeydown: key,
          onPointerdown: e => { on(e.target); if (e.target.hasPointerCapture?.(e.pointerId)) e.target.releasePointerCapture(e.pointerId) },
          onPointermove: e => { if (e.buttons) on(document.elementFromPoint(e.clientX, e.clientY)) }, onClick: e => { if (!e.detail) on(e.target) } },
        grid.value.flatMap((r, y) => r.map((c, x) => h('button', { type: 'button', key: y * wide + x, 'data-n': y * wide + x, 'data-v': c, tabindex: y * wide + x === at.value ? 0 : -1, 'aria-label': t('dot.at', { y: y + 1, x: x + 1, what: called[c] ?? c }) }))))
      ])
    }
  }
}
