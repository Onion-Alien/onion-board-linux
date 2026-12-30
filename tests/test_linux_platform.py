"""Linux pieces that need no desktop: the raw MIDI parser and device list, start at
login (XDG autostart), the single-instance lock, the data folder, and the
distribution's certificates."""
import os
import subprocess
import sys
import types

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")


# ------------------------------------------------------------------ MIDI
def test_parser_packs_messages_like_winmm():
    from soundboard.control.hotkeys import midi
    from soundboard.linux.midi import Parser
    p = Parser()
    msgs = p.feed(bytes([0x90, 36, 100, 0x80, 36, 0]))
    assert [midi.decode(m) for m in msgs] == [("press", "note", 36), ("release", "note", 36)]


def test_parser_running_status_realtime_and_sysex():
    from soundboard.control.hotkeys import midi
    from soundboard.linux.midi import Parser
    p = Parser()
    # running status (a second note with no status byte), a clock byte in the middle,
    # a sysex block skipped, a program change (one data byte), split across reads
    out = p.feed(bytes([0x99, 40, 0xF8, 90, 41]))
    out += p.feed(bytes([0, 0xF0, 1, 2, 3, 0xF7, 0xC0, 5, 0xB0, 20]))
    out += p.feed(bytes([127]))
    assert [midi.decode(m) for m in out] == [("press", "note", 40), ("release", "note", 41),
                                             ("press", "pc", 5), ("press", "cc", 20)]


def test_device_list_and_busy(tmp_path, qapp):
    """A fake /dev/snd: FIFOs stand in for the raw MIDI devices."""
    from soundboard.control.hotkeys import midi
    from soundboard.linux.midi import AlsaRawMidi
    (tmp_path / "controlC0").touch()
    os.mkfifo(tmp_path / "midiC1D0")
    os.mkfifo(tmp_path / "midiC0D0")
    b = AlsaRawMidi(str(tmp_path))
    names = b.devices()
    assert len(names) == 2 and all(names)
    got = []
    b.on_message = lambda key, msg: got.append((key, midi.decode(msg)))
    h = b.open(0, 7)
    w = os.open(tmp_path / "midiC0D0", os.O_WRONLY)
    os.write(w, bytes([0x90, 36, 64]))
    import time
    deadline = time.monotonic() + 3
    while not got and time.monotonic() < deadline:
        time.sleep(0.01)
    assert got == [(7, ("press", "note", 36))]
    closed = []
    b.on_closed = closed.append
    os.close(w)   # the writer going away is the device being unplugged
    deadline = time.monotonic() + 3
    while not closed and time.monotonic() < deadline:
        time.sleep(0.01)
    assert closed == [7]
    b.close(h)


def test_midiin_uses_the_alsa_backend(qapp, monkeypatch):
    from platform_hooks import REAL
    from soundboard.control.hotkeys import midi
    from soundboard.linux.midi import AlsaRawMidi
    assert isinstance(REAL["midi_backend"](), AlsaRawMidi)
    monkeypatch.setattr(midi, "_linux_backend", REAL["midi_backend"])
    assert isinstance(midi.MidiIn().backend, AlsaRawMidi)


