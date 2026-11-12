"""Linux side of soundboard.mic.cableremove: VB-Cable's removal never runs here (no
VB-Cable, no Windows list of apps, no prompt). Linux's cable is the app's own
(linux/vcable.py). "Since the PC started" is a real question here too: the markers
it's asked about only count until the next restart."""
from __future__ import annotations

import time
from pathlib import Path

__all__ = ["setup_exe", "_listed", "written_this_boot"]


def setup_exe() -> Path | None:
    return None


def _listed() -> bool:
    return False


def written_this_boot(path: Path) -> bool:
    try:
        written = path.stat().st_mtime
    except OSError:
        return False
    return written > time.time() - time.clock_gettime(time.CLOCK_BOOTTIME)
