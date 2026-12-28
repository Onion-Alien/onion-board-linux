"""soundboard/linux/portal.py: Wayland hotkeys through the GlobalShortcuts portal.
A private dbus-daemon carries the real D-Bus traffic; a stand-in portal answers
like the desktop would (it binds what it's asked, minus what the "user" refused)
and presses keys by sending Activated / Deactivated."""
import os
import shutil
import subprocess
import sys
import threading
import time

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("dbus-daemon"),
    reason="needs Linux and dbus-daemon")

from soundboard.linux import portal  # noqa: E402

IFACE = portal.IFACE


@pytest.fixture
def bus(monkeypatch, tmp_path):
    """A session bus of our own: DBUS_SESSION_BUS_ADDRESS points at it."""
    p = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1",
                          "--nopidfile"], stdout=subprocess.PIPE, text=True)
    address = p.stdout.readline().strip()
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", address)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test")
    monkeypatch.delenv("DISPLAY", raising=False)
    yield address
    p.terminate()
    p.wait(5)


class FakePortal:
    """org.freedesktop.portal.Desktop's GlobalShortcuts, as KDE / GNOME answer it."""

    def __init__(self, refuse=(), version=1, gnome=False, answer=0):
        """gnome: the bind fails for an app id GLib calls invalid, as GNOME 50's
        shortcuts provider does; answer: the dialog's response code (1 = the user
        said no)."""
        from jeepney import DBusAddress, message_bus
        from jeepney.io.blocking import open_dbus_connection
        self.refuse, self.version = set(refuse), version
        self.gnome, self.answer = gnome, answer
        self.silent: set[str] = set()       # methods whose calls get no reply at all
        self.error = ""                     # what CreateSession is refused with
        self.no_handle = False              # CreateSession's answer names no session
        self.hold = False                   # the dialog is open: `answer_now` answers it
        self.held: list = []
        # only a set with new shortcuts asks the user, so gets `answer`; what they said
        # yes to replaces what they had (GNOME, Plasma)
        self.known: set[str] = set()
        self.asked: list[set] = []          # the new ones of each dialog
        self.needs_app = False              # as xdg-desktop-portal 1.21: an app id first
        self.senders: set[str] = set()
        self.triggers: dict[str, str] = {}  # id -> the key the desktop names for it
        self.conn = open_dbus_connection(bus="SESSION")
        self.conn.send_and_get_reply(message_bus.RequestName(portal.BUS_NAME))
        self.bound: list = []          # what each BindShortcuts asked for
        self.sessions: list[str] = []
        self.closed: list[str] = []
        self.registered: list[str] = []
        self.refused: list[str] = []
        self._emitter = DBusAddress(portal.PATH, interface=IFACE)
        self._stop = False
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def close(self):
        self._stop = True
        self._thread.join(5)
        self.conn.close()

    def press(self, session, sid, down=True, at=0):
        """at: the desktop's time stamp in ms (GNOME gives them)."""
        from jeepney import new_signal
        self.conn.send(new_signal(self._emitter, "Activated" if down else "Deactivated",
                                  "osta{sv}", (session, sid, at, {})))

    def answer_now(self):
        self._respond(*self.held.pop())

    def _respond(self, sender, token, results, code=0):
        from jeepney import DBusAddress, HeaderFields, new_signal
        path = f"{portal.PATH}/request/{sender.lstrip(':').replace('.', '_')}/{token}"
        msg = new_signal(DBusAddress(path, interface="org.freedesktop.portal.Request"),
                         "Response", "ua{sv}", (code, results))
        msg.header.fields[HeaderFields.destination] = sender   # for its caller only
        self.conn.send(msg)
        return path

    def _serve(self):
        from jeepney import HeaderFields as F
        from jeepney import MessageType, new_error, new_method_return
        while not self._stop:
            try:
                msg = self.conn.receive(timeout=0.1)
            except TimeoutError:
                continue
            except OSError:
                return
            if msg.header.message_type != MessageType.method_call:
                continue
            member, iface = msg.header.fields.get(F.member), msg.header.fields.get(F.interface)
            sender = msg.header.fields.get(F.sender)
            if member in self.silent:
                continue
            if member == "Get" and msg.body[1] == "version" and self.version:
                self.conn.send(new_method_return(msg, "v", (("u", self.version),)))
            elif member == "Register":
                # as xdg-desktop-portal: only an id with a .desktop file it can find
                app = msg.body[0]
                apps = os.path.join(os.environ["XDG_DATA_HOME"], "applications")
                if os.path.isfile(os.path.join(apps, app + ".desktop")):
                    self.registered.append(app)
                    self.senders.add(sender)
                    self.conn.send(new_method_return(msg))
                else:
                    self.refused.append(app)
                    self.conn.send(new_error(msg, "org.freedesktop.portal.Error.Failed", "s",
                                             (f"App info not found for '{app}'",)))
            elif member == "CreateSession" and (
                    self.error or self.needs_app and sender not in self.senders):
                self.conn.send(new_error(msg, "org.freedesktop.portal.Error.NotAllowed", "s",
                                         (self.error or "An app id is required",)))
            elif member == "CreateSession":
                opts = msg.body[0]
                session = f"{portal.PATH}/session/x/{opts['session_handle_token'][1]}"
                self.sessions.append(session)
                path = f"{portal.PATH}/request/x/{opts['handle_token'][1]}"
                self.conn.send(new_method_return(msg, "o", (path,)))
                self._respond(sender, opts["handle_token"][1],
                              {} if self.no_handle else {"session_handle": ("s", session)})
            elif member == "BindShortcuts":
                session, shortcuts, _parent, opts = msg.body
                self.bound.append(shortcuts)
                kept = [(sid, {"description": o["description"],
                               "trigger_description": (
                                   "s", self.triggers.get(sid, "whatever the user set"))})
                        for sid, o in shortcuts if sid not in self.refuse]
                code, ids = self.answer, {sid for sid, _o in shortcuts}
                if self.known and ids <= self.known:
                    code = 0                 # nothing new: no dialog
                else:
                    self.asked.append(ids - self.known)
                if code == 0 and not self.hold:
                    self.known = ids
                if self.gnome and not all(valid_app_id(a) for a in self.registered[-1:]):
                    code = 2   # "Discarded shortcut bind request ... invalid app_id"
                self.conn.send(new_method_return(msg, "o", (f"{portal.PATH}/request/x/b",)))
                answer = (sender, opts["handle_token"][1],
                          {"shortcuts": ("a(sa{sv})", kept)}, code)
                if self.hold:
                    self.held.append(answer)
                else:
                    self._respond(*answer)
            elif (member == "Close" and iface == "org.freedesktop.portal.Session"
                  and msg.header.fields.get(F.path) in self.sessions):
                self.closed.append(msg.header.fields.get(F.path))
                self.conn.send(new_method_return(msg))
            else:
                self.conn.send(new_error(msg, "org.freedesktop.DBus.Error.UnknownMethod"))


