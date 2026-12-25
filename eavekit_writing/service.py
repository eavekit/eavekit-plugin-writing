"""写文章和改资料。草稿只在后台数据库里，点发布才写进网站仓库。"""
import json
import re
import secrets
import threading
import zlib
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from eavekit import Refuse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from . import kinds
from .diff import diff
from .files import Broken, Changed, Missing, Refused, version
from .folder import FolderStore
from .lock import bare, locked, wrong
from .private import private
from .store import Draft, DraftImage, History, now_ms
from .yamltext import edit_list, edit_map, load, quoted, times

EDITABLE = ("title", "date", "tags", "categories", "description", "project")
PAGE, PAGE_KEYS = "page:", ("title", "description")  # 单页的编号是 page:文件名，和文章共用草稿和编辑器
EVERY, KEEP = 600_000, 20  # 草稿隔十分钟留一份以前的，最多留几份
FIELD = re.compile(r"[A-Za-z_][\w-]{0,39}", re.ASCII)
TAKEN = {*EDITABLE, "updated", "abbrlink", "password", "draft"}  # 这些各有各的用处，不能拿来当置顶
FRONT = re.compile(r"---[ \t]*\r?\n(.*?\n)---[ \t]*(?:\r?\n|\Z)", re.DOTALL)


def words(content: bytes | None) -> str | None:
    """不是 UTF-8 的当读不出来。"""
    try:
        return None if content is None else content.decode("utf-8")
    except UnicodeDecodeError:
        return None


def split(text: str) -> tuple[str, str]:
    hit = FRONT.match(text)
    if not hit:
        raise Refused("文章开头没有 --- 包着的信息")
    return hit.group(1), text[hit.end():]


def parse(text: str | None, page: bool = False) -> tuple[dict, str]:
    """一篇文章的信息和正文，单页可以没有标题。读不出来的抛 Refused，原因可以直接给站长看。"""
    if text is None:
        raise Refused("不是 UTF-8 编码")
    front, body = split(text)
    meta = load(front, 1)
    if not isinstance(meta, dict) or not page and not (meta.get("title") or meta.get("abbrlink")):
        raise Refused("开头的信息里没有标题")
    return meta, body


def id_of(meta: dict) -> str:
    """和网站算短链接的办法一样：没写 abbrlink 就用标题的 crc32。"""
    given = meta.get("abbrlink")
    return str(given) if given is not None and not locked(given) else format(zlib.crc32(str(meta.get("title", "")).encode()), "x")


def image_kind(content: bytes) -> str | None:
    """只收 PNG 和 WebP：管理页会先压缩成这两种，顺便去掉拍摄位置。"""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return "webp" if content[:4] == b"RIFF" and content[8:12] == b"WEBP" else None


def file_name(title: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", title).strip(" .")[:80]
    return f"{name or 'post'}.md"


def tidy_date(value) -> str:
    """旧文章里有 2025-7-31 这种写法，补成两位才能排序和编辑。"""
    hit = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T]+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?", str(value or ""))
    if not hit:
        return ""
    day = "-".join(x.zfill(2) for x in hit.groups()[:3])
    return day if hit[4] is None else f"{day} {hit[4].zfill(2)}:{hit[5].zfill(2)}:{(hit[6] or '0').zfill(2)}"


def pinned(value) -> bool:
    """true 和大于零的数字是置顶，数字大的排在前面，由网站排。"""
    return value is True or type(value) in (int, float) and value > 0


def shown(meta: dict, sticky: str = "") -> dict:
    """给页面看的部分。密码不往外给，只说有没有。"""
    pid, lock, why, meta = id_of(meta), locked(meta), wrong(meta), bare(meta)
    listed = {k: meta[k] if isinstance(meta.get(k), list) else [str(meta[k])] if meta.get(k) else [] for k in ("tags", "categories")}
    return {"id": pid, "title": str(meta.get("title", "")), "date": tidy_date(meta.get("date")), "updated": tidy_date(meta.get("updated")),
            "description": str(meta.get("description") or ""), "project": str(meta.get("project") or ""), **listed,
            "locked": lock, "warn": why, "hidden": meta.get("draft") is True, "sticky": bool(sticky) and pinned(meta.get(sticky))}


