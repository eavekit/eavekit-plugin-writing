"""改 YAML 时只动该动的那几行，其余原样留着：注释、空行、引号都不变。

网站用 js-yaml 的 CORE_SCHEMA 读，日期是普通文字；这里读写都按同样的规则来。
"""
import json
import re
from contextlib import suppress

import yaml

from .files import Refused
from .text import T

NUMBER = re.compile(r"[-+]?(\.\d[\d_]*|\d[\d_]*(\.[\d_]*)?)([eE][-+]?\d+)?|0[xob][0-9a-fA-F_]+")

_YAML = "tag:yaml.org,2002:"
_BOOL = re.compile(r"(?:true|True|TRUE|false|False|FALSE)$")  # on、off、yes、no 都是普通文字，也能当键


def _rule(tag: str, rule: re.Pattern) -> re.Pattern:
    if tag == f"{_YAML}bool":
        return _BOOL
    return re.compile(f"(?![^:]*:)(?:{rule.pattern})", rule.flags) if tag in (f"{_YAML}int", f"{_YAML}float") else rule  # 12:30 不是六十进制的数


_RULES = {k: [(tag, _rule(tag, rule)) for tag, rule in v if tag != f"{_YAML}timestamp"] for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()}


def _text(dumper, value: str):
    # 12345678、12e45678 这样的短链接不加引号会被当成数字
    style = "'" if NUMBER.fullmatch(value) else "|" if "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


class _Loader(yaml.SafeLoader):
    yaml_implicit_resolvers = _RULES


class _Dumper(yaml.SafeDumper):
    yaml_implicit_resolvers = _RULES
    yaml_representers = {**yaml.SafeDumper.yaml_representers, str: _text}

    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def load(text: str, above: int = 0):
    """above 是这一段上面还有几行，出错时好说准是文件的第几行。"""
    try:
        return yaml.load(text, _Loader)
    except yaml.YAMLError as e:
        at = getattr(e, "problem_mark", None)
        raise Refused(T("yaml.line", line=at.line + 1 + above) if at else T("yaml.bad")) from e


def dump(value, flow: bool = False) -> str:
    text = yaml.dump(value, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=10**9, default_flow_style=flow)
    return text[:-4] if text.endswith("\n...\n") else text  # 末尾有空行的多行文字，后面会多一行表示结束的 ...


def _blocks(text: str, start: str) -> list[str]:
    """切成一段一段，每段从匹配 start 的行开始；第一段是开头的注释，可能为空。"""
    out = [""]
    for line in text.splitlines(keepends=True):
        if re.match(start, line):
            out.append("")
        out[-1] += line
    return out


def _tail(block: str) -> str:
    """一段末尾的空行和顶格注释，替换这一段时要留下。缩进的 # 可能是像素图标的内容，不算注释。"""
    return re.search(r"(?:^(?:#.*|[ \t]*)\n)*\Z", block, re.M).group()


def times(text: str, key: str) -> int:
    """最外层直接写了几遍这个键。用 << 并进来的不算。"""
    root = yaml.compose(text, _Loader)
    return sum(name.value == key for name, _ in root.value) if isinstance(root, yaml.MappingNode) else 0


def quoted(text: str, key: str) -> str:
    """把最外层这个键的文字两边加上引号，意思不变，别处不动。已经有引号的、没把握的原样留着。"""
    root = yaml.compose(text, _Loader)
    for name, value in root.value if isinstance(root, yaml.MappingNode) else []:
        if name.value != key or not isinstance(value, yaml.ScalarNode) or value.style in ("'", '"'):
            continue
        word = json.dumps(value.value, ensure_ascii=False) if "\n" in value.value else "'" + value.value.replace("'", "''") + "'"
        new = text[:value.start_mark.index] + word + ("\n" if value.style else "") + text[value.end_mark.index:]
        with suppress(yaml.YAMLError):
            if yaml.load(new, _Loader) == yaml.load(text, _Loader):
                return new
    return text


def _spaced(block: str) -> bool:
    return any(not line.strip() for line in _tail(block).splitlines())


def _one_line(item: dict, like: str) -> str:
    """写成一行，花括号里留不留空格照着 like。"""
    new = dump(item, True).rstrip("\n")
    return f"{{ {new[1:-1]} }}" if like.lstrip(" -").startswith("{ ") else new


def _edit_flow(text: str, item: dict) -> str:
    """改写成一行的那种，后面的注释留着。"""
    node = yaml.compose(text, _Loader).value[0]
    return text[:node.start_mark.index] + _one_line(item, text) + text[node.end_mark.index:]


def _edit_row(text: str, indent: int, old: dict, item: dict) -> str:
    """改列表里的一条，只动变了的那几项。text 从 - 那一行开始。"""
    if item == old:
        return text
    if re.match(r" *- *\{", text):
        return _edit_flow(text, item)
    lines = text.split("\n")
    lines[0] = " " * indent + lines[0][indent:]
    inner = "\n".join(line[min(indent, len(line) - len(line.lstrip(" "))):] for line in lines)
    changes = {k: item.get(k) for k in [*old, *item] if k not in item or k not in old or item[k] != old[k]}
    new = "\n".join(line and " " * indent + line for line in edit_map(inner, changes).split("\n"))
    dash = text.index("-")
    return text[:dash + 1] + new[dash + 1:]


