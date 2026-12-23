"""Linux side of soundboard.audio.engine: the device lists are the sound server's
(soundboard.linux.audio), and streams on them open through PortAudio's "pulse"
(or "pipewire") device (`sd` here replaces the engine's sounddevice). find_device, virtual_outputs
and virtual_mic_for are built on list_devices, so they need no Linux version."""
from __future__ import annotations

import logging
import sys
import threading
import time

from soundboard.linux import audio

log = logging.getLogger(__name__)

__all__ = ["sd", "list_devices", "default_device_name", "list_name", "rescan"]

sd = audio.sd
list_devices = audio.list_devices
default_device_name = audio.default_device_name
list_name = audio.list_name


def rescan() -> bool:
    """Re-read the sound server's devices (one was plugged in) and restart PortAudio,
    as the Windows version does. Kills open streams: reopen after."""
    import sounddevice
    from engine.playback.engineparts import DEVICES
    audio.refresh()
    with DEVICES:   # (nothing opens a stream while PortAudio's list is being freed)
        try:
            sounddevice._terminate()
            sounddevice._initialize()
            return True
        except Exception:  # noqa: BLE001
            log.exception("device rescan failed")
            try:
                sounddevice._initialize()
            except Exception:  # noqa: BLE001
                pass
            return False


# ------------------------------------------------------------------ unplugged devices
GONE_POLL_S = 2.0   # how often the sound server is asked, when nothing tells us of changes
WATCH_RETRY_S = 30.0   # how often a watcher that ended (sound server restart) is restarted
_STREAMS = (("main", "main_stream", "output"), ("mon", "mon_stream", "output"),
            ("obs", "obs_stream", "output"), ("mic", "mic_stream", "input"))


def _device(name: str, kind: str) -> audio.Device | None:
    from engine.mic import directmic
    if name == directmic.DEVICE and kind == "output":   # straight into my mic: its sink
        return next((d for d in audio.devices() if d.pulse == directmic.SINK), None)
    return next((d for d in audio.devices() if d.name == name and d.kind == kind), None)


# PulseAudio gives a new stream on a null sink (the virtual cable is one) a few
# callbacks, then none for 1.6-2 s before it runs (PulseAudio 17, WSLg's and a
# plain one alike; PipeWire and sound cards start at once). The watchdog's STALL_S
# (1.5 s) took that for a dead stream and reopened it, which started the wait over:
# the cable never carried a sound. A stream gets this long from its opening first.
START_S = 3.0
_SETTERS = (("main", "set_main_device"), ("mon", "set_mon_device"),
            ("mic", "set_mic_device"), ("obs", "set_obs_device"))
# The mic's ring (mic -> what others hear) lives in the native engine now: its Linux
# cushion (30 ms, growing to 60, for the sound server's 21 ms quantum) is set there
# (engine/native/engine/obengine.cpp, ring_setup). The same numbers, for the tests:
MIC_PREFILL_S, MIC_GROW_TO_S, MIC_MAX_S = 0.03, 0.06, 0.12


# The native engine's outputs (engine/native/engine: miniaudio, through PulseAudio's API on
# PipeWire) ask for one block of buffering, and the sound server runs the whole graph at
# a quarter of it: Windows' 10 ms block was a 128-frame (2.7 ms) quantum, which a busy PC
# can't keep fed. With every CPU busy (a game running) a 20 s pad came out with ~100
# clicks and 0.15-0.4 s of it skipped, on the speakers and on the mic others hear alike.
# 40 ms (a 480-frame quantum, as the PortAudio streams' PIPEWIRE_LATENCY) plays it
# through with a handful.
NATIVE_PERIOD_MS = 40


# Windows' mic drivers take the DC and the rumble out of a mic; ALSA hands some cards'
# built-in mics over raw (found on an ARM64 Linux PC with PipeWire: an offset, a sub-25 Hz
# rumble louder than the room and a 50 Hz hum). The rumble then counted as your voice:
# the leveler turned it (and the hum) up ~10 dB and the voice was a small part of what
# was sent. So the mic is high-passed as it comes in, before the meter and everything
# after it, as voice chats do (Discord's is about this steep, a little higher).
MIC_HIGHPASS_HZ = 80.0
MIC_HIGHPASS_ORDER = 4
# the high-pass and the leveler's floor below (False: the mic as upstream takes it in;
# upstream's own tests run with it off, tests/platform_hooks.py)
MIC_CLEANUP = True

# The mic's block when the engine has none of its own (block_s 0, Lite mode off): 10 ms,
# what Windows' drivers give. Left to the driver, ALSA's PipeWire/Pulse plugin hands the
# mic over every ~2.7 ms, ~375 callbacks a second, each paying the same fixed Python cost
# (the GIL, the high-pass, the leveler, the native engine's calls) for a few samples: 9%
# of a fast PC's core while the app sat idle on a page. At 10 ms it's 100 a second. The
# sound server's own quantum (~21 ms) and the mic ring's 30 ms cushion are bigger, so
# this adds nothing you can hear. (0: the driver's, as upstream; its tests use that.)
MIC_BLOCK_S = 0.01


