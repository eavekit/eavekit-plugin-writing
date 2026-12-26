<img src="docs/banner.svg" width="100%" alt="写作：一停手，草稿就存好了">

# 写作

编辑文章和网站资料，自动保存草稿，确认后发布。文章始终以网站仓库中的 Markdown 为准，确认发布后才写入。

## 做什么

- 草稿自动存，加密。两个窗口同时改不会互相盖掉，隔十分钟留一份以前的，能翻回去。
- 旁边就是排好的样子，边写边看。手机上点一下切过去。排版用网站自己的，由站点接上。
- 发布前能看改了哪几行。只动改过的那几行，注释、引号、次序都不变。别处改过同一篇会拦下来。
- 新加的内容里像有手机号、身份证号，发布前提醒一句，发不发还是你定。
- 文章能先藏起来，也能定好什么时候发。
- 特殊类型的页面，像项目介绍，能新建、停用，多出来的几项直接填。有哪几种由网站说。
- 关于、更新记录这些单页，和友链、项目、奖项、时间线上的节点也能改。
- 能改的都在“资料”一张目录里，常改的在前，少用的收起来，能搜名字，也能搜写过的字。
- 一个项目的介绍、按钮、问答和正文在一处改，一次发布。
- 公告、赞助这些零碎内容也能改，能增删、排序、换图，小图标一格一格点着画。有哪些能改由网站说。
- 图片列出多大、谁在用，点一下就跳过去。没人用的能删，换图网址不变。
- 新图片先压缩，拍摄位置也就去掉了。带密码的文章只按标题搜，密码不往外给。

不做的：多人协作、删文章和单页。

## 安装和开关

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Writing()])
```

1. 说好文章放在哪，二选一：装上发布插件，提交到 GitHub；或者填 `writing_folder`，直接写服务器上的文件夹。都没有时接口回 503。
2. 网站的文件夹和默认的不一样，改 `writing_posts`、`writing_pages`、`writing_images`、`writing_data`。

页面用现成的：`import writing from 'eavekit-writing-web/page.js'`，把 `writing(host)` 放进 `createKit` 的 `plugins`。装了插件管理的站点，在后台装上就有。

想接得更深，都可以不写：

```js
import writing, { createPage, createSays, createStore } from 'eavekit-writing-web/page.js'

const store = createStore(host, { failed, clash })   // 草稿没存上、别的窗口先存过时怎么提醒，不给就由页面自己说
const posts = createPage(host, { store, path: '/posts', tabs: ['posts', 'images'], preview, picture })
const facts = createPage(host, { store, path: '/data', tabs: ['desk'], preview, picture })
```

- `store` 里有 `posts`、`data`、`images`、`forms`、`desk`、`editor`，拿来接快捷键和链接：`open(编号)` 打开一篇，`write()` 新写一篇，`show('links')`、`show('sponsor')` 去那一栏，`unsaved()` 还有没有没存、没发布的。前三个出错会抛出来。
- `tabs` 是这一页放哪几栏：`posts`、`images`、`desk`（资料的目录，表单、单页都从里面打开，单页也在那一页写）。不要目录、想平铺的，写 `pages`、`data`、`forms`。都不写就是一页全放。分成两页的用同一个 `store`，写了 `path`，要去的那页没开着会用 `host.go` 过去。
- `preview(文章)` 返回正文排好的 HTML，或者它的 Promise，标题和日期不用管。页面原样放进去，脚本这些要先去掉。
- `picture(图片)` 返回缩略图的地址，图片有 `path` 和 `url`。不给就没有缩略图。
- `createSays(store)` 是操作日志里每种动作的说法：`{ 动作: 记录 => 一句话 }`。
- 每次发布、删图、换图以后，站点有 `host.emit` 就收到 `site.published`。
- 只要默认那一页的，`writing(host, { store, preview, picture })` 也行。

要协议 0.1，SQLite、PostgreSQL、MySQL、MariaDB 都行。

资料自带友链、项目、奖项、节点四种，字段在 `api.py`。网站的字段不一样，就传自己的，会换掉自带的：

```python
Writing(data={"links": ("友链", MyLink)})   # 文件名: (叫什么, pydantic 模型)
```

想让网站的什么内容能在后台改，就在网站仓库的 `writing_data` 里放一对文件，后台自动多一栏，不用改插件。`words` 是网站文字，别的名字随便起，用小写字母、数字、横线。

`名字.form.yml` 说有哪些能改，后台只读它：

```yaml
title: 赞助
groups:
  - group: 说明
    look: note                 # 预览的样子：note 一条公告，console 控制台，不写就没有预览
    fields:
      - { key: open, name: 开着, kind: switch }
      - { key: note, name: 说明文字, kind: long, most: 200, help: 一两句话, default: 谢谢 }   # default 是空着时网站用的，只拿来提示
  - group: 渠道
    fields:
      - key: ways
        name: 收款渠道
        kind: list             # 能增删、排序，里面不能再套 list
        most: 10
        fields:
          - { key: name, name: 名字, kind: line, must: true }           # 一定要填
          - { key: image, name: 收款码, kind: image, careful: true }    # 换成新的要重新验证身份
          - { key: from, name: 从哪天起, kind: date }
          - { key: to, name: 到哪天止, kind: date, after: from }        # 不能早于那一项
