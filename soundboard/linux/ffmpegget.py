"""Linux side of soundboard.online.ffmpegget: FFmpeg comes from the distribution. The app's
own copy is a Windows build, and sounds.decoding only looks for one on Windows, so
downloading it would cost 115 MB at every start and still leave FFmpeg missing. The bar
and Settings say what to install (linux/ui.py patch_ffmpeg); Check again finds it on PATH."""
from __future__ import annotations

import sys

from soundboard.i18n import _

__all__ = ["_own_copy"]


def install_words() -> str:
    """What to do about a missing FFmpeg, said on the bar, in Settings and on a toast."""
    return _("Install ffmpeg from your distribution's software app or package manager, then "
             "press Check again.")


def _own_copy(progress=None, stop=None):
    # (a fault that isn't "own-...": worth_retrying won't try again by itself)
    raise sys.modules["soundboard.online.tools.ffmpegget"].GetError(install_words(), "distro")
