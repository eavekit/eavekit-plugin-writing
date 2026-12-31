"""特殊类型的页面，和整个文件是一个列表的表单。"""
import json

import pytest
from samples import PNG, edit, publish
from test_more import pages  # noqa: F401
from test_writing import desk  # noqa: F401

from eavekit_writing.files import Refused
from eavekit_writing.service import parse
from eavekit_writing.yamltext import load

TYPES = """- type: project
  name: 项目介绍
  help: 一个项目一页
  fields:
    - { key: repo, name: 仓库, kind: url, must: true }
    - { key: since, name: 从什么时候, kind: when }
    - { key: until, name: 到什么时候, kind: when, after: since }
    - { key: order, name: 排第几, kind: number }
    - { key: top, name: 放首页, kind: switch }
    - { key: cover, name: 头图, kind: image }
    - { key: asks, name: 常问的, kind: lines }
- type: play-ground
  name: 小游戏
"""
ALGO = """---
type: project
description: 出题工作台
repo: 'https://a.com/x'   # 仓库
since: 2025
order: 3
go:
  - { name: 上手, url: /a }
---

正文
"""
AWARDS = """title: 奖项
order: 2
rows:
  name: 奖项
  most: 4
  fields:
    - { key: date, name: 日期, kind: when }
    - { key: stage, name: 阶段, kind: pick, choices: [高中] }
    - { key: name, name: 比赛, kind: line, must: true }
"""
LIST = "# 说明\n- { date: 2026-07, group: 全国, name: 甲 }\n- { date: 2025, group: 全国, name: 乙 }   # 校赛\n\n# 省里\n- { name: 丙 }\n"


@pytest.fixture
def typed(pages):  # noqa: F811
    pages.types = pages.root / "data/types.yml"
    pages.types.write_text(TYPES, "utf-8")
    pages.file = pages.root / "content/pages/algo.md"
    pages.file.write_text(ALGO, "utf-8")
    pages.url = "/admin/posts/page:algo"
    pages.open = lambda pid="page:algo": pages.admin.get(f"/admin/posts/{pid}").json()
    pages.listed = lambda: pages.admin.get("/admin/pages").json()
    pages.fill = lambda pid="page:algo", **more: edit(pages, pid, {"fields": {**(pages.open(pid)["draft"] or pages.open(pid)["live"])["meta"]["fields"], **more}})
    pages.new = lambda **more: pages.admin.post("/admin/pages", json={"type": "project", "title": "新的", "name": "new-one", **more})
    return pages


def test_open_and_change(typed):
    got = typed.open()
    assert got["live"]["meta"] == {"title": "", "description": "出题工作台", "type": "project", "hidden": False, "fields": {
        "repo": "https://a.com/x", "since": 2025, "until": None, "order": 3, "top": None, "cover": None, "asks": None}}
    assert [f["key"] for f in got["type"]["fields"]][:2] == ["repo", "since"]
    assert typed.open("page:about")["type"] is None and "fields" not in typed.open("page:about")["live"]["meta"]
    assert typed.fill(since="2025-06", until="2025", order="12", top=True, asks=["一", "二"]).status_code == 200
    assert publish(typed, typed.url).status_code == 200
    assert typed.file.read_text("utf-8") == ALGO.replace("since: 2025", "since: 2025-06").replace("order: 3", "order: 12").replace(
        "---\n\n正文", "until: 2025\ntop: true\nasks:\n  - 一\n  - 二\n---\n\n正文")
    typed.fill(top=None, asks=[], until="", since="2025-06")
    edit(typed, "page:algo", {"title": "算砚", "hidden": True})
    publish(typed, typed.url)
    text = typed.file.read_text("utf-8")
    assert "title: 算砚\n" in text and "draft: true\n" in text and "top" not in text and "asks" not in text and "until" not in text
    assert typed.open()["live"]["meta"]["hidden"] is True
    edit(typed, "page:algo", {"hidden": False})
    publish(typed, typed.url)
    assert "draft" not in typed.file.read_text("utf-8")