def valid_app_id(app: str) -> bool:
    """GLib's g_application_id_is_valid: 2+ dot-separated elements of [A-Za-z0-9_-],
    none empty or starting with a digit, at most 255 characters."""
    parts = app.split(".")
    return (len(app) <= 255 and len(parts) >= 2 and all(
        p and not p[0].isdigit() and all(c.isascii() and (c.isalnum() or c in "_-")
                                         for c in p) for p in parts))


def _until(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        time.sleep(0.02)
    return cond()


def test_trigger_is_the_shortcut_specs_spelling():
    assert portal.trigger("ctrl+shift+f1") == "CTRL+SHIFT+F1"
    assert portal.trigger("alt+a") == "ALT+a"
    assert portal.trigger("windows+num 5") == "LOGO+KP_5"
    assert portal.trigger("ctrl+[") == "CTRL+bracketleft"
    assert portal.trigger("nonsense+key") == ""
    assert portal.shortcut_id("Ctrl+Shift+F1") == "combo-ctrl_shift_f1"


def test_hotkeys_are_bound_pressed_held_and_let_go(bus):
    fake = FakePortal(refuse={"combo-ctrl_f2"})
    fired, released, failed = [], [], []
    s = portal.Shortcuts(fired.append, released.append, failed.append)
    try:
        assert s.wait_ready(5) and s.alive
        assert portal.available()
        s.register({"ctrl+f1": "play:boom", "ctrl+f2": "stop"})
        assert _until(lambda: failed)
        assert failed == [["ctrl+f2"]]                       # the user didn't allow it
        (asked,) = fake.bound
        prefs = {sid: o.get("preferred_trigger", ("s", ""))[1] for sid, o in asked}
        assert prefs == {"combo-ctrl_f1": "CTRL+F1", "combo-ctrl_f2": "CTRL+F2"}
        assert fake.registered == [portal.APP_ID]
        session = fake.sessions[-1]
        fake.press(session, "combo-ctrl_f1")
        fake.press(session, "combo-ctrl_f1")                 # key repeat: one press
        assert _until(lambda: fired) and fired == ["play:boom"]
        fake.press(session, "combo-ctrl_f1", down=False)
        assert _until(lambda: released) and released == ["play:boom"]
        fake.press("/some/other/session", "combo-ctrl_f1")   # not ours
        fake.press(session, "combo-ctrl_f2")                 # not bound
        time.sleep(0.3)
        assert fired == ["play:boom"]
        # a new set: the old session closes, the new one is bound
        s.register({"alt+a": "play:x"})
        assert _until(lambda: len(failed) == 2) and failed[-1] == []
        assert fake.closed == [session] and len(fake.sessions) == 2
    finally:
        s.stop(5)
        fake.close()


def test_nothing_is_bound_while_binding_is_held(bus):
    """At start-up linux/ui.py holds binding until the app's windows are up, so the
    desktop's dialog opens on top of them (GNOME's opened under them, unseen)."""
    fake = FakePortal()
    failed = []
    portal.may_bind.clear()
    s = portal.Shortcuts(lambda a: None, lambda a: None, failed.append)
    try:
        assert s.wait_ready(5) and s.alive
        s.register({"f9": "play:boom"})
        time.sleep(0.6)
        assert fake.bound == [] and failed == []
        s.register({"f9": "play:boom", "ctrl+f1": "stop"})   # the newest set wins
        portal.may_bind.set()
        assert _until(lambda: failed) and failed == [[]]
        (asked,) = fake.bound
        assert {sid for sid, _o in asked} == {"combo-f9", "combo-ctrl_f1"}
    finally:
        portal.may_bind.set()
        s.stop(5)
        fake.close()


def test_the_app_writes_the_desktop_file_the_portal_needs_and_names_its_shortcuts(
        bus, monkeypatch):
    # Plasma 6.6's portal refused "onionboard" ("App info not found"): an AppImage
    # installs no .desktop file, and then CreateSession said "An app id is required"
    fake = FakePortal(gnome=True)
    monkeypatch.setattr(portal, "describe", {"play:boom": "Play Boom"}.get)
    old = portal.desktop_entry().with_name("onionboard.desktop")   # an earlier version's
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text("[Desktop Entry]\n", encoding="utf-8")
    s = portal.Shortcuts(lambda a: None, lambda a: None, lambda f: None)
    try:
        assert s.wait_ready(5) and s.alive
        assert fake.registered == [portal.APP_ID] and fake.refused == []
        text = portal.desktop_entry().read_text(encoding="utf-8")
        assert "NoDisplay=true" in text and "Exec=" in text   # no new menu entry
        assert not old.exists()
        s.register({"ctrl+f1": "play:boom", "ctrl+f2": "stop"})
        assert _until(lambda: fake.bound)
        words = sorted(o["description"][1] for _sid, o in fake.bound[0])
        assert words == ["Onion Board: Play Boom", "Onion Board: stop"]
    finally:
        s.stop(5)
        fake.close()


def test_a_refused_app_id_is_tried_again_then_logged(bus, monkeypatch, caplog):
    fake = FakePortal()
    monkeypatch.setattr(portal, "write_desktop_entry", lambda: False)   # couldn't write it
    monkeypatch.setattr(portal, "REGISTER_WAIT_S", 0.01)
    s = portal.Shortcuts(lambda a: None, lambda a: None, lambda f: None)
    try:
        assert s.wait_ready(5)
        assert fake.refused == [portal.APP_ID] * portal.REGISTER_TRIES
        assert f"didn't take the app id {portal.APP_ID!r}: App info not found" in caplog.text
    finally:
        s.stop(5)
        fake.close()


def _described(sounds=(), views=()):
    """describe_action for a window with these sounds and overlay views."""
    from types import SimpleNamespace

    from soundboard.linux.ui import describe_action
    win = SimpleNamespace(cfg=SimpleNamespace(sounds=list(sounds)), voice=None,
                          overlay=SimpleNamespace(s=SimpleNamespace(views=list(views))))
    return lambda action: describe_action(win, action)


def test_hotkey_actions_are_described_in_words():
    from types import SimpleNamespace

    from soundboard.features.sounds.overlays.overlay import Overlay
    from soundboard.speech.ai import aivoicelist
    from soundboard.ui.window.hotkeycontrol import PICK_AI, PICK_VOICE, RANDOM
    said = _described([SimpleNamespace(id="ab12", name="Airhorn")],
                      [SimpleNamespace(id="v1", name="Small")])
    assert said("__stop__") == "Stop everything"
    assert said("__overlay__") == "Open the in-game overlay"
    assert said("ab12") == "Airhorn"
    assert said(RANDOM + "Memes") == "Random from Memes"
    assert said("__digit__:5") == "Play by number: 5"
    assert said(PICK_VOICE + "My robot") == "Voice: My robot"
    one = aivoicelist.BUILT_IN[0]
    assert said(PICK_AI + one["id"]) == f"AI voice: {one['name']}"
    assert said(PICK_AI + "my-gone") == "AI voice: AI voice"
    assert said(Overlay.VIEW + "v1") == "Overlay: Small"
    assert said("zz") == "zz"


def test_the_overlays_keys_are_described_in_words(overlay):
    """A desktop that is asked about them showed "__ov:slot:0" (GNOME 50)."""
    from soundboard import i18n
    _board, ov, _fake = overlay("xcb")
    ov.host.cfg.categories = ["Memes"]
    ov.s.presets = [{"id": "p", "name": "P", "cols": 3, "rows": 3, "slots": []}]
    ov.is_open = True
    said = _described()
    keys = {combo: said(action) for combo, action in ov.layer().items() if "pad:" not in combo}
    ov.is_open = False
    assert keys["1"] == "Overlay: 1" and keys["9"] == "Overlay: 9"
    assert keys["esc"] == "Overlay: Close"
    assert keys[ov.keyset["stop"]] == "Overlay: Stop everything"
    assert keys[ov.keyset["preset"]] == "Overlay: Next preset"
    assert {"l", "m"} <= keys.keys() and len(set(keys.values())) == len(keys)
    assert not [w for w in keys.values() if "__" in w or w.split(": ")[1].islower()]
    was = i18n.current()
    try:
        i18n.set_language("de")
        assert said("__ov:slot:0") == "Overlay: 1"
        assert said("__ov:prev") == "Overlay: Vorherige Seite"
    finally:
        i18n.set_language(was)


def test_a_desktop_without_the_portal_reports_every_hotkey_failed(bus):
    fake = FakePortal(version=0)   # the service is there, GlobalShortcuts isn't
    try:
        assert not portal.available()
        s = portal.Shortcuts(lambda a: None, lambda a: None, lambda c: None)
        assert s.wait_ready(5) and not s.alive
        s.stop(2)
    finally:
        fake.close()


def test_linux_hotkeys_use_the_portal_on_wayland_without_x(bus, qapp):
    from soundboard.linux import keys
    fake = FakePortal()
    failed = []
    hk = keys.Hotkeys()
    try:
        hk.failed_changed.connect(failed.append)
        assert hk.alive and hk._portal is not None
        hk.register({"ctrl+f1": "play:boom"})
        from tests.conftest import process_events
        assert process_events(qapp, lambda: failed == [{"ctrl+f1": ""}], timeout=5)
        fired = []
        hk.fired.connect(fired.append)
        fake.press(fake.sessions[-1], "combo-ctrl_f1")
        assert process_events(qapp, lambda: fired == ["play:boom"], timeout=5)
    finally:
        hk.stop(5)
        fake.close()
    assert os.environ.get("DISPLAY") is None


def test_the_app_id_is_one_gnome_takes(bus):
    # GNOME 50 threw the bind of "onionboard" away ("invalid app_id"), Plasma took it
    assert valid_app_id(portal.APP_ID)
    assert not valid_app_id("onionboard")
    fake = FakePortal(gnome=True)
    failed = []
    s = portal.Shortcuts(lambda a: None, lambda a: None, failed.append)
    try:
        assert s.wait_ready(5) and s.alive
        s.register({"ctrl+f1": "play:boom"})
        assert _until(lambda: failed) and failed == [[]] and s.why == ""
    finally:
        s.stop(5)
        fake.close()


def test_a_no_in_the_desktops_dialog_is_told_apart(bus):
    fake = FakePortal(answer=1)
    failed = []
    s = portal.Shortcuts(lambda a: None, lambda a: None, failed.append)
    try:
        assert s.wait_ready(5)
        s.register({"ctrl+f1": "play:boom"})
        assert _until(lambda: failed) and failed == [["ctrl+f1"]]
        assert s.why == "declined"
    finally:
        s.stop(5)
        fake.close()


def test_wayland_uses_the_portal_even_with_xwayland_there(bus, qapp, monkeypatch):
    # a normal GNOME / Plasma login has DISPLAY set too; X11 grabs there only see
    # keys while an X11 window is in front (GNOME 50: none at all reached them)
    from soundboard.linux import keys, x11
    monkeypatch.setenv("DISPLAY", ":99")
    monkeypatch.setattr(x11, "available", lambda: True)
    fake = FakePortal()
    hk = keys.Hotkeys()
    try:
        assert hk._portal is not None and hk._thread is None and hk.alive
        assert hk.why == ""
    finally:
        hk.stop(5)
        fake.close()


def test_the_window_says_why_hotkeys_dont_work(qapp):
    import html
    from types import SimpleNamespace

    import soundboard.ui.window.mainwindow  # noqa: F401 - applies the Linux patches
    from soundboard.linux import ui
    from soundboard.ui.window.hotkeycontrol import HotkeyControl

    def control(why):
        said = []
        win = SimpleNamespace(hotkeys=SimpleNamespace(why=why),
                              say=lambda text, kind="", *a, **k: said.append(text))
        return SimpleNamespace(mw=win, _failed_said={}), said
    for why in ("no-portal", "declined", "failed", "error", "no-session", "no-answer"):
        ctl, said = control(why)
        HotkeyControl.on_hotkeys_failed(ctl, {"f9": "failed"})
        assert html.escape(ui.HOTKEY_WORDS[why]) in said[-1]
        assert "Another program" not in said[-1]
    # only once a session, and before any key fails: X11 grabs on Wayland with no portal
    ctl, said = control("x11-only")
    HotkeyControl.on_hotkeys_failed(ctl, {})
    assert "X11 app is in front" in said[-1]
    HotkeyControl.on_hotkeys_failed(ctl, {})
    assert len(said) == 1
    # nothing to say: upstream's words for a key another program holds
    ctl, said = control("")
    HotkeyControl.on_hotkeys_failed(ctl, {"f9": "taken"})
    assert "Another program is already using" in said[-1]


def test_a_hotkey_that_fails_is_said_once_until_it_works_again(qapp):
    from types import SimpleNamespace

    import soundboard.ui.window.mainwindow  # noqa: F401 - applies the Linux patches
    from soundboard.ui.window.hotkeycontrol import HotkeyControl
    said = []
    win = SimpleNamespace(hotkeys=SimpleNamespace(why=""),
                          say=lambda text, kind="", *a, **k: said.append(text))
    ctl = SimpleNamespace(mw=win, _failed_said={})

    def results(**keys):
        said.clear()
        HotkeyControl.on_hotkeys_failed(ctl, keys)
        return len(said)
    assert results(f9="taken", f8="") == 1
    assert results(f9="taken", f8="") == 0        # registered again: not said again
    assert results(f9="taken", f8="taken") == 1 and "F8" in said[0] and "F9" not in said[0]
    assert results(f9="", f8="taken") == 0        # let go by the other program...
    assert results(f9="taken", f8="taken") == 1   # ...and taken again
    # upstream's own reasons get upstream's words, in the same go as a taken key
    assert results(foo="unreadable", f7="taken") == 2
    # nothing works on this desktop: said once too
    win.hotkeys.why = "no-portal"
    assert results(f6="failed") == 1
    assert results(f6="failed") == 0


BASE = {"ctrl+alt+s": "__stop__", "`": "__overlay__"}


@pytest.fixture
def hotkeys(bus, monkeypatch):
    """`start()`: a portal.Shortcuts, and what it told: .fired, .released, .failed."""
    monkeypatch.setattr(portal, "RETRY_S", (0.05, 0.1, 0.2))
    monkeypatch.setattr(portal, "GONE_S", 0.3)
    monkeypatch.setattr(portal, "QUICK_S", 0.0)   # the stand-in's user answers at once
    made = []

    def start():
        fired, released, failed = [], [], []
        s = portal.Shortcuts(fired.append, released.append, failed.append)
        s.fired, s.released, s.failed = fired, released, failed
        made.append(s)
        assert s.wait_ready(5)
        return s
    yield start
    for s in made:
        s.stop(5)


GNOME_REPEAT = """\
org.gnome.desktop.peripherals.keyboard delay uint32 500
org.gnome.desktop.peripherals.keyboard numlock-state false
org.gnome.desktop.peripherals.keyboard remember-numlock-state true
org.gnome.desktop.peripherals.keyboard repeat true
org.gnome.desktop.peripherals.keyboard repeat-interval uint32 30
"""


@pytest.fixture
def gnome(hotkeys, monkeypatch, tmp_path):
    """`gnome(*stamps)`: GNOME says these Activated of one hotkey, a stamp each (ms after the
    first; "up" = Deactivated); what the app was told, as "down" / "up". `gnome.settings`:
    the user's key repeat settings, as a stand-in gsettings prints them."""
    settings, tool = tmp_path / "settings", tmp_path / "bin" / "gsettings"
    settings.write_text(GNOME_REPEAT)
    tool.parent.mkdir()
    tool.write_text(f"#!/bin/sh\ncat '{settings}'\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tool.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    monkeypatch.setattr(portal, "FRESH_S", 0.0, raising=False)
    fake, s, began = FakePortal(), hotkeys(), [320768]
    told = []
    s.on_fired = lambda a: told.append((a, "down"))
    s.on_released = lambda a: told.append((a, "up"))
    s.register({"ctrl+alt+x": "play:x", "f8": "end"})
    assert _until(lambda: s.failed)

    def say(*stamps):
        told.clear()
        at = 0
        for x in stamps:
            up = x == "up"
            at = at if up else x
            fake.press(fake.sessions[-1], "combo-ctrl_alt_x", not up, began[0] + at)
        began[0] += at + 10000
        fake.press(fake.sessions[-1], "combo-f8")   # (its press comes after all of them)
        fake.press(fake.sessions[-1], "combo-f8", False)
        assert _until(lambda: ("end", "up") in told)
        return [what for a, what in told if a != "end"]
    say.settings, say.told = settings, told
    yield say
    fake.close()


GNOME_HOLD = (0, 502, 532, 562, 592, 623)     # GNOME 50's own stamps


def test_gnomes_key_repeat_is_one_press(gnome):
    assert gnome(*GNOME_HOLD, "up") == ["down", "up"]
    assert gnome(0, 577, 630, 660, "up") == ["down", "up"]          # a busy PC's
    assert gnome(0, 577, "up") == ["down", "up", "down", "up"]      # (let go then: a press)
    # another key pressed meanwhile ends the repeat, not the hold
    assert gnome(0, 502, 532, "up") == ["down", "up"]


@pytest.mark.parametrize("first", [(0,), GNOME_HOLD], ids=["tap", "held"])
@pytest.mark.parametrize("gap", [120, 246, 425, 1124, 60000])
def test_a_press_after_ctrl_came_up_first_counts(gnome, first, gap):
    """GNOME says nothing when Ctrl, Alt or Shift comes up before the key: the key counted as
    held for good, and every press after it was lost until one was let go the other way."""
    again = first[-1] + (gap if len(first) == 1 or gap > 130 else 135)
    assert gnome(*first, again, again + 200) == ["down", "up", "down", "up", "down"]
    assert gnome(0, "up") == ["up", "down", "up"]    # (still held from before: a new press)


def test_a_press_when_the_first_repeat_was_due_counts(gnome):
    """A held key goes on repeating, a press doesn't (it comes a moment late)."""
    assert gnome(0, 560) == ["down"]                 # not known yet
    assert _until(lambda: len(gnome.told) == 5, 2)   # (the other key's two are in there)
    assert [what for a, what in gnome.told if a != "end"] == ["down", "up", "down"]


def test_the_users_own_repeat_speed_counts(gnome):
    s = gnome.settings
    slow = GNOME_REPEAT.replace("uint32 500", "uint32 900")
    s.write_text(slow.replace("uint32 30", "uint32 200"))
    assert gnome(0, 903, 1103, 1304, "up") == ["down", "up"]
    assert gnome(0, 950, 1150, 1351, "up") == ["down", "up"]
    assert gnome(0, 502, "up") == ["down", "up", "down", "up"]
    s.write_text(GNOME_REPEAT.replace("uint32 500", "uint32 250").replace("uint32 30", "uint32 15"))
    # (changed just now, and a held key still doesn't go off at each repeat)
    assert gnome(0, 252, 267, 282, 297, "up") == ["down", "up"]
    s.write_text(GNOME_REPEAT.replace("repeat true", "repeat false"))
    assert gnome(0, 400, 802, "up") == ["down", "up"] * 3


def test_without_the_repeat_settings_only_the_desktop_ends_a_press(gnome, monkeypatch):
    gnome.settings.unlink()
    assert gnome(0, 246, 1000, "up") == ["down", "up"]
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    assert portal.key_repeat() is None


def _whys(caplog):
    """The reasons a usage count would carry, of the warnings the portal logged."""
    from soundboard.core.reports.usagelog import _read
    return [_read(r)[0].get("why") for r in caplog.records
            if r.name == portal.log.name and r.levelname == "WARNING"]


@pytest.mark.parametrize("code, why", [(1, "declined"), (2, "failed")])
def test_a_no_to_new_keys_keeps_the_ones_that_worked(hotkeys, caplog, code, why):
    """Each time the overlay opens its keys are new to the desktop, which asks. GNOME 50:
    Cancel there answers 2 and took Stop everything and every sound's key with it, and
    the next open asked again."""
    fake = FakePortal()
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        fake.answer = code
        s.register({**BASE, "1": "slot1", "2": "slot2"})     # the overlay opens: no
        assert _until(lambda: len(s.failed) == 2)
        assert s.failed[-1] == ["1", "2"] and s.why == why and _whys(caplog) == [why]
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
        assert _until(lambda: len(fake.closed) == 2)         # none left open behind
        s.register(BASE)                                     # it closes
        assert _until(lambda: len(s.failed) == 3) and s.failed[-1] == [] and s.why == ""
        s.register({**BASE, "1": "slot1", "2": "slot2"})     # and opens: not asked again
        assert _until(lambda: len(s.failed) == 4) and s.failed[-1] == ["1", "2"]
        assert len(fake.asked) == 2
        s.register({})                                       # a hotkey is being set
        fake.answer = 0
        s.register({**BASE, "1": "slot1"})
        assert _until(lambda: len(s.failed) == 5) and s.failed[-1] == []
        assert fake.asked[-1] == {"combo-1"}
    finally:
        fake.close()


def test_hotkeys_come_back_after_the_portal_restarts(hotkeys, caplog):
    """A new xdg-desktop-portal doesn't know the session, or which app the connection is
    ("An app id is required"): no key worked, nor any set after it, until a restart."""
    fake = FakePortal()
    fake.needs_app = True
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
        known = fake.known
        fake.close()
        fake = FakePortal()
        fake.needs_app, fake.known = True, known
        assert _until(lambda: s.released == ["__stop__"])    # held across it: let go
        assert _until(lambda: len(s.failed) == 2) and s.failed[-1] == []
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"] * 2)
        assert _whys(caplog) == [] and s.why == ""
    finally:
        fake.close()


def test_hotkeys_come_back_after_the_desktops_half_restarts(hotkeys, caplog):
    """GNOME 50: xdg-desktop-portal-gnome gone, xdg-desktop-portal still there: no key
    worked any more, and no signal said so."""
    from jeepney import message_bus
    from jeepney.io.blocking import open_dbus_connection
    fake = FakePortal()
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        half = open_dbus_connection(bus="SESSION")
        half.send_and_get_reply(message_bus.RequestName(portal.HALVES[0]))
        time.sleep(0.6)
        assert len(fake.sessions) == 1                       # it only started: nothing lost
        half.close()
        assert _until(lambda: len(s.failed) == 2) and s.failed[-1] == []
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
        assert len(fake.sessions) == 2 and _whys(caplog) == []
    finally:
        fake.close()


def test_after_a_restart_the_desktops_half_is_told_to_close_the_old_session(hotkeys):
    """GNOME 50: its half outlives xdg-desktop-portal with the old session, and gave every
    key press to that one: the new session was bound and heard nothing."""
    from jeepney import HeaderFields, message_bus, new_method_return
    from jeepney.io.blocking import open_dbus_connection
    fake = FakePortal()
    half = open_dbus_connection(bus="SESSION")
    try:
        half.send_and_get_reply(message_bus.RequestName(portal.HALVES[0]))
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        old, known = fake.sessions[-1], fake.known
        fake.close()
        fake = FakePortal()
        fake.known = known
        while True:                                          # (TimeoutError: never told)
            msg = half.receive(timeout=5)
            if msg.header.fields.get(HeaderFields.member) == "Close":
                break
        half.send(new_method_return(msg))
        assert msg.header.fields[HeaderFields.path] == old
        assert (msg.header.fields[HeaderFields.interface]
                == "org.freedesktop.impl.portal.Session")
        assert _until(lambda: len(s.failed) == 2) and s.failed[-1] == []
    finally:
        half.close()
        fake.close()


def test_a_session_the_desktop_closes_is_opened_again(hotkeys):
    from jeepney import DBusAddress, new_signal
    fake = FakePortal()
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        fake.conn.send(new_signal(DBusAddress(
            fake.sessions[-1], interface="org.freedesktop.portal.Session"),
            "Closed", "a{sv}", ({},)))
        assert _until(lambda: len(fake.sessions) == 2 and len(s.failed) == 2)
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
    finally:
        fake.close()


@pytest.mark.parametrize("broken, why", [
    (dict(error="An app id is required"), "error"), (dict(no_handle=True), "no-session"),
    (dict(silent={"CreateSession"}), "no-answer"), (dict(silent={"BindShortcuts"}), "no-answer")])
def test_a_portal_with_a_problem_is_said_once_and_tried_again(hotkeys, monkeypatch, caplog,
                                                              broken, why):
    """Nobody said no: the hotkeys come by themselves once the portal works. A call with
    no reply at all ended the hotkey thread, and nothing was said."""
    monkeypatch.setattr(portal, "TIMEOUT_S", 0.3)
    fake = FakePortal()
    works = {k: getattr(fake, k) for k in broken}
    for k, v in broken.items():
        setattr(fake, k, v)
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed) and s.failed == [sorted(BASE)] and s.why == why
        time.sleep(0.8)                                      # several tries
        assert s.failed == [sorted(BASE)] and _whys(caplog) == [why] and s.alive
        for k, v in works.items():
            setattr(fake, k, v)
        assert _until(lambda: len(s.failed) == 2) and s.failed[-1] == [] and s.why == ""
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
    finally:
        fake.close()


def test_an_instant_no_from_the_desktop_itself_is_tried_again(hotkeys, monkeypatch):
    # code 2 with no dialog anyone could have read: the desktop's half isn't up yet
    monkeypatch.setattr(portal, "QUICK_S", 5.0)
    fake = FakePortal(answer=2)
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed) and s.failed == [sorted(BASE)] and s.why == "failed"
        fake.answer = 0
        assert _until(lambda: s.failed[-1] == []) and s.why == ""
    finally:
        fake.close()


