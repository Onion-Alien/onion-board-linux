"""The game in front on Linux (soundboard.linux.voicesdk): the X11 active window's
process, a Proton game's Windows .exe from its command line, and the watcher
suggesting its voice engine. A private Xvfb and real child processes, nothing of the
desktop's."""
import ctypes
import os
import shutil
import subprocess
import sys
import time
from ctypes import c_int, c_long, c_ulong, c_void_p

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

SLEEP = shutil.which("sleep") or "/bin/sleep"


@pytest.fixture
def child():
    """A process of ours whose argv[0] (what Wine shows a game as) is ours to pick."""
    procs = []

    def start(argv0: str, env: dict | None = None) -> int:
        p = subprocess.Popen([argv0, "60"], executable=SLEEP, env=env)
        procs.append(p)
        # Popen returns as exec starts; the kernel fills in the new command line a
        # moment later (an empty cmdline until then, under load)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            with open(f"/proc/{p.pid}/cmdline", "rb") as f:
                if f.read().startswith(argv0.encode()):
                    break
            time.sleep(0.01)
        return p.pid
    yield start
    for p in procs:
        p.kill()
        p.wait()


def test_a_proton_games_exe_from_its_command_line(child, tmp_path):
    from soundboard.linux.voicesdk import exe_of
    assert exe_of(child("Z:\\srv\\Games\\Hunt\\Hunt.exe")) == "/srv/Games/Hunt/Hunt.exe"
    pfx = tmp_path / "pfx"
    (pfx / "drive_c").mkdir(parents=True)
    pid = child("C:\\Games\\Lethal\\Lethal.exe", env={**os.environ, "WINEPREFIX": str(pfx)})
    assert exe_of(pid) == str(pfx / "drive_c" / "Games" / "Lethal" / "Lethal.exe")


def test_a_native_program_is_its_exe(child):
    from soundboard.linux.voicesdk import exe_of
    assert exe_of(child("sleep")) == os.path.realpath(SLEEP)
    assert exe_of(2 ** 22 + 1) == ""   # no such process


@pytest.mark.parametrize("path,system", [
    ("/usr/bin/plasmashell", True), ("/usr/lib/firefox/firefox", True),
    ("/srv/wine/drive_c/windows/explorer.exe", True),
    ("/srv/steam/steamapps/common/Hunt/Hunt.exe", False),
    ("/srv/Games/native/game.x86_64", False), ("", False)])
def test_system_programs_dont_count(path, system):
    from engine.mic import voicesdk
    assert voicesdk._is_system(path) is system


class _X:
    """Just enough of Xlib to play the window manager: a window with a _NET_WM_PID,
    made the root's _NET_ACTIVE_WINDOW."""

    def __init__(self):
        x = ctypes.CDLL("libX11.so.6")   # its own handle: its prototypes are ours
        x.XOpenDisplay.restype = c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XDefaultRootWindow.restype = c_ulong
        x.XDefaultRootWindow.argtypes = [c_void_p]
        x.XCreateSimpleWindow.restype = c_ulong
        x.XCreateSimpleWindow.argtypes = [c_void_p, c_ulong, c_int, c_int, ctypes.c_uint,
                                          ctypes.c_uint, ctypes.c_uint, c_ulong, c_ulong]
        x.XInternAtom.restype = c_ulong
        x.XInternAtom.argtypes = [c_void_p, ctypes.c_char_p, c_int]
        x.XChangeProperty.argtypes = [c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int,
                                      c_void_p, c_int]
        x.XSync.argtypes = [c_void_p, c_int]
        x.XCloseDisplay.argtypes = [c_void_p]
        self.x, self.dpy = x, x.XOpenDisplay(None)
        assert self.dpy
        self.root = x.XDefaultRootWindow(self.dpy)

    def _set(self, win, prop, kind, value):
        data = (c_long * 1)(value)
        self.x.XChangeProperty(self.dpy, win, self.x.XInternAtom(self.dpy, prop, 0), kind, 32,
                               0, ctypes.cast(data, c_void_p), 1)

    def activate(self, pid: int | None, at=(0, 0, 10, 10), full=False):
        win = self.x.XCreateSimpleWindow(self.dpy, self.root, *at, 0, 0, 0)
        if pid is not None:
            self._set(win, b"_NET_WM_PID", 6, pid)          # XA_CARDINAL
        if full:
            self._set(win, b"_NET_WM_STATE", 4,             # XA_ATOM
                      self.x.XInternAtom(self.dpy, b"_NET_WM_STATE_FULLSCREEN", 0))
        self._set(self.root, b"_NET_ACTIVE_WINDOW", 33, win)   # XA_WINDOW
        self.x.XSync(self.dpy, 0)

    def close(self):
        self.x.XCloseDisplay(self.dpy)


