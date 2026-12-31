"""网站文字：字段由网站说，只改 words.yml。"""
import pytest
from test_writing import desk  # noqa: F401

FORM = """- group: 公告
  look: note
  fields:
    - { key: notice_on, name: 显示公告, kind: switch }
    - { key: notice, name: 内容, kind: long, most: 40 }
    - { key: notice_url, name: 点开去哪, kind: url }
    - { key: notice_link, name: 链接上的字, kind: line, most: 12, default: 看看 }
    - { key: notice_from, name: 从哪天起, kind: date }
    - { key: notice_to, name: 到哪天止, kind: date, after: notice_from }
- group: 按 F12 看到的
  look: console
  fields:
    - { key: console, name: 文字, kind: long, most: 1000 }
    - { key: hints, name: 提示, kind: lines, most: 5 }
    - { key: tint, name: 颜色, kind: color }
    - { key: face, name: 表情, kind: pick, choices: [笑, 哭] }
"""
WORDS = "# 网站上的字\nnotice_on: false\nnotice: 你好  # 一两句\n\n# 控制台\nconsole: |\n  第一行\n    %c 缩进\nother: 不归后台管\n"
URL = "/admin/words"


@pytest.fixture
def words(desk):  # noqa: F811
    (desk.root / "data/words.form.yml").write_text(FORM, "utf-8")
    (desk.root / "data/words.yml").write_text(WORDS, "utf-8")
    desk.words = lambda: (desk.root / "data/words.yml").read_text("utf-8")
    desk.put = lambda check=0, **values: desk.admin.post(URL, params={"check": check}, json={"base": desk.admin.get(URL).json()["base"], "values": values})
    return desk


def test_read_and_save(words):
    got = words.admin.get(URL).json()
    assert [g["group"] for g in got["groups"]] == ["公告", "按 F12 看到的"] and got["odd"] == []
    assert got["values"] == {"notice_on": False, "notice": "你好", "notice_url": None, "notice_link": None, "notice_from": None, "notice_to": None,
                             "console": "第一行\n  %c 缩进", "hints": None, "tint": None, "face": None}
    assert words.put(1, notice="找我 13812345678").json()["private"] == ["手机号"]
    seen = words.put(1, notice_on=True).json()
    assert ["a", "notice_on: true"] in seen["lines"] and words.words() == WORDS  # 只看不写
    assert words.put(notice_on=True, console="  /\\\n /  \\\n", hints=["一", " ", "二"], notice_from="2026-12-25").json()["queued"] is False
    assert words.words() == ("# 网站上的字\nnotice_on: true\nnotice: 你好  # 一两句\n\n# 控制台\nconsole: |2\n    /\\\n   /  \\\nother: 不归后台管\n"
                             "hints:\n  - 一\n  - 二\nnotice_from: 2026-12-25\n")
    assert words.admin.get(URL).json()["values"]["console"] == "  /\\\n /  \\"
    assert words.host.log[-1] == ("words.save", "notice_on, console, hints, notice_from")
    words.put(notice="", hints=[], console=None, notice_from="")  # 空着就是去掉
    assert words.words() == "# 网站上的字\nnotice_on: true\n\n# 控制台\nother: 不归后台管\n"


@pytest.mark.parametrize("key, value, why", [
    ("notice", "字" * 41, "内容：最多 40 个字"), ("notice", "a\x1b[31m", "不可见"), ("notice", True, "须为文字"), ("notice_link", "两\n行", "只能填写一行"),
    ("notice_on", "yes", "只能为启用或停用"), ("notice_url", "//evil.com", "开头"), ("notice_url", "javascript:alert(1)", "开头"), ("notice_url", "/\\evil.com", "开头"),
    ("notice_url", "https://a b", "开头"),
    ("notice_url", "/a\\b", "开头"), ("notice_url", "https:///a", "开头"), ("notice_from", "2026-02-30", "日期错误"), ("notice_from", "20261225", "日期错误"),
    ("hints", ["一", "一二三四五六"], "最多 5 个字"), ("hints", ["一"] * 51, "最多 50 句"), ("tint", "red", "#6f86ea"), ("face", "怒", "列表中选择"), ("other", "改掉", "没有此项")])
def test_wrong_ones_are_not_saved(words, key, value, why):
    for check in (0, 1):
        got = words.put(check, **{key: value})
        assert got.status_code == 422 and why in got.json()["detail"], got.text
    assert words.words() == WORDS


def test_dates_in_order(words):
    assert words.put(notice_from="2026-12-25", notice_to="2026-12-25").status_code == 200
    assert words.put(notice_to="2026-12-24").json()["detail"] == "到哪天止不能早于从哪天起"
    assert words.put(notice_from="2026-12-26").status_code == 422  # 只改前一项也看得出
    assert words.put(notice_from="").status_code == 200 and words.put(notice_to="2020-01-01").status_code == 200


def test_two_windows(words):
    base = words.admin.get(URL).json()["base"]
    words.put(notice="甲")
    assert words.admin.post(URL, json={"base": base, "values": {"notice": "乙"}}).status_code == 409
    assert "notice: 甲" in words.words()


def test_hand_written_and_missing(words):
    file = words.root / "data/words.yml"
    file.write_text("notice: 12\nnotice_url: //a\nface: 笑\n", "utf-8")
    got = words.admin.get(URL).json()
    assert got["odd"] == ["notice", "notice_url"] and got["values"]["face"] == "笑"
    words.put(face="哭")
    assert words.words() == "notice: 12\nnotice_url: //a\nface: 哭\n"  # 没碰的不替他改
    file.write_text("- 甲\n", "utf-8")
    assert words.admin.get(URL).status_code == 422
    file.unlink()
    assert words.put(notice="新的").status_code == 200 and words.words() == "notice: 新的\n"
    (words.root / "data/words.form.yml").unlink()
    assert words.admin.get(URL).status_code == 404 and words.admin.post(URL, json={"base": "", "values": {}}).status_code == 404


@pytest.mark.parametrize("form", ["- group: 甲\n  fields:\n    - { key: ../a, name: 甲, kind: line }\n", "- group: 甲\n  fields:\n    - { key: a, name: 甲, kind: html }\n",
                                  "- group: 甲\n  fields:\n    - { key: a, name: 甲, kind: pick }\n", "a: 1\n",
                                  "- group: 甲\n  fields:\n    - { key: a, name: 甲, kind: line }\n    - { key: a, name: 乙, kind: line }\n",
                                  "- group: 甲\n  fields:\n    - { key: a, name: 甲, kind: date, after: b }\n"])
def test_wrong_form_says_so(words, form):
    (words.root / "data/words.form.yml").write_text(form, "utf-8")
    got = words.admin.get(URL)
    assert got.status_code == 422 and "words.form.yml 格式错误" in got.json()["detail"]


def test_who_may(words):
    for can, code in ((None, 401), ("", 403)):
        words.admin.headers.pop("x-can", None)
        head = {} if can is None else {"x-can": can}
        assert words.admin.get(URL, headers=head).status_code == code
        assert words.admin.post(URL, headers=head, json={"base": "", "values": {}}).status_code == code