def _edit_rows(block: str, items: list[dict], origins: list[int | None]) -> str | None:
    """改一个键下面的列表，没变的条目原样搬过去。origins 是每条原来排第几，新加的是 None。写法特别、没把握的返回 None。

    紧挨在一条上面的注释跟着那条走。
    """
    [(key, old)] = load(block).items()
    node = yaml.compose(block, _Loader).value[0][1]
    if not items or not old or not isinstance(node, yaml.SequenceNode) or node.flow_style:
        return None
    end = _tail(block)
    body = block[:len(block) - len(end)]
    starts = [body.rfind("\n", 0, n.start_mark.index) + 1 for n in node.value]
    dashes = {re.match(r" *(?:- +)?", body[at:]).group().find("-") for at in starts}
    if len(dashes) != 1 or -1 in dashes or not body.endswith("\n"):
        return None
    dash, lead = dashes.pop(), []
    # 比 - 缩进更深的 # 可能是像素图标，不算注释
    for at, start in enumerate(starts):
        lead.append(re.search(rf"(?:^ {{0,{dash}}}#.*\n)*\Z", body[starts[at - 1] if at else body.index("\n") + 1:start], re.M).group())
    if not any(lead[1:]):
        lead[0] = ""  # 只有第一条上面有，说的是整个列表
    cuts = [start - len(above) for start, above in zip(starts, lead, strict=True)] + [len(body)]
    rows = [body[a:b] for a, b in zip(cuts, cuts[1:], strict=False)]
    gap = len(rows) > 1 and all(row.endswith("\n\n") for row in rows[:-1])
    flow, out = all(n.flow_style for n in node.value), []
    for item, at in zip(items, origins, strict=True):
        if at is None:
            new = f"- {_one_line(item, rows[-1][len(lead[-1]):])}\n" if flow else dump([item])
            out.append("".join(" " * dash + line if line.strip() else line for line in new.splitlines(keepends=True)))
        else:
            above = len(lead[at])
            out.append(lead[at] + _edit_row(rows[at][above:], node.value[at].start_mark.column, old[at], item))
    if gap:
        out = [row if row.endswith("\n\n") else row + "\n" for row in out]
    out[-1] = out[-1].rstrip("\n") + "\n"
    new = body[:cuts[0]] + "".join(out) + end
    return new if load(new) == {key: items} else None


def _edit_value(block: str, key: str, value, origins: list[int | None] | None) -> str:
    if origins is not None and value:
        try:
            if new := _edit_rows(block, value, origins):
                return new
        except (Refused, yaml.YAMLError):  # 改不成就整个列表重写
            pass
    new, end = dump({key: value}), _tail(block)
    return new + (end if load(new + end) == {key: value} else end.lstrip("\n"))  # 末尾空行也算内容的多行文字，后面不能再接空行


def edit_map(text: str, changes: dict, origins: dict[str, list[int | None]] | None = None) -> str:
    """改最外层的几个键，值为 None 表示删掉。

    origins 说列表的每一条原来排第几，新加的写 None；给了就只动变了的那几条。
    """
    want = {**(load(text) or {}), **changes}
    want = {k: v for k, v in want.items() if v is not None or k not in changes}
    blocks, left = _blocks(text, r"[^\s#\-][^:]*:"), dict(changes)
    out = [blocks[0]]
    for block in blocks[1:]:
        key = next(iter(load(block)))
        if key not in left:
            out.append(block)
            continue
        value = left.pop(key)
        if value == load(block)[key]:
            out.append(block)
        else:
            out.append(_tail(block) if value is None else _edit_value(block, key, value, (origins or {}).get(key)))
    body = "".join(out)
    more = {k: v for k, v in left.items() if v is not None}
    return _checked(body + ("\n" if body and not body.endswith("\n") else "") + (dump(more) if more else ""), want)


def edit_list(text: str, items: list[dict]) -> str:
    """换成新的列表。没变的条目连同它后面的注释一起原样搬过去，顺序可以变。"""
    if (load(text) or []) == items:
        return text
    blocks = _blocks(text if text.endswith("\n") or not text else text + "\n", r"- ")
    blocks[0] = re.sub(r"^\[\s*\][ \t]*(#.*)?\n", "", blocks[0], flags=re.M)  # 空列表写成 []，加第一条时去掉
    old = [(load(b)[0], b) for b in blocks[1:]]
    flow = bool(old) and all(b.startswith("- {") for _, b in old)
    gap = "\n" if old and not flow and _spaced(old[0][1]) else ""
    left, out = list(old), []
    for at, item in enumerate(items):
        same = next((pair for pair in left if pair[0] == item), None)
        if same:
            left.remove(same)
            out.append(same[1])
            continue
        tail = gap
        if at < len(old) and old[at] in left and old[at][0] not in items:  # 原地改的，留下后面的注释
            tail = _tail(old[at][1])
            left.remove(old[at])
        out.append((f"- {dump(item, True)}" if flow else dump([item])) + tail)
    if gap:  # 条目之间都空一行，最后一条后面不留
        out = [b if _spaced(b) or at == len(out) - 1 else b + "\n" for at, b in enumerate(out)]
        out[-1:] = [out[-1].rstrip("\n") + "\n"] if out else []
    return _checked(blocks[0] + ("".join(out) or "[]\n"), items)


def edit_rows(text: str, items: list[dict], origins: list[int | None]) -> str:
    """整个文件是一个列表的，只动变了的那几条。origins 和 edit_map 的一样。"""
    if (load(text) or []) == items:
        return text
    head = "rows:\n"
    try:
        if new := _edit_rows(head + (text if text.endswith("\n") else text + "\n"), items, origins):
            return _checked(new.removeprefix(head), items)
    except (Refused, yaml.YAMLError, ValueError):
        pass
    return edit_list(text, items)


def _checked(text: str, want):
    """写完再读一遍，和想要的不一样就不交出去。"""
    if (load(text) or type(want)()) != want:
        raise Refused(T("yaml.differs"))
    return text
