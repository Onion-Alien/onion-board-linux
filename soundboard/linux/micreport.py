"""Linux side of soundboard.online.services.micreport: what a failed "Straight into my
mic" sends. Upstream's log is Windows' (the registry, the effect's DLL, the admin step):
here it was one "no attribute 'WinDLL'" after another and said nothing about the PC.

Here it's what linux/directmic.py depends on: which sound server and session manager, what
the sound server says is the default input, how the last try to be the default went, and
what our own state file says. No names: a device's own name has its serial number or its
Bluetooth address in it, its description often its owner's name, so each is only its kind
(usb, pci, bluetooth, a program's), channels, rate and state. `pactl info` also gives the
user and the PC's name: only the lines in INFO are taken from it.
"""
from __future__ import annotations

import os
import platform
import re
import time
from pathlib import Path

from soundboard.linux import directmic

INFO = ("Server Name", "Server Version", "Default Sample Specification")
# what can manage the default input, or set one of its own, by its program's name
# (/proc/*/comm: 15 letters)
PROGRAMS = ("pipewire", "pipewire-pulse", "wireplumber", "pipewire-media-session",
            "pulseaudio", "easyeffects", "pulseeffects", "noisetorch", "jamesdsp",
            "carla", "cadmus", "jackd", "jackdbus", "helvum", "qpwgraph", "pavucontrol")
# words in the name of a program's own virtual mic (never the name itself)
VIRTUAL = ("easyeffects", "pulseeffects", "nui_mic", "noisetorch", "rnnoise", "jamesdsp",
           "echo-cancel", "echo_cancel", "filter-chain", "onionboard")
_PROFILE = re.compile(r"(?:mono|stereo|analog|iec958|digital|hdmi|pro|multichannel|surround|"
                      r"voice|chat|fallback|input|output|\d{1,2}|-)+")

active = True   # tests of upstream's own log switch it off (tests/platform_hooks.py)


def kind(name: str) -> str:
    """What a sound server's device name says it is, without the name."""
    if not name:
        return "none"
    if name.startswith("@"):
        return "none (the server has no default)"
    if directmic.is_ours(name):
        return "Onion Board Mic" if name == directmic.SOURCE else "Onion Board Mic's input"
    if name.endswith(".monitor"):
        return "monitor of " + kind(name[:-len(".monitor")])
    if name.startswith("bluez"):
        return "bluetooth"
    m = re.match(r"alsa_(?:input|output)\.(usb|pci|platform|firewire)", name)
    if m:
        profile = name.rsplit(".", 1)[-1]
        return m[1] + (f" ({profile})" if _PROFILE.fullmatch(profile) else "")
    low = name.lower()
    return next((f"virtual ({w})" for w in VIRTUAL if w in low), "other")


def _info() -> dict[str, str]:
    p = directmic._pactl("info")
    if p is None or p.returncode != 0:
        return {}
    pairs = (ln.partition(": ") for ln in p.stdout.splitlines())
    return {k.strip(): v.strip() for k, _colon, v in pairs}


def _programs() -> list[str]:
    on = set()
    for f in Path("/proc").glob("[0-9]*/comm"):
        try:
            on.add(f.read_text(errors="replace").strip())
        except OSError:
            pass   # ended meanwhile
    return [p for p in PROGRAMS if p[:15] in on]


