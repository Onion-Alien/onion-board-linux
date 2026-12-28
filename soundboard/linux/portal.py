"""Global hotkeys on Wayland: the desktop's GlobalShortcuts portal
(org.freedesktop.portal.GlobalShortcuts, over D-Bus with jeepney).

A Wayland app can't grab keys itself. It hands the desktop a list of shortcuts (an
id, a description, the keys it would like); the desktop asks the user once, binds
them, and then says when one goes down (Activated) and up (Deactivated), so
hold-to-play works as with X11. The desktop may bind other keys than the ones asked
for, or none: what it bound comes back, and anything it didn't is reported as
failed, like a combo another program holds on X11. KDE Plasma and GNOME (48 and
newer) have the portal; elsewhere keyboard hotkeys stay off (MIDI pads still work).

A Wayland desktop's portal is used even when XWayland is there too (DISPLAY set, as
on every normal GNOME / Plasma login): X11 grabs there only see keys while an X11
window is in front (GNOME 50: nothing reached them with the app's own window or a
terminal in front).

Shortcuts belong to a session; a changed set of hotkeys closes the session and
binds the new set in a fresh one (the same keys doing other things don't: every bind may
ask, and Plasma before 6.5 opens its settings each time). The desktop remembers only the
set it was given last (GNOME 50), so keys that come and go are asked for each time they
come: the overlay reads its own where it can (keys.Hotkeys). A bind is all or nothing
(GNOME: Cancel on the keys the overlay adds took Stop everything with it), so when a
changed set is turned down, the keys that worked before are bound again without the new
ones, and those aren't asked for again until a hotkey is set (`register({})`: the capture
pauses them).

GNOME repeats Activated while a shortcut is held, and says nothing at all when Ctrl, Alt or
Shift comes up before the key: a press of a key still counted as held is told from a repeat
by GNOME's own time stamps (`Shortcuts._repeated`).

A portal that restarts (an update, a crash) has forgotten the session and which app this
connection is ("An app id is required"): everything starts over on a new connection.
"""
from __future__ import annotations

import collections
import logging
import secrets
import threading
import time
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

BUS_NAME = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
IFACE = "org.freedesktop.portal.GlobalShortcuts"
# the desktops' own halves of it: when one restarts the keys are gone too, and nobody says
HALVES = tuple(f"org.freedesktop.impl.portal.desktop.{d}" for d in ("gnome", "kde", "hyprland"))
# The id the portal knows the app by. It must be a valid GApplication id (reverse
# DNS, with dots): GNOME's shortcuts provider throws the bind away otherwise
# ("invalid app_id >onionboard<", GNOME 50) where Plasma took the bare name.
APP_ID = "io.github.Onion_Alien.OnionBoard"
OLD_APP_IDS = ("onionboard",)   # hidden .desktop files earlier versions wrote
TIMEOUT_S = 5.0         # a portal call's reply (not the user's answer to the dialog)
ANSWER_S = 300.0        # the desktop's "allow these shortcuts?" dialog open this long: say so
QUICK_S = 0.7           # an answer faster than this is the desktop's own, nobody read a dialog
# the portal has a problem (nobody said no): the waits before each new try; the last repeats
RETRY_S = (0.5, 5.0, 15.0, 60.0, 300.0)
STEADY_S = 60.0         # hotkeys that worked this long: the next problem is a new one
GONE_S = 5.0            # a portal that went away may come back by itself; then it's called
POLL_S = 0.25           # how often the thread looks for a changed set of hotkeys
# action -> the words the desktop shows for it ("Stop everything", a sound's name);
# linux/ui.py sets it from the main window, which knows the sounds' names
describe: Callable[[str], str] = str
REGISTER_TRIES = 5      # the portal may not have noticed a just-written .desktop file
REGISTER_WAIT_S = 0.4
LATE_S = 0.05           # a press this soon after the app saw the key come up is an old one
# How far a key repeat's time stamp may be off (ms). On GNOME 50 the first came 502-503 ms
# after the press, then one every 30-31; with the CPU overloaded up to 77 ms late.
EARLY_MS, EXACT_MS, LATE_MS = 5, 15, 100
HAND_MS = 50            # nobody lets go of a hotkey and presses it again within this
# The user's key repeat settings are read again when they're older than this: before a press
# counts as a new one (with old ones a held key could go off at every repeat), else
FRESH_S, SETTINGS_S = 2.0, 60.0
# Set = binding may start. linux/ui.py clears it while the app starts and sets it once
# its windows are up: GNOME's "allow these shortcuts?" dialog has no parent, so one
# opened before the window (and the first start's setup guide) ended up under them,
# unseen, and the hotkeys never came (Ubuntu 26.04, GNOME 50).
may_bind = threading.Event()
may_bind.set()