```

`kind` 有十三种：`line` 一行字、`long` 多行字、`lines` 一行一句、`switch` 开关、`url`、`color`、`date`、`pick` 几选一（写 `choices`）、`image` 一张图、`number` 整数、`when` 写到年、月或日都行、`list` 一组条目、`pixels` 一格一格画的小图。`number` 和只写年份的存成数字。

`pixels` 存成几行字，一个字一格：`#` 实、`+` 半透、`o` 会闪、`.` 空着，最多 32 格见方，全空就不写。`size` 是新画时几格见方，不写是 11；`color` 写同一处一个颜色字段的 `key`，就用那个颜色画：

```yaml
- { key: day, name: 颜色, kind: color }
- { key: icon, name: 图标, kind: pixels, size: 11, color: day }
```

想排在前面就写 `order: 1` 这样的数字，小的在前。整个文件就是一个列表的，不写 `groups`，写 `rows`：

```yaml
title: 奖项
order: 2
rows:
  name: 奖项
  most: 200
  fields:
    - { key: date, name: 日期, kind: when }
    - { key: name, name: 比赛, kind: line, must: true }
```

友链、项目、奖项、节点也能这样自己说有哪些字段，放了 `links.form.yml` 这样的文件，就用它，不用自带的那一种。


内容写在 `名字.yml`，一项一行，空着的不写。后台只写这一个文件和新换的图。图片放在图片文件夹的 `form/` 里，存成网址；换图时另起新名字，不会看到旧的，发布前新旧两张并排看。要看得到旧图，发布插件的 `publish_paths` 加上 `public/assets/image/posts/form/*`。改列表时只动改过的那条，紧挨在一条上面的注释跟着它走；写成 `[…]` 一整行的列表会重排成一条一行。列表里的字段不能叫 `at`，后台用它记原来排第几。网站要把这些当纯文字，自己转义。

字段写 `more: true` 是少用的，后台收进“更多”；里面有没填或写错的，打开就展开。

### 资料的目录

`writing_data` 里放一份 `desk.yml`，说怎么分组、谁在前，不放就全列出来：

```yaml
- group: 常改的                       # 第一组画得醒目些
  items:
    - sponsor                         # 表单的名字
    - words/公告                      # 只要其中一组
    - { go: page:about, name: 关于 }  # 单页，name 是换个叫法
    - type:panel                      # 一种类型的页面，能新建
- group: 不常改的
  fold: true                          # 平时收起来
  items: [links]
```

