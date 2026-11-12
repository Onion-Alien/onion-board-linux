"""Linux: the C++ limiter (native/dsp, libobdsp.so) against the Python one.

Upstream's test_limiter_matches_python wants the limiter's meter (env_db, reduction_db)
the same to 1e-6 dB, which is the same to the last float32 rounding at -10 dB. glibc's
float maths rounds a step or two differently from MinGW's, so on Linux the meter is up
to ~2e-6 dB apart (and the sound ~-130 dB apart): nothing anyone can see or hear.
Upstream's limiter variants are skipped on Linux (tests/platform_hooks.py) and run here
with a tolerance of a few float steps instead."""
from __future__ import annotations

import sys

import numpy as np
import pytest

from test_nativedsp import TOLERANCE_DB, both, diff_db, needs_dll, song, switch  # noqa: F401

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="upstream's test runs there")

METER_DB = 1e-5   # a few float32 steps at the meter's -10 to -60 dB


@needs_dll
@pytest.mark.parametrize("rate", [48000, 44100, 8000, 2000])
@pytest.mark.parametrize("sizes", [[480], [7, 480, 2000, 1], [64], [4096, 33]])
def test_limiter_matches_python_to_a_few_float_steps(switch, rate, sizes):  # noqa: F811
    from soundboard.audio.sendfx import Limiter
    x = song(rate * 3, rate)

    def feed(lim):
        out, cuts, i, k = [], [], 0, 0
        while i < len(x):
            n = sizes[k % len(sizes)]
            out.append(lim.process(x[i:i + n].copy()))
            cuts.append((lim.env_db, lim.reduction_db))
            i, k = i + n, k + 1
        silent = lim.silence(480)
        return np.concatenate(out), np.array(cuts), silent

    (a, ca, sa), (b, cb, sb) = both(switch, lambda: Limiter(rate), feed)
    assert diff_db(a, b) < TOLERANCE_DB
    assert np.max(np.abs(ca - cb)) < METER_DB
    assert (sa is None) == (sb is None)
    assert np.max(np.abs(a)) <= 10 ** (-0.3 / 20)