def test_an_answer_after_the_time_limit_still_counts(hotkeys, monkeypatch, caplog):
    monkeypatch.setattr(portal, "ANSWER_S", 0.3)
    fake = FakePortal()
    fake.hold = True
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed) and s.failed == [sorted(BASE)]
        assert s.why == "no-answer" and _whys(caplog) == ["no-answer"]
        fake.answer_now()                                    # the user comes back: yes
        assert _until(lambda: len(s.failed) == 2) and s.failed[-1] == [] and s.why == ""
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
        # a newer set doesn't wait for a dialog nobody answers
        s.register({"f9": "a"})
        assert _until(lambda: len(s.failed) == 3) and s.why == "no-answer"
        fake.hold = False
        s.register({"f8": "b"})
        assert _until(lambda: s.failed[-1] == []) and s.why == ""
        assert [sid for sid, _o in fake.bound[-1]] == ["combo-f8"]
    finally:
        fake.close()


def test_a_portal_still_starting_gets_the_hotkeys_once_it_answers(hotkeys, monkeypatch):
    # at login: the first call took longer than the time limit, and hotkeys stayed off
    monkeypatch.setattr(portal, "TIMEOUT_S", 0.3)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "ubuntu:GNOME")
    fake = FakePortal()
    fake.silent = {"Get"}
    try:
        assert portal.available()
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
        assert not portal.available()                        # X11 grabs may do there
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.why == "no-answer") and not s.ended
        fake.silent = set()
        assert _until(lambda: s.failed[-1:] == [[]]) and s.why == ""
    finally:
        fake.close()


