"""Linux audio devices (soundboard.linux.audio): the sound server's device lists and
streams opened on them through PortAudio's "pulse" (or "pipewire") device. A stand-in pactl and a
stream class that records what it was opened with: no sound server, no sound."""
import os
import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

SINKS = """Sink #47
\tState: SUSPENDED
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo
\tDescription: Built-in Audio Analog Stereo
\tSample Specification: s32le 2ch 48000Hz
Sink #64
\tName: onionboard_cable
\tDescription: Onion Board Cable Input
\tSample Specification: float32le 2ch 48000Hz
Sink #70
\tName: usb_headset
\tDescription: Built-in Audio Analog Stereo
\tSample Specification: s16le 2ch 44100Hz
"""
SOURCES = """Source #48
\tName: alsa_output.pci-0000_00_1f.3.analog-stereo.monitor
\tDescription: Monitor of Built-in Audio Analog Stereo
\tSample Specification: s32le 2ch 48000Hz
\tMonitor of Sink: alsa_output.pci-0000_00_1f.3.analog-stereo
Source #49
\tName: alsa_input.usb-mic
\tDescription: Blue Yeti Analog Stereo
\tSample Specification: s16le 1ch 44100Hz
\tMonitor of Sink: n/a
Source #65
\tName: onionboard_cable_out
\tDescription: Onion Board Cable Output
\tSample Specification: float32le 2ch 48000Hz
\tMonitor of Sink: n/a
"""
INFO = """Server Name: PulseAudio (on PipeWire 1.0.5)
Default Sink: alsa_output.pci-0000_00_1f.3.analog-stereo
Default Source: alsa_input.usb-mic
"""


@pytest.fixture
def server(monkeypatch):
    from soundboard.linux import audio
    answers = {("list", "sinks"): SINKS, ("list", "sources"): SOURCES, ("info",): INFO}
    monkeypatch.setattr(audio, "_pactl", lambda *a: answers.get(a, ""))
    monkeypatch.setattr(audio, "_devices", None)
    audio.refresh()
    return audio


def test_parse_list_reads_names_rates_and_monitors():
    from soundboard.linux import audio
    got = audio.parse_list(SOURCES)
    assert [d["name"] for d in got] == ["alsa_output.pci-0000_00_1f.3.analog-stereo.monitor",
                                        "alsa_input.usb-mic", "onionboard_cable_out"]
    assert got[0]["monitor_of"] and not got[1]["monitor_of"]
    assert (got[1]["rate"], got[1]["channels"]) == (44100, 1)


def test_lists_defaults_and_names(server):
    from engine.playback import engine
    outs = [d["name"] for d in engine.list_devices("output")]
    ins = [d["name"] for d in engine.list_devices("input")]
    # two devices with one description are told apart; monitors aren't mics
    assert outs == ["Built-in Audio Analog Stereo", "Onion Board Cable Input",
                    "Built-in Audio Analog Stereo (2)"]
    assert ins == ["Blue Yeti Analog Stereo", "Onion Board Cable Output"]
    assert engine.default_device_name("output") == "Built-in Audio Analog Stereo"
    assert engine.default_device_name("input") == "Blue Yeti Analog Stereo"
    i = engine.find_device("output", "Onion Board Cable Input")
    assert i >= server.FIRST_INDEX and engine.list_name(i) == "Onion Board Cable Input"
    # the cable is found the way VB-Cable is
    assert engine.virtual_outputs() == ["Onion Board Cable Input"]
    assert engine.virtual_mic_for("Onion Board Cable Input") == "Onion Board Cable Output"


def test_query_devices_answers_for_the_stand_in_indices(server):
    from engine.playback import engine
    from engine.playback import enginedevices
    assert engine.sd is enginedevices.sd is server.sd
    i = engine.find_device("input", "Blue Yeti Analog Stereo")
    d = engine.sd.query_devices(i)
    assert d["default_samplerate"] == 44100.0 and d["max_input_channels"] == 1
    assert d["max_output_channels"] == 0


class Recorded:
    """A stream class that records the device and environment it was opened with."""
    opened: list = []

    def __init__(self, **kw):
        Recorded.opened.append((kw.get("device"), os.environ.get("PULSE_SINK"),
                                os.environ.get("PULSE_SOURCE"),
                                os.environ.get("PULSE_PROP_OVERRIDE")))


