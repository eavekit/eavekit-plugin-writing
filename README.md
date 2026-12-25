<img src="docs/banner.svg" width="100%" alt="写作：一停手，草稿就存好了">

# 写作

在后台写文章，一停手草稿就存好了。文章的正本一直是网站里的 Markdown，点发布才写过去。

## 做什么

- 草稿自动存，加密。两个窗口同时改不会互相盖掉，隔十分钟留一份以前的，能翻回去。
- 发布前能看改了哪几行。只动改过的那几行，注释、引号、次序都不变。别处改过同一篇会拦下来。
- 新加的内容里像有手机号、身份证号，发布前提醒一句，发不发还是你定。
- 文章能先藏起来，也能定好什么时候发。
- 关于、更新记录这些单页，和友链、项目、奖项、时间线上的节点也能改。
- 公告、按 F12 看到的话这些网站文字，在后台改，边写边看样子。有哪些能改由网站说。
- 图片列出多大、谁在用。没人用的能删，换图网址不变。
- 新图片先压缩，拍摄位置也就去掉了。带密码的文章只按标题搜，密码不往外给。

不做的：多人协作、删文章、新建和删除单页、排版预览。

## 安装和开关

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Writing()])
```

1. 说好文章放在哪，二选一：装上发布插件，提交到 GitHub；或者填 `writing_folder`，直接写服务器上的文件夹。都没有时接口回 503。
2. 网站的文件夹和默认的不一样，改 `writing_posts`、`writing_pages`、`writing_images`、`writing_data`。

页面用现成的：`import writing from 'eavekit-writing-web/page.js'`，把 `writing(host)` 放进 `createKit` 的 `plugins`。装了插件管理的站点，在后台装上就有。它没有预览：预览要用网站自己的排版。

要协议 0.1，SQLite 或 PostgreSQL 都行。

资料自带友链、项目、奖项、节点四种，字段在 `api.py`。网站的字段不一样，就传自己的，会换掉自带的：

```python
Writing(data={"links": ("友链", MyLink)})   # 文件名: (叫什么, pydantic 模型)
```

网站文字要网站仓库里有两个文件，都在 `writing_data` 里。`words.form.yml` 说有哪些能改，后台只读它，加字段不用改插件：

```yaml
- group: 公告
  look: note            # 预览的样子：note 一条公告，console 控制台，不写就没有预览
  fields:
    - { key: notice_on, name: 显示公告, kind: switch }
    - { key: notice, name: 内容, kind: long, most: 200, help: 一两句话 }
    - { key: notice_link, name: 链接上的字, kind: line, default: 看看 }   # default 是空着时网站用的，只拿来提示
    - { key: notice_from, name: 从哪天起, kind: date }
    - { key: notice_to, name: 到哪天止, kind: date, after: notice_from }  # 不能早于那一项
```

`kind` 有 `line` 一行字、`long` 多行字、`lines` 一行一句的列表、`switch` 开关、`url`、`color`、`date`、`pick` 几选一（写 `choices`）。内容写在 `words.yml`，一项一行，空着的不写。后台只改这一个文件。网站要把它们当纯文字，自己转义。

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
- 听的事件：`publish.returned(db, 文章, {位置: (内容, 改之前的版本)})`，排着队的不发了，放回草稿。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `writing_folder` | 网站文件夹 | 空 | 装了发布插件就不用填 |
| `writing_posts` | 文章在哪 | `content/posts` | |
| `writing_pages` | 单页在哪 | `content/pages` | 关于、更新记录这些 |
| `writing_images` | 文章图片的网址 | `assets/image/posts` | 文件放在 `public/` 下面同样的位置 |
| `writing_data` | 资料在哪 | `data` | 友链、项目、奖项、节点和网站文字的 `.yml` 文件 |
| `writing_sticky` | 置顶的字段 | `sticky` | 写在文章开头，网站认哪个就填哪个，空着就没有置顶 |
| `writing_hours` | 时区 | 8 | 比世界时早几小时，写日期用，-12 到 14 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `writing:edit` | 写文章和改资料 | 站长 |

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
| `GET /admin/pages` | `writing:edit` | 单页列表，编号是 `page:文件名`，拿它去用上面文章的接口 |
| `GET /admin/images` | `writing:edit` | 文章里的图片，多大，谁在用，哪几份没读到 |
| `POST /admin/images/remove` | `writing:edit` | 删掉没人用的图，一次最多 100 张。有哪份内容没读到就先不让删 |
| `POST /admin/images/replace` | `writing:edit` | 换一张图，格式要一样，网址不变 |
| `GET /admin/data/{name}` | `writing:edit` | 读一份资料 |
| `POST /admin/data/{name}` | `writing:edit` | 写一份资料，带 `check=1` 只看改动 |
| `GET /admin/words` | `writing:edit` | 网站文字有哪些字段，现在写着什么 |
| `POST /admin/words` | `writing:edit` | 改网站文字，只送改了的，空着就是去掉，带 `check=1` 只看改动 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `writing_drafts` | 草稿 | 只有站长写的文章，加密 |
| `writing_history` | 草稿以前的样子，草稿没了就跟着删 | 只有站长写的文章，加密 |
| `writing_images` | 草稿里新加的图片 | 有，站长上传的图，没有加密 |

## 停用和移除

草稿留在表里，重新装上就回来。不再要了，先把草稿发布完，备份，再删这三张表。

## 升级记录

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