@pytest.mark.parametrize("desktop, failed", [("KDE", ["`"]), ("Hyprland", [])])
def test_a_shortcut_with_no_key_is_said_and_works_once_it_has_one(hotkeys, monkeypatch,
                                                                  desktop, failed):
    # Plasma binds a key the user said no to without one, and says yes from then on;
    # Hyprland never names a key (they're in its own config)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    fake = FakePortal()
    fake.triggers = {"combo-_": ""}
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed) and s.failed == [failed]
        assert s.why == ("declined" if failed else "")
        fake.press(fake.sessions[-1], "combo-_")
        assert _until(lambda: s.fired == ["__overlay__"])
    finally:
        fake.close()


def test_every_combo_has_an_id_of_its_own():
    """ctrl+[ and ctrl+] were both "combo-ctrl__": one of the two never worked."""
    from soundboard.control.hotkeys import winkeys
    combos = [m + k for k in set(winkeys.NAME.values()) for m in ("", "ctrl+", "ctrl+alt+")]
    assert len({portal.shortcut_id(c) for c in combos}) == len(combos)
    # these stay as they were: the desktop asks again for an id it doesn't know
    assert portal.shortcut_id("`") == "combo-_"
    assert portal.shortcut_id("ctrl+alt+s") == "combo-ctrl_alt_s"
    assert portal.shortcut_id("page up") == "combo-page_up"