def test_a_stream_opens_on_pulse_aimed_at_its_device(server, monkeypatch):
    import sounddevice
    from engine.playback import engine
    sd = engine.sd
    monkeypatch.setattr(sounddevice, "OutputStream", Recorded)   # looked up at each call
    monkeypatch.setattr(sounddevice, "InputStream", Recorded)
    monkeypatch.setattr(server, "_pcm", lambda: (7, server.PULSE))
    Recorded.opened = []
    monkeypatch.delenv("PULSE_SINK", raising=False)
    cable = engine.find_device("output", "Onion Board Cable Input")
    mic = engine.find_device("input", "Blue Yeti Analog Stereo")
    sd.OutputStream(device=cable, samplerate=48000, channels=2)
    sd.InputStream(device=mic, samplerate=44100, channels=1)
    sd.OutputStream(device=3, samplerate=48000, channels=2)   # a real index: untouched
    (d1, sink1, _s, prop), (d2, _k, src2, _p), (d3, sink3, _s3, _p3) = Recorded.opened
    assert (d1, sink1) == (7, "onionboard_cable") and "Onion Board" in prop
    assert (d2, src2) == (7, "alsa_input.usb-mic")
    assert (d3, sink3) == (3, None)
    assert "PULSE_SINK" not in os.environ and "PULSE_PROP_OVERRIDE" not in os.environ


def test_the_engines_mic_opens_through_the_sound_server_too(server, monkeypatch):
    """2.17.0 opens it with portaudio.open_input: sounddevice itself knows no stand-in
    index, so no mic opened."""
    import sounddevice
    from engine.playback import engine, enginedevices
    monkeypatch.setattr(sounddevice, "InputStream", Recorded)
    monkeypatch.setattr(server, "_pcm", lambda: (7, server.PULSE))
    Recorded.opened = []
    enginedevices.open_input(device=engine.find_device("input", "Blue Yeti Analog Stereo"),
                             samplerate=44100, channels=1)
    assert [(o[0], o[2]) for o in Recorded.opened] == [(7, "alsa_input.usb-mic")]


def test_without_a_pulse_device_streams_go_through_pipewires_own(server, monkeypatch):
    """Fedora has no "pulse" ALSA device (alsa-plugins-pulseaudio isn't installed),
    only PipeWire's "pipewire": aimed with PIPEWIRE_NODE, named with PIPEWIRE_ALSA."""
    import sounddevice
    from engine.playback import engine
    seen = []
    assert server._choose(["HDA Intel PCH: ALC892 Analog (hw:0,0)", "pipewire",
                           "default"]) == (1, "pipewire")
    monkeypatch.setattr(server, "_pcm", lambda: (1, server.PIPEWIRE))
    monkeypatch.setattr(sounddevice, "OutputStream", lambda **k: seen.append(
        (k["device"], os.environ.get("PIPEWIRE_NODE"), os.environ.get("PIPEWIRE_ALSA"),
         os.environ.get("PULSE_SINK"))))
    monkeypatch.setattr(sounddevice, "InputStream", lambda **k: seen.append(
        (k["device"], os.environ.get("PIPEWIRE_NODE"))))
    monkeypatch.delenv("PIPEWIRE_NODE", raising=False)
    engine.sd.OutputStream(device=engine.find_device("output", "Onion Board Cable Input"),
                           samplerate=48000, channels=2)
    engine.sd.InputStream(device=engine.find_device("input", "Blue Yeti Analog Stereo"),
                          samplerate=44100, channels=1)
    (i, node, props, pulse), (j, mic) = seen
    assert (i, node, pulse) == (1, "onionboard_cable", None) and "Onion Board" in props
    assert (j, mic) == (1, "alsa_input.usb-mic")
    assert "PIPEWIRE_NODE" not in os.environ and "PIPEWIRE_ALSA" not in os.environ
    # under two of PipeWire's quanta it runs dry over and over: at least 40 ms there
    lat = []
    monkeypatch.setattr(sounddevice, "OutputStream", lambda **k: lat.append(k.get("latency")))
    cable = engine.find_device("output", "Onion Board Cable Input")
    for latency in ("low", None, 0.01, "high", 0.2):
        engine.sd.OutputStream(device=cable, samplerate=48000, channels=2, latency=latency)
    assert lat == [0.04, 0.04, 0.04, "high", 0.2]
    # "pulse" is still the first choice where both are there
    assert server._choose(["pipewire", "pulse"]) == (1, "pulse")
    with pytest.raises(RuntimeError, match="pipewire-alsa"):
        server._choose(["default"])


