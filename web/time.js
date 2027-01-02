// 时间都按站点的时区写（host.zone），站点没说就按设备的。读完菜单它才准，所以用的时候才取
import { words } from './text.js'

const clocks = {}, clock = zone => clocks[zone] ??= new Intl.DateTimeFormat('en-CA', { timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
let site
export const inZone = host => { site = host }
/** 页面上的文字，语言也跟着站点（host.lang） */
export const t = words({ get lang() { return site?.lang } })
export const stamp = at => { const p = Object.fromEntries(clock(site?.zone).formatToParts(at).map(x => [x.type, x.value])); return `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}` }

/** 反过来：datetime-local 里填的 2027-01-02T08:00，在站点的时区里是哪一毫秒 */
export const when = text => { const same = at => Date.parse(`${stamp(at).replace(' ', 'T')}Z`), want = Date.parse(`${text}Z`), near = 2 * want - same(want); return near + want - same(near) }
