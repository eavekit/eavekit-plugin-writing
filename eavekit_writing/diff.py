import difflib
import re


def diff(old: str, new: str) -> list[list[str]]:
    """改了哪几行：a 加，d 删，g 前后没变的，cut 中间省略。加密文章的密码不显示。"""
    out = []
    for line in list(difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=2))[2:]:
        if line.startswith("@@"):
            out += [["cut", ""]] if out else []
        else:
            text = re.sub(r"^password:.*", "password: ***", line[1:])
            out.append([{"+": "a", "-": "d"}.get(line[0], "g"), text])
    return out
