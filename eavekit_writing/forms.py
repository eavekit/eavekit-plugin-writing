"""后台的表单：网站文字、赞助这些。有哪些字段由网站仓库里的 名字.form.yml 说，内容写在 名字.yml。

后台只写 名字.yml，和新换上的图片。图片的文件名由后台起，写不到别处。
"""
import base64
import binascii
import math
import re
from collections.abc import Callable
from hashlib import sha256
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy.orm import Session

from .diff import diff
from .fields import Help, Item, Key, Name, apart, clean, in_order, inside, keep, listed, put_rows, told
from .files import Changed, Missing, Refused, version
from .pictures import FORMS, kind_of
from .private import private
from .text import T
from .yamltext import edit_map, edit_rows, load

NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
FORM = ".form.yml"
ROWS = "rows"  # 整个文件是一个列表时，交来交去用这个名字
TITLES = {"words": T("words")}  # 第一份没写标题
ONE, ALL = 800_000, 2_400_000  # 一张新图、一次的新图最多多大


class Group(BaseModel):
    group: Name
    look: str = ""  # 预览的样子，前端认得的才画
    fields: list[Item] = Field(min_length=1, max_length=50)


class Rows(BaseModel):
    """整个文件就是一个列表。"""
    name: Name
    most: int = Field(200, ge=1, le=10_000)
    help: Help = ""
    fields: list[Item] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def whole(self):
        inside(self.fields)
        return self


class Each(BaseModel):
    """一条就是一整个东西，像一个项目：它的正文、专门的一份表单、别的列表里写着它的几条，都在打开它以后改。{id} 换成它的 key。"""
    key: Key = "id"
    page: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]*\{id\}[a-z0-9-]*$", max_length=60)] | None = None  # 正文是哪个单页
    form: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]*\{id\}[a-z0-9-]*$", max_length=60)] | None = None  # 有这份表单的，也归它
    lists: dict[str, Key] = Field({}, max_length=10)  # {别的表单: 那边的列表用哪个字段写着它的 key}

    def page_of(self, mine: str) -> str:
        return self.page.replace("{id}", mine) if self.page else ""

    def form_of(self, mine: str) -> str:
        return self.form.replace("{id}", mine) if self.form else ""


class Form(BaseModel):
    title: Name
    order: float = Field(math.inf, allow_inf_nan=False)  # 后台按它排各栏，小的在前，不写的在后
    groups: list[Group] = Field([], max_length=20)
    rows: Rows | None = None
    each: Each | None = None

    @model_validator(mode="after")
    def once(self):
        if (self.rows is None) != ("groups" in self.model_fields_set):
            raise ValueError(T("form.one"))
        if self.rows:  # 当成只有一个列表的表单，页面不用另外认
            whole = Item(key=ROWS, kind="list", **self.rows.model_dump(include={"name", "most", "help"}), fields=self.rows.fields)
            self.groups = [Group(group=self.rows.name, fields=[whole])]
        if self.each and not (self.rows and any(f.key == self.each.key and f.kind == "line" for f in self.rows.fields)):
            raise ValueError(T("form.each"))
        self.items  # noqa: B018
        return self

    @property
    def items(self) -> dict[str, Item]:
        return apart([f for g in self.groups for f in g.fields])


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
            raise ValueError(T("image.url"))
        if value and not re.fullmatch(re.escape(self.root) + r"\w[\w.-]*\.(png|webp)", value, re.ASCII):
            raise ValueError(T("image.root", root=self.root))
        return value or None

    def _take(self, value: dict) -> str:
        try:
            (given,) = value.values()
            content = base64.b64decode(given if value.keys() == {"new"} else None, validate=True)
        except (ValueError, TypeError, binascii.Error):
            raise ValueError(T("image.cut")) from None
        if len(content) > ONE or len(content) + sum(map(len, self.fresh.values())) > ALL:
            raise ValueError(T("image.large"))
        if (kind := kind_of(content)) not in ("png", "webp"):
            raise ValueError(T("image.kind"))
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


def title_of(item: Item, row: dict, skip: str = "") -> str:
    """这一条叫什么：第一个写了的一行字。skip 是不算名字的那个字段。"""
    return next((str(row[f.key]) for f in item.fields if f.kind == "line" and f.key != skip and row.get(f.key)), "")


