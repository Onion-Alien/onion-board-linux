"""Linux behaviour for the main window's and the setup guide's cable buttons.

On Windows those download and run VB-Cable's installer (a permission prompt, often a
restart). On Linux the app makes the cable itself in a moment (soundboard.linux.
vcable): no download, so the "setup downloads" switch doesn't apply, no permission
prompt, no restart. "Game has no microphone setting?" sets the cable as the default
mic directly instead of walking the user through a control panel. The Voice tab
never offers Windows' voice installs. The game watcher behind Who's listening's
suggestion runs on X11 too (linux/voicesdk.py). Settings has no switch for the
cable's download (there is none). The Triggers tab is hidden: Onion Watch has no Linux
version yet. The overlay's "the one the game is on" follows the game on X11, and its
preview lets clicks through as on Windows.

patch_main_window / patch_setup_wizard are called at the end of their modules,
before any window exists, so the buttons connect to these versions.
"""
from __future__ import annotations

import html
import logging
import time

from shiboken6 import isValid as qt_valid

from soundboard.core import langnames
from soundboard.i18n import _
from soundboard.linux import portal, vcable, wording, x11

log = logging.getLogger(__name__)

OUTPUTS_AFTER_MS = 800   # at start-up, the outputs open this long after the window is built
# an overlay that hasn't got the keyboard this long after it opened doesn't get it
# (Wayland: a desktop set to leave the focus alone)
KEYBOARD_MS = 1000
# the desktop says which of Ctrl, Alt... are down just after it gave the window the keyboard
SETTLE_MS = 60
# at start-up, the hotkeys go to the desktop this long after the window is built: after
# it shows and after the first start's setup guide (app.py, 400 ms), so the desktop's
# "allow these shortcuts?" dialog opens on top of them (portal.may_bind)
BIND_AFTER_MS = 1500
NUMBER_WAIT_S = 0.8   # Play by number on Wayland: no more digits for this long ends the number
DEVICES_SETTLE_S = 1.0   # devices that came or went are looked at once it's been quiet this long
# the engine's output setters held back at start-up, and the name each one sets
_OUTPUT_SETTERS = ("set_main_device", "set_copy_devices", "set_mon_device", "set_obs_device")
_KEYS = {"set_main_device": "main", "set_mon_device": "mon", "set_obs_device": "obs"}
_held: list | None = None   # (setter, device name) while the app's window is being built


# The words are functions, not constants: made when they're shown, in the language on then.
def make_words() -> str:
    return _("✚  Make it now (free, no download)")


def failed_words() -> str:
    return _("Couldn't make the virtual cable: Onion Board needs PipeWire or PulseAudio, "
             "and their pactl tool (the pulseaudio-utils package). The log has the details.")


def hotkey_words(why: str) -> str:
    """Why keyboard hotkeys don't work everywhere (linux/keys.Hotkeys.why), in words, for
    the status line instead of upstream's "another program is already using"; "" when
    there's nothing to say."""
    if why == "no-portal":
        return _("Keyboard hotkeys can't work on this desktop: it doesn't let apps have "
                 "shortcuts. Pads and MIDI still work, and your desktop's own keyboard "
                 "shortcuts can run Onion Board's remote control (Settings → Remote).")
    if why == "x11-only":
        return _("Hotkeys only work while a game or another X11 app is in front: this "
                 "desktop doesn't let apps have shortcuts everywhere. To use them anywhere, "
                 "your desktop's own keyboard shortcuts can run Onion Board's remote control "
                 "(Settings → Remote).")
    if why in ("declined", "failed"):   # (GNOME says "failed" for its dialog's Cancel button)
        return _("Your desktop turned down one or more of Onion Board's hotkeys. Set that "
                 "hotkey again and say yes when your desktop asks, or give it a key in your "
                 "desktop's keyboard shortcut settings.")
    if why == "no-answer":
        return _("Your desktop hasn't answered yet, so hotkeys are off for now. If its "
                 "window asking about Onion Board's shortcuts is open, answer it there.")
    if why in ("error", "no-session"):
        return _("Hotkeys are off for now: your desktop's shortcut service has a problem. "
                 "Onion Board keeps trying by itself.")
    return ""


def _open_held(win, held):
    """The outputs held back while the window was built, opened now; one the user has
    set since (the setup guide, Settings) is theirs and stays."""
    if win._shut_down:
        return
    e = win.engine
    for n, name in held:
        key = _KEYS.get(n)
        if not (e.names.get(key) if key else e.copy_names):
            getattr(e, n)(name)
    win.statusctl._update_status()


def _swap(owner, name: str, new):
    """Put `new` in place of owner.name. A replacement that wraps the original fails by
    itself if upstream moved it; one that doesn't would just add a method nothing calls,
    with the Windows one still running: so it stops the app's import, and every test,
    instead."""
    if not hasattr(owner, name):
        raise AttributeError(f"linux/ui.py replaces {owner.__name__}.{name}: gone upstream?")
    setattr(owner, name, new)


def _games_get_the_key(box) -> bool:
    from soundboard.i18n import _
    return box.text() == _("Games get the key too")


def describe_action(win, action: str) -> str:
    """A hotkey action as Settings words it ("Stop everything"), a sound by its name, one
    of the open overlay's keys as "Overlay: 1". On the portal's thread: it only reads."""
    from soundboard.features.settings.settings import HOTKEY_ACTIONS
    from soundboard.features.sounds.overlays.overlay import Overlay
    from soundboard.ui.window.hotkeycontrol import PICK_AI, PICK_VOICE, RANDOM
    from soundboard.ui.window.numberkeys import DIGIT
    labels = {act: label for _attr, act, label, _desc in reversed(HOTKEY_ACTIONS)}
    if action in labels:
        return labels[action]
    if action.startswith(DIGIT):
        return f"{_('Play by number')}: {action[len(DIGIT):]}"
    if action.startswith(RANDOM):
        return _("Random from {category}", category=action[len(RANDOM):])
    if action.startswith(PICK_VOICE):
        from engine.dsp import voicefx
        return _("Voice: {name}", name=voicefx.shown(action[len(PICK_VOICE):]))
    if action.startswith(PICK_AI):
        return _("AI voice: {voice}", voice=_ai_voice_name(win, action[len(PICK_AI):]))
    if action.startswith(Overlay.VIEW):
        view = action[len(Overlay.VIEW):]
        return _("Overlay: {what}", what=next((v.name for v in win.overlay.s.views
                                               if v.id == view), _("Open the overlay")))
    if action.startswith(Overlay.PREFIX):
        what = action[len(Overlay.PREFIX):]
        if what.startswith("slot:"):
            what = str(int(what[5:]) + 1)
        else:
            what = {"stop": labels["__stop__"], "pause": labels["__pause__"],
                    "mic": labels["__mic__"], "voice": labels["__voices__"],
                    "live": _("Live"), "close": _("Close"),
                    "prev": _("Previous page"), "next": _("Next page"),
                    "cat": _("Next category"), "preset": _("Next preset")}.get(what, what)
        return _("Overlay: {what}", what=what)
    return next((m.name for m in win.cfg.sounds if m.id == action), action)


