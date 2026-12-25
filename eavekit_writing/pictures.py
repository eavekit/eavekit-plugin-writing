"""文章里的图片：有哪些、多大、谁在用，换掉和删掉。和文章一样走能力 content，该排队的排队。"""
from urllib.parse import quote, unquote

from sqlalchemy import select
from sqlalchemy.orm import Session

from .files import Broken, Changed, Missing, Refused
from .service import PAGE, Desk, id_of, parse, words
from .store import Draft

KINDS = {"png": "png", "webp": "webp", "jpg": "jpeg", "jpeg": "jpeg", "gif": "gif"}
SHOWN = {*KINDS, "svg", "avif", "bmp", "ico"}


def kind_of(content: bytes) -> str:
    """是哪种图。带着拍摄信息的 JPEG 不收，里面可能有拍摄位置。"""
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "webp"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if content.startswith(b"\xff\xd8\xff"):
        if b"Exif\0\0" in content or b"http://ns.adobe.com/xap/" in content:
            raise Refused("这张图带着拍摄信息，去掉再传")
        return "jpeg"
    return ""


def ending(path: str) -> str:
    return path.rsplit("/", 1)[-1].rpartition(".")[2].lower()


class Pictures:
    def __init__(self, desk: Desk, data):
        self.desk, self.data = desk, data

    def _found(self, db: Session) -> dict[str, dict]:
        store = self.desk.store
        if not hasattr(store, "listing"):
            raise Refused("管图片要用 0.2.0 以上的发布插件")
        return {path: f for path, f in store.listing(db, f"public/{self.desk.set('images').strip('/')}").items() if ending(path) in SHOWN}

    def _texts(self, db: Session) -> list[tuple[dict, str]]:
        """可能用到图片的每一份：文章、单页、资料，和它们的草稿。读不出标题的也算，免得误删。"""
        desk, out = self.desk, []
        for folder, page in ((desk.set("posts"), False), (desk.set("pages"), True)):
            for path, content in desk.store.all(db, folder).items():
                name, text = path.rsplit("/", 1)[1].removesuffix(".md"), content.decode("utf-8", "replace")
                try:
                    meta = parse(words(content))[0]
                    who = {"id": PAGE + name if page else id_of(meta), "title": str(meta.get("title") or name)}
                except Refused:
                    who = {"id": path, "title": name}
                out.append(({**who, "draft": False}, text))
        for row in db.scalars(select(Draft)):
            try:
                kept = desk._draft(row)
                out.append(({"id": row.id, "title": kept["meta"]["title"], "draft": True}, f"{kept['meta'].get('description', '')}\n{kept['body']}"))
            except Broken:
                continue
        for name, (title, _) in self.data.items():
            if content := desk.store.read(db, f"{desk.set('data')}/{name}.yml"):
                out.append(({"id": f"data:{name}", "title": title, "draft": False}, content.decode("utf-8", "replace")))
        return out

    def _using(self, db: Session, paths) -> dict[str, list[dict]]:
        """每张图被谁用着。网址写成转义过的也认得，自己文件夹里的图只写文件名也认得。"""
        root = self.desk.set("images").strip("/")
        texts = [(who, text + unquote(text)) for who, text in self._texts(db)]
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
        return out

    def all(self, db: Session) -> dict:
        found = self._found(db)
        using = self._using(db, found)
        items = [{"path": path, "url": f"/{quote(path.removeprefix('public/'))}", "kind": KINDS.get(ending(path), ending(path)), **f, "used": using[path]}
                 for path, f in found.items()]
        return {"items": sorted(items, key=lambda x: -x["size"]), "total": sum(x["size"] for x in items)}

    def remove(self, db: Session, items: dict[str, str]) -> None:
        """items 是 {位置: 看到的版本}。有人用的、换过的都不删，一张不行就都不动。"""
        found, using = self._found(db), self._using(db, items)
        for path, seen in items.items():
            if path not in found:
                raise Missing
            if found[path]["version"] != seen:
                raise Changed
            if using[path]:
                raise Refused(f"“{using[path][0]['title']}”还在用 {path.rsplit('/', 1)[1]}")
        names = next(iter(items)).rsplit("/", 1)[1] if len(items) == 1 else f"{len(items)} 张没用到的"
        self.desk.store.write(db, dict.fromkeys(items), items, f"删掉图片：{names}")

    def replace(self, db: Session, path: str, seen: str, content: bytes) -> None:
        """换成同一种格式的，网址不变，用它的文章都不用改。"""
        if path not in self._found(db):
            raise Missing
        want = KINDS.get(ending(path))
        if not want or kind_of(content) != want:
            raise Refused(f"要换成同一种格式的，这张是 {want}" if want else "这种图不能在这里换")
        self.desk.store.write(db, {path: content}, {path: seen}, f"换图片：{path.rsplit('/', 1)[1]}")
