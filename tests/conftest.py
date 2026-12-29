import os
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from game import new_game

tmp = TemporaryDirectory()
os.environ["SEA_HOME"] = tmp.name
import main  # noqa: E402


@pytest.fixture
def game():
    g = new_game()
    g["deck"] = list(range(6)) * 2
    return g


@pytest.fixture
def api(tmp_path, monkeypatch, game):
    import shutil

    path = tmp_path / "db"
    shutil.copyfile(main.dbpath, path)
    monkeypatch.setattr(main, "dbpath", path)
    monkeypatch.setattr(main, "new_game", lambda: game)
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def user(api):
    data = {"login": "diver", "password": "Sea_2026"}
    assert api.post("/api/auth/register", json=data).status_code == 201
    r = api.post("/api/auth/login", json=data)
    assert r.status_code == 200
    api.headers["Authorization"] = "Bearer " + r.json()["access"]
    return api