def _ai_voice_name(win, vid: str) -> str:
    """An AI voice's name, without building the Voice tab."""
    card = getattr(getattr(win, "voice", None), "ai", None)
    voices = list(card.voices) if card is not None else []
    if not voices:
        from soundboard.speech.ai import aivoiceimport, aivoicelist
        voices = [*aivoicelist.BUILT_IN, *aivoicelist.Store().voices,
                  *aivoiceimport.Store().voices]
    return next((str(v["name"]) for v in voices if v["id"] == vid), _("AI voice"))


def patch_devices(cls):
    """`cls` is DeviceControl. Speakers or a mic plugged in (or out) while the app runs.
    Upstream compares Windows' list with PortAudio's old one and re-scans, which closes
    every stream. Here the lists can be read again with the sound playing (and are, by
    the look for the default output), so the window's own last look is what they're
    compared with, and only what isn't open is opened."""
    from engine.playback import engine as eng

    def names() -> dict[str, list[str]]:
        return {kind: [d["name"] for d in eng.list_devices(kind)]
                for kind in ("output", "input")}

    def _inputs_tick(self):
        from engine.capture import appaudio
        from soundboard.linux import audio
        from soundboard.linux.engine import WATCH_RETRY_S
        now, watch = time.monotonic(), audio.watch
        if not watch.alive and now >= self.__dict__.get("_watch_try", 0.0):
            # (the engine starts it with a stream open: with no speakers there's none)
            self._watch_try = now + WATCH_RETRY_S
            watch.start()
        if self.__dict__.get("_seen_gen") != watch.generation:
            self._seen_gen = watch.generation
            self._inputs_due = now + DEVICES_SETTLE_S   # a headset is two or three devices
        if not self._inputs_due or now < self._inputs_due or not self.mw.engine.devices.claim():
            return
        self._inputs_due = 0.0

        def look():
            audio.default_now("output")   # reads the lists again if they're out of date
            return names(), appaudio.default_output_name()
        self._off_ui(look, self._inputs_found)

    def _inputs_found(self, found):
        self.mw.engine.devices.release()
        have, default = found or (None, None)
        was = self.__dict__.get("_names")
        self._names = have
        if not have or was is None or have == was:
            return
        for kind, there in have.items():
            new, gone = set(there) - set(was[kind]), set(was[kind]) - set(there)
            if new or gone:
                log.info("%s devices: %s added, %s removed", kind, sorted(new), sorted(gone))
        self._on_default_found(default)   # (its own look can come after this one)
        real = any(set(n for n in was[k] if not eng.is_virtual(n))
                   != set(n for n in have[k] if not eng.is_virtual(n)) for k in have)

        def plan():   # the boxes again, and only what isn't open yet
            self._pick_devices()
            if real:
                from soundboard.features.setup.wizard.setupwizard import SetupWizard
                for guide in self.mw.findChildren(SetupWizard):
                    guide.devices_changed()
            devices = self._device_plan()
            return lambda: self._open_devices(devices, changed_only=True)
        self._device_job(plan, lambda ends: self._devices_opened(ends or []))

    def start(self):
        """The app is starting (not a test's window): the lists as the window has them,
        and the timer upstream starts only on Windows."""
        from soundboard.ui.window import mainwindow
        self._names = names()
        self.mw._default_timer.start(mainwindow.DEFAULT_POLL_MS)

    _swap(cls, "_inputs_tick", _inputs_tick)
    _swap(cls, "_inputs_found", _inputs_found)
    cls.watch_devices = start


