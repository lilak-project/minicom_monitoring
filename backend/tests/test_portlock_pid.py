"""A lock file's pid is only believed when it is a real process number.

    python tests/test_portlock_pid.py
"""

import os

from app.portlock import _alive

for bad in (-1, 0, 1, 2**31, 2**40):
    assert _alive(bad) is False, bad
assert _alive(os.getpid()) is True
print("ok")
