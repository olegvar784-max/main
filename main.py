"""Локальная версия. python -m uvicorn main:app"""

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from game import flip, new_game, view

base = Path(__file__).parent
root = Path(os.environ.get("SEA_HOME", base))
root.mkdir(exist_ok=True, parents=True)
keyfile = root / ".secret"
if not keyfile.exists():
    with keyfile.open("xb") as f:
        keyfile.chmod(0o600)
        f.write(secrets.token_bytes(48))
key = keyfile.read_bytes()
dbpath = root / "sea.sqlite"
passwords = PasswordHasher()
app = FastAPI(title="Наутилус", version="1.0")
ACCESS = int(os.getenv("SEA_ACCESS", 600))
LIFE = 604800
bearer = HTTPBearer(auto_error=False)


@contextmanager
def db():
    con = sqlite3.connect(dbpath, timeout=8)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        with con:
            yield con
    finally:
        con.close()


with db() as c:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY, login TEXT UNIQUE COLLATE NOCASE, password TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS sessions(
        sid TEXT PRIMARY KEY, uid INTEGER REFERENCES users(id), jti TEXT UNIQUE,
        expires INTEGER, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS progress(
        uid INTEGER PRIMARY KEY REFERENCES users(id), state TEXT,
        version INTEGER DEFAULT 0, best INTEGER DEFAULT 0, finished INTEGER DEFAULT 0);
    """)

    if "finished" not in {col[1] for col in c.execute("PRAGMA table_info(progress)")}:
        c.execute("ALTER TABLE progress ADD COLUMN finished INTEGER DEFAULT 0")
        c.execute(
            "UPDATE progress SET finished=1 WHERE best>0 OR json_array_length(state,'$.matched')=12"
        )


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Input):
    login: str = Field(pattern=r"^[A-Za-z0-9_]{3,20}$")
    password: str = Field(min_length=8, max_length=64, pattern=r"\S")


class Version(Input):
    version: int = Field(ge=0)


class Move(Version):
    card: int = Field(ge=0, lt=12)


class Account(BaseModel):
    id: int
    login: str


class Token(Account):
    access: str


class Progress(BaseModel):
    cards: list[int | None]
    matched: list[int]
    moves: int
    pairs: int
    score: int
    won: bool
    best: int
    version: int


class Rank(BaseModel):
    login: str
    best: int


def issue(c, uid, sid, response, old=None):
    now = int(time.time())
    jti = secrets.token_hex(16)
    if old:
        row = c.execute(
            "UPDATE sessions SET jti=?,expires=? WHERE sid=? AND jti=? AND active AND expires>?",
            (jti, now + LIFE, sid, old, now),
        )
        if not row.rowcount:
            raise HTTPException(401, "Сессия истекла")
    else:
        c.execute(
            "INSERT INTO sessions(sid,uid,jti,expires) VALUES (?,?,?,?)",
            (sid, uid, jti, now + LIFE),
        )

    def token(kind, life, ident):
        return jwt.encode(
            dict(sub=str(uid), sid=sid, kind=kind, jti=ident, iat=now, exp=now + life),
            key,
            algorithm="HS256",
        )

    response.set_cookie(
        "refresh",
        token("refresh", LIFE, jti),
        max_age=LIFE,
        httponly=True,
        samesite="strict",
        path="/api/auth",
        secure=os.getenv("SEA_HTTPS") == "1",
    )
    response.set_cookie(
        "sea_session",
        "1",
        max_age=LIFE,
        samesite="strict",
        secure=os.getenv("SEA_HTTPS") == "1",
    )
    name = c.execute("SELECT login FROM users WHERE id=?", (uid,)).fetchone()[0]
    return Token(
        id=uid, login=name, access=token("access", ACCESS, secrets.token_hex(16))
    )


def decode(raw, kind):
    try:
        p = jwt.decode(
            raw or "",
            key,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "sid", "kind", "iat", "jti"]},
        )
        if p["kind"] == kind:
            return p
    except jwt.InvalidTokenError:
        pass
    raise HTTPException(401, "Требуется вход")


def auth(cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    p = decode(cred.credentials if cred else "", "access")
    with db() as c:
        if not c.execute(
            "SELECT 1 FROM sessions WHERE sid=? AND uid=? AND active AND expires>?",
            (p["sid"], p["sub"], int(time.time())),
        ).fetchone():
            raise HTTPException(401, "Сессия закрыта")
    return p


User = Annotated[dict, Depends(auth)]


@app.post("/api/auth/register", status_code=201)
def register(data: Credentials) -> Account:
    hashed = passwords.hash(data.password)
    with db() as c:
        try:
            uid = c.execute(
                "INSERT INTO users(login,password) VALUES (?,?)", (data.login, hashed)
            ).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Логин занят")
        c.execute(
            "INSERT INTO progress(uid,state) VALUES (?,?)",
            (uid, json.dumps(new_game())),
        )
        return Account(id=uid, login=data.login)


@app.post("/api/auth/login")
def login(data: Credentials, response: Response) -> Token:
    with db() as c:
        row = c.execute("SELECT * FROM users WHERE login=?", (data.login,)).fetchone()
        try:
            if row and passwords.verify(row["password"], data.password):
                return issue(c, row["id"], secrets.token_hex(16), response)
        except VerifyMismatchError:
            pass
    raise HTTPException(401, "Проверьте логин и пароль")


@app.post("/api/auth/refresh")
def refresh(response: Response, refresh: str | None = Cookie(None)) -> Token:
    p = decode(refresh, "refresh")
    with db() as c:
        return issue(c, int(p["sub"]), p["sid"], response, p["jti"])


@app.post("/api/auth/logout", status_code=204)
def logout(user: User, response: Response):
    with db() as c:
        c.execute("UPDATE sessions SET active=0 WHERE sid=?", (user["sid"],))
    response.delete_cookie("sea_session")
    response.delete_cookie("refresh", path="/api/auth")


def read(c, user):
    r = c.execute("SELECT * FROM progress WHERE uid=?", (user["sub"],)).fetchone()
    return json.loads(r["state"]), r["version"], r["best"]


@app.get("/api/progress")
def progress(user: User, uid: int | None = None) -> Progress:
    if uid is not None and str(uid) != user["sub"]:
        raise HTTPException(403, "Чужая партия")
    with db() as c:
        g, v, b = read(c, user)
        return Progress(**view(g), version=v, best=b)


def change(user, data):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        g, v, b = read(c, user)
        if data.version != v:
            raise HTTPException(409, "Партия изменилась в другой вкладке")
        if isinstance(data, Move):
            try:
                flip(g, data.card)
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        else:
            g = new_game()
        snap = view(g)
        if snap["won"]:
            b = max(b, snap["score"])
        c.execute(
            "UPDATE progress SET version=?,state=?,best=?,finished=max(finished,?) WHERE uid=?",
            (v + 1, json.dumps(g), b, int(snap["won"]), user["sub"]),
        )
        return Progress(**snap, version=v + 1, best=b)


@app.patch("/api/progress")
def move(user: User, data: Move) -> Progress:
    return change(user, data)


@app.post("/api/progress/reset")
def reset(user: User, data: Version) -> Progress:
    return change(user, data)


@app.get("/api/leaderboard")
def leaders() -> list[Rank]:
    with db() as c:
        return [
            dict(r)
            for r in c.execute(
                "SELECT login,best FROM users JOIN progress ON users.id=uid WHERE finished=1 ORDER BY best DESC, login LIMIT 10"
            )
        ]


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(base / "web/index.html")


app.mount("/web", StaticFiles(directory=base / "web"))


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        status_code=422, content={"detail": "Проверьте поля и допустимые значения"}
    )
