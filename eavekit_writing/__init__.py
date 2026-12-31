"""写作：文章草稿和发布，友链、项目、奖项、节点，网站文字。声明和接线放这里。"""

from eavekit import Permission, Plugin, Setting

from .api import DATA, build
from .service import Desk
from .store import Base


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
    permissions = (Permission("writing:edit", "编辑文章和资料", "写作"),)
    settings = (
        Setting("writing_folder", "网站文件夹", "", "直接读写此文件夹中的文章。已安装发布插件时无需填写", careful=True),
        Setting("writing_posts", "文章目录", "content/posts"),
        Setting("writing_pages", "单页目录", "content/pages", "例如“关于”“更新记录”"),
        Setting("writing_images", "图片地址", "assets/image/posts", "文件放在 public/ 下面同样的位置"),
        Setting("writing_data", "资料目录", "data", "友链、项目、奖项、节点，和网站文字这些表单的 .yml 文件"),
        Setting("writing_sticky", "置顶字段", "sticky", "文章元信息中的字段名，与网站保持一致；留空则不支持置顶"),
        Setting("writing_hours", "时区", 8, "与 UTC 的时差（小时），用于生成日期，-12 到 14", least=-12, most=14),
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
