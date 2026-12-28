"""Linux side of soundboard.sounds.library: removed files go to the desktop's Trash (the
freedesktop.org one GNOME, KDE and the rest share), as they go to the Recycle Bin
on Windows. And every FFmpeg on PATH is found, not only the first."""
from __future__ import annotations

import logging
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

from soundboard.sounds.decode import decoding

log = logging.getLogger(__name__)

_first_ffmpegs = decoding._ffmpegs

__all__ = ["recycle", "_ffmpegs"]


def _ffmpegs() -> Iterator[str]:
    """Upstream's (the first on PATH), then every other FFmpeg on PATH: a dead one of
    pip's or conda's in the home folder is passed over for the distribution's
    (ffmpegget._check)."""
    seen = set()   # (/bin is /usr/bin on most distributions)
    for exe in _first_ffmpegs():
        seen.add(os.path.realpath(exe))
        yield exe
    if not shutil.which("ffmpeg"):
        return
    for folder in os.get_exec_path():
        exe = os.path.join(folder, "ffmpeg")
        if os.path.isfile(exe) and os.access(exe, os.X_OK) and os.path.realpath(exe) not in seen:
            seen.add(os.path.realpath(exe))
            yield exe


def recycle(path: Path, warn_if_permanent: bool = False) -> bool:
    """Send a file or folder to the Trash (so it can still be restored from there). False
    if that isn't possible: the caller deletes it instead. `warn_if_permanent` is for
    Windows' too-big-for-the-bin question: the Trash has no such limit, so it's unused."""
    if not path.exists():
        return False
    try:
        # Qt fails ("Bad file descriptor") when the home Trash doesn't exist yet, as
        # on an account nothing has been trashed from: make it (private, as the spec says)
        from soundboard.linux import data_home
        trash = Path(data_home()) / "Trash"
        for d in (trash, trash / "files", trash / "info"):
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        log.debug("couldn't make the Trash folder", exc_info=True)
    try:
        from PySide6.QtCore import QFile
        return bool(QFile.moveToTrash(str(path))) and not path.exists()
    except Exception:  # noqa: BLE001
        log.debug("moving %s to the Trash failed", path, exc_info=True)
        return False
