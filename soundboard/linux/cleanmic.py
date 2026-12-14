"""Clean mic on Linux: voicefx.cleanmic loads RNNoise from the same folder as on
Windows (the built copy's rnnoise folder, or build/rnnoise from source), under the
Linux library's name. scripts/fetch_rnnoise_linux.py builds it; build-linux.sh bundles it.
"""
from __future__ import annotations

NAME = "librnnoise.so"


def install(module) -> None:
    """(when voicefx.cleanmic is imported) Its library's file name."""
    module.NAME = NAME
