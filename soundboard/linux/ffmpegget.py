"""Linux side of soundboard.online.ffmpegget: FFmpeg comes from the distribution. The app's
own copy is a Windows build, and sounds.decoding only looks for one on Windows, so
downloading it would cost 115 MB at every start and still leave FFmpeg missing. Get
FFmpeg and Fix it say what to install instead; the check finds it on PATH afterwards."""
from __future__ import annotations

import sys

from soundboard.i18n import _

__all__ = ["_own_copy"]


def _own_copy(progress=None, stop=None):
    # (a fault that isn't "own-...": worth_retrying won't try again by itself)
    raise sys.modules["soundboard.online.ffmpegget"].GetError(
        _("Install the ffmpeg package from your distribution, then press this again."),
        "distro")
