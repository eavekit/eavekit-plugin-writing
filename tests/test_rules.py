"""每个插件都要过的，一般不用改。"""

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


def test_web_package_has_every_file():
    """源码里跑测试发现不了漏掉的：index.js 用到的每个文件都要写进 files，不然装上后打不了包。"""
    todo, used = ["index.js"], set()
    while todo:
        name = todo.pop()
        if name not in used:
            used.add(name)
            todo += re.findall(r"""['"]\./([^'"]+)['"]""", (ROOT / "web" / name).read_text("utf-8"))
    assert used <= set(json.loads((ROOT / "web/package.json").read_text("utf-8"))["files"])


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
    again = Kit(site, kit.plugins)
    assert again.pending() == []
