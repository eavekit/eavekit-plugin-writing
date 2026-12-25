"""后台的表单：网站文字、赞助这些。有哪些字段由网站仓库里的 名字.form.yml 说，内容写在 名字.yml。

后台只写 名字.yml，和新换上的图片。图片的文件名由后台起，写不到别处。
"""
import base64
import binascii
import re
from collections.abc import Callable
from datetime import date
from hashlib import sha256
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy.orm import Session

from .diff import diff
from .files import Changed, Missing, Refused, version
from .pictures import FORMS, kind_of
from .private import private
from .yamltext import edit_map, load

NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
FORM = ".form.yml"
TITLES = {"words": "网站文字"}  # 第一份没写标题
MOST = {"line": 200, "long": 2000, "lines": 100, "list": 50}
MANY = 50  # lines 最多几句
ONE, ALL = 800_000, 2_400_000  # 一张新图、一次的新图最多多大
ODD = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff]")  # 看不见的控制字，和 YAML 会当成换行的字
URL = re.compile(r"(?i:https?)://[^\s/\\][^\s\\]*|/(?!/)[^\s\\]*")
Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Help = Annotated[str, StringConstraints(max_length=300)]


def _apart(fields: list["Item"]) -> dict[str, "Item"]:
    """名字不能重，after 要指着同一处的另一个日期。"""
    out = {}
    for f in fields:
        if f.key in out:
            raise ValueError(f"{f.key} 写了两次")
        out[f.key] = f
    for f in fields:
        if f.after and (f.kind, f.after in out and out[f.after].kind) != ("date", "date"):
            raise ValueError(f"{f.key} 的 after 要指着另一个日期")
    return out


class Item(BaseModel):
    """一个字段。不认识的说明不管，新的网站配旧的插件照样能用。"""
    key: Key
    name: Name
    kind: Literal["line", "long", "lines", "switch", "url", "color", "date", "pick", "image", "list"]
    help: Help = ""
    most: Annotated[int, Field(ge=1, le=10_000)] | None = None  # 最多几个字，lines 是每一句，list 是最多几条
    choices: list[Name] = Field([], max_length=50)
    after: Key | None = None  # 日期不能早于哪一项
    default: Any = None  # 空着时网站用什么，只拿来提示
    must: bool = False  # 不能空着
    careful: bool = False  # 换成新的要重新验证身份，收款码、收款链接要写
    fields: list["Item"] = Field([], max_length=20)  # list 的每一条有哪几样

    @model_validator(mode="after")
    def whole(self):
        if (self.kind == "pick") != bool(self.choices):
            raise ValueError("只有 pick 要写 choices，也必须写")
        if (self.kind == "list") != bool(self.fields):
            raise ValueError("只有 list 要写 fields，也必须写")
        if any(f.kind == "list" for f in self.fields):
            raise ValueError("list 里面不能再套 list")
        if any(f.key == "at" for f in self.fields):
            raise ValueError("list 里面的字段不能叫 at，后台用它记每条原来排第几，换个名字")
        if self.kind == "list" and self.careful:
            raise ValueError("careful 写在 list 里面的那一项上")
        _apart(self.fields)
        self.most = (self.most or MOST[self.kind]) if self.kind in MOST else None
        return self


class Group(BaseModel):
    group: Name
    look: str = ""  # 预览的样子，前端认得的才画
    fields: list[Item] = Field(min_length=1, max_length=50)


class Form(BaseModel):
    title: Name
    groups: list[Group] = Field(max_length=20)

    @model_validator(mode="after")
    def once(self):
        self.items  # noqa: B018
        return self

    @property
    def items(self) -> dict[str, Item]:
        return _apart([f for g in self.groups for f in g.fields])