@pytest.mark.parametrize("fields, why", [
    ({"repo": ""}, "仓库为必填项"), ({"repo": "javascript:1"}, "仓库：须以"), ({"since": "2025-13"}, "从什么时候：日期错误"), ({"until": "2024-12"}, "不能早于"),
    ({"order": "一"}, "排第几：须为整数"), ({"order": "1.5"}, "须为整数"), ({"cover": "https://evil.com/a.png"}, "头图：图片须位于"),
    ({"cover": "/assets/image/posts/../../a.png"}, "图片须位于"), ({"top": "是"}, "只能为启用或停用")])
def test_draft_keeps_anything_publish_does_not(typed, fields, why):
    assert typed.fill(**fields).status_code == 200
    for got in (typed.admin.get(f"{typed.url}/changes"), publish(typed, typed.url)):
        assert got.status_code == 422 and why in got.json()["detail"], got.text
    assert typed.file.read_text("utf-8") == ALGO


def test_hand_written_stays(typed):
    typed.file.write_text(ALGO.replace("order: 3", "order: 第三\ntop: { a: 1 }"), "utf-8")
    assert typed.open()["live"]["meta"]["fields"]["order"] == "第三"
    edit(typed, "page:algo", {"description": "换了"})
    assert publish(typed, typed.url).status_code == 200
    assert "order: 第三\ntop: { a: 1 }\n" in typed.file.read_text("utf-8")


def test_new_page(typed):
    for more, why in (({"type": "nope"}, "没有此页面"), ({"name": "A b"}, "小写字母"), ({"name": "../x"}, "小写字母"), ({"name": "a-"}, "小写字母"), ({"name": "algo"}, "已存在")):
        got = typed.new(**more)
        assert got.status_code == 422 and why in got.json()["detail"]
    assert typed.new().json()["id"] == "page:new-one" and typed.new().status_code == 422
    url = "/admin/posts/page:new-one"
    row = next(p for p in typed.listed()["items"] if p["id"] == "page:new-one")
    assert (row["title"], row["type"], row["published"]) == ("新的", "project", False)
    edit(typed, "page:new-one", {"type": "play-ground"}, "你好\n")  # 类型定了就不听交来的
    assert "仓库为必填项" in publish(typed, url).json()["detail"]
    image = typed.admin.post(f"{url}/images", content=PNG).json()
    typed.fill("page:new-one", repo="/a", cover=image["url"])
    if hasattr(typed.kit.plugins[-1].desk.store, "listing"):  # 草稿里挂着的也算在用
        folder = typed.root / "public/assets/image/posts/x"
        folder.mkdir(parents=True)
        (folder / "a.png").write_bytes(PNG)
        typed.fill("page:new-one", cover="/assets/image/posts/x/a.png")
        assert typed.admin.get("/admin/images").json()["items"][0]["used"]
        typed.fill("page:new-one", cover=image["url"])
    assert publish(typed, url).json()["path"] == "content/pages/new-one.md"
    assert (typed.root / "content/pages/new-one.md").read_text("utf-8") == f"---\ntitle: 新的\ntype: project\nrepo: /a\ncover: {image['url']}\n---\n你好\n"
    assert (typed.root / "public" / image["url"][1:]).read_bytes() == PNG
    assert ("page.new", "page:new-one") in typed.host.log
    (typed.root / "content/pages/new-one.md").unlink()
    assert typed.new().status_code == 201 and typed.admin.post(f"{url}/discard").status_code == 200


def test_somebody_else_took_the_name(typed):
    typed.new()
    typed.fill("page:new-one", repo="/a")
    edit(typed, "page:new-one", body="我的\n")
    file = typed.root / "content/pages/new-one.md"
    file.write_text("---\ntitle: 别人的\n---\n别人的\n", "utf-8")
    assert publish(typed, "/admin/posts/page:new-one").status_code in (409, 422) and "别人的" in file.read_text("utf-8")