def test_a_key_that_fails_again_after_working_is_said_again(bus, qapp, monkeypatch):
    # the portal only ever told the window which keys failed, so "it works again"
    # never reached it and the second failure stayed silent
    from soundboard.linux import keys
    from tests.conftest import process_events
    fake = FakePortal(answer=1)
    hk = keys.Hotkeys()
    got = []
    hk.failed_changed.connect(got.append)
    try:
        hk.register({"f9": "a"})
        assert process_events(qapp, lambda: got == [{"f9": "failed"}], timeout=5)
        fake.answer = 0
        hk.pause()
        hk.register({"f9": "a"})
        assert process_events(qapp, lambda: got[-1] == {"f9": ""}, timeout=5)
        assert hk.failed == [] and hk.why == ""
    finally:
        hk.stop(5)
        fake.close()


def test_the_same_keys_doing_other_things_are_not_bound_again(hotkeys):
    """Every bind may ask the user something (Plasma before 6.5: its settings open)."""
    fake = FakePortal()
    try:
        s = hotkeys()
        s.register(BASE)
        assert _until(lambda: s.failed == [[]])
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__"])
        s.register({**BASE, "ctrl+alt+s": "other"})
        assert _until(lambda: s.failed == [[], []])
        assert len(fake.bound) == 1 and fake.closed == []
        # the key was down meanwhile: what it set off is let go
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s", down=False)
        assert _until(lambda: s.released == ["__stop__"])
        fake.press(fake.sessions[-1], "combo-ctrl_alt_s")
        assert _until(lambda: s.fired == ["__stop__", "other"])
    finally:
        fake.close()


