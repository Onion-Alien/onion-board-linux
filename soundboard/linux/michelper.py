"""Linux side of soundboard.mic.michelper: there's no mic helper here. It's a Windows
scheduled task that runs the mic effect's admin steps as SYSTEM; Linux's mic
(linux/directmic.py) needs no admin step, so nothing here starts schtasks or asks for
rights. Upstream's own state (ready, known, will_ask) stays: its check finds no helper
without running anything, and the Setup card's texts follow that."""
from __future__ import annotations

__all__ = ["_schtasks", "installed", "leftover", "ask", "install_helper", "remove_helper"]


def _schtasks(*_a, **_k) -> int:
    return -1   # as when it can't run


def installed() -> bool:
    return False


def leftover() -> bool:
    return False


def ask(args: list[str], wait_s: float = 300.0) -> int | None:
    return None


def install_helper(user: str | None = None) -> bool:
    return False


def remove_helper():
    pass