class Images:
    """表单里的图。新图随发布一起交来，名字按内容起，网址就跟着变，不会看到旧的。"""

    def __init__(self, desk, db: Session, name: str, new: bool = False):
        self.desk, self.db, self.name, self.new = desk, db, name, new
        self.root = f"/{desk.set('images').strip('/')}/{FORMS}/"
        self.fresh: dict[str, bytes] = {}

    def url(self, value) -> str | None:
        if isinstance(value, dict) and self.new:
            return self._take(value)
        if type(value) is not str:
            raise ValueError("要写图片的网址")
        if value and not re.fullmatch(re.escape(self.root) + r"\w[\w.-]*\.(png|webp)", value, re.ASCII):
            raise ValueError(f"图片要放在 {self.root} 里，格式是 png 或 webp")
        return value or None

    def _take(self, value: dict) -> str:
        try:
            (given,) = value.values()
            content = base64.b64decode(given if value.keys() == {"new"} else None, validate=True)
        except (ValueError, TypeError, binascii.Error):
            raise ValueError("图片没传完整，再选一次") from None
        if len(content) > ONE or len(content) + sum(map(len, self.fresh.values())) > ALL:
            raise ValueError("图片太大了，一张最多 800 KB，一次一共 2.4 MB")
        if (kind := kind_of(content)) not in ("png", "webp"):
            raise ValueError("只收 PNG 和 WebP 图片")
        url = f"{self.root}{self.name}-{sha256(content).hexdigest()[:16]}.{kind}"
        self.fresh[url] = content
        return url

    def data(self, url: str | None) -> str:
        """画出来用的。仓库里的图没读到就给空的。"""
        content = url and (self.fresh.get(url) or self.desk.store.read(self.db, f"public{url}"))
        return f"data:image/{url.rsplit('.', 1)[1]};base64,{base64.b64encode(content).decode()}" if content else ""

    def files(self) -> dict[str, bytes]:
        """要一起写进仓库的，已经有的不再写。"""
        return {f"public{url}": content for url, content in self.fresh.items() if self.desk.store.read(self.db, f"public{url}") is None}


def _text(value, most: int, long: bool = False) -> str:
    if type(value) is not str:
        raise ValueError("要写文字")
    value = value.replace("\r\n", "\n").strip("\n") if long else value.strip()
    if ODD.search(value) or not long and re.search(r"[\n\t]", value):
        raise ValueError("里面有看不见的符号，删掉再存" if long else "只能写一行，也不能有看不见的符号")
    if len(value) > most:
        raise ValueError(f"最多 {most} 个字，现在 {len(value)} 个")
    return value if value.strip() else ""


def clean(item: Item, value, images: Images):
    """整理成要写进文件的样子，空着是 None。不合要求抛 ValueError，话直接给人看。list 不走这里。"""
    if value is None:
        return None
    if item.kind == "image":
        return images.url(value)
    if item.kind == "switch":
        if type(value) is not bool:
            raise ValueError("只能是开或关")
        return value
    if item.kind == "lines":
        if type(value) is not list or len(value) > MANY:
            raise ValueError(f"要写成一句一行，最多 {MANY} 句")
        return [text for one in value if (text := _text(one, item.most))] or None
    text = _text(value, item.most or 500, item.kind == "long")
    if not text:
        return None
    if item.kind == "url" and not URL.fullmatch(text):
        raise ValueError("要以 https://、http:// 或一个 / 开头，中间没有空格和反斜杠")
    if item.kind == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", text):
        raise ValueError("要写成 #6f86ea 这样")
    if item.kind == "pick" and text not in item.choices:
        raise ValueError("要从列出来的里面挑")
    if item.kind == "date":
        try:
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", text, re.ASCII):
                raise ValueError
            date.fromisoformat(text)
        except ValueError:
            raise ValueError("要写成 2026-12-25 这样，而且真有这一天") from None
    return text


def _rows(value) -> list[dict]:
    if value is None:
        return []
    if type(value) is not list or not all(isinstance(x, dict) for x in value):
        raise ValueError("要写成一条一条的")
    return value