class _Board:
    """A main window for the overlay with real hotkeys: "2" and Stop everything are hotkeys
    too, `did` is what the keys set off."""

    def __init__(self, hotkeys):
        from types import SimpleNamespace
        from soundboard.sounds.library import Config
        self.cfg, self.audio = Config(), {}
        self.engine = SimpleNamespace(sending=False)
        self.tabctl = SimpleNamespace(tab_on=lambda _k: False)
        self.hotkeys, self.hkctl = hotkeys, self
        self.did, self.ov = [], None
        hotkeys.fired.connect(self.on_hotkey)

    def register_hotkeys(self):   # (as HotkeyControl's)
        layer = self.ov.layer()
        self.hotkeys.grab = set(layer)
        self.hotkeys.register({**BASE, "2": "__random__", **layer})

    def on_hotkey(self, action):
        self.did.append(action)
        self.ov.handle(action)

    def __getattr__(self, name):
        return lambda *a, **k: None


@pytest.fixture
def overlay(bus, qapp, monkeypatch):
    """`make(platform)`: (the board, its closed overlay, the stand-in portal), the hotkeys
    bound and Qt saying it's on `platform`."""
    from PySide6.QtGui import QGuiApplication
    from soundboard.control.hotkeys import winkeys
    from soundboard.features.sounds.overlays.overlay import Overlay
    from soundboard.features.sounds.overlays.overlaywindow import OverlayWindow
    from soundboard.linux import keys, ui
    from soundboard.ui.window import mainwindow  # noqa: F401 - applies the Linux patches
    from tests.conftest import process_events
    monkeypatch.setattr(portal, "QUICK_S", 0.0)
    monkeypatch.setattr(ui, "KEYBOARD_MS", 300, raising=False)
    monkeypatch.setattr(winkeys, "event_vk", lambda e: e.nativeVirtualKey())
    monkeypatch.setattr(OverlayWindow, "paintEvent", lambda self, e: None)   # only its keys
    made = []

    def make(platform):
        fake = FakePortal()
        board = _Board(keys.Hotkeys())
        board.ov = ov = Overlay(board, None)
        made.extend([ov.shutdown, lambda: board.hotkeys.stop(5), fake.close])
        monkeypatch.setattr(QGuiApplication, "platformName", lambda: platform)
        board.register_hotkeys()
        assert process_events(qapp, lambda: fake.known == ids(BASE, "2"), timeout=5)
        return board, ov, fake
    yield make
    for end in made:
        end()