def patch_main_window(cls):
    """`cls` is MainWindow; the parts it hands to its controllers (devices, the route,
    the mic, hotkeys) are patched on those."""
    from soundboard.features.setup.appsetupcontrol import AppSetupControl
    from soundboard.features.routing.devicecontrol import DeviceControl
    from soundboard.ui.window.hotkeycontrol import HotkeyControl
    from soundboard.features.routing.miccontrol import MicControl
    from soundboard.features.routing.routecontrol import RouteControl
    orig_init = cls.__init__
    orig_init_devices = DeviceControl._init_devices
    orig_heard_device = AppSetupControl._heard_device

    def __init__(self, *a, **k):
        global _held
        # the desktop's "allow these shortcuts?" list (Wayland portal) in words; set
        # first: the window registers its hotkeys while it's being built
        portal.describe = lambda action, win=self: describe_action(win, action)
        from soundboard.ui.bun.brand import splash
        # the app starting (its splash is up; not a test's window): the outputs open
        # once the window is up, see _init_devices
        starting = splash._splash is not None
        _held = [] if starting else None
        if starting:
            portal.may_bind.clear()
        from PySide6.QtCore import QTimer
        try:
            orig_init(self, *a, **k)
        except BaseException:
            portal.may_bind.set()
            raise
        finally:
            held, _held = _held, None
        if held:
            QTimer.singleShot(OUTPUTS_AFTER_MS, self, lambda: _open_held(self, held))
        if starting:
            QTimer.singleShot(BIND_AFTER_MS, self, portal.may_bind.set)
            self.devctl.watch_devices()
        # no Triggers tab until Onion Watch, the add-on it holds, runs on Linux (it
        # captures the screen with Windows' own APIs); hidden, not removed, so
        # everything that looks the tab up still finds it
        ti = self.tabs.indexOf(self.triggers)
        self.tabs.setTabVisible(ti, False)
        if self.tabs.currentIndex() == ti:   # the last tab used, on Windows
            self.tabs.setCurrentIndex(0)
        from engine.capture import appaudio
        from engine.mic import voicesdk
        from soundboard.ui.window import mainwindow
        # the game in front's voice engine (linux/voicesdk.py): needs X11 / XWayland
        if getattr(self, "voice_watch", 0) is None and x11.available():
            self.voice_watch = voicesdk.Watcher()
            self._voice_timer.start(mainwindow.VOICE_POLL_MS)
        # Who's listening: the program recording what the board sends, from PipeWire's
        # links (linux/appaudio.recording_apps); upstream only on Windows
        if getattr(self, "listeners", 0) is None and appaudio.supported()[0]:
            self.listeners = voicesdk.Listeners()
            if not self._voice_timer.isActive():   # (a Wayland desktop: no game watcher)
                self._voice_timer.start(mainwindow.VOICE_POLL_MS)

    def _heard_device(self):
        """Straight into my mic: who records Onion Board's mic (Discord, games and
        browsers on Default do), and the cable's far end if there is one; upstream
        looks at the user's own mic, which carries the sounds only on Windows (here an
        app pinned to it hears the voice alone)."""
        if self.mw.cfg.route != "mic":
            return orig_heard_device(self)
        from engine.playback import engine as eng
        from soundboard.linux import directmic
        from engine.mic import directmic as dm
        e = self.mw.engine
        if e.main_stream is None or e.names.get("main") != dm.DEVICE:
            return None
        cables = [eng.virtual_mic_for(o) for o in eng.virtual_outputs()]
        return tuple(dict.fromkeys(d for d in (directmic.SOURCE_DESC, *cables) if d))

    def install_cable(self):
        mw = self.mw
        if vcable.install():
            mw.devctl.refresh_devices()
            mw.toast(_("✓ Made the virtual cable. In Discord or your game, pick “{device}” "
                       "as the microphone.", device=vcable.SOURCE_DESC), "ok")
        else:
            mw.toast(html.escape(failed_words()), "warn")

    def open_windows_mic(self):
        mw = self.mw
        if mw.cfg.route == "mic":   # Onion Board's own mic is the default already
            from soundboard.linux import directmic
            if directmic.ensure() and not directmic.by_hand():
                mw.toast(_("✓ “{device}” is your default microphone: restart the game.",
                           device=directmic.SOURCE_DESC), "ok")
            else:
                mw.toast(_("Couldn't make Onion Board's mic the default. Pick “{device}” as "
                           "the input in the system's Sound settings.",
                           device=directmic.SOURCE_DESC), "warn")
            return
        if vcable.make_default_mic():
            mw.toast(_("✓ “{device}” is now your default microphone: restart the game. To "
                       "undo, pick your own mic in the system's Sound settings.",
                       device=vcable.SOURCE_DESC), "ok")
        else:
            mw.toast(_("Couldn't change the default microphone. Pick “{device}” as the input "
                       "in the system's Sound settings.", device=vcable.SOURCE_DESC), "warn")

    # straight into my mic (linux/directmic.py): Onion Board's mic only exists while
    # the board runs and sends into it; the user's own mic is the default again once
    # it's another route, or the board quits (a crash: the mic's holder shell)
    orig_set_route = RouteControl.set_route
    orig_shutdown = cls.shutdown

    def set_route(self, *a, **k):
        orig_set_route(self, *a, **k)
        if self.mw.cfg.route != "mic":
            from soundboard.linux import directmic
            directmic.release()

    def shutdown(self):
        orig_shutdown(self)
        from soundboard.linux import directmic
        directmic.release()

    def _init_devices(self):
        """At start-up the outputs (what others hear, the headphones, the stream output,
        the cable beside the mic) open a moment after the window is up, not while it's
        built: the window's first show and paint are Qt work that holds Python's lock
        for up to ~100 ms at a time on a slow PC (software OpenGL), and an output
        stream's callback can't run until it's let go: 2-5 drop-outs at every start on
        the Fedora VM, the status line telling a new user to pick safer buffering. The
        mic opens at once (it fills its own cushion first)."""
        if _held is None:
            return orig_init_devices(self)
        e = self.mw.engine
        for n in _OUTPUT_SETTERS:   # this engine's calls only; the class's stay
            setattr(e, n, lambda name, _n=n: _held.append((_n, name)))
        try:
            orig_init_devices(self)
        finally:
            for n in _OUTPUT_SETTERS:
                e.__dict__.pop(n, None)

    orig_hotkeys_failed = HotkeyControl.on_hotkeys_failed

    def on_hotkeys_failed(self, results: dict[str, str]):
        """Upstream says why a key can never fire; on Linux the desktop may not let
        apps have hotkeys at all, or only while an X11 window is in front, or another
        program may already hold the key: say that instead. As upstream, each key's
        reason is said once, not at every register (a category shown, the overlay
        opened), and again once the key has worked in between or is set anew."""
        mw = self.mw
        said = self._failed_said
        # upstream's own reasons (and the keys that work again) stay upstream's to say
        orig_hotkeys_failed(self, {c: w for c, w in results.items()
                                   if w not in ("taken", "failed")})
        new = [c for c, w in results.items()
               if w in ("taken", "failed") and said.get(c) != w]
        why = getattr(mw.hotkeys, "why", "")
        words = hotkey_words(why)
        if why == "x11-only":   # (nothing fails: said once a session)
            told, mw._x11_only_told = getattr(mw, "_x11_only_told", False), True
            if not told:
                log.warning("keyboard hotkeys (%s): %s", why, new)
                mw.say(html.escape(words), "warn", key="hotkey")
                return   # (a key another program holds: said at the next register)
        said.update({c: results[c] for c in new})
        if words and why != "x11-only":
            if new:
                log.warning("keyboard hotkeys (%s): %s", why, new)
                mw.say(html.escape(words), "warn", key="hotkey")
            return
        taken = [c for c in new if results[c] == "taken"]
        if taken:
            from soundboard.features.settings.settings import pretty_key
            from soundboard.ui.kit.appearance import theme
            log.warning("hotkeys that couldn't be claimed: %s", taken)
            keys = html.escape(", ".join(pretty_key(c) for c in taken))
            words = _("Another program is already using {keys}, pick a different hotkey.",
                      keys=keys)
            mw.say(f"<span style='color:{theme.status('warn')}'>{words}</span>", "warn",
                   key="hotkey")

    HotkeyControl.on_hotkeys_failed = on_hotkeys_failed
    patch_devices(DeviceControl)
    cls.__init__ = __init__
    DeviceControl._init_devices = _init_devices
    AppSetupControl._heard_device = _heard_device
    RouteControl.set_route = set_route
    cls.shutdown = shutdown
    # upstream starts load_triggers' timer while the window is being built and the
    # splash's pump runs pending events before __init__ sets _shut_down: on a slow
    # PC the timer fired first (AttributeError at every start on the Fedora VM)
    cls._shut_down = False
    # ...and it never asks for attention (triggers brought over from Windows)
    _swap(cls, "_nudge_triggers", lambda self, index: None)
    # ...and + More tabs doesn't offer it
    from soundboard.ui.window.tabs.tabcontrol import TabControl
    orig_more_tabs = TabControl._more_tab_keys
    TabControl._more_tab_keys = lambda self: [k for k in orig_more_tabs(self) if k != "triggers"]
    # the app starting itself again (a new language, a reset): Windows' flags aren't for here
    from soundboard.linux import appstart
    from soundboard.ui.window import windowlife
    _swap(windowlife, "start_copy", appstart.start_copy)
    _swap(MicControl, "install_cable", install_cable)
    _swap(MicControl, "open_windows_mic", open_windows_mic)
    # upstream's "Windows isn't running the mic effect" (no sign of the effect after a
    # grace time: Not running + Repair, Voice only, a "not-running" mic report). Here
    # there's no effect: the engine plays into Onion Board Mic like any output, and a
    # failure to open it is the engine's own error. Seen on a working mic route
    _swap(MicControl, "_direct_not_running", lambda self: False)
    # "Starting…" after the set-up: Windows needs up to 20 s to load the effect; here the
    # mic works as soon as the engine has opened it
    cls.SETTLE_S = MIC_SETTLE_S
    # ...and it ends by the clock. Upstream's one redraw is a coarse timer, which can come
    # before the wait is over, and what redraws it after that is the effect running: here
    # the card stayed on "Starting…" with a working mic
    orig_health = MicControl._direct_health
    _swap(MicControl, "_direct_health", lambda self: (
        *orig_health(self), time.monotonic() < self.mw._settle_until))
    from soundboard.ui.window.notices.statuscontrol import StatusControl
    patch_by_hand(MicControl, StatusControl)
    from soundboard.linux import micreport, when_imported
    when_imported("soundboard.online.services.micreport", micreport.patch)
    when_imported("soundboard.features.voice.voicepanel",
                  lambda m: patch_speech_panel(m.SpeechPanel))
    when_imported("soundboard.features.sounds.overlays.overlaywindow",
                  lambda m: patch_overlay(m.OverlayWindow))
    when_imported("soundboard.features.apps.appspanel", lambda m: patch_apps_tab(m.AppsTab))
    when_imported("soundboard.features.setup.devices.micupdate", patch_shield)
    when_imported("soundboard.features.voice.effects.cleanmicpanel", patch_clean_mic)
    from soundboard.ui.window.ffmpegcontrol import FfmpegControl
    patch_ffmpeg(FfmpegControl)
    patch_maximized(cls)
    from soundboard.ui.window.tickcontrol import TickControl
    patch_tick(TickControl)