没写到的归到“其他”，不会找不着；写了网站里没有的，后台会说。

一条就是一整个东西的，像项目，在它的表单里写 `each`，和 `rows` 一起用：

```yaml
title: 项目
each:
  key: id                             # 每条用哪个字段认
  page: project-{id}                  # 正文是哪个单页，没有就能新建
  form: '{id}'                        # 有同名的表单，也归它
  lists: { project-pages: project }   # 别的表单里，列表用哪个字段写着它的 key
rows:
  name: 项目
  fields: [{ key: id, name: id, kind: line, must: true }, { key: name, name: 名字, kind: line }]
```

后台先选是哪一个，再改它的全部，一次发布；归到它名下的不再单独列。几份文件是一份接一份写的，中间哪份没成，前面的已经发了，再点一次只发剩下的。

### 特殊类型的页面

单页开头写着 `type`，后台就照那一种多出几项，还能停用（写一行 `draft: true`）。有哪几种写在 `writing_data` 里的 `types.yml`：

```yaml
- type: project                 # 小写字母开头
  name: 项目介绍
  help: 一个项目一页
  fields:                       # 和表单的写法一样，不能有 list 和 careful
    - { key: repo, name: 仓库, kind: url }
    - { key: order, name: 排第几, kind: number }
```

- 后台按这里的次序分组，组里按 `order` 从小到大。
- 能新建：选一种，写标题和文件名（小写字母、数字、横线）。不能删，不想要就停用。
- 存草稿不拦，看改动和发布时才照这里查。这里没写的键原样留着。
- `title`、`description`、`type`、`draft`、`updated`、`date`、`abbrlink`、`password` 不能当字段名。
- 没有这个文件，或者页面没写 `type`，就只改标题、简介和正文。