def ids(*combos):
    return {portal.shortcut_id(c) for some in combos
            for c in ([some] if isinstance(some, str) else some)}


def _key(window, vk, mods=None, down=True):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication
    QApplication.sendEvent(window, QKeyEvent(
        QEvent.Type.KeyPress if down else QEvent.Type.KeyRelease, 0,
        mods or Qt.KeyboardModifier.NoModifier, 0, vk, 0))


def test_the_overlay_reads_its_own_keys_and_the_desktop_asks_nothing(overlay, qapp, monkeypatch):
    """GNOME 50 asked about the overlay's keys each time it opened, Plasma 6.8 the first
    time; both give its window the keyboard, also above a full-screen game."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtWidgets import QApplication
    from tests.conftest import process_events
    board, ov, fake = overlay("wayland")
    monkeypatch.setattr(ov.window, "isActiveWindow", lambda: True)
    session = fake.sessions[-1]
    for _ in range(2):
        board.did.clear()
        ov.open()
        QApplication.sendEvent(ov.window, QEvent(QEvent.Type.ActivationChange))
        process_events(qapp, lambda: False, timeout=0.6)               # (past KEYBOARD_MS)
        assert len(fake.asked) == 1 and len(fake.bound) == 1
        _key(ov.window, ord("1"))
        _key(ov.window, ord("1"), down=False)
        _key(ov.window, ord("1"), Qt.KeyboardModifier.ControlModifier)   # not the overlay's
        _key(ov.window, ord("W"))
        assert board.did == ["__ov:slot:0"]
        # the user's own hotkeys work with it open; one that's the overlay's too is its
        fake.press(session, "combo-ctrl_alt_s")
        fake.press(session, "combo-2")
        assert process_events(qapp, lambda: len(board.did) == 3, timeout=5)
        assert board.did[1:] == ["__stop__", "__ov:slot:1"]
        for sid in ("combo-ctrl_alt_s", "combo-2"):
            fake.press(session, sid, down=False)
        _key(ov.window, 0x1B)
        assert not ov.is_open
        _key(ov.window, ord("1"))                         # closed: not its key any more
        assert board.did[3:] == ["__ov:close"]
        process_events(qapp, lambda: False, timeout=0.4)
        fake.press(session, "combo-2")
        assert process_events(qapp, lambda: board.did[4:] == ["__random__"], timeout=5)
        fake.press(session, "combo-2", down=False)
    assert fake.sessions == [session] and fake.closed == []


def test_an_overlay_opened_again_quickly_gets_its_own_time(overlay, qapp, monkeypatch):
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication
    from tests.conftest import process_events
    _board, ov, fake = overlay("wayland")
    active = []
    monkeypatch.setattr(ov.window, "isActiveWindow", lambda: bool(active))
    ov.open()
    process_events(qapp, lambda: False, timeout=0.2)
    ov.close()
    ov.window.hide()
    ov.open()
    process_events(qapp, lambda: False, timeout=0.2)   # (past the first opening's time)
    active.append(True)
    QApplication.sendEvent(ov.window, QEvent(QEvent.Type.ActivationChange))
    process_events(qapp, lambda: False, timeout=0.4)
    assert len(fake.asked) == 1 and len(fake.bound) == 1


def test_an_overlay_without_the_keyboard_gets_its_keys_from_the_portal(
        overlay, qapp, monkeypatch):
    """A desktop set to leave the focus where it is: better asked than dead keys."""
    from tests.conftest import process_events
    board, ov, fake = overlay("wayland")
    monkeypatch.setattr(ov.window, "isActiveWindow", lambda: False)
    ov.open()
    assert len(fake.bound) == 1
    assert process_events(qapp, lambda: ids("1", "esc", BASE) <= fake.known, timeout=5)
    fake.press(fake.sessions[-1], "combo-1")
    assert process_events(qapp, lambda: board.did == ["__ov:slot:0"], timeout=5)
    ov.close()
    assert process_events(qapp, lambda: fake.known == ids(BASE, "2"), timeout=5)


def test_the_overlay_on_xwayland_keeps_its_keys_in_the_portal(overlay, qapp):
    """Qt on X11 there: its "does not accept focus" holds, the window gets no key."""
    from tests.conftest import process_events
    _board, ov, fake = overlay("xcb")
    ov.open()
    assert process_events(qapp, lambda: ids("1", "esc", BASE) <= fake.known, timeout=5)


# ---------------------------------------------------------------- the overlay in hold mode
HOLD = "ctrl+alt+x"
CTRL_ALT = "ControlModifier", "AltModifier"


def _mods(*names):
    from PySide6.QtCore import Qt
    out = Qt.KeyboardModifier.NoModifier
    for n in names:
        out |= getattr(Qt.KeyboardModifier, n)
    return out


@pytest.fixture
def held(overlay, qapp, monkeypatch):
    """A hold-mode overlay on ctrl+alt+x: .press() is its key on the desktop, .focus(on, *mods)
    its window getting or losing the keyboard with those held, .wait(cond), .told: toasts."""
    from types import SimpleNamespace
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication
    from soundboard.control.hotkeys import winkeys
    from tests.conftest import process_events
    board, ov, fake = overlay("wayland")
    ov.s.mode, board.cfg.overlay_hotkey = "hold", HOLD
    monkeypatch.setitem(BASE, HOLD, ov.ACTION)
    monkeypatch.setattr(winkeys, "is_down", lambda _vk: False)   # XWayland isn't told of it
    told, active, mods = [], [], []
    board.toast = lambda text, *a, **k: told.append(text)
    monkeypatch.setattr(ov.window, "isActiveWindow", lambda: bool(active))
    monkeypatch.setattr(QGuiApplication, "queryKeyboardModifiers", lambda: _mods(*mods))
    board.hotkeys.released.connect(lambda a: board.did.append("^" + a))
    board.register_hotkeys()

    def wait(cond=lambda: False, timeout=5.0):
        return process_events(qapp, cond, timeout=timeout)

    def focus(on, *names):
        active[:], mods[:] = [1] * on, names
        QApplication.sendEvent(ov.window, QEvent(QEvent.Type.ActivationChange))

    assert wait(lambda: portal.shortcut_id(HOLD) in fake.known)
    return SimpleNamespace(
        board=board, ov=ov, fake=fake, told=told, focus=focus, wait=wait,
        press=lambda down=True: fake.press(fake.sessions[-1], portal.shortcut_id(HOLD), down))


def test_a_held_overlay_stays_open_until_its_key_comes_up(held):
    """GNOME 50, Plasma 6: it closed at once, the X server taking the held key for up."""
    for _ in range(2):
        held.press()
        assert held.wait(lambda: held.ov.is_open)
        held.focus(True, *CTRL_ALT)
        for _n in range(3):
            held.press()                                  # (GNOME repeats it)
        held.wait(timeout=0.4)
        assert held.ov.is_open
        _key(held.ov.window, ord("1"), _mods(*CTRL_ALT))
        assert held.board.did == ["__overlay__", "__ov:slot:0"]
        held.press(down=False)
        assert held.wait(lambda: not held.ov.is_open)
        held.focus(False)
        held.wait(lambda: len(held.board.did) == 3)
        assert held.board.did.pop() == "^__overlay__"
        held.board.did.clear()
    assert len(held.fake.sessions) == 2 and not held.told    # (the set-up's; nothing asked)


def test_a_short_tap_leaves_no_overlay_open(held):
    held.press()
    held.press(down=False)
    assert held.wait(lambda: held.board.did == ["__overlay__", "^__overlay__"])
    assert held.wait(lambda: not held.ov.is_open)


def test_a_held_overlay_closes_when_ctrl_comes_up_before_its_key(held):
    """GNOME 50 never says the key came up then: the overlay's window sees it."""
    for _ in range(2):   # (and the next press isn't taken for a repeat)
        held.board.did.clear()
        held.press()
        assert held.wait(lambda: held.ov.is_open)
        held.focus(True, *CTRL_ALT)
        held.wait(timeout=0.2)
        _key(held.ov.window, 0x11, _mods("AltModifier"), down=False)
        _key(held.ov.window, 0x12, down=False)
        held.wait(timeout=0.1)
        assert held.ov.is_open                            # the key itself is still held
        _key(held.ov.window, ord("X"), down=False)
        held.press()                                      # a repeat that was on its way
        assert held.wait(lambda: not held.ov.is_open)
        held.focus(False)
        held.wait(timeout=0.2)
        assert not held.ov.is_open
        assert held.board.did == ["__overlay__", "^__overlay__"]


