import re
from typing import Annotated, Any, Literal

from eavekit import i18n
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy.orm import Session

from .files import Missing, Refused
from .forms import Forms
from .pictures import Pictures
from .service import Desk
from .shelf import Shelves
from .text import T


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class Meta(Strict):
    title: Short
    date: Annotated[str, StringConstraints(pattern=r"^\d{4}-\d\d-\d\d( \d\d:\d\d:\d\d)?$")]
    tags: list[Short] = Field([], max_length=30)
    categories: list[Short] = Field([], max_length=10)
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    project: Short = ""
    hidden: bool | None = None  # 真的话网站上看不到，不写就不动
    sticky: bool | None = None  # 置顶，不写就不动


class PageMeta(Strict):
    title: Short
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    type: Short | None = None  # 原样带回来的，不听它
    hidden: bool | None = None  # 停用，只有特殊类型的能
    fields: dict[Annotated[str, StringConstraints(max_length=40)], bool | int | Annotated[str, StringConstraints(max_length=20_000)]
                 | Annotated[list[Annotated[str, StringConstraints(max_length=2000)]], Field(max_length=100)] | None] | None = Field(None, max_length=30)


class PageIn(Strict):
    type: Short
    title: Annotated[Short, StringConstraints(min_length=1)]
    name: Annotated[str, StringConstraints(max_length=60)]


class Title(Strict):
    title: Annotated[Short, StringConstraints(min_length=1)]


class DraftIn(Strict):
    base: str = Field(max_length=16)
    rev: int = Field(ge=0)
    meta: Meta | PageMeta
    body: str = Field(max_length=500_000)


Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d\d(-\d\d)?$")]
Name = Annotated[Short, StringConstraints(min_length=1)]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Url = Annotated[str, StringConstraints(max_length=300, pattern=r"^(https?://[^\s/]\S*|/|/[^\s/\\]\S*)$")]


class Link(Strict):
    name: Name
    url: Url
    text: Short = ""
    house: Name | None = None  # 画成哪种房子，有哪几种由网站定
    color: Color | None = None


def _year(value):
    # 网站的 YAML 里只写年份的日期是数字，页面表单交来的是文字，都存成数字
    return int(value) if isinstance(value, str) and re.fullmatch(r"\d{4}", value) else value


Year = Annotated[int, Field(strict=True, ge=1000, le=9999)]
Line = Literal["时间线"]  # i18n: 存在网站里的值。只在时间线上有，别的页不放


class Award(Strict):
    """比赛的奖。组和组里的先后就是文件里的顺序。"""
    date: Annotated[Year | Day, BeforeValidator(_year)] | None = None  # 知道多少写多少
    group: Name
    prize: Name
    name: Name
    url: Url | None = None
    flag: Name | None = None
    only: Line | None = None


class Moment(Strict):
    """时间线上除文章、项目和奖项外的节点。"""
    date: Day
    kind: Name | None = None
    title: Name
    url: Url
    flag: Name | None = None
    mark: Literal["begin", "rest", "school"] | None = None


class Project(Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,39}$")]
    name: Name
    latin: Short | None = None
    tagline: Short
    detail: Short | None = None
    since: Day
    day: Color
    night: Color
    repo: Url | None = None
    page: bool | None = None
    flag: Name | None = None
    only: Line | None = None
    icon: Annotated[str, StringConstraints(max_length=2000)] | None = None


DATA = {"links": (T("data.links"), Link), "projects": (T("data.projects"), Project), "awards": (T("data.awards"), Award), "moments": (T("data.moments"), Moment)}


class PublishIn(Strict):
    rev: int
    at: int | None = None  # 定好什么时候发，毫秒


class Seen(Strict):
    path: str = Field(max_length=500)
    version: str = Field(max_length=16)


class Gone(Strict):
    items: list[Seen] = Field(min_length=1, max_length=100)


class DataIn(Strict):
    base: str = Field(max_length=16)
    items: list[dict] = Field(max_length=500)


class FormIn(Strict):
    base: str = Field(max_length=16)
    values: dict[str, Any] = Field(max_length=200)