# A mic counts as your voice (the window's tick at full pace, TickControl._busy) only this
# far above its own noise. Upstream's fixed -34 dB (LEVEL_VOICE) took the hiss of a
# built-in mic (~-25 dB) for talking for as long as the window was open: 24
# ticks and meter repaints a second, about a third of the app's CPU on a slow ARM64
# device doing nothing. Talking is 15-30 dB over the room; a room's peaks wobble a few dB.
VOICE_OVER_FLOOR_DB = 10.0
# how fast the noise floor follows a room that gets louder (it drops at once)
FLOOR_RISE_DB_S = 3.0


def patch_tick(cls):
    """`cls` is TickControl: the mic is a voice only over its own noise floor
    (VOICE_OVER_FLOOR_DB). The room's level still moves the meters, at the quiet pace."""
    from soundboard.linux import engine as linux_engine
    orig_busy = cls._busy
    if getattr(orig_busy, "_over_floor", False):
        return

    def _busy(self, playing) -> bool:
        busy = orig_busy(self, playing)
        e = self.mw.engine
        lv = max(e.level_main, e.level_mic if e.mic_stream is not None else 0.0)
        now = time.monotonic()
        floor, at = self.__dict__.get("_mic_floor") or (lv, now)
        floor = min(lv, floor * 10 ** (FLOOR_RISE_DB_S * min(now - at, 1.0) / 20))
        self._mic_floor = (max(floor, 1e-6), now)
        # (with linux/engine.py's MIC_CLEANUP off: upstream's threshold, as its tests want)
        if (not linux_engine.MIC_CLEANUP or not self._tick_voice
                or lv > floor * 10 ** (VOICE_OVER_FLOOR_DB / 20)):
            return busy
        self._tick_voice = False   # the room, not you
        return False

    _busy._over_floor = True
    cls._busy = _busy


def pick_it_words() -> str:
    """Straight into my mic, and the system keeps another mic as the default: the one
    thing left to do (upstream's words for a cable, translated with it)."""
    from soundboard.i18n import _
    from soundboard.linux import directmic
    from soundboard.ui.kit.appearance import theme
    return _("<b>The only thing you set:</b> in Discord, your game or OBS, pick "
             "<b style='color:{colour}'>{device}</b> as the <b>microphone</b> / audio "
             "input.", colour=theme.status("ok"), device=directmic.SOURCE_DESC)


def patch_by_hand(mic_cls, status_cls):
    """The system kept another mic as the default (directmic.by_hand): the board sends
    into Onion Board Mic all the same, so the card is green and says to pick it, and the
    "Done" toast says that too, not that Discord hears it already."""
    from soundboard.linux import directmic
    orig_show = mic_cls._show_mic_status
    orig_flow = status_cls._update_flow

    def _show_mic_status(self, direct, state, settling, step):
        reason, button = orig_show(self, direct, state, settling, step)
        if state == "ok" and button is None and not self.mw._attaching and directmic.by_hand():
            reason = " ".join(filter(None, (pick_it_words(), reason)))
        return reason, button

    def _update_flow(self):
        mw = self.mw
        if not mw._attaching and directmic.news():
            from PySide6.QtWidgets import QApplication
            from soundboard.features.setup.wizard.setupwizard import SetupWizard
            from soundboard.online.services import micreport
            micreport.send(mw.cfg, "default-kept", mw.cfg.mic_device)
            mw._done_toast = None
            # (the setup guide's last page says it by itself: patch_setup_wizard)
            if mw.cfg.route == "mic" and not isinstance(QApplication.activeModalWidget(),
                                                        SetupWizard):
                mw.toast(pick_it_words(), "warn", ms=12000)
        return orig_flow(self)

    _swap(mic_cls, "_show_mic_status", _show_mic_status)
    _swap(status_cls, "_update_flow", _update_flow)


# how long after the window first shows a desktop's un-maximise counts as its own
MAX_SETTLE_S = 2.0
MIC_SETTLE_S = 3.0   # the Setup card's "Starting…" after Onion Board Mic is made


