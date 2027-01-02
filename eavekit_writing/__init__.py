"""写作：文章草稿和发布，友链、项目、奖项、节点，网站文字。声明和接线放这里。"""

from eavekit import Permission, Plugin, Setting

from .api import DATA, build
from .service import Desk
from .store import Base
from .text import T


class Writing(Plugin):
    name = "writing"
    title = "写作"
    tags = ("内容", "网站")
    protocol = "0.1"
    version = "0.2.20"
    project = "eavekit/eavekit-plugin-writing"
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    suggests = ("eavekit/eavekit-plugin-publish >=0.2,<0.3",)
    needs = ("vault",)
    uses = ("content",)
    metadata = Base.metadata
    sealed = (("writing_drafts", "sealed", "writing.draft"), ("writing_history", "sealed", "writing.draft"))
    permissions = (Permission("writing:edit", T("perm.edit"), T("plugin.title")),)
    settings = (
        Setting("writing_folder", T("set.folder"), "", T("set.folder.help"), careful=True),
        Setting("writing_posts", T("set.posts"), "content/posts"),
        Setting("writing_pages", T("set.pages"), "content/pages", T("set.pages.help")),
        Setting("writing_images", T("set.images"), "assets/image/posts", T("set.images.help")),
        Setting("writing_data", T("set.data"), "data", T("set.data.help")),
        Setting("writing_sticky", T("set.sticky"), "sticky", T("set.sticky.help")),
        Setting("writing_hours", T("set.hours"), 8, T("set.hours.help"), least=-12, most=14),
    )
    on = {"publish.returned": "take_back"}
    large_bodies = (("POST", "/admin/posts/{pid}/draft"), ("POST", "/admin/posts/{pid}/images"), ("POST", "/admin/data/{name}"),
                    ("POST", "/admin/words"), ("POST", "/admin/forms/{name}"),
                    ("POST", "/admin/images/replace"))

    def __init__(self, data=None):
        """data 是有哪几种资料：{文件名: (叫什么, pydantic 模型)}，不给就是自带的四种。"""
        self.data = data or DATA

    def setup(self, kit):
        self.kit, self.desk = kit, Desk(kit)

    def take_back(self, db, pid, files):
        self.desk.take_back(db, pid, files)

    def routers(self):
        return [build(self.kit.host, self.desk, self.data)]
