"""发布前看一眼新加的几行里有没有像手机号、身份证号的。只提醒，发不发由人定。"""
import re
from datetime import date

from .text import T

PHONE = re.compile(r"(?<![\w.])(?:\+?86[ -]?)?1[3-9]\d[ -]?\d{4}[ -]?\d{4}(?![\w])", re.ASCII)
CARD = re.compile(r"(?<!\w)\d{17}[\dXx](?!\w)", re.ASCII)
WEIGHT = (7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2)


def _card(text: str) -> bool:
    """生日和最后一位校验码都对得上才算，免得把别的长数字认成证件号。"""
    try:
        date(int(text[6:10]), int(text[10:12]), int(text[12:14]))
    except ValueError:
        return False
    return "10X98765432"[sum(int(n) * w for n, w in zip(text, WEIGHT, strict=False)) % 11] == text[-1].upper()


def private(lines: list[list[str]]) -> list[str]:
    """lines 是 diff 给的。只看新加的，原来就有的不再说。"""
    added = [text for kind, text in lines if kind == "a"]
    return [name for name, hit in ((T("phone"), any(PHONE.search(t) for t in added)), (T("card"), any(_card(x) for t in added for x in CARD.findall(t)))) if hit]
