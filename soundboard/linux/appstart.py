"""Linux side of soundboard.core.app: a restart waits for the old copy to be gone.

Upstream waits on a Windows process handle. Without this the new copy finds the old one
still holding the single-instance lock, asks it to come to the front, and quits: a
restart that ends with no app at all."""
from __future__ import annotations

import logging
import os
import time

log = logging.getLogger(__name__)

__all__ = ["wait_for_exit"]


def wait_for_exit(pid: list[str], seconds: float = 30.0):
    """Wait for the copy that restarted us to finish quitting."""
    try:
        old = int(pid[0])
    except (ValueError, IndexError):
        log.debug("couldn't wait for the old copy", exc_info=True)
        return
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            os.kill(old, 0)
        except ProcessLookupError:
            return
        except OSError:   # (not ours to signal: another program has that number now)
            return
        time.sleep(0.05)
