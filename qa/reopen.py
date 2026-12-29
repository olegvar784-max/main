"""Закрыть весь браузер и восстановить профиль с сохранённой cookie."""

import os
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

url = "http://127.0.0.1:8000"
name = "marine" + str(time.time_ns())[-9:]
opts = {}
if os.getenv("QA_CHROME"):
    opts = {"executable_path": os.getenv("QA_CHROME"), "args": ["--disable-gpu"]}
out = Path("results")
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:

    def launch():
        browser = pw.chromium.launch_persistent_context(profile, **opts)
        page = browser.pages[0]
        page.goto(url, wait_until="networkidle")
        return browser, page

    b, p = launch()
    p.click("#mode")
    p.fill("#login", name)
    p.fill("#password", "Marine_1")
    p.click("#enter")
    p.locator(".card").first.click()
    expect(p.locator(".card").first).to_have_class("card open")
    label = p.locator(".card").first.get_attribute("aria-label")
    print("Chromium before closing:", label)
    b.close()
    b, p = launch()
    expect(p.locator("#name")).to_contain_text(name)
    expect(p.locator(".card").first).to_have_attribute("aria-label", label)
    print("PASS Chromium restarted, same profile and account:", label)
    p.screenshot(path=out / "restored.png")
    b.close()