def _in_order(fields: dict[str, Item], whole: dict) -> None:
    for item in fields.values():
        first, last = whole.get(item.after), whole.get(item.key)
        if isinstance(first, str) and isinstance(last, str) and last < first:
            raise ValueError(f"{item.name}不能早于{fields[item.after].name}")


def _put(fields: dict[str, Item], old: dict, new: dict, images: Images) -> dict:
    """new 里没有的不动，是空的就去掉，表单里没写的键留着。"""
    out = dict(old)
    for key, value in new.items():
        try:
            fresh = clean(fields[key], value, images)
        except ValueError as e:
            raise ValueError(f"{fields[key].name}：{e}") from e
        if fresh is None:
            out.pop(key, None)
        else:
            out[key] = fresh
    for key, item in fields.items():
        if item.must and out.get(key) is None:
            raise ValueError(f"{item.name}要填")
    _in_order(fields, out)
    return out


def _put_rows(item: Item, old: list[dict], new, images: Images) -> list[dict] | None:
    """每条的 at 是它原来排第几，没有就是新加的。"""
    fields, out = {f.key: f for f in item.fields}, []
    if new is not None and len(_rows(new)) > item.most:
        raise ValueError(f"最多 {item.most} 条")
    for i, row in enumerate(_rows(new), 1):
        at, given = row.get("at"), {k: v for k, v in row.items() if k != "at"}
        if given.keys() - fields.keys() or at is not None and not (type(at) is int and 0 <= at < len(old)):
            raise ValueError("和网站的对不上，刷新再来")
        try:
            out.append(_put(fields, old[at] if at is not None else {}, given, images))
        except ValueError as e:
            raise ValueError(f"第 {i} 条的{e}") from e
        if not out[-1]:
            raise ValueError(f"第 {i} 条是空的，填上或者删掉")
    return out or None


def _title(item: Item, row: dict) -> str:
    """这一条叫什么：第一个写了的一行字。"""
    return next((str(row[f.key]) for f in item.fields if f.kind == "line" and row.get(f.key)), "")


