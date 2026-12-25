import pytest
from eavekit import Refuse, check

from eavekit_example import service


def test_write_and_read(client):
    assert client.post("/example", params={"text": "一"}).status_code == 200
    assert [r["text"] for r in client.get("/example").json()["rows"]] == ["一"]


@pytest.mark.parametrize("method,path,perm", [("GET", "/example", None), ("POST", "/example?text=x", "example:edit")])
def test_who_may(client, method, path, perm):
    del client.headers["x-can"]
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"x-can": ""}).status_code == (403 if perm else 200)


def test_full(client, site):
    site.stored["example_max"] = "1"
    client.post("/example", params={"text": "一"})
    got = client.post("/example", params={"text": "二"})
    assert got.status_code == 409 and "最多 1 条" in got.json()["detail"]


def test_trim(kit, site):
    with site.session() as db:
        service.add(db, 1, "", 9)
        service.add(db, 1, "留着", 9)
        db.commit()
        kit.run_tasks(db)
        assert [r["text"] for r in service.rows(db)] == ["留着"]


def test_functions_do_not_commit(kit, site):
    """给别的插件用的函数，提交由调用的一方来。"""
    with site.session() as db, check.no_commit(db):
        service.add(db, 1, "一", 9)
        with pytest.raises(Refuse):
            service.add(db, 1, "二", 1)
        service.trim(db)