def _system() -> str:
    d = {}
    for f in ("/etc/os-release", "/usr/lib/os-release"):
        try:
            text = Path(f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        d = dict(re.findall(r'^(ID|VERSION_ID)="?([\w.-]*)"?$', text, re.M))
        break
    desktop = re.sub(r"[^\w:+-]", "", os.environ.get("XDG_CURRENT_DESKTOP", ""))[:40]
    session = os.environ.get("XDG_SESSION_TYPE", "")
    return (f"{d.get('ID') or '?'} {d.get('VERSION_ID') or '(rolling)'}, "
            f"{platform.machine()}, desktop {desktop or '?'}, "
            f"session {session if session in ('x11', 'wayland', 'tty') else '?'}")


def _devices(what: str, default: str) -> list[str]:
    p = directmic._pactl("list", "short", what)
    if p is None or p.returncode != 0:
        return ["(can't list them)"]
    mine = directmic.user_mic()
    out = []
    for ln in p.stdout.splitlines():
        f = ln.split("\t")
        if len(f) < 2 or (what == "sources" and f[1].endswith(".monitor")):
            continue
        marks = [m for m, on in (("the default", f[1] == default),
                                 ("your mic", f[1] == mine)) if on]
        spec = f[3] if len(f) > 3 and re.fullmatch(r"[\w ]{1,40}", f[3]) else ""
        state = f[4] if len(f) > 4 and re.fullmatch(r"[A-Z]{1,12}", f[4]) else ""
        out.append(", ".join(filter(None, (kind(f[1]), spec, state, *marks))))
    return out or ["(none)"]


def _state_line() -> str:
    path = directmic._state_path()
    if not path.exists():
        return "none"
    st = directmic._state()
    if not st:
        return "can't be read"
    return (f"on: {bool(st.get('on'))}, picked by hand: {bool(st.get('by_hand'))}, "
            f"your mic: {kind(directmic.user_mic())}")


def verdict(server: bool, state: dict, there: bool, default: str) -> str:
    if not directmic._have_pactl():
        return "no-pactl"
    if not server:
        return "no-sound-server"
    if not state.get("on"):
        return "not-set-up"
    if not there:
        return "mic-not-there"
    if default == directmic.SOURCE:
        return "works-now"
    return {"refused": "default-refused", "not done": "default-not-done",
            "taken back": "default-taken-back"}.get(directmic.last_try["default"],
                                                    "another-default")


def look() -> tuple[str, list[str]]:
    """(the verdict, the log's lines)."""
    from soundboard import linux
    from soundboard.linux import audio
    info = _info()
    default = info.get("Default Source", "")
    there = directmic.exists()
    exe = linux.pactl()
    holder = directmic._holder
    said = re.sub(r"[^\w .,:;()'-]", "", str(directmic.last_try["said"]))[:80]
    lines = [f"system: {_system()}",
             "pactl: " + ("none" if exe is None else
                          "the app's own" if exe == linux.bundled_pactl() else "the system's"),
             *(f"{k.lower()}: {info.get(k, '?')[:80]}" for k in INFO),
             f"running: {', '.join(_programs()) or '?'}",
             f"default input: {kind(default)}",
             f"default output: {kind(info.get('Default Sink', ''))}",
             "last try to be the default: " + directmic.last_try["default"]
             + (f" ({said})" if said else ""),
             f"our state file: {_state_line()}",
             f"our mic is there: {there}, modules: {len(directmic._modules())}, "
             f"holder: {holder is not None and holder.poll() is None}, "
             f"device watcher: {audio.watch.alive}",
             *(f"output: {d}" for d in _devices("sinks", info.get("Default Sink", ""))),
             *(f"input: {d}" for d in _devices("sources", default))]
    time.sleep(1.0)
    later = directmic.default_source()
    lines.append("default input, 1 s later: " + ("the same" if later == default else kind(later)))
    return verdict(bool(info), directmic._state(), there, later), lines


def build(why: str, mic: str) -> str:
    """The whole log for one failure, the verdict on top."""
    from soundboard import __version__
    from soundboard.linux import audio
    v, lines = look()
    picked = next((kind(d.pulse) for d in audio.devices()
                   if d.kind == "input" and d.name == mic), "not there now")
    return "\n".join([f"Onion Board {__version__}, Linux, mic set-up failed: {why}",
                      f"mic picked: {picked if mic else 'none'}",
                      f"verdict: {v}", "", *lines])


def patch(module):
    """`module` is upstream's micreport: its build() makes this log here."""
    orig = module.build

    def linux_build(kind: str, mic: str, guid: str | None = None, own_mic=None) -> str:
        if not active:
            return orig(kind, mic, guid, own_mic)
        return module.scrub(build(kind, mic))

    module.build = linux_build