def test_groups_and_order(typed):
    for name, kind, order in (("b", "project", 1), ("c", "play-ground", 9), ("d", "project", "null"), ("e", "没有的", 1)):
        (typed.root / f"content/pages/{name}.md").write_text(f"---\ntitle: {name}\ntype: {kind}\norder: {order}\n---\nx\n", "utf-8")
    got = typed.listed()
    assert [p["id"][5:] for p in got["items"]] == ["about", "e", "更新", "b", "algo", "d", "c"]
    assert [t["type"] for t in got["types"]] == ["project", "play-ground"] and got["unread"] == ""
    typed.fill(order="-1")
    assert [p["id"][5:] for p in typed.listed()["items"]][3] == "algo"
    typed.types.unlink()
    got = typed.listed()
    assert got["types"] == [] and "fields" not in typed.open()["live"]["meta"]
    assert "没有此页面类型" in publish(typed, typed.url).json()["detail"]  # 草稿里填好的不会不声不响丢掉
    assert typed.new().status_code == 422


@pytest.mark.parametrize("bad", ["a: 1", "- { type: a, name: 甲, fields: [{ key: title, name: 乙, kind: line }] }", "- { type: a, name: 甲 }\n- { type: a, name: 乙 }",
                                 "- { type: a, name: 甲, fields: [{ key: b, name: 乙, kind: image, careful: true }] }",
                                 "- { type: a, name: 甲, fields: [{ key: b, name: 乙, kind: list, fields: [{ key: c, name: 丙, kind: line }] }] }"])
def test_wrong_types_say_so(typed, bad):
    typed.types.write_text(bad, "utf-8")
    got = typed.listed()
    assert "types.yml 格式错误" in got["unread"] and len(got["items"]) == 3
    assert typed.admin.get("/admin/posts/page:about").status_code == 200 and typed.admin.get(typed.url).status_code == 422


def test_put_back_when_publishing_is_called_off(typed):
    typed.new()
    content = b"---\ntitle: \xe6\x96\xb0\ntype: project\nrepo: /a\n---\nx\n"
    with typed.host.session() as db:
        desk = typed.kit.plugins[-1].desk
        desk.drop(db, "page:new-one")
        desk.take_back(db, "page:new-one", {"content/pages/new-one.md": (content, "")})
        db.commit()
    assert typed.open("page:new-one")["draft"]["meta"]["fields"]["repo"] == "/a"
    assert publish(typed, "/admin/posts/page:new-one").status_code == 200


def test_whole_file_is_a_list(desk):  # noqa: F811
    (desk.root / "data/awards.form.yml").write_text(AWARDS, "utf-8")
    file, url = desk.root / "data/awards.yml", "/admin/forms/awards"
    file.write_text(LIST, "utf-8")
    now = desk.admin.get(url).json()
    a, b, c = now["values"]["rows"]
    assert a == {"at": 0, "date": "2026-07", "name": "甲"} and b["date"] == 2025 and now["groups"][0]["fields"][0]["key"] == "rows"

    def put(*rows, check=0):
        return desk.admin.post(url, params={"check": check}, json={"base": desk.admin.get(url).json()["base"], "values": {"rows": list(rows)}})
    assert put(a, b, c, check=1).json()["lines"] == []
    assert put(a, {**b, "date": "2025", "stage": "高中"}, c, {"name": "丁", "date": "2024"}).status_code == 200
    assert file.read_text("utf-8") == LIST.replace("name: 乙 }", "name: 乙, stage: 高中 }") + "- { date: 2024, name: 丁 }\n"
    assert put(*[{"name": str(i)} for i in range(5)]).status_code == 422 and put({"date": "2025"}).status_code == 422
    assert put().status_code == 200 and file.read_text("utf-8") == "# 说明\n[]\n"
    assert put({"name": "又来"}).status_code == 200 and "- name: 又来\n" in file.read_text("utf-8")
    file.write_text("a: 1\n", "utf-8")
    assert desk.admin.get(url).json()["odd"] == ["rows"] and put({"name": "x"}).status_code == 422


