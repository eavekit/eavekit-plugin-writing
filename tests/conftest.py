"""一个假的站点。默认用 SQLite，EAVEKIT_TEST_DB 指到 PostgreSQL 的空库就换成它，会清空那个库的 public。"""

import os

import pytest
from eavekit import Host, Kit
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
from safe import Safe
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import QueuePool

from eavekit_writing import Writing

PG = os.environ.get("EAVEKIT_TEST_DB")
# 能力由假的站点自己给，和真站点在 site.toml 里写 [replace] 一样
OURS = {"eavekit/eavekit-plugin-safety": "site"}


class Me:
    id = 1

    def __init__(self, perms=()):
        self.perms = set(perms)


class Site(Host):
    """请求头 x-can 写着有哪些权限，不带就是没登录。"""

    def __init__(self, folder):
        # 只有一个连接：一个请求占了两个就会卡住，测试里马上能发现
        self.eng = create_engine(PG or f"sqlite:///{folder}/t.db", poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=3)
        self.stored, self.log = {}, []
        if PG:
            with self.eng.begin() as c:
                c.execute(text("DROP SCHEMA public CASCADE"))
                c.execute(text("CREATE SCHEMA public"))

    def engine(self):
        return self.eng

    def session(self):
        return Session(self.eng)

    def db(self):
        def get():
            with self.session() as db:
                yield db

        return Depends(get)

    def user(self, *perms):
        def who(x_can: str | None = Header(None)):
            if x_can is None:
                raise HTTPException(401)
            if set(perms) - set(x_can.split()):
                raise HTTPException(403)
            return Me(x_can.split())

        return Depends(who)

    def can(self, user, perm):
        return perm in user.perms

    def setting(self, key, default=None):
        return self.stored.get(key, default)

    def audit(self, db, user, action, target="", detail="", request=None):
        self.log.append((action, target))


@pytest.fixture
def site(tmp_path):
    it = Site(tmp_path)
    yield it
    it.eng.dispose()


@pytest.fixture
def kit(site):
    it = Kit(site, [Safe(), Writing()], replace=OURS)
    it.prepare()
    it.start()
    yield it
    it.stop()


@pytest.fixture
def client(kit):
    app = FastAPI()
    app.include_router(kit.router())
    return TestClient(app, headers={"x-can": "writing:edit"})
