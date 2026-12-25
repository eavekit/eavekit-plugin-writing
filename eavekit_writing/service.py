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

from .diff import diff
from .files import Broken, Changed, Missing, Refused, version
from .folder import FolderStore
from .private import private
from .store import Draft, DraftImage, History, now_ms
from .yamltext import edit_list, edit_map, load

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


def parse(text: str | None) -> tuple[dict, str]:
    """一篇文章的信息和正文。读不出来的抛 Refused，原因可以直接给站长看。"""
    if text is None:
        raise Refused("不是 UTF-8 编码")
    front, body = split(text)
    meta = load(front)
    if not isinstance(meta, dict) or not (meta.get("title") or meta.get("abbrlink")):
        raise Refused("开头的信息里没有标题")
    return meta, body


def id_of(meta: dict) -> str:
    """和网站算短链接的办法一样：没写 abbrlink 就用标题的 crc32。"""
    given = meta.get("abbrlink")
    return str(given) if given is not None else format(zlib.crc32(str(meta["title"]).encode()), "x")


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
    listed = {k: meta[k] if isinstance(meta.get(k), list) else [str(meta[k])] if meta.get(k) else [] for k in ("tags", "categories")}
    return {"id": id_of(meta), "title": str(meta.get("title", "")), "date": tidy_date(meta.get("date")), "updated": tidy_date(meta.get("updated")),
            "description": str(meta.get("description") or ""), "project": str(meta.get("project") or ""), **listed,
            "locked": bool(meta.get("password")), "hidden": meta.get("draft") is True, "sticky": bool(sticky) and pinned(meta.get(sticky))}


def editable(pid: str, meta: dict, sticky: str) -> dict:
    """给编辑器的那几项。网站没有置顶的，就没有那一项。"""
    seen = shown(meta, sticky)
    return {k: seen[k] for k in (PAGE_KEYS if pid.startswith(PAGE) else (*EDITABLE, "hidden", *(["sticky"] if sticky else [])))}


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
                if not meta.get("password"):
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
        return None if content is None else (path, *parse(words(content)), words(content))

    def pages(self, db: Session) -> list[dict]:
        """单页：关于、更新记录这些。只改已有的。"""
        drafts, out = {d.id: d for d in db.scalars(select(Draft).where(Draft.id.startswith(PAGE)))}, []
        for path, content in self.store.all(db, self.set("pages")).items():
            name = path.rsplit("/", 1)[1].removesuffix(".md")
            row = {"id": PAGE + name, "title": name, "description": "", "updated": "", "edited": PAGE + name in drafts, "broken": False}
            try:
                row |= {k: v for k, v in shown(parse(words(content))[0]).items() if k in ("title", "description", "updated")}
                if row["edited"]:
                    row |= self._draft(drafts[row["id"]])["meta"]
            except Refused as e:
                row["unread"] = e.why
            except Broken:
                row["broken"] = True
            out.append(row)
        return out

    def _draft(self, row: Draft | History) -> dict:
        try:
            return json.loads(self.vault.open("writing.draft", row.sealed))
        except ValueError:
            raise Broken from None

    def _full(self, pid: str, meta: dict, live: dict | None) -> dict:
        """草稿里的信息。以前存的草稿没写置顶，照网站上现在的。"""
        rest = {k: v for k, v in meta.items() if k != "sticky"}
        if pid.startswith(PAGE) or not self.sticky:
            return rest
        return {**rest, "sticky": meta.get("sticky", bool(live and live["sticky"]))}

    def entries(self, db: Session, query: str = "") -> list[dict]:
        (files, bad), drafts = self._read(db), {d.id: d for d in db.scalars(select(Draft).where(~Draft.id.startswith(PAGE)))}
        blank = {"title": "", "date": "", "updated": "", "description": "", "project": "", "tags": [], "categories": [], "locked": False, "hidden": False, "sticky": False}
        names = {path: path.rsplit("/", 1)[1] for path in bad}
        out = [{**blank, "id": path, "title": names[path], "published": True, "edited": False, "unread": why}
               for path, why in bad.items() if query.casefold() in names[path].casefold()]
        for pid in files.keys() | drafts.keys():
            row = shown(files[pid][1], self.sticky) if pid in files else {"id": pid, "locked": False, "hidden": False, "sticky": False, "updated": ""}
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
        live = {"meta": editable(pid, found[1], self.sticky), "body": found[2]} if found else None
        now = version(found[3].encode()) if found else ""
        kept = self._draft(row) if row else None
        if kept:
            kept["meta"] = self._full(pid, kept["meta"], live and live["meta"])
        return {"id": pid, "locked": bool(found and found[1].get("password")), "live": live, "draft": kept, "base": row.base if row else now,
                "now": now, "rev": row.rev if row else 0, "stale": bool(row and row.base != now),
                "images": list(db.scalars(select(DraftImage.name).where(DraftImage.post_id == pid)))}

    def new(self, db: Session, title: str) -> str:
        taken = self._files(db).keys() | set(db.scalars(select(Draft.id)))
        while (pid := secrets.token_hex(4)) in taken:
            pass
        meta = {"title": title, "date": self.now(), "tags": [], "categories": [], "description": "", "project": ""}
        self._keep(db, None, pid, "", {"meta": meta, "body": ""})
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
        if not row and not self._found(db, pid):
            raise Missing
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
        return {**kept, "meta": self._full(pid, kept["meta"], found and shown(found[1], self.sticky)), "at": row.at}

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
        if not meta["title"].strip() or not body.strip():
            raise Refused("标题和正文都要写")
        body = body if body.endswith("\n") else body + "\n"
        if found:
            path, old, _, text = found
            before = shown(old, sticky)
            changes = {k: meta[k] or None for k in EDITABLE if k in meta and meta[k] != before[k]}
            if meta.get("hidden", before["hidden"]) != before["hidden"]:
                changes["draft"] = meta["hidden"] or None
            if sticky and not pid.startswith(PAGE) and meta.get("sticky", before["sticky"]) != before["sticky"]:  # 没拨过就不碰，写着数字的还是那个数字
                changes[sticky] = meta["sticky"] or None
            if not pid.startswith(PAGE) or "updated" in old:  # 单页写着哪天改的才更新它。只写到日
                changes["updated"] = self.now(at)[:10]
            front = edit_map(split(text)[0], changes)
        elif pid.startswith(PAGE):
            raise Refused("网站里已经没有这一页了")
        else:
            path = f"{self.set('posts')}/{file_name(meta['title'])}"
            if self.store.read(db, path) is not None:
                path = path.removesuffix(".md") + f" {pid}.md"
            front = edit_map("", {"title": meta["title"], "date": meta["date"], "abbrlink": pid, **{k: meta[k] for k in EDITABLE[2:] if meta[k]},
                                  **({"draft": True} if meta.get("hidden") else {}), **({sticky: True} if sticky and meta.get("sticky") else {})})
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
                self._keep(db, None, pid, base, {"meta": editable(pid, load(front), self.sticky), "body": body})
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