# winkeys MOD_* -> the XDG shortcuts spec's modifier names
_MODS = ((0x2, "CTRL"), (0x1, "ALT"), (0x4, "SHIFT"), (0x8, "LOGO"))
# X keysym -> its name, for the keys the VK table has (xkbcommon's names)
_NAMED = {
    0x20: "space", 0xFF0D: "Return", 0xFF09: "Tab", 0xFF1B: "Escape", 0xFF08: "BackSpace",
    0xFF63: "Insert", 0xFFFF: "Delete", 0xFF50: "Home", 0xFF57: "End", 0xFF55: "Prior",
    0xFF56: "Next", 0xFF52: "Up", 0xFF54: "Down", 0xFF51: "Left", 0xFF53: "Right",
    0xFF13: "Pause", 0xFF61: "Print", 0xFF14: "Scroll_Lock", 0xFFE5: "Caps_Lock",
    0xFF7F: "Num_Lock", 0xFF67: "Menu", 0xFFAA: "KP_Multiply", 0xFFAB: "KP_Add",
    0xFFAD: "KP_Subtract", 0xFFAE: "KP_Decimal", 0xFFAF: "KP_Divide",
    0x3B: "semicolon", 0x3D: "equal", 0x2C: "comma", 0x2D: "minus", 0x2E: "period",
    0x2F: "slash", 0x60: "grave", 0x5B: "bracketleft", 0x5C: "backslash",
    0x5D: "bracketright", 0x27: "apostrophe",
    0x1008FF14: "XF86AudioPlay", 0x1008FF17: "XF86AudioNext", 0x1008FF16: "XF86AudioPrev",
    0x1008FF13: "XF86AudioRaiseVolume", 0x1008FF11: "XF86AudioLowerVolume",
    0x1008FF12: "XF86AudioMute",
}
_NAMED.update({0xFFBE + i: f"F{i + 1}" for i in range(24)})
_NAMED.update({0xFFB0 + d: f"KP_{d}" for d in range(10)})


def desktop_entry() -> Path:
    from soundboard.linux import data_home
    return Path(data_home()) / "applications" / f"{APP_ID}.desktop"


def _wm_class_line() -> str:
    """StartupWMClass: how an X11 desktop ties the app's windows to this file (the dock
    icon); "" before Qt has an application."""
    try:
        from soundboard.linux import dockicon
        name = dockicon.wm_class()
    except Exception:  # noqa: BLE001
        return ""
    return f"StartupWMClass={name}\n" if name else ""


def write_desktop_entry() -> bool:
    """The .desktop file the portal looks the app id up in (xdg-desktop-portal's
    Registry refuses an id without one: "App info not found"). An AppImage installs
    none, so the app writes its own, hidden (NoDisplay: no new menu entry), and keeps
    its Exec pointing at wherever the app runs from. True if it's there."""
    from soundboard.linux import autostart
    p = desktop_entry()
    for old in OLD_APP_IDS:
        try:
            (p.parent / f"{old}.desktop").unlink(missing_ok=True)
        except OSError:
            pass
    text =("[Desktop Entry]\nType=Application\nName=Onion Board\n"
            f"Exec={autostart.command(False)}\nIcon={APP_ID}\nTerminal=false\n"
            "NoDisplay=true\n" + _wm_class_line())
    try:
        if p.is_file() and p.read_text(encoding="utf-8") == text:
            return True
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(p)
        return True
    except OSError:
        log.warning("couldn't write %s: the portal may not take the app id", p, exc_info=True)
        return False


