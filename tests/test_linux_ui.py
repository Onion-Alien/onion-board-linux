"""Linux: the main window's and the setup guide's cable buttons make the cable with
soundboard.linux.vcable (no installer, no download, no restart), and "game has no
microphone setting" makes it the default mic. The sound server is a stand-in."""
import sys

import pytest

from engine.playback import engine
from soundboard.linux import vcable

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

OUTS = ["Built-in Audio Analog Stereo", vcable.SINK_DESC]
INS = ["Blue Yeti Analog Stereo", vcable.SOURCE_DESC]


@pytest.fixture
def server(monkeypatch):
    """A sound server where the cable appears once vcable.install() runs."""
    state = {"cable": False, "installs": 0, "default_mic": "", "works": True}

    def list_devices(kind):
        names = INS if kind == "input" else OUTS
        if not state["cable"]:
            names = [n for n in names if "Onion Board" not in n]
        return [{"name": n, "index": i} for i, n in enumerate(names)]

    def install():
        state["installs"] += 1
        state["cable"] = state["works"]
        return state["works"]

    def default_mic():
        state["default_mic"] = vcable.SOURCE
        return state["works"]
    monkeypatch.setattr(engine, "list_devices", list_devices)
    monkeypatch.setattr(engine, "default_device_name", lambda kind: None)
    monkeypatch.setattr(engine, "rescan", lambda: True)
    monkeypatch.setattr(vcable, "install", install)
    monkeypatch.setattr(vcable, "make_default_mic", default_mic)
    for name in ("set_main_device", "set_mon_device", "set_mic_device"):
        monkeypatch.setattr(engine.Engine, name, lambda self, n, _name=name: None)
    return state


@pytest.fixture
def window(qapp, app_dir, server):
    from PySide6.QtCore import QEvent
    from soundboard.ui.window import mainwindow
    w = mainwindow.MainWindow()
    toasts = []
    w.toast = lambda text, kind="", *a, **k: toasts.append((kind, text))
    yield w, toasts
    w.soundctl._load_thread.join(15)
    w.close()
    w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)


def test_main_window_makes_the_cable(window, server):
    w, toasts = window
    w.micctl.install_cable()
    assert server["installs"] == 1 and server["cable"]
    assert toasts[-1][0] == "ok" and vcable.SOURCE_DESC in toasts[-1][1]


def test_cable_card_says_make_not_install_on_every_refresh(window, server):
    """_update_flow sets the button's text on each refresh: on the cable route with no
    cable it must still say make (Linux makes it), never Windows' install words."""
    w, _ = window
    w.cfg.route = "cable"
    w.statusctl.virtual_mic = None
    w.statusctl._update_flow()
    assert not w.btn_install.isHidden()
    assert w.btn_install.text() == "Make the virtual cable"
    assert "Install" not in w.btn_install.text()
    w.cfg.route = "mic"   # the same button on the mic route keeps the mic's words
    w.statusctl._update_flow()
    assert "cable" not in w.btn_install.text()


def test_main_window_says_when_it_cant(window, server):
    w, toasts = window
    server["works"] = False
    w.micctl.install_cable()
    assert toasts[-1][0] == "warn" and "PipeWire" in toasts[-1][1]


def test_game_with_no_mic_setting_gets_the_cable_as_default_mic(window, server):
    w, toasts = window
    w.cfg.route = "cable"   # (a new user starts on the mic: tests/test_linux_directmic.py)
    w.micctl.open_windows_mic()
    assert server["default_mic"] == vcable.SOURCE and toasts[-1][0] == "ok"


def test_setup_guide_makes_the_cable_with_no_download_or_restart(window, server, qapp,
                                                                monkeypatch):
    from soundboard.online.network import net
    from soundboard.features.setup.wizard import cablestep, setupwizard
    w, _ = window
    w.cfg.route = "cable"   # a cable user (a new one starts on the mic)
    from conftest import process_events
    monkeypatch.setattr(net, "allowed", lambda feature: feature != "setup_downloads")
    cablestep.resume_after_restart(True)   # no registry, no error
    wiz = setupwizard.SetupWizard(w)
    try:
        wiz.recheck_cable(rescan=False)
        assert not wiz.cable_ok()
        assert wiz.btn_cable.text() == "✚  Make it now (free, no download)"
        assert wiz.btn_cable.isEnabled()          # nothing to download: always allowed
        assert wiz.btn_restart.isHidden()
        wiz.install_cable()
        assert server["installs"] == 1 and wiz.cable_ok()
        # (the devices are re-scanned on the device thread)
        assert process_events(qapp, lambda: "Installed and connected" in wiz.cable_status.text(), 5)
        assert w.cfg.main_device == vcable.SINK_DESC
    finally:
        wiz.done(0)
        wiz.deleteLater()


def test_settings_has_no_cable_download_switch(window):
    """The cable is made, not downloaded: its switch and its explanation are hidden;
    Tor's download switch beside it stays."""
    from PySide6.QtWidgets import QLabel
    from soundboard.features.settings.settings import SettingsDialog
    w, _ = window
    d = SettingsDialog(w, "privacy")
    try:
        assert d.net_boxes["setup_downloads"].isHidden()
        assert not d.net_boxes["tor_download"].isHidden()
        [hint] = [lb for lb in d.findChildren(QLabel)
                  if lb.text() == d.NET_HINTS["setup_downloads"]]   # its VB-Cable text
        assert hint.isHidden()
    finally:
        d.close()
        d.deleteLater()


