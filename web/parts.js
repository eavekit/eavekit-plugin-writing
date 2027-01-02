// 现成页面里反复用到的几样：外框、按钮、再问一次、时间、大小、差异。只给 page.js 用，各插件的这份文件内容相同，要改一起改。文字在 locales/ 里 parts 开头的那几条，也一样。不写模板：浏览器当场编译模板要放宽内容安全策略，所以用 h()
import { h, onMounted, onUnmounted, reactive, watch } from 'vue'
import { words } from './text.js'

// 样式跟着页面走，站点不用另外引。颜色都用协议第 10 节的变量
const dress = () => {
  const href = new URL('./page.css', import.meta.url).href
  if (![...document.styleSheets].some(s => s.href === href) && !document.querySelector(`link[href="${href}"]`)) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href }))
}

const MIN = 6e4, HOUR = 60 * MIN, DAY = 24 * HOUR
// 时间按站点的时区写（host.zone），站点没说就按设备的。读完菜单它才准，所以用的时候才取
const clocks = {}, clock = zone => clocks[zone] ??= new Intl.DateTimeFormat('en-CA', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
let site
export const inZone = host => { site = host }
/** 界面文字，跟着 inZone 给的那个站点换语言 */
export const t = words({ get lang() { return site?.lang } })
export const stamp = at => { const p = Object.fromEntries(clock(site?.zone).formatToParts(at).map(x => [x.type, x.value])); return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}` }
export const ago = at => {
  const s = Date.now() - at
  return s < MIN ? t('parts.now') : s < HOUR ? t('parts.minutes', { n: s / MIN | 0 }) : s < DAY ? t('parts.hours', { n: s / HOUR | 0 }) : s < 30 * DAY ? t('parts.days', { n: s / DAY | 0 }) : stamp(at).slice(0, 10)
}

/** 字节数，按 1024 换算 */
export const size = n => n < 1024 ? `${n} B` : n < 1 << 20 ? `${Math.round(n / 1024)} KB` : `${(n < 1 << 30 ? n / (1 << 20) : n / (1 << 30)).toFixed(1).replace('.0', '')} ${n < 1 << 30 ? 'MB' : 'GB'}`
/** 输入框下面的说明 */
export const hint = text => h('small', { class: 'hint' }, text)

const STRIP = /^(notice|top)$|\.(start|end)$/ // 只有窄窄一条的位置

/** 一页。title 是标题，或者给出它的函数。load() 取数据，view(k) 画，state 是自己要记的。fresh 是切回这个窗口时再取一次，every 是隔几毫秒取一次，again() 给的数变了也取一次。
 * small 是放在别处的一块：标题小一号，view 给空的就整块不出现；放在一条里（k.strip）时没有标题，取不到也不出声 */
export const page = (plugin, title, { state = {}, load, view, fresh = false, every = 0, again, small = false, enter, leave }) => ({
  name: `Eavekit${plugin[0].toUpperCase()}${plugin.slice(1)}`,
  props: ['place', 'close'],
  setup(props) {
    const s = reactive({ ...state, ready: false, busy: false, wrong: '', said: '', undo: null, ask: '' })
    const say = (said, undo = null) => Object.assign(s, { said, undo })
    const run = async what => {
      if (s.busy) return
      Object.assign(s, { busy: true, wrong: '', said: '', undo: null })
      try { await what() } catch (e) { s.wrong = e.message }
      s.busy = false
    }
    /** 不挡别的操作，搜索、换标签用：后来的结果盖掉先前的 */
    const soon = what => what().then(() => { s.wrong = '' }, e => { s.wrong = e.message })
    const look = () => run(async () => { await load(k); s.ready = true })
    const button = (text, go, more = {}) => h('button', { type: 'button', ...more, disabled: s.busy || more.disabled, onClick: () => { s.ask = s.wrong = ''; return go() } }, text)
    const k = {
      get strip() { return STRIP.test(props.place) }, get place() { return props.place }, shut: () => props.close?.(),
      s, say, run, soon, look, button,
      act: (text, what, more) => button(text, () => run(what), more),
      main: (text, what, more) => button(text, () => run(what), { class: 'main', ...more }),
      /** 收不回来的，先问一句。id 在这一页里不能重 */
      sure: (id, text, why, yes, what, more = {}) => s.ask === id
        ? h('span', { class: 'ask', role: 'group', 'aria-label': why }, [h('span', why), button(yes, () => run(what), { class: 'main' }), button(t('parts.cancel'), () => {})])
        : h('button', { type: 'button', disabled: s.busy, ...more, onClick: () => { say(''); Object.assign(s, { ask: id, wrong: '' }) } }, text),
      tabs: (now, items, pick) => h('nav', items.map(([key, name]) => h('button', { type: 'button', key, 'aria-pressed': key === now, onClick: () => { s.ask = ''; pick(key) } }, name))),
      none: text => h('p', { class: 'none' }, text),
      row: (key, name, notes, acts = []) => h('li', { key }, [h('div', { class: 'what' }, [h('b', name), ...[notes].flat().filter(Boolean).map(x => typeof x === 'string' ? h('small', x) : x)]), h('div', { class: 'acts' }, acts)]),
      field: (name, more, tag = 'input', inside) => h('label', [h('span', name), h(tag, more, inside)])
    }
    const back = () => { if (!document.hidden && s.ready && !s.busy && !s.ask && !document.activeElement?.matches('input, textarea')) load(k).catch(() => {}) }
    let timer
    if (again) watch(again, () => load(k).catch(() => {}))
    watch(() => site?.lang, () => load(k).catch(() => {})) // 后端给的文字也要换
    onMounted(() => { dress(); enter?.(k); look(); if (every) timer = setInterval(back, every); if (fresh) document.addEventListener('visibilitychange', back) })
    onUnmounted(() => { clearInterval(timer); document.removeEventListener('visibilitychange', back); leave?.(k) })
    return () => {
      const inside = s.ready && view(k), quiet = small && k.strip
      if (small && !inside && (quiet || !s.wrong) && !s.said) return null
      return h('div', { 'data-plugin': plugin }, [
        !quiet && h('h2', { class: { brief: small } }, typeof title === 'function' ? title() : title),
        h('p', { class: 'wrong', role: 'alert' }, [s.wrong, s.wrong && !s.ready && [' ', button(t('parts.retry'), look)]]),
        h('p', { class: 'said', role: 'status' }, [s.said, s.undo && [' ', button(t('parts.undo'), () => { const undo = s.undo; run(undo) })]]),
        inside || (!small && !s.ready && !s.wrong && k.none(t('parts.loading')))
      ])
    }
  }
})

const SIGN = { a: '+ ', d: '- ', g: '  ' }
/** 更改内容 */
export const changes = parts => {
  const all = parts.flatMap(p => p.lines), count = kind => all.filter(l => l[0] === kind).length
  return [h('p', count('a') || count('d') ? t('parts.changed', { added: count('a'), gone: count('d') }) : t('parts.same')),
    h('div', { class: 'diff', tabindex: 0, role: 'region', 'aria-label': t('parts.changes') }, parts.flatMap(p => [h('b', p.path.split('/').pop()), ...p.lines.slice(0, 300).map(([kind, text]) => h('div', { class: kind === 'cut' ? 'g' : kind }, kind === 'cut' ? '⋯' : SIGN[kind] + text)), p.lines.length > 300 && h('div', { class: 'g' }, t('parts.more', { n: p.lines.length - 300 }))]))]
}
