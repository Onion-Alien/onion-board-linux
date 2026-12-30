"""Linux side of soundboard.core.singleinstance: the lock is an flock() on a file in the
runtime folder, which the kernel frees if the app crashes (like the Windows named
mutex). The "come to the front" request still goes over the same QLocalSocket."""
from __future__ import annotations

import fcntl
import logging
import os
import tempfile
import time
from pathlib import Path

from PySide6.QtNetwork import QLocalSocket


log = logging.getLogger(__name__)

__all__ = ["claim_single_instance", "lock_path", "running", "take_lock"]


def _si():
    """soundboard.core.singleinstance (it star-imports this module at its end)."""
    from soundboard.core.startup import singleinstance
    return singleinstance


def lock_path() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or ""
    if not os.path.isdir(base):   # unset, or gone (seen on WSL): else no lock at all
        base = tempfile.gettempdir()
    uid = os.getuid() if hasattr(os, "getuid") else 0
    return Path(base) / f"{_si().INSTANCE_NAME}.{uid}.lock"


def take_lock() -> bool:
    """Only the lock, no Qt: True when this process has it (core/earlystart.py takes it
    before the loading screen; it's held until the process exits). A lock that can't
    be made at all counts as taken: the app carries on, as the only one it knows of."""
    if getattr(take_lock, "fd", None) is not None:
        return True
    try:
        fd = os.open(lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        log.warning("can't create the single-instance lock; carrying on", exc_info=True)
        return True
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return False
    take_lock.fd = fd
    return True


def running() -> bool:
    """Whether an Onion Board holds the lock (this one too, as upstream's mutex says)."""
    if getattr(take_lock, "fd", None) is not None:
        return True
    try:
        fd = os.open(lock_path(), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    finally:
        os.close(fd)   # (closing it lets go of a lock just taken here)
    return False


def claim_single_instance() -> bool:
    """True if we're the only Onion Board running. Otherwise asks the running one to
    come to the front and returns False."""
    if take_lock():
        return True
    sock = QLocalSocket()
    deadline = time.monotonic() + _si().CONNECT_SECONDS
    while True:
        sock.connectToServer(_si().INSTANCE_NAME)
        if sock.waitForConnected(500) or time.monotonic() >= deadline:
            break
        sock.abort()
        time.sleep(0.2)
    if sock.state() == QLocalSocket.LocalSocketState.ConnectedState:
        sock.write(b"show")
        sock.waitForBytesWritten(500)
        sock.disconnectFromServer()
    else:
        log.warning("the running Onion Board didn't answer: %s", sock.errorString())
        try:
            from PySide6.QtWidgets import QMessageBox

            from soundboard.i18n import _
            QMessageBox.information(
                None, _("Onion Board is already running"),
                _("Onion Board is already open — look for its icon in the system tray."
                  "\n\nIf you can't find it, run “pkill -f OnionBoard” and start it again."))
        except Exception:  # noqa: BLE001
            log.debug("couldn't show the already-running message", exc_info=True)
    return False
