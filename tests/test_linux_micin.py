"""The mic's way in on Linux (soundboard/linux/engine.py and the mic ring's Linux branch in
engine/native/engine/obengine.cpp): a built-in mic handed over raw (an offset, a rumble, a hum),
the leveler's noise floor, and the sound server's bursts taken for a clock difference."""
import sys

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

SR = 48000


def _engine():
    from engine.playback.engine import Engine
    from enginemix import fresh_lanes

    class Fake:
        def stop(self):
            pass

        def close(self):
            pass

    e = Engine()
    e.send_mono = e.limiter_on = False
    e.voice_level = False
    e.main_stream = Fake()
    e.names["main"] = "fake main"
    fresh_lanes(e.native)
    return e


def _amp(x: np.ndarray, f: float) -> float:
    """The amplitude of x's f Hz sine."""
    n = np.arange(len(x))
    return 2 * abs(np.dot(x, np.exp(-2j * np.pi * f * n / SR))) / len(x)


def _peak_hz(x: np.ndarray, lo: float, hi: float) -> float:
    w = len(x) * 8
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)), w))
    f = np.fft.rfftfreq(w, 1 / SR)
    k = (f > lo) & (f < hi)
    return float(f[k][np.argmax(spec[k])])


def test_the_mics_offset_rumble_and_hum_go_before_anything_hears_them():
    """An ARM64 Linux PC's built-in mic (PipeWire): live on the left only, with an offset,
    a rumble louder than the room and a 50 Hz hum. The voice goes out as it was, on both
    channels; the offset is gone and the hum is ~16 dB down."""
    from enginemix import mix
    e = _engine()
    t = np.arange(SR * 2) / SR
    left = 0.03 + 0.1 * np.sin(2 * np.pi * 50 * t) + 0.1 * np.sin(2 * np.pi * 1000 * t)
    x = np.zeros((len(t), 2), np.float32)
    x[:, 0] = left
    out, buf = [], np.zeros((480, 2), np.float32)
    for i in range(0, len(x), 480):
        e._mic(x[i:i + 480])
        out.append(mix(e, "main", buf, 480).copy())
    y = np.concatenate(out)[SR:]   # (the second second: the filter and the ring settled)
    assert np.allclose(y[:, 0], y[:, 1])                  # a dead channel still filled
    assert _amp(y[:, 0], 1000) == pytest.approx(0.1, rel=0.05)   # the voice as it was
    assert _amp(y[:, 0], 50) < 0.1 * 10 ** (-14 / 20)     # the hum ~16 dB down
    assert abs(float(y[:, 0].mean())) < 0.002             # no offset


def test_the_high_pass_carries_on_from_block_to_block():
    """Blocks of any size join without a seam: the same as one long block."""
    from soundboard.linux.engine import MicHighpass
    rng = np.random.default_rng(3)
    x = rng.normal(0, 0.1, (4800, 2)).astype(np.float32)
    whole = MicHighpass().process(x, SR)
    hp, parts, i = MicHighpass(), [], 0
    for n in (32, 480, 1, 1024, 7, 3256):
        parts.append(hp.process(x[i:i + n], SR))
        i += n
    assert np.allclose(np.concatenate(parts), whole, atol=1e-6)
    assert MicHighpass().process(x[:0], SR).shape == (0, 2)


def test_the_high_pass_is_the_same_filter_and_does_no_lookups_per_block(monkeypatch):
    """The mic's high-pass gives what dsp.SosRun gives, and a block costs only the
    filter: the plan (found by its coefficients' bytes) is looked up once, not ~100
    times a second while the mic is open."""
    from engine.dsp import dsp
    from soundboard.linux import engine
    rng = np.random.default_rng(4)
    x = rng.normal(0, 0.1, (4800, 1)).astype(np.float32)
    ref = dsp.SosRun(dsp.butter(engine.MIC_HIGHPASS_ORDER, engine.MIC_HIGHPASS_HZ, "high",
                                fs=SR))
    want = np.concatenate([ref.run(x[i:i + 480]) for i in range(0, 4800, 480)])
    hp = engine.MicHighpass()
    first = hp.process(x[:480], SR)
    looks = []
    real_plan = dsp._plan
    monkeypatch.setattr(dsp, "_plan", lambda *a: looks.append(a) or real_plan(*a))
    rest = [hp.process(x[i:i + 480], SR) for i in range(480, 4800, 480)]
    got = np.concatenate([first, *rest])
    assert np.allclose(got, want, atol=1e-6)
    assert got.dtype == np.float32 and all(b.flags.c_contiguous for b in rest)
    assert looks == []