# ------------------------------------------------------------------ autostart
def test_autostart_entry(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("APPIMAGE", raising=False)
    from soundboard.core.startup import autostart
    assert autostart.available()
    assert not autostart.is_enabled() and autostart.current() is None
    assert autostart.set_enabled(True, hidden=True)
    entry = tmp_path / "autostart" / "onionboard.desktop"
    text = entry.read_text()
    assert "Exec=" in text and "--tray" in text and "main.py" in text
    assert autostart.is_enabled()
    entry.write_text(text + "Hidden=true\n")   # switched off in the desktop's settings
    assert not autostart.is_enabled()
    assert autostart.set_enabled(False)
    assert not entry.exists() and autostart.set_enabled(False)


def test_autostart_runs_the_appimage(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPIMAGE", "/opt/apps/Onion Board.AppImage")
    from soundboard.core.startup import autostart
    assert autostart.command(False) == "'/opt/apps/Onion Board.AppImage'"


# ------------------------------------------------------------------ single instance
def test_lock_is_exclusive_and_freed(tmp_path, monkeypatch, qapp):
    import fcntl
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    from soundboard.core.startup import singleinstance
    from soundboard.linux import singleinstance as lsi
    monkeypatch.setattr(lsi, "_si", lambda: singleinstance)
    monkeypatch.setattr(singleinstance, "CONNECT_SECONDS", 0.2)
    path = lsi.lock_path()
    assert path.parent == tmp_path
    # someone else holds it: we're not first (and nobody answers on the socket)
    fd = os.open(path, os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    assert singleinstance.claim_single_instance() is False
    os.close(fd)   # they quit (or crashed): the lock is free again
    assert singleinstance.claim_single_instance() is True
    os.close(lsi.take_lock.fd)
    lsi.take_lock.fd = None


def test_a_runtime_folder_thats_gone_still_gets_a_lock(tmp_path, monkeypatch):
    # seen on WSL: XDG_RUNTIME_DIR named a folder that had gone, so the lock couldn't be
    # made and every copy carried on as the only one
    import tempfile

    from soundboard.core.startup import singleinstance
    from soundboard.linux import singleinstance as lsi
    monkeypatch.setattr(lsi, "_si", lambda: singleinstance)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "gone"))
    assert lsi.lock_path().parent == tmp_path
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    assert lsi.lock_path().parent == tmp_path


# ------------------------------------------------------------------ data folder
def test_appdata_is_the_xdg_data_folder():
    import soundboard.linux  # noqa: F401 - sets it
    assert os.environ["APPDATA"]
    from soundboard.linux import data_home
    assert os.environ.get("APPDATA") == data_home() or "APPDATA" in os.environ


# ------------------------------------------------------------------ the test run itself
def test_tests_never_see_the_desktops_display():
    """Run from a desktop, the app made by a test grabbed hotkeys on the real X
    server (tests/platform_hooks.py takes the display away)."""
    assert os.environ.get("DISPLAY") is None
    assert os.environ.get("WAYLAND_DISPLAY") is None


# ------------------------------------------------------------------ the build's PortAudio
def test_a_built_copy_loads_its_own_portaudio(tmp_path, monkeypatch):
    """sounddevice only searched the system: without the distribution's
    libportaudio2 the AppImage stopped at start ("PortAudio library not found")."""
    import ctypes.util

    from soundboard import linux
    lib = tmp_path / "libportaudio.so.2"
    lib.write_bytes(b"")
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: None)
    assert linux.use_bundled_portaudio() is None            # from source: untouched
    assert ctypes.util.find_library("portaudio") is None
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert linux.use_bundled_portaudio() == str(lib)
    assert linux.use_bundled_portaudio() == str(lib)         # twice: wrapped once
    assert ctypes.util.find_library("portaudio") == str(lib)
    assert ctypes.util.find_library("sndfile") is None       # anything else: as before


def test_selftest_fails_on_the_systems_portaudio(tmp_path, monkeypatch):
    import sounddevice

    from soundboard import linux
    assert linux.selftest_problems() == []                   # from source: nothing to check
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(sounddevice, "_libname", "/usr/lib/libportaudio.so.2")
    assert "not the build's own" in linux.selftest_problems()[0]
    monkeypatch.setattr(sounddevice, "_libname", str(tmp_path / "libportaudio.so.2"))
    assert linux.selftest_problems() == []


# ------------------------------------------------------------------ proxy variables
def _no_default_cas(monkeypatch, tmp_path):
    import ssl
    from types import SimpleNamespace
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    gone = str(tmp_path / "usr-lib-ssl")   # Ubuntu's OpenSSL in a build, on Fedora
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: SimpleNamespace(
        openssl_cafile=gone + "/cert.pem", openssl_capath=gone + "/certs"))