class Forms:
    def __init__(self, desk):
        self.desk = desk

    def names(self, db: Session) -> list[dict]:
        """网站有哪几份表单。写坏的也列出来，说清楚哪里不对。"""
        folder, store = f"{self.desk.set('data')}/", self.desk.store
        found = [p.removeprefix(folder).removesuffix(FORM) for p in store.listing(db, folder.rstrip("/")) if p.endswith(FORM)] if hasattr(store, "listing") else ["words"]
        out = []
        for name in sorted(found, key=lambda x: (x != "words", x)):
            try:
                form = self._form(db, name)
                out.append((form.order, {"name": name, "title": form.title, "unread": ""}))
            except Missing:
                continue
            except Refused as e:
                out.append((math.inf, {"name": name, "title": TITLES.get(name, name), "unread": e.why}))
        return [row for _, row in sorted(out, key=lambda x: x[0])]

    def fits(self, db: Session, page: str) -> bool:
        """这个文件名是不是哪一条的正文，像 project-甲。这样的单页才能不写类型就新建。"""
        for x in self.names(db):
            if x["unread"] or not (each := self._form(db, x["name"]).each) or not each.page:
                continue
            if any(each.page_of(str(row.get(each.key, ""))) == page for row in listed(self.now(db, x["name"])[4].get(ROWS)) if row.get(each.key)):
                return True
        return False

    def _form(self, db: Session, name: str) -> Form:
        if not NAME.fullmatch(name):
            raise Missing
        text = self.desk._data(db, f"{name}.form")[1]
        if text is None:
            raise Missing
        got = load(text) or []
        try:
            form = Form.model_validate({"title": TITLES.get(name, name), **(got if isinstance(got, dict) else {"groups": got})})
        except ValidationError as e:
            raise Refused(T("form.bad", file=f"{name}{FORM}", why=told(e))) from e
        if name in TITLES and form.title == TITLES[name]:  # 检查完只剩中文，换回能换语言的
            form.title = TITLES[name]
        return form

    def now(self, db: Session, name: str) -> tuple[Form, str, str, str, dict]:
        form, (path, text, mark) = self._form(db, name), self.desk._data(db, name)
        now = load(text or "")
        if form.rows:
            now = {ROWS: now}
        if not isinstance(now, dict | None):
            raise Refused(T("form.map", file=f"{name}.yml"))
        return form, path, text or "", mark, now or {}

    def read(self, db: Session, name: str) -> dict:
        """values 里 list 是一条一条的，at 是第几条。odd 是手写的不合要求的，说出来，不替他改。"""
        form, _, _, mark, now = self.now(db, name)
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
                rows = listed(now.get(key))
            except ValueError:
                values[key] = None
                odd.append(key)
                continue
            values[key] = [{"at": i, **{f.key: got for f in item.fields if (got := one(f, row.get(f.key), f"{key}.{i}.{f.key}")) is not None}}
                           for i, row in enumerate(rows)]
        return {"title": form.title, "each": form.each and form.each.model_dump(), "groups": form.model_dump()["groups"], "values": values, "odd": odd, "base": mark,
                "pictures": {url: images.data(url) for url in sorted(seen)}}

    def save(self, db: Session, name: str, base: str, values: dict, check: bool = False, confirm: Callable[[list[str]], None] | None = None) -> dict:
        """values 只送改了的，None 是去掉这一项。换了要小心的，先过 confirm。"""
        form, path, text, mark, now = self.now(db, name)
        if mark != base:
            raise Changed
        items, images = form.items, Images(self.desk, db, name, new=True)
        if values.keys() - items.keys():
            raise Refused(T("form.none"))
        fresh, origins, pairs, careful = {}, {}, [], []
        for key, value in values.items():
            item = items[key]
            try:
                if item.kind != "list":
                    fresh[key] = keep(item, now.get(key), value, images)
                    if item.must and fresh[key] is None:
                        raise ValueError(T("must"))
                    self._compare([item], now, fresh, "", images, pairs, careful)
                else:
                    try:
                        old = listed(now.get(key))
                    except ValueError:
                        raise ValueError(T("form.broken")) from None
                    fresh[key] = put_rows(item, old, value, images)
                    origins[key] = [given.get("at") for given in value or []]
                    for row, given in zip(fresh[key] or [], value or [], strict=True):
                        was = old[given["at"]] if given.get("at") is not None else {}
                        self._compare(item.fields, was, row, title_of(item, row), images, pairs, careful)
            except ValueError as e:
                raise Refused(T("field.at", name=item.name, why=e.args[0])) from e
        try:
            in_order(items, {**now, **fresh})
        except ValueError as e:
            raise Refused(e.args[0]) from e
        if form.rows:
            new = edit_rows(text, fresh[ROWS] or [], origins[ROWS]) if fresh else text
        else:
            new = edit_map(text, fresh, origins)
        if check:
            return {"path": path, "lines": (lines := diff(text, new)), "private": private(lines), "images": pairs, "careful": careful}
        if new != text:
            if careful and confirm:
                confirm(careful)
            pictures = images.files()
            self.desk.store.write(db, {path: new.encode(), **pictures}, {path: base, **dict.fromkeys(pictures, "")}, T("msg.update", title=form.title))
        return {"base": version(new.encode()) if new != text else mark}

    @staticmethod
    def _compare(fields: list[Item], was: dict, row: dict, whose: str, images: Images, pairs: list, careful: list) -> None:
        """这一条里换了哪几张图，哪几样要重新验证。"""
        for f in fields:
            old, new = was.get(f.key), row.get(f.key)
            if new is None or new == old:
                continue
            name = T("whose", who=whose, name=f.name) if whose else f.name
            if f.careful and name not in careful:
                careful.append(name)
            if f.kind == "image":
                old = old if isinstance(old, str) and old.startswith(images.root) else ""
                pairs.append({"name": name, "had": bool(was.get(f.key)), "old": images.data(old), "new": images.data(new)})
