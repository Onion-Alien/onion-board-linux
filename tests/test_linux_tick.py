"""Linux: the window's tick takes the mic for your voice (full pace) only over the mic's
own noise floor (soundboard/linux/ui.py patch_tick), not at upstream's fixed -34 dB,
which a built-in mic reaches with its hiss alone."""
import sys
from types import SimpleNamespace

import pytest

if sys.platform == "win32":   # (importing it patches the engine for the tests after)
    pytest.skip("Linux only", allow_module_level=True)

from soundboard.linux import ui
from soundboard.ui.settings import lite
from soundboard.ui.window.tickcontrol import TickControl


def _db(v):
    return 10 ** (v / 20)


@pytest.fixture
def tick(monkeypatch):
    ui.patch_tick(TickControl)   # (as the window does; a second time changes nothing)
    monkeypatch.setattr(lite, "on", lambda: False)
    clock = [100.0]
    monkeypatch.setattr(ui.time, "monotonic", lambda: clock[0])
    e = SimpleNamespace(aux=[], level_play=0.0, level_main=0.0, level_mic=0.0,
                        mic_stream=object())
    tc = TickControl.__new__(TickControl)
    tc.mw = SimpleNamespace(engine=e, radio=SimpleNamespace(is_active=lambda: False))

    def busy(mic_db, playing=None):
        clock[0] += 0.1
        e.level_mic = _db(mic_db)
        return tc._busy(playing or {}), tc._tick_voice
    return busy


def test_a_mics_steady_hiss_isnt_a_voice_but_talking_over_it_is(tick):
    # a built-in mic's room: -25 dB, wobbling a few dB, for a minute
    for i in range(600):
        assert tick(-25 + (3 if i % 3 else -2)) == (False, False)
    assert tick(-8) == (True, True)       # you talk: full pace at once
    assert tick(-27) == (False, False)    # a pause: the room again


def test_a_quiet_mic_still_counts_from_upstreams_threshold(tick):
    for _ in range(50):
        assert tick(-70) == (False, False)
    assert tick(-30) == (True, True)      # -30 dB over a silent room: a voice
    assert tick(-40) == (False, False)    # under -34 dB: never a voice (upstream's)


def test_a_sound_playing_is_busy_whatever_the_mic(tick):
    for _ in range(50):
        tick(-25)
    assert tick(-25, {"a": (0.5, False)}) == (True, False)


def test_a_louder_room_becomes_the_floor_in_seconds(tick):
    for _ in range(50):
        tick(-60)
    assert tick(-25)[0]                   # the fan comes on: louder than the room was
    for _ in range(100):                  # 10 s at 3 dB a second: it's the room now
        tick(-25)
    assert tick(-25) == (False, False)