def test_pulseaudios_null_sink_gets_the_safer_buffer(server, monkeypatch, caplog):
    """On PulseAudio the cable is a null sink, which stops asking for sound for about
    2 s after an underrun: at "low" it carried sound in bursts. It opens at "high";
    a sound card, and PipeWire's cable, keep what the user picked."""
    import sounddevice
    from engine.playback import engine
    pulse_sinks = (SINKS.replace("\tName: alsa_output", "\tDriver: module-alsa-card.c\n"
                                 "\tName: alsa_output")
                   .replace("\tName: onionboard_cable", "\tDriver: module-null-sink.c\n"
                            "\tName: onionboard_cable"))
    monkeypatch.setattr(server, "_pactl", lambda *a: {
        ("list", "sinks"): pulse_sinks, ("list", "sources"): SOURCES}.get(a, ""))
    server.refresh()
    monkeypatch.setattr(sounddevice, "OutputStream", Recorded)
    monkeypatch.setattr(server, "_pcm", lambda: (7, server.PULSE))
    lat = []
    monkeypatch.setattr(Recorded, "__init__", lambda self, **k: lat.append(k.get("latency")))
    cable = engine.find_device("output", "Onion Board Cable Input")
    speakers = engine.find_device("output", "Built-in Audio Analog Stereo")
    caplog.set_level("INFO", logger="soundboard.linux.audio")
    for latency in ("low", 0.01, "high", 0.2):
        engine.sd.OutputStream(device=cable, samplerate=48000, channels=2, latency=latency)
    engine.sd.OutputStream(device=speakers, samplerate=48000, channels=2, latency="low")
    assert lat == ["high", "high", "high", 0.2, "low"]
    # the log says so next to the engine's "latency low"
    said = "Onion Board Cable Input is a PulseAudio null sink: opened at latency high, not low"
    assert said in caplog.text
    monkeypatch.setattr(server, "_pactl", lambda *a: {     # PipeWire: "Driver: PipeWire"
        ("list", "sinks"): SINKS.replace("\tName:", "\tDriver: PipeWire\n\tName:"),
        ("list", "sources"): SOURCES}.get(a, ""))
    server.refresh()
    engine.sd.OutputStream(device=cable, samplerate=48000, channels=2, latency="low")
    assert lat[-1] == "low"


def test_no_sound_server_means_no_devices(monkeypatch):
    from engine.playback import engine
    from soundboard.linux import audio
    monkeypatch.setattr(audio, "_pactl", lambda *a: "")
    monkeypatch.setattr(audio, "_devices", None)
    assert engine.list_devices("output") == [] and engine.default_device_name("input") is None
    assert engine.find_device("output", "Anything") is None


def _without(listing: str, name: str) -> str:
    """A `pactl list` answer with one device unplugged."""
    blocks = listing.replace("\nSource #", "\n\0Source #").replace("\nSink #", "\n\0Sink #")
    return "".join(b for b in blocks.split("\0") if f"Name: {name}\n" not in b)


def test_a_device_thats_gone_is_never_opened(server, monkeypatch):
    """The lists were read while it was there; opening it now would land the stream on
    the server's default device (the speakers) instead."""
    from engine.playback import engine
    monkeypatch.setattr(server, "_pactl", lambda *a: {
        ("list", "sinks"): _without(SINKS, "onionboard_cable"),
        ("list", "sources"): SOURCES}.get(a, ""))
    cable = engine.find_device("output", "Onion Board Cable Input")   # still listed
    with pytest.raises(RuntimeError, match="device not found: Onion Board Cable Input"):
        engine.sd.OutputStream(device=cable, samplerate=48000, channels=2)


