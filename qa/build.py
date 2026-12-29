"""Сборка чистого архива приложения без секретов, тестовых данных и БД."""

import zipfile
from pathlib import Path

target = Path("dist/nautilus.zip")
target.parent.mkdir(exist_ok=True)
files = [
    "main.py",
    "game.py",
    "requirements.txt",
    "web/index.html",
    "web/style.css",
    "web/app.js",
]
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for name in files:
        assert Path(name).stat().st_size > 0
        z.write(name)
with zipfile.ZipFile(target) as z:
    assert z.testzip() is None and sorted(z.namelist()) == sorted(files)
print("Build OK:", target, len(files), "files")
