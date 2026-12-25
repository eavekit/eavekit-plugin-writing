"""网站文字：公告、控制台里的话这些。有哪些字段由网站仓库里的 words.form.yml 说，内容写在 words.yml，后台只改后面这一个文件。"""
import re
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy.orm import Session

from .diff import diff
from .files import Changed, Missing, Refused, version
from .private import private
from .yamltext import edit_map, load

FORM, FILE = "words.form", "words"  # 都在 writing_data 里，名字固定：改不到别的文件
MOST = {"line": 200, "long": 2000, "lines": 100}
MANY = 50  # lines 最多几句
ODD = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029\ufeff]")  # 看不见的控制字，和 YAML 会当成换行的字
URL = re.compile(r"(?i:https?)://[^\s/\\][^\s\\]*|/(?!/)[^\s\\]*")
Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Help = Annotated[str, StringConstraints(max_length=300)]


class Item(BaseModel):
    """一个字段。不认识的说明不管，新的网站配旧的插件照样能用。"""
    key: Key
    name: Name
    kind: Literal["line", "long", "lines", "switch", "url", "color", "date", "pick"]
    help: Help = ""
    most: Annotated[int, Field(ge=1, le=10_000)] | None = None  # 最多几个字，lines 是每一句
    choices: list[Name] = Field([], max_length=50)
    after: Key | None = None  # 日期不能早于哪一项
    default: Any = None  # 空着时网站用什么，只拿来提示

    @model_validator(mode="after")
    def whole(self):
        if (self.kind == "pick") != bool(self.choices):
            raise ValueError("只有 pick 要写 choices，也必须写")
        self.most = (self.most or MOST[self.kind]) if self.kind in MOST else None
        return self


class Group(BaseModel):
    group: Name
    look: str = ""  # 预览的样子，前端认得的才画
    fields: list[Item] = Field(min_length=1, max_length=50)


class Form(BaseModel):
    groups: list[Group] = Field(max_length=20)

    @model_validator(mode="after")
    def once(self):
        kinds = {}
        for item in (f for g in self.groups for f in g.fields):
            if item.key in kinds:
                raise ValueError(f"{item.key} 写了两次")
            kinds[item.key] = item.kind
        for item in (f for g in self.groups for f in g.fields if f.after):
            if (item.kind, kinds.get(item.after)) != ("date", "date"):
                raise ValueError(f"{item.key} 的 after 要指着另一个日期")
        return self


def _text(value, most: int, long: bool = False) -> str:
    if type(value) is not str:
        raise ValueError("要写文字")
    value = value.replace("\r\n", "\n").strip("\n") if long else value.strip()
    if ODD.search(value) or not long and re.search(r"[\n\t]", value):
        raise ValueError("里面有看不见的符号，删掉再存" if long else "只能写一行，也不能有看不见的符号")
    if len(value) > most:
        raise ValueError(f"最多 {most} 个字，现在 {len(value)} 个")
    return value if value.strip() else ""


def clean(item: Item, value):
    """整理成要写进文件的样子，空着是 None。不合要求抛 ValueError，话直接给人看。"""
    if value is None:
        return None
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


class Words:
    def __init__(self, desk):
        self.desk = desk

    def _form(self, db: Session) -> Form:
        text = self.desk._data(db, FORM)[1]
        if text is None:
            raise Missing
        try:
            return Form(groups=load(text) or [])
        except ValidationError as e:
            first = e.errors()[0]
            where = ".".join(map(str, first["loc"][1:]))
            why = first["msg"].removeprefix("Value error, ")
            raise Refused(f"网站仓库里的 {FORM}.yml 写得不对，{f'第 {where} 项：' if where else ''}{why}") from e

    def _now(self, db: Session) -> tuple[Form, str, str, str, dict]:
        form, (path, text, mark) = self._form(db), self.desk._data(db, FILE)
        now = load(text or "")
        if not isinstance(now, dict | None):
            raise Refused(f"网站仓库里的 {FILE}.yml 要一行一项，写成“名字: 内容”")
        return form, path, text or "", mark, now or {}

    def read(self, db: Session) -> dict:
        form, _, _, mark, now = self._now(db)
        values, odd = {}, []
        for item in (f for g in form.groups for f in g.fields):
            try:
                values[item.key] = clean(item, now.get(item.key))
            except ValueError:  # 手写的不合要求，说出来，不替他改
                values[item.key] = None
                odd.append(item.key)
        return {"groups": form.model_dump()["groups"], "values": values, "odd": odd, "base": mark}

    def save(self, db: Session, base: str, values: dict, check: bool = False) -> dict:
        """values 只送改了的，None 是去掉这一项。"""
        form, path, text, mark, now = self._now(db)
        if mark != base:
            raise Changed
        items = {f.key: f for g in form.groups for f in g.fields}
        if values.keys() - items.keys():
            raise Refused("网站没有这一项")
        fresh = {}
        for key, value in values.items():
            try:
                fresh[key] = clean(items[key], value)
            except ValueError as e:
                raise Refused(f"{items[key].name}：{e}") from e
        whole = {**now, **fresh}
        for item in items.values():
            first, last = whole.get(item.after), whole.get(item.key)
            if isinstance(first, str) and isinstance(last, str) and last < first:
                raise Refused(f"{item.name}不能早于{items[item.after].name}")
        new = edit_map(text, fresh)
        if check:
            return {"path": path, "lines": (lines := diff(text, new)), "private": private(lines)}
        if new != text:
            self.desk.store.write(db, {path: new.encode()}, {path: base}, "更新网站文字")
        return {"base": version(new.encode()) if new != text else mark}
