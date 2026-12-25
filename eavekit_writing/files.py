"""内容放在哪：能力 content 的约定，发布插件就提供它；没有就用本机文件夹。写作只认这几样，出错都抛 Refuse。

    on: bool        配好了没有，没配好就当没装
    queued: bool    写的内容是排队等着发，还是马上就生效
    all(db, folder) -> {位置: 内容}          文件夹里的每个 .md
    read(db, path) -> bytes | None           没有这个文件是 None
    write(db, files, expect, message, post)  一次写好几个。expect 是 {位置: 改之前的版本}，对不上就抛 Refuse(409)，一个都不写
"""
import hashlib

from eavekit import Refuse


def version(content: bytes | None) -> str:
    return "" if content is None else hashlib.sha256(content).hexdigest()[:16]


class Changed(Refuse):
    def __init__(self):
        super().__init__("这份内容在别处改过了，先看看新的再存", 409)


class Missing(Refuse):
    def __init__(self):
        super().__init__("没找到", 404)


class Refused(Refuse):
    """不能照做，原因直接给人看。"""

    def __init__(self, why: str):
        super().__init__(why, 422)


class Broken(Refuse):
    def __init__(self):
        super().__init__("这篇草稿解不开，只能丢弃", 500)
