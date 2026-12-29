"""Linux side of a restart: starting the new copy (soundboard.ui.window.windowlife), and in
soundboard.core.app the new one waiting for the old one to be gone.

Upstream waits on a Windows process handle. Without this the new copy finds the old one
still holding the single-instance lock, asks it to come to the front, and quits: a
restart that ends with no app at all."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import time

log = logging.getLogger(__name__)

__all__ = ["wait_for_exit"]


def start_copy(args: list[str]) -> None:
    """Start the app once more with `args`, in a session of its own: it lives on when this
    copy, or the terminal it was started from, ends. From an AppImage it's the AppImage's
    file that's started: the program inside it is on a mount that goes with this copy.
    Raises OSError when it can't be started (the AppImage was moved or deleted)."""
    from soundboard.core.startup import earlystart
    from soundboard.core.upkeep import updates
    program = (getattr(sys, "frozen", False) and os.environ.get("APPIMAGE")) or sys.executable
    subprocess.Popen([program, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True,
                     env=earlystart.restart_env(updates.installer_env()))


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
