import difflib
import re
import unicodedata

ESCAPE = re.compile(r"\\(?:x([0-9a-f]{2})|u([0-9a-f]{4})|U([0-9a-f]{8}))", re.I)
SAY = re.compile(r"""password["'\s]*[:=]""", re.I)
ALONE = re.compile(r"""[\s?#-]*(?:[&!]\S+\s+)*["']?\s*password["']?(?=\s|$)""", re.I)  # “? password”，冒号在下一行；或者忘了写冒号
KEY = re.compile(r"[^\s\-:?][^:]*:(?:\s|$)")
QUOTE = re.compile(r"""(?:^|[\s:,\[{?-])(["'])""")  # 前面是这些才算引号开头，字中间的撇号不算
NAME = re.compile(r"(?:^|[\s:,\[{])[*&]([^\s,\[\]{}]+)")
CALLED = re.compile(r"""&(\S+)\s+["']?\s*password["']?(?=\s|$)""", re.I)  # 键名也能先起个代号，再用 *k 引过来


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


def _open(line: str, quote: str) -> str:
    """这一行完了，还开着哪种引号。quote 是上一行留下来的。"""
    at = 0
    while True:
        if not quote:
            hit = QUOTE.search(line, at)
            if not hit:
                return ""
            quote, at = hit[1], hit.end()
        shut = re.compile(r'(?:[^"\\]|\\.)*"' if quote == '"' else "(?:[^']|'')*'(?!')").match(line, at)
        if not shut:
            return quote
        quote, at = "", shut.end()


def _folded(lines: list[str], i: int, end: int) -> str:
    """键名能用反斜杠折成几行，接起来再看。"""
    text = lines[i]
    while text.endswith("\\") and (i := i + 1) < end:
        text = text[:-1] + lines[i].strip()
    return text


def _hidden(text: str) -> list[str]:
    """写着密码的一行，前面加 \\0 记着，改没改过还看得出来，显示时再盖。接着的几行直接盖住。

    有 --- 围着的开头，只看那一段和正文的第一行，正文别处提到密码的照常显示。
    """
    lines = text.splitlines()
    front = bool(lines) and lines[0].lstrip("\ufeff").rstrip() == "---"
    end = next((i for i, line in enumerate(lines) if i and line.startswith("---")), len(lines)) if front else len(lines)
    first = next((i for i in range(end + 1, len(lines)) if lines[i].strip()), None)
    names: set[str] = set()  # 密码或者键名写成 *a 的，写着 &a 的那行也要盖
    while True:
        out, key, quote, found = [], None, "", set(names)
        for i, line in enumerate(lines):
            inside = i < end
            if inside and quote or key is not None and inside and _more(line, key) and not _cover(line):
                out.append("  ***" if line.strip() else line)
            elif inside and (_cover(_folded(lines, i, end)) or names & set(NAME.findall(line))) or i == first and _cover(line):
                key = line if inside else None
                out.append(f"\0{line}")
            else:
                key = None
                out.append(line)
            if inside:
                found |= set(CALLED.findall(clean(line)))
            if key is not None:
                quote = _open(line, quote)
                found |= set(NAME.findall(line))
        if found == names:
            return out
        names = found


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
