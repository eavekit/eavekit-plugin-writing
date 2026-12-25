"""单页、隐藏、草稿历史、图片。"""
import pytest
from samples import OPEN, PNG, edit, publish
from sqlalchemy import text, update
from test_writing import desk  # noqa: F401

from eavekit_writing.store import History, now_ms

ABOUT = "---\ntitle: 关于\ndescription: 一句话  # 注释\nupdated: 2026-01-01\n---\n\n正文\n"


@pytest.fixture
def pages(desk):  # noqa: F811
    folder = desk.root / "content/pages"
    folder.mkdir()
    (folder / "about.md").write_bytes(ABOUT.encode())
    (folder / "更新.md").write_bytes("---\ntitle: 更新记录\n---\n旧的\n".encode())
    return desk


def test_pages_like_posts(pages):
    listed = {p["id"]: p for p in pages.admin.get("/admin/pages").json()["items"]}
    assert listed.keys() == {"page:about", "page:更新"} and listed["page:about"]["updated"] == "2026-01-01"
    url = "/admin/posts/page:about"
    assert pages.admin.get(url).json()["live"]["meta"] == {"title": "关于", "description": "一句话"}
    assert edit(pages, "page:about", {"title": "关于我"}, "新正文\n").status_code == 200
    assert {p["id"]: p["edited"] for p in pages.admin.get("/admin/pages").json()["items"]} == {"page:about": True, "page:更新": False}
    assert "page:about" not in pages.admin.get("/admin/posts").text
    name = pages.admin.post(f"{url}/images", content=PNG).json()
    assert name["url"].startswith("/assets/image/posts/page-about/")
    edit(pages, "page:about", body=f"![图]({name['url']})\n")
    assert publish(pages, url).status_code == 200
    got = (pages.root / "content/pages/about.md").read_text("utf-8")
    assert "title: 关于我\ndescription: 一句话  # 注释\nupdated: 20" in got and "2026-01-01" not in got
    assert (pages.root / "public" / name["url"][1:]).read_bytes() == PNG
    edit(pages, "page:更新", body="新的\n")
    publish(pages, "/admin/posts/page:更新")
    assert (pages.root / "content/pages/更新.md").read_text("utf-8") == "---\ntitle: 更新记录\n---\n新的\n"


def test_pages_only_existing_and_only_inside(pages):
    for pid in ("page:nope", "page:..", "page:..\\\\about", "page:"):
        assert pages.admin.get(f"/admin/posts/{pid}").status_code == 404
    now = pages.admin.get("/admin/posts/page:about").json()
    meta = {**pages.admin.get("/admin/posts/8956865").json()["live"]["meta"]}
    assert pages.admin.post("/admin/posts/page:about/draft", json={"base": now["base"], "rev": 0, "meta": meta, "body": "x"}).status_code == 422
    edit(pages, "page:about", body="改了")
    (pages.root / "content/pages/about.md").unlink()
    assert publish(pages, "/admin/posts/page:about").status_code == 422
    (pages.root / "content/pages/坏.md").write_bytes(b"\xff")
    assert [p["unread"] for p in pages.admin.get("/admin/pages").json()["items"] if "unread" in p] == ["不是 UTF-8 编码"]


def test_hide_and_show(desk):  # noqa: F811
    file, url = desk.root / "content/posts/建站公告.md", "/admin/posts/8956865"
    assert desk.admin.get(url).json()["live"]["meta"]["hidden"] is False
    edit(desk, "8956865", {"hidden": True})
    assert next(p for p in desk.admin.get("/admin/posts").json()["items"] if p["id"] == "8956865")["hidden"]
    publish(desk, url)
    assert "\ndraft: true\n" in file.read_text("utf-8")
    now = desk.admin.get(url).json()
    old = {k: v for k, v in now["live"]["meta"].items() if k != "hidden"}  # 旧页面不送这一项，就不动
    assert desk.admin.post(f"{url}/draft", json={"base": now["base"], "rev": 0, "meta": old, "body": "正文二"}).status_code == 200
    publish(desk, url)
    assert "\ndraft: true\n" in file.read_text("utf-8")
    edit(desk, "8956865", {"hidden": False})
    publish(desk, url)
    assert "draft:" not in file.read_text("utf-8")
    pid = desk.admin.post("/admin/posts", json={"title": "藏着"}).json()["id"]
    edit(desk, pid, {"hidden": True}, "x")
    path = publish(desk, f"/admin/posts/{pid}").json()["path"]
    assert "draft: true" in (desk.root / path).read_text("utf-8")