def test_a_built_copy_that_cant_update_says_why_not_git_pull():
    from soundboard.linux.wording import update_phrases
    assert update_phrases(False, "") == []   # from source: git pull is right
    [(old, new), (old_html, new_html)] = update_phrases(True, "/opt/apps/OnionBoard.AppImage")
    assert "git pull" in old and "git pull" not in new and "(/opt/apps)" in new
    assert "<code>git pull</code>" in old_html and "release page" in new_html
    assert "isn't the AppImage" in update_phrases(True, "")[0][1]


def test_no_triggers_tab_until_onion_watch_runs_on_linux(window, qapp):
    """Hidden, not removed (the window still finds it), and it never asks for
    attention, even with triggers brought over from Windows."""
    w, _ = window
    i = w.tabs.indexOf(w.triggers)
    assert i >= 0 and not w.tabs.isTabVisible(i) and w.tabs.currentIndex() != i
    w._nudge_triggers(i)
    for _ in range(5):
        qapp.processEvents()
    assert not any("Onion Watch" in text for _kind, text in window[1])


class _OverlayHost:
    def __init__(self):
        from types import SimpleNamespace
        from soundboard.sounds.library import Config
        self.cfg = Config()
        self.audio = {}
        self.engine = SimpleNamespace(sending=False)
        self.tabctl = SimpleNamespace(tab_on=lambda _k: False)
        self.registered = 0
        self.hkctl = self

    def register_hotkeys(self):
        self.registered += 1

    def __getattr__(self, name):
        return lambda *a, **k: None


def test_overlay_preview_lets_clicks_through(qapp, monkeypatch):
    """Show preview is only to look at: upstream makes it click-through with a Windows
    window style, here it's Qt's flag, while the preview is up and no longer."""
    from PySide6.QtCore import Qt
    from soundboard.control.hotkeys import winkeys
    from soundboard.ui.window import mainwindow  # noqa: F401  (applies the Linux patches)
    from soundboard.features.sounds.overlays.overlay import Overlay
    monkeypatch.setattr(winkeys, "exclusive_fullscreen", lambda: False)
    ov = Overlay(_OverlayHost(), None)
    try:
        def through():
            return bool(ov.window.windowHandle().flags() & Qt.WindowTransparentForInput)
        ov.preview(30)
        assert ov.window.isVisible() and through()
        ov._end_preview()
        assert not through()
        ov.preview(30)
        ov.open()            # the real overlay takes clicks
        assert ov.is_open and not through()
    finally:
        ov.shutdown()


XCB_CHECK = r"""
import ctypes, sys, time
from PySide6.QtWidgets import QApplication
app = QApplication([])
from soundboard.control.hotkeys import winkeys
from soundboard.ui.window import mainwindow
from soundboard.features.sounds.overlays.overlay import Overlay
sys.path.insert(0, "tests")
from test_linux_ui import _OverlayHost
winkeys.exclusive_fullscreen = lambda: False
X, Xe = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXext.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p
Xe.XShapeGetRectangles.restype = ctypes.c_void_p
d = ctypes.c_void_p(X.XOpenDisplay(None))
ov = Overlay(_OverlayHost(), None)

def input_rects():
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)
    X.XSync(d, 0)
    n, order = ctypes.c_int(), ctypes.c_int()
    Xe.XShapeGetRectangles(d, ctypes.c_ulong(int(ov.window.winId())), 2,  # ShapeInput
                           ctypes.byref(n), ctypes.byref(order))
    return n.value
ov.preview(30)
during = input_rects()
ov._end_preview()
print("RECTS", during, input_rects())
ov.shutdown()
"""


def test_overlay_preview_has_no_input_shape_on_x11(tmp_path):
    """On a real X server (a private Xvfb): while the preview is up its window has an
    empty input shape, so a click goes to the window under it; then it's whole again."""
    import os
    import shutil
    import subprocess
    from pathlib import Path
    if not shutil.which("Xvfb"):
        pytest.skip("needs Xvfb")
    from xvfb import start_xvfb
    proc, n = start_xvfb()
    try:
        root = Path(__file__).resolve().parent.parent
        env = {**os.environ, "DISPLAY": f":{n}", "QT_QPA_PLATFORM": "xcb",
               "APPDATA": str(tmp_path), "XDG_DATA_HOME": str(tmp_path),
               "XDG_CONFIG_HOME": str(tmp_path)}
        r = subprocess.run([sys.executable, "-c", XCB_CHECK], cwd=root, env=env,
                           capture_output=True, text=True, timeout=60)
    finally:
        proc.kill()
        proc.wait()
    if "could not load the Qt platform plugin" in r.stderr.lower():
        pytest.skip("Qt's xcb plugin can't load here (libxcb-icccm4 / -keysyms1)")
    line = [s for s in r.stdout.splitlines() if s.startswith("RECTS")]
    assert line, r.stderr[-2000:]
    during, after = map(int, line[0].split()[1:])
    assert during == 0 and after >= 1


