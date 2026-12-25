"""表单：列表、图片，换收款码要重新验证身份。"""
import base64

import pytest
from fastapi import HTTPException
from samples import PNG
from test_writing import desk  # noqa: F401

from eavekit_writing.yamltext import edit_map, load

FORM = """title: 赞助
groups:
  - group: 总的
    fields:
      - { key: on, name: 开着, kind: switch }
      - { key: note, name: 说明, kind: long, must: true }
      - { key: cover, name: 头图, kind: image }
  - group: 渠道
    fields:
      - key: ways
        name: 收款渠道
        kind: list
        most: 3
        fields:
          - { key: name, name: 名字, kind: line, most: 6, must: true }
          - { key: on, name: 显示, kind: switch }
          - { key: image, name: 收款码, kind: image, careful: true }
          - { key: url, name: 链接, kind: url, careful: true }
          - { key: from, name: 从哪天起, kind: date }
          - { key: to, name: 到哪天止, kind: date, after: from }
"""
DATA = """# 赞助页
on: true
note: 钱用在服务器上   # 一句话
ways:
  - name: 支付宝
    on: true
    image: /assets/image/posts/form/ali.png
    ink: 4   # 网站自己用的
  - name: 微信
    image: /assets/image/posts/form/wx.png
"""
URL = "/admin/forms/sponsor"
OLD, NEW = PNG + b"old", PNG + b"new"


def b64(content):
    return {"new": base64.b64encode(content).decode()}


@pytest.fixture
def money(desk, monkeypatch):  # noqa: F811
    (desk.root / "data/sponsor.form.yml").write_text(FORM, "utf-8")
    (desk.root / "data/sponsor.yml").write_text(DATA, "utf-8")
    desk.images = desk.root / "public/assets/image/posts/form"
    desk.images.mkdir(parents=True)
    for name in ("ali", "wx"):
        (desk.images / f"{name}.png").write_bytes(OLD)
    desk.asked, desk.fine = [], True

    def step_up(db, request, user, what):
        desk.asked.append(what)
        if not desk.fine:
            raise HTTPException(428, "要再验证一次身份")

    monkeypatch.setattr(type(desk.host), "capabilities", frozenset({"step_up"}), raising=False)
    monkeypatch.setattr(desk.host, "step_up", step_up, raising=False)
    desk.now = lambda: desk.admin.get(URL).json()
    desk.text = lambda: (desk.root / "data/sponsor.yml").read_text("utf-8")
    desk.put = lambda check=0, **values: desk.admin.post(URL, params={"check": check}, json={"base": desk.now()["base"], "values": values})
    return desk


def test_which_forms(money):
    (money.root / "data/words.form.yml").write_text("- group: 公告\n  fields:\n    - { key: a, name: 甲, kind: line }\n", "utf-8")
    (money.root / "data/bad.form.yml").write_text("title: 坏的\ngroups:\n  - { group: 甲 }\n", "utf-8")
    (money.root / "data/links.form.yml").write_text(FORM, "utf-8")  # 友链有自己的编辑页
    got = money.admin.get("/admin/forms").json()["items"]
    assert [(x["name"], x["title"], bool(x["unread"])) for x in got] == [("words", "网站文字", False), ("bad", "bad", True), ("sponsor", "赞助", False)]
    for name in ("links", "nope", "words.form", "..%2Fsite", "Sponsor"):
        assert money.admin.get(f"/admin/forms/{name}").status_code == 404
    assert money.admin.get(URL).json()["pictures"]["/assets/image/posts/form/ali.png"] == "data:image/png;base64," + base64.b64encode(OLD).decode()


def test_order_add_remove(money):
    ali, wx = money.now()["values"]["ways"]
    assert (ali["at"], ali["name"], wx["at"]) == (0, "支付宝", 1) and "ink" not in ali
    assert money.put(ways=[wx, {**ali, "on": False}, {"name": "银行", "on": True}]).status_code == 200
    assert money.asked == []  # 没换码就不用验证
    assert money.text() == """# 赞助页
on: true
note: 钱用在服务器上   # 一句话
ways:
  - name: 微信
    image: /assets/image/posts/form/wx.png
  - name: 支付宝
    on: false
    image: /assets/image/posts/form/ali.png
    ink: 4
  - name: 银行
    on: true
"""
    money.put(ways=[])
    assert "ways" not in money.text() and money.host.log[-1] == ("form.save", "sponsor")