class MicHighpass:
    """MIC_HIGHPASS_HZ's high-pass over the mic's blocks (frames, channels), its memory
    carried from block to block; a new rate or channel count starts it over.

    It runs ~100 times a second for as long as the mic is open, so a block costs only
    a copy in, the C++ filter and a copy out: the plan, the state and the in / out
    buffers (and their addresses) are made once, not per block. dsp.SosRun looked the
    plan up by its coefficients' bytes, copied the state and read five arrays'
    `.ctypes` every block: on a slow ARM64 device that was half the mic thread's work."""

    def __init__(self):
        self._key: tuple[int, int, int] | None = None
        self._plan = None

    def process(self, x, rate: int):
        import numpy as np
        from engine.dsp import dsp, nativedsp
        n = len(x)
        if not n:
            return x
        m = x.shape[1]
        key = (int(rate), m, n)
        if key != self._key:
            if self._key is None or self._key[:2] != key[:2]:   # a new rate / channels
                sos = np.atleast_2d(dsp.butter(MIC_HIGHPASS_ORDER, MIC_HIGHPASS_HZ, "high",
                                               fs=key[0]))
                self._plan = dsp._plan("sos", (sos,), np.dtype(np.float32))
                self._s = np.zeros((1, m, self._plan.S))   # float64, moved on in place
            self._key = key   # (a new block size only needs new buffers)
            self._x = np.empty((m, n), np.float32)
            self._y = np.empty((1, m, n), np.float32)
            self._at = (self._x.ctypes.data, self._y.ctypes.data, self._s.ctypes.data)
        p = self._plan
        assert p is not None
        np.copyto(self._x, x.T, casting="unsafe")
        xa, ya, sa = self._at
        nativedsp.check(nativedsp.HOLD.ob_sos(p.at, p.F, p.sections, xa, ya, 4, m, n, sa))
        return self._y[0].T.copy()   # (frames, channels), C order: a block of its own


def seeded_leveler(base):
    """sendfx.VoiceLeveler whose noise floor starts at the first block's level, as the
    Ducker's does. From its fixed -60 dB the floor rises 3 dB a second, so a mic whose
    quiet room is ~-35 dB (a built-in one: hiss and a hum) counted as talking for the
    first ~8 s: the gain went up to MAX_UP_DB and then held there between words, the
    room's hiss and hum sent 15 dB louder than the mic hears them."""

    class SeededLeveler(base):
        _seeded = False

        def process(self, x):
            import numpy as np
            if not self._seeded and len(x) and MIC_CLEANUP:
                self._seeded = True
                p = float(np.mean(np.square(x, dtype=np.float64)))
                self.floor_db = 10.0 * np.log10(p + 1e-12)
            return super().process(x)

    SeededLeveler.__name__ = SeededLeveler.__qualname__ = base.__name__
    return SeededLeveler


