"""Build RNNoise for Clean mic on Linux (build-linux.sh runs this):
scripts/buildtools/fetch_rnnoise.py's pinned source and model, checked the same way,
built with this machine's gcc as librnnoise.so instead of rnnoise.dll.

x86-64 keeps Xiph's run-time choice of SSE4.1 / AVX2, as on Windows; ARM64 builds the
plain C code (gcc's NEON at -O3: every 64-bit ARM CPU has it).

    python scripts/fetch_rnnoise_linux.py [folder]   (default: build/rnnoise, as upstream's)
"""
from __future__ import annotations

import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "buildtools"))
import fetch_rnnoise  # noqa: E402

NAME = "librnnoise.so"   # (soundboard/linux/cleanmic.py loads this name)

# -DDLL_EXPORT is Windows' dllexport: without it rnnoise.h marks the calls visible
fetch_rnnoise.FLAGS = [f for f in fetch_rnnoise.FLAGS if f != "-DDLL_EXPORT"] + ["-fPIC"]
fetch_rnnoise.LINK = ["-shared", "-s", f"-Wl,-soname,{NAME}", "-lm"]
fetch_rnnoise.NAME = NAME
if platform.machine().lower() not in ("x86_64", "amd64"):
    fetch_rnnoise.RTCD = []
    fetch_rnnoise.ARCH = {}


if __name__ == "__main__":
    out = fetch_rnnoise.fetch(Path(sys.argv[1]) if len(sys.argv) > 1
                              else fetch_rnnoise.ROOT / "build" / "rnnoise")
    print(f"RNNoise (xiph/rnnoise {fetch_rnnoise.COMMIT[:12]}, built here): {out}")
