import os
import tempfile
import threading
from pathlib import Path

from sqlalchemy.orm import Session

from .files import Changed, version


class FolderStore:
    """直接读写一个文件夹。"""
    on, queued = True, False

    def __init__(self, root: str | Path, lock: threading.Lock):
        self.root, self._lock = Path(root).resolve(), lock

    def _at(self, path: str) -> Path:
        file = (self.root / path).resolve()
        if not file.is_relative_to(self.root):
            raise ValueError("路径超出内容文件夹")  # i18n: 程序错误，不给人看
        return file

    def all(self, db: Session, folder: str) -> dict[str, bytes]:
        return {f"{folder}/{f.name}": f.read_bytes() for f in sorted(self._at(folder).glob("*.md"))}

    def read(self, db: Session, path: str) -> bytes | None:
        file = self._at(path)
        return file.read_bytes() if file.is_file() else None

    def listing(self, db: Session, folder: str) -> dict[str, dict]:
        out = {}
        for file in sorted(self._at(folder).rglob("*")):
            if file.is_file() and file.resolve().is_relative_to(self.root):
                content = file.read_bytes()
                out[file.relative_to(self.root).as_posix()] = {"size": len(content), "version": version(content), "waiting": False}
        return out

    def write(self, db: Session, files: dict[str, bytes | None], expect: dict[str, str], message: str, post: str = "") -> None:
        with self._lock:
            for path, old in expect.items():
                if version(self.read(db, path)) != old:
                    raise Changed
            for path, content in files.items():
                if content is None:
                    self._at(path).unlink(missing_ok=True)
                else:
                    self._put(self._at(path), content)

    @staticmethod
    def _put(file: Path, content: bytes) -> None:
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=file.parent)
        try:
            with os.fdopen(handle, "wb") as out:
                out.write(content)
            os.chmod(temp, 0o644)
            os.replace(temp, file)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