def patch_maximized(cls):
    """A window maximised when it closed opens maximised again. GNOME (X11) maps it
    maximised, then a moment later sets it back to normal by itself: the app saw that
    as the user's choice, saved it, and every start came up small. For MAX_SETTLE_S
    after the first show, an un-maximise nobody asked for is undone and not saved."""
    import time
    from PySide6.QtCore import QEvent, QTimer
    orig_show = cls.showEvent
    orig_change = cls.changeEvent

    def showEvent(self, ev):
        if not hasattr(self, "_max_settle_until"):
            keep = bool(getattr(getattr(self, "cfg", None), "window_maximized", False))
            self._max_settle_until = time.monotonic() + MAX_SETTLE_S if keep else 0.0
        orig_show(self, ev)

    def changeEvent(self, ev):
        orig_change(self, ev)
        if (ev.type() == QEvent.Type.WindowStateChange
                and time.monotonic() < getattr(self, "_max_settle_until", 0.0)
                and self.isVisible() and not self.isMinimized() and not self.isMaximized()
                and not self.isFullScreen()):
            self.cfg.window_maximized = True   # the desktop's doing, not the user's
            QTimer.singleShot(0, self, self.showMaximized)

    _swap(cls, "showEvent", showEvent)
    _swap(cls, "changeEvent", changeEvent)


def patch_autoscroll(module):
    """The wheel pressed in a text box you can type in pastes what's selected, as in every
    Linux program: it never starts scrolling the page the box is on."""
    from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QTextEdit
    orig = module._area_at

    def _area_at(window, at):
        w = window.childAt(at)
        for box in (w, w.parentWidget() if w is not None else None):   # (a viewport's box)
            if isinstance(box, (QLineEdit, QTextEdit, QPlainTextEdit)) and box.isEnabled() \
                    and not box.isReadOnly():
                return None
        return orig(window, at)

    module._area_at = _area_at


def patch_number_keys(cls):
    """Play by number on Wayland. The number ends when the held key comes up, which only an
    X server tells: with a Wayland window in front it takes Alt for up all along, and #56
    played #5, then #6. The desktop says only that a digit was pressed, so there the
    number ends once no more digits come (NUMBER_WAIT_S)."""
    import time
    orig_digit, orig_look = cls.digit, cls._look

    def digit(self, action: str):
        self._digit_at = time.monotonic()
        orig_digit(self, action)

    def _look(self):
        ask = getattr(self.mw.hotkeys, "by_portal", None)   # (upstream's tests have none)
        if ask is None or not ask():
            orig_look(self)
        elif time.monotonic() - self._digit_at >= NUMBER_WAIT_S:
            self._watch.stop()
            typed, self._typed = self._typed, ""
            if self.mw.cfg.number_keys and self.mw.hkctl.hotkeys_on:
                self.play(typed)

    cls._digit_at = 0.0
    _swap(cls, "digit", digit)
    _swap(cls, "_look", _look)


def patch_whats_new(module):
    """The notes without their rows about Windows' own sound: 2.17.0's two (that and
    Voicemeeter), and 2.18.0's mic effect that repairs itself."""
    from dataclasses import replace
    orig = module.recent

    def recent():
        windows = {"2.17.0": (_("Straight into my mic works on more mics"),
                              _("Check your Send to")),
                   "2.18.0": (_("Your mic fixes itself after updates"),)}
        notes = []
        for n in orig():
            if n.version in windows:
                n = replace(n, items=tuple(i for i in n.items
                                           if i[1] not in windows[n.version]))
            if n.version == "2.17.0":
                n = replace(n, headline=_("New player and mixer"))
            notes.append(n)
        return tuple(notes)

    module.recent = recent


def patch_shield(module):
    """The set-up button has the mic on it, not Windows' admin shield: making Onion
    Board's mic asks for no permission."""
    from soundboard.ui.kit.visuals import icons
    _swap(module, "_shield", lambda btn: icons.set_icon(btn, "mic", "on_accent"))


def patch_ffmpeg(cls):
    """FFmpeg comes from the distribution (linux/ffmpegget.py): nothing to get, whatever
    the network or the download switch say. The bar says what to install, and its button
    looks again. No try by itself at each start (a "Getting FFmpeg" flash, then a toast)."""
    from soundboard.i18n import _
    from soundboard.linux import ffmpegget as lffmpeg
    from soundboard.online.tools import ffmpegget
    from soundboard.ui.kit import busy, worker
    orig_show_bar = cls.show_bar
    orig_on_answer = cls.on_answer

    def fix_clicked(self, btn, force: bool = False):
        if self.checking or busy.is_busy(btn):
            return
        self.checking = True
        self._asked = busy.hold(btn, _("Checking…"))
        worker.run(lambda: (ffmpegget.check(), None), self.mw.bridge.ffmpeg, "ffmpeg-check",
                   error=(None, None), owner=self.mw)

    def on_answer(self, h, err):
        orig_on_answer(self, h, err)
        release = getattr(self, "_asked", None)
        if release is None:
            return
        self._asked = None
        release(None)
        if h is not None and h.state == ffmpegget.OK:
            self.not_now = False
            self.mw.toast(html.escape(_("FFmpeg works now (version {version}).",
                                        version=h.version) if h.version
                                      else _("FFmpeg works now.")), "ok")
        else:
            self.mw.toast(html.escape(lffmpeg.install_words()), "warn", 8000)

    def show_bar(self):
        orig_show_bar(self)
        h = self.health
        if not self.bar.isHidden() and h is not None:
            self.bar.set_text(_("FFmpeg is missing, so M4A, AAC and video files won't play and "
                                "videos can't be saved.") if h.state == ffmpegget.MISSING else
                              _("FFmpeg won't start ({error}), so M4A, AAC and video files "
                                "won't play and videos can't be saved.",
                                error=h.why or _("no reason given")),
                              lffmpeg.install_words())
            self.fix_btn.setText(_("Check again"))

    cls.may_get = lambda self: False
    cls.fix_clicked = fix_clicked
    cls.on_answer = on_answer
    cls.show_bar = show_bar


def patch_apps_tab(cls):
    """With no PipeWire (plain PulseAudio) no list of programs ever comes, so the Apps
    tab's first open waited out the whole READY_MAX_S (10 s) behind its circle before
    showing the tab and its "needs PipeWire" note; and a tab switched off meanwhile
    kept being made for those 10 s. It comes on as soon as it's made there."""
    orig_prepare = cls.prepare

    def prepare(self, size):
        from engine.capture import appaudio
        if appaudio.supported()[0]:
            yield from orig_prepare(self, size)
            return
        self.resize(size)
        self.start()
        yield

    cls.prepare = prepare


