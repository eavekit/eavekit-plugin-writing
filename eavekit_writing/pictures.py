"""文章里的图片：有哪些、多大、谁在用，换掉和删掉。和文章一样走能力 content，该排队的排队。"""
from urllib.parse import quote, unquote

from sqlalchemy import select
from sqlalchemy.orm import Session

from .files import Broken, Changed, Missing, Refused
from .lock import bare
from .service import PAGE, Desk, id_of, parse, words
from .store import Draft
from .text import T

KINDS = {"png": "png", "webp": "webp", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif"}
SHOWN = {*KINDS, "svg", "avif", "bmp", "ico"}


FORMS = "form"  # 表单里的图放在图片文件夹的这一层，只能在表单里换
TAGGED = T("image.meta")


def _blocks(content: bytes, at: int, order):
    """PNG 和 WebP 都是一块接一块的：每块叫什么，开头写着什么。"""
    while at + 8 <= len(content):
        first, second = content[at : at + 4], content[at + 4 : at + 8]
        name, size = (second, first) if order == "big" else (first, second)
        yield name, content[at + 8 : at + 40]
        size = int.from_bytes(size, order)
        at += 12 + size if order == "big" else 8 + size + size % 2  # PNG 每块后面有 4 字节校验，WebP 凑成双数


def kind_of(content: bytes) -> str:
    """是哪种图。带着拍摄信息的不收，里面可能有拍摄位置。"""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        if any(name == b"eXIf" or head.startswith((b"XML:com.adobe.xmp", b"Raw profile type")) for name, head in _blocks(content, 8, "big")):
            raise Refused(TAGGED)
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        if any(name in (b"EXIF", b"XMP ") for name, _ in _blocks(content, 12, "little")):
            raise Refused(TAGGED)
        return "webp"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if content.startswith(b"\xff\xd8\xff"):
        if b"Exif\0\0" in content or b"http://ns.adobe.com/xap/" in content:
            raise Refused(TAGGED)
        return "jpeg"
    return ""


def ending(path: str) -> str:
    return path.rsplit("/", 1)[-1].rpartition(".")[2].lower()


class Pictures:
    def __init__(self, desk: Desk, data, titles):
        """titles(db) 给出网站自己的那几份表单叫什么：{名字: 标题}。"""
        self.desk, self.data, self.titles = desk, data, titles

    def _found(self, db: Session) -> dict[str, dict]:
        store = self.desk.store
        if not hasattr(store, "listing"):
            raise Refused(T("image.need"))
        return {path: f for path, f in store.listing(db, f"public/{self.desk.set('images').strip('/')}").items() if ending(path) in SHOWN}

    def _texts(self, db: Session) -> tuple[list[tuple[dict, str]], list[dict]]:
        """可能用到图片的每一份：文章、单页、资料，和它们的草稿。读不出标题的也算，免得误删。

        后一半是没读到的：发布插件的 publish_paths 没写到的，和解不开的草稿。它们用没用图不知道。
        """
        desk, out, blind, seen = self.desk, [], [], set()
        for folder, page in ((desk.set("posts"), False), (desk.set("pages"), True)):
            for path, content in desk.store.all(db, folder).items():
                seen.add(path)
                name, text = path.rsplit("/", 1)[1].removesuffix(".md"), content.decode("utf-8", "replace")
                try:
                    meta = parse(words(content), page)[0]
                    who = {"id": PAGE + name if page else id_of(meta), "title": str(bare(meta).get("title") or name)}
                except Refused:
                    who = {"id": path, "title": name}
                out.append(({**who, "draft": False}, text))
        for row in db.scalars(select(Draft)):
            try:
                kept = desk._draft(row)
                meta = kept["meta"]
                out.append(({"id": row.id, "title": meta["title"], "draft": True}, f"{meta.get('description', '')}\n{meta.get('fields', '')}\n{kept['body']}"))
            except Broken:
                blind.append({"id": row.id, "title": T("image.draft", id=row.id), "draft": True})
        known = {f"{desk.set('data')}/{name}.yml": {"id": f"data:{name}", "title": title}
                 for name, title in ({name: title for name, (title, _) in self.data.items()} | self.titles(db)).items()}
        for folder, ends in ((desk.set("posts"), ".md"), (desk.set("pages"), ".md"), (desk.set("data"), ".yml")):
            for path in desk.store.listing(db, folder):  # 连同更里面的
                if path in seen or not path.endswith(ends):
                    continue
                seen.add(path)
                who = {**known.get(path, {"id": path, "title": path.removeprefix(f"{folder}/")}), "draft": False}
                content = desk.store.read(db, path)
                if content is None:
                    blind.append(who)
                else:
                    out.append((who, content.decode("utf-8", "replace")))
        return out, blind

    def _using(self, db: Session, paths) -> tuple[dict[str, list[dict]], list[dict]]:
        """每张图被谁用着，和哪几份没读到。网址写成转义过的也认得，自己文件夹里的图只写文件名也认得。"""
        root = self.desk.set("images").strip("/")
        texts, blind = self._texts(db)
        texts = [(who, text + unquote(text)) for who, text in texts]
        full = [(who, text) for who, text in texts if root in text]
        homes: dict[str, list] = {}
        for who, text in texts:
            homes.setdefault(self.desk.image_url(who["id"]), []).append((who, text))
        out = {}
        for path in paths:
            url = path.removeprefix("public/")
            folder, _, name = url.rpartition("/")
            hits = [who for who, text in full if url in text] + [who for who, text in homes.get(f"{folder}/", []) if name in text]
            out[path] = list({(who["id"], who["draft"]): who for who in hits}.values())
        return out, blind

    def all(self, db: Session) -> dict:
        found = self._found(db)
        using, blind = self._using(db, found)
        items = [{"path": path, "url": f"/{quote(path.removeprefix('public/'))}", "kind": KINDS.get(ending(path), ending(path)), **f, "used": using[path]}
                 for path, f in found.items()]
        return {"items": sorted(items, key=lambda x: -x["size"]), "total": sum(x["size"] for x in items), "unread": blind}

    def remove(self, db: Session, items: dict[str, str]) -> None:
        """items 是 {位置: 看到的版本}。有人用的、换过的都不删，一张不行就都不动。有哪份没读到，就一张都不删。"""
        found, (using, blind) = self._found(db), self._using(db, items)
        for path, seen in items.items():
            if path not in found:
                raise Missing
            if found[path]["version"] != seen:
                raise Changed
            if using[path]:
                raise Refused(T("image.used", title=using[path][0]["title"], name=path.rsplit("/", 1)[1]))
        if blind:
            raise Refused(T("image.blind", title=blind[0]["title"]))
        said = T("msg.remove", names=next(iter(items)).rsplit("/", 1)[1]) if len(items) == 1 else T("msg.remove.many", n=len(items))
        self.desk.store.write(db, dict.fromkeys(items), items, said)

    def replace(self, db: Session, path: str, seen: str, content: bytes) -> None:
        """换成同一种格式的，网址不变，用它的文章都不用改。"""
        if path not in self._found(db):
            raise Missing
        if path.startswith(f"public/{self.desk.set('images').strip('/')}/{FORMS}/"):  # 收款码也在里面，换它要重新验证身份
            raise Refused(T("image.form"))
        want = KINDS.get(ending(path))
        if not want or kind_of(content) != want:
            raise Refused(T("image.same", want=want) if want else T("image.fixed"))
        self.desk.store.write(db, {path: content}, {path: seen}, T("msg.replace", name=path.rsplit("/", 1)[1]))
