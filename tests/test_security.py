"""Только локальный TestClient и временная БД."""

import jwt
import pytest

import main

p = "/api/progress"
a = "/api/auth/"


def test_anonymous(api):
    assert api.get(p).status_code == 401
    assert api.post(a + "refresh").status_code == 401
    assert api.patch(p, json={"card": 0, "version": 0}).status_code == 401


def test_expired(api, monkeypatch):
    monkeypatch.setattr(main, "ACCESS", -1)
    d = {"login": "diver", "password": "Sea_2026"}
    api.post(a + "register", json=d)
    t = api.post(a + "login", json=d).json()["access"]
    api.headers["Authorization"] = "Bearer " + t
    assert api.get(p).status_code == 401
    monkeypatch.setattr(main, "ACCESS", 600)
    api.headers["Authorization"] = "Bearer " + api.post(a + "refresh").json()["access"]
    assert api.get(p).status_code == 200


@pytest.mark.parametrize("part", [1, 2])
def test_damaged(user, part):
    pieces = user.headers["Authorization"].split(".")
    pieces[part] = ("A" if pieces[part][0] != "A" else "B") + pieces[part][1:]
    assert user.get(p, headers={"Authorization": ".".join(pieces)}).status_code == 401


def test_kind(user):
    assert (
        user.get(
            p, headers={"Authorization": "Bearer " + user.cookies["refresh"]}
        ).status_code
        == 401
    )


def test_rotate(user):
    old = user.cookies["refresh"]
    r = user.post(a + "refresh")
    assert r.status_code == 200 and user.cookies["refresh"] != old
    assert (
        "httponly" in r.headers["set-cookie"].lower()
        and "samesite=strict" in r.headers["set-cookie"].lower()
    )
    assert (
        user.post(a + "refresh", headers={"Cookie": "refresh=" + old}).status_code
        == 401
    )


def test_revoke(user):
    old = user.cookies["refresh"]
    assert user.post(a + "logout").status_code == 204
    assert user.get(p).status_code == 401
    assert (
        user.post(a + "refresh", headers={"Cookie": "refresh=" + old}).status_code
        == 401
    )
    with main.db() as c:
        assert c.execute("SELECT active FROM sessions").fetchone()[0] == 0


def test_idor(user):
    uid = user.post(
        a + "register", json={"login": "other", "password": "Sea_2026"}
    ).json()["id"]
    assert user.get(p, params={"uid": uid}).status_code == 403
    assert user.patch(p, json={"uid": uid, "card": 0, "version": 0}).status_code == 422


def test_points(user):
    for score in [-1, 9999]:
        assert (
            user.patch(p, json={"card": 1, "version": 0, "score": score}).status_code
            == 422
        )
    assert user.get(p).json()["score"] == 0


@pytest.mark.parametrize("name", ["<b>test</b>", "d'iver"])
def test_special(api, name):
    assert (
        api.post(
            a + "register", json={"login": name, "password": "Sea_2026"}
        ).status_code
        == 422
    )
    with main.db() as c:
        assert c.execute("SELECT count(*) FROM users").fetchone()[0] == 0


def test_secrets(user):
    with main.db() as c:
        assert (
            c.execute("SELECT password FROM users")
            .fetchone()[0]
            .startswith("$argon2id$")
        )
    claims = jwt.decode(
        user.headers["Authorization"].split()[1], main.key, algorithms=["HS256"]
    )
    assert "password" not in claims


def test_error_body(api):
    r = api.post(a + "login", json={"login": "diver", "password": "short42"})
    assert r.status_code == 422 and "short42" not in r.text


def test_session_marker(user):
    assert user.cookies["sea_session"] == "1"
    assert user.post(a + "logout").status_code == 204
    assert "sea_session" not in user.cookies and "refresh" not in user.cookies
