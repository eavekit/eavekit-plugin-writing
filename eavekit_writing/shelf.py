"""资料的目录：网站能改的都在哪。怎么分组、谁在前由网站仓库里的 desk.yml 说，没写到的归到“其他”，不会找不着。"""
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from .fields import Item, Name, told
from .files import Missing, Refused
from .forms import Form, Forms, title_of
from .service import PAGE, Desk, parse, words
from .text import T, every, join
from .yamltext import load

FILE = "desk"
TYPE = "type:"
MOST = 40  # 最多找出几处
WORDY = ("line", "long", "lines", "url", "pick", "date", "when", "number")  # 搜得到的


class Entry(BaseModel):
    """目录里的一样。go 是 表单、表单/组名、page:文件名 或 type:类型。"""
    go: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    name: Name | None = None


class Shelf(BaseModel):
    group: Name
    fold: bool = False  # 平时收起来
    items: list[Annotated[Entry, BeforeValidator(lambda x: {"go": x} if isinstance(x, str) else x)]] = Field(max_length=60)


@dataclass
class Book:
    """一份表单和它现在写着的。form 是空的就是没读出来，或者是自带的那几种。"""
    title: str
    form: Form | None = None
    unread: str = ""
    now: dict[str, Any] = field(default_factory=dict)

    def rows(self, key: str) -> list[dict]:
        value = self.now.get(key)
        return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []

    def note(self, group: str = "") -> str:
        """现在怎么样，一眼能看到的：已关闭、几条、已开启。"""
        fields = [f for g in self.form.groups if group in ("", g.group) for f in g.fields] if self.form else []
        lists, switch = [f for f in fields if f.kind == "list"], fields[0] if fields and fields[0].kind == "switch" else None
        on = switch and (value if isinstance(value := self.now.get(switch.key), bool) else switch.default is True)
        if switch and not on:
            return T("note.off")
        return T("note.rows", n=len(self.rows(lists[0].key))) if len(lists) == 1 else T("note.on") if switch else ""


def _cut(text: str, q: str) -> str:
    """找到的那几个字，和它前后的一点。"""
    text = " ".join(text.split())
    at = text.casefold().find(q)
    start = max(0, at - 12)
    return f"{'…' if start else ''}{text[start:at + len(q) + 24]}{'…' if at + len(q) + 24 < len(text) else ''}"


