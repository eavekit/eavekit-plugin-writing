"""写文章和改资料。草稿只在后台数据库里，点发布才写进网站仓库。"""
import json
import re
import secrets
import threading
import zlib
from datetime import datetime, timedelta, timezone

from eavekit import Refuse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .diff import diff
from .files import Broken, Changed, Missing, Refused, version
from .folder import FolderStore
from .store import Draft, DraftImage, now_ms
from .yamltext import edit_list, edit_map, load

EDITABLE = ("title", "date", "tags", "categories", "description", "project")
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


def shown(meta: dict) -> dict:
    """给页面看的部分。密码不往外给，只说有没有。"""
    listed = {k: meta[k] if isinstance(meta.get(k), list) else [str(meta[k])] if meta.get(k) else [] for k in ("tags", "categories")}
    return {"id": id_of(meta), "title": str(meta.get("title", "")), "date": tidy_date(meta.get("date")), "updated": tidy_date(meta.get("updated")),
            "description": str(meta.get("description") or ""), "project": str(meta.get("project") or ""), **listed,
            "locked": bool(meta.get("password")), "hidden": meta.get("draft") is True}


class Desk:
    def __init__(self, kit):
        self.kit, self._lock = kit, threading.Lock()  # 写本机文件夹时一个一个来

    def set(self, key: str):
        return self.kit.host.setting(f"writing_{key}")

    @property
    def vault(self):
        return self.kit.service("vault")

    @property
    def store(self):
        """每次现取：有配好的能力 content 就用它，没有就用本机文件夹。"""
        found = self.kit.service("content")
        if found and found.on:
            return found
        if not (folder := self.set("folder")):
            raise Refuse("没有地方放文章，装上发布插件并填好仓库，或者填 writing_folder", 503)
        return FolderStore(folder, self._lock)

    def now(self) -> str:
        return datetime.now(timezone(timedelta(hours=self.set("hours")))).strftime("%Y-%m-%d %H:%M:%S")

    def image_url(self, pid: str, name: str = "") -> str:
        return f"{self.set('images').strip('/')}/{pid}/{name}"

    def _read(self, db: Session) -> tuple[dict[str, tuple[str, dict, str, str]], dict[str, str]]:
        """读得出来的文章，和读不出来的 {位置: 原因}。坏一篇不影响别的。"""
        out, bad = {}, {}
        for path, content in self.store.all(db, self.set("posts")).items():
            try:
                meta, body = parse(text := words(content))
                out[id_of(meta)] = (path, meta, body, text)
            except Refused as e:
                bad[path] = e.why
        return out, bad

    def _files(self, db: Session) -> dict[str, tuple[str, dict, str, str]]:
        return self._read(db)[0]

    def _draft(self, row: Draft) -> dict:
        try:
            return json.loads(self.vault.open("writing.draft", row.sealed))
        except ValueError:
            raise Broken from None

    def entries(self, db: Session, query: str = "") -> list[dict]:
        (files, bad), drafts = self._read(db), {d.id: d for d in db.scalars(select(Draft))}
        blank = {"title": "", "date": "", "updated": "", "description": "", "project": "", "tags": [], "categories": [], "locked": False, "hidden": False}
        names = {path: path.rsplit("/", 1)[1] for path in bad}
        out = [{**blank, "id": path, "title": names[path], "published": True, "edited": False, "unread": why}
               for path, why in bad.items() if query.casefold() in names[path].casefold()]
        for pid in files.keys() | drafts.keys():
            row = shown(files[pid][1]) if pid in files else {"id": pid, "locked": False, "hidden": False, "updated": ""}
            text = files[pid][2] if pid in files else ""
            if pid in drafts:
                try:
                    kept = self._draft(drafts[pid])
                    row, text = {**row, **kept["meta"]}, kept["body"]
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
        found, row = self._files(db).get(pid), db.get(Draft, pid)
        if not found and not row:
            raise Missing
        live = {"meta": {k: v for k, v in shown(found[1]).items() if k in EDITABLE}, "body": found[2]} if found else None
        now = version(found[3].encode()) if found else ""
        kept = self._draft(row) if row else None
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
        if not row and pid not in self._files(db):
            raise Missing
        return self._keep(db, row, pid, base, {"meta": meta, "body": body}).rev

    def drop(self, db: Session, pid: str) -> None:
        row = self._hold(db, pid)
        if not row:
            raise Missing
        self._gone(db, row)

    @staticmethod
    def _gone(db: Session, row: Draft) -> None:
        db.execute(delete(DraftImage).where(DraftImage.post_id == row.id))  # SQLite 默认不管外键，自己来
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

    def _compose(self, db: Session, pid: str, hold: bool = False) -> tuple[Draft, str, str, str]:
        """草稿发布后会是什么样：草稿、文件位置、现在的全文、新的全文。"""
        row, found = self._hold(db, pid) if hold else db.get(Draft, pid), self._files(db).get(pid)
        if not row:
            raise Missing
        kept = self._draft(row)
        meta, body = kept["meta"], kept["body"].replace("\r\n", "\n")
        if not meta["title"].strip() or not body.strip():
            raise Refused("标题和正文都要写")
        body = body if body.endswith("\n") else body + "\n"
        if found:
            path, old, _, text = found
            before = shown(old)
            changes = {k: meta[k] or None for k in EDITABLE if meta[k] != before[k]}
            front = edit_map(split(text)[0], {**changes, "updated": self.now()})
        else:
            path = f"{self.set('posts')}/{file_name(meta['title'])}"
            if self.store.read(db, path) is not None:
                path = path.removesuffix(".md") + f" {pid}.md"
            front = edit_map("", {"title": meta["title"], "date": meta["date"], "abbrlink": pid, **{k: meta[k] for k in EDITABLE[2:] if meta[k]}})
        return row, path, text if found else "", f"---\n{front}---\n{body}"

    def changes(self, db: Session, pid: str) -> dict:
        row, path, old, new = self._compose(db, pid)
        return {"path": path, "rev": row.rev, "stale": row.base != (version(old.encode()) if old else ""), "lines": diff(old, new)}

    def publish(self, db: Session, pid: str, rev: int) -> str:
        row, path, old, new = self._compose(db, pid, hold=True)
        if row.rev != rev:
            raise Changed
        files = {path: new.encode()}
        for image in db.scalars(select(DraftImage).where(DraftImage.post_id == pid)):
            if image.name in new:  # 正文里删掉的图不带上去
                files[f"public/{self.image_url(pid, image.name)}"] = image.content
        title = self._draft(row)["meta"]["title"]
        self.store.write(db, files, {path: row.base}, f"{'更新' if old else '发布'}文章：{title}", pid)
        self._gone(db, row)
        return path

    def take_back(self, db: Session, pid: str, files: dict[str, tuple[bytes, str | None]]) -> None:
        """排着队的不发了，放回草稿。已经又写了新草稿的，留新的。"""
        if self._hold(db, pid):
            return
        for content, base in files.values():
            if base is not None:
                front, body = split(content.decode("utf-8"))
                self._keep(db, None, pid, base, {"meta": {k: v for k, v in shown(load(front)).items() if k in EDITABLE}, "body": body})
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
            return {"path": path, "lines": diff(text or "", fresh)}
        if fresh != text:
            self.store.write(db, {path: fresh.encode()}, {path: base}, f"更新{title}")
        return {"base": version(fresh.encode())}
