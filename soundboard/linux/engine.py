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
    from soundboard.audio.engineparts import DEVICES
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
    from soundboard.mic import directmic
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
# The mic's rings (mic -> what others hear / Hear my voice / OBS). The sound server
# moves sound a quantum at a time (PipeWire: 1024 frames, 21 ms, at 48 kHz), so the
# mic's writes and the outputs' reads each come in 21 ms bursts and the fill swings
# by a whole quantum. Windows' 15 ms cushion (10 ms blocks there) ran dry ~10 times
# a minute on Fedora, window or not (voice gaps: the read found ~450 frames, the mic
# on time). 30 ms covers a quantum and a read; a ring that still runs dry grows its
# cushion by half each time, up to 60 ms (a bigger quantum: a busy graph or a
# Bluetooth headset), and the skip-ahead line moves up to stay above it.
MIC_PREFILL_S, MIC_GROW_TO_S, MIC_MAX_S = 0.03, 0.06, 0.12
_MIC_RINGS = ("ring_main", "ring_mon", "ring_obs")


def patch_engine(cls):
    """check_streams (the watchdog, about once a second on the UI thread) also closes a
    stream whose device has gone from the sound server, saying so as Windows does
    ("device not found"); the watchdog's retry reopens it there once it's back. The
    sound server is asked on a thread when audio.watch says a device came or went
    (every GONE_POLL_S without a watcher: asking every time stalled every stream for
    ~20 ms on PulseAudio). And a stream opened less than START_S ago isn't stalled
    yet. The mic's rings get a cushion for the sound server's quantum (MIC_PREFILL_S)."""
    orig_init = cls.__init__

    def __init__(self, *a, **k):
        orig_init(self, *a, **k)
        for attr in _MIC_RINGS:
            ring = getattr(self, attr)
            ring.prefill_s, ring.grow_to_s, ring.max_s = MIC_PREFILL_S, MIC_GROW_TO_S, MIC_MAX_S
            ring.configure(ring.rate)

    cls.__init__ = __init__
    orig_set_block = cls.set_block

    def set_block(self, seconds: float):
        """Lite mode's block on or off: upstream sizes the mic rings for Windows' 10 ms
        blocks (engineparts.MIC_RING_S, MIC_RING_BIG_S); the sound server's quantum
        needs the same extra here as at start (MIC_PREFILL_S over Windows' 15 ms). Off
        again, they were Windows' size: the voice gaps came back."""
        from soundboard.audio import engineparts
        orig_set_block(self, seconds)
        plain_prefill, plain_max = engineparts.MIC_RING_S
        for attr in _MIC_RINGS:
            ring = getattr(self, attr)
            ring.prefill_s += MIC_PREFILL_S - plain_prefill
            ring.max_s += MIC_MAX_S - plain_max
            ring.grow_to_s = max(ring.grow_to_s, MIC_GROW_TO_S)
            ring.configure(ring.rate)

    cls.set_block = set_block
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
            from soundboard.core import errors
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
    orig_renew_out, orig_renew_mic = cls._renew_out, cls._renew_mic

    def _renew_out(self, key, setter):
        """A stream renewed in place (a new latency or block) is a new stream too: it
        gets START_S like one that was opened, or PulseAudio's start-up gap reads as a
        stall and it's reopened right after."""
        self.__dict__.setdefault("_opened_at", {})[key] = time.monotonic()
        return orig_renew_out(self, key, setter)

    def _renew_mic(self):
        self.__dict__.setdefault("_opened_at", {})["mic"] = time.monotonic()
        return orig_renew_mic(self)

    cls._renew_out, cls._renew_mic = _renew_out, _renew_mic
    orig_open_out = cls._open_out

    def _open_out(self, key, name, callback):
        """Straight into my mic: what others hear plays into Onion Board's mic (linux/
        directmic.py), an output like the cable; the mic stays the board's own stream
        (upstream's Windows path takes the clean mic from its effect instead)."""
        from soundboard.mic import directmic
        if key != "main" or name != directmic.DEVICE:
            return orig_open_out(self, key, name, callback)
        self.main_direct = False
        # made now (it goes with every quit, or the sound server restarted): it takes
        # the default too. There already, another mic as the default is the user's
        # choice ("other": one click takes it back)
        if not directmic.exists() and not directmic.ensure(take_default=True):
            raise RuntimeError("couldn't make Onion Board's mic")
        audio.refresh()   # (made just now: the lists don't have it yet)
        with audio.showing_hidden():
            s = orig_open_out(self, key, directmic.SINK_DESC, callback)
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
        from soundboard.mic import directmic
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


patch_engine(sys.modules["soundboard.audio.engine"].Engine)   # this runs at its end