def patch_overlay(cls):
    """"The one the game is on" follows the game on X11 too: upstream asks only on
    Windows; linux/keys.py's foreground_monitor_info finds the window in front. On
    Wayland its keys come from its own window (patch_overlay_keys)."""
    patch_overlay_keys(cls)
    orig_screen = cls._screen

    def _screen(self):
        from PySide6.QtGui import QGuiApplication
        from soundboard.control.hotkeys import winkeys
        from soundboard.features.sounds.overlays import overlaywindow as overlay
        if self.ov.look(self.view).monitor == overlay.MONITOR_GAME \
                and QGuiApplication.platformName() == "xcb":
            name, rect = winkeys.foreground_monitor_info()
            sc = overlay.pick_screen(QGuiApplication.screens(), name, rect)
            if sc is not None:
                return sc
        return orig_screen(self)

    cls._screen = _screen
    from soundboard.features.sounds.overlays.overlay import Overlay
    patch_overlay_preview(Overlay)
    patch_overlay_hold(Overlay)


def patch_overlay_keys(cls):
    """A Wayland desktop gives the overlay's window the keyboard when it opens (Qt's "does
    not accept focus" means nothing there), so it reads its keys itself: claimed as global
    hotkeys, the desktop asks the user about them (GNOME 50: each time it opens)."""
    from PySide6.QtCore import QEvent, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from soundboard.control.hotkeys import winkeys
    orig_present, orig_change = cls.present, cls.changeEvent
    held = ((Qt.KeyboardModifier.ControlModifier, winkeys.MOD_CONTROL),
            (Qt.KeyboardModifier.AltModifier, winkeys.MOD_ALT),
            (Qt.KeyboardModifier.ShiftModifier, winkeys.MOD_SHIFT),
            (Qt.KeyboardModifier.MetaModifier, winkeys.MOD_WIN))

    def present(self, *a, **k):
        if not self.isVisible():   # (else it's open already, or still fading out)
            self._had_keyboard = False
            self._opened += 1
        if self.ov.is_open and QGuiApplication.platformName() == "wayland":
            QTimer.singleShot(KEYBOARD_MS, self, lambda n=self._opened: check(self, n))
        orig_present(self, *a, **k)

    def check(self, opened: int):   # (not for an opening that's over: it was reopened)
        if self.ov.is_open and opened == self._opened and not self._had_keyboard:
            if self.ov.held_by_key():
                self.ov.cant_hold()
            else:
                self.ov.host.hotkeys.window_deaf()

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange:
            if self.isActiveWindow():
                self._had_keyboard = True
            if self.ov.held_by_key():
                QTimer.singleShot(SETTLE_MS, self, lambda: settled(self))
        orig_change(self, e)

    def settled(self):
        """Hold mode, and the window just got the keyboard or lost it."""
        ov = self.ov
        if not ov.held_by_key():
            return
        key = ov.view_key(ov.view)
        if not self.isActiveWindow():
            if self._had_keyboard:   # nobody may say when the key comes up now
                ov.close()
            return
        now = QGuiApplication.queryKeyboardModifiers()
        if any(bit & winkeys.parse(key)[0] and not now & m for m, bit in held):
            # a quick tap, over before the window had the keyboard
            ov.host.hotkeys.let_go(key)
            ov.close()

    def key(self, e, down: bool):
        mods = sum(bit for m, bit in held if e.modifiers() & m)
        if not e.isAutoRepeat():
            self.ov.host.hotkeys.window_key(mods, winkeys.event_vk(e), down)

    cls._had_keyboard, cls._opened = False, 0
    cls.present, cls.changeEvent = present, changeEvent
    cls.keyPressEvent = lambda self, e: key(self, e, True)
    cls.keyReleaseEvent = lambda self, e: key(self, e, False)


def patch_overlay_hold(cls):
    """Hold mode with the portal's hotkeys. Upstream looks at the key itself, which on
    Wayland the X server takes for up: the overlay closed at once, its key still held
    (GNOME 50, Plasma 6). Here it's the desktop that says the key came up. GNOME doesn't when
    Ctrl or Alt comes up first, so the overlay's window looks too (patch_overlay_keys):
    hold mode needs the keyboard there, and closes without it rather than stay open."""
    orig_poll = cls._poll_hold

    def holding(self) -> bool | None:
        """Is the view's key down? None: the portal doesn't know it."""
        hotkeys = getattr(self.host, "hotkeys", None)   # (upstream's tests have none)
        ask = getattr(hotkeys, "holding", None)
        return ask(self.view_key(self.view)) if ask is not None else None

    def _poll_hold(self):
        held = holding(self)
        if held is None:
            orig_poll(self)
        elif not held:
            self.close()

    def held_by_key(self) -> bool:
        """Open for as long as a key of the portal's is down?"""
        return self.is_open and self._hold.isActive() and holding(self) is not None

    def cant_hold(self):
        """The desktop left the keyboard with the game: the overlay's keys go there, and
        asking the desktop for them would be a question at each hold (GNOME)."""
        self.close()
        log.info("the overlay didn't get the keyboard: it can't be held open here")
        if not self._told_no_hold:
            self._told_no_hold = True
            self.host.toast(html.escape(_(
                "Your desktop doesn't let the overlay read the keyboard, so holding its key "
                "can't keep it open. In the overlay's settings, pick “{choice}”.",
                choice=dict(MODES)["toggle"])), "warn", 0, key="overlay-hold")

    from soundboard.features.sounds.overlays.overlaysettings import MODES
    cls._told_no_hold = False
    cls.held_by_key, cls.cant_hold = held_by_key, cant_hold
    _swap(cls, "_poll_hold", _poll_hold)


def patch_overlay_preview(cls):
    """Show preview lets clicks through to what's under it while it's up (it's only
    to look at); upstream does that with a Windows window style. Here it's Qt's own
    flag on the window: an empty input shape on X11, an empty input region on
    Wayland."""
    orig = cls._set_previewing

    def _set_previewing(self, on: bool):
        from PySide6.QtCore import Qt
        orig(self, on)
        w = self._window
        h = w.windowHandle() if w is not None else None
        if h is not None:
            h.setFlag(Qt.WindowTransparentForInput, self._previewing)

    cls._set_previewing = _set_previewing


def patch_speech_panel(cls):
    """The Voice tab's translation box: when the voice for a language is missing,
    Windows offers an Install button (Windows Update) and a Windows settings button.
    eSpeak's voices come with the distribution's package: say so, keep Reload."""
    orig_refresh = cls._refresh_translation

    def _refresh_translation(self):
        orig_refresh(self)
        i = self.installs   # (the install buttons moved there: ui/voice/speechinstall.py)
        if i.b_voice_install.isHidden():
            return
        i.b_voice_install.hide()
        i.b_voices.hide()
        self.lbl_tr.setText(_(
            "\u26a0 There's no {language} voice here yet, so {language} can't be spoken "
            "properly. Install espeak-ng from your distribution's software app or package "
            "manager (or put a Piper voice in your voices folder), then press Reload voices.",
            language=langnames.of(self._lang())))

    cls._refresh_translation = _refresh_translation

    # the Say bar's "Read by: {voice}" while the voice list loads (or speech isn't
    # working) names upstream's "Windows default": inside a sentence, which the
    # wording's whole-text match (linux/wording.py WHOLE) doesn't reach
    orig_reader = cls.reader_name
    _swap(cls, "reader_name", lambda self: wording.linux(orig_reader(self)))


