"""用模板建好仓库以后跑一次，把 example 换成你的插件，跑完会删掉自己。

python rename.py 短名 中文名
短名只用小写字母、数字和下划线，例如 notes。它会用在权限、设置、表和接口的名字里，发布后不能改。
"""
import re
import subprocess
import sys
from pathlib import Path

name, title = sys.argv[1:3]
if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name) or name == "example":
    sys.exit("短名只用小写字母、数字和下划线，不能还叫 example")
kind, dash = "".join(p.title() for p in name.split("_")), name.replace("_", "-")
root = Path(__file__).parent
Path(__file__).unlink()
files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True, check=True).stdout.splitlines()
for file in [root / f for f in files if not f.startswith("vendor/") and (root / f).is_file()]:
    text = file.read_text("utf-8")
    text = text.replace("eavekit-example", f"eavekit-{dash}").replace("examplePlugin", f"{kind[0].lower()}{kind[1:]}Plugin")
    file.write_text(text.replace("example", name).replace("Example", kind).replace("示例", title), "utf-8")
(root / "eavekit_example").rename(root / f"eavekit_{name}")
(root / "tests/test_example.py").rename(root / f"tests/test_{name}.py")
print(f"换好了。接着：\n  pip install --find-links vendor -e '.[dev]' && pytest\n  仓库叫 plugin-{dash}，加上标签 eavekit-plugin")