def test_history(desk, monkeypatch):  # noqa: F811
    url = "/admin/posts/8956865/history"
    seen = lambda: [x["size"] for x in desk.admin.get(url).json()["items"]]
    edit(desk, "8956865", body="a" * 3000)
    assert seen() == []
    edit(desk, "8956865", body="b" * 3001)
    edit(desk, "8956865", body="c" * 3002)  # 刚留过，不再留
    assert seen() == [3000]
    edit(desk, "8956865", body="没了")  # 一下子少了大半
    assert seen() == [3002, 3000]
    top = desk.admin.get(url).json()["items"][0]
    kept = desk.admin.get(f"{url}/{top['id']}").json()
    assert kept["body"] == "c" * 3002 and kept["meta"]["title"] == "建站公告"
    assert desk.admin.get(f"/admin/posts/lockedid/history/{top['id']}").status_code == 404
    with desk.host.session() as db:
        db.execute(update(History).values(at=now_ms() - 700_000))
        db.commit()
    edit(desk, "8956865", body="又写")
    assert seen() == [2, 3002, 3000]
    monkeypatch.setattr("eavekit_writing.service.EVERY", 0)
    monkeypatch.setattr("eavekit_writing.service.KEEP", 2)
    edit(desk, "8956865", body="再写")
    assert seen() == [2, 2]
    publish(desk, "/admin/posts/8956865")
    with desk.host.session() as db:
        assert db.scalar(text("SELECT count(*) FROM writing_history")) == 0


def images(desk):  # noqa: F811
    return {x["path"].rsplit("/", 1)[1]: x for x in desk.admin.get("/admin/images").json()["items"]}


def test_images(pages):
    root = pages.root / "public/assets/image/posts"
    files = {"8956865/在用 的.png": PNG, "8956865/near.gif": b"GIF89a1", "8956865/没用.png": PNG + b"1",
             "x/draft.webp": b"RIFF0000WEBP", "x/page.jpg": b"\xff\xd8\xff1", "x/link.svg": b"<svg/>", "x/note.txt": b"1"}
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(content)
    (pages.root / "content/posts/建站公告.md").write_text(OPEN + "![](/assets/image/posts/8956865/%E5%9C%A8%E7%94%A8%20%E7%9A%84.png) ![](near.gif)\n", "utf-8")
    (pages.root / "content/pages/about.md").write_text(ABOUT + "/assets/image/posts/x/page.jpg", "utf-8")
    edit(pages, "lockedid", body="/assets/image/posts/x/draft.webp")
    got = images(pages)
    assert {k: [(u["id"], u["draft"]) for u in v["used"]] for k, v in got.items()} == {
        "在用 的.png": [("8956865", False)], "near.gif": [("8956865", False)], "没用.png": [], "draft.webp": [("lockedid", True)],
        "page.jpg": [("page:about", False)], "link.svg": []}
    one = got["没用.png"]
    assert one["url"] == "/assets/image/posts/8956865/%E6%B2%A1%E7%94%A8.png" and one["size"] == len(PNG) + 1 and one["kind"] == "png"
    remove = lambda *items, **more: pages.admin.post("/admin/images/remove", json={"items": [{"path": x["path"], "version": x["version"], **more} for x in items]}).status_code
    assert remove(one, got["draft.webp"]) == 422 and (root / "8956865/没用.png").exists()  # 有一张在用，就都不删
    assert remove(one, version="old") == 409 and remove(one, path="content/posts/锁.md") == 404
    assert remove(one, got["link.svg"]) == 200 and not (root / "8956865/没用.png").exists()
    assert "没用.png" not in images(pages) and ("image.remove", "") in pages.host.log


def test_a_missing_data_file_is_not_unread(pages):
    """网站拆掉了某一份资料：读它是没有，别的照常，删图片也不受影响。"""
    (pages.root / "data/moments.yml").unlink()
    assert pages.admin.get("/admin/data/moments").status_code == 404 and pages.admin.get("/admin/data/links").status_code == 200
    assert pages.admin.get("/admin/images").json()["unread"] == [] and pages.admin.get("/admin/posts", params={"q": "正文"}).json()["items"]


def test_unread_ones_may_be_using_it(pages, monkeypatch):
    """读不到的那几份用没用图不知道，说出是哪一份，一张都不删。"""
    root = pages.root / "public/assets/image/posts/x"
    root.mkdir(parents=True)
    for name in ("a.png", "b.png", "c.png"):
        (root / name).write_bytes(PNG)
    (pages.root / "content/posts/2024").mkdir()
    (pages.root / "content/posts/2024/a.md").write_text(OPEN + "/assets/image/posts/x/a.png", "utf-8")
    (pages.root / "data/site.yml").write_text("cover: /assets/image/posts/x/b.png\n", "utf-8")
    got = images(pages)
    assert [[u["id"] for u in got[f"{n}.png"]["used"]] for n in "abc"] == [["content/posts/2024/a.md"], ["data/site.yml"], []]
    remove = lambda: pages.admin.post("/admin/images/remove", json={"items": [{"path": got["c.png"]["path"], "version": got["c.png"]["version"]}]})
    unread = lambda: [x["title"] for x in pages.admin.get("/admin/images").json()["unread"]]
    store = type(pages.kit.plugins[-1].desk.store)
    read = store.read
    with monkeypatch.context() as m:  # 发布插件的 publish_paths 没写到它：列得出，读不到
        m.setattr(store, "read", lambda self, db, path: None if "2024" in path else read(self, db, path))
        assert unread() == ["2024/a.md"] and remove().status_code == 422 and "2024/a.md" in remove().text
    edit(pages, "lockedid", body="草稿")
    with pages.host.session() as db:
        db.execute(text("UPDATE writing_drafts SET sealed = 'x'"))
        db.commit()
    assert unread() == ["lockedid 的草稿"] and remove().status_code == 422 and (root / "c.png").exists()
    pages.admin.post("/admin/posts/lockedid/discard")
    assert unread() == [] and remove().status_code == 200