def build(host, desk: Desk, data: dict[str, tuple[str, type[BaseModel]]]) -> APIRouter:
    api = APIRouter()
    Db = Annotated[Session, host.db()]
    Me = Annotated[Any, host.user("writing:edit")]
    forms = Forms(desk)
    shelves = Shelves(desk, forms, data)
    pictures = Pictures(desk, data, lambda db: {x["name"]: x["title"] for x in forms.names(db)})

    @api.get("/admin/posts")
    def posts(me: Me, db: Db, q: str = Query("", max_length=100)):
        """文章和草稿列表，能搜标题和正文"""
        return {"items": i18n.local(desk.entries(db, q.strip()))}

    @api.post("/admin/posts", status_code=201)
    def new_post(body: Title, me: Me, db: Db):
        """新建一篇草稿"""
        pid = desk.new(db, body.title)
        host.audit(db, me, "post.new", pid)
        db.commit()
        return i18n.local(desk.open(db, pid))

    @api.get("/admin/posts/{pid}")
    def one_post(pid: str, me: Me, db: Db):
        """打开一篇：已发布的内容和草稿"""
        return i18n.local(desk.open(db, pid))

    @api.post("/admin/posts/{pid}/draft")
    def keep_draft(pid: str, body: DraftIn, me: Me, db: Db):
        """保存草稿。别的窗口先存过就回 409"""
        rev = desk.save(db, pid, body.base, body.rev, body.meta.model_dump(exclude_none=True), body.body)
        db.commit()
        return {"rev": rev}

    @api.post("/admin/posts/{pid}/discard")
    def discard(pid: str, me: Me, db: Db):
        """放弃草稿"""
        desk.drop(db, pid)
        host.audit(db, me, "post.discard", pid)
        db.commit()
        return {"ok": True}

    @api.post("/admin/posts/{pid}/images", status_code=201)
    async def add_image(pid: str, request: Request, me: Me, db: Db):
        """给草稿加一张图"""
        name = desk.add_image(db, pid, await request.body())
        db.commit()
        return {"name": name, "url": f"/{desk.image_url(pid, name)}"}

    @api.get("/admin/posts/{pid}/images/{name}")
    def draft_image(pid: str, name: str, me: Me, db: Db):
        """看草稿里的图"""
        return Response(desk.image(db, pid, name), media_type=f"image/{name.rsplit('.', 1)[-1]}")

    @api.get("/admin/posts/{pid}/history")
    def history(pid: str, me: Me, db: Db):
        """这篇草稿以前的样子，最多 20 份"""
        return {"items": desk.history(db, pid)}

    @api.get("/admin/posts/{pid}/history/{hid}")
    def one_version(pid: str, hid: int, me: Me, db: Db):
        """看以前的一份，要恢复就把它再存一次"""
        return i18n.local(desk.once(db, pid, hid))

    @api.get("/admin/posts/{pid}/changes")
    def changes(pid: str, me: Me, db: Db):
        """发布前看改了哪几行"""
        return i18n.local(desk.changes(db, pid))

    @api.post("/admin/posts/{pid}/publish")
    def publish(pid: str, body: PublishIn, me: Me, db: Db):
        """发布看过的这一版，能定时"""
        path = desk.publish(db, pid, body.rev, body.at)
        host.audit(db, me, "post.publish", pid)
        db.commit()
        return {"path": path, "queued": desk.store.queued}

    @api.get("/admin/pages")
    def pages(me: Me, db: Db):
        """单页列表，和有哪几种特殊类型。打开、存草稿、发布和文章用同样的接口"""
        return i18n.local(desk.pages(db))

    @api.post("/admin/pages", status_code=201)
    def new_page(body: PageIn, me: Me, db: Db):
        """新建一页特殊类型的，先是草稿。type 空着只能建某一条的正文，像 project-甲"""
        if not body.type and not forms.fits(db, body.name):
            raise Refused(T("type.first"))
        pid = desk.new_page(db, body.type, body.title, body.name)
        host.audit(db, me, "page.new", pid)
        db.commit()
        return i18n.local(desk.open(db, pid))

    @api.get("/admin/images")
    def images(me: Me, db: Db):
        """文章里的图片，多大，谁在用"""
        return i18n.local(pictures.all(db))

    @api.post("/admin/images/remove")
    def remove_images(body: Gone, me: Me, db: Db):
        """删掉没人用的图"""
        pictures.remove(db, {x.path: x.version for x in body.items})
        host.audit(db, me, "image.remove", detail=str(len(body.items)))
        db.commit()
        return {"queued": desk.store.queued}

    @api.post("/admin/images/replace")
    async def replace_image(path: Annotated[str, Query(max_length=500)], version: Annotated[str, Query(max_length=16)], request: Request, me: Me, db: Db):
        """更换图片，网址不变。请求体就是图片"""
        pictures.replace(db, path, version, await request.body())
        host.audit(db, me, "image.replace", path[:200])
        db.commit()
        return {"queued": desk.store.queued}

    @api.get("/admin/data/{name}")
    def read_data(name: str, me: Me, db: Db):
        """读一份资料，自带友链、项目、奖项、节点四种"""
        if name not in data:
            raise Missing
        return desk.data(db, name)

    @api.post("/admin/data/{name}")
    def write_data(name: str, body: DataIn, me: Me, db: Db, check: bool = False):
        """写一份资料；带 check=1 只看改动，不写"""
        if name not in data:
            raise Missing
        title, model = data[name]
        try:
            items = [model.model_validate(x).model_dump(exclude_unset=True, exclude_none=True) for x in body.items]
        except ValidationError as e:
            first = e.errors()[0]
            raise HTTPException(422, i18n.local(T("data.bad", where=".".join(map(str, first["loc"]))))) from e
        ids = [x["id"] for x in items if "id" in x]
        if len(ids) != len(set(ids)):
            raise HTTPException(422, i18n.local(T("data.twice")))
        done = desk.save_data(db, name, title, body.base, items, check)
        if not check:
            host.audit(db, me, "data.save", name, str(len(items)))
            db.commit()
            done["queued"] = desk.store.queued
        return i18n.local(done)

    @api.get("/admin/desk")
    def desk_of(me: Me, db: Db, q: str = Query("", max_length=100)):
        """资料的目录：能改的都在哪，怎么分组。带 q 就多一份 found，是找到的那几处"""
        return i18n.local(shelves.all(db, q.strip()))

    @api.get("/admin/forms")
    def all_forms(me: Me, db: Db):
        """网站有哪几份能改的表单：网站文字、赞助这些"""
        return {"items": i18n.local(forms.names(db))}

    @api.get("/admin/words")
    def read_words(me: Me, db: Db):
        """网站文字，和 /admin/forms/words 一样"""
        return i18n.local(forms.read(db, "words"))

    @api.get("/admin/forms/{name}")
    def read_form(name: str, me: Me, db: Db):
        """一份表单：有哪些字段、现在写着什么"""
        return i18n.local(forms.read(db, name))

    def put_form(name: str, body: FormIn, request: Request, me, db: Session, check: bool) -> dict:
        def confirm(what):
            if "step_up" in host.capabilities:
                host.step_up(db, request, me, T("step.change", what=what))

        done = forms.save(db, name, body.base, body.values, check, confirm)
        if not check:
            host.audit(db, me, "words.save" if name == "words" else "form.save", ", ".join(body.values)[:200] if name == "words" else name)
            done["queued"] = desk.store.queued
        return done

    @api.post("/admin/words")
    def write_words(body: FormIn, request: Request, me: Me, db: Db, check: bool = False):
        """改网站文字，和 /admin/forms/words 一样"""
        done = put_form("words", body, request, me, db, check)
        db.commit()
        return i18n.local(done)

    @api.post("/admin/forms/{name}")
    def write_form(name: str, body: FormIn, request: Request, me: Me, db: Db, check: bool = False):
        """改一份表单，只送改了的；带 check=1 只看改动，不写。换收款码这类要重新验证身份"""
        done = put_form(name, body, request, me, db, check)
        db.commit()
        return i18n.local(done)

    return api