class Forms:
    def __init__(self, desk, taken):
        """taken 是已经有专门编辑页的资料，不能再当表单。"""
        self.desk, self.taken = desk, taken

    def names(self, db: Session) -> list[dict]:
        """网站有哪几份表单。写坏的也列出来，说清楚哪里不对。"""
        folder, store = f"{self.desk.set('data')}/", self.desk.store
        found = [p.removeprefix(folder).removesuffix(FORM) for p in store.listing(db, folder.rstrip("/")) if p.endswith(FORM)] if hasattr(store, "listing") else ["words"]
        out = []
        for name in sorted(found, key=lambda x: (x != "words", x)):
            try:
                out.append({"name": name, "title": self._form(db, name).title, "unread": ""})
            except Missing:
                continue
            except Refused as e:
                out.append({"name": name, "title": TITLES.get(name, name), "unread": e.why})
        return out

    def _form(self, db: Session, name: str) -> Form:
        if not NAME.fullmatch(name) or name in self.taken:
            raise Missing
        text = self.desk._data(db, f"{name}.form")[1]
        if text is None:
            raise Missing
        got = load(text) or []
        try:
            return Form.model_validate({"title": TITLES.get(name, name), **(got if isinstance(got, dict) else {"groups": got})})
        except ValidationError as e:
            first = e.errors()[0]
            where, why = ".".join(map(str, first["loc"])), first["msg"].removeprefix("Value error, ")
            raise Refused(f"网站仓库里的 {name}{FORM} 写得不对，{f'{where} 这里：' if where else ''}{why}") from e

    def _now(self, db: Session, name: str) -> tuple[Form, str, str, str, dict]:
        form, (path, text, mark) = self._form(db, name), self.desk._data(db, name)
        now = load(text or "")
        if not isinstance(now, dict | None):
            raise Refused(f"网站仓库里的 {name}.yml 要一行一项，写成“名字: 内容”")
        return form, path, text or "", mark, now or {}

    def read(self, db: Session, name: str) -> dict:
        """values 里 list 是一条一条的，at 是第几条。odd 是手写的不合要求的，说出来，不替他改。"""
        form, _, _, mark, now = self._now(db, name)
        images, values, odd, seen = Images(self.desk, db, name), {}, [], set()

        def one(item, value, where):
            try:
                got = clean(item, value, images)
            except ValueError:
                odd.append(where)
                return None
            if item.kind == "image" and got:
                seen.add(got)
            return got

        for key, item in form.items.items():
            if item.kind != "list":
                values[key] = one(item, now.get(key), key)
                continue
            try:
                rows = _rows(now.get(key))
            except ValueError:
                values[key] = None
                odd.append(key)
                continue
            values[key] = [{"at": i, **{f.key: got for f in item.fields if (got := one(f, row.get(f.key), f"{key}.{i}.{f.key}")) is not None}}
                           for i, row in enumerate(rows)]
        return {"title": form.title, "groups": form.model_dump()["groups"], "values": values, "odd": odd, "base": mark,
                "pictures": {url: images.data(url) for url in sorted(seen)}}

    def save(self, db: Session, name: str, base: str, values: dict, check: bool = False, confirm: Callable[[str], None] | None = None) -> dict:
        """values 只送改了的，None 是去掉这一项。换了要小心的，先过 confirm。"""
        form, path, text, mark, now = self._now(db, name)
        if mark != base:
            raise Changed
        items, images = form.items, Images(self.desk, db, name, new=True)
        if values.keys() - items.keys():
            raise Refused("网站没有这一项")
        fresh, origins, pairs, careful = {}, {}, [], []
        for key, value in values.items():
            item = items[key]
            try:
                if item.kind != "list":
                    fresh[key] = clean(item, value, images)
                    if item.must and fresh[key] is None:
                        raise ValueError("要填")
                    self._compare([item], now, fresh, "", images, pairs, careful)
                else:
                    try:
                        old = _rows(now.get(key))
                    except ValueError:
                        raise ValueError("网站里手写的格式不对，先在仓库里改好") from None
                    fresh[key] = _put_rows(item, old, value, images)
                    origins[key] = [given.get("at") for given in value or []]
                    for row, given in zip(fresh[key] or [], value or [], strict=True):
                        was = old[given["at"]] if given.get("at") is not None else {}
                        self._compare(item.fields, was, row, _title(item, row), images, pairs, careful)
            except ValueError as e:
                raise Refused(f"{item.name}：{e}") from e
        try:
            _in_order(items, {**now, **fresh})
        except ValueError as e:
            raise Refused(str(e)) from e
        new = edit_map(text, fresh, origins)
        if check:
            return {"path": path, "lines": (lines := diff(text, new)), "private": private(lines), "images": pairs, "careful": careful}
        if new != text:
            if careful and confirm:
                confirm("、".join(careful))
            pictures = images.files()
            self.desk.store.write(db, {path: new.encode(), **pictures}, {path: base, **dict.fromkeys(pictures, "")}, f"更新{form.title}")
        return {"base": version(new.encode()) if new != text else mark}

    @staticmethod
    def _compare(fields: list[Item], was: dict, row: dict, whose: str, images: Images, pairs: list, careful: list) -> None:
        """这一条里换了哪几张图，哪几样要重新验证。"""
        for f in fields:
            old, new = was.get(f.key), row.get(f.key)
            if new is None or new == old:
                continue
            name = f"{whose}的{f.name}" if whose else f.name
            if f.careful and name not in careful:
                careful.append(name)
            if f.kind == "image":
                old = old if isinstance(old, str) and old.startswith(images.root) else ""
                pairs.append({"name": name, "had": bool(was.get(f.key)), "old": images.data(old), "new": images.data(new)})