def patch_setup_wizard(cls):
    orig_recheck = cls.recheck_cable

    def recheck_cable(self, rescan: bool = True):
        orig_recheck(self, rescan)
        # nothing is downloaded: the switch for setup downloads doesn't apply
        self.btn_cable.setEnabled(True)
        self.btn_cable.setToolTip("")
        from soundboard.i18n import _
        if self.btn_cable.text().startswith("⬇") or self.btn_cable.text() == _("Install the cable"):
            self.btn_cable.setText(make_words())
        self.btn_restart.hide()   # never needed on Linux
        # Offline mode: upstream hides the button (the installer is a download) and says
        # to use the mic instead; here it makes the cable with no network at all
        from soundboard.online.network import net
        if (net.offline() and self.win.cfg.route == "cable" and self._proc is None
                and not self.cable_ok()):
            self.btn_cable.setText(make_words())
            self.btn_cable.show()
            self.btn_recheck.hide()
            self.cable_status.setText(_("<b style='color:{colour}'>Only you can hear your sounds "
                                        "so far.</b> Install the driver on your mic, or the "
                                        "free virtual cable.", colour=_bad_colour()))

    def install_cable(self):
        # on the mic route this is "Use the virtual cable instead", as upstream's
        if self.win.cfg.route == "mic" and self.cable_ok():   # there already: just switch
            self._pick_route("cable")
            return
        if self.win.cfg.route == "mic":
            self.win.routectl.set_route("cable")
        if vcable.install():
            self.recheck_cable(rescan=True)
        else:
            from soundboard.features.setup.wizard.setupwizard import _bad
            self.cable_status.setText(f"<span style='color:{_bad()}'>"
                                      f"{html.escape(failed_words())}</span>")

    orig_fill_direct = cls._fill_direct

    def _fill_direct(self):
        orig_fill_direct(self)
        from engine.mic import directmic as dm
        from soundboard.linux import directmic
        if directmic.by_hand() and dm.works(dm.status(self.win.cfg.mic_device)):
            # the system kept another mic as the default: this one has to be picked
            from soundboard.features.setup.wizard.wizardkit import _ok
            from soundboard.i18n import _
            self.discord_text.setText(
                _("Onion Board now sends your voice and sounds into a new microphone called:<p "
                  "style='font-size:15pt; font-weight:800; color:{colour}'>{device}</p>Pick it as "
                  "your mic in Discord and in your games.", colour=_ok(),
                  device=directmic.SOURCE_DESC))

    def devices_changed(self):
        """Speakers or a mic plugged in or out with the guide open: its first step again,
        with the devices there now."""
        i, stack, cfg = self.dev_index, self.stack, self.win.cfg
        old, send = stack.widget(i), self.chk_send.isChecked()
        heard = (self._tile_mic(), self._mic_peak_seen)
        page = self._page_devices()
        page.layout().setContentsMargins(0, 0, 0, 0)
        self.chk_send.setChecked(send)
        if heard[0] and heard[0] == cfg.mic_device:   # only the speakers changed
            self._mic_peak_seen = heard[1]
        here = stack.currentIndex() == i
        old.hide()   # (before the new one shows: both at once grew the window)
        stack._lay.replaceWidget(old, page)
        stack._pages[i] = page
        page.setVisible(here)
        old.deleteLater()
        if here:
            self.go(i)   # sized to it
        else:
            self._update_next()

    def _tile_mic(self) -> str | None:
        tile = self.mic_group.checkedButton()
        return tile.property("device") if tile is not None else None

    for part in ("_page_devices", "_update_next", "go"):
        if not hasattr(cls, part):
            raise AttributeError(f"linux/ui.py calls SetupWizard.{part}: gone upstream?")
    cls.devices_changed, cls._tile_mic = devices_changed, _tile_mic
    _swap(cls, "_fill_direct", _fill_direct)
    _swap(cls, "recheck_cable", recheck_cable)
    _swap(cls, "install_cable", install_cable)
    # Windows' RunOnce entry that reopens the guide after the cable's restart: no
    # restart here, and no registry
    from soundboard.features.setup.wizard import cablestep
    if not hasattr(cablestep, "resume_after_restart"):
        raise AttributeError("linux/ui.py replaces cablestep.resume_after_restart: gone upstream?")
    cablestep.resume_after_restart = lambda on: None
    # the guide's "Your tabs" switches: no Triggers (hidden: patch_main_window)
    from soundboard.features.setup.wizard import lookstep
    lookstep.OPTIONAL_TABS = tuple(k for k in lookstep.OPTIONAL_TABS if k != "triggers")
    # the guide's Discord check looks for Discord by its program's name: no .exe here
    from soundboard.features.setup.guides import chatguide
    chatguide.DISCORD_EXES = (*chatguide.DISCORD_EXES, "discord", "discordptb", "discordcanary",
                              "discorddevelopment")


def _bad_colour() -> str:
    from soundboard.features.setup.wizard.setupwizard import _bad
    return _bad()


def patch_clean_mic(module):
    """Clean mic has no Strong: its download is DeepFilterNet's Windows plugin (50 MB that
    Linux can't load). Strong and the presets that need it are hidden, as offline before
    it's downloaded, and settings that came from Windows with it on go to Normal."""
    cls = module.CleanMicPanel
    orig_show, orig_follow = cls._show, cls.follow_offline

    def _show(self):
        if self.s["strength"] == "strong":
            self.s["strength"] = "normal"
        orig_show(self)

    def follow_offline(self):
        orig_follow(self)
        needs = [b for key, b in self.settings.b_preset.items()
                 if module.cleanmic.PRESETS[key].get("strength") == "strong"]
        for b in (self.b_strength["strong"], *needs):
            b.setProperty("no_search", True)
            b.hide()

    cls._show, cls.follow_offline = _show, follow_offline


def _hide_card(card):
    """Hide a Settings card for good: its search passes one marked route_hid over, as if
    it weren't there (a card only hidden still counted as found, and an advanced one
    came back)."""
    card.setProperty("route_hid", True)
    card.hide()