def test_replace_image(pages):
    root = pages.root / "public/assets/image/posts/x"
    root.mkdir(parents=True)
    for name, content in {"a.png": PNG, "b.jpg": b"\xff\xd8\xff1", "c.svg": b"<svg/>", "d.webp": b"RIFF0000WEBP"}.items():
        (root / name).write_bytes(content)
    got = images(pages)
    def swap(name, content, **more):
        return pages.admin.post("/admin/images/replace", params={"path": got[name]["path"], "version": got[name]["version"], **more}, content=content).status_code
    assert swap("a.png", b"RIFF0000WEBP") == 422 and swap("c.svg", b"<svg onload=x>") == 422
    assert swap("b.jpg", b"\xff\xd8\xff\xe1..Exif\0\0GPS") == 422
    block = lambda name, body: len(body).to_bytes(4, "big") + name + body + b"0000"
    start = PNG[:8] + block(b"IHDR", b"0" * 13)
    assert swap("a.png", start + block(b"eXIf", b"GPS")) == 422 and swap("a.png", start + block(b"iTXt", b"XML:com.adobe.xmp\0")) == 422
    assert swap("d.webp", b"RIFF0000WEBPVP8 " + (3).to_bytes(4, "little") + b"abc\0EXIF" + (3).to_bytes(4, "little") + b"GPS\0") == 422
    assert swap("a.png", PNG, path="data/links.yml") == 404 and swap("a.png", PNG, version="old") == 409
    assert swap("a.png", PNG + b"new") == 200 and swap("b.jpg", b"\xff\xd8\xff22") == 200
    assert (root / "a.png").read_bytes() == PNG + b"new"
    assert swap("a.png", PNG) == 409  # 刚换过，看到的已经是旧的


@pytest.mark.parametrize("can,status", [(None, 401), ("", 403)])
def test_who_may(pages, can, status):
    del pages.admin.headers["x-can"]
    head = {} if can is None else {"x-can": can}
    assert {pages.admin.get(f"/admin/{x}", headers=head).status_code for x in ("pages", "images", "posts/8956865/history", "posts/8956865/history/1")} == {status}
    assert pages.admin.post("/admin/images/remove", json={"items": [{"path": "a", "version": "b"}]}, headers=head).status_code == status
    assert pages.admin.post("/admin/images/replace?path=a&version=b", headers=head).status_code == status


def test_password_is_not_kept_in_memory(desk):  # noqa: F811
    desk.admin.get("/admin/posts")
    known = next(p for p in desk.kit.plugins if p.name == "writing").desk._known
    assert len(known) == 1 and "pw-9999" not in str(known)


