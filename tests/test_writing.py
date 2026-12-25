import threading
from datetime import datetime, timedelta, timezone

import pytest
from eavekit import Refuse
from samples import LINKS, LOCKED, OPEN, PNG, STONES, edit, publish
from sqlalchemy import select

from eavekit_writing.folder import FolderStore
from eavekit_writing.store import Draft
from eavekit_writing.yamltext import dump, edit_list, edit_map, load


class Desk:
    """站长，和他的网站文件夹。"""

    def __init__(self, client, site, root, kit):
        self.kit = kit
        self.host, self.root, self.client = site, root, client
        client.headers["x-can"] = "writing:edit"
        self.admin = client


@pytest.fixture
def desk(client, site, kit, tmp_path):
    root = tmp_path / "site"
    (root / "content/posts").mkdir(parents=True)
    (root / "data").mkdir()
    for name, text in {"content/posts/建站公告.md": OPEN, "content/posts/锁.md": LOCKED, "data/links.yml": LINKS, "data/moments.yml": STONES}.items():
        (root / name).write_bytes(text.encode())
    site.stored["writing_folder"] = str(root)
    return Desk(client, site, root, kit)


def test_images_go_with_the_post(desk):
    pid = desk.admin.post("/admin/posts", json={"title": "带图"}).json()["id"]
    url = f"/admin/posts/{pid}/images"
    used, unused = (desk.admin.post(url, content=PNG).json()["name"] for _ in range(2))
    assert desk.admin.post(url, content=PNG).json()["url"].startswith(f"/assets/image/posts/{pid}/")
    assert desk.admin.post(url, content=b"<svg onload=alert(1)>").status_code == 422
    assert desk.admin.get(f"{url}/{used}").content == PNG
    assert desk.admin.get(f"/admin/posts/8956865/images/{used}").status_code == 404
    edit(desk, pid, body=f"![图](/assets/image/posts/{pid}/{used})")
    assert publish(desk, f"/admin/posts/{pid}").status_code == 200
    folder = desk.root / "public/assets/image/posts" / pid
    assert [f.name for f in folder.iterdir()] == [used] and unused != used
    assert desk.admin.get(f"{url}/{used}").status_code == 404


def test_wrong_zone_still_writes(desk):
    desk.host.stored["writing_hours"] = 99  # 早就存着的，当没填
    assert desk.admin.post("/admin/posts", json={"title": "时区"}).status_code < 300
    with pytest.raises(Refuse):
        desk.kit.clean_setting("writing_hours", 99)


def test_changes_before_publish(desk):
    edit(desk, "lockedid", {"title": "换个名字"})
    got = desk.admin.get("/admin/posts/lockedid/changes")
    assert ["d", "title: 上锁的"] in got.json()["lines"] and ["a", "title: 换个名字"] in got.json()["lines"]
    assert "pw-9999" not in got.text
    assert desk.admin.post("/admin/posts/lockedid/publish", json={"rev": 99}).status_code == 409


def test_only_changed_lines_move(desk):
    file = desk.root / "content/posts/建站公告.md"
    assert edit(desk, "8956865", {"title": "新标题: 带冒号"}).status_code == 200
    assert file.read_text("utf-8") == OPEN  # 存草稿不动仓库
    assert publish(desk, "/admin/posts/8956865").status_code == 200
    text = file.read_text("utf-8")
    head, stamp = text.split("updated: ")
    assert head == OPEN.replace("title: 建站公告", "title: '新标题: 带冒号'").split("---\n\n#")[0]
    assert stamp.split("\n")[0] == datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    assert stamp.split("---\n", 1)[1] == "\n# 你好\n\n正文\n"
    assert desk.admin.get("/admin/posts/8956865").json()["draft"] is None


def test_new_post(desk):
    pid = desk.admin.post("/admin/posts", json={"title": "a/b: 新的?"}).json()["id"]
    assert desk.admin.get("/admin/posts").json()["items"][0]["id"] == pid  # 没发布的排最前
    assert publish(desk, f"/admin/posts/{pid}").status_code == 422
    edit(desk, pid, {"tags": ["C++", "2024", "yes"]}, "写点什么")
    path = publish(desk, f"/admin/posts/{pid}").json()["path"]
    assert path == "content/posts/a b  新的.md"
    meta = load((desk.root / path).read_text("utf-8").split("---\n")[1])
    assert meta["abbrlink"] == pid and meta["tags"] == ["C++", "2024", "yes"] and "project" not in meta


