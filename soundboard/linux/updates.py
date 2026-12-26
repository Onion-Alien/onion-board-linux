"""Linux side of soundboard.core.updates: the AppImage updates itself.

The release check is the same (the project's latest GitHub release, once a day or on
"Check now"); the file is the release's AppImage for this machine
(OnionBoard-x86_64.AppImage, or -aarch64 on ARM64), downloaded and
checked against the SHA-256 GitHub lists for it exactly as Windows' installer is.
"Restart to update" then puts it in place of the running AppImage file (one rename
in the same folder: the running copy keeps its already-open file, so nothing breaks
mid-way), and a tiny shell waits for this process to end before starting the new
one, so the single-instance lock doesn't send it back to the old window.

Only a copy started from an AppImage in a folder the user can write to updates
itself; a folder build or a source checkout only says what's new."""
from __future__ import annotations

import logging
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from soundboard.i18n import _
from soundboard.linux.autostart import TRAY_ARG

log = logging.getLogger(__name__)

__all__ = ["API", "ARCH", "ASSET", "OLD_DOWNLOADS", "RECENT", "RELEASES", "UPDATE_ASSET",
           "appimage", "appimage_arch", "can_install", "cleanup", "installer_env",
           "installer_path", "install_failure", "latest", "newer", "start_install"]

# the Linux build's releases (and its AppImages) are this repo's, not Windows': the
# release check reads them here. Sound packs and yt-dlp pins stay on the main project
# (updates.REPO / DOWNLOADS), so only the release-check addresses change
LINUX_REPO = "Onion-Alien/onion-board-linux"
API = f"https://api.github.com/repos/{LINUX_REPO}/releases/latest"
RELEASES = f"https://github.com/{LINUX_REPO}/releases/latest"
RECENT = f"https://api.github.com/repos/{LINUX_REPO}/releases?per_page=10"
# the second place an update may be fetched from (Windows: the project's old name)
OLD_DOWNLOADS = f"https://github.com/{LINUX_REPO}/releases/download/"
# the AppImage's name says its machine (build-linux.sh: `uname -m`); an x86-64 copy
# must never fetch the ARM64 one, or the reverse
MACHINES = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}


def appimage_arch(machine: str | None = None) -> str:
    """The AppImage name's arch for this machine (or `machine`): x86_64 or aarch64.
    Any other machine keeps its own name, so no release file matches it and no update
    is offered."""
    m = (platform.machine() if machine is None else machine).lower()
    return MACHINES.get(m, m)


ARCH = appimage_arch()
ASSET = f"OnionBoard-{ARCH}.AppImage"
# *Update now* takes this copy when a release has it (counted apart from downloads
# off the website, as Windows' OnionBoardSetup-update.exe), else ASSET; never the .exe
UPDATE_ASSET = f"OnionBoard-{ARCH}-update.AppImage"
# waits (at most a minute) for the old app's process to be gone, then becomes the new one
WAIT_THEN_RUN = ('i=0; while kill -0 "$1" 2>/dev/null && [ "$i" -lt 600 ]; do sleep 0.1; '
                 'i=$((i+1)); done; shift; exec "$@"')
# the AppImage runtime's own variables: the new one sets them afresh
APPIMAGE_VARS = ("APPDIR", "APPIMAGE", "ARGV0", "OWD")


def _u():
    from soundboard.core.upkeep import updates
    return updates


# Windows' version, kept for installer_env() below: this module is imported by the last
# line of soundboard.core.updates (import that one, never this directly), which has defined
# it by then and replaces it with this module's names right after
_upstream_installer_env = sys.modules["soundboard.core.upkeep.updates"].installer_env
_upstream_newer = sys.modules["soundboard.core.upkeep.updates"].newer

# The release this copy was built for ("linux-2.12.0-beta.3"): the release build writes
# soundboard/linux/_build.py (linux.yml); a source checkout or a PR build has none.
try:
    from soundboard.linux._build import TAG as BUILD_TAG
except ImportError:
    BUILD_TAG = ""

# Linux releases are betas of one version ("linux-2.12.0-beta.3"), all marked
# pre-release, so GitHub's /releases/latest (pre-releases left out) finds none of them
# and the version alone can't tell beta 3 from beta 4: the check reads the release
# list and counts the beta number too. A release with no beta number ranks above them.
_BETA = re.compile(r"beta[.-]?(\d+)", re.IGNORECASE)
FINAL = 1 << 30


def _beta(text: str) -> int | None:
    m = _BETA.search(text or "")
    return int(m.group(1)) if m else None


