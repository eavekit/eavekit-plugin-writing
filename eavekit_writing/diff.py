import difflib
import re
import unicodedata

ESCAPE = re.compile(r"\\(?:x([0-9a-f]{2})|u([0-9a-f]{4})|U([0-9a-f]{8}))", re.I)
SAY = re.compile(r"""password["'\s]*[:=]""", re.I)
ALONE = re.compile(r"""[\s?#-]*(?:[&!]\S+\s+)*["']?\s*password["']?(?=\s|$)""", re.I)  # “? password”，冒号在下一行；或者忘了写冒号
KEY = re.compile(r"[^\s\-:?][^:]*:(?:\s|$)")


def clean(text) -> str:
    """全角的字母、看不见的字符，人眼里都是同一个字，先统一。"""
    return "".join(c for c in unicodedata.normalize("NFKC", str(text)) if unicodedata.category(c) != "Cf")


def _cover(line: str) -> str | None:
    """写着密码的一行，盖住以后的样子。没写的是 None。"""
    text = clean(ESCAPE.sub(lambda m: chr(min(int(m[1] or m[2] or m[3], 16), 0x10FFFF)), line))
    hit = SAY.search(text) or ALONE.match(text)
    return hit and f"{text[:hit.end()]} ***"


def _more(line: str, key: str) -> bool:
    """key 那一行的密码，是不是还没写完，接到了这一行。"""
    text, deep, at = line.strip(), len(line) - len(line.lstrip()), len(key) - len(key.lstrip())
    if not text or deep > at or text.startswith(":"):
        return True
    return deep == at and (text.startswith("- ") and not key.lstrip().startswith("-") or not text.startswith("- ") and not KEY.match(clean(text)))


def _hidden(text: str) -> list[str]:
    """写着密码的一行，前面加 \\0 记着，改没改过还看得出来，显示时再盖。接着的几行直接盖住。

    有 --- 围着的开头，只看那一段和正文的第一行，正文别处提到密码的照常显示。
    """
    out, key, lines = [], None, text.splitlines()
    front = bool(lines) and lines[0].lstrip("\ufeff").rstrip() == "---"
    end = next((i for i, line in enumerate(lines) if i and line.startswith("---")), len(lines)) if front else len(lines)
    first = next((i for i in range(end + 1, len(lines)) if lines[i].strip()), None)
    for i, line in enumerate(lines):
        if (i < end or i == first) and _cover(line):
            key = line if i < end else None
            out.append(f"\0{line}")
            continue
        if key is not None and not (i < end and _more(line, key)):
            key = None
        out.append("  ***" if key is not None and line.strip() else line)
    return out


def diff(old: str, new: str) -> list[list[str]]:
    """改了哪几行：a 加，d 删，g 前后没变的，cut 中间省略。加密文章的密码不显示，换了写法也认得。"""
    out = []
    for line in list(difflib.unified_diff(_hidden(old), _hidden(new), lineterm="", n=2))[2:]:
        if line.startswith("@@"):
            out += [["cut", ""]] if out else []
        else:
            text = line[1:]
            out.append([{"+": "a", "-": "d"}.get(line[0], "g"), _cover(text[1:]) or "***" if text.startswith("\0") else text])
    return out
