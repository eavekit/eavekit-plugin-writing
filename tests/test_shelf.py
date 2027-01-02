"""资料的目录：分组、收在一处的、搜。"""
import pytest
from samples import publish
from test_writing import desk  # noqa: F401

FILES = {
    "projects.form.yml": """title: 项目
order: 1
each: { page: 'project-{id}', form: '{id}', lists: { extras: project } }
rows:
  name: 项目
  fields:
    - { key: id, name: id, kind: line, must: true }
    - { key: name, name: 名字, kind: line, must: true }
    - { key: day, name: 颜色, kind: color, more: true }
""",
    "projects.yml": "- { id: algo, name: 算砚, day: '#112233' }\n- { id: dawn, name: 晓刻 }\n",
    "dawn.form.yml": "title: 晓刻的页面\ngroups:\n  - group: 页面\n    fields:\n      - { key: week, name: 课表的标题, kind: line, default: 拖一下 }\n",
    "extras.form.yml": """title: 按钮和问答
groups:
  - group: 问答
    fields:
      - key: asks
        name: 问答
        kind: list
        fields: [{ key: project, name: 哪个项目, kind: line }, { key: ask, name: 问, kind: line }]
""",
    "extras.yml": "asks:\n  - { project: algo, ask: 要装什么 }\n  - { project: dawn, ask: 要注册吗 }\n",
    "words.form.yml": """- group: 公告
  fields: [{ key: on, name: 显示公告, kind: switch }, { key: notice, name: 内容, kind: long }]
- group: 小人
  fields: [{ key: man_on, name: 让他说话, kind: switch }, { key: man, name: 问好, kind: line, help: 早晚都用 }]
""",
    "words.yml": "on: true\nnotice: 搬家了\n",
    "types.yml": "- { type: panel, name: 面板 }\n",
    "desk.yml": """- group: 常改的
  items: [words/公告, projects, 'page:about', words/公告]
- group: 不常改的
  fold: true
  items: [{ go: 'type:panel', name: 小面板 }, nope]
""",
}


@pytest.fixture
def shelf(desk):  # noqa: F811
    for name, text in FILES.items():
        (desk.root / "data" / name).write_text(text, "utf-8")
    (desk.root / "content/pages").mkdir(exist_ok=True)
    for old in (desk.root / "content/pages").iterdir():
        old.unlink()
    (desk.root / "content/pages/about.md").write_text("---\ntitle: 关于\n---\n这里写着 Docker 和别的\n", "utf-8")
    (desk.root / "content/pages/project-algo.md").write_text("---\ntitle: 算砚\n---\n出题用的\n", "utf-8")
    desk.see = lambda q="": desk.admin.get("/admin/desk", params={"q": q}).json()
    desk.find = lambda q: [(x["go"], x["name"], x["lines"]) for x in desk.see(q)["found"]]
    return desk


def test_groups(shelf):
    got = shelf.see()
    first, folded, rest = got["groups"]
    assert [(x["go"], x["name"], x["note"]) for x in first["items"]] == [("words/公告", "公告", "已开启"), ("projects", "项目", "2 条"), ("page:about", "关于", "")]
    assert folded["fold"] and [(x["name"], x["note"]) for x in folded["items"]] == [("小面板", "暂无")]
    assert rest["name"] == "其他" and "words/小人" in [x["go"] for x in rest["items"]] and "found" not in got
    assert not {"dawn", "extras", "page:project-algo"} & {x["go"] for g in got["groups"] for x in g["items"]}
    assert got["inside"] == {"extras": "projects", "dawn": "projects#dawn", "page:project-algo": "projects#algo"}
    assert "nope" in got["unread"]
    assert shelf.admin.get("/admin/desk", headers={"x-can": ""}).status_code == 403


def test_without_the_file(shelf):
    (shelf.root / "data/desk.yml").unlink()
    got = shelf.see()
    assert [g["name"] for g in got["groups"]] == ["网站内容", "页面"] and got["unread"] == ""
    (shelf.root / "data/desk.yml").write_text("- { group: 甲 }\n", "utf-8")
    got = shelf.see()
    assert "desk.yml 格式错误" in got["unread"] and len(got["groups"]) == 2  # 写坏了照样能改


