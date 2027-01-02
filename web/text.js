// 前端的文字。中英文在 locales/ 里，键和参数要一样，检查工具会核对
import { createT } from 'eavekit-web/i18n.js'
import zh from './locales/zh-CN.json' with { type: 'json' }
import en from './locales/en.json' with { type: 'json' }

/** 站点现在用哪种语言看 host.lang，每次显示时再取，换了语言页面跟着变。 */
export const words = (host) => createT({ 'zh-CN': zh, en }, () => host.lang)
