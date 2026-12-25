"""一篇文章是不是想加密、写得对不对。和明瓦的 lib/posts.js、晴窗的 deploy/site-auto.py 是同一套规则，改一处要一起改，tests/heads.json 三边都跑。"""
import re

from .diff import clean

SAY = re.compile(r"""(?:^|[\r\n\u2028\u2029])\s*["']?password["']?\s*:""", re.I)


def _secret(key) -> bool:
    return clean(key).strip().lower() == "password"


def locked(value) -> bool:
    """开头里只要写了 password 就是想加密，不管值是什么：0000 不加引号会读成 0，false 会读成假。

    缩进错了，password 会跑到标签、分类或者一段说明里面去，也算。
    """
    left, seen = [value], set()
    while left:
        one = left.pop()
        if isinstance(one, str) and SAY.search(clean(one)) or isinstance(one, dict) and any(map(_secret, one)):
            return True
        if isinstance(one, dict | list) and id(one) not in seen:  # YAML 的 & 和 * 能绕回自己
            seen.add(id(one))
            left += one.values() if isinstance(one, dict) else one
    return False


def wrong(meta: dict, page: bool = False) -> str:
    """加密写得不对的，说要怎么改。明瓦碰到这些会停下，不生成网站。不带密码本身。"""
    if not locked(meta):
        return ""
    if page:
        return "单页不能加密，要加密就写成文章"
    key = next((k for k in meta if _secret(k)), None)
    if key not in (None, "password"):
        return "要加密的话，这篇的 password 要用半角小写，前后不留空"
    if key and (not isinstance(meta[key], str) or not meta[key].strip()):
        return "这篇的 password 要写成两边加引号的文字，不能空着"
    if any(locked(v) for k, v in meta.items() if k != "password"):
        return "这篇的 password 写到别的项里面去了，要单独写一行，前面不缩进"
    return ""


def bare(meta: dict) -> dict:
    """去掉写着密码的那几项，剩下的才能给人看。"""
    return {k: v for k, v in meta.items() if not _secret(k) and not locked(v)}
