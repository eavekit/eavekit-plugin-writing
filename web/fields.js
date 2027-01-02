// 资料的表单要填哪几样。和后端 api.py 里的 Link、Award、Moment、Project 对应，那边加了，这边跟着加
import { t } from './time.js'

const MUST = { required: true }, DAY = { pattern: '\\d{4}-\\d{2}(-\\d{2})?', get title() { return t('f.day.rule') } }, WEB = { pattern: '(https?://|/).*', get title() { return t('f.web.rule') } }
const LINE = { get pick() { return [['', t('f.only.all')], ['时间线', t('f.only.line')]] } } // i18n: 时间线是存在网站里的值

/** 用到时才取文字，跟着站点的语言变 */
export const FIELDS = {
  get projects() { return [['id', t('f.id'), { ...MUST, pattern: '[a-z0-9][a-z0-9\\-]{0,39}', title: t('f.id.rule') }], ['name', t('f.name'), MUST], ['latin', t('f.latin')], ['tagline', t('f.text')], ['detail', t('f.detail')], ['repo', t('f.repo'), WEB],
    ['since', t('f.since'), { ...MUST, ...DAY }], ['day', t('f.day'), { ...MUST, type: 'color' }], ['night', t('f.night'), { ...MUST, type: 'color' }], ['flag', t('f.flag')], ['only', t('f.only'), LINE], ['icon', t('f.icon'), { pixels: 'day' }]] },
  get links() { return [['name', t('f.name'), MUST], ['url', t('f.url'), { ...MUST, ...WEB }], ['text', t('f.text')], ['house', t('f.house')], ['color', t('f.color'), { pattern: '#[0-9a-fA-F]{6}', title: t('f.color.rule') }]] },
  get awards() { return [['date', t('f.date'), { pattern: '\\d{4}(-\\d{2}(-\\d{2})?)?', title: t('f.when.rule') }], ['group', t('f.group'), MUST], ['prize', t('f.prize'), MUST], ['name', t('f.contest'), MUST], ['url', t('f.link'), WEB], ['flag', t('f.flag')], ['only', t('f.only'), LINE]] },
  get moments() { return [['date', t('f.date'), { ...MUST, ...DAY }], ['title', t('f.title'), MUST], ['kind', t('f.kind')], ['url', t('f.link'), { ...MUST, ...WEB }], ['flag', t('f.flag')], ['mark', t('f.icon'), { pick: [['', t('f.mark.none')], ['begin', t('f.mark.begin')], ['rest', t('f.mark.rest')], ['school', t('f.mark.school')]] }]] }
}
/** 加一条时先填好的 */
export const START = { projects: { day: '#6f86ea', night: '#7f93f5' } }
export const nameOf = x => x.name || x.title || t('item')

/** 表单填的合到原来那条上：没列在表单里的留着，空着的去掉 */
export const fill = (kind, was, now) => {
  const next = { ...was }
  for (const [key, , more] of FIELDS[kind]) {
    if (more?.pixels && String(now[key] ?? '').trim() === String(was[key] ?? '').trim()) continue // 没重画就不动它的写法
    const v = String(now[key] ?? '').trim()
    if (v) next[key] = more?.pixels ? `${v}\n` : v; else delete next[key]
  }
  if (kind === 'projects') next.tagline ??= '' // 必须有，可以是空的
  return next
}
