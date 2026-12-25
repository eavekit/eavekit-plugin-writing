"""几篇编的文章，写作、发布、告警的测试都用。"""
OPEN = """---
title: 建站公告
cover: false
tags:
  - 公告   # 标签注释
  - 网站
categories: 杂谈
abbrlink: '8956865'
date: 2022-03-01 08:00:00
---

# 你好

正文
"""
LOCKED = "---\ntitle: 上锁的\ndate: 2023-01-01 08:00:00\nabbrlink: lockedid\npassword: pw-9999\n---\n不能外传的正文\n"
LINKS = "# 友链。说明\n- name: 甲\n  url: https://a.com/\n  text: '一句: 话'\n\n# 乙的注释\n- name: 乙\n  url: https://b.com\n  text: 二\n"
STONES = "# 说明\n- { date: 2022-03, kind: 比赛, title: 开始, url: /posts/a/, mark: begin }\n- { date: 2022-07-11, kind: 项目, title: 生命游戏, color: ['#ff9d3f', '#ffb26b'] }\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 20


def edit(desk, pid, meta=None, body=None):
    now = desk.admin.get(f"/admin/posts/{pid}").json()
    kept = now["draft"] or now["live"]
    new = {"meta": {**kept["meta"], **(meta or {})}, "body": kept["body"] if body is None else body}
    return desk.admin.post(f"/admin/posts/{pid}/draft", json={"base": now["base"], "rev": now["rev"], **new})


def publish(desk, url):
    return desk.admin.post(f"{url}/publish", json={"rev": desk.admin.get(url).json()["rev"]})
