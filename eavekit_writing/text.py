"""后端的文字：T("键", 参数=值)。中英文在 locales/ 里，键和参数要一样，检查工具会核对。"""

import json
from collections.abc import Iterable

from eavekit import i18n

T = i18n.of(__package__)


class Words(i18n.Text):
    """各种语言都已经写好的文字。"""

    words: dict[str, str]

    def to(self, lang: str) -> str:
        return self.words.get(i18n.near(lang, (i18n.SOURCE, *self.words)), str(self))


def told(text: str) -> str | None:
    """这句话的其他语言。只有中文的是空。"""
    if not isinstance(text, i18n.Text):
        return None
    have = text.words if hasattr(text, "words") else text.catalog
    other = {k: said for k in have if k != i18n.SOURCE and (said := text.to(k)) != text}
    return json.dumps(other, ensure_ascii=False, sort_keys=True) if other else None


def every(text: str) -> set[str]:
    """这句话各种语言的写法。"""
    return {str(text), *(json.loads(said).values() if (said := told(text)) else ())}


def join(some: Iterable[str], by: str = "\n") -> str:
    """几句连成一段，空的不要，各种语言各连各的。"""
    have = [x for x in some if x]
    out = Words(by.join(have))
    langs = {k for x in have if isinstance(x, i18n.Text) for k in (x.words if hasattr(x, "words") else x.catalog)} - {i18n.SOURCE}
    out.words = {k: (by.to(k) if isinstance(by, i18n.Text) else by).join(x.to(k) if isinstance(x, i18n.Text) else x for x in have) for k in langs}
    return out
