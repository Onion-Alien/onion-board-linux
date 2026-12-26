"""The log a failed "Straight into my mic" sends on Linux (soundboard/linux/micreport.py):
what the sound server says, and nobody's name."""
from __future__ import annotations

import subprocess
import sys

import pytest

from soundboard.linux import audio
from soundboard.linux import directmic as ldm
from soundboard.linux import micreport as lmr
from soundboard.online.services import micreport

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux only")

USB = "alsa_input.usb-Maker_Gaming_Headset_A1B2C3D4E5-00.mono-fallback"
BT = "bluez_input.AA_BB_CC_DD_EE_FF.0"
ANSWERS = {
    ("info",): "Server String: /run/user/1000/pulse/native\nUser Name: zelda\n"
               "Host Name: zeldas-pc\nServer Name: PulseAudio (on PipeWire 1.4.2)\n"
               "Server Version: 15.0.0\nDefault Sample Specification: float32le 2ch 48000Hz\n"
               f"Default Sink: bluez_output.AA_BB_CC_DD_EE_FF.1\nDefault Source: {USB}\n"
               "Cookie: 1234:5678\n",
    ("list", "short", "sinks"):
        "50\tbluez_output.AA_BB_CC_DD_EE_FF.1\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n"
        f"60\t{ldm.SINK}\tPipeWire\tfloat32le 2ch 48000Hz\tRUNNING\n",
    ("list", "short", "sources"):
        f"51\t{USB}\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n"
        f"52\t{BT}\tPipeWire\ts16le 1ch 16000Hz\tSUSPENDED\n"
        "53\teasyeffects_source\tPipeWire\tfloat32le 2ch 48000Hz\tIDLE\n"
        "54\tZeldas secret mic\tPipeWire\tfloat32le 2ch 48000Hz\tIDLE\n"
        f"61\t{ldm.SOURCE}\tPipeWire\tfloat32le 2ch 48000Hz\tIDLE\n",
    ("list", "short", "modules"): "",
}


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(ldm, "_pactl", lambda *a: subprocess.CompletedProcess(
        a, 0, ANSWERS.get(a, ""), ""))
    monkeypatch.setattr(ldm, "_have_pactl", lambda: True)
    monkeypatch.setattr(lmr.time, "sleep", lambda s: None)
    monkeypatch.setattr(audio, "devices", lambda: [
        audio.Device(1, "input", USB, "Zelda's Gaming Headset Mono", 48000, 1)])
    monkeypatch.setattr(micreport, "build", micreport.build)   # (put back afterwards)
    lmr.patch(micreport)
    ldm._save(on=True, by_hand=True, user_mic=USB)
    monkeypatch.setitem(ldm.last_try, "default", "refused")
    monkeypatch.setitem(ldm.last_try, "said", "Failure: Not supported")


def test_the_linux_log_says_what_the_sound_server_says(server):
    text = micreport.build("default-kept", "Zelda's Gaming Headset Mono")
    for want in ("Linux, mic set-up failed: default-kept", "mic picked: usb (mono-fallback)",
                 "verdict: default-refused", "server name: PulseAudio (on PipeWire 1.4.2)",
                 "last try to be the default: refused (Failure: Not supported)",
                 "default input: usb (mono-fallback)", "default output: bluetooth",
                 "input: usb (mono-fallback), s16le 1ch 48000Hz, RUNNING, the default, your mic",
                 "input: bluetooth, s16le 1ch 16000Hz, SUSPENDED",
                 "input: virtual (easyeffects)", "input: other", "input: Onion Board Mic",
                 "our state file: on: True, picked by hand: True, your mic: usb (mono-fallback)",
                 "our mic is there: True"):
        assert want in text, want
    assert micreport.verdict("default-kept", [("x", text)]) == "default-refused"


def test_it_names_nobody(server):
    text = micreport.build("default-kept", "Zelda's Gaming Headset Mono").lower()
    for gone in ("zelda", "a1b2c3d4e5", "aa_bb", "headset", "/run/user", "1234:5678", "secret",
                 "windll", "windows"):
        assert gone not in text, gone


@pytest.mark.parametrize("change,want", [
    (lambda m: m.setattr(ldm, "_have_pactl", lambda: False), "no-pactl"),
    (lambda m: m.setattr(ldm, "_pactl", lambda *a: None), "no-sound-server"),
    (lambda m: ldm._save(on=False), "not-set-up"),
    (lambda m: m.setattr(ldm, "exists", lambda: False), "mic-not-there"),
    (lambda m: m.setattr(ldm, "default_source", lambda: ldm.SOURCE), "works-now"),
    (lambda m: m.setitem(ldm.last_try, "default", "ours"), "another-default"),
])
def test_the_verdicts(server, monkeypatch, change, want):
    change(monkeypatch)
    assert f"verdict: {want}\n" in micreport.build("not-running", "")