def test_the_triggers_timer_firing_mid_build_is_no_crash(qapp, app_dir, server, monkeypatch):
    """The window starts load_triggers' 50 ms timer half-way through being built, and
    the splash's pump runs pending events after that: on a slow PC (the Fedora VM, at
    every start) the timer fired before __init__ had set _shut_down (AttributeError,
    logged as a crash). Upstream's code; the Linux hook gives it a class default."""
    import time

    from PySide6.QtCore import QEvent

    from soundboard.ui.window import mainwindow
    from soundboard.ui.bun.brand import splash

    def slow_pump():
        time.sleep(0.07)   # past a 50 ms timer started while building
        qapp.processEvents()
    monkeypatch.setattr(splash, "pump", slow_pump)
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *e: errors.append(e[1]))
    w = mainwindow.MainWindow()
    try:
        assert errors == []
    finally:
        w.soundctl._load_thread.join(15)
        w.close()
        w.deleteLater()
        qapp.sendPostedEvents(None, QEvent.DeferredDelete)


def _starting_window(qapp, monkeypatch, calls):
    """The main window built as the app starts (its splash up), every engine device
    call recorded with the time it came."""
    import time

    from soundboard.ui.window import mainwindow
    from soundboard.ui.bun.brand import splash
    monkeypatch.setattr(splash, "_splash", object())   # (only looked at, never shown)
    for name in ("set_main_device", "set_mon_device", "set_mic_device",
                 "set_obs_device", "set_copy_devices"):
        def record(self, n, _name=name):
            calls.append((_name, n, time.monotonic()))
            if _name in ("set_main_device", "set_mon_device"):
                self.names[_name[4:7]] = n
        monkeypatch.setattr(engine.Engine, name, record)
    w = mainwindow.MainWindow()
    monkeypatch.setattr(splash, "_splash", None)
    return w


def _wait(qapp, secs):
    import time
    end = time.monotonic() + secs
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.02)


def _close(qapp, w):
    from PySide6.QtCore import QEvent

    from soundboard.linux import portal
    portal.may_bind.set()   # (a starting window's timer goes with it)
    w.soundctl._load_thread.join(15)
    w.close()
    w.deleteLater()
    qapp.sendPostedEvents(None, QEvent.DeferredDelete)


def test_the_outputs_open_after_the_window_is_up_at_start(qapp, app_dir, server,
                                                          monkeypatch):
    """The window's first show holds Python's lock for ~100 ms on a slow PC: the
    outputs (not the mic) open a moment later, so their callbacks aren't starved."""
    import time

    from soundboard.linux import ui
    calls = []
    w = _starting_window(qapp, monkeypatch, calls)
    built = time.monotonic()
    try:
        assert [c[0] for c in calls] == ["set_mic_device"]
        _wait(qapp, ui.OUTPUTS_AFTER_MS / 1000 + 0.5)
        opened = {c[0]: c for c in calls}
        assert {"set_main_device", "set_mon_device", "set_copy_devices",
                "set_obs_device"} <= set(opened)
        assert opened["set_mon_device"][1] == "Built-in Audio Analog Stereo"
        assert opened["set_main_device"][2] - built >= ui.OUTPUTS_AFTER_MS / 1000 - 0.3
        assert ui._held is None
    finally:
        _close(qapp, w)


def test_hotkeys_go_to_the_desktop_after_the_window_is_up_at_start(qapp, app_dir, server,
                                                                    monkeypatch):
    """GNOME's "allow these shortcuts?" dialog has no parent: asked for before the
    window and the setup guide showed, it opened under them and nobody saw it."""
    from soundboard.linux import portal, ui
    w = _starting_window(qapp, monkeypatch, [])
    try:
        assert not portal.may_bind.is_set()
        _wait(qapp, ui.BIND_AFTER_MS / 1000 + 0.3)
        assert portal.may_bind.is_set()
    finally:
        portal.may_bind.set()
        _close(qapp, w)


def test_a_tests_window_binds_at_once(qapp, app_dir, server):
    from soundboard.linux import portal
    from soundboard.ui.window import mainwindow
    w = mainwindow.MainWindow()
    try:
        assert portal.may_bind.is_set()
    finally:
        _close(qapp, w)


def test_an_output_picked_while_held_back_stays(qapp, app_dir, server, monkeypatch):
    from soundboard.linux import ui
    calls = []
    w = _starting_window(qapp, monkeypatch, calls)
    try:
        w.engine.set_mon_device("USB Headset")   # the user, before the outputs opened
        _wait(qapp, ui.OUTPUTS_AFTER_MS / 1000 + 0.5)
        # (the watchdog may retry it: these stand-ins open nothing)
        assert {c[1] for c in calls if c[0] == "set_mon_device"} == {"USB Headset"}
        assert any(c[0] == "set_main_device" for c in calls)
    finally:
        _close(qapp, w)


def test_a_tests_window_opens_its_outputs_at_once(qapp, app_dir, server, monkeypatch):
    from soundboard.ui.window import mainwindow
    calls = []
    monkeypatch.setattr(engine.Engine, "set_mon_device",
                        lambda self, n: calls.append(n))
    w = mainwindow.MainWindow()
    try:
        assert calls == ["Built-in Audio Analog Stereo"]
    finally:
        _close(qapp, w)