def test_pin(desk):  # noqa: F811
    file, url = desk.root / "content/posts/建站公告.md", "/admin/posts/8956865"

    def listed():
        return next(p for p in desk.admin.get("/admin/posts").json()["items"] if p["id"] == "8956865")["sticky"]

    def top():
        return [line for line in file.read_text("utf-8").splitlines() if line.startswith("sticky")]

    assert desk.admin.get(url).json()["live"]["meta"]["sticky"] is False and not listed()
    edit(desk, "8956865", {"sticky": True})
    assert listed()  # 草稿里拨了，列表马上看得出
    publish(desk, url)
    assert top() == ["sticky: true"]
    edit(desk, "8956865", {"sticky": False})
    publish(desk, url)
    assert top() == [] and not listed()

    file.write_text(OPEN.replace("cover: false\n", "cover: false\nsticky: 100000000  # 一直在最上面\n"), "utf-8")
    edit(desk, "8956865", {"title": "换个标题"})
    publish(desk, url)
    assert top() == ["sticky: 100000000  # 一直在最上面"] and listed()  # 数字不改成 true
    edit(desk, "8956865", {"sticky": False})
    edit(desk, "8956865", {"sticky": True}, "关了又打开\n")
    publish(desk, url)
    assert top() == ["sticky: 100000000  # 一直在最上面"]
    now = desk.admin.get(url).json()
    old = {k: v for k, v in now["live"]["meta"].items() if k != "sticky"}  # 旧页面和旧草稿没有这一项，照网站上的
    assert desk.admin.post(f"{url}/draft", json={"base": now["base"], "rev": 0, "meta": old, "body": "正文二"}).status_code == 200
    assert desk.admin.get(url).json()["draft"]["meta"]["sticky"] is True and listed()
    publish(desk, url)
    assert top() == ["sticky: 100000000  # 一直在最上面"]
    edit(desk, "8956865", {"sticky": False})
    publish(desk, url)
    assert top() == [] and "tags:\n  - 公告   # 标签注释\n" in file.read_text("utf-8")

    for given, on in (("0", False), ("-1", False), ("false", False), ("2.5", True), ("true", True)):
        file.write_text(OPEN.replace("cover: false\n", f"sticky: {given}\n"), "utf-8")
        assert desk.admin.get(url).json()["live"]["meta"]["sticky"] is on, given
    pid = desk.admin.post("/admin/posts", json={"title": "新的置顶"}).json()["id"]
    edit(desk, pid, {"sticky": True}, "x")
    path = publish(desk, f"/admin/posts/{pid}").json()["path"]
    assert "\nsticky: true\n" in (desk.root / path).read_text("utf-8")


def test_pin_field(desk):  # noqa: F811
    file, url = desk.root / "content/posts/建站公告.md", "/admin/posts/8956865"
    desk.host.stored["writing_sticky"] = "top"
    file.write_text(OPEN.replace("cover: false\n", "sticky: 3\n"), "utf-8")
    assert desk.admin.get(url).json()["live"]["meta"]["sticky"] is False
    edit(desk, "8956865", {"sticky": True})
    publish(desk, url)
    assert "\ntop: true\n" in file.read_text("utf-8") and "\nsticky: 3\n" in file.read_text("utf-8")
    edit(desk, "8956865", body="改")
    desk.host.stored["writing_sticky"] = ""  # 网站没有置顶
    got = desk.admin.get(url).json()
    assert "sticky" not in got["live"]["meta"] and "sticky" not in got["draft"]["meta"]
    edit(desk, "8956865", {"sticky": False})
    publish(desk, url)
    assert "\ntop: true\n" in file.read_text("utf-8")
    for bad in ("title", "draft", "password", "置顶", "a: b", "#x", "a\nb"):
        desk.host.stored["writing_sticky"] = bad
        assert desk.admin.get("/admin/posts").status_code == 503 and desk.admin.get(url).status_code == 503


RESUME = """---
title: 简历
description: 一页纸
updated: 2026-01-01
prints:   # 几件东西的像素图
  晴窗: |
    ..##..
    # 不是注释
    .####.
  '屋檐: 框架': |
    ##
---

**甲乙**

做后台的。

## 开源项目

### [晴窗](https://example.com)

个人站的后台 · Python、Vue · 2026.03 至今

- 一条说明

## 竞赛

| 奖项 | 比赛 | 年份 |
|---|---|---|
| 一等奖 | 某某杯 | 2024 |
"""


def test_resume_only_moves_what_changed(pages):
    file, url = pages.root / "content/pages/resume.md", "/admin/posts/page:resume"
    file.write_text(RESUME, "utf-8")
    body = pages.admin.get(url).json()["live"]["body"]
    edit(pages, "page:resume", {"description": "两页纸"}, body.replace("一条说明", "两条说明"))
    assert publish(pages, url).status_code == 200
    got = file.read_text("utf-8")
    updated = next(line for line in got.splitlines() if line.startswith("updated: "))
    assert updated != "updated: 2026-01-01"
    assert got == RESUME.replace("updated: 2026-01-01", updated).replace("一页纸", "两页纸").replace("一条说明", "两条说明")


@pytest.mark.parametrize("text, found", [
    ("电话 13812345678", ["手机号"]), ("+86 138-1234-5678。", ["手机号"]), ("138 1234 5678", ["手机号"]), ("11010519491231002X", ["身份证号"]),
    ("110105194912310021", []), ("/img/1381234567890.png", []), ("a13812345678b", []), ("2026.03 至今，12345678901", [])])
def test_private_numbers_are_pointed_out(pages, text, found):
    (pages.root / "content/pages/resume.md").write_text(RESUME + "\n老号码 13900000000\n", "utf-8")
    edit(pages, "page:resume", body=f"{RESUME.split('---', 2)[2].lstrip()}\n老号码 13900000000\n\n{text}\n")
    assert pages.admin.get("/admin/posts/page:resume/changes").json()["private"] == found  # 原来就有的不说
    assert publish(pages, "/admin/posts/page:resume").status_code == 200  # 只提醒，不拦
