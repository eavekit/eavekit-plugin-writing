# 写作 writing

## 做什么

在后台写文章，改友链、时间线、项目。文章的正本一直是网站文件夹或仓库里的 Markdown，这里只存草稿，点发布才写过去。

- 草稿自动存，两个窗口同时改不会互相盖掉。别处改过同一篇，发布前会拦下来。
- 发布时只动改过的那几行：开头信息里的注释、引号、次序都不变，另外记一笔 `updated`。
- 发布前能看改了哪几行，只发布看过的那一版。
- 草稿加密存。带 `password` 的文章只按标题搜，密码不往外给。
- 图片只收 PNG 和 WebP，前端先压缩，拍摄位置也就去掉了。

不做的：多人协作、删文章、排版预览。

## 安装和开关

需要协议 0.1，数据库用 SQLite 或 PostgreSQL 都行。

```python
kit = Kit(Site(), [Writing(), ...])
```

文章放在哪，二选一：装上发布插件，提交到 GitHub；或者填 `writing_folder`，直接写服务器上的文件夹。都没有时接口回 503。

资料自带友链、时间线、项目三种，字段在 `api.py`。网站的字段不一样，就传自己的，会换掉自带的：

```python
Writing(data={"links": ("友链", MyLink)})   # 文件名: (叫什么, pydantic 模型)
```

不要它：从清单里去掉，重启，网站不受影响。

## 依赖

要能力 `vault`，由站点或别的插件提供：`seal(用途, 文字)` 封起来，`open(用途, 密文)` 打开，打不开抛 `ValueError`。这里的用途是 `writing.draft`。

有就用的：能力 `content`，发布插件就提供它，写法在 `files.py` 开头。

听的事件：`publish.returned(db, 文章, {位置: (内容, 改之前的版本)})`，排着队的不发了，放回草稿。

另外用 PyYAML。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `writing_folder` | 网站文件夹 | 空 | 装了发布插件就不用填 |
| `writing_posts` | 文章在哪 | `content/posts` | |
| `writing_images` | 文章图片的网址 | `assets/image/posts` | 文件放在 `public/` 下面同样的位置 |
| `writing_data` | 资料在哪 | `data` | 友链、时间线、项目的 `.yml` 文件 |
| `writing_hours` | 时区 | 8 | 比世界时早几小时，写日期用 |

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
| `POST /admin/posts/{pid}/publish` | `writing:edit` | 发布看过的这一版 |
| `GET /admin/data/{name}` | `writing:edit` | 读一份资料 |
| `POST /admin/data/{name}` | `writing:edit` | 写一份资料，带 `check=1` 只看改动 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `writing_drafts` | 草稿 | 只有站长写的文章，加密 |
| `writing_images` | 草稿里新加的图片 | 有，站长上传的图，没有加密 |

## 停用和移除

草稿留在表里，重新装上就回来。不再要了，先把草稿发布完，备份，再删这两张表。

## 升级记录

### 0.1.0

第一版，没有升级步骤。原来就有这两张表的站点直接接着用，`vault` 的钥匙没换就能读出草稿。