def test_a_build_finds_fedoras_certificates_where_its_openssl_has_none(tmp_path, monkeypatch):
    from soundboard import linux
    _no_default_cas(monkeypatch, tmp_path)
    bundle = tmp_path / "tls-ca-bundle.pem"
    bundle.write_text("certs")
    found = linux.use_system_certificates([str(tmp_path / "nope.crt"), str(bundle)], [])
    assert found == str(bundle)
    assert os.environ["SSL_CERT_FILE"] == str(bundle)


def test_a_hashed_certificate_folder_is_the_fallback(tmp_path, monkeypatch):
    from soundboard import linux
    _no_default_cas(monkeypatch, tmp_path)
    (tmp_path / "certs").mkdir()
    (tmp_path / "certs" / "002c0b4f.0").write_text("cert")
    assert linux.use_system_certificates([], [str(tmp_path / "certs")]) == str(tmp_path / "certs")
    assert os.environ["SSL_CERT_DIR"] == str(tmp_path / "certs")


def test_working_certificates_and_the_users_own_setting_are_left_alone(tmp_path, monkeypatch):
    import ssl
    from types import SimpleNamespace
    from soundboard import linux
    bundle = tmp_path / "ca.pem"
    bundle.write_text("certs")
    monkeypatch.setenv("SSL_CERT_FILE", "/mine.pem")
    assert linux.use_system_certificates([str(bundle)], []) is None
    monkeypatch.delenv("SSL_CERT_FILE")
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    monkeypatch.setattr(ssl, "get_default_verify_paths", lambda: SimpleNamespace(
        openssl_cafile=str(bundle), openssl_capath=""))
    assert linux.use_system_certificates([str(bundle)], []) is None
    assert "SSL_CERT_FILE" not in os.environ


def test_ffmpeg_gets_the_relay_in_both_spellings_and_no_no_proxy(monkeypatch):
    """Linux's environment is case-sensitive: the relay goes in both spellings, and
    neither no_proxy may be left (upstream 1.6.8 took no_proxy out so a radio
    station redirecting to 127.0.0.1 can't step around the relay; a NO_PROXY the
    port set did just that)."""
    from soundboard.online.network import net
    keys = list(net.ENV_KEYS) + [k.upper() for k in net.ENV_KEYS]
    for k in keys:   # monkeypatch puts every one back afterwards
        monkeypatch.setenv(k, "")
    monkeypatch.setenv("HTTP_PROXY", "http://users-own:1")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1,users-own.example")
    monkeypatch.setenv("no_proxy", "localhost")
    monkeypatch.setattr(net, "_env_saved", None)
    net._set_env()
    url = net.relay_url("radio")
    for k in ("http_proxy", "https_proxy", "all_proxy"):
        assert os.environ[k] == os.environ[k.upper()] == url
    assert "no_proxy" not in os.environ and "NO_PROXY" not in os.environ
    own = net.own_env()   # the update installer still gets the user's own
    assert own.get("HTTP_PROXY") == "http://users-own:1"
    assert own.get("NO_PROXY") == "localhost,127.0.0.1,users-own.example"
    assert "127.0.0.1" in net.child_env("addons")["no_proxy"]   # children: this PC direct


# ------------------------------------------------------------------ Tor
def test_torrc_bridges_use_linux_paths():
    from soundboard.online.network import tor
    pt = {"pluggableTransports": {"lyrebird": "ClientTransportPlugin obfs4 exec "
                                              "${pt_path}lyrebird"},
          "bridges": {"obfs4": ["obfs4 1.2.3.4:443 X"]}}
    lines = tor.bridge_config("obfs4", pt)
    assert lines == ["UseBridges 1",
                     "ClientTransportPlugin obfs4 exec pluggable_transports/lyrebird",
                     "Bridge obfs4 1.2.3.4:443 X"]


