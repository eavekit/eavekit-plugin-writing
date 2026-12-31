"""别的插件提供能力 content 时，写作只管把文件交过去；撤回来的放回草稿。"""
import threading

import pytest
from conftest import OURS
from eavekit import Kit, Plugin, Refuse
from fastapi import FastAPI
from fastapi.testclient import TestClient
from safe import Safe
from samples import OPEN, PNG, edit, publish

from eavekit_writing import Writing


class Shelf:
    on = queued = True

    def __init__(self):
        self.sent = []

    def all(self, db, folder):
        return {"content/posts/建站公告.md": OPEN.encode()}

    def read(self, db, path):
        return self.all(db, "").get(path)

    def write(self, db, files, expect, message, post=""):
        self.sent.append((files, expect, message, post))


class Sender(Plugin):
    name, protocol, provides, emits = "publish", "0.1", ("content",), ("publish.returned",)

    def setup(self, kit):
        self.shelf = Shelf()
        kit.provide("content", self.shelf)


@pytest.fixture
def desk(site):
    sender = Sender()
    kit = Kit(site, [Safe(), sender, Writing()], replace=OURS)
    kit.prepare()
    app = FastAPI()
    app.include_router(kit.router())
    site.kit, site.shelf, site.admin = kit, sender.shelf, TestClient(app, headers={"x-can": "writing:edit"})
    return site


def test_hands_over_and_takes_back(desk):
    pid = desk.admin.post("/admin/posts", json={"title": "撤回"}).json()["id"]
    name = desk.admin.post(f"/admin/posts/{pid}/images", content=PNG).json()["name"]
    edit(desk, pid, {"tags": ["a"]}, f"![图]({name})\n")
    assert publish(desk, f"/admin/posts/{pid}").json()["queued"]
    ((files, expect, message, post),) = desk.shelf.sent
    assert len(files) == 2 and list(expect.values()) == [""] and message == "content: 发布文章“撤回”" and post == pid
    with desk.session() as db:
        desk.kit.emit("publish.returned", db, pid, {path: (content, expect.get(path)) for path, content in files.items()})
        db.commit()
    now = desk.admin.get(f"/admin/posts/{pid}").json()
    assert now["live"] is None and now["draft"]["meta"]["tags"] == ["a"] and now["images"] == [name]


def test_newer_draft_wins(desk):
    edit(desk, "8956865", body="新写的")
    with desk.session() as db:
        desk.kit.emit("publish.returned", db, "8956865", {"content/posts/建站公告.md": (OPEN.encode(), "x")})
        db.commit()
    assert desk.admin.get("/admin/posts/8956865").json()["draft"]["body"] == "新写的"


def test_not_set_up_falls_back_to_the_folder(desk):
    desk.shelf.on = False
    assert desk.admin.get("/admin/posts").status_code == 503


def test_two_saves_at_once_do_not_both_win(site, tmp_path):
    """本机文件夹：两个人同时存同一份，后来的要看到前面的，不能悄悄盖掉。"""
    site.stored["writing_folder"] = str(tmp_path)
    desk = Kit(site, [Safe(), Writing()], replace=OURS).plugins[-1].desk
    gate, said = threading.Barrier(8), []

    def save(n):
        store = desk.store
        gate.wait()
        try:
            store.write(None, {"data/links.yml": b"%d" % n}, {"data/links.yml": ""}, "x")
            said.append("存上")
        except Refuse:
            said.append("改过了")

    crowd = [threading.Thread(target=save, args=(n,)) for n in range(8)]
    [t.start() for t in crowd]
    [t.join() for t in crowd]
    assert sorted(said) == ["存上"] + ["改过了"] * 7


def test_timed_needs_a_newer_publisher(desk):
    edit(desk, "8956865", body="定时")
    rev = desk.admin.get("/admin/posts/8956865").json()["rev"]
    send = lambda: desk.admin.post("/admin/posts/8956865/publish", json={"rev": rev, "at": 4_102_444_800_000})
    assert send().status_code == 422 and desk.admin.get("/admin/images").status_code == 422  # 旧的发布插件
    desk.shelf.timed, old = True, desk.shelf.write
    desk.shelf.write = lambda *a, at=None: (old(*a), desk.shelf.sent.append(at))
    assert send().status_code == 200
    assert desk.shelf.sent[1] == 4_102_444_800_000
    assert "updated: 2100-01-01\n" in next(iter(desk.shelf.sent[0][0].values())).decode()


def test_never_goes_around_a_broken_publish(site, tmp_path):
    """发布插件坏了被跳过时，不退回去直接写服务器上的文件夹。"""
    class Bad(Sender):
        def start(self):
            raise RuntimeError("坏了")

    site.stored["writing_folder"] = str(tmp_path)
    kit = Kit(site, [Safe(), Bad(), Writing()], replace=OURS, tolerate=True)
    kit.prepare()
    kit.start()
    app = FastAPI()
    app.include_router(kit.router())
    got = TestClient(app, headers={"x-can": "writing:edit"}).get("/admin/posts")
    assert "publish" in kit.broken and got.status_code == 503 and "发布插件未启动" in got.json()["detail"]
    kit.stop()