def test_two_windows(desk):
    now = desk.admin.get("/admin/posts/8956865").json()
    body = {"base": now["base"], "rev": 0, **now["live"]}
    assert desk.admin.post("/admin/posts/8956865/draft", json=body).status_code == 200
    assert desk.admin.post("/admin/posts/8956865/draft", json=body).status_code == 409


def test_repo_changed_meanwhile(desk):
    edit(desk, "8956865", body="我改的")
    file = desk.root / "content/posts/建站公告.md"
    file.write_text(OPEN + "电脑上改的\n", "utf-8")
    assert desk.admin.get("/admin/posts/8956865").json()["stale"]
    assert publish(desk, "/admin/posts/8956865").status_code == 409
    assert "电脑上改的" in file.read_text("utf-8")
    assert desk.admin.get("/admin/posts/8956865").json()["draft"]["body"] == "我改的"


def test_old_date_style(desk):
    file = desk.root / "content/posts/建站公告.md"
    file.write_text(OPEN.replace("2022-03-01 08:00:00", "2022-3-1 8:05:00"), "utf-8")
    assert desk.admin.get("/admin/posts/8956865").json()["live"]["meta"]["date"] == "2022-03-01 08:05:00"
    assert edit(desk, "8956865", {"title": "换标题"}).status_code == 200
    publish(desk, "/admin/posts/8956865")
    assert "date: 2022-3-1 8:05:00\n" in file.read_text("utf-8")  # 没改日期就不动那一行


def test_locked_post(desk):
    listed = desk.admin.get("/admin/posts").text
    assert "pw-9999" not in listed and "不能外传" not in listed
    assert desk.admin.get("/admin/posts", params={"q": "不能外传"}).json()["items"] == []
    one = desk.admin.get("/admin/posts/lockedid")
    assert one.json()["locked"] and "pw-9999" not in one.text
    edit(desk, "lockedid", body="不能外传的新正文")
    with desk.host.session() as db:
        assert "不能外传" not in str(db.execute(select(Draft.__table__)).all())
    publish(desk, "/admin/posts/lockedid")
    assert "password: pw-9999\n" in (desk.root / "content/posts/锁.md").read_text("utf-8")
    assert "不能外传" not in str(desk.host.log)


def test_data(desk):
    got = desk.admin.get("/admin/data/links").json()
    items = got["items"]
    items[1]["text"] = "改了"
    items.append({"name": "丙", "url": "https://c.com", "text": "三"})
    seen = desk.admin.post("/admin/data/links?check=1", json={"base": got["base"], "items": items}).json()["lines"]
    assert ["d", "  text: 二"] in seen and (desk.root / "data/links.yml").read_text("utf-8") == LINKS
    saved = desk.admin.post("/admin/data/links", json={"base": got["base"], "items": items})
    assert saved.status_code == 200
    assert (desk.root / "data/links.yml").read_text("utf-8") == LINKS.replace("text: 二", "text: 改了") + "\n- name: 丙\n  url: https://c.com\n  text: 三\n"
    assert desk.admin.post("/admin/data/links", json={"base": got["base"], "items": items}).status_code == 409
    painted = [{**items[0], "house": "cottage", "color": "#6f86ea"}, *items[1:]]
    assert ["a", "  house: cottage"] in desk.admin.post("/admin/data/links?check=1", json={"base": saved.json()["base"], "items": painted}).json()["lines"]
    for bad in ({"name": "x", "url": "javascript:alert(1)"}, {"name": "x", "url": "//evil.com"}, {"url": "https://a.com"}, {"name": "x", "url": "https://a.com", "more": 1}):
        assert desk.admin.post("/admin/data/links", json={"base": saved.json()["base"], "items": [bad]}).status_code == 422


def test_flow_list_keeps_style():
    items = load(STONES)
    items[0]["title"] = "开始了"
    assert edit_list(STONES, items) == STONES.replace("title: 开始,", "title: 开始了,").replace("{ date: 2022-03", "{date: 2022-03").replace("begin }", "begin}")
    assert edit_list(STONES, items[1:]) == "# 说明\n" + STONES.splitlines(True)[2]
    assert edit_list(STONES, []) == "# 说明\n[]\n"


def test_empty_list():
    """空列表是 []，网站读到空文件会出错。加第一条时把 [] 换掉，注释留着。"""
    text = "# 说明\n# - { name: 名字 }\n[]\n"
    assert edit_list(text, []) == text
    assert edit_list(text, [{"name": "甲"}]) == "# 说明\n# - { name: 名字 }\n- name: 甲\n"
    assert edit_list("", [{"name": "甲"}]) == "- name: 甲\n"