@pytest.mark.parametrize("why", ["x11-only", "no-portal", ""])
def test_settings_hotkeys_says_when_the_desktop_limits_them(window, why, monkeypatch):
    # Sway: X11 grabs only, the status line's note is soon replaced; Settings keeps it
    from PySide6.QtWidgets import QLabel

    from soundboard.linux import ui
    from soundboard.features.settings.settings import SettingsDialog
    w, _toasts = window
    monkeypatch.setattr(type(w.hotkeys), "why", property(lambda self: why))
    d = SettingsDialog(w, "hotkeys")
    try:
        notes = [lb.text() for lb in d.findChildren(QLabel, "hotkeyslimit")]
        assert notes == ([ui.HOTKEY_WORDS[why]] if why else [])
    finally:
        d.close()
        d.deleteLater()


def test_settings_never_offers_what_linux_has_not_got(window):
    """Gamepad buttons (nothing reads one yet) and "Keys in games" (a grab always takes
    the key): no card, a search for them finds none, and no empty card stays behind."""
    from PySide6.QtWidgets import QCheckBox, QFrame

    from soundboard.features.settings.settings import SettingsDialog
    from soundboard.linux import ui
    w, _toasts = window
    d = SettingsDialog(w, "hotkeys")
    try:
        for words in ("", "gamepad", "xbox", "games get the key", ""):
            d._apply_search(words)
            assert d.pad_views.isHidden() or not d.pad_views.isVisibleTo(d), words
            box = next(b for b in d.findChildren(QCheckBox) if ui._games_get_the_key(b))
            card = box.parentWidget()
            while not (isinstance(card, QFrame) and card.objectName() == "setcard"):
                card = card.parentWidget()
            assert card.isHidden(), words
    finally:
        d.close()
        d.deleteLater()


def test_the_add_ons_page_offers_onion_pocket_but_not_onion_watch(window):
    """The whole card used to be hidden: Settings > Add-ons was a blank page."""
    from soundboard.features.settings.settings import SettingsDialog
    w, _toasts = window
    d = SettingsDialog(w, "help")
    try:
        card = d._addons_card_w
        for words in ("", "pocket", ""):
            d._apply_search(words)
            assert not card.isHidden(), words
            assert d.pocket_buttons["report"].isVisibleTo(card), words
            assert not any(b.isVisibleTo(card) for b in d.watch_buttons.values()), words
        d._watch_refresh()   # (the Tabs page and Offline mode do)
        assert not any(b.isVisibleTo(card) for b in d.watch_buttons.values())
        assert "onion watch" not in d._words_of(card)
    finally:
        d.close()
        d.deleteLater()


def test_the_mic_cards_starting_ends_by_the_clock(window):
    """It stayed on "Starting…" with a working mic: the one redraw came early, and the
    effect that redraws it on Windows never runs here."""
    import time
    win, _ = window
    assert win.SETTLE_S <= 5   # nothing to load
    win._settle_until = time.monotonic() + 60
    waiting = win.micctl._direct_health()
    win._settle_until = 0.0
    assert win.micctl._direct_health() != waiting   # so the tick redraws the card


