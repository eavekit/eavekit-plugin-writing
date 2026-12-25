"""改 YAML 时只动该动的那几行，其余原样留着：注释、空行、引号都不变。

网站用 js-yaml 的 CORE_SCHEMA 读，日期是普通文字；这里读写都按同样的规则来。
"""
import re

import yaml

from .files import Refused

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


def load(text: str):
    try:
        return yaml.load(text, _Loader)
    except yaml.YAMLError as e:
        raise Refused("YAML 格式不对") from e


def dump(value, flow: bool = False) -> str:
    return yaml.dump(value, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=10**9, default_flow_style=flow)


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


def _spaced(block: str) -> bool:
    return any(not line.strip() for line in _tail(block).splitlines())


def edit_map(text: str, changes: dict) -> str:
    """改最外层的几个键，值为 None 表示删掉。"""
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
            out.append(("" if value is None else dump({key: value})) + _tail(block))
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


def _checked(text: str, want):
    """写完再读一遍，和想要的不一样就不交出去。"""
    if (load(text) or type(want)()) != want:
        raise Refused("写出来的内容和要改的对不上，没有保存")
    return text