def trigger(combo: str) -> str:
    """A combo ("ctrl+shift+f1") as the portal's preferred trigger ("CTRL+SHIFT+F1"),
    or "" when it has no key the table knows."""
    from soundboard.control.hotkeys import winkeys
    from soundboard.linux import x11
    parsed = winkeys.parse(combo)
    if not parsed:
        return ""
    ks = x11.vk_to_keysym(parsed[1])
    if ks is None:
        return ""
    name = chr(ks) if 0x30 <= ks <= 0x39 or 0x61 <= ks <= 0x7A else _NAMED.get(ks, "")
    if not name:
        return ""
    return "+".join([n for bit, n in _MODS if parsed[0] & bit] + [name])


# ` stays "_", as in earlier versions: it's the overlay's default key, and a new id is
# asked for again
_ID_NAMES = {";": "semicolon", "=": "equal", ",": "comma", "-": "minus", ".": "period",
             "/": "slash", "\\": "backslash", "[": "bracketleft", "]": "bracketright",
             "'": "apostrophe", "*": "asterisk"}


def shortcut_id(combo: str) -> str:
    """A stable id for a combo: the desktop remembers what the user bound per id. Every
    combo has its own: ctrl+[ and ctrl+] were one, and only the last of them worked."""
    combo = combo.lower()
    if combo[-1:] in _ID_NAMES:
        combo = combo[:-1] + _ID_NAMES[combo[-1]]
    return "combo-" + "".join(c if c.isalnum() else "_" for c in combo)


def wayland() -> bool:
    import os
    env = os.environ
    return bool(env.get("WAYLAND_DISPLAY")) or env.get("XDG_SESSION_TYPE") == "wayland"


def available() -> bool:
    """A Wayland session whose portal has GlobalShortcuts."""
    if not wayland():
        return False
    try:
        conn = _connect()
    except Exception:  # noqa: BLE001 - no session bus, no jeepney
        return False
    try:
        version = _version(conn)
        # (no answer yet: still starting, at login)
        return _known_desktop() if version is None else version > 0
    finally:
        conn.close()


def _desktops() -> list[str]:
    import os
    return os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":")


def _known_desktop() -> bool:
    """GNOME or Plasma: they have the portal, and say which key each shortcut got."""
    names = _desktops()
    return "GNOME" in names or "KDE" in names


def key_repeat() -> tuple[int, int] | None:
    """GNOME's key repeat: (ms until the first one, ms between them), (0, 0) when it's off,
    None: not GNOME, or it can't be read (the portal doesn't tell apps)."""
    if "GNOME" not in _desktops():
        return None
    import subprocess

    from soundboard.linux import host_env
    schema = "org.gnome.desktop.peripherals.keyboard"
    try:
        out = subprocess.run(["gsettings", "list-recursively", schema], capture_output=True,
                             text=True, timeout=2, env=host_env()).stdout
        got = {words[1]: words[-1] for line in out.splitlines()
               if len(words := line.split()) >= 3}
        if got["repeat"] == "false":
            return 0, 0
        return int(got["delay"]), int(got["repeat-interval"])
    except (OSError, subprocess.SubprocessError, KeyError, ValueError):
        log.debug("GNOME's key repeat settings can't be read", exc_info=True)
        return None


def _connect():
    from jeepney.io.blocking import open_dbus_connection
    return open_dbus_connection(bus="SESSION")


def _version(conn) -> int | None:
    """The portal's GlobalShortcuts version, 0: it has none, None: no answer in time."""
    from jeepney import DBusAddress, Properties
    try:
        reply = conn.send_and_get_reply(
            Properties(DBusAddress(PATH, BUS_NAME, IFACE)).get("version"), timeout=TIMEOUT_S)
    except TimeoutError:
        return None
    except Exception:  # noqa: BLE001
        return 0
    body = reply.body[0] if reply.body else None
    return int(body[1]) if isinstance(body, tuple) and len(body) == 2 else 0


