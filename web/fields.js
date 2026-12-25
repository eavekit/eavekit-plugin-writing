// 资料的表单要填哪几样。和后端 api.py 里的 Link、Award、Moment、Project 对应，那边加了，这边跟着加
const MUST = { required: true }, DAY = { pattern: '\\d{4}-\\d{2}(-\\d{2})?', title: '2026-12 或 2026-12-25' }, WEB = { pattern: '(https?://|/).*', title: '以 https:// 或 / 开头' }
const LINE = { pick: [['', '都放'], ['时间线', '只在时间线上']] }

export const FIELDS = {
  projects: [['id', '短名，用在网址里', { ...MUST, pattern: '[a-z0-9][a-z0-9\\-]{0,39}', title: '小写字母、数字和 -' }], ['name', '名字', MUST], ['latin', '英文名'], ['tagline', '一句话'], ['detail', '说明'], ['repo', '地址', WEB],
    ['since', '开始的日期', { ...MUST, ...DAY }], ['day', '浅色时的颜色', { ...MUST, type: 'color' }], ['night', '深色时的颜色', { ...MUST, type: 'color' }], ['flag', '图上的短名'], ['only', '放在哪里', LINE], ['icon', '图标', { pixels: 'day' }]],
  links: [['name', '名字', MUST], ['url', '网址', { ...MUST, ...WEB }], ['text', '一句话'], ['house', '画成哪种房子'], ['color', '颜色', { pattern: '#[0-9a-fA-F]{6}', title: '# 加六位，例如 #6f86ea' }]],
  awards: [['date', '日期', { pattern: '\\d{4}(-\\d{2}(-\\d{2})?)?', title: '2026、2026-12 或 2026-12-25' }], ['group', '哪一组', MUST], ['prize', '什么奖', MUST], ['name', '比赛', MUST], ['url', '链接', WEB], ['flag', '图上的短名'], ['only', '放在哪里', LINE]],
  moments: [['date', '日期', { ...MUST, ...DAY }], ['title', '标题', MUST], ['kind', '类型'], ['url', '链接', { ...MUST, ...WEB }], ['flag', '图上的短名'], ['mark', '图标', { pick: [['', '普通'], ['begin', '出发'], ['rest', '休息'], ['school', '学校']] }]]
}
/** 加一条时先填好的 */
export const START = { projects: { day: '#6f86ea', night: '#7f93f5' } }
export const nameOf = x => x.name || x.title || '这一条'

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
