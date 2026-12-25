// 示例的前端：只有逻辑，页面由站点写。菜单由站点传进来
export const examplePlugin = ({ menus = [] } = {}) => ({ name: 'example', protocol: '0.1', requires: [], menus })

// host.api 见协议第 10 节
export const createExample = (host) => ({
  list: async () => (await host.api.get('/example')).rows,
  add: (text) => host.api.post(`/example?text=${encodeURIComponent(text)}`)
})
