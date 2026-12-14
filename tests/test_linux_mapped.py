"""Sounds mapped from their cache files (soundboard/audio/mapped.py) on Linux: no open
file kept per sound, or a big board runs out of them (1024 on a Linux desktop)."""
import os
import sys

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")


def _open_files() -> int:
    return len(os.listdir("/proc/self/fd"))


def test_a_mapped_sound_keeps_no_file_open(tmp_path):
    from soundboard.audio import mapped
    want = (np.arange(48000 * 2, dtype=np.int16) % 997).reshape(-1, 2)
    paths = []
    for i in range(50):
        p = tmp_path / f"s{i}.npy"
        np.save(p, want)
        paths.append(p)
    before = _open_files()
    held = [mapped._map(p) for p in paths]
    assert _open_files() - before < 5   # (it was one each: 50)
    for a in held:
        assert type(a) is np.ndarray and not a.flags.writeable
        np.testing.assert_array_equal(a, want)
    os.remove(paths[0])                 # (a cache file replaced or pruned)
    np.testing.assert_array_equal(held[0], want)


@pytest.mark.parametrize("arr", [np.zeros((0, 2), np.int16),
                                 np.asfortranarray(np.ones((8, 2), np.float32))])
def test_odd_files_map_as_numpy_maps_them(tmp_path, arr):
    from soundboard.audio import mapped
    p = tmp_path / "odd.npy"
    np.save(p, arr)
    np.testing.assert_array_equal(mapped._map(p), arr)