def test_awards(desk):
    file = desk.root / "data/awards.yml"
    text = """# 说明
- { date: 2026-05, group: 江苏, prize: 铜奖, name: 甲赛 }
- { date: 2025, group: 江苏, prize: 一等奖, name: 乙赛 }

- { group: 校内, prize: 银奖, name: 丙赛, url: /posts/a/, only: 时间线 }
"""
    file.write_text(text, "utf-8")

    def save(items):
        return desk.admin.post("/admin/data/awards", json={"base": desk.admin.get("/admin/data/awards").json()["base"], "items": items})

    items = desk.admin.get("/admin/data/awards").json()["items"]
    assert save(items).status_code == 200 and file.read_text("utf-8") == text
    new = {"date": "2024", "group": "江苏", "prize": "特等奖", "name": "丁赛"}
    assert save([new, *items]).status_code == 200
    assert file.read_text("utf-8") == text.replace("# 说明\n", "# 说明\n- {date: 2024, group: 江苏, prize: 特等奖, name: 丁赛}\n")
    for bad in ({"date": "去年"}, {"date": True}, {"date": 20}, {"only": "首页"}, {"group": ""}, {"score": 1}):
        assert save([{**items[0], **bad}]).status_code == 422


def test_projects_only_on_the_timeline(desk):
    text = "- id: a\n  name: 甲\n  tagline: 早年练手\n  since: 2022-07-11\n  day: '#ff9d3f'\n  night: '#ffb26b'\n  flag: 第一个项目\n  only: 时间线\n"
    (desk.root / "data/projects.yml").write_text(text, "utf-8")
    got = desk.admin.get("/admin/data/projects").json()
    assert desk.admin.post("/admin/data/projects", json=got).status_code == 200
    assert (desk.root / "data/projects.yml").read_text("utf-8") == text


def test_pixel_icon_is_not_a_comment():
    text = "- id: a\n  icon: |\n    .#.\n    ###\n\n- id: b\n  icon: |\n    #\n"
    items = load(text)
    items[0]["id"] = "c"
    assert edit_list(text, items) == text.replace("id: a", "id: c")


def test_numberish_text_is_quoted():
    for text in ("12345678", "12e45678", "0x1f", "1.5", "true", "null", "~", ""):
        assert load(dump({"a": text})) == {"a": text}
        assert dump({"a": text}).strip()[-1] in "'\""
    assert dump({"a": "2026-12-25 08:00:00"}) == "a: 2026-12-25 08:00:00\n"


def test_edit_map():
    text = "# 头\na: 1\nb:\n  - x\n# 中\nc: 'z'\n"
    assert edit_map(text, {"b": ["y"]}) == "# 头\na: 1\nb:\n  - y\n# 中\nc: 'z'\n"
    assert edit_map(text, {"b": None, "d": "new"}) == "# 头\na: 1\n# 中\nc: 'z'\nd: new\n"


def test_nowhere_to_put_posts(desk):
    desk.host.stored["writing_folder"] = ""
    assert desk.admin.get("/admin/posts").status_code == 503


def test_broken_draft_hurts_only_itself(desk):
    edit(desk, "8956865", body="改了")
    with desk.host.session() as db:
        db.get(Draft, "8956865").sealed = "坏了"
        db.commit()
    (row,) = [p for p in desk.admin.get("/admin/posts").json()["items"] if p["id"] == "8956865"]
    assert row["broken"] and desk.admin.get("/admin/posts/8956865").status_code == 500
    assert desk.admin.post("/admin/posts/8956865/discard").status_code == 200
    assert desk.admin.get("/admin/posts/8956865").json()["draft"] is None


def test_post_that_is_not_text(desk):
    (desk.root / "content/posts/乱.md").write_bytes(b"\xff\xfe")
    (row,) = [p for p in desk.admin.get("/admin/posts").json()["items"] if p.get("unread")]
    assert row["title"] == "乱.md" and row["unread"] == "不是 UTF-8 编码"
    (desk.root / "data/projects.yml").write_bytes(b"\xff\xfe")
    assert desk.admin.get("/admin/data/projects").status_code == 422 and desk.admin.get("/admin/data/other").status_code == 404


def test_folder_store_stays_inside(tmp_path):
    with pytest.raises(ValueError):
        FolderStore(tmp_path / "a", threading.Lock()).read(None, "../b")