def test_the_levelers_floor_starts_at_the_mics_own_hiss():
    """A mic whose quiet room is -35 dB: from a floor of -60 dB the leveler took the first
    ~8 s for talking and turned the hiss up 15 dB, then held it there between words.
    Starting from the first block's level, the hiss stays where it is."""
    from engine.playback import enginebus
    from engine.dsp import sendfx
    rng = np.random.default_rng(5)
    hiss = [rng.normal(0, 10 ** (-35 / 20), (480, 2)).astype(np.float32) for _ in range(1000)]

    def gain_after(cls):
        lv = cls(SR)
        for b in hiss:   # 10 s of nothing but the hiss
            lv.process(b)
        return lv.gain_db

    assert gain_after(sendfx.VoiceLeveler) > 10          # upstream's: the hiss turned up
    assert abs(gain_after(enginebus.VoiceLeveler)) < 1   # the Linux mic's: left alone


def test_the_leveler_still_levels_a_quiet_voice():
    """Seeded with a quiet room, a voice that comes in later is still brought up."""
    from engine.playback import enginebus
    rng = np.random.default_rng(6)
    lv = enginebus.VoiceLeveler(SR)
    for _ in range(100):
        lv.process(rng.normal(0, 10 ** (-60 / 20), (480, 2)).astype(np.float32))
    t = np.arange(480) / SR
    for i in range(500):   # 5 s of a voice at -35 dB RMS
        v = 10 ** (-35 / 20) * np.sqrt(2) * np.sin(2 * np.pi * 220 * (t + i * 0.01))
        lv.process(np.stack([v, v], 1).astype(np.float32))
    assert lv.gain_db > 10


def test_a_lost_quantum_isnt_taken_for_a_clock_difference():
    """PipeWire hands the mic over a quantum (1024 frames) at a time, and with the app busy
    one now and then never reaches it. The mic ring's clock fit took that step for a 1-2 %
    clock difference, and the voice others heard was that much slower or faster (a
    quarter of a semitone) for tens of seconds while the follower unwound it. Both clocks
    are the same here: the pitch must be too."""
    from enginemix import mix
    e = _engine()
    n = SR * 12
    t = np.arange(n) / SR
    tone = 0.2 * np.sin(2 * np.pi * 1000 * t)
    x = np.stack([tone, tone], 1).astype(np.float32)
    lost = {int(1.5 * SR) // 1024, int(4.2 * SR) // 1024}
    out, buf, w = [], np.zeros((480, 2), np.float32), 0
    for r in range(0, n - 4096, 480):
        while w <= r:   # each quantum as its time comes, but those lost
            if w // 1024 not in lost:
                e._mic(x[w:w + 1024])
            w += 1024
        out.append(mix(e, "main", buf, 480).copy())
    y = np.concatenate(out)[:, 0]
    for sec in range(6, 11):   # after the second loss: 1000 Hz, not 1013 or 987
        assert _peak_hz(y[sec * SR:(sec + 1) * SR], 950, 1050) == pytest.approx(1000, abs=2)


def test_upstreams_tests_get_upstreams_mic(monkeypatch):
    """MIC_CLEANUP off (tests/platform_hooks.py, for upstream's tests): the mic as it came."""
    from soundboard.linux import engine as linux_engine
    from engine.playback import enginebus
    monkeypatch.setattr(linux_engine, "MIC_CLEANUP", False)
    e = _engine()
    seen = []
    monkeypatch.setattr(e, "_native_mic", lambda x, *a, **k: seen.append(np.array(x)))
    e._mic(np.full((480, 2), 0.25, np.float32))
    assert np.allclose(seen[-1], 0.25)
    lv = enginebus.VoiceLeveler(SR)
    lv.process(np.full((480, 2), 0.01, np.float32))
    assert lv.floor_db > -60   # (it moves from -60 by itself: not seeded at -40)
    assert lv.floor_db < -59


def test_the_mic_comes_in_10_ms_blocks_not_the_drivers_tiny_ones(monkeypatch):
    """Left to the driver, ALSA's PipeWire plugin calls the mic ~375 times a second (a few
    samples each, the same fixed cost every time: 9% of a core while idle). 10 ms, as
    Windows' drivers give, unless Lite mode asks for its own bigger block."""
    from test_engine import fake_devices
    from engine.playback.engine import Engine
    made = fake_devices(monkeypatch, rate=48000)
    e = Engine()
    e.set_mic_device("mic")
    assert made[-1].kw["blocksize"] == 480
    e.set_block(0.02)   # Lite mode
    e.set_mic_device("mic")
    assert made[-1].kw["blocksize"] == 960
