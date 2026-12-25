"""每个插件都要过的，一般不用改。"""

import json
import tomllib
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


def test_can_be_made_without_arguments():
    """以后要能在后台安装，创建时不能要参数。站点非传不可的，删掉这条，并在说明里写清楚。"""
    assert Writing().name == "writing"


def test_upgrade_twice_and_stop_twice(kit, site):
    kit.prepare()
    kit.check()
    kit.stop()
    kit.start()
    again = Kit(site, kit.plugins)
    assert again.pending() == []
