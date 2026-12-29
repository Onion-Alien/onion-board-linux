"""The app starting itself again on Linux (a new language, a reset, a restore point): the
new copy really starts, on its own, and from an AppImage it's the AppImage's file."""
import os
import subprocess
import sys
import time

import offwindows
import pytest
from test_mainwindow import window  # noqa: F401 - the real MainWindow, offscreen

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux's own restart")

COPY = ("import os, sys\n"
        "tmp = sys.argv[1] + '.tmp'\n"
        "open(tmp, 'w').write(repr((sys.argv[2:], os.getsid(0), dict(os.environ))))\n"
        "os.replace(tmp, sys.argv[1])\n")


def said_by(path, seconds=30.0):
    end = time.monotonic() + seconds
    while not path.exists():
        assert time.monotonic() < end, "the new copy never started"
        time.sleep(0.05)
    return eval(path.read_text())  # noqa: S307 - our own COPY wrote it


@pytest.fixture
def quits(window, monkeypatch):  # noqa: F811
    """...and Python's own Popen: the tests' one drops Windows' `creationflags`, the app's
    can't, which is how a restart that never worked passed every test."""
    monkeypatch.setattr(subprocess, "Popen", offwindows._Popen.__mro__[1])
    got = []
    monkeypatch.setattr(window, "quit_app", lambda: got.append(1))
    return got


def test_picking_another_language_starts_a_new_copy(window, tmp_path, monkeypatch, quits):  # noqa: F811
    """It passed Windows' creationflags: a ValueError, so no restart and no message."""
    script, out = tmp_path / "main.py", tmp_path / "out"
    script.write_text(COPY)
    monkeypatch.setattr(sys, "argv", [str(script), str(out), "--tray"])
    window.langctl.switch_language("de")
    args, session, _env = said_by(out)
    assert args == ["--restart-after", str(os.getpid())]
    assert session != os.getsid(0)   # (or it would end with the terminal)
    assert quits == [1]


def from_an_appimage(monkeypatch, tmp_path):
    """This run as a built copy inside an AppImage's mount."""
    mount = tmp_path / ".mount_Onion"
    image = tmp_path / "Onion Board.AppImage"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(mount / "_internal"), raising=False)
    monkeypatch.setattr(sys, "executable", str(mount / "OnionBoard"))
    for name, value in (("APPIMAGE", image), ("APPDIR", mount), ("_PYI_ARCHIVE_FILE", mount),
                        ("LD_LIBRARY_PATH", mount / "_internal"),
                        ("QT_PLUGIN_PATH", mount / "_internal" / "plugins")):
        monkeypatch.setenv(name, str(value))
    return image


def test_from_an_appimage_the_file_itself_is_started(window, tmp_path, monkeypatch, quits):  # noqa: F811
    """The program inside is on a mount that goes when this copy ends."""
    python = sys.executable
    image, script, out = from_an_appimage(monkeypatch, tmp_path), tmp_path / "x.py", tmp_path / "o"
    script.write_text(COPY)
    image.write_text(f'#!/bin/sh\nexec "{python}" "{script}" "{out}" "$@"\n')
    image.chmod(0o755)
    monkeypatch.setattr(sys, "argv", ["OnionBoard"])
    window.restart_app()
    args, _session, env = said_by(out)
    assert args == ["--restart-after", str(os.getpid())]
    mine = {"APPDIR", "APPIMAGE", "_PYI_ARCHIVE_FILE", "LD_LIBRARY_PATH", "QT_PLUGIN_PATH"}
    assert not mine & set(env), "the new copy got the old one's own settings"
    assert quits == [1]


def test_an_appimage_that_was_moved_says_open_it_again(window, tmp_path, monkeypatch, quits):  # noqa: F811
    from_an_appimage(monkeypatch, tmp_path)   # (its file isn't there)
    said = []
    monkeypatch.setattr(window, "toast", lambda text, *a, **kw: said.append(text))
    window.restart_app()
    assert said == ["Close Onion Board and open it again to finish."]
    assert not quits
