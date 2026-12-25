"""示例插件：记几条短便签。声明和接线放这里，表在 store.py，做事的函数在 service.py。"""

from eavekit import Permission, Plugin, Setting, Task
from fastapi import APIRouter

from . import service, store


class Example(Plugin):
    name = "example"
    title = "示例"
    protocol = "0.1"
    version = "0.1.0"
    metadata = store.meta
    permissions = (Permission("example:edit", "写示例", "示例"),)
    settings = (Setting("example_max", "最多几条", 100, "到了就不能再写"),)
    tasks = (Task("清理空的示例", "trim", minutes=60),)

    def trim(self, db):
        service.trim(db)
        db.commit()

    def routers(self):
        host = self.kit.host
        api = APIRouter(prefix="/example")

        @api.get("")
        def some(me=host.user(), db=host.db()):
            return {"rows": service.rows(db)}

        @api.post("")
        def add(text: str, me=host.user("example:edit"), db=host.db()):
            new = service.add(db, me.id, text, host.setting("example_max"))
            db.commit()
            return {"id": new}

        return [api]
