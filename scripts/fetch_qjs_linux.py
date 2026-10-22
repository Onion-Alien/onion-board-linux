"""Fetch QuickJS-ng's Linux build for YouTube's player challenge (build-linux.sh runs
this): scripts/buildtools/fetch_qjs.py with the same release's static x86-64 Linux
file instead of the Windows one. Most Linux desktops have no Deno or Node either.

    python scripts/fetch_qjs_linux.py [folder]   (default: build/qjs, as upstream's)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "buildtools"))
import fetch_qjs  # noqa: E402

fetch_qjs.URL = ("https://github.com/quickjs-ng/quickjs/releases/download/"
                 f"{fetch_qjs.VERSION}/qjs-linux-x86_64")
# QuickJS-ng publishes no checksums: this is the file as first downloaded (v0.17.0),
# so a changed or swapped one is refused
fetch_qjs.SHA256 = "0bfc02511a9f549c28b53880d988fc7cd5d361e90c5e8afdfcd7dc6774ceace5"
fetch_qjs.NAME = "qjs"


if __name__ == "__main__":
    out = fetch_qjs.fetch(Path(sys.argv[1]) if len(sys.argv) > 1
                          else fetch_qjs.ROOT / "build" / "qjs")
    out.chmod(0o755)
    print(f"QuickJS {fetch_qjs.VERSION}: {out}")