def test_a_tap_over_before_the_overlay_had_the_keyboard_closes_it(held):
    """Ctrl first again, and too quick for the window: it gets the keyboard, no key down."""
    held.press()
    assert held.wait(lambda: held.ov.is_open)
    held.focus(True)
    assert held.wait(lambda: not held.ov.is_open, timeout=2)
    held.wait(timeout=0.1)
    held.press()
    assert held.wait(lambda: held.ov.is_open)


def test_a_held_overlay_that_loses_the_keyboard_closes(held):
    held.press()
    assert held.wait(lambda: held.ov.is_open)
    held.focus(True, *CTRL_ALT)
    held.wait(timeout=0.2)
    assert held.ov.is_open
    held.focus(False, *CTRL_ALT)                          # a click into the game
    assert held.wait(lambda: not held.ov.is_open, timeout=2)


def test_a_held_overlay_without_the_keyboard_closes_and_says_why(held):
    """Not asked for its keys through the portal: GNOME would ask at each hold, and binding
    them lets go of the key that's held."""
    asked = len(held.fake.asked)
    for _ in range(2):
        held.press()
        assert held.wait(lambda: held.ov.is_open)
        assert held.wait(lambda: not held.ov.is_open, timeout=2)
        held.press(down=False)
        held.wait(timeout=0.2)
    assert len(held.fake.asked) == asked
    assert len(held.told) == 1 and "Tap to open, tap again to close" in held.told[0]
