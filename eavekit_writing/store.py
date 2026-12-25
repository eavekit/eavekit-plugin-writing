import time

from sqlalchemy import BigInteger, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

Number = BigInteger().with_variant(Integer, "sqlite")  # SQLite 只有 INTEGER 会自己编号


def now_ms() -> int:
    return int(time.time() * 1000)


class Base(DeclarativeBase):
    type_annotation_map = {int: BigInteger}


class Draft(Base):
    """草稿，内容加密"""
    __tablename__ = "writing_drafts"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)  # 文章的短链接
    sealed: Mapped[str] = mapped_column(Text)  # 加密：里面可能是加密文章的正文
    base: Mapped[str] = mapped_column(String(16))  # 从仓库里哪一版改起，新文章为空
    rev: Mapped[int]
    updated: Mapped[int] = mapped_column(default=now_ms)


class History(Base):
    """草稿以前的样子，内容加密，草稿没了就跟着删"""
    __tablename__ = "writing_history"
    id: Mapped[int] = mapped_column(Number, primary_key=True, autoincrement=True)
    post_id: Mapped[str] = mapped_column(ForeignKey("writing_drafts.id", ondelete="CASCADE"), index=True)
    sealed: Mapped[str] = mapped_column(Text)
    at: Mapped[int]  # 那一版是什么时候存的


class DraftImage(Base):
    """草稿里新加的图片，发布时和文章一起写进仓库。"""
    __tablename__ = "writing_images"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    post_id: Mapped[str] = mapped_column(ForeignKey("writing_drafts.id", ondelete="CASCADE"), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary)