def test_a_new_stream_gets_time_to_start(server, monkeypatch):
    """PulseAudio gives a new stream on a null sink (the cable) a few callbacks and
    then none for up to 2 s: the watchdog reopened it at 1.5 s, which started the
    wait over, so the cable never carried a sound. A stream still silent after its
    start-up time is reopened as before. (The outputs play from the native engine's
    lanes now, watched by their device's state, not their callbacks: the mic is the
    stream that still needs it.)"""
    import time

    import sounddevice
    from engine.playback import engine
    from soundboard.linux import engine as linux_engine

    class QuietMic:   # no real sound server needed: the pretend cable isn't there
        latency, active = 0.01, True

        def __init__(self, **kw):
            pass

        def start(self):
            pass

        stop = abort = close = start

    monkeypatch.setattr(sounddevice, "InputStream", QuietMic)   # looked up at each call
    clock = [1000.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(linux_engine, "GONE_POLL_S", 1e9)
    e = engine.Engine()
    try:
        e.set_mic_device("Onion Board Cable Output")
        first = e.mic_stream
        assert first is not None and not e.errors
        e._last_cb["mic"] = clock[0]           # its first few callbacks, then quiet
        for _ in range(int(linux_engine.START_S / 0.5) - 1):
            clock[0] += 0.5
            e.check_streams()
        assert e.mic_stream is first and e.stalls == 0
        e._last_cb["mic"] = clock[0]           # it got going
        clock[0] += 1.0
        e.check_streams()
        assert e.mic_stream is first and e.stalls == 0
        clock[0] += engine.STALL_S + 0.5       # then really stopped: reopened
        e.check_streams()
        assert e.devices.wait(5)                # (on the device thread)
        assert e.stalls == 1 and e.mic_stream is not first
        again = e.mic_stream                   # and the reopened one gets its time too
        clock[0] += linux_engine.START_S - 0.5
        e.check_streams()
        assert e.stalls == 1 and e.mic_stream is again
    finally:
        e.shutdown()


def test_the_mics_ring_covers_the_sound_servers_quantum():
    """Windows' 15 ms cushion left a three-read burst under 1 ms to spare (on Fedora ~10
    gaps a minute in the voice others hear, window or not: the burst found 1411 frames).
    The mic's ring is the native engine's now: its Linux branch has the Linux cushion."""
    import re
    from pathlib import Path
    from soundboard.linux import engine as linux_engine
    cpp = Path(__file__).resolve().parents[1] / "engine" / "native" / "engine" / "obengine.cpp"
    src = cpp.read_text(
        encoding="utf-8")
    mic = src[src.index("kind == RING_MIC"):src.index("kind == RING_SENT")]
    linux = mic[mic.index("#if defined(__linux__)"):mic.index("#else")]
    pre, mx, grow = (float(v) for v in re.search(
        r"pre = ([\d.]+), mx = ([\d.]+), grow = ([\d.]+)", linux).groups())
    assert (pre, grow, mx) == (linux_engine.MIC_PREFILL_S, linux_engine.MIC_GROW_TO_S,
                               linux_engine.MIC_MAX_S)
    assert pre * 48000 - 1024 >= 240   # a whole quantum and then some


def test_an_unplugged_device_is_let_go_and_taken_back_when_it_returns(server, monkeypatch):
    """The sound server moves an unplugged device's stream to its default device and
    it plays on: the watchdog closes it, says the device is gone, and reopens it on
    that device once it's back."""
    import time
    from engine.playback import engine
    from soundboard.linux import engine as linux_engine
    answers = {("list", "sinks"): SINKS, ("list", "sources"): SOURCES, ("info",): INFO}
    monkeypatch.setattr(server, "_pactl", lambda *a: answers.get(a, ""))
    monkeypatch.setattr(linux_engine, "GONE_POLL_S", 0)
    e = engine.Engine()
    try:
        e.set_mon_device("Onion Board Cable Input")
        e.set_main_device("Built-in Audio Analog Stereo")
        assert e.mon_stream is not None and e.main_stream is not None and not e.errors

        def watch(until):
            deadline = time.monotonic() + 5
            while not until() and time.monotonic() < deadline:
                e._last_cb.update(dict.fromkeys(e._last_cb, time.monotonic()))  # not stalled
                e.check_streams()
                time.sleep(0.02)
            return until()
        assert not watch(lambda: e.mon_stream is None)            # there: left alone
        answers[("list", "sinks")] = _without(SINKS, "onionboard_cable")
        assert watch(lambda: e.mon_stream is None)
        assert e.errors["mon"] == "device not found: Onion Board Cable Input"
        assert e.main_stream is not None and "main" not in e.errors   # the others stay
        answers[("list", "sinks")] = SINKS                        # plugged back in
        e._last_try["mon"] = time.monotonic() - engine.RETRY_S - 1
        assert watch(lambda: e.mon_stream is not None) and "mon" not in e.errors
    finally:
        e.shutdown()


def test_device_watch_counts_devices_coming_and_going_only(tmp_path, monkeypatch):
    """`pactl subscribe` reports every stream and volume change too; only a sink or
    source coming or going counts. When it ends (sound server restart) it's not alive."""
    import time
    from soundboard.linux import audio
    fake = tmp_path / "pactl"
    # (`read`: nothing is said until the count at the start has been looked at)
    fake.write_text("""#!/bin/sh
read go
echo "Event 'new' on sink-input #41"
echo "Event 'change' on sink #2"
echo "Event 'remove' on sink #7"
echo "Event 'new' on source #9"
echo "Event 'remove' on source-output #12"
echo "Event 'change' on server #-1"
""")
    fake.chmod(0o755)
    monkeypatch.setattr(audio, "_watch_cmd", lambda: [str(fake)])
    w = audio.DeviceWatch()
    try:
        assert w.start() and w.generation == 1   # starting counts: anything may have changed
        w._proc.stdin.write("go\n")
        w._proc.stdin.flush()
        deadline = time.monotonic() + 5
        while w.alive and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not w.alive and w.generation == 3
        assert w.server_gen == 2   # starting, and the server's own change (a new default)
    finally:
        w.stop()


def test_device_watch_ends_with_the_sound_server(tmp_path, monkeypatch):
    """The shell around `pactl subscribe` ends with it: it waited for the app only, so
    after a sound server restart the watcher was "alive" for ever and heard nothing (no
    unplugged headset, no new default)."""
    import time
    from soundboard.linux import audio
    fake = tmp_path / "pactl"
    fake.write_text("#!/bin/sh\necho \"Event 'new' on source #9\"\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    monkeypatch.setattr(audio, "_watch_cmd", lambda: ["sh", "-c", audio._WATCH_SH])
    w = audio.DeviceWatch()
    assert w.start()
    proc = w._proc
    try:
        deadline = time.monotonic() + 5
        while (w.alive or proc.poll() is None) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not w.alive and w.generation == 2 and proc.poll() is not None
        assert w.start()   # ...and it can be started again
    finally:
        w.stop()


def test_device_watch_ends_pactl_when_the_app_is_gone(tmp_path, monkeypatch):
    """A crashed app can't stop() it: pactl subscribe would wait forever for an event
    to write. The shell around it ends it once the app's end of its stdin closes."""
    import subprocess
    import time
    from soundboard.linux import audio
    fake = tmp_path / "pactl"
    fake.write_text(f"#!/bin/sh\necho $$ > {tmp_path}/pid\nexec sleep 60\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{__import__('os').environ['PATH']}")
    p = subprocess.Popen(["sh", "-c", audio._WATCH_SH], stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL)
    pid_file = tmp_path / "pid"
    deadline = time.monotonic() + 5
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    pid = int(pid_file.read_text())
    p.stdin.close()                      # what the kernel does when the app dies
    p.wait(timeout=5)
    # ended: gone, or a zombie (in a container whose first process never reaps
    # orphans it stays one)
    from platform_hooks import _alive
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not _alive(pid)

def test_the_server_is_asked_only_when_a_device_came_or_went(server, monkeypatch):
    """Asking the sound server for its devices stalled every stream for ~20 ms each
    time on PulseAudio (WSLg: ALSA underruns at "low" every 2-3 s with the app open).
    With a watcher it's asked once per device event, not every few seconds."""
    import time
    from engine.playback import engine
    from soundboard.linux import audio
    from soundboard.linux import engine as linux_engine

    class Watch:
        alive, generation = True, 1

        def start(self):
            return True

        def stop(self):
            pass
    w = Watch()
    monkeypatch.setattr(audio, "watch", w)
    monkeypatch.setattr(linux_engine, "GONE_POLL_S", 0)
    asked = []
    monkeypatch.setattr(audio, "present",
                        lambda: asked.append(1) or {d.pulse for d in audio.devices()})
    e = engine.Engine()
    try:
        e.set_main_device("Built-in Audio Analog Stereo")
        asked.clear()                 # (opening asks too: a gone device is never opened)

        def checks(n):
            for _ in range(n):
                e._last_cb.update(dict.fromkeys(e._last_cb, time.monotonic()))
                e.check_streams()
                time.sleep(0.01)
        checks(20)
        assert len(asked) == 1        # once at the start, not 20 times
        w.generation += 1             # a headset unplugged
        checks(20)
        assert len(asked) == 2
        w.alive = False               # no watcher: polls as before
        checks(5)
        assert len(asked) > 3
    finally:
        e.shutdown()

BLUETOOTH = """Source #80
\tName: bluez_input.AA_BB_CC_DD_EE_FF.0
\tDescription: WH-1000XM4
\tSample Specification: s16le 1ch 16000Hz
\tMonitor of Sink: n/a
"""


def test_the_default_is_asked_without_rereading_every_list(server, monkeypatch):
    """The window asks every 1.5 s, and every `pactl list` stalls every stream on
    PulseAudio. With the watcher up: nothing at all is run until the server says its
    default changed (then `pactl info` alone), or a device comes or goes (every list).
    A pactl every 1.5 s was most of the app's CPU while idle on a slow PC."""
    from soundboard.linux import audio
    calls = []
    real = audio._pactl
    monkeypatch.setattr(audio, "_pactl", lambda *a: calls.append(a) or real(*a))
    monkeypatch.setattr(audio.watch, "alive", True)
    monkeypatch.setattr(audio, "_read_at_gen", None)
    first = audio.default_now("output")
    assert first and ("list", "sinks") in calls
    calls.clear()
    for _ in range(20):           # 30 s of the window asking
        assert audio.default_now("output") == first
    assert calls == []
    monkeypatch.setattr(audio.watch, "server_gen", audio.watch.server_gen + 1)
    assert audio.default_now("output") == first
    assert calls == [("info",)]   # the default picked again: asked once
    calls.clear()
    audio.default_now("output")
    assert calls == []
    monkeypatch.setattr(audio.watch, "generation", audio.watch.generation + 1)
    calls.clear()
    audio.default_now("output")
    assert ("list", "sinks") in calls
    monkeypatch.setattr(audio.watch, "alive", False)   # nothing tells us: as before
    calls.clear()
    audio.default_now("output")
    assert ("list", "sinks") in calls


def test_a_renewed_stream_gets_time_to_start_and_shutdown_takes_its_wait(server, monkeypatch):
    from engine.playback import engine
    e = engine.Engine()
    try:
        e._renew_mic()
        assert "mic" in e.__dict__["_opened_at"]
    finally:
        e.shutdown(wait_s=1.0)


def test_the_native_engine_asks_pipewire_for_a_block_it_can_keep_fed(monkeypatch):
    """The engine's outputs go through PulseAudio's API, and PipeWire runs the whole graph
    at a quarter of the block they ask for: 10 ms was a 2.7 ms quantum, and with the CPU
    busy (a game) a pad crackled ~100 times in 20 s and lost part of itself."""
    from engine.playback import engine  # noqa: F401  (its Linux hook sets the block)
    from engine.playback import nativeengine

    asked = []

    class Lib:
        def __init__(self, real):
            self._real = real

        def __getattr__(self, name):
            return getattr(self._real, name)

        def ob_eng_open(self, lane, name, endpoint, only, null, period_ms, alone_ok):
            asked.append(period_ms)
            return -3   # (no device opened: only what it asked for matters)

    nat = engine.Engine().native
    monkeypatch.setattr(nat, "lib", Lib(nat.lib))
    assert not nat.open(nativeengine.LANE_HEAR, "Speakers")
    assert asked and asked[-1] >= 40   # ms: a 480-frame quantum
