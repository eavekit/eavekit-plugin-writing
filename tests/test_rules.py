"""每个插件都要过的，一般不用改。"""

import ast
import json
import re
import tomllib
from importlib.metadata import entry_points
from pathlib import Path

from eavekit import Kit, check

from eavekit_writing import Writing

ROOT = Path(__file__).parent.parent


def test_easy_to_maintain(kit):
    assert [p for p in check.problems(kit) if not p.startswith("safe：")] == []


def test_same_version_everywhere():
    here = Writing.version
    assert tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"] == f"{here}+eave"
    assert json.loads((ROOT / "web/package.json").read_text("utf-8"))["version"] == here
    assert f"protocol: '{Writing.protocol}'" in (ROOT / "web/index.js").read_text("utf-8")


def test_changelog():
    """最新一段就是当前版本，每个版本都有更新内容、升级和回退三项。发布说明直接取这里的文字。"""
    parts = re.split(r"^## +", (ROOT / "CHANGELOG.md").read_text("utf-8"), flags=re.M)[1:]
    assert re.match(rf"{re.escape(Writing.version)} - (\d{{4}}-\d{{2}}-\d{{2}}|未发布)\n", parts[0])
    for part in parts:
        assert re.findall(r"^\*\*(.+)\*\*$", part, re.M) == ["更新内容", "升级", "回退"], part.splitlines()[0]


def test_web_package_has_every_file():
    """源码里跑测试发现不了漏掉的：用到的每个文件都要写进 files，不然装上后打不了包。页面只能引用站点给的两个包。"""
    told, used = json.loads((ROOT / "web/package.json").read_text("utf-8")), set()
    todo = [x.removeprefix("./") for x in told["exports"].values()]
    while todo:
        if (name := todo.pop()) not in used:
            used.add(name)
            code = (ROOT / "web" / name).read_text("utf-8")
            todo += re.findall(r"""['"]\./([^'"]+)['"]""", code)
            assert set(re.findall(r"""from ['"]([^.'"][^'"]*)['"]""", code)) <= {"vue", "eavekit-web", "eavekit-web/i18n.js"}
    assert {x.partition("/")[0] for x in used} == set(told["files"]) and "page.js" in used


def test_says_what_it_needs():
    """后台安装和打包时不运行代码就要读得到，所以这几样都得直接写成文字。"""
    code = ast.parse((ROOT / "eavekit_writing/__init__.py").read_text("utf-8")).body
    (body,) = [c.body for c in code if isinstance(c, ast.ClassDef) and c.name == "Writing"]
    told = {a.targets[0].id: a.value for a in body if isinstance(a, ast.Assign)}
    assert ast.literal_eval(told["project"]) == "eavekit/eavekit-plugin-writing"
    assert all(ast.literal_eval(told[k]) for k in ("depends", "suggests", "essential") if k in told)


def test_can_be_made_without_arguments():
    """以后要能在后台安装，创建时不能要参数。站点非传不可的，删掉这条，并在说明里写清楚。"""
    assert Writing().name == "writing"


def test_numbers_have_limits():
    """数字设置都要有范围，不然设置页能存下让插件出错的值。"""
    numbers = [s for s in Writing.settings if type(s.default) is int]
    assert numbers and all(s.least is not None and s.most is not None for s in numbers)


def test_can_be_found():
    """后台安装靠安装包里的入口点找到插件类。"""
    here = [e for e in entry_points(group="eavekit.plugins") if e.name == Writing.name]
    assert [e.load() for e in here] == [Writing]


def test_upgrade_twice_and_stop_twice(kit, site):
    kit.prepare()
    kit.check()
    kit.stop()
    kit.start()
    again = Kit(site, kit.plugins, replace=kit.replace)
    assert again.pending() == []