def test_find(shelf):
    assert shelf.find("公告")[0] == ("words/公告", "公告", ["显示公告"])
    assert shelf.find("搬家") == [("words/公告", "公告", ["内容：搬家了"])]
    assert shelf.find("docker") == [("page:about", "关于", ["这里写着 Docker 和别的"])]
    assert shelf.find("注册") == [("projects#dawn", "晓刻", ["问：要注册吗"])]
    assert shelf.find("课表") == [("projects#dawn", "晓刻", ["课表的标题"])]
    assert shelf.find("拖一下") == [("projects#dawn", "晓刻", ["课表的标题：拖一下"])]
    assert shelf.find("出题") == [("projects#algo", "算砚", ["出题用的"])]
    assert shelf.find("早晚") == [("words/小人", "小人", ["问好：早晚都用"])]
    assert shelf.find("112233") == [] and shelf.find("没有的") == []


def test_body_of_one(shelf):
    """项目的正文没有类型，只有名单里的能新建。"""
    new = lambda name: shelf.admin.post("/admin/pages", json={"type": "", "title": "晓刻", "name": name})
    assert new("project-nobody").status_code == 422
    assert new("project-dawn").status_code == 201 and new("project-algo").status_code == 422
    url = "/admin/posts/page:project-dawn"
    now = shelf.admin.get(url).json()
    assert shelf.admin.post(f"{url}/draft", json={"base": "", "rev": now["rev"], "meta": now["draft"]["meta"], "body": "你好"}).status_code == 200
    assert publish(shelf, url).status_code == 200
    assert (shelf.root / "content/pages/project-dawn.md").read_text("utf-8") == "---\ntitle: 晓刻\n---\n你好\n"
    assert shelf.see()["inside"]["page:project-dawn"] == "projects#dawn"


@pytest.mark.parametrize("bad", ["each: { key: nope }", "each: { key: day }", "each: { page: 'project' }", "each: { form: '../{id}' }"])
def test_each_written_wrong(shelf, bad):
    file = shelf.root / "data/projects.form.yml"
    file.write_text(FILES["projects.form.yml"].replace("each: { page: 'project-{id}', form: '{id}', lists: { extras: project } }", bad), "utf-8")
    assert "格式错误" in shelf.admin.get("/admin/forms/projects").json()["detail"]
    assert next(x for g in shelf.see()["groups"] for x in g["items"] if x["go"] == "projects")["note"] == "无法读取"


def test_in_english(shelf):
    """目录、报错和写错的说明能换成英文，网站自己写的名称原样显示。"""
    shelf.host.languages = ("zh-CN", "en")
    shelf.admin.headers["accept-language"] = "en"
    got = shelf.see()
    assert [(x["name"], x["note"]) for g in got["groups"][:2] for x in g["items"]] == [("公告", "On"), ("项目", "2 items"), ("关于", ""), ("小面板", "None yet")]
    assert got["groups"][2]["name"] == "Other" and got["unread"] == "desk.yml lists nope, which the site doesn't have"
    base = shelf.admin.get("/admin/forms/projects").json()["base"]
    bad = shelf.admin.post("/admin/forms/projects", json={"base": base, "values": {"rows": [{"at": 0, "day": "red"}]}})
    assert bad.status_code == 422 and bad.json()["detail"] == "项目: Item 1, 颜色: Wrong format. Example: #6f86ea"
    (shelf.root / "data/words.form.yml").write_text("- group: A\n  fields: [{ key: a, name: A, kind: line }, { key: a, name: B, kind: line }]\n", "utf-8")
    one = next(x for x in shelf.admin.get("/admin/forms").json()["items"] if x["name"] == "words")
    assert one == {"name": "words", "title": "Site text", "unread": "words.form.yml in the site repository isn't in the right format. a appears twice"}
    (shelf.root / "data/links.yml").write_text("- { name: 甲, url: https://a.com/ }\n", "utf-8")
    assert [(x["go"], x["name"]) for x in shelf.see("links")["found"]] == [("links", "Links")]  # 按看到的名称也能搜到
    assert shelf.admin.post("/admin/data/links", json={"base": "x", "items": [{"name": "a"}]}).json()["detail"] == "url isn't in the right format"
