"""Fetch QuickJS-ng's Linux build for YouTube's player challenge (build-linux.sh runs
this): scripts/buildtools/fetch_qjs.py with the same release's static Linux file for
this machine (x86-64 or ARM64) instead of the Windows one. Most Linux desktops have no
Deno or Node either.

    python scripts/fetch_qjs_linux.py [folder]   (default: build/qjs, as upstream's)
"""
from __future__ import annotations

import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "buildtools"))
import fetch_qjs  # noqa: E402

# each release's files as GitHub lists them (its asset digests), so a changed or
# swapped one is refused; an upstream version bump needs its line here too
SHA256 = {
    ("v0.18.0", "x86_64"): "85ded23b9fabe8c1644fc40a8d2bbdd71157affcbd807359c618cc717ee24d7d",
    ("v0.18.0", "aarch64"): "2c005c7171424a598d31c53c8dc4a0ae2e4958eb6fbb37908c885a307c78187c",
}
MACHINE = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}

arch = MACHINE.get(platform.machine().lower(), platform.machine())
if (fetch_qjs.VERSION, arch) not in SHA256:
    sys.exit(f"no QuickJS {fetch_qjs.VERSION} checksum for {arch}: add it to "
             "scripts/fetch_qjs_linux.py (the release's asset digest on GitHub)")
fetch_qjs.URL = ("https://github.com/quickjs-ng/quickjs/releases/download/"
                 f"{fetch_qjs.VERSION}/qjs-linux-{arch}")
fetch_qjs.SHA256 = SHA256[(fetch_qjs.VERSION, arch)]
fetch_qjs.NAME = "qjs"


if __name__ == "__main__":
    out = fetch_qjs.fetch(Path(sys.argv[1]) if len(sys.argv) > 1
                          else fetch_qjs.ROOT / "build" / "qjs")
    out.chmod(0o755)
    print(f"QuickJS {fetch_qjs.VERSION}: {out}")