@pytest.fixture
def xwm(monkeypatch):
    if not shutil.which("Xvfb"):
        pytest.skip("needs Xvfb")
    from xvfb import start_xvfb
    from soundboard.linux import voicesdk
    proc, n = start_xvfb()
    monkeypatch.setenv("DISPLAY", f":{n}")
    monkeypatch.setattr(voicesdk, "_dpy", None)
    wm = _X()
    yield wm
    if voicesdk._dpy is not None:
        voicesdk._dpy.close()
        voicesdk._dpy = None
    wm.close()
    proc.terminate()
    proc.wait(5)


def test_the_window_in_front_names_its_game(xwm, child):
    from soundboard.linux import voicesdk   # conftest stubs soundboard.mic.voicesdk's
    assert voicesdk.foreground_process() == (0, "")    # no active window yet
    pid = child("Z:\\games\\Hunt\\Hunt.exe")
    xwm.activate(pid)
    assert voicesdk.foreground_process() == (pid, "/games/Hunt/Hunt.exe")
    xwm.activate(os.getpid())                           # our own window
    assert voicesdk.foreground_process() == (0, "")
    xwm.activate(None)                                  # a window that names no process
    assert voicesdk.foreground_process() == (0, "")


def test_the_watcher_suggests_the_game_in_fronts_voice_engine(xwm, child):
    from engine.mic import voicesdk
    from soundboard.linux.voicesdk import foreground_process
    pid = child("Z:\\games\\Hunt\\Hunt.exe")
    xwm.activate(pid)
    w = voicesdk.Watcher(foreground=foreground_process,
                         scanner=lambda p: "game" if p.endswith("Hunt.exe") else None)
    deadline = time.monotonic() + 5
    while w.poll() != "game" and time.monotonic() < deadline:   # the scan is on a thread
        time.sleep(0.02)
    assert w.suggestion == "game"
    xwm.activate(child("/usr/bin/plasmashell"))         # the desktop: still the game
    assert w.poll() == "game"


def test_the_window_in_fronts_place_on_the_screen(xwm):
    """Where the game is: what the overlay's "the one the game is on" goes by."""
    from soundboard.linux import voicesdk
    assert voicesdk.active_window_rect() is None
    xwm.activate(None, at=(300, 200, 640, 360))
    assert voicesdk.active_window_rect() == (300, 200, 640, 360)


class _Screen:
    def __init__(self, x, y, w, h, k=1.0):
        from PySide6.QtCore import QRect
        self._g, self._k = QRect(x, y, w, h), k

    def geometry(self):
        return self._g

    def devicePixelRatio(self):
        return self._k


def test_the_games_monitor_is_the_one_its_middle_is_on(monkeypatch):
    from PySide6.QtGui import QGuiApplication
    from soundboard.linux import keys, voicesdk
    left, right = _Screen(0, 0, 1920, 1080), _Screen(1920, 0, 1280, 720, k=2.0)  # 2560x1440
    monkeypatch.setattr(QGuiApplication, "screens", staticmethod(lambda: [left, right]))
    monkeypatch.setattr(voicesdk, "active_window_rect", lambda: (2000, 100, 2400, 1300))
    assert keys.foreground_monitor_info() == ("", (1920, 0, 2560, 1440))
    monkeypatch.setattr(voicesdk, "active_window_rect", lambda: (100, 100, 800, 600))
    assert keys.foreground_monitor_info() == ("", (0, 0, 1920, 1080))
    monkeypatch.setattr(voicesdk, "active_window_rect", lambda: None)   # Wayland, no X
    assert keys.foreground_monitor_info() == ("", None)


def test_the_overlay_asks_where_the_game_is_on_x11(qapp, monkeypatch):
    import soundboard.ui.window.mainwindow  # noqa: F401 - applies the Linux patches
    from PySide6.QtGui import QGuiApplication
    from soundboard.control.hotkeys import winkeys
    from soundboard.features.sounds.overlays import overlaywindow as overlay
    sc = QGuiApplication.primaryScreen()
    g, k = sc.geometry(), sc.devicePixelRatio()
    asked = []

    def where():
        asked.append(1)
        return "", (g.left(), g.top(), round(g.width() * k), round(g.height() * k))
    monkeypatch.setattr(winkeys, "foreground_monitor_info", where)
    monkeypatch.setattr(QGuiApplication, "platformName", staticmethod(lambda: "xcb"))
    win = overlay.OverlayWindow.__new__(overlay.OverlayWindow)   # only _screen is used
    look = type("Look", (), {"monitor": overlay.MONITOR_GAME})()
    win.ov = type("Ov", (), {"view": "", "look": lambda self, view: look})()
    assert overlay.OverlayWindow._screen(win) is sc and asked


def test_a_full_screen_game_in_front_is_noticed(xwm):
    from soundboard.linux import voicesdk   # (conftest stubs what tips asks)
    assert not voicesdk.fullscreen_in_front()               # nothing in front
    xwm.activate(1)
    assert not voicesdk.fullscreen_in_front()               # a window
    xwm.activate(1, full=True)
    assert voicesdk.fullscreen_in_front()
    xwm.activate(os.getpid(), full=True)                # the board itself
    assert not voicesdk.fullscreen_in_front()