@pytest.mark.parametrize("bad", ["title: 甲\n", "title: 甲\ngroups: []\nrows: { name: 乙, fields: [{ key: a, name: 甲, kind: line }] }\n",
                                 "title: 甲\nrows: { name: 乙, fields: [{ key: at, name: 甲, kind: line }] }\n", "title: 甲\norder: x\ngroups: []\n"])
def test_wrong_whole_lists(desk, bad):  # noqa: F811
    (desk.root / "data/awards.form.yml").write_text(bad, "utf-8")
    got = desk.admin.get("/admin/forms/awards")
    assert got.status_code == 422 and "格式错误" in got.json()["detail"] and "validation error" not in got.text
    assert json.loads(desk.admin.get("/admin/forms").text)["items"][0]["unread"]


def test_who_may_make_pages(typed):
    del typed.admin.headers["x-can"]
    body = {"type": "project", "title": "甲", "name": "a"}
    assert typed.admin.post("/admin/pages", json=body).status_code == 401
    assert typed.admin.post("/admin/pages", json=body, headers={"x-can": ""}).status_code == 403


PAINTED = """title: 小图
groups:
  - group: 图
    fields:
      - { key: day, name: 颜色, kind: color }
      - { key: icon, name: 图标, kind: pixels, size: 4, color: day }
"""


def test_paint(desk):  # noqa: F811
    (desk.root / "data/art.form.yml").write_text(PAINTED, "utf-8")
    (desk.root / "data/art.yml").write_text("# 图\nday: '#112233'\n", "utf-8")
    url = "/admin/forms/art"
    got = desk.admin.get(url).json()
    assert {k: got["groups"][0]["fields"][1][k] for k in ("kind", "size", "color")} == {"kind": "pixels", "size": 4, "color": "day"}
    art = "#..o\n.++.\n.++.\no..#\n"
    assert desk.admin.post(url, json={"base": got["base"], "values": {"icon": art}}).status_code == 200
    text = (desk.root / "data/art.yml").read_text("utf-8")
    assert text.startswith("# 图\nday: '#112233'\nicon: |\n  #..o\n") and load(text)["icon"] == art
    got = desk.admin.get(url).json()
    assert got["values"]["icon"] == art and not got["odd"]
    for bad in ("#x\n..", "##\n#", "#" * 33, "\n".join("#" * 33), 5):
        assert desk.admin.post(url, json={"base": got["base"], "values": {"icon": bad}}).status_code in (400, 422), bad
    assert desk.admin.post(url, json={"base": got["base"], "values": {"icon": "..\n..\n"}}).status_code == 200  # 擦光了就是没画
    assert (desk.root / "data/art.yml").read_text("utf-8") == "# 图\nday: '#112233'\n"


@pytest.mark.parametrize("bad", ["color: nope", "color: icon", "size: 40"])
def test_wrong_paint_says_so(desk, bad):  # noqa: F811
    (desk.root / "data/art.form.yml").write_text(PAINTED.replace("size: 4, color: day", bad), "utf-8")
    assert next(x for x in desk.admin.get("/admin/forms").json()["items"] if x["name"] == "art")["unread"]


def test_broken_yaml_says_which_line():
    with pytest.raises(Refused, match="第 2 行"):
        load("a: 1\nb: { url: https://a.b/?x=1, c: ]\n")
    with pytest.raises(Refused, match="第 3 行"):
        parse("---\ntitle: 甲\nb: [1, }\n---\n正文\n")


def test_images_name_the_form(desk):  # noqa: F811
    where = desk.root / "public/assets/image/posts/form"
    where.mkdir(parents=True)
    (where / "a.png").write_bytes(PNG)
    (desk.root / "data/art.form.yml").write_text(PAINTED, "utf-8")
    (desk.root / "data/art.yml").write_text("pic: /assets/image/posts/form/a.png\n", "utf-8")
    [one] = [x for x in desk.admin.get("/admin/images").json()["items"] if x["path"].endswith("form/a.png")]
    assert [(u["id"], u["title"]) for u in one["used"]] == [("data:art", "小图")]
