"""Последовательные локальные запросы. Запускать на тестовом сервере."""

import json
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns, time_ns

import httpx

path = Path("results")
path.mkdir(exist_ok=True)
data = {"login": "qa" + str(time_ns())[-14:], "password": "Local_2026"}
result = {}
with httpx.Client(
    base_url=(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000") + "/api/",
    trust_env=False,
) as c:
    c.post("auth/register", json=data).raise_for_status()
    for method, route in [
        ("POST", "auth/login"),
        ("GET", "progress"),
        ("POST", "progress/reset"),
        ("GET", "leaderboard"),
        ("POST", "auth/refresh"),
    ]:
        times = []
        for i in range(21):
            payload = (
                data
                if route == "auth/login"
                else {"version": i}
                if route == "progress/reset"
                else None
            )
            start = perf_counter_ns()
            r = c.request(method, route, json=payload)
            elapsed = (perf_counter_ns() - start) / 1e6
            r.raise_for_status()
            times.append(round(elapsed, 3))
            if route.startswith("auth/"):
                c.headers["Authorization"] = "Bearer " + r.json()["access"]
        row = dict(
            first=times[0],
            median=median(times[1:]),
            p95=sorted(times[1:])[18],
            maximum=max(times[1:]),
            series=times[1:],
        )
        result[method + " /api/" + route] = row
        print(route, row)
    c.post("auth/logout").raise_for_status()
(path / "timing.json").write_text(json.dumps(result, indent=2))
