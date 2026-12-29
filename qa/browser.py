"""Два движка, три окна, реальный сервер и временная SQLite."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

url = "http://127.0.0.1:8031"
out = Path("results")
out.mkdir(exist_ok=True)
password = "Ocean2026"


def get_state(home, name):
    with sqlite3.connect(Path(home) / "sea.sqlite") as c:
        state, v, b = c.execute(
            "SELECT state,version,best FROM progress JOIN users ON id=uid WHERE login=?",
            (name,),
        ).fetchone()
        return json.loads(state), v, b


def sign(p, name, register=False):
    p.goto(url, wait_until="networkidle")
    if register:
        p.click("#mode")
    p.fill("#login", name)
    p.fill("#password", password)
    p.click("#enter")
    expect(p.locator("#play")).to_be_visible()


def run(b, engine, w, h, home):
    c = b.new_context(viewport={"width": w, "height": h})
    p = c.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    prefix = f"{engine}-{w}"
    name = f"Diver_{engine[:2]}{w}"
    p.goto(url, wait_until="networkidle")
    assert not p.evaluate(
        'performance.getEntriesByType("resource").some(r=>r.name.endsWith("/refresh"))'
    )
    if w == 1366:
        p.screenshot(path=out / (prefix + "-login.png"))
    sign(p, name, True)
    board = p.locator(".card")
    assert board.count() == 12 and p.evaluate("document.body.scrollWidth") <= w
    assert board.last.evaluate("el=>el.getBoundingClientRect().bottom") <= h
    g, _, _ = get_state(home, name)
    order = sorted(range(12), key=lambda i: g["deck"][i])

    def choose(i, keyboard=False):
        with p.expect_response("**/api/progress") as res:
            if keyboard:
                board.nth(i).press("Enter")
            else:
                board.nth(i).click()
        assert res.value.status == 200
        expect(board.nth(i)).to_have_class(
            "card done" if i in res.value.json()["matched"] else "card open"
        )

    choose(order[0], True)
    p.reload(wait_until="networkidle")
    expect(board.nth(order[0])).to_have_class("card open")
    choose(order[1], True)
    assert p.evaluate('document.activeElement.matches(".card:enabled")')
    expect(p.locator("#score")).to_have_text("100")
    p.click("#exit")
    expect(p.locator("#gate")).to_be_visible()
    c.close()
    c = b.new_context(viewport={"width": w, "height": h})
    p = c.new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    sign(p, name)
    board = p.locator(".card")
    expect(p.locator("#pairs")).to_have_text("1 / 6")
    if engine == "chromium" and w == 1366:
        t = c.new_page()
        t.goto(url, wait_until="networkidle")
        expect(t.locator("#play")).to_be_visible()
        choose(order[2])
        with t.expect_response("**/api/progress") as res:
            t.locator(".card").nth(order[4]).click()
        assert res.value.status == 409
        expect(t.locator(".card").nth(order[2])).to_have_class("card open")
        t.screenshot(path=out / "conflict.png")
        t.close()
        assert get_state(home, name)[1] == 3
        c.set_offline(True)
        board.nth(order[3]).click()
        expect(p.locator("#message")).to_contain_text("Нет связи")
        p.screenshot(path=out / "offline.png")
        assert get_state(home, name)[1] == 3
        c.set_offline(False)
        p.reload(wait_until="networkidle")
        expect(board.nth(order[2])).to_have_class("card open")
        print("PASS conflict HTTP 409, offline, reload, database v3")
        # Проверяем реальное истечение короткого Access Token в браузере
        time.sleep(4.1)
        with p.expect_response("**/api/auth/refresh") as tok:
            board.nth(order[3]).click()
        assert tok.value.status == 200
        expect(p.locator("#pairs")).to_have_text("2 / 6")
        print("PASS JWT automatic renewal and retry, v4")
    else:
        choose(order[2])
        choose(order[3])
    choose(order[4])
    p.screenshot(path=out / (prefix + ".png"), full_page=True)
    for i in order[5:]:
        choose(i)
    expect(p.locator("#score")).to_have_text("600")
    expect(p.locator("#info")).to_contain_text("Все пары")
    assert get_state(home, name)[1:] == (12, 600)
    if w == 1366:
        p.screenshot(path=out / (prefix + "-win.png"))
    p.click("#ranking")
    expect(p.locator("#list")).to_contain_text(name)
    if w == 1366:
        p.screenshot(path=out / (prefix + "-records.png"))
    p.click("#close")
    p.click("#reset")
    expect(p.locator("#score")).to_have_text("0")
    expect(p.locator("#best")).to_have_text("600")
    assert not errors, errors
    print(
        "PASS",
        engine,
        b.version,
        w,
        h,
        "F5, keyboard, logout, login, victory, ranking, reset, DB",
        flush=True,
    )
    c.close()


with tempfile.TemporaryDirectory() as home:
    srv = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--port",
            "8031",
            "--log-level",
            "error",
        ],
        env={**os.environ, "SEA_HOME": home, "SEA_ACCESS": "4"},
    )
    try:
        for _ in range(60):
            try:
                httpx.get(url, trust_env=False).raise_for_status()
                break
            except httpx.ConnectError:
                time.sleep(0.2)
        with sync_playwright() as pw:
            for engine in ["chromium", "firefox"]:
                opts = {}
                if engine == "chromium" and os.getenv("QA_CHROME"):
                    opts = {
                        "executable_path": os.environ["QA_CHROME"],
                        "args": ["--disable-gpu"],
                    }
                b = getattr(pw, engine).launch(**opts)
                for w, h in [(1366, 768), (1920, 1080), (390, 844)]:
                    run(b, engine, w, h, home)
                b.close()
    finally:
        srv.terminate()
        srv.wait()
