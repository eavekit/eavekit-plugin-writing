"""一个字段能写什么：表单和特殊类型的页面共用。哪些字段由网站说，这里只管写得对不对。"""
import re
from contextlib import suppress
from datetime import date
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator

MOST = {"line": 200, "long": 2000, "lines": 100, "list": 50}
DAYS = ("date", "when")
MANY = 50  # lines 最多几句
ODD = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff]")  # 看不见的控制字，和 YAML 会当成换行的字
URL = re.compile(r"(?i:https?)://[^\s/\\][^\s\\]*|/(?!/)[^\s\\]*")
Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Help = Annotated[str, StringConstraints(max_length=300)]


class Images(Protocol):
    def url(self, value) -> str | None:
        """图片字段交来的，变成能写进文件的网址。"""


def apart(fields: list["Item"]) -> dict[str, "Item"]:
    """名字不能重，after 要指着同一处的另一个日期。"""
    out = {}
    for f in fields:
        if f.key in out:
            raise ValueError(f"{f.key} 写了两次")
        out[f.key] = f
    for f in fields:
        if f.after and not (f.kind in DAYS and f.after in out and out[f.after].kind in DAYS):
            raise ValueError(f"{f.key} 的 after 要指着另一个日期")
        if f.color and not (f.kind == "pixels" and f.color in out and out[f.color].kind == "color"):
            raise ValueError(f"{f.key} 的 color 要指着同一处的颜色字段，也只有 pixels 能写")
    return out


def inside(fields: list["Item"]) -> None:
    """列表的每一条能有哪些字段。"""
    if any(f.kind == "list" for f in fields):
        raise ValueError("list 里面不能再套 list")
    if any(f.key == "at" for f in fields):
        raise ValueError("list 里面的字段不能叫 at，后台用它记每条原来排第几，换个名字")
    apart(fields)


class Item(BaseModel):
    """一个字段。不认识的说明不管，新的网站配旧的插件照样能用。"""
    key: Key
    name: Name
    kind: Literal["line", "long", "lines", "switch", "url", "color", "date", "pick", "image", "list", "number", "when", "pixels"]
    help: Help = ""
    most: Annotated[int, Field(ge=1, le=10_000)] | None = None  # 最多几个字，lines 是每一句，list 是最多几条
    choices: list[Name] = Field([], max_length=50)
    after: Key | None = None  # 日期不能早于哪一项
    default: Any = None  # 空着时网站用什么，只拿来提示
    must: bool = False  # 不能空着
    more: bool = False  # 少用的，后台收进“更多”
    careful: bool = False  # 换成新的要重新验证身份，收款码、收款链接要写
    size: int = Field(11, ge=4, le=32)  # 像素图新画时几格见方
    color: Key | None = None  # 像素图用同一处哪个颜色字段来画
    fields: list["Item"] = Field([], max_length=20)  # list 的每一条有哪几样

    @model_validator(mode="after")
    def whole(self):
        if (self.kind == "pick") != bool(self.choices):
            raise ValueError("只有 pick 要写 choices，也必须写")
        if (self.kind == "list") != bool(self.fields):
            raise ValueError("只有 list 要写 fields，也必须写")
        inside(self.fields)
        if self.kind == "list" and self.careful:
            raise ValueError("careful 写在 list 里面的那一项上")
        self.most = (self.most or MOST[self.kind]) if self.kind in MOST else None
        return self


def _text(value, most: int, long: bool = False) -> str:
    if type(value) is not str:
        raise ValueError("要写文字")
    value = value.replace("\r\n", "\n").strip("\n") if long else value.strip()
    if ODD.search(value) or not long and re.search(r"[\n\t]", value):
        raise ValueError("内容包含不可见字符，请删除后保存" if long else "只能写一行，也不能有看不见的符号")
    if len(value) > most:
        raise ValueError(f"最多 {most} 个字，现在 {len(value)} 个")
    return value if value.strip() else ""


def _pixels(value) -> str | None:
    """像素图：一行一行的格子，# 实、+ 半透、o 会闪、. 空着。全空就是没画。"""
    if type(value) is not str:
        raise ValueError("要写成一行一行的格子")
    rows = [line.strip() for line in value.strip().split("\n")]
    if rows == [""]:
        return None
    if len(rows) > 32 or len(rows[0]) > 32 or len({len(row) for row in rows}) > 1 or not all(re.fullmatch(r"[#+o.]+", row) for row in rows):
        raise ValueError("只能用 # + o . 四种格子，每行一样长，最多 32 格见方")
    return "\n".join(rows) + "\n" if any(set(row) != {"."} for row in rows) else None


