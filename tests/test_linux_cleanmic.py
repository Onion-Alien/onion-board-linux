"""Linux: Clean mic loads RNNoise as librnnoise.so (soundboard/linux/cleanmic.py,
built by scripts/fetch_rnnoise_linux.py) and it takes steady noise out of the mic.

The library is built by build-linux.sh (CI's AppImage job runs this file against it on
x86-64 and ARM64); where it isn't built, the noise test is skipped."""
import sys

import numpy as np
import pytest

import soundboard.linux  # noqa: F401 - its hooks, as the app has them before Clean mic loads
from soundboard.voicefx import cleanmic

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")

needs_lib = pytest.mark.skipif(not (cleanmic.DIR / "librnnoise.so").is_file(),
                               reason="librnnoise.so isn't built (scripts/fetch_rnnoise_linux.py)")


def _db(x: np.ndarray) -> float:
    return 20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-12)


def test_cleanmic_looks_for_the_linux_library():
    assert cleanmic.NAME == "librnnoise.so"


@needs_lib
def test_rnnoise_loads_and_cuts_steady_noise():
    assert cleanmic.available(), cleanmic.why()
    lib = cleanmic._load()
    assert lib is not None
    rng = np.random.default_rng(1)
    noise = (rng.standard_normal(cleanmic.RATE * 3) * 10 ** (-30 / 20)).astype(np.float32)
    state = lib.rnnoise_create(None)
    assert state
    import ctypes
    frame = np.zeros(cleanmic.FRAME, np.float32)
    ptr = frame.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
    out = np.empty_like(noise)
    try:
        for i in range(0, len(noise), cleanmic.FRAME):
            frame[:] = noise[i:i + cleanmic.FRAME] * cleanmic.SCALE
            lib.rnnoise_process_frame(state, ptr, ptr)
            out[i:i + cleanmic.FRAME] = frame / cleanmic.SCALE
    finally:
        lib.rnnoise_destroy(state)
    tail = slice(cleanmic.RATE, None)   # after its first second (it learns the noise)
    before, after = _db(noise[tail]), _db(out[tail])
    print(f"steady noise: {before:.1f} dBFS before, {after:.1f} dBFS after")
    assert before - after >= 15


@needs_lib
def test_the_cleaner_runs_on_linux():
    """The whole Clean mic chain (RNNoise, then the gate) at a mic's 44.1 kHz."""
    rng = np.random.default_rng(2)
    noise = (rng.standard_normal(44100 * 3) * 10 ** (-30 / 20)).astype(np.float32)
    out = cleanmic.clean_clip(noise, 44100, "normal")
    assert len(out) == len(noise)
    before, after = _db(noise[44100:]), _db(out[44100:])
    print(f"whole chain: {before:.1f} dBFS before, {after:.1f} dBFS after")
    assert before - after >= 15
