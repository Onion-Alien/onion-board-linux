"""Linux side of soundboard.speech.aipreview: the add-on's Python is in bin/ of its
environment (linux/modules.py knows where that is)."""
from __future__ import annotations

from pathlib import Path

__all__ = ["_venv_python"]


def _venv_python(module) -> Path:
    from soundboard.addons.modules import venv_python
    return venv_python(module.path)
