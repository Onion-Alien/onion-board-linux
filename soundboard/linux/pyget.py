"""Linux side of soundboard.online.pyget: an add-on's environment is made from the
distribution's python3 (linux/modules.py's base_python), never from a Python
downloaded for Windows."""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

from soundboard.addons import modules as _addon_modules  # noqa: F401 - first: linux.modules patches it
from soundboard.i18n import _
from soundboard.linux import modules as linux_modules

__all__ = ["for_module", "get_instead"]


def no_python() -> str:
    return _("Python 3.12 or newer isn't installed. Install it with your distribution's "
             "package manager (with venv: python3-venv on Debian and Ubuntu), then press "
             "Install again.")


def for_module(module_dir: Path, on_line: Callable[[str], object]) -> str:
    """The python3 to make the add-on's environment from. Raises GetError."""
    py = linux_modules.base_python()
    if py is None:
        raise sys.modules["soundboard.online.tools.pyget"].GetError(no_python())
    return py


def get_instead(module_dir: Path, py: str, on_line: Callable[[str], object]) -> bool:
    """pip has no packages for the distribution's python3: there's no other to get (upstream
    downloads Windows' and starts the install again, which here would never end)."""
    return False
