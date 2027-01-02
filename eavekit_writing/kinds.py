"""特殊类型的页面：开头写着 type 的单页。有哪几种、多出哪些字段，由网站仓库里的 types.yml 说。"""
import re
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, TypeAdapter, ValidationError, model_validator

from .fields import Help, Item, Name, apart, clean, put, told
from .files import Refused
from .text import T
from .yamltext import load

FILE = "types.yml"
FILE_NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
TAKEN = {"title", "description", "type", "draft", "updated", "date", "abbrlink", "password"}  # 这些各有各的用处


class Type(BaseModel):
    """一种页面。"""
    type: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,39}$")]
    name: Name
    help: Help = ""
    fields: list[Item] = Field([], max_length=30)

    @model_validator(mode="after")
    def whole(self):
        for f in self.fields:
            if f.key in TAKEN:
                raise ValueError(T("type.taken", key=f.key))
            if f.kind == "list":
                raise ValueError(T("type.list"))
            if f.careful:
                raise ValueError(T("type.careful"))
        apart(self.fields)
        return self

    @property
    def items(self) -> dict[str, Item]:
        return {f.key: f for f in self.fields}


class Pictures:
    """页面里的图片：图先挂在草稿上，这里只管网址。"""

    def __init__(self, folder: str):
        self.root = f"/{folder.strip('/')}/"

    def url(self, value) -> str | None:
        if type(value) is not str:
            raise ValueError(T("image.url"))
        if value and (not value.startswith(self.root) or ".." in value or re.search(r"[\s\\\\\x00-\x1f]", value)):
            raise ValueError(T("image.place", root=self.root))
        return value or None


def read(text: str | None) -> dict[str, Type]:
    """网站有哪几种，次序就是写的次序。没有这个文件就是没有特殊类型。"""
    try:
        out = TypeAdapter(list[Type]).validate_python(load(text or "") or [])
    except ValidationError as e:
        raise Refused(T("form.bad", file=FILE, why=told(e))) from e
    if len({t.type for t in out}) != len(out):
        raise Refused(T("type.twice", file=FILE))
    return {t.type: t for t in out}


def seen(kind: Type, meta: dict, images: Pictures) -> dict:
    """给编辑器的那几项。手写的不合要求的照样给出来，发布时没动过就不碰它。"""
    out = {}
    for key, item in kind.items.items():
        value = meta.get(key)
        try:
            out[key] = clean(item, value, images)
        except ValueError:
            out[key] = value if isinstance(value, str | int) else None
    return out


def changed(kind: Type, meta: dict, given: dict, images: Pictures) -> dict:
    """开头要改哪几项，去掉的是 None。只看动过的，和要填却空着的。"""
    was, fields = seen(kind, meta, images), kind.items
    moved = {k: v for k, v in given.items() if k in fields and v != was[k]}
    try:
        now = put(fields, meta, moved, images)
    except ValueError as e:
        raise Refused(e.args[0]) from e
    return {k: now.get(k) for k in moved if now.get(k) != meta.get(k)}