def patch_engine(cls):
    """check_streams (the watchdog, about once a second on the UI thread) also closes a
    stream whose device has gone from the sound server, saying so as Windows does
    ("device not found"); the watchdog's retry reopens it there once it's back. The
    sound server is asked on a thread when audio.watch says a device came or went
    (every GONE_POLL_S without a watcher: asking every time stalled every stream for
    ~20 ms on PulseAudio). And a stream opened less than START_S ago isn't stalled
    yet."""
    orig = cls.check_streams

    for key, setter in _SETTERS:
        def opened(self, *a, _set=getattr(cls, setter), _key=key, **k):
            self.__dict__.setdefault("_opened_at", {})[_key] = time.monotonic()
            return _set(self, *a, **k)
        setattr(cls, setter, opened)

    def check_streams(self):
        now = time.monotonic()
        for key, at in self.__dict__.get("_opened_at", {}).items():
            if now - at < START_S:   # starting: the callbacks' own times can only be newer
                self._last_cb[key] = max(self._last_cb[key], now)
        touched = orig(self)
        st = self.__dict__.setdefault("_gone_poll", {"next": 0.0, "busy": False,
                                                     "present": None, "at": 0.0,
                                                     "gen": None, "watch_try": 0.0})
        now = time.monotonic()
        streams_open = any(getattr(self, attr) is not None for _k, attr, _kind in _STREAMS)
        watch = audio.watch
        if streams_open and not watch.alive and now >= st["watch_try"]:
            st["watch_try"] = now + WATCH_RETRY_S
            watch.start()
        found, st["present"] = st["present"], None
        if found is not None:
            from soundboard.core.diagnostics import errors
            for key, attr, kind in _STREAMS:
                name = self.names.get(key)
                dev = _device(name, kind) if name and getattr(self, attr) is not None \
                    else None
                # (a stream opened since the server was asked is newer than its answer)
                if dev is not None and dev.pulse not in found \
                        and self._last_try[key] <= st["at"]:
                    log.warning("%s device was unplugged: %s", key, name)
                    self._close(attr)
                    self.errors[key] = errors.plain(RuntimeError(f"device not found: {name}"))
                    self._last_try[key] = now
                    touched.append(key)
        due = st["gen"] != watch.generation if watch.alive else now >= st["next"]
        if not st["busy"] and streams_open and due:
            st["busy"], st["next"], st["at"] = True, now + GONE_POLL_S, now
            st["gen"] = watch.generation

            def ask():
                try:
                    st["present"] = audio.present()
                finally:
                    st["busy"] = False
            threading.Thread(target=ask, daemon=True, name="audio-present").start()
        return list(dict.fromkeys(touched))

    cls.check_streams = check_streams
    orig_mic = cls._mic

    def _mic(self, indata, direct: bool = False):
        """The mic's way in starts with MIC_HIGHPASS_HZ's high-pass (MicHighpass)."""
        if not MIC_CLEANUP:
            return orig_mic(self, indata, direct)
        hp = self.__dict__.get("_mic_hp")
        if hp is None:
            hp = self.__dict__["_mic_hp"] = MicHighpass()
        return orig_mic(self, hp.process(indata, self.rates["mic"]), direct)

    cls._mic = _mic
    orig_blocksize = cls._blocksize

    def _blocksize(self, rate):
        """The mic's block (the only stream that asks): MIC_BLOCK_S when the engine
        has none of its own; Lite mode's bigger one as it is."""
        return orig_blocksize(self, rate) or round(rate * MIC_BLOCK_S)

    cls._blocksize = _blocksize
    orig_renew_mic = cls._renew_mic

    def _renew_mic(self):
        """The mic renewed in place (a new latency or block) is a new stream too: it gets
        START_S like one that was opened, or PulseAudio's start-up gap reads as a stall
        and it's reopened right after. (Outputs aren't renewed: their native lanes keep
        their own buffers.)"""
        self.__dict__.setdefault("_opened_at", {})["mic"] = time.monotonic()
        return orig_renew_mic(self)

    cls._renew_mic = _renew_mic
    orig_open_out = cls._open_out

    def _open_out(self, key, name):
        """Straight into my mic: what others hear plays into Onion Board's mic (linux/
        directmic.py), an output like the cable; the mic stays the board's own stream
        (upstream's Windows path takes the clean mic from its effect instead)."""
        from engine.mic import directmic
        if key != "main" or name != directmic.DEVICE:
            return orig_open_out(self, key, name)
        self.main_direct = False
        # made now (it goes with every quit, or the sound server restarted): it takes
        # the default too. There already, another mic as the default is the user's
        # choice ("other": one click takes it back)
        if not directmic.exists() and not directmic.ensure(take_default=True):
            raise RuntimeError("couldn't make Onion Board's mic")
        audio.refresh()   # (made just now: the lists don't have it yet)
        with audio.showing_hidden():
            s = orig_open_out(self, key, directmic.SINK_DESC)
        log.info("main output is straight into the mic (%s)", directmic.SOURCE_DESC)
        return s

    cls._open_out = _open_out
    orig_set_main = cls.set_main_device

    def set_main_device(self, name):
        """...and once Onion Board's mic is the default, the board's own mic is opened
        again: WirePlumber moves a stream whose target is the default along when the
        default changes (follow-default-target), so a mic opened on the user's mic
        while it was the default followed onto Onion Board's (the board heard itself,
        Discord lost the voice: found on Fedora). Reopened, its target isn't the
        default any more, so it stays (linux/audio.py: never "default" itself)."""
        from engine.mic import directmic
        orig_set_main(self, name)
        if (name == directmic.DEVICE and self.main_stream is not None
                and self.mic_stream is not None
                and directmic.default_source() == directmic.SOURCE):
            log.info("reopening the mic: Onion Board's mic is the default now")
            self.set_mic_device(self.names["mic"])

    cls.set_main_device = set_main_device
    orig_shutdown = cls.shutdown

    def shutdown(self, *a, **k):
        orig_shutdown(self, *a, **k)
        audio.watch.stop()

    cls.shutdown = shutdown


patch_engine(sys.modules["engine.playback.engine"].Engine)   # this runs at its end
from engine.playback import nativeengine as _native  # noqa: E402

_native.PERIOD_MS = max(_native.PERIOD_MS, NATIVE_PERIOD_MS)
# (the mic's chain makes its leveler in enginebus)
_bus = sys.modules["engine.playback.enginebus"]
_bus.VoiceLeveler = seeded_leveler(_bus.VoiceLeveler)  # pyright: ignore[reportAttributeAccessIssue]
# the device side moved into enginedevices.py, which imports sounddevice itself (not a
# part of engine's _Parts, so seat() doesn't reach it): its streams open through the
# sound server's stand-in too (the mic: "Invalid number of channels" on PipeWire)
# (a module's global, swapped as seat() swaps engine's; pyright sees only ModuleType)
sys.modules["engine.playback.enginedevices"].sd = sd  # pyright: ignore[reportAttributeAccessIssue]
