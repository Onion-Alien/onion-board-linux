"""soundboard/linux/updates.py: the AppImage updates itself. GitHub's answers are
faked; the waiter that starts the new copy runs for real, on a stand-in AppImage."""
import hashlib
import os
import subprocess
import sys
import time

import pytest
from platform_hooks import REAL

from soundboard.core.upkeep import updates

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux self-update")

APPIMAGE = b"\x7fELF new version"
SHA = hashlib.sha256(APPIMAGE).hexdigest()
URL = ("https://github.com/Onion-Alien/onion-board/releases/download/v9.0.0/"
       "OnionBoard-x86_64.AppImage")


def _release_json(**asset):
    win = {"name": "OnionBoardSetup.exe", "digest": "sha256:" + "0" * 64,
           "browser_download_url": URL.replace("OnionBoard-x86_64.AppImage",
                                               "OnionBoardSetup.exe")}
    a = {"name": "OnionBoard-x86_64.AppImage", "browser_download_url": URL,
         "digest": f"sha256:{SHA}", "size": len(APPIMAGE)}
    a.update(asset)
    return {"tag_name": "v9.0.0", "html_url": "https://github.com/x", "body": "notes",
            "assets": [win, a]}


def test_the_release_check_takes_the_appimage_not_the_windows_installer(monkeypatch):
    monkeypatch.setattr(updates, "_get", lambda url, *_f: _release_json())
    rel = updates.latest()
    assert (rel.asset_url, rel.sha256, rel.size) == (URL, SHA, len(APPIMAGE))
    assert updates.installer_path(rel).name == "OnionBoard-9.0.0-x86_64.AppImage"


def test_each_machine_takes_its_own_arch_appimage(monkeypatch):
    """An ARM64 copy fetches the aarch64 AppImage and an x86-64 one the x86_64 file,
    from a release that has both; a machine with no AppImage of its own gets none."""
    from soundboard.linux import updates as lu
    assert [lu.appimage_arch(m) for m in ("x86_64", "AMD64", "aarch64", "arm64")] == \
        ["x86_64", "x86_64", "aarch64", "aarch64"]
    assert lu.appimage_arch("riscv64") == "riscv64"
    assert updates.ASSET == f"OnionBoard-{lu.appimage_arch()}.AppImage"
    assert updates.UPDATE_ASSET == f"OnionBoard-{lu.appimage_arch()}-update.AppImage"

    base = URL.rsplit("/", 1)[0] + "/"
    d = _release_json()
    d["assets"] = d["assets"][:1]   # the Windows installer
    for arch in ("x86_64", "aarch64"):
        for name in (f"OnionBoard-{arch}.AppImage", f"OnionBoard-{arch}-update.AppImage"):
            d["assets"].append({"name": name, "browser_download_url": base + name,
                                "digest": f"sha256:{SHA}", "size": len(APPIMAGE)})
    monkeypatch.setattr(updates, "_get", lambda url, *_f: d)
    for machine, want in (("aarch64", "OnionBoard-aarch64-update.AppImage"),
                          ("x86_64", "OnionBoard-x86_64-update.AppImage"),
                          ("riscv64", "")):
        arch = lu.appimage_arch(machine)
        monkeypatch.setattr(lu, "ARCH", arch)
        monkeypatch.setattr(updates, "ASSET", f"OnionBoard-{arch}.AppImage")
        monkeypatch.setattr(updates, "UPDATE_ASSET", f"OnionBoard-{arch}-update.AppImage")
        rel = updates.latest()
        assert rel.asset_url.rsplit("/", 1)[-1] == want, machine
        assert updates.installer_path(rel).name == f"OnionBoard-9.0.0-{arch}.AppImage"


def test_an_appimage_it_cannot_check_is_not_offered(monkeypatch):
    monkeypatch.setattr(updates, "_get", lambda url, *_f: _release_json(digest=None))
    assert updates.latest().asset_url == ""


@pytest.fixture
def running_appimage(tmp_path, monkeypatch):
    """This process as if started from tmp_path/apps/OnionBoard-x86_64.AppImage."""
    apps = tmp_path / "apps"
    apps.mkdir()
    old = apps / "OnionBoard-x86_64.AppImage"
    old.write_bytes(b"\x7fELF old version")
    old.chmod(0o755)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("APPIMAGE", str(old))
    return old


def test_only_a_copy_started_from_an_appimage_updates_itself(running_appimage, monkeypatch):
    assert updates.can_install() and updates.appimage() == running_appimage
    access = os.access
    monkeypatch.setattr(os, "access", lambda p, mode: False)   # a folder it can't write
    assert not updates.can_install()
    monkeypatch.setattr(os, "access", access)
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert not updates.can_install()                          # a folder build
    monkeypatch.setenv("APPIMAGE", str(running_appimage))
    monkeypatch.delattr(sys, "frozen")
    assert not updates.can_install()                          # from source


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_a_download_that_changed_since_is_not_installed(running_appimage, tmp_path):
    new = tmp_path / "download.AppImage"
    new.write_bytes(APPIMAGE)
    sha = _sha(new)
    new.write_bytes(APPIMAGE + b"x")
    with pytest.raises(updates.UpdateError):
        REAL["start_install"](new, sha, "9.0.0")
    assert running_appimage.read_bytes() == b"\x7fELF old version"


