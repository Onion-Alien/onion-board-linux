"""A built copy (the AppImage) starts the PC's own programs with the PC's own libraries.

PyInstaller points LD_LIBRARY_PATH at the bundle. Arch's own ffmpeg then loaded the
bundle's older libraries and stopped with exit 127, so the app said FFmpeg was broken."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux's loader")
ROOT = Path(__file__).resolve().parent.parent

# the start of a built copy, as PyInstaller's loader leaves it, then `code`
START = """
import json, sys
sys.path.insert(0, {root!r})
sys.frozen, sys._MEIPASS = True, {bundle!r}
import soundboard.linux
"""


@pytest.fixture
def built(tmp_path):
    """run(code, **env): what `code` prints (JSON) in a built copy whose PATH has only
    programs that stop with 127, as Arch's ffmpeg did, when a variable they read
    points at the bundle."""
    bundle, programs = tmp_path / "_internal", tmp_path / "bin"
    bundle.mkdir()
    programs.mkdir()

    def program(name, says, reads=("LD_LIBRARY_PATH",)):
        p = programs / name
        paths = "".join(f":${k}" for k in reads)
        p.write_text(f'#!/bin/sh\ncase "{paths}:" in *:{bundle}*)'
                     f" echo symbol lookup error >&2; exit 127;; esac\n{says}\n")
        p.chmod(0o755)
        return p

    def run(code, **env):
        out = subprocess.run(
            [sys.executable, "-c", START.format(root=str(ROOT), bundle=str(bundle)) + code],
            env={"PATH": f"{programs}:/usr/bin:/bin", "HOME": str(tmp_path),
                 "XDG_DATA_HOME": str(tmp_path / "data"), "ONIONBOARD_NO_STATS": "1",
                 "QT_QPA_PLATFORM": "offscreen", "LD_LIBRARY_PATH": str(bundle),
                 "QT_PLUGIN_PATH": str(bundle / "PySide6/Qt/plugins"), **env},
            capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stderr
        return json.loads(out.stdout.splitlines()[-1])
    run.program, run.bundle = program, bundle
    return run


def test_the_pcs_ffmpeg_isnt_called_broken(built):
    built.program("ffmpeg", "echo ffmpeg version 7.1 Copyright")
    got = built("from soundboard.online.tools import ffmpegget\n"
                "h = ffmpegget.check()\nprint(json.dumps([h.state, h.version, h.fault]))")
    assert got == ["ok", "7.1", ""]


def test_a_dead_ffmpeg_first_on_path_is_passed_over(built, tmp_path):
    (tmp_path / "home-bin").mkdir()
    dead = tmp_path / "home-bin" / "ffmpeg"
    dead.write_bytes(b"\x7fELFbroken")
    dead.chmod(0o755)
    good = built.program("ffmpeg", "echo ffmpeg version 7.1 Copyright")
    code = ("from soundboard.online.tools import ffmpegget\n"
            "from soundboard.sounds import library\n"
            "h = ffmpegget.check()\n"
            "print(json.dumps([h.state, h.version, h.path, library._ffmpeg()]))")
    path = f"{dead.parent}:{good.parent}"
    assert built(code, PATH=path) == ["ok", "7.1", str(good), str(good)]
    # nothing but dead ones: broken, about the first
    got = built(code, PATH=str(dead.parent))
    assert got[0] == "broken" and got[2:] == [str(dead), str(dead)]


def test_ffmpeg_reads_a_sound(built):
    built.program("ffmpeg", "head -c 80000 /dev/zero")
    got = built("from soundboard.sounds.decode import decoding\n"
                "with decoding._ffmpeg_source('x.m4a') as (rate, pieces):\n"
                "    print(json.dumps(sum(len(p) for p in pieces)))")
    assert got == 10000   # stereo float32


def test_the_other_programs_get_the_pcs_libraries(built):
    built.program("deno", "echo deno 2.6.0")
    built.program("espeak-ng", "printf 'Pty Language Age/Gender VoiceName File\\n"
                               " 5 en-us --/M English_(America) gmw/en-US\\n'")
    built.program("pw-dump", "echo '[{\"id\": 1}]'")
    got = built("""
from soundboard.online.youtube import jsengine
from soundboard.speech.voices import tts
import engine.capture.appaudio
from soundboard.linux import appaudio
t = tts.SapiTTS()
t._load()
print(json.dumps([[e.name for e in jsengine.detect()], len(t.voices), appaudio.pw_dump()]))
""")
    assert got == [["deno"], 1, [{"id": 1}]]


@pytest.mark.parametrize("url", ["https://example.com/", "file:///tmp"])
def test_links_and_folders_open_in_the_pcs_programs(built, tmp_path, url):
    opened = tmp_path / "opened"
    built.program("xdg-open", f'echo "$1" > "{opened}.new"; mv "{opened}.new" "{opened}"',
                  reads=("LD_LIBRARY_PATH", "QT_PLUGIN_PATH"))   # (KDE's opener is a Qt program)
    built(f"""
import time
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
app = QGuiApplication([])
from soundboard.ui.kit import weblinks
weblinks.install()
QDesktopServices.openUrl(QUrl({url!r}))
end = time.monotonic() + 10
while not Path({str(opened)!r}).exists() and time.monotonic() < end:
    time.sleep(0.02)
print(1)
""", QT_PLUGIN_PATH=str(built.bundle / "plugins"))
    assert opened.read_text().strip() == url


def test_the_users_own_library_path_stays(built):
    code = ("import os\nfrom soundboard.linux import host_env\n"
            "print(json.dumps([os.environ.get('LD_LIBRARY_PATH'), "
            "host_env().get('LD_LIBRARY_PATH'), os.environ.get('LD_LIBRARY_PATH_ORIG')]))")
    both = f"{built.bundle}:/opt/mine"
    assert built(code) == [None, None, None]
    # (ORIG stays: yt-dlp takes the path out when there's none)
    assert built(code, LD_LIBRARY_PATH=both, LD_LIBRARY_PATH_ORIG="/opt/mine") == ["/opt/mine"] * 3


def test_the_apps_own_copies_set_themselves_up_afresh(built):
    """The helpers and a restart: PyInstaller's loader leaves the library path alone in a
    copy started from a running one, unless it's told to begin afresh."""
    got = built("import os\nprint(json.dumps(os.environ.get('PYINSTALLER_RESET_ENVIRONMENT')))")
    assert got == "1"


def test_the_bundled_pactl_still_gets_the_bundles_libraries(built):
    exe = built.bundle / "pactl-bin" / "pactl"
    exe.parent.mkdir()
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    got = built("from soundboard import linux\nprint(json.dumps([linux.pactl(), "
                "linux.pactl_env()['LD_LIBRARY_PATH']]))", PATH="/nowhere")
    assert got == [str(exe), str(built.bundle)]


def test_from_source_nothing_changes(monkeypatch):
    from soundboard import linux
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/mine")
    monkeypatch.delenv(linux.RESET, raising=False)
    linux.free_library_path()
    assert os.environ["LD_LIBRARY_PATH"] == "/opt/mine" and linux.RESET not in os.environ
