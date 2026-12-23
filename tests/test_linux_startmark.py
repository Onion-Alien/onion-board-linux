"""The start breadcrumb (core/bootmark.py) and the early crash file live in the data
folder on Linux, not in a stray ~/OnionBoard.

main.py leaves the breadcrumb before app.py imports soundboard.linux (which points
APPDATA at ~/.local/share). 2.12.0 beta 1 wrote it to ~/OnionBoard, and app.py's clear()
looked in ~/.local/share/OnionBoard: the file was never removed, so every start was
taken for one that died during start-up, and the loading screen read its language and
size from a folder with no settings in it."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from soundboard import linux

ROOT = Path(__file__).resolve().parents[1]


def _fresh_python(home: Path, code: str) -> str:
    """`code` in a new Python with no APPDATA or XDG_DATA_HOME, HOME = `home`."""
    env = {k: v for k, v in os.environ.items() if k not in ("APPDATA", "XDG_DATA_HOME")}
    env["HOME"] = str(home)
    env["PYTHONPATH"] = str(ROOT)
    r = subprocess.run([sys.executable, "-c", code], env=env, cwd=ROOT,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.mark.skipif(os.name == "nt", reason="APPDATA is Windows' own there")
def test_the_start_breadcrumb_is_written_and_cleared_in_the_data_folder(tmp_path):
    # main.py's order: the breadcrumb first, soundboard.linux (via app.py) later
    out = _fresh_python(tmp_path, (
        "import soundboard\n"
        "from soundboard.core.startup import bootmark\n"
        "print(bootmark.app_dir())\n"
        "bootmark.start(soundboard.__version__)\n"
        "import soundboard.linux\n"
        "from soundboard.sounds.paths import APP_DIR\n"
        "print(APP_DIR)\n"
        "bootmark.clear(APP_DIR)\n"))
    early, app_dir = out.splitlines()[-2:]
    data = tmp_path / ".local" / "share" / "OnionBoard"
    assert Path(early) == data
    assert Path(app_dir) == data
    assert not (data / "starting.txt").exists()      # cleared: not a failed start
    assert not (tmp_path / "OnionBoard").exists()    # nothing left in the home folder


@pytest.mark.skipif(os.name == "nt", reason="APPDATA is Windows' own there")
def test_xdg_data_home_is_used_when_set(tmp_path):
    data = tmp_path / "data"
    out = _fresh_python(tmp_path, (
        "import os\n"
        f"os.environ['XDG_DATA_HOME'] = {str(data)!r}\n"
        "import soundboard\n"
        "from soundboard.core.startup import bootmark\n"
        "print(bootmark.app_dir())\n"))
    assert Path(out.splitlines()[-1]) == data / "OnionBoard"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return tmp_path


def test_the_beta_s_stray_home_folder_is_tidied(home):
    stray = home / "OnionBoard"
    stray.mkdir()
    (stray / "starting.txt").write_text('{"version": "2.12.0", "stage": "boot"}')
    (stray / "native-crash.txt").write_text("")
    assert linux.tidy_stray_home_folder()
    assert not stray.exists()


def test_a_home_folder_with_anything_else_in_it_is_left_alone(home):
    stray = home / "OnionBoard"
    stray.mkdir()
    (stray / "starting.txt").write_text("")
    (stray / "my-notes.txt").write_text("mine")
    assert not linux.tidy_stray_home_folder()
    assert (stray / "my-notes.txt").read_text() == "mine"
    assert (stray / "starting.txt").exists()


def test_a_home_folder_that_is_the_data_folder_is_left_alone(home, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(home))   # data folder = ~/OnionBoard
    stray = home / "OnionBoard"
    stray.mkdir()
    (stray / "starting.txt").write_text("")
    assert not linux.tidy_stray_home_folder()
    assert (stray / "starting.txt").exists()


def test_no_home_folder_is_fine(home):
    assert not linux.tidy_stray_home_folder()
