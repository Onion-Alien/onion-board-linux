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

    def press(self, session, sid, down=True):
        from jeepney import new_signal
        self.conn.send(new_signal(self._emitter, "Activated" if down else "Deactivated",
                                  "osta{sv}", (session, sid, 0, {})))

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
            if member == "Get" and msg.body[1] == "version" and self.version:
                self.conn.send(new_method_return(msg, "v", (("u", self.version),)))
            elif member == "Register":
                # as xdg-desktop-portal: only an id with a .desktop file it can find
                app = msg.body[0]
                apps = os.path.join(os.environ["XDG_DATA_HOME"], "applications")
                if os.path.isfile(os.path.join(apps, app + ".desktop")):
                    self.registered.append(app)
                    self.conn.send(new_method_return(msg))
                else:
                    self.refused.append(app)
                    self.conn.send(new_error(msg, "org.freedesktop.portal.Error.Failed", "s",
                                             (f"App info not found for '{app}'",)))
            elif member == "CreateSession":
                opts = msg.body[0]
                session = f"{portal.PATH}/session/x/{opts['session_handle_token'][1]}"
                self.sessions.append(session)
                path = f"{portal.PATH}/request/x/{opts['handle_token'][1]}"
                self.conn.send(new_method_return(msg, "o", (path,)))
                self._respond(sender, opts["handle_token"][1],
                              {"session_handle": ("s", session)})
            elif member == "BindShortcuts":
                session, shortcuts, _parent, opts = msg.body
                self.bound.append(shortcuts)
                kept = [(sid, {"description": o["description"],
                               "trigger_description": ("s", "whatever the user set")})
                        for sid, o in shortcuts if sid not in self.refuse]
                code = self.answer
                if self.gnome and not all(valid_app_id(a) for a in self.registered[-1:]):
                    code = 2   # "Discarded shortcut bind request ... invalid app_id"
                self.conn.send(new_method_return(msg, "o", (f"{portal.PATH}/request/x/b",)))
                self._respond(sender, opts["handle_token"][1],
                              {"shortcuts": ("a(sa{sv})", kept)}, code)
            elif member == "Close" and iface == "org.freedesktop.portal.Session":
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


def test_hotkey_actions_are_described_in_words():
    from types import SimpleNamespace

    from soundboard.linux.ui import describe_action
    from soundboard.ui.window.hotkeycontrol import RANDOM
    win = SimpleNamespace(cfg=SimpleNamespace(sounds=[SimpleNamespace(id="ab12", name="Airhorn")]))
    assert describe_action(win, "__stop__") == "Stop everything"
    assert describe_action(win, "ab12") == "Play Airhorn"
    assert describe_action(win, RANDOM + "Memes") == "Random from Memes"
    assert describe_action(win, "zz") == "zz"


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
        assert process_events(qapp, lambda: failed == [{}], timeout=5)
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
    for why in ("no-portal", "declined", "failed"):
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