class Shelves:
    def __init__(self, desk: Desk, forms: Forms, data: dict):
        self.desk, self.forms, self.data = desk, forms, data

    def _books(self, db: Session) -> dict[str, Book]:
        out = {}
        for x in self.forms.names(db):
            try:
                form, _, _, _, now = self.forms.now(db, x["name"])
                out[x["name"]] = Book(title=x["title"], form=form, now=now)
            except (Refused, Missing) as e:
                out[x["name"]] = Book(title=x["title"], unread=getattr(e, "why", "") or T("read.failed"))
        for name, (title, _) in self.data.items():  # 网站没放表单的，用自带的
            if name not in out:
                try:
                    out[name] = Book(title=title, now={"rows": self.desk.data(db, name)["items"]})
                except Missing:
                    continue
                except Refused as e:
                    out[name] = Book(title=title, unread=e.why)
        return out

    @staticmethod
    def _inside(books: dict[str, Book], pages: dict[str, dict]) -> dict[str, str]:
        """哪些收在别人里面，不单独列：{表单或 page:文件名: 去哪改}。"""
        out = {}
        for name, book in books.items():
            each = book.form and book.form.each
            if not each:
                continue
            out |= {other: name for other in each.lists if other in books}
            for row in book.rows("rows"):
                mine = str(row.get(each.key, ""))
                for part in (each.form_of(mine), PAGE + each.page_of(mine)):
                    if mine and part != name and (part in books or part in pages):
                        out[part] = f"{name}#{mine}"
        return out

    def _shelves(self, db: Session) -> tuple[list[Shelf], str]:
        try:
            text = self.desk._data(db, FILE)[1]
            return TypeAdapter(list[Shelf]).validate_python(load(text or "") or []), ""
        except ValidationError as e:
            return [], T("form.bad", file=f"{FILE}.yml", why=told(e))
        except Refused as e:
            return [], T("desk.why", file=f"{FILE}.yml", why=e.why)

    def all(self, db: Session, q: str = "") -> dict:
        books, papers, (shelves, why) = self._books(db), self.desk.pages(db), self._shelves(db)
        pages, types = {p["id"]: p for p in papers["items"]}, {t["type"]: t for t in papers["types"]}
        inside, used, lost = self._inside(books, pages), set(), []

        def one(entry: Entry) -> dict | None:
            go, (name, _, group) = entry.go, entry.go.partition("/")
            if go.startswith(PAGE):
                if not (p := pages.get(go)):
                    return None
                state = p["warn"] and T("note.lock"), p["hidden"] and T("note.hidden"), T("note.draft") if not p["published"] else p["edited"] and T("note.edited")
                note = T("note.unread") if p.get("unread") or p["broken"] else join(state, T("comma"))
                got = {"name": p["title"], "note": note, "unread": p.get("unread", "")}
            elif go.startswith(TYPE):
                if not (t := types.get(go.removeprefix(TYPE))):
                    return None
                mine = [p["id"] for p in pages.values() if p["type"] == t["type"]]
                used.update(mine)
                got = {"name": t["name"], "note": T("note.pages", n=len(mine)) if mine else T("note.none"), "unread": ""}
            else:
                if not (book := books.get(name)) or group and not (book.form and any(g.group == group for g in book.form.groups)):
                    return None
                note = T("note.unread") if book.unread else book.note(group) if book.form else T("note.rows", n=len(book.rows("rows")))
                got = {"name": group or book.title, "note": note, "unread": book.unread}
            used.add(go)
            return {"go": go, **got, **({"name": entry.name} if entry.name else {})}

        out = []
        for shelf in shelves:
            items = []
            for entry in shelf.items:
                if entry.go in used:
                    continue
                if got := one(entry):
                    items.append(got)
                else:
                    lost.append(entry.go)
            out.append({"name": shelf.group, "fold": shelf.fold, "items": items})

        def rest() -> tuple[list[str], list[str]]:
            """还没列到的表单和页面。有几组已经单独列了的，补上剩下的组。"""
            mine = []
            for name, book in books.items():
                if name in used or name in inside:
                    continue
                parts = [f"{name}/{g.group}" for g in book.form.groups] if book.form else []
                mine += [p for p in parts if p not in used] if any(p in used for p in parts) else [name]
            return mine, [*(TYPE + t for t in types if TYPE + t not in used), *(pid for pid, p in pages.items() if pid not in used and pid not in inside and not p["type"])]

        mine, papers_left = rest()
        for name, some in [(T("rest"), mine + papers_left)] if shelves else [(T("site"), mine), (T("pages"), papers_left)]:
            if items := [got for go in some if (got := one(Entry(go=go)))]:
                out.append({"name": name, "fold": False, "items": items})
        if lost:
            why = why or T("desk.lost", file=f"{FILE}.yml", lost=lost)
        got = {"groups": [g for g in out if g["items"]], "inside": inside, "types": papers["types"], "unread": why or papers["unread"]}
        return {**got, "found": self._find(db, q.casefold(), books, pages, inside, got["groups"])} if q else got

    def _find(self, db: Session, q: str, books: dict[str, Book], pages: dict[str, dict], inside: dict[str, str], groups: list[dict]) -> list[dict]:
        """叫什么、有哪些字段、写着什么，都找。同一处只列一次，名字对上的在前。"""
        listed, hits = {x["go"]: x["name"] for g in groups for x in g["items"]}, {}

        def hit(go: str, name: str, text: str = "", first: bool = False):
            row = hits.setdefault(go, {"go": go, "name": name, "lines": [], "first": False})
            row["first"] |= first
            if text and len(row["lines"]) < 3 and text not in row["lines"]:
                row["lines"].append(text)

        def has(value) -> bool:
            return any(q in " ".join(x.split()).casefold() for x in (every(value) if isinstance(value, str) else {str(value)}))

        def asked(item: Item, go: str, name: str):
            if has(item.name) or has(item.help):
                hit(go, name, item.name if has(item.name) else T("field.at", name=item.name, why=_cut(item.help, q)))

        for go, name in listed.items():
            if has(name):
                hit(go, pages[go]["title"] if go in pages else name, first=True)
        owners = {go: self._owner(books[go.split("#")[0]], go) for go in inside.values()}
        for name, book in books.items():
            each, home = book.form and book.form.each, inside.get(name, name)
            if home in owners and has(book.title):
                hit(home, owners[home], book.title, True)
            for group in book.form.groups if book.form else []:
                spot = home if name in inside or f"{name}/{group.group}" not in listed else f"{name}/{group.group}"
                called = owners.get(home) or listed.get(spot) or book.title
                if has(group.group):
                    hit(spot, called, group.group if group.group != called else "", True)
                for item in group.fields:
                    asked(item, spot, called)
                    if item.kind != "list":
                        self._seen(item, self._value(item, book.now), has, q, lambda text, spot=spot, called=called: hit(spot, called, text))
                        continue
                    for f in item.fields:
                        asked(f, spot, called)
                    by = next((b.form.each.lists[name] for b in books.values() if b.form and b.form.each and name in b.form.each.lists), None)
                    for row in book.rows(item.key):
                        where, who = spot, called
                        if each and row.get(each.key):
                            where, who = f"{name}#{row[each.key]}", title_of(item, row, each.key) or called
                        elif by and row.get(by):
                            host = inside[name]
                            where = f"{host}#{row[by]}"
                            who = self._owner(books[host], where)
                        for f in item.fields:
                            if f.key != by:
                                self._seen(f, row.get(f.key), has, q, lambda text, where=where, who=who: hit(where, who, text))
            if not book.form:
                for row in book.rows("rows"):
                    for value in row.values():
                        if isinstance(value, str) and "\n" not in value and has(value):
                            hit(name, book.title, _cut(value, q))
        for path, content in self.desk.store.all(db, self.desk.set("pages")).items():
            pid = PAGE + path.rsplit("/", 1)[1].removesuffix(".md")
            if pid not in pages or pages[pid].get("unread"):
                continue
            go, text = inside.get(pid, pid), parse(words(content), True)
            name = self._owner(books[go.split("#")[0]], go) if pid in inside else pages[pid]["title"]
            if has(pages[pid]["title"]):
                hit(go, name, "" if name == pages[pid]["title"] else pages[pid]["title"], True)
            for part in () if pages[pid]["warn"] else (text[0].get("description"), text[1]):  # 写着密码的，简介和正文都不拿出来
                if isinstance(part, str) and has(part):
                    hit(go, name, _cut(part, q))
        rows = sorted(hits.values(), key=lambda x: not x["first"])[:MOST]
        return [{k: v for k, v in row.items() if k != "first"} for row in rows]

    @staticmethod
    def _owner(book: Book, go: str) -> str:
        """收在里面的，叫它主人的名字。"""
        mine = go.partition("#")[2]
        row = next((r for r in book.rows("rows") if mine and str(r.get(book.form.each.key)) == mine), None)
        return (title_of(book.form.items["rows"], row, book.form.each.key) if row else "") or mine or book.title

    @staticmethod
    def _value(item: Item, now: dict):
        value = now.get(item.key)
        return item.default if value in (None, "") else value

    @staticmethod
    def _seen(item: Item, value, has, q: str, tell) -> None:
        if item.kind in WORDY and value is not None:
            for one in value if isinstance(value, list) else [value]:
                if has(one):
                    tell(T("field.at", name=item.name, why=_cut(str(one), q)))
