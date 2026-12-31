import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from eavekit import Refuse
from samples import LINKS, LOCKED, OPEN, PNG, STONES, edit, publish
from sqlalchemy import select

from eavekit_writing.diff import diff
from eavekit_writing.folder import FolderStore
from eavekit_writing.private import private
from eavekit_writing.store import Draft
from eavekit_writing.yamltext import dump, edit_list, edit_map, load

# 开头写 password 的各种写法，和明瓦 0.5.3 碰到会怎样：停（不生成）、加密、公开。明瓦的规则变了，跑一遍重新记
HEADS = json.loads((Path(__file__).parent / "heads.json").read_text("utf-8"))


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


@pytest.mark.parametrize("line", [
    "password: 0000", "password: 0", "password: false", "password: true", "password:", 'password: ""', "password: '  '", "password: ~", "password: 12345678",
    "password: [悄悄话]", "password: { a: 悄悄话 }", "password:\n  - 悄悄话",
    "Password: 悄悄话", "PASSWORD: 悄悄话", '"password ": 悄悄话', '" password": 悄悄话',
])
def test_any_password_is_locked(desk, line):
    file = desk.root / "content/posts/锁.md"
    file.write_text(f"---\ntitle: 上锁的\ndate: 2023-01-01 08:00:00\nabbrlink: lockedid\n{line}\n---\n不能外传的正文\n", "utf-8")
    for _ in range(2):  # 第二次走记着的
        (row,) = [p for p in desk.admin.get("/admin/posts").json()["items"] if p["id"] == "lockedid"]
        assert row["locked"] and "password" in row["warn"] and "悄悄话" not in row["warn"]
        assert desk.admin.get("/admin/posts", params={"q": "不能外传"}).json()["items"] == []
    one = desk.admin.get("/admin/posts/lockedid").json()
    assert one["locked"] and one["warn"] == row["warn"]
    was = file.read_text("utf-8")
    edit(desk, "lockedid", body="新的正文")
    assert desk.admin.get("/admin/posts/lockedid/changes").status_code == 422
    got = publish(desk, "/admin/posts/lockedid")
    assert got.status_code == 422 and "password" in got.text and "悄悄话" not in got.text and file.read_text("utf-8") == was


@pytest.mark.parametrize("wrote,saved", [
    ("password: pw-9999  # 说明", "password: 'pw-9999'  # 说明"), ("password: it's ok ok", "password: 'it''s ok ok'"),
    ('password: "0000"', 'password: "0000"'),
    ("password: |\n  第一行\n  第二行", 'password: "第一行\\n第二行\\n"'), ("password: !!str 0000", "password: '0000'"), ("password: 1e5", "password: '1e5'"),
])
def test_password_is_quoted_on_publish(desk, wrote, saved):
    file = desk.root / "content/posts/锁.md"
    file.write_text(f"---\ntitle: 上锁的\ndate: 2023-01-01 08:00:00\nabbrlink: lockedid\n{wrote}\ncover: false\n---\n正文\n", "utf-8")
    edit(desk, "lockedid", body="新的正文")
    assert not any("pw-9999" in t or "第" in t or "ok ok" in t for _, t in desk.admin.get("/admin/posts/lockedid/changes").json()["lines"])
    assert publish(desk, "/admin/posts/lockedid").status_code == 200
    text = file.read_text("utf-8")
    assert f"\n{saved}\ncover: false\n" in text and load(text.split("---")[1])["password"] == load(wrote + "\n")["password"]


def test_a_page_with_a_password_is_flagged(desk):
    (desk.root / "content/pages").mkdir(exist_ok=True)
    (desk.root / "content/pages/s.md").write_text("---\ntitle: 单页\npassword: 0000\n---\n不能外传\n", "utf-8")
    (row,) = [p for p in desk.admin.get("/admin/pages").json()["items"] if p["id"] == "page:s"]
    assert "单页不支持加密" in row["warn"] and desk.admin.get("/admin/desk", params={"q": "不能外传"}).json()["found"] == []
    edit(desk, "page:s", body="改")
    assert "单页不支持加密" in publish(desk, "/admin/posts/page:s").text


def test_diff_hides_every_way_to_write_a_password():
    for a, b in [
        ("Password: 秘密一", "Password: 秘密二"), ('"password " : 秘密一', "password: '秘密二'"), ("password:\n  - 秘密一", "password:\n- 秘密二"),
        ("password: |\n  秘密一\n\n  秘密三", "password: x"),
        ("&k password: 秘密一", "? password\n: 秘密二"), ("{ title: 甲, password: 秘密一 }", "{ title: 甲, password: 秘密二 }"),
    ]:
        lines = diff(f"title: 甲\n{a}\ntags: 乙\n", f"title: 甲\n{b}\ntags: 丙\n")
        assert "秘密" not in str(lines) and ["a", "tags: 丙"] in lines and ["d", "tags: 乙"] in lines