def test_tor_is_found_as_tor_and_runs_with_its_libraries(tmp_path, monkeypatch):
    from soundboard.online.network import tor
    from soundboard.online.tools import torget
    monkeypatch.setattr(tor, "bundle_dirs", lambda: [tmp_path])
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert tor.tor_exe() is None and not tor.available()
    (tmp_path / "tor").write_text("")
    assert tor.tor_exe() == tmp_path / "tor"
    cmd = tor.Tor._command(None, tmp_path / "tor")
    assert cmd[0] == "env" and cmd[1].startswith(f"LD_LIBRARY_PATH={tmp_path}")
    assert cmd[-1] == str(tmp_path / "tor")
    assert torget.TARBALL.startswith(f"tor-expert-bundle-linux-{torget.ARCH}-")
    assert "tor/tor" in torget.KEEP and not any(k.endswith(".exe") for k in torget.KEEP)


def test_torget_unpack_keeps_the_execute_bit(tmp_path, monkeypatch):
    import io
    import tarfile
    from soundboard.online.tools import torget
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in torget.KEEP:
            data = b"#!/bin/sh\n" if not name.endswith((".json", ".txt")) else b"{}"
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    dest = torget.unpack(buf.getvalue(), tmp_path / "bin")
    assert os.access(dest / "tor", os.X_OK)
    assert os.access(dest / "pluggable_transports" / "lyrebird", os.X_OK)
    assert torget.installed(dest)


