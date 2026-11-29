"""This service's answer to LILAK elog: the fields it declares and the values it fills.

The endpoint itself -- the handshake, the five-second budget, why the field
list must stay fixed -- is shared, in `lilak_daq.elog`.
"""

from lilak_daq.elog import HANDSHAKE, Field, body, log, make_router, number, text, value  # noqa: F401

# ── This service's answer ────────────────────────────────────────────────────

from .config import LOG_ROOT                                       # noqa: E402
from .monitor import monitor                                       # noqa: E402
from .parser import PRIMARY                                        # noqa: E402

#: The window "recent rate" is averaged over. One minute is short enough that a
#: beam trip shows up in the next fill, and long enough that the per-second
#: jitter of the console line does not.
MEAN_WINDOW_SEC = 60.0

#: Fixed, however many consoles are configured. The PRIMARY console's two rates
#: are the graphable numbers; every console is listed in the body.
LOG_FIELDS = [
    number("intr_per_s", "Trigger rate (latest)", "intr/s"),
    number("intr_per_s_1min", "Trigger rate (mean over 1 min)", "intr/s"),
    text("console", "Console"),
    text("run_time", "Time since run start"),
    body("Every console"),
]


def _latest(snapshot: dict) -> float | None:
    """The last trigger rate this console printed."""
    for channel in snapshot.get("channels", []):
        if channel.get("key") == PRIMARY.key:
            return channel.get("value")
    return None


def _fmt(rate: float | None) -> str:
    return "—" if rate is None else f"{rate:,.1f}"


async def read(envelope: dict) -> dict:
    """The rates already in memory.

    Never opens a serial port and never waits on one: the reader thread owns
    the port, and this only reads the buffers it has already filled. That is
    what makes the endpoint safe to call in elog's realtime mode.
    """
    sources = monitor.sources()

    rows = []
    for source in sources:
        snapshot = source.snapshot()
        rows.append((snapshot, _latest(snapshot), source.mean_over(MEAN_WINDOW_SEC)))

    # The console this service is really about: the first one still reading.
    # Falls back to the first configured one, so a stopped console reports
    # itself with null rates rather than disappearing from the log.
    reading = [row for row in rows if row[0].get("status") == "reading"]
    primary = (reading or rows or [(None, None, None)])[0]

    lines = [
        f"{(snapshot.get('name') or snapshot['id']):<16} {snapshot['status']:<9} "
        f"last {_fmt(latest):>10}  1 min {_fmt(mean):>10}  intr/s"
        for snapshot, latest, mean in rows
    ] or ["No console is configured."]

    snapshot, latest, mean = primary
    return {
        "intr_per_s": value(latest),
        "intr_per_s_1min": value(mean),
        "console": (snapshot or {}).get("name") or (snapshot or {}).get("id") or "",
        "run_time": (snapshot or {}).get("run_time") or "",
        "body": "\n".join(lines),
    }


router = make_router(
    service_name="minicom Monitoring",
    description="CoBo console trigger rate — the latest intr/s and its mean over the last minute.",
    log_fields=LOG_FIELDS,
    read=read,
    directory=str(LOG_ROOT),
)