def patch_gamepad(cls):
    """`cls` is PadWatch: Settings' gamepad cards and rows never show, a search for them
    either. No gamepad is read on Linux yet (hotkeys/pads._NoPads)."""
    _swap(cls, "_show", lambda self, part: _hide_card(part) if qt_valid(part) else None)


def _hide_option(box):
    """Hide a Settings checkbox and its explanation (the next widget in its layout)."""
    def find(layout):
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item.widget() is box:
                return layout, i
            if item.layout() is not None and (hit := find(item.layout())):
                return hit
        return None
    parent = box.parentWidget()
    hit = find(parent.layout()) if parent is not None and parent.layout() else None
    box.hide()
    if hit:
        layout, i = hit
        nxt = layout.itemAt(i + 1)
        if nxt is not None and nxt.widget() is not None:
            nxt.widget().hide()


def patch_settings(cls):
    """Privacy & security: no "Virtual cable download" switch, the app makes its own
    cable and downloads nothing for it. Add-ons & help: no Onion Watch row (there's
    no Triggers tab on Linux). Audio: no "Don't ask for admin each time" (the helper is
    Windows': linux/michelper.py). About: a card thanking the Linux beta
    testers by name (linux/testers.py). `cls` is SettingsDialog; its pages get the patches."""
    from soundboard.features.settings.addons import AddonsPage
    from soundboard.features.settings.help import HelpPage
    from soundboard.features.settings.keys import KeysPage
    from soundboard.features.settings.privacy import PrivacyPage
    from soundboard.features.setup.devices.audiorecovery import RecoveryCard

    from soundboard.features.sounds.overlays.overlaypad import PadWatch
    patch_gamepad(PadWatch)
    from soundboard.linux import testers
    testers.patch_about(HelpPage)   # About: the Linux beta testers, by name
    orig_tabs = cls._tabs

    def _tabs(self):   # Tabs: no switch for Triggers (hidden: patch_main_window)
        w = orig_tabs(self)
        _hide_option(self.tab_boxes["triggers"])
        return w

    cls._tabs = _tabs
    orig_card_init = RecoveryCard.__init__

    def card_init(self, *a, **k):
        orig_card_init(self, *a, **k)
        self.helper.hide()
        self.helper_hint.hide()

    RecoveryCard.__init__ = card_init
    orig_switches = PrivacyPage._switches_card

    def _switches_card(self, *a, **k):
        card = orig_switches(self, *a, **k)
        for key in ("setup_downloads", "ffmpeg_download"):   # (both from the system or made here)
            if (box := self.dlg.net_boxes.get(key)) is not None:
                _hide_option(box)
        return card

    PrivacyPage._switches_card = _switches_card
    orig_ffmpeg_sync = PrivacyPage._ffmpeg_sync

    def _ffmpeg_sync(self):
        """Updates' FFmpeg row: it comes from the distribution, so what to install, and
        a button that looks again; upstream's offers a download."""
        orig_ffmpeg_sync(self)
        button = getattr(self.dlg, "btn_ffmpeg", None)
        if button is None:
            return
        from soundboard.i18n import _
        from soundboard.linux import ffmpegget as lffmpeg
        from soundboard.online.tools import ffmpegget
        from soundboard.ui.kit import busy
        from soundboard.ui.kit.visuals import icons
        h = ffmpegget.last()
        if h is None:
            note = ""   # (being checked: the answer comes back here)
        elif h.state == ffmpegget.OK:
            note = _("M4A, AAC and video files play, and videos can be saved. Your distribution "
                     "keeps FFmpeg up to date.")
        elif h.state == ffmpegget.MISSING:
            note = " ".join((_("M4A, AAC and video files need FFmpeg."), lffmpeg.install_words()))
        else:
            note = _("It's installed but won't start ({error}), so M4A, AAC and video files "
                     "won't play. Install ffmpeg again from your distribution's software app "
                     "or package manager, then press Check again.",
                     error=h.why or _("no reason given"))
        self.dlg.ff_note.setText(note)
        if not busy.is_busy(button):
            button.setText(_("Check again"))
            button.setToolTip("")
            icons.set_icon(button, "reload")

    PrivacyPage._ffmpeg_sync = _ffmpeg_sync
    orig_tools = PrivacyPage._tools_card

    def _tools_card(self):
        """Updates' Helper programs: FFmpeg is the distribution's, so it doesn't update
        with the app as upstream's card says."""
        card = orig_tools(self)
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel

        from soundboard.i18n import _
        hint = card.findChild(QLabel, "hint", Qt.FindChildOption.FindDirectChildrenOnly)
        if hint is not None:
            hint.setText(_("The programs the app uses to download and play sounds. Your "
                           "distribution keeps FFmpeg up to date. The others update with the "
                           "app, to the exact versions it was tested with. Only yt-dlp can "
                           "update sooner, if you let it."))
        return card

    PrivacyPage._tools_card = _tools_card
    cls = AddonsPage
    orig_watch = cls._watch_block

    def _watch_block(self, grid):   # the Triggers tab's, hidden (patch_main_window)
        """Onion Watch's row goes into a grid nobody sees (upstream keeps refreshing its
        labels and buttons), and a search doesn't find it. Onion Pocket's row stays: the
        whole card hidden left a blank page, with no way to update or remove Pocket."""
        from PySide6.QtWidgets import QWidget
        unseen = type(grid)(grid.max_cols)
        unseen.setParent(grid)
        unseen.hide()
        orig_watch(self, unseen)
        for w in unseen.findChildren(QWidget):
            w.setProperty("no_search", True)

    cls._watch_block = _watch_block
    cls = KeysPage
    orig_hotkeys = cls._hotkeys

    def _hotkeys(self):
        """Hotkeys: when the desktop doesn't let them work everywhere, say so on top
        (the status line's note is soon replaced by the next message)."""
        w = orig_hotkeys(self)
        from PySide6.QtWidgets import QCheckBox
        for box in w.findChildren(QCheckBox):   # "Keys in games": a grab always takes it
            if _games_get_the_key(box):
                card = box
                while card is not None and card.objectName() != "setcard":
                    card = card.parentWidget()
                _hide_card(card or box)
        words = hotkey_words(getattr(getattr(self.mw, "hotkeys", None), "why", ""))
        if words:
            from PySide6.QtWidgets import QLabel

            from soundboard.ui.kit.appearance import theme
            note = QLabel(words)
            note.setObjectName("hotkeyslimit")
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {theme.status('warn')};")
            note.setContentsMargins(14, 0, 14, 0)   # in line with the cards' text
            w.layout().insertWidget(0, note)
        return w

    cls._hotkeys = _hotkeys
