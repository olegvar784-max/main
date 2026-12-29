import json

import pytest

from main import db

reg = "/api/auth/register"
login = "/api/auth/login"
prog = "/api/progress"
board = "/api/leaderboard"
data = {"login": "diver", "password": "Sea_2026"}


@pytest.mark.parametrize("n,code", [(2, 422), (3, 201), (20, 201), (21, 422)])
def test_length(api, n, code):
    r = api.post(reg, json={**data, "login": "a" * n})
    assert r.status_code == code
    if code == 201:
        assert r.json() == {"login": "a" * n, "id": 1}


@pytest.mark.parametrize("n,code", [(7, 422), (8, 201), (64, 201), (65, 422)])
def test_password(api, n, code):
    assert api.post(reg, json={**data, "password": "x" * n}).status_code == code


def test_spaces(api):
    assert api.post(reg, json={**data, "password": " " * 8}).status_code == 422


def test_duplicate(user):
    assert user.post(reg, json={**data, "login": "DIVER"}).status_code == 409


def test_login(user):
    assert user.post(login, json=data).json()["id"] == 1
    assert user.post(login, json={**data, "password": "wrong123"}).status_code == 401


def test_malformed(api):
    for d in [{}, {"login": "diver"}, {**data, "login": ""}, {**data, "login": 123}]:
        assert api.post(reg, json=d).status_code == 422


def test_routes(api):
    assert api.get(reg).status_code == 405
    assert api.get("/api/missing").status_code == 404


def play(c, seq, version=0):
    for v, i in enumerate(seq, version):
        r = c.patch(prog, json={"version": v, "card": i})
        assert r.status_code == 200
        assert r.json()["version"] == v + 1
    return r.json()


def test_persist(user):
    s = play(user, [0, 6, 2])
    assert user.get(prog).json() == s
    with db() as c:
        row = c.execute("SELECT * FROM progress").fetchone()
        assert row["version"] == 3 and json.loads(row["state"])["matched"] == [0, 6]
        assert json.loads(row["state"])["opened"] == [2]


def test_conflict(user):
    s = play(user, [0])
    assert user.patch(prog, json={"card": 6, "version": 0}).status_code == 409
    assert user.get(prog).json() == s


def test_repeat(user):
    s = play(user, [0])
    assert user.patch(prog, json={"card": 0, "version": 1}).status_code == 400
    assert user.get(prog).json() == s


@pytest.mark.parametrize("card", [-1, 12, True, "3", None, 1.5])
def test_bad_card(user, card):
    assert user.patch(prog, json={"version": 0, "card": card}).status_code == 422
    assert user.get(prog).json()["version"] == 0


def test_edges(user):
    assert play(user, [0, 11])["moves"] == 1


def test_ranking(user):
    assert user.get(board).json() == []
    s = play(user, [i for k in range(6) for i in [k, k + 6]])
    assert s["best"] == 600 and s["won"]
    r = user.post(prog + "/reset", json={"version": 12})
    assert r.json()["best"] == 600 and r.json()["score"] == 0
    assert user.get(board).json() == [{"login": "diver", "best": 600}]


def test_completed_zero(user):
    # Длинная партия с большим числом промахов
    misses = [0, 1, 2, 3] * 60
    s = play(user, misses + [i for k in range(6) for i in [k, k + 6]])
    assert s["score"] == 0 and s["won"]
    assert user.get(board).json() == [{"login": "diver", "best": 0}]