def test_new_code_needs_a_fresh_check(money):
    ali, wx = money.now()["values"]["ways"]
    ways = [{**ali, "image": b64(NEW)}, wx]
    seen = money.put(1, ways=ways).json()
    assert seen["careful"] == ["支付宝的收款码"] and money.asked == []
    data = "data:image/png;base64,"
    assert seen["images"] == [{"name": "支付宝的收款码", "had": True, "old": data + base64.b64encode(OLD).decode(), "new": data + base64.b64encode(NEW).decode()}]
    money.fine = False
    assert money.put(ways=ways).status_code == 428 and money.text() == DATA and len(list(money.images.iterdir())) == 2
    money.fine = True
    assert money.put(ways=ways).status_code == 200 and money.asked == ["换支付宝的收款码"] * 2
    (fresh,) = [f for f in money.images.iterdir() if f.name.startswith("sponsor-")]
    assert fresh.read_bytes() == NEW and f"image: /assets/image/posts/form/{fresh.name}\n" in money.text()
    assert (money.images / "ali.png").read_bytes() == OLD  # 旧图留着，没人用了可以在图片那一栏删
    ali, wx = money.now()["values"]["ways"]
    money.asked.clear()
    money.fine = False
    for sly in ([{**ali, "image": wx["image"]}, wx], [{**ali, "url": "https://pay.example.com"}, wx], [ali, wx, {"name": "新的", "image": b64(NEW + b"2")}],
                [ali, {**ali, "at": 1, "url": "/x"}]):
        assert money.put(ways=sly).status_code == 428
    assert money.put(ways=[{**ali, "image": None}, wx]).status_code == 200  # 去掉不用


def test_code_cannot_be_swapped_elsewhere(money):
    path = "public/assets/image/posts/form/ali.png"
    mark = next(x for x in money.admin.get("/admin/images").json()["items"] if x["path"] == path)
    assert mark["used"]
    got = money.admin.post("/admin/images/replace", params={"path": path, "version": mark["version"]}, content=NEW)
    assert got.status_code == 422 and (money.images / "ali.png").read_bytes() == OLD
    assert money.admin.post("/admin/images/remove", json={"items": [{"path": path, "version": mark["version"]}]}).status_code == 422


@pytest.mark.parametrize("change, why", [
    ({"image": {"new": "不是"}}, "没传完整"), ({"image": {"new": "AAAA", "x": "1"}}, "没传完整"), ({"image": b64(b"<svg onload=alert(1)>")}, "只收 PNG"),
    ({"image": b64(PNG + b"x" * 800_000)}, "太大"), ({"image": "/assets/image/posts/form/../a.png"}, "图片要放在"), ({"image": "https://evil.com/a.png"}, "图片要放在"),
    ({"image": 1}, "网址"), ({"url": "javascript:alert(1)"}, "开头"), ({"name": ""}, "名字要填"), ({"name": "一二三四五六七"}, "最多 6 个字"),
    ({"ink": 5}, "对不上"), ({"at": 9}, "对不上"),
    ({"at": True}, "对不上"), ({"from": "2026-12-25", "to": "2026-12-24"}, "不能早于")])
def test_wrong_rows(money, change, why):
    ali, wx = money.now()["values"]["ways"]
    got = money.put(ways=[wx, {**ali, **change}])
    assert got.status_code == 422 and why in got.json()["detail"], got.text
    assert money.text() == DATA and len(list(money.images.iterdir())) == 2


def test_limits_and_whole_values(money):
    assert "最多 3 条" in money.put(ways=[{"name": "甲"}] * 4).json()["detail"]
    assert money.put(ways=[{}]).json()["detail"] == "收款渠道：第 1 条的名字要填"
    assert money.put(ways="甲").status_code == 422 and money.put(note="").status_code == 422
    assert money.put(cover=b64(NEW)).status_code == 200 and money.asked == []  # 没标 careful 的图不用验证


def test_hand_written_rows(money):
    file = money.root / "data/sponsor.yml"
    file.write_text("ways:\n  - name: 支付宝\n    image: /elsewhere/a.png\n    on: 是\n", "utf-8")
    got = money.now()
    assert got["odd"] == ["ways.0.on", "ways.0.image"] and got["values"]["ways"] == [{"at": 0, "name": "支付宝"}]
    assert money.put(ways=[{"at": 0, "name": "改名"}]).status_code == 200
    assert file.read_text("utf-8") == "ways:\n  - name: 改名\n    image: /elsewhere/a.png\n    on: 是\n"  # 没碰的不替他改
    file.write_text("ways: 甲\n", "utf-8")
    assert money.now()["odd"] == ["ways"] and money.put(ways=[{"name": "乙"}]).status_code == 422


def test_without_step_up(money, monkeypatch):
    monkeypatch.setattr(type(money.host), "capabilities", frozenset(), raising=False)
    assert money.put(ways=[{"name": "甲", "url": "/a"}]).status_code == 200 and money.asked == []


@pytest.mark.parametrize("bad", ["fields: []", "fields: [{ key: a, name: 甲, kind: list, fields: [{ key: b, name: 乙, kind: line }] }]",
                                 "careful: true, fields: [{ key: b, name: 乙, kind: line }]", "fields: [{ key: b, name: 乙, kind: line }, { key: b, name: 丙, kind: line }]"])
def test_wrong_lists(money, bad):
    (money.root / "data/sponsor.form.yml").write_text(f"title: 甲\ngroups:\n  - group: 乙\n    fields:\n      - {{ key: a, name: 甲, kind: list, {bad} }}\n", "utf-8")
    assert "写得不对" in money.admin.get(URL).json()["detail"]


def test_yaml_reads_like_the_website():
    assert load("on: yes\noff: 12:30\nno: 1.5\nyes: true\n") == {"on": "yes", "off": "12:30", "no": 1.5, "yes": True}
    assert edit_map("on: true\n", {"on": False, "say": "no", "at": "12:30"}) == "on: false\nsay: no\nat: 12:30\n"