def test_every_way_to_write_a_password(desk):
    """明瓦会停下或加密的，这里都算加密：密码和正文哪都不出现。明瓦会停下的，这里也不让发布。"""
    file, loose = desk.root / "content/posts/锁.md", []
    for text, site in (h.values() for h in HEADS):
        file.write_bytes(text.encode())
        (row,) = [p for p in desk.admin.get("/admin/posts").json()["items"] if p["title"] in ("锁", "锁.md")]
        if row.get("unread"):
            assert "秘密" not in str(row)
            continue
        assert row["locked"] == (site != "公开"), text
        if site == "公开":
            continue
        pid = row["id"]
        one = desk.admin.get(f"/admin/posts/{pid}").json()
        assert "秘密" not in str([row, one["warn"], one["live"]["meta"]]), text
        assert desk.admin.get("/admin/posts", params={"q": "不能外传"}).json()["items"] == [], text
        edit(desk, pid, {"title": "锁二"})
        seen = desk.admin.get(f"/admin/posts/{pid}/changes")
        assert "秘密" not in seen.text and (seen.status_code == 422 or not row["warn"]), text
        if site == "停" and seen.status_code == 200:
            loose.append((text.split("\n")[0], text.split("\n")[4]))
        desk.admin.post(f"/admin/posts/{pid}/discard")
    assert loose == [("---", "password: 1e5"), ("---", "password: 0o17"), ("--- ", "password: 秘密")]  # 发布时会加上引号、去掉空格，网站就认了


def test_diff_hides_all_of_them():
    for text in (h["text"].replace("不能外传", "") for h in HEADS):
        for a, b in ((text, text.replace("秘密", "秘密改")), (text, text.replace("tags: 乙", "tags: 丙")), (text, ""), ("", text)):
            assert "秘密" not in str(diff(a, b)), text


def test_diff_follows_a_password_to_other_lines():
    """引号没关、键名折成几行、用代号引到别处的，写着密码的每一行都盖住，别的行照常。"""
    for head in (
        'password: "前\n秘密: 一\n秘密二"', "password: '前\n秘密''\n秘密: 二'", '"pass\\\n  word": 秘密', '? "pass\\\n  word"\n: 秘密',
        "x: &a 秘密\npassword: *a", "x: &k password\n*k : 秘密",
    ):
        a = f"---\ntitle: 甲\n{head}\ntags: 乙\n---\n正文\n"
        for b in (a.replace("秘密", "秘密改"), a.replace("正文", "新的"), ""):
            assert "秘密" not in str(diff(a, b)) + str(diff(b, a)), head
        assert ["a", "tags: 丙"] in diff(a, a.replace("乙", "丙")), head
    old = "---\ntitle: it's *甲* & 乙\npassword: 秘密\n---\n"
    assert ["g", "title: it's *甲* & 乙"] in diff(old, old.replace("秘密", "秘密改"))


def test_diff_leaves_the_body_alone():
    old = "---\ntitle: 甲\n---\n正文\n"
    lines = diff(old, old + "\npassword:\n\n- 电话 13800138000\n")
    assert ["a", "password:"] in lines and ["a", "- 电话 13800138000"] in lines and private(lines) == ["手机号"]


def test_a_new_line_that_looks_like_a_password_is_refused(desk):
    edit(desk, "8956865", {"description": "说明\npassword: 怎么存"})
    got = publish(desk, "/admin/posts/8956865")
    assert got.status_code == 422 and "password" in got.text


def test_yaml_that_loops_back(desk):
    (desk.root / "content/posts/绕.md").write_text("---\ntitle: 绕\ndate: 2023-01-01\nx: &a [*a]\n---\n正文\n", "utf-8")
    (row,) = [p for p in desk.admin.get("/admin/posts").json()["items"] if p["title"] == "绕"]
    assert not row["locked"]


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
    assert desk.admin.get("/admin/posts").json()["items"][0]["id"] == pid  # 未发布排最前
    assert publish(desk, f"/admin/posts/{pid}").status_code == 422
    edit(desk, pid, {"tags": ["C++", "2024", "yes"]}, "输入正文")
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
    assert "password: 'pw-9999'\n" in (desk.root / "content/posts/锁.md").read_text("utf-8")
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