def test_the_set_up_button_has_no_admin_shield(qapp, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    import soundboard.ui.window.mainwindow  # noqa: F401 - applies the Linux patches
    from soundboard.features.setup.devices import micupdate
    from soundboard.ui.kit.visuals import icons
    drawn = []
    monkeypatch.setattr(icons, "set_icon", lambda btn, name, *a, **k: drawn.append(name))
    micupdate._shield(QPushButton())
    assert drawn == ["mic"]


# ---------------------------------------------------------------- patches that land

def test_a_replaced_method_that_moved_upstream_stops_the_import():
    """A replacement that doesn't wrap the original would add a method nothing calls."""
    from soundboard.linux import ui

    class Moved:
        pass
    with pytest.raises(AttributeError, match="Moved.gone"):
        ui._swap(Moved, "gone", lambda self: None)


def test_every_patch_is_on_the_method_upstream_calls(qapp):
    from soundboard.linux import ui
    from soundboard.features.settings import settings  # noqa: F401 - its hook patches the pages
    from soundboard.features.settings.addons import AddonsPage
    from soundboard.features.settings.keys import KeysPage
    from soundboard.features.settings.privacy import PrivacyPage
    from soundboard.features.setup.wizard import cablestep, setupwizard
    from soundboard.features.setup.devices.audiorecovery import RecoveryCard
    from soundboard.features.sounds.overlays.overlay import Overlay
    from soundboard.features.sounds.overlays.overlaywindow import OverlayWindow
    from soundboard.features.voice.voicepanel import SpeechPanel
    from soundboard.ui.window import mainwindow
    from soundboard.features.setup.appsetupcontrol import AppSetupControl
    from soundboard.features.routing.devicecontrol import DeviceControl
    from soundboard.ui.window.hotkeycontrol import HotkeyControl
    from soundboard.features.routing.miccontrol import MicControl
    from soundboard.features.routing.routecontrol import RouteControl
    patched = [(AppSetupControl, "_heard_device"), (DeviceControl, "_init_devices"),
               (HotkeyControl, "on_hotkeys_failed"), (RouteControl, "set_route"),
               (MicControl, "install_cable"), (MicControl, "open_windows_mic"),
               (mainwindow.MainWindow, "shutdown"), (mainwindow.MainWindow, "__init__"),
               (mainwindow.MainWindow, "_nudge_triggers"), (OverlayWindow, "_screen"),
               (OverlayWindow, "present"), (OverlayWindow, "changeEvent"),
               (Overlay, "_set_previewing"), (SpeechPanel, "_refresh_translation"),
               (SpeechPanel, "reader_name"),
               (setupwizard.SetupWizard, "recheck_cable"),
               (setupwizard.SetupWizard, "install_cable"), (RecoveryCard, "__init__"),
               (PrivacyPage, "_switches_card"), (AddonsPage, "_watch_block"),
               (KeysPage, "_hotkeys")]
    # (each one's code object is linux/ui.py's: the name is where upstream looks)
    left = [f"{c.__name__}.{n}" for c, n in patched
            if getattr(c, n).__code__.co_filename != ui.__file__]
    assert left == []
    assert cablestep.resume_after_restart(True) is None   # no registry, no error
    # the setters held back at start-up, and the ones the engine really has
    assert all(callable(getattr(engine.Engine, n)) for n in ui._OUTPUT_SETTERS)


def test_settings_has_no_mic_helper_switch(window):
    """"Don't ask for admin each time": Windows' helper, and no admin step here."""
    from soundboard.features.settings.settings import SettingsDialog
    from soundboard.features.setup.devices.audiorecovery import RecoveryCard
    w, _ = window
    d = SettingsDialog(w, "audio")
    try:
        card = d.findChild(RecoveryCard)
        assert card is not None
        assert card.helper.isHidden() and card.helper_hint.isHidden()
    finally:
        d.close()


def test_offline_the_guide_still_makes_the_cable(window, server, monkeypatch):
    """Upstream hides the button offline: its installer is a download, this cable isn't."""
    from soundboard.online.network import net
    from soundboard.features.setup.wizard import setupwizard
    w, _ = window
    w.cfg.route = "cable"
    monkeypatch.setattr(net, "offline", lambda: True)
    monkeypatch.setattr(net, "allowed", lambda feature: False)
    wiz = setupwizard.SetupWizard(w)
    try:
        wiz.recheck_cable(rescan=False)
        assert not wiz.btn_cable.isHidden() and wiz.btn_cable.isEnabled()
        assert wiz.btn_cable.text() == "✚  Make it now (free, no download)"
        words = wiz.cable_status.text()
        assert "download" not in words and "driver" not in words and "Offline" not in words
    finally:
        wiz.done(0)
        wiz.deleteLater()


def test_the_guides_cable_step_is_in_the_apps_language(window, server, monkeypatch):
    from soundboard import i18n
    from soundboard.features.setup.wizard import setupwizard
    from soundboard.online.network import net
    w, _ = window
    w.cfg.route = "cable"
    server["works"] = False
    monkeypatch.setattr(net, "offline", lambda: True)
    was = i18n.current()
    i18n.set_language("de")
    wiz = None
    try:
        wiz = setupwizard.SetupWizard(w)
        wiz.recheck_cable(rescan=False)
        assert "Jetzt" in wiz.btn_cable.text() and "Make" not in wiz.btn_cable.text()
        wiz.install_cable()
        words = wiz.cable_status.text()
        assert "PipeWire oder PulseAudio" in words and "needs" not in words
    finally:
        i18n.set_language(was)
        if wiz is not None:
            wiz.done(0)
            wiz.deleteLater()


def test_the_mic_route_is_never_called_a_driver(window):
    w, _ = window
    assert w.seg_mic.text() == "Onion Board Mic"
    assert "real mic" not in w.seg_mic.toolTip()


def test_triggers_is_never_offered(window):
    """The tab is hidden until Onion Watch runs here: no switch, no + More tabs, no guide."""
    from soundboard.features.settings.settings import SettingsDialog
    from soundboard.features.setup.wizard import setupwizard
    w, _ = window
    assert "triggers" not in w.tabctl._more_tab_keys()
    assert "radio" in w.tabctl._more_tab_keys()
    d = SettingsDialog(w, "tabs")
    try:
        assert d.tab_boxes["triggers"].isHidden() and not d.tab_boxes["radio"].isHidden()
    finally:
        d.close()
    wiz = setupwizard.SetupWizard(w)
    try:
        assert "triggers" not in wiz.tab_buttons and "radio" in wiz.tab_buttons
    finally:
        wiz.done(0)
        wiz.deleteLater()


def test_the_guides_discord_check_knows_discords_linux_name():
    from soundboard.features.setup.guides import chatguide
    from soundboard.features.setup.wizard import setupwizard  # noqa: F401 - its hook adds them
    assert "discord" in chatguide.DISCORD_EXES and "discord.exe" in chatguide.DISCORD_EXES


def test_the_mixer_comes_back_after_the_mini_player_here(window, qapp):
    """test_livesize.py's, narrower: Linux's fonts let the whole window fit at its 440 px."""
    import time
    w, _ = window

    def settle():
        end = time.monotonic() + 0.5
        while time.monotonic() < end:
            qapp.processEvents()
    w.show()
    w.tabs.setCurrentWidget(w.apps)
    w.resize(750, 800)
    settle()
    assert not w.fitctl.is_mini()
    w.resize(400, 800)
    settle()
    assert w.fitctl.is_mini()
    w.resize(750, 800)
    settle()
    assert not w.fitctl.is_mini()


# ---------------------------------------------------------------- FFmpeg

def _no_ffmpeg(monkeypatch, state="missing"):
    from soundboard.online.tools import ffmpegget
    h = ffmpegget.Health(state, why="" if state == "missing" else "bad build")
    monkeypatch.setattr(ffmpegget, "check", lambda: h)
    monkeypatch.setattr(ffmpegget, "last", lambda: h)
    return h


def test_the_ffmpeg_bar_says_what_to_install_and_looks_again(window, qapp, monkeypatch):
    """Nothing is downloaded on Linux, and nothing is tried by itself at each start."""
    from soundboard.online.tools import ffmpegget
    w, toasts = window
    ff = w.ffctl
    assert ff.may_get() is False
    h = _no_ffmpeg(monkeypatch)
    ff.on_answer(h, None)
    assert not ff.bar.isHidden() and not ff.getting
    assert "Install ffmpeg" in ff.lbl.text()
    assert ff.fix_btn.text() == "Check again"
    # still missing: said again, on a toast
    ff.fix_clicked(ff.fix_btn)
    ff.on_answer(h, None)
    assert toasts[-1][0] == "warn" and "Install ffmpeg" in toasts[-1][1]
    assert not ff.getting
    # installed meanwhile: it says so and the bar goes
    ok = ffmpegget.Health(ffmpegget.OK, version="6.1")
    monkeypatch.setattr(ffmpegget, "last", lambda: ok)
    ff.fix_clicked(ff.fix_btn)
    ff.on_answer(ok, None)
    assert toasts[-1][0] == "ok" and "6.1" in toasts[-1][1]
    assert ff.bar.isHidden()


def test_offline_the_ffmpeg_button_still_looks(window, monkeypatch):
    """Looking on this PC isn't going online: upstream's button refuses in Offline mode."""
    from soundboard.online.tools import ffmpegget
    from soundboard.online.network import net
    w, toasts = window
    monkeypatch.setattr(net, "offline", lambda: True)
    asked = []
    monkeypatch.setattr(ffmpegget, "check", lambda: asked.append(1) or ffmpegget.Health("missing"))
    w.ffctl.checking = False
    w.ffctl.fix_clicked(w.ffctl.fix_btn)
    assert w.ffctl.checking
    assert not any("switched off" in text for _kind, text in toasts)


def test_settings_says_to_install_ffmpeg(window, monkeypatch):
    from soundboard.features.settings.settings import SettingsDialog
    w, _ = window
    _no_ffmpeg(monkeypatch)
    d = SettingsDialog(w, "updates")
    try:
        d.privacy._ffmpeg_sync()
        assert "Install ffmpeg" in d.ff_note.text() and "download" not in d.ff_note.text()
        assert d.btn_ffmpeg.text() == "Check again" and not d.btn_ffmpeg.toolTip()
        assert d.net_boxes["ffmpeg_download"].isHidden()
        _no_ffmpeg(monkeypatch, "broken")
        d.privacy._ffmpeg_sync()
        assert "bad build" in d.ff_note.text() and "Install ffmpeg again" in d.ff_note.text()
    finally:
        d.close()


def test_settings_says_the_distribution_updates_ffmpeg(window):
    from PySide6.QtWidgets import QLabel

    from soundboard.features.settings.settings import SettingsDialog
    d = SettingsDialog(window[0], "updates")
    try:
        words = [x.text() for x in d.findChildren(QLabel) if "Only yt-dlp" in x.text()]
        assert len(words) == 1
        assert "distribution keeps FFmpeg" in words[0] and "The others update" in words[0]
        assert "They update with the app" not in words[0]
    finally:
        d.close()


def test_read_by_never_names_windows(qapp):
    """The Say bar's "Read by: …" before the voice list is in (or with no speech) names
    the default voice, not "Windows default"."""
    from types import SimpleNamespace
    from soundboard.i18n import _
    from soundboard.features.voice.voicepanel import SpeechPanel
    loading = SimpleNamespace(cb_voice=SimpleNamespace(
        isEnabled=lambda: False, currentData=lambda: "", currentText=lambda: ""))
    name = SpeechPanel.reader_name(loading)
    assert "Windows" not in name and name
    assert "Windows" not in _("Read by: {voice}", voice=name)
    picked = SimpleNamespace(cb_voice=SimpleNamespace(
        isEnabled=lambda: True, currentData=lambda: "x", currentText=lambda: "Alan (en-gb)"))
    assert SpeechPanel.reader_name(picked) == "Alan (en-gb)"


def test_a_maximised_window_stays_maximised_when_the_desktop_unmaximises_it(window, qapp):
    """GNOME maps a maximised window, then sets it back to normal by itself a moment
    later: that isn't the user's choice, so it's undone and not saved."""
    from PySide6.QtCore import Qt
    w, _ = window
    w.cfg.window_maximized = True
    w.showMaximized()
    qapp.processEvents()
    w.setWindowState(Qt.WindowState.WindowNoState)   # the desktop, just after the show
    qapp.processEvents()
    assert w.cfg.window_maximized
    qapp.processEvents()
    assert w.isMaximized()


def test_the_users_own_unmaximise_is_kept(window, qapp):
    w, _ = window
    w.cfg.window_maximized = True
    w.showMaximized()
    qapp.processEvents()
    w._max_settle_until = 0.0   # a while later
    w.showNormal()
    qapp.processEvents()
    qapp.processEvents()
    assert not w.isMaximized() and not w.cfg.window_maximized


def _plugging_window(qapp, monkeypatch, state):
    """A window as the app starts it, whose sound server has what `state` lists; the
    devices the engine is given land in state["opened"]."""
    from engine.capture import appaudio
    from soundboard.linux import audio
    from soundboard.linux import ui

    class Watch:
        alive, generation, server_gen = True, 1, 1

        def start(self):
            return True

        def stop(self):
            pass
    state["watch"] = Watch()
    monkeypatch.setattr(audio, "watch", state["watch"])
    monkeypatch.setattr(ui, "DEVICES_SETTLE_S", 0.05)
    monkeypatch.setattr(engine, "list_devices", lambda kind: [
        {"name": n, "index": i} for i, n in enumerate(state[kind])])
    monkeypatch.setattr(engine, "find_device", lambda kind, name: (
        state[kind].index(name) if name in state[kind] else None))
    monkeypatch.setattr(engine, "list_name", lambda index: state["output"][index])
    monkeypatch.setattr(audio, "default_now", lambda kind: (state[kind] or [None])[-1])
    monkeypatch.setattr(appaudio, "default_output_name", lambda: (state["output"] or [None])[-1])
    monkeypatch.setattr(engine, "default_device_name", lambda kind: (state[kind] or [None])[-1])
    calls = state["opened"] = []
    w = _starting_window(qapp, monkeypatch, calls)
    w._default_timer.setInterval(50)
    _wait(qapp, 1.2)
    calls.clear()
    return w


def _plugged(state, **lists):
    state.update(lists)
    state["watch"].generation += 1
    state["watch"].server_gen += 1


def _names(cb):
    return [cb.itemData(i) for i in range(cb.count()) if cb.itemData(i)]


def test_speakers_and_a_mic_plugged_in_are_used_by_themselves(qapp, app_dir, server, monkeypatch):
    """Nothing noticed them on Linux: the boxes kept the old lists until Re-scan, and the
    headphones stayed on an output that was gone."""
    from conftest import process_events
    state = {"output": ["Dummy Output"], "input": []}
    w = _plugging_window(qapp, monkeypatch, state)
    try:
        assert _names(w.cb_mic) == []
        _plugged(state, output=["Speakers"], input=["Desk Mic"])
        assert process_events(qapp, lambda: w.cfg.mon_device == "Speakers"
                              and w.cfg.mic_device == "Desk Mic", 5)
        assert process_events(qapp, lambda: all(
            want in [c[:2] for c in state["opened"]]
            for want in (("set_mon_device", "Speakers"), ("set_mic_device", "Desk Mic"))), 5)
        assert _names(w.cb_mon) == ["Speakers"] and _names(w.cb_mic) == ["Desk Mic"]
    finally:
        _close(qapp, w)


def test_a_second_mic_plugged_in_is_offered_and_changes_nothing(qapp, app_dir, server,
                                                                monkeypatch):
    from conftest import process_events
    state = {"output": ["Speakers"], "input": ["Desk Mic"]}
    w = _plugging_window(qapp, monkeypatch, state)
    closed = []
    monkeypatch.setattr(engine.Engine, "close_streams", lambda self: closed.append(1))
    try:
        _plugged(state, input=["Desk Mic", "Headset Mic"])
        assert process_events(qapp, lambda: "Headset Mic" in _names(w.cb_mic), 5)
        assert w.cfg.mic_device == "Desk Mic" and w.cb_mic.currentData() == "Desk Mic"
        _plugged(state, input=["Desk Mic"])   # ...and out again
        assert process_events(qapp, lambda: "Headset Mic" not in _names(w.cb_mic), 5)
        assert not closed   # the sound that's playing goes on
        assert ("set_mic_device", "Headset Mic") not in [c[:2] for c in state["opened"]]
    finally:
        _close(qapp, w)


def test_speakers_picked_by_hand_stay_when_others_are_plugged_in(qapp, app_dir, server,
                                                                 monkeypatch):
    from conftest import process_events
    state = {"output": ["Speakers"], "input": ["Desk Mic"]}
    w = _plugging_window(qapp, monkeypatch, state)
    try:
        w.cfg.mon_follows_default = False
        _plugged(state, output=["Speakers", "Headset"])
        assert process_events(qapp, lambda: "Headset" in _names(w.cb_mon), 5)
        _wait(qapp, 0.3)
        assert w.cfg.mon_device == "Speakers"
    finally:
        _close(qapp, w)


def test_onion_boards_own_mic_as_the_last_output_is_no_default(monkeypatch):
    from soundboard.linux import appaudio, audio, directmic
    monkeypatch.setattr(audio, "default_now", lambda kind: directmic.SINK_DESC)
    assert appaudio.default_output_name() is None
    monkeypatch.setattr(audio, "default_now", lambda kind: "Speakers")
    assert appaudio.default_output_name() == "Speakers"


def test_the_open_setup_guide_shows_what_was_plugged_in(qapp, app_dir, server, monkeypatch):
    """Its first step kept the devices from when it opened: a new user plugging in the mic
    the guide asks for still read that there was none."""
    from conftest import process_events
    from soundboard.features.setup.wizard import setupwizard
    state = {"output": ["Dummy Output"], "input": []}
    w = _plugging_window(qapp, monkeypatch, state)
    wiz = setupwizard.SetupWizard(w)
    try:
        assert wiz._no_mics and wiz.stack.currentIndex() == wiz.dev_index
        wiz.chk_send.setChecked(False)
        first = wiz.stack.widget(0)
        _plugged(state, output=["Other", "Speakers"], input=["Other Mic", "Desk Mic"])
        assert process_events(qapp, lambda: wiz.stack.widget(0) is not first, 5)
        assert not wiz._no_mics and wiz._tile_mic() == "Desk Mic" == w.cfg.mic_device
        assert w.cfg.mon_device == "Speakers"          # the defaults, not the first listed
        assert not wiz.chk_send.isChecked()            # as they left it
        assert wiz.stack.count() == 7 and not wiz.stack.widget(0).isHidden()
        wiz.go(wiz.look_index)                         # another step stays where it is
        second = wiz.stack.widget(0)
        _plugged(state, input=["Desk Mic"])
        assert process_events(qapp, lambda: wiz.stack.widget(0) is not second, 5)
        assert wiz.stack.currentIndex() == wiz.look_index and wiz.stack.widget(0).isHidden()
    finally:
        wiz.done(0)
        wiz.deleteLater()
        _close(qapp, w)


def test_the_wheel_pressed_in_a_text_box_pastes_instead_of_scrolling(qapp):
    """Upstream's middle-click scrolling (2.17.0) took the press from every text box on a
    page that scrolls: Linux's middle-click paste did nothing there."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QPushButton, QScrollArea, QWidget
    from soundboard.ui.kit import autoscroll
    area = QScrollArea()
    body = QWidget()
    body.setFixedSize(300, 2000)
    line, button, text = QLineEdit(body), QPushButton("x", body), QPlainTextEdit(body)
    text.setPlainText("a\n" * 200)
    for i, w in enumerate((line, button, text)):
        w.setGeometry(10, 10 + 100 * i, 200, 80)
    area.setWidget(body)
    area.resize(400, 400)
    area.show()
    qapp.processEvents()

    def scrolls(w):
        return autoscroll._area_at(area, w.mapTo(area, QPoint(50, 40)))
    try:
        assert scrolls(line) is None and scrolls(text) is None
        assert scrolls(button) is area
        line.setReadOnly(True)      # nothing can be pasted there: it scrolls, as a label does
        text.setReadOnly(True)
        assert scrolls(line) is area and scrolls(text) is text
    finally:
        area.close()
        area.deleteLater()


def test_whats_new_leaves_out_what_is_only_for_windows():
    from soundboard.features.setup.guides import whatsnew
    for version, left in (("2.17.0", 3), ("2.18.0", 4)):
        note = next(n for n in whatsnew.recent() if n.version == version)
        said = " ".join([note.headline, *(w for i in note.items for w in i[1:])])
        assert len(note.items) == left
        assert not any(w in said for w in ("Windows", "Voicemeeter", "mic set-up", "my mic",
                                           "mic effect"))


def test_a_number_typed_on_wayland_ends_when_no_more_digits_come(monkeypatch):
    """The X server takes Alt for up while a Wayland window has the keyboard: #56 played
    #5, then #6. With X11's own keys the held key still ends it."""
    from types import SimpleNamespace

    from soundboard.control.hotkeys import winkeys
    from soundboard.linux import ui
    from soundboard.ui.window import numberkeys
    portal, played, now = [True], [], [100.0]
    monkeypatch.setattr("time.monotonic", lambda: now[0])
    monkeypatch.setattr(winkeys, "held_mods", lambda: 0)
    mw = SimpleNamespace(hotkeys=SimpleNamespace(by_portal=lambda: portal[0]),
                         cfg=SimpleNamespace(number_keys="alt"),
                         hkctl=SimpleNamespace(hotkeys_on=True))
    keys = SimpleNamespace(mw=mw, _typed="", play=played.append,
                           _watch=SimpleNamespace(isActive=lambda: True, stop=lambda: None))
    digit, look = numberkeys.NumberKeys.digit, numberkeys.NumberKeys._look
    for d in "56":
        digit(keys, numberkeys.DIGIT + d)
        now[0] += ui.NUMBER_WAIT_S / 2
        look(keys)
        assert played == []
    now[0] += ui.NUMBER_WAIT_S
    look(keys)
    assert played == ["56"] and keys._typed == ""
    portal[0] = False
    digit(keys, numberkeys.DIGIT + "7")
    look(keys)
    assert played == ["56", "7"]