def _rank(text: str) -> tuple | None:
    ver = _u().parse_version(text)
    if ver is None:
        return None
    beta = _beta(text)
    return ver, FINAL if beta is None else beta


def newer(latest: str, current: str | None = None) -> bool:
    """updates.newer, but a beta counts its number: "2.12.0-beta.4" is newer than this
    copy when it was built as beta 3. Plain versions (add-ons, What's new) compare as
    on Windows."""
    u = _u()
    if _beta(latest) is None:
        return _upstream_newer(latest, u.__version__ if current is None else current)
    mine: str = BUILD_TAG or u.__version__
    if current is not None and current != u.__version__:
        mine = current
    a, b = _rank(latest), _rank(mine)
    return a is not None and b is not None and a > b


def latest():
    """The newest published Linux release, pre-releases included (updates.latest
    reads /releases/latest, which skips them); its version keeps the beta number."""
    u = _u()
    data = u._get(RECENT)
    best, best_rank = None, None
    for d in data if isinstance(data, list) else [data]:
        if not isinstance(d, dict) or d.get("draft"):
            continue
        rel = u._release(d)
        tag = str(d.get("tag_name") or "").removeprefix("linux-")
        rank = _rank(tag) if _beta(tag) is not None else None
        if rel is None:
            continue
        if rank is not None:
            rel.version = tag
        else:
            rank = _rank(rel.version)
        if rank is not None and (best_rank is None or rank > best_rank):
            best, best_rank = rel, rank
    return best


def appimage() -> Path | None:
    """The AppImage file this copy was started from, or None."""
    p = os.environ.get("APPIMAGE", "")
    if not p or not getattr(sys, "frozen", False):
        return None
    path = Path(p)
    return path if path.is_file() else None


def can_install() -> bool:
    """Started from an AppImage the user may replace (its folder is writable)."""
    a = appimage()
    return a is not None and os.access(a.parent, os.W_OK | os.X_OK)


def installer_path(rel) -> Path:
    return _u().UPDATES_DIR / f"OnionBoard-{rel.version}-{ARCH}.AppImage"


def installer_env(env: dict[str, str] | None = None,
                  bundle: str | None = None) -> dict[str, str]:
    """The environment for the new copy: the Windows clean-up (PyInstaller's
    bookkeeping, Qt paths into this bundle), plus the library path PyInstaller's
    loader set for this copy put back as it was, and the AppImage runtime's
    variables dropped."""
    from soundboard.linux import host_env
    env = host_env(_upstream_installer_env(env, bundle), bundle)
    for k in APPIMAGE_VARS:
        env.pop(k, None)
    return env


def install_failure() -> str:
    """Why this is still the old version after an update: there's no installer that stops
    half-way here (start_install raises when it can't put the file in place), so it went
    over another copy than the one that was started."""
    return "installed-elsewhere"


def start_install(path: Path, sha256: str, version: str = "", hidden: bool = False,
                  pid: int | None = None) -> None:
    """Put the downloaded AppImage in place of this one and start it once process
    `pid` (this one) has ended; the caller then quits. The file is checked against
    `sha256` once more first. `hidden`: the app is in the tray, so the new version starts
    there. Raises OSError if the file couldn't be replaced or the new copy started, or
    UpdateError if it isn't the right file any more."""
    u = _u()
    if not u.SHA_RE.fullmatch(sha256) or u._sha256(path) != sha256:
        raise u.UpdateError(_("the downloaded file isn't the one GitHub lists "
                              "(its checksum doesn't match), so it wasn't kept"),
                            "hash-mismatch")
    target = appimage()
    if target is None:
        raise OSError("this copy wasn't started from an AppImage")
    tmp = target.with_name(f".{target.name}.update")
    try:
        shutil.copyfile(path, tmp)   # the download may be on another file system
        tmp.chmod(0o755)
        os.replace(tmp, target)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    subprocess.Popen(["/bin/sh", "-c", WAIT_THEN_RUN, "sh", str(pid or os.getpid()),
                      str(target), *([TRAY_ARG] if hidden else [])],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True,
                     cwd=str(Path.home()), env=installer_env())
    log.info("replaced %s with the update; it starts when this copy has closed", target.name)


def cleanup() -> None:
    """Remove downloaded updates and add-on zips (and half-downloads), as upstream's
    does with its installers."""
    d = _u().UPDATES_DIR
    for p in (*d.glob("OnionBoard-*.AppImage*"), *d.glob("OnionBoardSetup-*"),
              *d.glob("*-module-*.zip"), *d.glob("*-module-*.zip.part")):
        try:
            p.unlink()
        except OSError:
            pass