class Desk:
    def __init__(self, kit):
        self.kit, self._lock = kit, threading.Lock()  # 写本机文件夹时一个一个来
        self._known: dict[str, tuple[bytes, dict]] = {}  # 每篇开头的信息，内容没变就不再解析。带密码的不留

    def set(self, key: str):
        return self.kit.host.setting(f"writing_{key}")

    @property
    def sticky(self) -> str:
        """文章开头用哪个字段写置顶，空着就是网站没有置顶。"""
        name = self.set("sticky").strip()
        if name and (name in TAKEN or not FIELD.fullmatch(name)):
            raise Refuse("设置里“置顶的字段”不能用这个名字，换成 sticky 这样的英文名", 503)
        return name

    @property
    def vault(self):
        return self.kit.service("vault")

    @property
    def store(self):
        """每次现取：有配好的能力 content 就用它，没有就用本机文件夹。"""
        found = self.kit.service("content")
        if found and found.on:
            return found
        if any("content" in b.plugin.provides for b in self.kit.broken.values()):  # 不能绕开排队，直接写到服务器上
            raise Refuse("发布插件没启动，先不能读写文章", 503)
        if not (folder := self.set("folder")):
            raise Refuse("没有地方放文章，装上发布插件并填好仓库，或者填 writing_folder", 503)
        return FolderStore(folder, self._lock)

    def now(self, at: int | None = None) -> str:
        """现在，或者 at 那个毫秒。"""
        zone = timezone(timedelta(hours=self.set("hours")))
        return datetime.fromtimestamp((at or now_ms()) / 1000, zone).strftime("%Y-%m-%d %H:%M:%S")

    def image_url(self, pid: str, name: str = "") -> str:
        folder = pid.replace(":", "-") if pid.startswith(PAGE) else pid
        return f"{self.set('images').strip('/')}/{folder}/{name}"

    def types(self, db: Session) -> dict[str, kinds.Type]:
        """网站有哪几种特殊类型的页面。"""
        content = self.store.read(db, f"{self.set('data')}/{kinds.FILE}")
        if content is not None and words(content) is None:
            raise Refused(f"网站仓库里的 {kinds.FILE} 不是 UTF-8 编码")
        return kinds.read(words(content))

    def _kind(self, db: Session, pid: str, meta: dict) -> kinds.Type | None:
        """这一页是哪一种，普通的单页和文章是 None。"""
        return self.types(db).get(meta["type"]) if pid.startswith(PAGE) and isinstance(meta.get("type"), str) else None

    @property
    def _pictures(self) -> kinds.Pictures:
        return kinds.Pictures(self.set("images"))

    def _editable(self, db: Session, pid: str, meta: dict) -> dict:
        """给编辑器的那几项。网站没有置顶的，就没有那一项；特殊类型的页面多出它那几项。"""
        sticky, now = self.sticky, shown(meta, self.sticky)
        if not pid.startswith(PAGE):
            return {k: now[k] for k in (*EDITABLE, "hidden", *(["sticky"] if sticky else []))}
        out = {k: now[k] for k in PAGE_KEYS}
        if kind := self._kind(db, pid, meta):
            out |= {"type": kind.type, "hidden": now["hidden"], "fields": kinds.seen(kind, bare(meta), self._pictures)}
        return out

    def _read(self, db: Session) -> tuple[dict[str, tuple[str, dict, str, str]], dict[str, str]]:
        """读得出来的文章，和读不出来的 {位置: 原因}。坏一篇不影响别的。"""
        out, bad, known = {}, {}, {}
        for path, content in self.store.all(db, self.set("posts")).items():
            text, mark = words(content), sha256(content).digest()
            try:
                if self._known.get(path, ("",))[0] == mark:
                    meta, body = self._known[path][1], split(text)[1]
                else:
                    meta, body = parse(text)
                if not locked(meta):
                    known[path] = mark, meta
                out[id_of(meta)] = (path, meta, body, text)
            except Refused as e:
                bad[path] = e.why
        self._known = known
        return out, bad

    def _files(self, db: Session) -> dict[str, tuple[str, dict, str, str]]:
        return self._read(db)[0]

    def _found(self, db: Session, pid: str) -> tuple[str, dict, str, str] | None:
        """仓库里现在的一篇文章或一个单页。"""
        if not pid.startswith(PAGE):
            return self._files(db).get(pid)
        name = pid.removeprefix(PAGE)
        if not re.fullmatch(r"[^/\\.\x00][^/\\\x00]*", name):
            return None
        path = f"{self.set('pages')}/{name}.md"
        content = self.store.read(db, path)
        return None if content is None else (path, *parse(words(content), True), words(content))

    def pages(self, db: Session) -> dict:
        """单页：关于、更新记录这些，和特殊类型的。先是普通的，再按类型一组一组来，组里按 order。"""
        drafts, out, why = {d.id: d for d in db.scalars(select(Draft).where(Draft.id.startswith(PAGE)))}, [], ""
        try:
            types = self.types(db)
        except Refused as e:
            types, why = {}, e.why
        files = {PAGE + path.rsplit("/", 1)[1].removesuffix(".md"): content for path, content in self.store.all(db, self.set("pages")).items()}
        for pid in [*files, *(d for d in drafts if d not in files)]:
            name = pid.removeprefix(PAGE)
            row = {"id": pid, "title": name, "description": "", "updated": "", "type": "", "order": None, "hidden": False,
                   "published": pid in files, "edited": pid in drafts, "broken": False, "warn": ""}
            try:
                if pid in files:
                    meta = parse(words(files[pid]), True)[0]
                    row |= {k: v for k, v in shown(meta).items() if k in ("description", "updated", "hidden") or k == "title" and v}
                    row |= {"type": meta.get("type"), "order": bare(meta).get("order"), "warn": wrong(meta, True)}
                if row["edited"]:
                    kept = self._draft(drafts[pid])["meta"]
                    row |= {k: v for k, v in kept.items() if k in ("title", "description", "type", "hidden") and v != ""}
                    row["order"] = kept.get("fields", {}).get("order", row["order"])
            except Refused as e:
                row["unread"] = e.why
            except Broken:
                row["broken"] = True
            row["type"] = row["type"] if isinstance(row["type"], str) and row["type"] in types else ""
            out.append(row)

        def place(row):
            if not row["type"]:
                return -1, 0, ""  # 普通的照原来的次序
            order = row["order"]
            return list(types).index(row["type"]), int(order) if re.fullmatch(r"-?\d{1,9}", str(order), re.ASCII) else 10**9, row["id"]

        return {"items": sorted(out, key=place), "types": [t.model_dump() for t in types.values()], "unread": why}

    def _draft(self, row: Draft | History) -> dict:
        try:
            return json.loads(self.vault.open("writing.draft", row.sealed))
        except ValueError:
            raise Broken from None

    def _full(self, pid: str, meta: dict, live: dict | None) -> dict:
        """草稿里的信息。以前存的草稿没有的那几项，照网站上现在的。"""
        rest = {k: v for k, v in meta.items() if k != "sticky"}
        if pid.startswith(PAGE):
            if "type" not in (live or {}):
                return rest
            return {**live, **rest, "type": live["type"], "fields": {**live["fields"], **rest.get("fields", {})}}
        if not self.sticky:
            return rest
        return {**rest, "sticky": meta.get("sticky", bool(live and live["sticky"]))}

    def entries(self, db: Session, query: str = "") -> list[dict]:
        (files, bad), drafts = self._read(db), {d.id: d for d in db.scalars(select(Draft).where(~Draft.id.startswith(PAGE)))}
        plain = {"locked": False, "warn": "", "hidden": False, "sticky": False, "updated": ""}
        blank = {"title": "", "date": "", "description": "", "project": "", "tags": [], "categories": [], **plain}
        names = {path: path.rsplit("/", 1)[1] for path in bad}
        out = [{**blank, "id": path, "title": names[path], "published": True, "edited": False, "unread": why}
               for path, why in bad.items() if query.casefold() in names[path].casefold()]
        for pid in files.keys() | drafts.keys():
            row = shown(files[pid][1], self.sticky) if pid in files else {"id": pid, **plain}
            text = files[pid][2] if pid in files else ""
            if pid in drafts:
                try:
                    kept = self._draft(drafts[pid])
                    row, text = {**row, **self._full(pid, kept["meta"], row)}, kept["body"]
                except Broken:  # 只坏这一篇，别的照常列出来
                    row = {**blank, **row, "broken": True}
            row |= {"published": pid in files, "edited": pid in drafts}
            # 加密文章只按标题搜，正文不参与
            hay = row["title"] if row["locked"] else " ".join([row["title"], *row["tags"], text])
            if query.casefold() in hay.casefold():
                out.append(row)
        # 搜的时候已发布的在前，平时没发布的在前
        return sorted(out, key=lambda r: (r["published"] == bool(query), r["date"], r["id"]), reverse=True)

    def open(self, db: Session, pid: str) -> dict:
        found, row = self._found(db, pid), db.get(Draft, pid)
        if not found and not row:
            raise Missing
        live = {"meta": self._editable(db, pid, found[1]), "body": found[2]} if found else None
        now = version(found[3].encode()) if found else ""
        kept = self._draft(row) if row else None
        if kept:
            kept["meta"] = self._full(pid, kept["meta"], live and live["meta"])
        meta = (kept or live)["meta"]
        kind = self._kind(db, pid, meta)
        lock = {"locked": locked(found[1]), "warn": wrong(found[1], pid.startswith(PAGE))} if found else {"locked": False, "warn": ""}
        return {"id": pid, "type": kind and kind.model_dump(), **lock, "live": live, "draft": kept, "base": row.base if row else now,
                "now": now, "rev": row.rev if row else 0, "stale": bool(row and row.base != now),
                "images": list(db.scalars(select(DraftImage.name).where(DraftImage.post_id == pid)))}

    def new(self, db: Session, title: str) -> str:
        taken = self._files(db).keys() | set(db.scalars(select(Draft.id)))
        while (pid := secrets.token_hex(4)) in taken:
            pass
        meta = {"title": title, "date": self.now(), "tags": [], "categories": [], "description": "", "project": ""}
        self._keep(db, None, pid, "", {"meta": meta, "body": ""})
        return pid

    def new_page(self, db: Session, kind: str, title: str, name: str) -> str:
        """新建一页。kind 是哪种特殊类型，空着是普通的单页。文件名定了就不能改，网址要用它。"""
        if kind and kind not in self.types(db):
            raise Refused("网站没有这种页面")
        if not kinds.FILE_NAME.fullmatch(name):
            raise Refused("文件名用小写字母、数字和横线，横线不放在头尾")
        pid = PAGE + name
        if self._hold(db, pid) or self.store.read(db, f"{self.set('pages')}/{name}.md") is not None:
            raise Refused(f"已经有 {name} 这一页了，换个文件名")
        self._keep(db, None, pid, "", {"meta": {"title": title, "description": "", **({"type": kind, "hidden": False, "fields": {}} if kind else {})}, "body": ""})
        return pid

    def _keep(self, db: Session, row: Draft | None, pid: str, base: str, what: dict) -> Draft:
        row = row or Draft(id=pid, rev=0)
        row.sealed, row.base, row.rev, row.updated = self.vault.seal("writing.draft", json.dumps(what, ensure_ascii=False)), base, row.rev + 1, now_ms()
        db.add(row)
        db.flush()
        return row

    @staticmethod
    def _hold(db: Session, pid: str) -> Draft | None:
        """拿到这篇的锁再读，存草稿和发布同时来时排队。新草稿还没有行可锁，所以按编号锁。"""
        if db.get_bind().dialect.name == "postgresql":
            db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"draft {pid}", 0))))
        return db.get(Draft, pid, populate_existing=True)

    def save(self, db: Session, pid: str, base: str, rev: int, meta: dict, body: str) -> int:
        """存草稿。rev 对不上，说明另一个窗口刚存过，不覆盖它。"""
        row = self._hold(db, pid)
        if (row.rev if row else 0) != rev:
            raise Changed
        if pid.startswith(PAGE) == ("date" in meta):
            raise Refused("单页只有标题和简介，文章还要有日期")
        found = self._found(db, pid)
        if not row and not found:
            raise Missing
        if pid.startswith(PAGE):  # 是哪一种由网站和新建时定，不听交来的
            kind = found[1].get("type") if found else self._draft(row)["meta"].get("type")
            meta = {k: v for k, v in meta.items() if k != "type"} | ({"type": kind} if isinstance(kind, str) else {})
        old = (row.sealed, row.updated) if row else None
        fresh = self._keep(db, row, pid, base, {"meta": meta, "body": body})
        if old:
            self._remember(db, pid, *old, fresh)
        return fresh.rev

    @staticmethod
    def _remember(db: Session, pid: str, sealed: str, at: int, fresh: Draft) -> None:
        """隔一阵留一份以前的；一下子少了一半的，马上留。"""
        last = db.scalar(select(func.max(History.at)).where(History.post_id == pid))
        cut = len(sealed) > 1000 and len(fresh.sealed) * 2 < len(sealed)
        if last is not None and fresh.updated - last < EVERY and not cut:
            return
        db.add(History(post_id=pid, sealed=sealed, at=at))
        db.flush()
        kept = select(History.id).where(History.post_id == pid).order_by(History.id.desc()).limit(KEEP)
        db.execute(delete(History).where(History.post_id == pid, History.id.not_in(kept)))

    def history(self, db: Session, pid: str) -> list[dict]:
        """草稿以前的样子，新的在前。解不开的不列。"""
        out = []
        for row in db.scalars(select(History).where(History.post_id == pid).order_by(History.id.desc())):
            with suppress(Broken):
                kept = self._draft(row)
                out.append({"id": row.id, "at": row.at, "title": kept["meta"]["title"], "size": len(kept["body"])})
        return out

    def once(self, db: Session, pid: str, hid: int) -> dict:
        row = db.get(History, hid)
        if not row or row.post_id != pid:
            raise Missing
        kept, found = self._draft(row), self._found(db, pid)
        return {**kept, "meta": self._full(pid, kept["meta"], found and self._editable(db, pid, found[1])), "at": row.at}

    def drop(self, db: Session, pid: str) -> None:
        row = self._hold(db, pid)
        if not row:
            raise Missing
        self._gone(db, row)

    @staticmethod
    def _gone(db: Session, row: Draft) -> None:
        for table in (DraftImage, History):  # SQLite 默认不管外键，自己来
            db.execute(delete(table).where(table.post_id == row.id))
        db.delete(row)

    def add_image(self, db: Session, pid: str, content: bytes) -> str:
        kind = image_kind(content)
        if not kind:
            raise Refused("只收 PNG 和 WebP 图片")
        if not db.get(Draft, pid):
            raise Missing
        name = f"{secrets.token_hex(6)}.{kind}"
        db.add(DraftImage(name=name, post_id=pid, content=content))
        return name

    def image(self, db: Session, pid: str, name: str) -> bytes:
        row = db.get(DraftImage, name)
        if not row or row.post_id != pid:
            raise Missing
        return row.content

    def _compose(self, db: Session, pid: str, hold: bool = False, at: int | None = None) -> tuple[Draft, str, str, str]:
        """草稿发布后会是什么样：草稿、文件位置、现在的全文、新的全文。"""
        row, found = self._hold(db, pid) if hold else db.get(Draft, pid), self._found(db, pid)
        if not row:
            raise Missing
        kept = self._draft(row)
        sticky, meta, body = self.sticky, kept["meta"], kept["body"].replace("\r\n", "\n")
        if not meta["title"].strip() and not (found and pid.startswith(PAGE) and not found[1].get("title")) or not body.strip():  # 单页原来就没标题的不逼着写
            raise Refused("标题和正文都要写")
        body, kind = body if body.endswith("\n") else body + "\n", self._kind(db, pid, found[1] if found else meta)
        if "fields" in meta and not kind:
            raise Refused(f"网站的 {kinds.FILE} 里没有这种页面了，先不能发布")
        if found:
            path, old, _, text = found
            if why := wrong(old, pid.startswith(PAGE)):
                raise Refused(why)
            before = shown(old, sticky)
            changes = {k: meta[k] or None for k in EDITABLE if k in meta and meta[k] != before[k]}
            if meta.get("hidden", before["hidden"]) != before["hidden"]:
                changes["draft"] = meta["hidden"] or None
            if sticky and not pid.startswith(PAGE) and meta.get("sticky", before["sticky"]) != before["sticky"]:  # 没拨过就不碰，写着数字的还是那个数字
                changes[sticky] = meta["sticky"] or None
            if not pid.startswith(PAGE) or "updated" in old:  # 单页写着哪天改的才更新它。只写到日
                changes["updated"] = self.now(at)[:10]
            if kind:
                changes |= kinds.changed(kind, old, meta.get("fields", {}), self._pictures)
            front = quoted(edit_map(split(text)[0], changes), "password")
        elif pid.startswith(PAGE) and (row.base or "type" in meta and not kind):
            raise Refused("网站里已经没有这一页了")
        elif pid.startswith(PAGE):
            path = f"{self.set('pages')}/{pid.removeprefix(PAGE)}.md"
            front = edit_map("", {"title": meta["title"], "type": kind and kind.type, "description": meta.get("description") or None,
                                  **(kinds.changed(kind, {}, meta.get("fields", {}), self._pictures) if kind else {}), "draft": meta.get("hidden") or None})
        else:
            path = f"{self.set('posts')}/{file_name(meta['title'])}"
            if self.store.read(db, path) is not None:
                path = path.removesuffix(".md") + f" {pid}.md"
            front = edit_map("", {"title": meta["title"], "date": meta["date"], "abbrlink": pid, **{k: meta[k] for k in EDITABLE[2:] if meta[k]},
                                  **({"draft": True} if meta.get("hidden") else {}), **({sticky: True} if sticky and meta.get("sticky") else {})})
        fresh = load(front)
        if why := wrong(fresh, pid.startswith(PAGE)):  # 说明里新写了一行 password: 的，网站也会停下
            raise Refused(why)
        if locked(fresh) and times(front, "password") != 1:
            raise Refused("这篇的 password 要单独写一行，只写一遍")
        return row, path, text if found else "", f"---\n{front}---\n{body}"

    def changes(self, db: Session, pid: str) -> dict:
        row, path, old, new = self._compose(db, pid)
        lines = diff(old, new)
        return {"path": path, "rev": row.rev, "stale": row.base != (version(old.encode()) if old else ""), "lines": lines, "private": private(lines)}

    def publish(self, db: Session, pid: str, rev: int, at: int | None = None) -> str:
        """at 是定好什么时候发，由能力 content 看着时间。"""
        if at is not None and not getattr(self.store, "timed", False):
            raise Refused("定时要用 0.2.0 以上的发布插件")
        row, path, old, new = self._compose(db, pid, hold=True, at=at)
        if row.rev != rev:
            raise Changed
        files = {path: new.encode()}
        for image in db.scalars(select(DraftImage).where(DraftImage.post_id == pid)):
            if image.name in new:  # 正文里删掉的图不带上去
                files[f"public/{self.image_url(pid, image.name)}"] = image.content
        title = self._draft(row)["meta"]["title"]
        self.store.write(db, files, {path: row.base}, f"{'更新' if old else '发布'}{'单页' if pid.startswith(PAGE) else '文章'}：{title}", pid,
                         **({} if at is None else {"at": at}))
        self._gone(db, row)
        return path

    def take_back(self, db: Session, pid: str, files: dict[str, tuple[bytes, str | None]]) -> None:
        """排着队的不发了，放回草稿。已经又写了新草稿的，留新的。"""
        if self._hold(db, pid):
            return
        for content, base in files.values():
            if base is not None:
                front, body = split(content.decode("utf-8"))
                self._keep(db, None, pid, base, {"meta": self._editable(db, pid, load(front)), "body": body})
        db.add_all(DraftImage(name=path.rsplit("/", 1)[1], post_id=pid, content=content) for path, (content, base) in files.items() if base is None)

    def _data(self, db: Session, name: str) -> tuple[str, str | None, str]:
        """资料文件的位置、文字和版本。"""
        path = f"{self.set('data')}/{name}.yml"
        content = self.store.read(db, path)
        if content is not None and words(content) is None:
            raise Refused("这个文件不是 UTF-8 编码，在仓库里转好再来")
        return path, words(content), version(content)

    def data(self, db: Session, name: str) -> dict:
        _, text, now = self._data(db, name)
        if text is None:
            raise Missing
        return {"items": load(text) or [], "base": now}

    def save_data(self, db: Session, name: str, title: str, base: str, items: list[dict], check: bool = False) -> dict:
        path, text, now = self._data(db, name)
        if now != base:
            raise Changed
        fresh = edit_list(text or "", items)
        if check:
            return {"path": path, "lines": (lines := diff(text or "", fresh)), "private": private(lines)}
        if fresh != text:
            self.store.write(db, {path: fresh.encode()}, {path: base}, f"更新{title}")
        return {"base": version(fresh.encode())}