class PortalError(Exception):
    """A set of hotkeys that wasn't bound. `why` is one word, for the window's words and
    the usage count (usagelog.WHYS): "declined" (the user said no), "failed" (the desktop
    said no; GNOME says this for its dialog's Cancel too), "error" (the call was refused),
    "no-session" (it gave none), "no-answer"."""

    def __init__(self, why: str, text: str):
        super().__init__(text)
        self.why = why
        self.quick = False       # answered before anyone could have read a dialog
        self.newer = False       # given up on for a newer set of hotkeys


class Shortcuts:
    """The portal's shortcuts on a private thread. `on_fired(action)` /
    `on_released(action)` when a bound one goes down / up, `on_failed(combos)` after
    each set is bound with the ones that don't work (all of them when there's no portal).
    Callbacks run on this object's thread."""

    def __init__(self, on_fired: Callable[[str], None], on_released: Callable[[str], None],
                 on_failed: Callable[[list[str]], None]):
        self.on_fired, self.on_released, self.on_failed = on_fired, on_released, on_failed
        self._lock = threading.Lock()
        self._pending: dict[str, str] | None = None
        self._paused = False                 # register({}) since the thread last looked
        self._quit = threading.Event()
        self._ready = threading.Event()
        self.alive = False
        self.ended = False      # the thread is over: no hotkeys through the portal any more
        # why hotkeys don't work, for the window's words: "" (they all do), "no-portal",
        # or a PortalError's word
        self.why = ""
        # the thread's own
        self._want: dict[str, str] | None = None   # the set asked for last
        self._had: set[str] = set()          # the combos the desktop bound last
        self._keyless: set[str] = set()      # ids it bound without a key
        self._failed: list[str] = []         # the combos of the last set that don't work
        self._refused: dict[str, str] = {}   # combo -> why: not asked for again for now
        self._tries = 0                      # problems in a row
        self._bound_at = 0.0
        self._down: dict[str, str] = {}      # ids of the keys held -> what they set off
        self._let_go: dict[str, float] = {}  # ids the app saw come up itself, and when
        self._last: dict[str, tuple[int, bool]] = {}   # id -> its last Activated's time stamp
        #                                      (ms), and whether that was a key repeat
        self._repeat: tuple[int, int] | None = None    # key_repeat(), when it was needed last
        self._repeat_at = 0.0
        self._owners = collections.deque()   # the portal came or went (this connection)
        self._thread = threading.Thread(target=self._run, daemon=True, name="portal-hotkeys")
        self._thread.start()

    def wait_ready(self, timeout: float) -> bool:
        return self._ready.wait(timeout)

    def register(self, mapping: dict[str, str]):
        """combo -> action; replaces the current set. An empty one pauses them, as setting
        a hotkey does: what the user turned down before may be asked for again after it."""
        with self._lock:
            self._pending = {c: a for c, a in mapping.items() if c}
            self._paused = self._paused or not self._pending

    def holds(self, combo: str) -> bool:
        """Is this one down, as far as anyone has said?"""
        return shortcut_id(combo) in self._down

    def let_go(self, combo: str):
        """The app saw this one come up itself (any thread). GNOME says nothing when Ctrl
        or Alt comes up before the key, and it would count as held from then on."""
        self._let_go[shortcut_id(combo)] = time.monotonic()
        self._up(shortcut_id(combo))

    def _up(self, sid: str):
        act = self._down.pop(sid, None)
        if act is not None:
            self.on_released(act)

    def _repeated(self, sid: str, stamp: int) -> bool | None:
        """Is this Activated of a key that counts as held only key repeat? If not, the key
        came up without a word from the desktop (`let_go`) and was pressed again. None: it
        may be a press just when the first repeat was due, or that one, late; only a held
        key goes on repeating. Only GNOME repeats them that we know of: elsewhere, and
        without time stamps, the desktop's Deactivated is all there is."""
        last, repeating = self._last.get(sid, (0, False))
        gap = (stamp - last) % 2**32   # (it starts over after 49 days)
        if not stamp or not last or gap < HAND_MS:
            return True

        def fits() -> bool | None:
            if self._repeat is None:
                return True
            delay, interval = self._repeat
            if not delay:
                return False
            if repeating:
                return gap <= interval + LATE_MS
            if delay + EXACT_MS < gap <= delay + LATE_MS:
                return None
            return delay - EARLY_MS <= gap <= delay + EXACT_MS

        age = time.monotonic() - self._repeat_at if self._repeat_at else SETTINGS_S
        if age >= SETTINGS_S or age >= FRESH_S and fits() is False:
            self._repeat, self._repeat_at = key_repeat(), time.monotonic()
        return fits()

    def stop(self, wait: float = 0.0):
        self._quit.set()
        if wait and self._thread is not threading.current_thread():
            self._thread.join(wait)

    # -- the thread
    def _run(self):
        try:
            while not self._quit.is_set() and self._connected():
                pass
        except Exception:  # noqa: BLE001
            from soundboard.core.diagnostics import applog
            applog.report(where="portal hotkey thread")
        finally:
            with self._lock:
                self.alive, self.ended = False, True
                left = self._pending or self._want
            self._ready.set()
            if left and not self._quit.is_set():
                self.on_failed(sorted(left))

    def _connected(self) -> bool:
        """The hotkeys over one D-Bus connection; True if they need a new one."""
        try:
            conn = _connect()
        except Exception:  # noqa: BLE001
            log.warning("no D-Bus session bus: keyboard hotkeys are off this session")
            return False
        try:
            version = _version(conn)
            if version == 0 and not self.alive:
                self.why = "no-portal"
                log.warning("the desktop has no GlobalShortcuts portal: keyboard hotkeys "
                            "are off this session (MIDI pads work)")
                return False
            if version:
                self._register_app(conn)
            self.alive = True
            self._ready.set()
            if version:
                return self._loop(conn)
            return self._trouble(PortalError("no-answer", "the portal doesn't answer")
                                 if version is None else
                                 PortalError("error", "the portal has no GlobalShortcuts now"))
        finally:
            conn.close()

    def _trouble(self, e: PortalError, quiet: bool = False) -> bool:
        """The portal has a problem and nobody said no: say so (`quiet`: not the first
        time, it's most likely fixed by the next try), wait, and try again (True)."""
        if self._bound_at and time.monotonic() - self._bound_at > STEADY_S:
            self._tries = 0
        self._bound_at = 0.0
        wait = RETRY_S[min(self._tries, len(RETRY_S) - 1)]
        self._tries += 1
        if quiet and self._tries == 1:
            log.info("portal hotkeys: %s, starting over", e)
        else:
            told = self.why == e.why
            (log.info if told else log.warning)("portal hotkeys: %s", e, extra={"why": e.why})
            self.why = e.why
            if self._want and not told:
                self.on_failed(sorted(self._want))
        end = time.monotonic() + wait
        while time.monotonic() < end and self._pending is None:
            if self._quit.wait(min(POLL_S, wait)):
                break
        return True

    def _call(self, conn, msg):
        """A D-Bus call's reply, or PortalError when none comes in time."""
        try:
            return conn.send_and_get_reply(msg, timeout=TIMEOUT_S)
        except TimeoutError:
            raise PortalError("no-answer", "a call got no answer") from None

    def _register_app(self, conn):
        """Tell the portal which app this is (xdg-desktop-portal 1.19+, for apps that
        aren't Flatpaks or Snaps); older portals don't have it, which is fine. The
        portal only takes an id it finds a .desktop file for, so that's written first;
        it can take a moment to notice a new one."""
        from jeepney import DBusAddress, new_method_call
        from jeepney import HeaderFields, MessageType
        write_desktop_entry()
        for attempt in range(REGISTER_TRIES):
            msg = new_method_call(
                DBusAddress(PATH, BUS_NAME, "org.freedesktop.host.portal.Registry"),
                "Register", "sa{sv}", (APP_ID, {}))
            try:
                reply = conn.send_and_get_reply(msg, timeout=TIMEOUT_S)
            except Exception:  # noqa: BLE001
                log.debug("portal registry: not there", exc_info=True)
                return
            if reply.header.message_type != MessageType.error:
                return
            name = str(reply.header.fields.get(HeaderFields.error_name, ""))
            if name.endswith(("UnknownMethod", "UnknownInterface")):
                return   # an older portal: it needs no app id
            if attempt == REGISTER_TRIES - 1:
                log.warning("the portal didn't take the app id %r: %s", APP_ID,
                            reply.body[0] if reply.body else name)
            else:
                self._quit.wait(REGISTER_WAIT_S)

    def _take(self) -> dict[str, str] | None:
        """The newest set of hotkeys, if there's one to bind."""
        with self._lock:
            if self._pending is None or not may_bind.is_set():
                return None
            mapping, self._pending = self._pending, None
            if self._paused:
                self._paused = False
                self._refused.clear()
        self._want = mapping
        return mapping

    def _loop(self, conn) -> bool:
        """Bind each new set and pass its keys on; True if it takes a new connection."""
        from jeepney import HeaderFields, MatchRule, message_bus
        session = ""
        actions: dict[str, str] = {}     # shortcut id -> action
        down = self._down = {}           # (`let_go` takes from it too)
        doubt: dict[str, float] = {}     # ids `_repeated` can't tell yet -> until when
        signals = collections.deque()
        self._owners = collections.deque()
        handles = []   # kept: a filter lasts as long as its handle

        def listen(rule, queue):
            self._call(conn, message_bus.AddMatch(rule))
            handles.append(conn.filter(rule, queue=queue))

        def let_go():   # a key held across a change
            doubt.clear()
            for sid in list(down):
                self._up(sid)

        def press(sid):
            down[sid] = actions[sid]
            self.on_fired(actions[sid])

        def settle(sid):   # it didn't go on repeating: a press
            if doubt.pop(sid, None) is not None and sid in down:
                self._last[sid] = (self._last[sid][0], False)
                self._up(sid)
                press(sid)

        try:
            for member in ("Activated", "Deactivated"):
                listen(MatchRule(type="signal", interface=IFACE, member=member, path=PATH),
                       signals)
            listen(MatchRule(type="signal", interface="org.freedesktop.portal.Session",
                             member="Closed"), signals)
            for name in (BUS_NAME, *HALVES):
                owner = MatchRule(type="signal", sender="org.freedesktop.DBus",
                                  interface="org.freedesktop.DBus", member="NameOwnerChanged")
                owner.add_arg_condition(0, name)
                listen(owner, self._owners)
        except PortalError as e:
            return self._trouble(e)
        mapping = self._take() or self._want   # (a new connection: the set there was)
        back_by = 0.0   # the portal went away: when to stop waiting for it
        while not self._quit.is_set():
            while self._owners:
                _name, was, now = self._owners.popleft().body
                if was or back_by:   # (one that only starts now was never lost)
                    let_go()
                    back_by = time.monotonic() + (0 if now else GONE_S)
            if back_by and (mapping is not None or time.monotonic() >= back_by):
                if session:
                    self._close(conn, session)
                return self._trouble(PortalError("error", "the portal restarted"), quiet=True)
            if mapping is not None and session and not self._failed \
                    and mapping.keys() == self._had:
                actions = {shortcut_id(c): a for c, a in mapping.items()}
                self.on_failed([])
            elif mapping is not None:
                let_go()
                if session:
                    self._close(conn, session)
                session, actions = "", {}
                try:
                    session, actions = self._bind_set(conn, mapping)
                except PortalError as e:
                    if not e.newer:
                        return self._trouble(e)
            wait = min([POLL_S, *(end - time.monotonic() for end in doubt.values())])
            try:
                signals.appendleft(conn.recv_until_filtered(signals, timeout=max(wait, 0.0)))
            except TimeoutError:
                pass
            while signals:
                msg = signals.popleft()
                member = msg.header.fields.get(HeaderFields.member)
                if member == "Closed":
                    if session and msg.header.fields.get(HeaderFields.path) == session:
                        let_go()
                        return self._trouble(PortalError(
                            "error", "the desktop closed the session"), quiet=True)
                    continue
                sess, sid = msg.body[0], msg.body[1]
                if sess != session or sid not in actions:
                    continue
                if member == "Activated":
                    stamp = msg.body[2]
                    again = sid in down and self._repeated(sid, stamp)
                    if again is None and self._repeat:   # (one more in this time: it is held)
                        doubt[sid] = time.monotonic() + (self._repeat[1] + LATE_MS) / 1000
                    elif again:
                        doubt.pop(sid, None)
                    else:
                        settle(sid)
                    self._last[sid] = (stamp, again is not False)
                    if again is not False:
                        continue
                    self._up(sid)   # (it was held, and GNOME didn't say it came up)
                    # (one of GNOME's repeats may still be on its way)
                    if time.monotonic() - self._let_go.get(sid, 0.0) > LATE_S:
                        press(sid)
                else:
                    settle(sid)
                    self._up(sid)
            for sid in [d for d, end in doubt.items() if time.monotonic() >= end]:
                settle(sid)
            mapping = self._take()
        if session:
            self._close(conn, session)
        return False

    def _request(self, conn, method: str, signature: str, args: tuple, token: str,
                 late: Callable[[], None] | None = None) -> dict:
        """Call a portal method that answers through a Request object's Response
        signal; its results, or PortalError. `late` (the user has a dialog to answer) is
        called after ANSWER_S; the answer still counts until there's a newer set."""
        from jeepney import DBusAddress, MatchRule, MessageType, message_bus, new_method_call
        sender = conn.unique_name.lstrip(":").replace(".", "_")
        path = f"{PATH}/request/{sender}/{token}"
        rule = MatchRule(type="signal", interface="org.freedesktop.portal.Request",
                         member="Response", path=path)
        self._call(conn, message_bus.AddMatch(rule))
        began = time.monotonic()
        try:
            with conn.filter(rule, bufsize=4) as answers:
                reply = self._call(conn, new_method_call(
                    DBusAddress(PATH, BUS_NAME, IFACE), method, signature, args))
                if reply.header.message_type == MessageType.error:
                    raise PortalError("error",
                                      f"{method}: {reply.body[0] if reply.body else 'error'}")
                answer, end, told = None, began + (ANSWER_S if late else TIMEOUT_S), False
                while answer is None:
                    try:
                        answer = conn.recv_until_filtered(answers, timeout=POLL_S)
                        break
                    except TimeoutError:
                        pass
                    if self._quit.is_set():
                        raise PortalError("no-answer", f"{method}: stopped")
                    if any(m.body[1] for m in self._owners):   # it can't answer any more
                        raise PortalError("error", f"{method}: the portal went away")
                    if time.monotonic() < end:
                        continue
                    if late is None:
                        raise PortalError("no-answer", f"{method}: no answer")
                    if not told:
                        told = True
                        late()
                    if self._pending is not None:
                        self._close(conn, path, "org.freedesktop.portal.Request")
                        e = PortalError("no-answer", f"{method}: a newer set")
                        e.newer = True
                        raise e
                code, results = answer.body
        finally:
            try:
                conn.send_and_get_reply(message_bus.RemoveMatch(rule), timeout=TIMEOUT_S)
            except Exception:  # noqa: BLE001
                pass
        if code != 0:   # 1: the user said no, 2: something else
            e = PortalError("declined" if code == 1 else "failed",
                            f"{method}: {'declined' if code == 1 else 'failed'}")
            e.quick = time.monotonic() - began < QUICK_S
            raise e
        return {k: v[1] for k, v in results.items()}

    def _bind_set(self, conn, mapping: dict[str, str]) -> tuple[str, dict[str, str]]:
        """`mapping` bound, or as much of it as the desktop lets us have: (session handle,
        shortcut id -> action). PortalError when it's the portal's own problem."""
        ask = {c: a for c, a in mapping.items() if c not in self._refused}
        session, actions = "", {}
        while ask:
            old = {c: a for c, a in ask.items() if c in self._had}
            new = ask.keys() - old.keys()
            try:
                session, actions = self._bind(conn, ask)
                break
            except PortalError as e:
                if e.why not in ("declined", "failed") or (
                        e.why == "failed" and e.quick and not (old and new)):
                    raise
                log.warning("portal hotkeys: %s (%d of %d were new)", e, len(new), len(ask),
                            extra={"why": e.why})
                self._refused.update(dict.fromkeys(new if old else ask, e.why))
                ask = old if new else {}
        self._bound_at = time.monotonic()
        works = {c for c in mapping if shortcut_id(c) in actions.keys() - self._keyless}
        log.info("portal bound %d of %d hotkeys", len(works), len(mapping))
        self._failed = failed = sorted(mapping.keys() - works)
        self.why = next((self._refused[c] for c in failed if c in self._refused),
                        "declined" if failed else "")
        self.on_failed(failed)
        return session, actions

    def _bind(self, conn, mapping: dict[str, str]) -> tuple[str, dict[str, str]]:
        """A session with `mapping` bound: (session handle, shortcut id -> action)."""
        ids = {shortcut_id(c): (c, a) for c, a in mapping.items()}

        def late():
            log.warning("portal hotkeys: BindShortcuts: no answer yet",
                        extra={"why": "no-answer"})
            self.why = "no-answer"
            self.on_failed(sorted(mapping))

        token = "onionboard_" + secrets.token_hex(6)
        res = self._request(conn, "CreateSession", "a{sv}",
                            ({"handle_token": ("s", token),
                              "session_handle_token": ("s", "onionboard_s" + token[11:])},),
                            token)
        session = str(res.get("session_handle", ""))
        if not session:
            raise PortalError("no-session", "CreateSession: no session")
        shortcuts = []
        for sid, (combo, action) in ids.items():
            try:
                what = describe(action) or action
            except Exception:  # noqa: BLE001 - only words
                what = action
            opts = {"description": ("s", f"Onion Board: {what}")}
            pref = trigger(combo)
            if pref:
                opts["preferred_trigger"] = ("s", pref)
            shortcuts.append((sid, opts))
        token = "onionboard_" + secrets.token_hex(6)
        try:
            res = self._request(conn, "BindShortcuts", "oa(sa{sv})sa{sv}",
                                (session, shortcuts, "", {"handle_token": ("s", token)}),
                                token, late)
        except PortalError:
            self._close(conn, session)
            raise
        bound = {sid: opts for sid, opts in res.get("shortcuts", []) if sid in ids}
        self._had = {ids[sid][0] for sid in bound}
        # a shortcut the user took the key off in the desktop's dialog or settings: it's
        # said, and works once they give it one there (elsewhere no key named means
        # nothing: Hyprland's are in its own config)
        self._keyless = {sid for sid, opts in bound.items() if _known_desktop()
                         and not opts.get("trigger_description", ("s", ""))[1]}
        return session, {sid: ids[sid][1] for sid in bound}

    def _close(self, conn, path: str, iface: str = "org.freedesktop.portal.Session"):
        """Close a session or request of ours. A portal that restarted doesn't know the
        session, but the desktop's half of it still does, and its keys go to that one
        until it's closed there (seen on GNOME 50)."""
        from jeepney import DBusAddress, MessageFlag, MessageType, new_method_call
        impl = "org.freedesktop.impl.portal.Session"
        ways = [(BUS_NAME, iface)]
        if iface == "org.freedesktop.portal.Session":
            ways += [(half, impl) for half in HALVES]
        for name, face in ways:
            msg = new_method_call(DBusAddress(path, name, face), "Close")
            if face == impl:
                msg.header.flags |= MessageFlag.no_auto_start
            try:
                reply = conn.send_and_get_reply(msg, timeout=TIMEOUT_S)
            except Exception:  # noqa: BLE001
                log.debug("closing the portal's %s failed", face, exc_info=True)
                return
            if reply.header.message_type != MessageType.error:
                return
