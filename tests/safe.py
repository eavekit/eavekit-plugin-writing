"""站点给的能力 vault，假的。单独放一个文件，检查规矩时才不会混在一起。"""
import base64

from eavekit import Plugin


class Safe(Plugin):
    name, protocol, provides = "safe", "0.1", ("vault",)

    def setup(self, kit):
        kit.provide("vault", self)

    def seal(self, use, text):
        return f"{use}|{base64.b64encode(text.encode()[::-1]).decode()}"

    def open(self, use, sealed):
        if not sealed.startswith(f"{use}|"):
            raise ValueError(use)
        return base64.b64decode(sealed.removeprefix(f"{use}|"))[::-1].decode()
