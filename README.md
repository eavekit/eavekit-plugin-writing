<img src="docs/banner.svg" width="100%" alt="写作：一停手，草稿就存好了">

# 写作

简体中文 | [English](README.en.md)

[![版本](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-writing?label=%E7%89%88%E6%9C%AC)](https://github.com/eavekit/eavekit-plugin-writing/releases/latest)
[![测试](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-writing/check.yml?event=pull_request&label=%E6%B5%8B%E8%AF%95)](https://github.com/eavekit/eavekit-plugin-writing/actions/workflows/check.yml)
[![框架](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-writing%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=%E6%A1%86%E6%9E%B6&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-writing%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![许可证](https://img.shields.io/github/license/eavekit/eavekit-plugin-writing?label=%E8%AE%B8%E5%8F%AF%E8%AF%81)](LICENSE)

编辑文章和网站资料，自动保存草稿，确认后发布。

## 做什么

- 草稿自动保存并加密。在两个窗口中同时编辑时不会互相覆盖，每隔十分钟保留一个历史版本，可以恢复。
- 编辑时实时预览，手机上点击切换。预览使用网站自己的排版，由站点接入。
- 发布前查看改动的行。只修改变更过的行，注释、引号和顺序不变。文章在其他位置被修改过时停止发布。
- 新增内容疑似包含手机号或身份证号时，发布前提醒，由站长决定是否继续。
- 文章支持隐藏和定时发布。
- 支持特殊类型的页面，例如项目介绍，可以新建、停用和填写额外的字段，类型由网站定义。
- 支持编辑“关于”“更新记录”等单页，以及友链、项目、奖项和时间线节点。
- 可编辑的内容集中在“资料”目录中，常用的在前，不常用的收起，支持按名称和内容搜索。
- 一个项目的介绍、按钮、问答和正文在同一处编辑，一次发布。
- 支持编辑公告、赞助等零散内容，可以添加、删除、排序和更换图片，小图标可以逐格绘制。可编辑的内容由网站定义。
- 列出图片的大小和使用位置，点击即可跳转。未使用的图片可以删除，更换图片后网址不变。
- 新图片先压缩，同时移除拍摄位置。带密码的文章只按标题搜索，不返回密码。
- 界面支持简体中文和英文。

不支持：多人协作、删除文章和单页。

## 安装和开关

需要协议 0.1、框架 0.1.32，支持 SQLite、PostgreSQL、MySQL 和 MariaDB。

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Writing()])
```

1. 选择文章的存放位置：安装发布插件，提交到 GitHub；或填写 `writing_folder`，直接写入服务器上的文件夹。两者都没有时，接口返回 503。
2. 网站的文件夹与默认值不同时，修改 `writing_posts`、`writing_pages`、`writing_images` 和 `writing_data`。

停用：从清单中移除插件，然后重启。网站不受影响。

### 显示页面

安装了插件管理的站点，在后台安装后即可使用。自行接入时，将 `writing(host)` 放进 `createKit` 的 `plugins`：

```js
import writing from 'eavekit-writing-web/page.js'
```

需要拆分页面或接入快捷键、预览时，使用下面的写法，参数均为可选：

```js
import writing, { createPage, createSays, createStore } from 'eavekit-writing-web/page.js'

const store = createStore(host, { failed, clash })   // 草稿保存失败、其他窗口已保存时的提醒方式，不提供时由页面显示
const posts = createPage(host, { store, path: '/posts', tabs: ['posts', 'images'], preview, picture })
const facts = createPage(host, { store, path: '/data', tabs: ['desk'], preview, picture })
```

- `store` 包含 `posts`、`data`、`images`、`forms`、`desk`、`editor`，用于接入快捷键和链接：`open(编号)` 打开文章，`write()` 新建文章，`show('links')`、`show('sponsor')` 打开对应的栏目，`unsaved()` 返回是否有未保存或未发布的内容。前三个函数出错时抛出异常。
- `tabs` 指定页面包含的栏目：`posts`、`images`、`desk`（资料目录，表单和单页都从中打开，单页也在该页编辑）。不使用目录、需要平铺时，填写 `pages`、`data`、`forms`。不填写时在一个页面中显示全部栏目。拆分为两个页面时使用同一个 `store` 并填写 `path`，目标页面未打开时通过 `host.go` 跳转。
- `preview(文章)` 返回正文排版后的 HTML 或对应的 Promise，不包含标题和日期。页面直接插入返回的内容，需要先移除脚本等内容。
- `picture(图片)` 返回缩略图地址，图片包含 `path` 和 `url`。不提供时不显示缩略图。
- `createSays(store)` 返回操作日志中每种动作的说明：`{ 动作: 记录 => 一句话 }`。
- 每次发布、删除图片和更换图片后，站点提供了 `host.emit` 时会收到 `site.published`。
- 只使用默认页面时，也可以写成 `writing(host, { store, preview, picture })`。

### 定义资料的字段

内置友链、项目、奖项和节点四种资料，字段见 `api.py`。网站的字段不同时，传入自己的定义替换内置的：

```python
Writing(data={"links": ("友链", MyLink)})   # 文件名: (名称, pydantic 模型)
```

### 自定义表单

需要在后台编辑网站的其他内容时，在网站仓库的 `writing_data` 中放入一对文件，后台自动增加一栏，无需修改插件。`words` 为网站文字，其他名称可以自行命名，使用小写字母、数字和横线。

`名字.form.yml` 定义可以编辑的内容，后台只读取该文件：

```yaml
title: 赞助
groups:
  - group: 说明
    look: note                 # 预览样式：note 为公告，console 为控制台，不填写则没有预览
    fields:
      - { key: open, name: 开着, kind: switch }
      - { key: note, name: 说明文字, kind: long, most: 200, help: 一两句话, default: 谢谢 }   # default 是留空时网站使用的内容，只用于提示
  - group: 渠道
    fields:
      - key: ways
        name: 收款渠道
        kind: list             # 可以添加、删除和排序，其中不能再包含 list
        most: 10
        fields:
          - { key: name, name: 名字, kind: line, must: true }           # 必填
          - { key: image, name: 收款码, kind: image, careful: true }    # 更换时需要重新验证身份
          - { key: from, name: 从哪天起, kind: date }
          - { key: to, name: 到哪天止, kind: date, after: from }        # 不能早于指定的字段
```

`kind` 有十三种：

| 类型 | 说明 |
|---|---|
| `line`、`long`、`lines` | 单行文字、多行文字、每行一句 |
| `switch` | 开关 |
| `url`、`color`、`date` | 网址、颜色、日期 |
| `pick` | 单选，选项写在 `choices` 中 |
| `image` | 一张图片 |
| `number` | 整数，保存为数字 |
| `when` | 可以只写到年或月的日期，只写年份时保存为数字 |
| `list` | 一组条目 |
| `pixels` | 逐格绘制的小图 |

`pixels` 保存为几行文字，每个字符代表一格：`#` 实心、`+` 半透明、`o` 闪烁、`.` 空白，最大 32 × 32 格，全部空白时不写入。`size` 为新建时的边长，默认 11；`color` 填写同一处颜色字段的 `key`，使用该颜色绘制：

```yaml
- { key: day, name: 颜色, kind: color }
- { key: icon, name: 图标, kind: pixels, size: 11, color: day }
```

需要排在前面时填写 `order: 1` 等数字，数值小的在前。整个文件是一个列表时，使用 `rows` 代替 `groups`：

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

友链、项目、奖项和节点也可以这样定义字段，存在 `links.form.yml` 等文件时，使用该文件代替内置的定义。

保存内容的规则：

- 内容写在 `名字.yml` 中，每项一行，空白的不写入。后台只写入该文件和新更换的图片。
- 图片放在图片文件夹的 `form/` 中，保存为网址。更换图片时使用新的文件名，避免显示缓存的旧图，发布前并排显示新旧两张图片。需要显示旧图时，在发布插件的 `publish_paths` 中加上 `public/assets/image/posts/form/*`。
- 编辑列表时只修改变更过的条目，紧邻条目上方的注释随条目移动。写成一整行 `[…]` 的列表会重新排列为每条一行。
- 列表中的字段不能命名为 `at`，后台用它记录原来的位置。
- 网站需要将这些内容视为纯文字并自行转义。
- 不常用的字段填写 `more: true`，后台收进“更多”；其中有未填写的必填项或错误时自动展开。

### 资料目录

在 `writing_data` 中放入 `desk.yml`，定义分组和顺序，没有该文件时列出全部内容：

```yaml
- group: 常改的                       # 第一组突出显示
  items:
    - sponsor                         # 表单的名称
    - words/公告                      # 只包含其中一组
    - { go: page:about, name: 关于 }  # 单页，name 为显示的名称
    - type:panel                      # 一种类型的页面，可以新建
- group: 不常改的
  fold: true                          # 默认收起
  items: [links]
```

未列出的内容归入“其他”。填写了网站中不存在的内容时，后台会提示。

每条记录对应一个完整的对象时，例如项目，在其表单中填写 `each`，与 `rows` 一起使用：

```yaml
title: 项目
each:
  key: id                             # 用于识别每条记录的字段
  page: project-{id}                  # 正文对应的单页，不存在时可以新建
  form: '{id}'                        # 同名的表单也归入该记录
  lists: { project-pages: project }   # 其他表单的列表中，保存该记录 key 的字段
rows:
  name: 项目
  fields: [{ key: id, name: id, kind: line, must: true }, { key: name, name: 名字, kind: line }]
```

后台先选择记录，再编辑其全部内容，一次发布。已归入记录的内容不再单独列出。多个文件依次写入，中途失败时，之前的文件已经发布，再次点击只发布剩余的文件。

### 特殊类型的页面

单页开头填写了 `type` 时，后台按该类型显示额外的字段，并支持停用（写入 `draft: true`）。类型定义在 `writing_data` 的 `types.yml` 中：

```yaml
- type: project                 # 以小写字母开头
  name: 项目介绍
  help: 一个项目一页
  fields:                       # 与表单的写法相同，不能包含 list 和 careful
    - { key: repo, name: 仓库, kind: url }
    - { key: order, name: 排第几, kind: number }
```

- 后台按文件中的顺序分组，组内按 `order` 从小到大排列。
- 支持新建：选择类型，填写标题和文件名（小写字母、数字、横线）。不支持删除，不再需要时停用。
- 保存草稿时不检查，查看改动和发布时才按定义检查。未定义的键保留原样。
- `title`、`description`、`type`、`draft`、`updated`、`date`、`abbrlink`、`password` 不能作为字段名。
- 没有该文件，或页面没有填写 `type` 时，只能编辑标题、简介和正文。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自行提供 `vault` 时，在 `site.toml` 中写明替代，否则启动时报错，报错中有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 一起装更好：[发布](https://github.com/eavekit/eavekit-plugin-publish)。
- 必需：能力 `vault`，由站点或其他插件提供。`seal(用途, 文字)` 加密，`open(用途, 密文)` 解密，无法解密时抛出 `ValueError`。用途为 `writing.draft`。
- 可选：能力 `content`，由发布插件提供，写法见 `files.py` 开头。没有时直接写入 `writing_folder`。该能力不提供 `listing` 时无法管理图片，不提供 `timed` 时无法定时发布，其他功能不受影响。
- 可选：站点提供 `step_up` 时，更换收款码等内容需要重新验证身份；没有时只检查权限。
- 监听事件 `publish.returned(db, 文章, {位置: (内容, 改之前的版本)})`：取消发布时，将文章放回草稿。

## 设置

| 键 | 名称 | 默认 | 说明 |
|---|---|---|---|
| `writing_folder` | 网站文件夹 | 空 | 安装了发布插件时无需填写 |
| `writing_posts` | 文章目录 | `content/posts` | |
| `writing_pages` | 单页目录 | `content/pages` | 例如“关于”“更新记录” |
| `writing_images` | 图片地址 | `assets/image/posts` | 文件存放在 `public/` 下的对应位置 |
| `writing_data` | 资料目录 | `data` | 存放友链、项目、奖项、节点和网站文字等表单的 `.yml` 文件 |
| `writing_sticky` | 置顶字段 | `sticky` | 文章元信息中的字段名，与网站保持一致；留空则不支持置顶 |
| `writing_hours` | 时区 | 8 | 与 UTC 的时差（小时），用于生成日期，-12 到 14 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `writing:edit` | 编辑文章和资料 | 站长 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /admin/posts` | `writing:edit` | 列出文章和草稿，支持搜索标题和正文 |
| `POST /admin/posts` | `writing:edit` | 新建草稿 |
| `GET /admin/posts/{pid}` | `writing:edit` | 返回一篇文章已发布的内容和草稿 |
| `POST /admin/posts/{pid}/draft` | `writing:edit` | 保存草稿，其他窗口已保存过时返回 409 |
| `POST /admin/posts/{pid}/discard` | `writing:edit` | 放弃草稿 |
| `POST /admin/posts/{pid}/images` | `writing:edit` | 为草稿添加图片 |
| `GET /admin/posts/{pid}/images/{name}` | `writing:edit` | 查看草稿中的图片 |
| `GET /admin/posts/{pid}/changes` | `writing:edit` | 查看发布前改动的行 |
| `POST /admin/posts/{pid}/publish` | `writing:edit` | 发布已查看的版本，传入 `at` 时定时发布，单位为毫秒 |
| `GET /admin/posts/{pid}/history` | `writing:edit` | 列出草稿的历史版本 |
| `GET /admin/posts/{pid}/history/{hid}` | `writing:edit` | 查看历史版本，需要恢复时将其重新保存为草稿 |
| `GET /admin/pages` | `writing:edit` | 列出单页和特殊类型。编号为 `page:文件名`，可用于上面的文章接口 |
| `POST /admin/pages` | `writing:edit` | 新建特殊类型的页面，传入 `type`、`title` 和文件名 `name`，保存为草稿。`type` 为空时只能新建 `each` 中某条记录的正文 |
| `GET /admin/images` | `writing:edit` | 列出文章中的图片、大小、使用位置和未能读取的内容 |
| `POST /admin/images/remove` | `writing:edit` | 删除未使用的图片，每次最多 100 张。有内容未能读取时不允许删除 |
| `POST /admin/images/replace` | `writing:edit` | 更换图片，格式需要一致，网址不变 |
| `GET /admin/data/{name}` | `writing:edit` | 读取一份资料 |
| `POST /admin/data/{name}` | `writing:edit` | 写入一份资料，传入 `check=1` 时只返回改动 |
| `GET /admin/desk` | `writing:edit` | 返回资料目录：分组、各项的状态和归入其他记录的内容。传入 `q` 时增加搜索结果 `found` |
| `GET /admin/forms` | `writing:edit` | 列出网站中可编辑的表单 |
| `GET /admin/forms/{name}` | `writing:edit` | 返回一份表单的字段、当前内容和图片 |
| `POST /admin/forms/{name}` | `writing:edit` | 修改表单，只传入变更的字段，空值表示移除。新图片写成 `{"new": base64}`，列表中每条传入原来的 `at`。传入 `check=1` 时只返回改动和新旧图片。更换标记为 `careful` 的内容需要最近验证过身份 |
| `GET /admin/words` | `writing:edit` | 与 `/admin/forms/words` 相同 |
| `POST /admin/words` | `writing:edit` | 与 `/admin/forms/words` 相同 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `writing_drafts` | 草稿 | 只有站长写的文章，已加密 |
| `writing_history` | 草稿的历史版本，随草稿一起删除 | 只有站长写的文章，已加密 |
| `writing_images` | 草稿中新添加的图片 | 有，站长上传的图片，没有加密 |

## 停用和移除

停用后草稿保留在数据表中，重新安装后恢复。不再使用时，先将草稿全部发布并备份，再删除这三张表。

## 升级记录

### 0.2.20

各版本的更新内容、升级方法和能否回退，见 [CHANGELOG.md](CHANGELOG.md)。

## 开发

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[测试方法](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [发版方法](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

## 许可证

[Apache-2.0](LICENSE)