不要它：从清单里去掉，重启。网站不受影响。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自己给 `vault` 的，在 `site.toml` 里写明替代，不然启动时报错，报错里有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 一起装更好：[发布](https://github.com/eavekit/eavekit-plugin-publish)。
- 必须有的：能力 `vault`，由站点或别的插件提供。`seal(用途, 文字)` 封起来，`open(用途, 密文)` 打开，打不开抛 `ValueError`。用途是 `writing.draft`。
- 有就用的：能力 `content`，发布插件就提供它，写法在 `files.py` 开头。没有就直接写 `writing_folder`。它没有 `listing` 时管不了图片，没有 `timed` 时不能定时，别的照常。
- 站点有 `step_up` 时，换收款码这类内容要先重新验证身份；没有就只看权限。
- 听的事件：`publish.returned(db, 文章, {位置: (内容, 改之前的版本)})`，排着队的不发了，放回草稿。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `writing_folder` | 网站文件夹 | 空 | 装了发布插件就不用填 |
| `writing_posts` | 文章目录 | `content/posts` | |
| `writing_pages` | 单页目录 | `content/pages` | 例如“关于”“更新记录” |
| `writing_images` | 图片地址 | `assets/image/posts` | 文件放在 `public/` 下面同样的位置 |
| `writing_data` | 资料目录 | `data` | 友链、项目、奖项、节点，和网站文字这些表单的 `.yml` 文件 |
| `writing_sticky` | 置顶字段 | `sticky` | 文章元信息中的字段名，与网站保持一致；留空则不支持置顶 |
| `writing_hours` | 时区 | 8 | 与 UTC 的时差（小时），用于生成日期，-12 到 14 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `writing:edit` | 编辑文章和资料 | 站长 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /admin/posts` | `writing:edit` | 文章和草稿列表，能搜标题和正文 |
| `POST /admin/posts` | `writing:edit` | 新建一篇草稿 |
| `GET /admin/posts/{pid}` | `writing:edit` | 打开一篇：已发布的内容和草稿 |
| `POST /admin/posts/{pid}/draft` | `writing:edit` | 保存草稿，别的窗口先存过就回 409 |
| `POST /admin/posts/{pid}/discard` | `writing:edit` | 放弃草稿 |
| `POST /admin/posts/{pid}/images` | `writing:edit` | 给草稿加一张图 |
| `GET /admin/posts/{pid}/images/{name}` | `writing:edit` | 看草稿里的图 |
| `GET /admin/posts/{pid}/changes` | `writing:edit` | 发布前看改了哪几行 |
| `POST /admin/posts/{pid}/publish` | `writing:edit` | 发布看过的这一版，带 `at` 就定时，毫秒 |
| `GET /admin/posts/{pid}/history` | `writing:edit` | 这篇草稿以前的样子 |
| `GET /admin/posts/{pid}/history/{hid}` | `writing:edit` | 看以前的一份，要恢复就把它再存一次草稿 |
| `GET /admin/pages` | `writing:edit` | 单页列表，和有哪几种特殊类型。编号是 `page:文件名`，拿它去用上面文章的接口 |
| `POST /admin/pages` | `writing:edit` | 新建一页特殊类型的：`type`、`title`、`name` 文件名。先是草稿。`type` 空着只能建 `each` 里某一条的正文 |
| `GET /admin/images` | `writing:edit` | 文章里的图片，多大，谁在用，哪几份没读到 |
| `POST /admin/images/remove` | `writing:edit` | 删掉没人用的图，一次最多 100 张。有哪份内容没读到就先不让删 |
| `POST /admin/images/replace` | `writing:edit` | 更换图片，格式要一样，网址不变 |
| `GET /admin/data/{name}` | `writing:edit` | 读一份资料 |
| `POST /admin/data/{name}` | `writing:edit` | 写一份资料，带 `check=1` 只看改动 |
| `GET /admin/desk` | `writing:edit` | 资料的目录：分好的组、各样现在怎样、哪些收在别人里面。带 `q` 就多一份找到的 `found` |
| `GET /admin/forms` | `writing:edit` | 网站有哪几份能改的表单 |
| `GET /admin/forms/{name}` | `writing:edit` | 一份表单：有哪些字段，现在写着什么，图片的内容 |
| `POST /admin/forms/{name}` | `writing:edit` | 改一份表单，只送改了的，空着就是去掉。新图写成 `{"new": base64}`，列表每条带上原来的 `at`。带 `check=1` 只看改动和新旧两张图。换了 `careful` 的要刚验证过身份 |
| `GET /admin/words` | `writing:edit` | 和 `/admin/forms/words` 一样 |
| `POST /admin/words` | `writing:edit` | 和 `/admin/forms/words` 一样 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `writing_drafts` | 草稿 | 只有站长写的文章，加密 |
| `writing_history` | 草稿以前的样子，草稿没了就跟着删 | 只有站长写的文章，加密 |
| `writing_images` | 草稿里新加的图片 | 有，站长上传的图，没有加密 |

## 停用和移除

草稿留在表里，重新装上就回来。不再要了，先把草稿发布完，备份，再删这三张表。

## 升级记录

### 0.2.19

后台的按钮、提示、报错和设置名换成软件里通行的说法，例如“换回这份”改成“恢复此版本”，“再改改”改成“继续编辑”。设置的键、存着的值和接口都没有变，不用重新填。

最低要求没有变，没有升级步骤，能直接退回 0.2.18。

### 0.2.18

MySQL、MariaDB 也能用了，以前草稿改多了，存以前的样子时会出错。两个窗口同时存，在那上面也排队。别的没有变。

要框架 0.1.25。没有升级步骤，能直接退回 0.2.17。

### 0.2.17

前端的写法换成 `blocks`，`writingPlugin({ menus })` 改成 `writingPlugin({ blocks })`，页面和地址不变。写明了库里哪几列是加密的，换主密钥前站点能自己核对，不用另外记。看改动时，引号里换了行的密码、折成几行的键名、用 `&a`、`*a` 引到别处的，也一样盖住。带上两张截图，插件管理 0.5.0 起在市场里看得到。页面上的时间按站点设的时区写（`host.zone`），站点没说就按设备的。定时发布填的时间也按它算，在国外的设备上填 8 点，就是站点那边的 8 点。

要框架 0.1.23，它不再认老写法。没有升级步骤。要退回 0.2.16，框架一起退到 0.1.22。

### 0.2.16

- 文章开头只要写了 `password` 就当加密：`password: 0000`、`false`、空着、写成 `Password` 或全角、夹着看不见的字符，还有缩进错了跑到标签、说明里面去的，以前会当成没加密，正文能在后台搜到。现在都算加密，并提醒去仓库里改对，改好以前不能发布。和明瓦 0.5.3 是同一套规则。
- 说明里新写了一行 `password:` 开头的，发布时会拦下，免得网站停住。
- 发布加密文章时，没加引号的密码顺手加上引号，意思不变。
- 看改动时，密码换了写法、写成好几行、写在花括号里、注释掉了，也一样盖住。正文里提到 `password:` 的不再盖，后面的手机号照常提醒。
- `GET /admin/posts`、`/admin/posts/{id}`、`/admin/pages` 多给 `warn`，写着要改什么。

没有升级步骤，能直接退回 0.2.15。

### 0.2.15

置顶、放在网站上、在网站上显示，还有表单里的开关，都换成同一种开关（`role="switch"`）。“停用”“先不显示”反过来写成“放在网站上”“在网站上显示”，开着就是看得到，存下的内容没变。没有升级步骤，能直接退回 0.2.14。

### 0.2.14

- 资料页换成一张目录：按网站的 `desk.yml` 分组，常改的在前，能搜。站点用 `tabs: ['desk']`，原来的写法照样能用。
- 表单多了 `each`：一个项目的介绍、专门的表单、按钮问答和正文在一处改，一次发布。
- 字段多了 `more`，少用的收进“更多”。
- 手机上按返回，先回上一层。填了又清空的不再算改过。

### 0.2.13

网站有一种页面也叫“单页”时，普通的那组写成“别的单页”，不会看着有两组一样的。没有升级步骤，能直接退回 0.2.12。

### 0.2.12

写上了标签，简介换成好懂的一句，插件管理 0.3.2 起看得到。功能没变，没有升级步骤，能直接退回 0.2.11。

### 0.2.11

- 站点能把写作页拆成几页，自己接快捷键、链接和提醒，也能给它预览和缩略图，写法在“安装和开关”。
- 小图标能一格一格点着画，表单和特殊页面里写 `pixels`，自带的项目也有了。
- 图片能只看没人用的、一张一张删，点“谁在用”跳过去。`GET /admin/images` 里用在表单中的图，名字换成了那份表单的标题。
- 写文章：Ctrl 或 ⌘ 加 B 加粗，新建后光标在标题，分类能从用过的里挑，切走窗口先存草稿。
- YAML 写错时说得出是第几行。

没有升级步骤，能直接退回 0.2.10。退回前先把用了 `pixels` 的表单去掉那一项，旧版不认识它。

### 0.2.10

- 特殊类型的页面：网站放一份 `types.yml`，单页就能多出几项，能新建、停用，按类型分组。没有标题的单页也能打开了。
- 表单多了整数 `number`、写到年月日都行的 `when`，整个文件是一个列表的写 `rows`，用 `order` 排先后。网站放了 `links.form.yml` 这样的文件，就代替自带的那一种。
- 没动过的多行文字，不再改它末尾的写法。
- `GET /admin/pages` 多了 `types`、`unread`，每页多了 `type`、`order`、`hidden`、`published`。

没有升级步骤。退回 0.2.9 前先发布或丢弃特殊类型页面的草稿，不然那几份草稿在旧版里存不了。

### 0.2.9

- 改列表里的一条，只动那一条变了的几项，别的条目连空行和注释原样留着，调换先后也一样。
- 表单的列表里有字段叫 `at` 会说明写得不对。以前会和后台记次序的编号撞上。

没有升级步骤，能直接退回 0.2.8。

### 0.2.8

网站文字变成了通用的表单：网站放一对 `名字.form.yml`、`名字.yml`，后台就多一栏，能改赞助页这类内容。多了列表和图片两种字段。收款码这类标了 `careful` 的，换新的之前要重新验证身份，也只能在这里换，图片那一栏换不了。读 YAML 时 `on`、`off`、`yes`、`no` 和 `12:30` 都当普通文字，和网站一样。`/admin/words` 照旧能用，前端的 `createWords` 也是。没有升级步骤，能直接退回 0.2.7。

### 0.2.7

发布前看改动时，新加的几行里像有手机号或身份证号，会提醒一句，不拦。接口里 `check=1` 和 `GET /admin/posts/{pid}/changes` 的结果多了 `private`，列着像有哪几种。网站文字的预览，内容和链接都空着时不再冒出链接上的字。没有升级步骤，能直接退回 0.2.6。

### 0.2.6

后台多了“网站文字”：公告、按 F12 看到的话这些，改了能先看样子，发布以后网站下次上线生效。有哪些能改，写在网站仓库的 `words.form.yml`，没有这个文件就没有能改的，别的照常。站点给了 `host.go` 和 `host.has`，又装了网站上线，发布完有个去上线的按钮。没有升级步骤，能直接退回 0.2.5。

### 0.2.5

文章能置顶了：标题下面有开关，列表里看得出是哪篇。打开写 `sticky: true`，关掉去掉这一行；已经写着数字的不改，数字大的在前，`true` 当 1，怎么排由网站定。网站用别的字段，改 `writing_sticky`。接口里文章的 `meta` 和列表都多了 `sticky`，不送就不动。没有升级步骤。退回 0.2.4 前，先把在 0.2.5 里改过的草稿发布或放弃，不然旧版存不了它们。

### 0.2.4

后台有现成的写作页：文章、单页、资料和图片，装了插件管理的站点，装上就有。要框架 0.1.10。自己给 `vault` 的站点，升级时在 `site.toml` 加上“依赖”里写的替代。没有升级步骤，能直接退回 0.2.3。

### 0.2.3

时区只收 -12 到 14，填错不会再让写日期出错。设置不合范围的当没填。没有升级步骤，能直接退回 0.2.2。

### 0.2.2

后台能按名字找到它来安装。改旧文章时 `updated` 只写到日。资料的时间线 `milestones` 换成奖项 `awards` 和节点 `moments`，还在用 `milestones` 的网站自己传；项目多了 `flag` 和 `only`。网站里没有哪一份，别的照常能改。空的友链能加第一条，删光了留一个 `[]`。改网站文件夹要重新验证身份。要框架 0.1.5。没有升级步骤，能直接退回 0.2.1。

### 0.2.1

前端包补上漏掉的 `images.js`，0.2.0 装上后网站打不了包。删图片前连子文件夹和别的资料一起找，有哪份读不到就不让删。换图时，带拍摄信息的 PNG 和 WebP 也不收。没有升级步骤，能直接退回 0.2.0。

### 0.2.0

多了草稿历史、隐藏、定时、单页和图片管理。文章多的时候打开和搜索快了很多。多一张表 `writing_history`，由 `kit.prepare()` 自己建。定时和图片管理要发布插件 0.2.0 以上。能直接退回 0.1.0，带着“隐藏”的草稿和单页的草稿先发布或者放弃。

### 0.1.0

第一版，没有升级步骤。原来就有这两张表的站点直接接着用，`vault` 的钥匙没换就能读出草稿。

## 动手改

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[怎么测](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [怎么发版](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

许可证：[Apache-2.0](LICENSE)。