def test_install_replaces_the_appimage_and_starts_it_after_this_copy_ends(
        running_appimage, tmp_path, monkeypatch):
    # the "new version" is a script that says it ran, with the environment it got
    ran = tmp_path / "ran.txt"
    new = tmp_path / "download.AppImage"
    new.write_text(f'#!/bin/sh\necho "started $LD_LIBRARY_PATH|$APPDIR|$*" > "{ran}"\n')
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_MEIxyz")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/opt/mine")
    monkeypatch.setenv("APPDIR", "/tmp/.mount_old")
    old_app = subprocess.Popen(["sleep", "0.5"])   # stands in for this copy
    # as UpdateControl calls it (conftest guards the name)
    REAL["start_install"](new, _sha(new), "9.0.0", True, pid=old_app.pid)
    assert running_appimage.read_bytes() == new.read_bytes()
    assert running_appimage.stat().st_mode & 0o111
    assert not list(running_appimage.parent.glob(".*.update"))
    time.sleep(0.2)
    assert not ran.exists()                       # waits while the old copy runs
    old_app.wait()
    deadline = time.monotonic() + 10
    while not ran.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    # the library path PyInstaller's loader set is put back; the old mount is gone
    # and a copy that was in the tray comes back there
    assert ran.read_text().strip() == "started /opt/mine||--tray"


def test_install_that_cannot_replace_the_file_says_so_and_leaves_it(running_appimage,
                                                                      tmp_path, monkeypatch):
    new = tmp_path / "download.AppImage"
    new.write_bytes(APPIMAGE)
    started = []
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(a))

    def refuse(src, dst):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError):
        REAL["start_install"](new, _sha(new), "9.0.0")
    assert running_appimage.read_bytes() == b"\x7fELF old version" and started == []
    assert not list(running_appimage.parent.glob(".*.update"))


def test_cleanup_removes_downloaded_appimages():
    updates.UPDATES_DIR.mkdir(parents=True)
    for name in ("OnionBoard-9.0.0-x86_64.AppImage", "OnionBoard-9.0.1-x86_64.AppImage.part",
                 "install.log"):
        (updates.UPDATES_DIR / name).write_bytes(b"x")
    updates.cleanup()
    assert [p.name for p in updates.UPDATES_DIR.iterdir()] == ["install.log"]


def test_the_release_check_reads_the_linux_repos_releases():
    """The AppImage comes from the Linux repo's releases; Windows' releases have none.
    Sound packs and yt-dlp pins still come from the main project."""
    from soundboard.core.upkeep import updates
    assert "onion-board-linux/releases" in updates.API
    assert "onion-board-linux/releases" in updates.RECENT
    assert "onion-board-linux/releases" in updates.RELEASES
    assert updates.OLD_DOWNLOADS.startswith("https://github.com/Onion-Alien/onion-board-linux/")
    assert updates.REPO == "Onion-Alien/onion-board"
    assert updates.DOWNLOADS.startswith("https://github.com/Onion-Alien/onion-board/")


def _beta_json(tag, *, prerelease=True, draft=False):
    d = _release_json()
    d.update(tag_name=tag, prerelease=prerelease, draft=draft)
    return d


def test_the_check_finds_betas_that_githubs_latest_leaves_out(monkeypatch):
    """Every Linux release is a pre-release, so /releases/latest finds none: the check
    reads the release list and takes the highest beta, drafts left out."""
    from soundboard.linux import updates as lu
    asked = []

    def get(url, *_f):
        asked.append(url)
        return [_beta_json("linux-2.12.0-beta.3"), _beta_json("linux-2.12.0-beta.5", draft=True),
                _beta_json("linux-2.12.0-beta.4"), _beta_json("linux-2.12.0-beta.1")]

    monkeypatch.setattr(updates, "_get", get)
    monkeypatch.setattr(lu, "BUILD_TAG", "linux-2.12.0-beta.3")
    rel = updates.latest()
    assert asked == [updates.RECENT]
    assert rel.version == "2.12.0-beta.4"
    assert updates.newer(rel.version)
    assert updates.installer_path(rel).name == "OnionBoard-2.12.0-beta.4-x86_64.AppImage"


def test_a_beta_is_newer_only_than_an_older_beta_of_the_same_version(monkeypatch):
    from soundboard.linux import updates as lu
    monkeypatch.setattr(lu, "BUILD_TAG", "linux-2.12.0-beta.4")
    assert not updates.newer("2.12.0-beta.4")
    assert not updates.newer("2.12.0-beta.3")
    assert updates.newer("2.12.0-beta.5")
    assert updates.newer("2.13.0-beta.1")
    monkeypatch.setattr(lu, "BUILD_TAG", "")    # a source checkout: no beta nagging
    assert not updates.newer("2.12.0-beta.9")


def test_plain_versions_still_compare_as_on_windows(monkeypatch):
    """Add-ons and What's new pass plain versions: the beta number changes nothing."""
    from soundboard.linux import updates as lu
    monkeypatch.setattr(lu, "BUILD_TAG", "linux-2.12.0-beta.3")
    assert updates.newer("9.0.0", "1.0.0")
    assert not updates.newer("1.0.0", "9.0.0")
    assert not updates.newer(updates.__version__)    # What's new: this version's notes show


def test_a_fresh_beta_still_waits_30_minutes(monkeypatch):
    """The settling wait works on the release list as on /releases/latest."""
    from soundboard.sounds.library import Config
    from soundboard.linux import updates as lu
    now = time.time()

    def beta(n, age_h):
        d = _beta_json(f"linux-2.12.0-beta.{n}")
        d["published_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - age_h * 3600))
        return d

    answer = [beta(4, 0.25), beta(3, 30)]
    monkeypatch.setattr(updates, "_get", lambda url, *_f: answer)
    monkeypatch.setattr(lu, "BUILD_TAG", "linux-2.12.0-beta.3")
    assert updates.check(Config()) is None
    assert updates.check(Config(), force=True).version == "2.12.0-beta.4"
    answer[0] = beta(4, 0.6)
    assert updates.check(Config()).version == "2.12.0-beta.4"