# ------------------------------------------------------------------ Trash
def test_recycle_moves_to_the_freedesktop_trash(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("HOME", str(tmp_path))
    from soundboard.sounds import library
    f = tmp_path / "boom.wav"
    f.write_bytes(b"RIFF")
    assert library.recycle(f) and not f.exists()
    trashed = list((tmp_path / "data" / "Trash" / "files").iterdir())
    assert [p.name for p in trashed] == ["boom.wav"]
    assert (tmp_path / "data" / "Trash" / "info" / "boom.wav.trashinfo").is_file()
    assert not library.recycle(tmp_path / "gone.wav")


# ------------------------------------------------------------------ speech
ESPEAK_VOICES = """Pty Language Age/Gender VoiceName File Other Languages
 5  af              --/M      Afrikaans          gmw/af
 5  cmn             --/M      Chinese_(Mandarin,_latin_as_English) sit/cmn  (zh-cmn 5)(zh 5)
 5  de              --/M      German             gmw/de
 2  en-029          --/M      English_(Caribbean) gmw/en-029           (en 10)
 2  en-gb           --/M      English_(Great_Britain) gmw/en               (en 2)
 2  en-us           --/M      English_(America)  gmw/en-US            (en 3)
 5  nl              --/M      Dutch              gmw/nl
"""


@pytest.fixture
def real_warm_up(monkeypatch):
    from platform_hooks import REAL
    from soundboard.linux import tts as ltts
    monkeypatch.setattr(ltts.EspeakTTS, "warm_up", REAL["tts_warm_up"])


def test_espeak_voice_list(monkeypatch, real_warm_up):
    from soundboard.linux import tts as ltts
    monkeypatch.setenv("LANG", "nl_NL.UTF-8")
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setattr(ltts, "_exe", lambda: "/usr/bin/espeak-ng")
    monkeypatch.setattr(ltts.subprocess, "run", lambda *a, **k: type(
        "P", (), {"returncode": 0, "stdout": ESPEAK_VOICES, "stderr": ""})())
    t = ltts.EspeakTTS()
    v = t.warm_up()
    # the desktop's language first, then US / British English; no Afrikaans
    assert v[:3] == ["eSpeak Dutch", "eSpeak English (America)", "eSpeak English (Great Britain)"]
    assert "eSpeak Afrikaans" not in v
    assert t.voice_langs["eSpeak English (America)"] == "en-US"
    assert t.voice_for("zh") == "eSpeak Chinese (Mandarin, latin as English)"
    assert t.voice_for("de") == "eSpeak German" and t.voice_for("ja") == ""


def test_no_espeak_is_a_readable_error(monkeypatch, real_warm_up):
    from soundboard.linux import tts as ltts
    monkeypatch.setattr(ltts, "_exe", lambda: None)
    t = ltts.EspeakTTS()
    assert t.warm_up() == [] and "espeak-ng" in t.error
    with pytest.raises(RuntimeError, match="espeak-ng"):
        t.synth("hello")


def _speech_log(caplog):
    """The level of each line speech logged and the reason a usage count would carry."""
    from soundboard.core.reports.usagelog import _read
    return [(r.levelname, _read(r)[0].get("why")) for r in caplog.records
            if r.name == "soundboard.linux.tts"]


def test_no_espeak_is_counted_once_and_is_no_warning(monkeypatch, real_warm_up, caplog):
    """A PC without eSpeak is one the user hasn't set up for speech, not a fault: it came
    in as a warning at every start, looking the same as an eSpeak that doesn't work."""
    from soundboard.core.reports import usage
    from soundboard.linux import tts as ltts
    counted = []
    monkeypatch.setattr(usage, "used_once", counted.append)
    monkeypatch.setattr(ltts, "_exe", lambda: None)
    caplog.set_level("INFO")
    ltts.EspeakTTS().warm_up()
    assert _speech_log(caplog) == [("INFO", None)] and counted == ["needs-espeak"]


@pytest.mark.parametrize("fault, why", [
    ("exit", "refused"), (PermissionError(13, "no"), "refused"),
    (subprocess.TimeoutExpired("espeak-ng", 30), "timeout"), (OSError(8, "no"), "other")])
def test_an_espeak_that_doesnt_work_says_why(monkeypatch, real_warm_up, caplog, fault, why):
    from soundboard.linux import tts as ltts

    def run(*_a, **_k):
        if fault == "exit":
            return types.SimpleNamespace(returncode=127, stdout="", stderr="no such library")
        raise fault
    monkeypatch.setattr(ltts, "_exe", lambda: "/usr/bin/espeak-ng")
    monkeypatch.setattr(ltts.subprocess, "run", run)
    t = ltts.EspeakTTS()
    assert t.warm_up() == [] and t.error
    assert _speech_log(caplog) == [("WARNING", why)]


def _say(tts, caplog):
    """Press Say: (what the user is told, the levels the failed line is logged at)."""
    import threading

    from soundboard.i18n import _
    from soundboard.speech.voices.tts import Speaker
    told, done = [], threading.Event()

    def on_error(text):
        told.append(_("Couldn't speak that line: {error}", error=text))
        done.set()
    speaker = Speaker(tts, lambda *_a: done.set(), on_error)
    try:
        speaker.say("hello")
        assert done.wait(10)
    finally:
        speaker.close()
    return told, [r.levelname for r in caplog.records
                  if r.name == "soundboard.speech.voices.tts"]


@pytest.mark.parametrize("language, words", [
    ("en", "Couldn't speak that line: Install espeak-ng from your distribution's software "
           "app or package manager, then try again."),
    ("de", "Dieser Satz ließ sich nicht sprechen: Installiere espeak-ng über die Software-App "
           "oder den Paketmanager deiner Distribution und versuch es dann nochmal.")])
def test_say_without_espeak_says_what_to_do_in_the_users_language(
        monkeypatch, real_warm_up, caplog, language, words):
    """The part that says what to install was English in every language, and each press of
    Say was logged as a fault."""
    from soundboard import i18n
    from soundboard.linux import tts as ltts
    monkeypatch.setattr(ltts, "_exe", lambda: None)
    caplog.set_level("INFO")
    was = i18n.current()
    i18n.set_language(language)
    try:
        told, logged = _say(ltts.EspeakTTS(), caplog)
    finally:
        i18n.set_language(was)
    assert told == [words]
    assert logged == ["INFO"]


def test_say_with_an_espeak_that_fails_is_still_a_warning(monkeypatch, real_warm_up, caplog):
    from soundboard.linux import tts as ltts
    monkeypatch.setattr(ltts, "_exe", lambda: "/usr/bin/espeak-ng")
    monkeypatch.setattr(ltts.subprocess, "run", lambda *a, **k: types.SimpleNamespace(
        returncode=1, stdout=b"", stderr=b"no such voice"))
    t = ltts.EspeakTTS()
    t._loaded = True   # (the voices were listed; it's the line that fails)
    told, logged = _say(t, caplog)
    assert told and "no such voice" in told[0]
    assert logged == ["WARNING"]


@pytest.mark.skipif(not __import__("shutil").which("espeak-ng"), reason="needs espeak-ng")
def test_espeak_speaks():
    from soundboard.speech.voices import tts
    t = tts.SapiTTS()
    t._load()   # conftest stubs warm_up outside test_speech.py
    mono, sr = t.synth("--help me", t.voice_for("en"))   # text is never an option
    assert sr > 8000 and len(mono) > sr // 4 and abs(mono).max() > 0.05


def test_a_built_copy_brings_its_own_pactl_where_the_system_has_none(tmp_path, monkeypatch):
    # Ubuntu 26.04's desktop has PipeWire's pulse server but no pactl: the app found no
    # speakers or mics at all; the AppImage carries one (build-linux.sh)
    from soundboard import linux
    bundle = tmp_path / "_internal"
    exe = bundle / linux.PACTL_DIR / "pactl"
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    system = tmp_path / "usr-bin"
    system.mkdir()
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("PATH", str(system))
    monkeypatch.setenv("LD_LIBRARY_PATH", str(bundle))
    assert linux.pactl() == str(exe)
    env = linux.pactl_env()
    assert env["PATH"].split(os.pathsep)[0] == str(exe.parent)   # shells find it by name
    assert env["LD_LIBRARY_PATH"] == str(bundle)                  # with the bundle's libpulse
    # the system's own pactl comes first, with the system's libraries
    own = system / "pactl"
    own.write_text("#!/bin/sh\n")
    own.chmod(0o755)
    assert linux.pactl() == str(own)
    env = linux.pactl_env()
    assert "LD_LIBRARY_PATH" not in env and env["PATH"] == str(system)
    # from source: no bundle, no pactl of its own
    monkeypatch.delattr(sys, "_MEIPASS")
    own.unlink()
    assert linux.pactl() is None


def test_the_bundled_quickjs_is_the_linux_build(tmp_path, monkeypatch):
    from soundboard.online.youtube import jsengine
    assert jsengine.QJS_EXE == "qjs"
    monkeypatch.setattr(jsengine, "QJS_DIR", tmp_path)
    assert jsengine.bundled_qjs() is None
    (tmp_path / "qjs").write_bytes(b"\x7fELF")
    assert jsengine.bundled_qjs() == tmp_path / "qjs"


# ------------------------------------------------------------------ after upstream's split
def test_the_relay_of_a_restarted_copy_isnt_kept_as_the_users_own(monkeypatch):
    from soundboard.online.network import net, netrelay
    for k in (*net.ENV_KEYS, *(k.upper() for k in net.ENV_KEYS)):
        monkeypatch.setenv(k, "")
        monkeypatch.delenv(k)
    monkeypatch.setenv(net.RELAY_MARK, "http://old-relay:1")
    monkeypatch.setenv("http_proxy", "http://old-relay:1")
    monkeypatch.setenv("HTTP_PROXY", "http://old-relay:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://users-own:1")
    monkeypatch.setattr(net, "_env_saved", None)
    net._set_env()
    assert netrelay._set_env is net._set_env is sys.modules["soundboard.linux.net"]._set_env
    assert os.environ[net.RELAY_MARK] == net.relay_url("radio")
    own = net.own_env()
    assert "http_proxy" not in own and "HTTP_PROXY" not in own
    assert own.get("HTTPS_PROXY") == "http://users-own:1" and net.RELAY_MARK not in own


def test_the_parts_of_net_and_library_have_the_linux_functions():
    from soundboard.linux import library as linux_library, net as linux_net
    from soundboard.online.network import netrelay
    from soundboard.sounds.soundfiles import files
    from soundboard.sounds import library
    assert netrelay.child_env is linux_net.child_env and netrelay._set_env is linux_net._set_env
    assert files.recycle is library.recycle is linux_library.recycle


def test_the_relay_waits_on_files_numbered_past_1024():
    """select.select() refuses a file number of 1024 or more on Linux: with that many
    files open the relay dropped what it carried (and MIDI and hotkeys stopped). Theirs
    is poll()'s, with no limit."""
    import resource
    import select
    import socket
    from soundboard.online.network import nethttp, netrelay
    from soundboard.linux import poll_select
    assert netrelay.select.select is nethttp.select.select is poll_select
    assert netrelay.select.POLLIN == select.POLLIN   # the rest is the real module
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft < 1200:
        if hard != resource.RLIM_INFINITY and hard < 1200:
            pytest.skip(f"only {hard} open files allowed here")
        resource.setrlimit(resource.RLIMIT_NOFILE, (1200, hard))
    filler = []
    try:
        while not filler or filler[-1] < 1100:
            filler.append(os.open(os.devnull, os.O_RDONLY))
        a, b = socket.socketpair()
        with a, b:
            assert a.fileno() >= 1024 and b.fileno() >= 1024
            with pytest.raises(ValueError):
                select.select([a], [], [], 0)
            assert poll_select([a, b], [a], [], 0) == ([], [a], [])
            b.sendall(b"x")
            assert poll_select([a, b], [], [], 1) == ([a], [], [])
            b.close()   # closed: as select(), a ValueError (fakeproxy and the relay catch it)
            with pytest.raises(ValueError):
                poll_select([a, b], [], [], 0)
            assert poll_select([a], [], [], 1) == ([a], [], [])   # data, hung up
    finally:
        for fd in filler:
            os.close(fd)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_a_folder_goes_to_the_trash_as_the_uninstaller_asks(tmp_path, monkeypatch):
    from soundboard.sounds.soundfiles import files
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    d = tmp_path / "sounds"
    d.mkdir()
    (d / "a.wav").write_bytes(b"x")
    assert files.recycle(d, warn_if_permanent=True) and not d.exists()


def test_tors_download_is_the_linux_bundle_of_upstreams_version():
    """A new upstream Tor needs its Linux hash here (sha256sums-signed-build.txt of that
    release): a stale one failed every download."""
    from soundboard.online.tools import torget   # (first: its last line imports the Linux one)
    linux_torget = sys.modules["soundboard.linux.torget"]
    assert linux_torget.SHA256_FOR == torget.VERSION
    assert torget.ARCH == linux_torget.bundle_arch()
    assert torget.SHA256 == linux_torget.SHA256S[torget.ARCH]
    for url in (torget.URL, torget.ARCHIVE_URL):
        assert url.endswith(f"/{torget.VERSION}/tor-expert-bundle-linux-{torget.ARCH}-"
                            f"{torget.VERSION}.tar.gz")
    assert not any(".exe" in k for k in torget.KEEP)


@pytest.mark.parametrize("machine, arch", [
    ("x86_64", "x86_64"), ("AMD64", "x86_64"), ("aarch64", "aarch64"), ("arm64", "aarch64"),
    ("riscv64", "x86_64")])
def test_tors_bundle_is_the_one_for_the_machine(machine, arch):
    """ARM64 gets the Tor Project's linux-aarch64 bundle (an x86-64 tor can't run there),
    each with its own signed hash."""
    from soundboard.online.tools import torget  # noqa: F401 - imports the Linux one
    linux_torget = sys.modules["soundboard.linux.torget"]
    assert linux_torget.bundle_arch(machine) == arch
    assert set(linux_torget.SHA256S) == {"x86_64", "aarch64"}
    assert all(len(h) == 64 and int(h, 16) >= 0 for h in linux_torget.SHA256S.values())
    assert len(set(linux_torget.SHA256S.values())) == 2


@pytest.mark.parametrize("module", ["soundboard.online.tools.torget",
                                    "soundboard.speech.voices.customvoices"])
def test_picking_the_machine_s_download_imports_on_its_own(module):
    """`--get-tor` imports torget before anything else: picking the bundle there once
    imported linux.updates directly, which needs core.updates first, and the app died."""
    import subprocess
    r = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_getting_ffmpeg_never_downloads_the_windows_build(monkeypatch):
    from soundboard.linux import ffmpegget as linux_ffmpegget
    from soundboard.online.tools import ffmpegget
    from soundboard.online.network import net
    # (conftest stubs it for every other test)
    monkeypatch.setattr(ffmpegget, "_own_copy", linux_ffmpegget._own_copy)
    monkeypatch.setattr(ffmpegget, "check", lambda: ffmpegget.Health(ffmpegget.MISSING))
    monkeypatch.setattr(ffmpegget, "why_not", lambda: "")
    monkeypatch.setattr(ffmpegget, "winget", lambda: None)
    monkeypatch.setattr(net, "urlopen", lambda *a, **k: pytest.fail("went online"))
    with pytest.raises(ffmpegget.GetError, match="your distribution") as e:
        ffmpegget.fix()
    assert not ffmpegget.worth_retrying(e.value)   # no quiet tries again


def test_a_voice_for_a_language_among_some(monkeypatch):
    from soundboard.linux.tts import EspeakTTS
    t = EspeakTTS()
    t.voices = ["eSpeak A", "eSpeak B", "eSpeak C", "piper:de"]
    t.voice_langs = {"eSpeak A": "en-US", "eSpeak B": "de", "eSpeak C": "pt-BR",
                     "piper:de": "de-DE"}
    assert t.voice_for("de") == "eSpeak B"
    assert t.voice_for("pt-BR") == "eSpeak C" and t.voice_for("pt") == "eSpeak C"
    assert t.voice_for("de", "piper:de") == "piper:de"
    assert t.voice_for("de", "piper:de", among=["eSpeak A", "eSpeak B"]) == "eSpeak B"
    assert t.voice_for("de", among=["eSpeak A"]) == ""


def test_take_lock_is_the_lock_and_running_sees_it(tmp_path, monkeypatch):
    """core/earlystart.py takes the lock before the loading screen, with no Qt: upstream's
    is Windows' mutex, so the early loading screen never came up here."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    from soundboard.core.startup import singleinstance
    from soundboard.linux import singleinstance as lsi
    monkeypatch.setattr(lsi, "_si", lambda: singleinstance)
    monkeypatch.setattr(lsi.take_lock, "fd", None, raising=False)
    assert singleinstance.take_lock is lsi.take_lock
    assert singleinstance.running is lsi.running
    assert singleinstance.running() is False
    assert singleinstance.take_lock() is True
    try:
        assert singleinstance.take_lock() is True   # already this copy's
        assert singleinstance.running() is True
    finally:
        os.close(lsi.take_lock.fd)


def test_a_restart_waits_for_the_old_copy(monkeypatch):
    """Else it finds the old copy's lock, asks it to come to the front, and quits."""
    import subprocess
    import time

    from soundboard.core import app
    from soundboard.linux import appstart
    assert app.wait_for_exit is appstart.wait_for_exit
    old = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.4)"])
    reaper = __import__("threading").Thread(target=old.wait)   # (a zombie still has its pid)
    reaper.start()
    start = time.monotonic()
    app.wait_for_exit([str(old.pid)], seconds=10)
    assert 0.2 < time.monotonic() - start < 5
    reaper.join()
    app.wait_for_exit(["not a number"])
    app.wait_for_exit([])


# ------------------------------------------------------------------ usage count's stacks
def test_a_file_outside_the_install_is_only_outside_on_linux():
    """Upstream's test uses a path on drive D:, which isn't absolute here: the same with a
    Linux one. A script of the user's names no file, folder or function."""
    from soundboard.core.reports import usagetrace
    code = compile("x = 1", "/srv/scripts/my_script.py", "exec")
    assert usagetrace.code_frame(code, 3, "my_script") == usagetrace.OUTSIDE
    code = compile("x", "numpy/core/fromnumeric.py", "eval")   # a frozen copy's own file
    assert usagetrace.code_frame(code, 42, "numpy.core.fromnumeric") == \
        "numpy.core.fromnumeric:42:<module>"
