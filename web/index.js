// 写作的前端：只有逻辑，页面由站点写。用 Vue 的站点把 reactive 传进来，s 变了页面就跟着变
import { definePlugin } from 'eavekit-web'

export { createData, FILES } from './data.js'
export { createEditor } from './editor.js'
export { createImages, redraw } from './images.js'
export { createPosts } from './posts.js'
export { asPicture, createForm, createForms, createWords } from './forms.js'
export { createBody, createDesk, together } from './shelf.js'
export { createSays, createStore } from './store.js'
export { insert, shrink, TOOLS, wrap } from './typing.js'

export const writingPlugin = ({ blocks = [] } = {}) => definePlugin({ name: 'writing', protocol: '0.1', blocks })
