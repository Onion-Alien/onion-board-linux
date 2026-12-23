"""Linux side of soundboard.online.torget: the Tor Expert Bundle for Linux, for this
machine (x86_64 or aarch64: the Tor Project builds both). Same release and the same
checks; each SHA-256 is from that release's sha256sums-signed-build.txt.
The binaries come out of the tarball without their execute bit (unpack writes the
bytes), so it is put back."""
from __future__ import annotations

import stat
from pathlib import Path

__all__ = ["ARCH", "TARBALL", "URL", "ARCHIVE_URL", "SHA256", "KEEP", "unpack"]


def _g():
    from soundboard.online.tools import torget
    return torget


_orig_unpack = _g().unpack
VERSION = _g().VERSION
SHA256_FOR = "16.0.4"   # upstream moved VERSION on: SHA256S need that release's (a test says)
SHA256S = {
    "x86_64": "a5ac5838df392c793e98170ff86b4de01d85e9ac11a6471e5c8b6b60c83fc6c7",
    "aarch64": "e0d3c391e5e94a9052e2a88c3d37548923b6f4a1b6011645d399a0ee7932ce98",
}


def bundle_arch(machine: str | None = None) -> str:
    """The bundle for this machine (or `machine`): aarch64 on ARM64, x86_64 otherwise."""
    from soundboard.core.upkeep import updates   # (never linux.updates directly: it patches this)
    arch = updates.appimage_arch(machine)
    return arch if arch in SHA256S else "x86_64"


ARCH = bundle_arch()
TARBALL = f"tor-expert-bundle-linux-{ARCH}-{VERSION}.tar.gz"
URL = f"https://dist.torproject.org/torbrowser/{VERSION}/{TARBALL}"
ARCHIVE_URL = f"https://archive.torproject.org/tor-package-archive/torbrowser/{VERSION}/{TARBALL}"
SHA256 = SHA256S[ARCH]
KEEP = {
    "tor/tor": "tor",
    "tor/libcrypto.so.3": "libcrypto.so.3",
    "tor/libssl.so.3": "libssl.so.3",
    "tor/libevent-2.1.so.7": "libevent-2.1.so.7",
    "tor/pluggable_transports/lyrebird": "pluggable_transports/lyrebird",
    "tor/pluggable_transports/pt_config.json": "pluggable_transports/pt_config.json",
    "docs/tor.txt": "docs/tor.txt",
    "docs/lyrebird.txt": "docs/lyrebird.txt",
    "docs/libevent.txt": "docs/libevent.txt",
    "docs/openssl.txt": "docs/openssl.txt",
}
EXECUTABLE = ("tor", "pluggable_transports/lyrebird")


def unpack(data: bytes, dest: Path | None = None) -> Path:
    dest = _orig_unpack(data, dest)
    for rel in EXECUTABLE:
        p = dest / rel
        try:
            p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass
    return dest
