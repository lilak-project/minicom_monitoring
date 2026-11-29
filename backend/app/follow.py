"""Attach: minicom's run follows another service's (lilak_daq.RunLink, NEON.md "Control services").

The leader (the GANIL DAQ) pushes `start` / `stop` to `POST /api/run/event`;
minicom records every open console to the leader's run number. A run started
by hand is never stopped by the leader. On start-up (and on attach) minicom
reads the leader's `GET /api/run` once, so a run begun while it was down is
still followed.

This replaced a 3-second poll of the GANIL status. That poll's switch, the file
`DATA_DIR/follow_daq`, is turned into an attach to the GANIL DAQ the first time
this starts, then removed.
"""

import logging
import os
import threading
import time

from lilak_daq import OPEN_PATHS, RunLink  # noqa: F401 -- OPEN_PATHS read by access.py

from .config import DATA_DIR
from .monitor import monitor

log = logging.getLogger(__name__)

GANIL = "ganil_daq_monitoring"
LEGACY = DATA_DIR / "follow_daq"


def _state() -> dict:
    run = monitor.run
    return {
        "state": "running" if run else "idle",
        "run": run["run"] if run else None,
        "started": run["started_at"] if run else None,
        "stopped": None,
        "linked": run.get("daq") if run else None,
    }


def _on_event(event: str, payload: dict):
    """The leader started or stopped a run: do the same, under its number."""
    if event == "start":
        number = payload.get("run")
        monitor.start_run(str(number) if number is not None else None, "", daq=payload.get("key"))
        return monitor.run["run"]
    if event == "stop" and monitor.run and monitor.run.get("daq"):
        return monitor.stop_run()["run"]
    return None


link = RunLink(DATA_DIR, _state, _on_event, me=os.environ.get("PORTAL_SERVICE") or "minicom")


def leader() -> dict | None:
    """{service, error} of the service this follows, or None."""
    return link.view()["leader"]


#: Seconds between tries of the one-time move from follow_daq to an attach,
#: then every minute: the GANIL DAQ may simply start later than minicom.
LEGACY_RETRIES = (5, 15, 30, 60)


def _start_up() -> None:
    tries = 0
    while LEGACY.exists() and not leader():
        try:
            link.attach(GANIL)
            LEGACY.unlink()
            return
        except Exception as err:  # noqa: BLE001 -- GANIL not up yet: try again shortly
            wait = LEGACY_RETRIES[min(tries, len(LEGACY_RETRIES) - 1)]
            log.warning("attach to %s: %s (trying again in %s s)", GANIL, err, wait)
            tries += 1
            time.sleep(wait)
    link.catch_up()


def start() -> None:
    threading.Thread(target=_start_up, name="run-catch-up", daemon=True).start()