def clean(item: Item, value, images: Images):
    """整理成要写进文件的样子，空着是 None。不合要求抛 ValueError，话直接给人看。list 不走这里。"""
    if value is None:
        return None
    if item.kind == "image":
        return images.url(value)
    if item.kind == "pixels":
        return _pixels(value)
    if item.kind == "switch":
        if type(value) is not bool:
            raise ValueError("只能是开或关")
        return value
    if item.kind == "lines":
        if type(value) is not list or len(value) > MANY:
            raise ValueError(f"要写成一句一行，最多 {MANY} 句")
        return [text for one in value if (text := _text(one, item.most))] or None
    if item.kind in ("number", "when") and type(value) is int:
        value = str(value)
    text = _text(value, item.most or 500, item.kind == "long")
    if not text:
        return None
    if item.kind == "url" and not URL.fullmatch(text):
        raise ValueError("要以 https://、http:// 或一个 / 开头，中间没有空格和反斜杠")
    if item.kind == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        raise ValueError("要写成 #6f86ea 这样")
    if item.kind == "pick" and text not in item.choices:
        raise ValueError("要从列出来的里面挑")
    if item.kind == "number":
        if not re.fullmatch(r"-?\d{1,9}", text, re.ASCII):
            raise ValueError("要写整数")
        return int(text)
    if item.kind in DAYS:
        some = item.kind == "when"
        try:
            if not re.fullmatch(r"\d{4}(-\d\d(-\d\d)?)?" if some else r"\d{4}-\d\d-\d\d", text, re.ASCII):
                raise ValueError
            date.fromisoformat(text + "-01-01"[len(text) - 4:] if len(text) < 10 else text)
        except ValueError:
            raise ValueError("要写成 2026、2026-12 或 2026-12-25，而且真有这一天" if some else "要写成 2026-12-25 这样，而且真有这一天") from None
        return int(text) if len(text) == 4 else text  # 网站的 YAML 里只写年份的是数字
    return text


def keep(item: Item, old, value, images: Images):
    """整理好；和原来是一个意思的，照原来的写法，不多改一行。"""
    fresh = clean(item, value, images)
    if fresh is not None and old is not None:
        with suppress(ValueError):
            if clean(item, old, images) == fresh:
                return old
        if item.kind == "long" and isinstance(old, str) and old.endswith("\n"):
            return fresh + "\n"
    return fresh


def listed(value) -> list[dict]:
    if value is None:
        return []
    if type(value) is not list or not all(isinstance(x, dict) for x in value):
        raise ValueError("要写成一条一条的")
    return value


def in_order(fields: dict[str, Item], whole: dict) -> None:
    for item in fields.values():
        first, last = (str(x) if type(x := whole.get(key)) in (str, int) else "" for key in (item.after, item.key))
        size = min(len(first), len(last))  # 有的只写到月，比到两边都有的
        if last[:size] < first[:size]:
            raise ValueError(f"{item.name}不能早于{fields[item.after].name}")


def put(fields: dict[str, Item], old: dict, new: dict, images: Images) -> dict:
    """new 里没有的不动，是空的就去掉，表单里没写的键留着。"""
    out = dict(old)
    for key, value in new.items():
        try:
            fresh = keep(fields[key], old.get(key), value, images)
        except ValueError as e:
            raise ValueError(f"{fields[key].name}：{e}") from e
        if fresh is None:
            out.pop(key, None)
        else:
            out[key] = fresh
    for key, item in fields.items():
        if item.must and out.get(key) is None:
            raise ValueError(f"{item.name}为必填项")
    in_order(fields, out)
    return out if old else {key: out[key] for key in fields if key in out}


def put_rows(item: Item, old: list[dict], new, images: Images) -> list[dict] | None:
    """每条的 at 是它原来排第几，没有就是新加的。"""
    fields, out = {f.key: f for f in item.fields}, []
    if new is not None and len(listed(new)) > item.most:
        raise ValueError(f"最多 {item.most} 条")
    for i, row in enumerate(listed(new), 1):
        at, given = row.get("at"), {k: v for k, v in row.items() if k != "at"}
        if given.keys() - fields.keys() or at is not None and not (type(at) is int and 0 <= at < len(old)):
            raise ValueError("内容与网站不一致，请刷新后重试")
        try:
            out.append(put(fields, old[at] if at is not None else {}, given, images))
        except ValueError as e:
            raise ValueError(f"第 {i} 条的{e}") from e
        if not out[-1]:
            raise ValueError(f"第 {i} 条为空，请填写或删除")
    return out or None


def told(e: ValidationError) -> str:
    """说明写错了哪里，给站长看的一句。"""
    first = e.errors()[0]
    where, why = ".".join(map(str, first["loc"])), first["msg"].removeprefix("Value error, ")
    return f"{f'{where} 这里：' if where else ''}{why}"
