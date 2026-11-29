"""Attach: a leader's start records under its number, a new start replaces it, its stop ends only a followed run.

    ~/web_service/service_manager/.venv/bin/python tests/test_follow.py
"""

import os
import tempfile

os.environ.setdefault("MINICOM_DATA_DIR", tempfile.mkdtemp())

from app import follow  # noqa: E402
from app.monitor import monitor  # noqa: E402

calls = []


def start_run(label, note="", daq=None):
    calls.append(("start", label, daq))
    monitor.run = {"run": label or "99", "daq": daq, "started_at": 1.0}
    return monitor.run


def stop_run():
    calls.append(("stop",))
    ended, monitor.run = monitor.run, None
    return ended


monitor.start_run, monitor.stop_run = start_run, stop_run

monitor.run = None
assert follow._on_event("start", {"run": 240, "key": "g:240@T1"}) == "240"
assert calls == [("start", "240", "g:240@T1")], calls
assert follow._state()["linked"] == "g:240@T1" and follow._state()["state"] == "running"
assert follow._on_event("stop", {"run": 240}) == "240"
assert calls[-1] == ("stop",)
assert follow._on_event("start", {"run": None, "key": "g:None@T2"}) == "99"  # no number: minicom's own

calls.clear()
monitor.run = {"run": "9", "daq": None, "started_at": 1.0}  # started by hand
assert follow._on_event("stop", {"run": 240}) is None and calls == [], calls
print("ok")
