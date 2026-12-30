"""Linux side of soundboard.audio.appaudio: one program's sound (the Apps tab), or every
program's but Onion Board's (instant replay), from PipeWire.

Each program's playback is a PipeWire stream node ("Stream/Output/Audio", with the
process id that made it). `pw-record --target <node>` records a copy of one node: the
program keeps playing where it was. A program can have several nodes (a browser: one
per tab playing), and they come and go, so AppCapture looks for its nodes again every
RESCAN_S, runs a recorder per node and mixes them.

Needs PipeWire (pw-dump, pw-record); on plain PulseAudio supported() says so.
Levels for the Apps tab's meters aren't available without capturing every program,
so PeakWatcher reports none and the rows show their playing / quiet state instead.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable

import numpy as np

from soundboard.i18n import _

log = logging.getLogger(__name__)

__all__ = ["supported", "list_apps", "recording_apps", "someone_talking",
           "default_output_name", "process_path",
           "process_started", "is_running", "root_pid", "another_copy", "running",
           "PeakWatcher", "AppCapture", "_process_table"]

SR = 48000
RESCAN_S = 1.0
CHUNK = 480                # frames per read: 10 ms
PREBUFFER = SR // 25       # 40 ms per stream before mixing starts, against jitter
MAX_BUFFER = SR // 4       # a stream more than 250 ms ahead (clock drift): drop the oldest
TIMEOUT_S = 5.0


def _a():
    from engine.capture import appaudio
    return appaudio


def supported() -> tuple[bool, str]:
    if not (shutil.which("pw-dump") and shutil.which("pw-record")):
        return False, _("Capturing a program's audio needs PipeWire (with its pw-dump and "
                        "pw-record tools, in the pipewire or pipewire-bin package).")
    return True, ""


# ------------------------------------------------------------------ processes
def process_path(pid: int, exe: str = "") -> str:
    """(`exe`: upstream's check on a cached path; this one reads /proc every time.)"""
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except OSError:
        return ""


def process_started(pid: int) -> int | None:
    """When the process started (clock ticks since the PC did), None if it's gone. With
    the pid it names one process for good: a reused pid starts at another time."""
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            return int(f.read().rsplit(")", 1)[1].split()[19])   # (field 22, starttime)
    except (OSError, IndexError, ValueError):
        return None


def is_running(pid: int, started: int | None = None) -> bool:
    """False once the process has exited or, with `started` (process_started), once its
    pid belongs to a newer process."""
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            fields = f.read().rsplit(")", 1)[1].split()
        if fields[0] == "Z":
            return False
        return started is None or int(fields[19]) == started
    except (OSError, IndexError, ValueError):
        return False


def _ppid(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            return int(f.read().rsplit(")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        return 0


# Linux names of the shared helpers the Windows version folds into the program that
# started them (Steam's store and overlay, Qt WebEngine's renderer)
HELPERS = {"steamwebhelper", "qtwebengineprocess"}
_upstream = sys.modules["engine.capture.appaudio"]   # this runs at its end
_upstream.HELPER_EXES.update(HELPERS)
_upstream_root_pid = _upstream.root_pid


def _process_table(pids=None) -> dict[int, tuple[int, str]]:
    """pid -> (parent pid, program name in lower case), as the Windows table, for
    `pids` and their parents up the tree (all root_pid reads), or with no `pids` for
    every process this user can look at (the Discord check asks for all of them).
    init / systemd are left out, so nothing is taken for a program they started."""
    table: dict[int, tuple[int, str]] = {}
    if pids is None:
        try:
            pids = [int(d) for d in os.listdir("/proc") if d.isdigit()]
        except OSError:
            return table
    for pid in pids:
        while pid > 1 and pid not in table:
            name = os.path.basename(process_path(pid)).lower()
            if not name or name == "systemd":
                break
            table[pid] = (_ppid(pid), name)
            pid = table[pid][0]
    return table


def running() -> dict[int, str]:
    """pid -> program name (lower case) of every process this user can look at: the
    Apps tab tells a program that went quiet from one that closed (upstream: {} off
    Windows, so every quiet program looked closed)."""
    out: dict[int, str] = {}
    try:
        pids = [int(d) for d in os.listdir("/proc") if d.isdigit()]
    except OSError:
        return out
    for pid in pids:
        name = os.path.basename(process_path(pid)).lower()
        if name:
            out[pid] = name
    return out


def root_pid(pid: int, table=None) -> int:
    """The top of the process's tree of the same program (a browser's tab processes
    -> the browser), a shared helper going to the program that started it: the
    Windows version's rules, on a table of this system's processes."""
    return _upstream_root_pid(pid, _process_table([pid]) if table is None else table)


def another_copy(path: str, same: Callable[[str], bool]) -> int | None:
    """The program at `path` still running as another process, now that the one it was
    known by has gone: that one's root_pid, None if there's none (upstream: always None
    off Windows, so a program that restarted lost its card and wasn't sent any more)."""
    exe = os.path.basename(path).lower()
    if not exe:
        return None
    table = _process_table()
    for pid, (_parent, name) in table.items():
        if name == exe and is_running(pid) and same(process_path(pid)):
            root = root_pid(pid, table)
            return root if is_running(root) else pid
    return None


def _in_tree(pid: int, root: int) -> bool:
    seen = 0
    while pid > 1 and seen < 64:
        if pid == root:
            return True
        pid = _ppid(pid)
        seen += 1
    return False


# ------------------------------------------------------------------ PipeWire
def pw_dump() -> list:
    """PipeWire's objects (pw-dump), [] if it can't be asked. Decoded an object at a
    time (radio.loads_gently): one json.loads of the few hundred kB is a single C call
    that holds Python's lock, and the audio callbacks wait for it."""
    try:
        p = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=TIMEOUT_S)
        if p.returncode != 0 or not p.stdout.strip():
            return []
        from soundboard.features.radio.radio import loads_gently
        dump = loads_gently(p.stdout)
        return dump if isinstance(dump, list) else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        log.debug("pw-dump failed", exc_info=True)
        return []


def stream_nodes(dump: list | None = None) -> list[dict]:
    """Playback streams: [{serial, pid, app, binary, state, sink}]."""
    if dump is None:
        dump = pw_dump()
    out = []
    for o in dump:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        info = o.get("info") or {}
        props = info.get("props") or {}
        if props.get("media.class") != "Stream/Output/Audio":
            continue
        try:
            pid = int(props.get("application.process.id") or 0)
        except (TypeError, ValueError):
            pid = 0
        out.append({"serial": str(props.get("object.serial") or o.get("id")), "pid": pid,
                    "app": str(props.get("application.name") or ""),
                    "binary": str(props.get("application.process.binary") or ""),
                    "state": str(info.get("state") or ""),
                    "sink": str(props.get("target.object") or props.get("node.target") or "")})
    return out


def list_apps(strict: bool = False, alive: dict[int, str] | None = None,
              meters: dict | None = None) -> list:
    """Every program with a playback stream, this process left out, grouped by
    process tree (App.pid is the tree's root). `strict`: pw-dump failing raises ComError
    rather than reading as "nothing plays" (which would stop every capture and drop the
    rows). `alive` is filled with every running process, as running() gives. `meters`
    is Windows' level meters: none here (see the module's note)."""
    App = _a().App
    me = os.getpid()
    apps: dict[int, object] = {}
    if alive is not None:
        alive.update(running())
    dump = pw_dump() if strict else None
    if strict and not dump:   # (a working PipeWire always lists its core and clients)
        raise _a().ComError(0, "pw-dump gave nothing")
    nodes = [n for n in stream_nodes(dump)
             if n["pid"] and n["pid"] != me and not _in_tree(n["pid"], me)]
    table = _process_table(n["pid"] for n in nodes)
    for n in nodes:
        root = root_pid(n["pid"], table)
        app = apps.get(root)
        if app is None:
            path = process_path(root)
            exe = os.path.basename(path) or n["binary"] or n["app"] or f"pid {root}"
            app = apps[root] = App(pid=root, exe=exe, path=path, title=n["app"])
        app.session_pids.add(n["pid"])
        app.active = app.active or n["state"] == "running"
    return sorted(apps.values(), key=lambda a: (not a.active, a.name.lower()))


def recording_apps(device: str, mine: bool = False, dump: list | None = None) -> list:
    """The programs recording the recording device named `device` (its description,
    as the device lists show it: "Onion Board Cable Output", "Onion Board Mic"), this
    process left out unless `mine`: who hears what the board sends (Discord, a game, a
    browser).
    PipeWire links each recording stream ("Stream/Input/Audio") to the source it
    records, whatever the program asked for ("Default" too). A Wine / Proton
    program is named by its Windows .exe, so Listeners can look in the game's folder
    for its voice library; the desktop's own programs get no path (nothing to scan).
    Safe from any thread."""
    if not device:
        return []
    if dump is None:
        dump = pw_dump()
    props: dict[int, dict] = {}
    clients: dict[int, dict] = {}
    links = []
    for o in dump:
        kind = o.get("type")
        info = o.get("info") or {}
        if kind == "PipeWire:Interface:Node":
            props[o.get("id")] = info.get("props") or {}
        elif kind == "PipeWire:Interface:Client":
            clients[o.get("id")] = info.get("props") or {}
        elif kind == "PipeWire:Interface:Link":
            links.append((info.get("output-node-id"), info.get("input-node-id")))
    sources = {i for i, p in props.items()
               if str(p.get("media.class", "")).startswith("Audio/Source")
               and device in (p.get("node.description"), p.get("node.name"))}
    streams = {b for a, b in links if a in sources
               and props.get(b, {}).get("media.class") == "Stream/Input/Audio"}
    me = os.getpid()
    found = []
    for n in sorted(streams):
        # a program on the PulseAudio API (Discord, browsers) has its process on the
        # stream; a native PipeWire one (pw-record, OBS) on its client, where
        # pipewire.sec.pid is the sound server's own word for it
        p = props[n]
        c = clients.get(p.get("client.id"), {})
        try:
            pid = int(p.get("application.process.id") or c.get("pipewire.sec.pid")
                      or c.get("application.process.id") or 0)
        except (TypeError, ValueError):
            pid = 0
        p = {**c, **p}
        if pid and (mine or (pid != me and not _in_tree(pid, me))):
            found.append((pid, p))
    from soundboard.linux.voicesdk import _is_system, exe_of
    App = _a().App
    table = _process_table(pid for pid, _p in found)
    apps: dict[int, object] = {}
    for pid, p in found:
        root = root_pid(pid, table)
        app = apps.get(root)
        if app is None:
            path = exe_of(pid) or process_path(root)
            exe = os.path.basename(path.replace("\\", "/")) or str(
                p.get("application.process.binary") or p.get("application.name")
                or f"pid {root}")
            app = apps[root] = App(pid=root, exe=exe, path="" if _is_system(path) else path,
                                   title=str(p.get("application.name") or ""), active=True,
                                   devices=[device])
        app.session_pids.add(pid)
    return list(apps.values())


# noise removers and effects that hold the mic open all day: not somebody talking
ALWAYS_RECORDING = ("easyeffects", "noisetorch", "cadmus", "pavucontrol", "carla", "jamesdsp")


def someone_talking(dump: list | None = None) -> bool:
    """Another program records from any mic: a call, a game's voice chat, a recording.
    False when it can't tell (no PipeWire). Safe from any thread."""
    if dump is None:
        dump = pw_dump()
    mics = {str(p.get("node.name") or "") for o in dump
            if o.get("type") == "PipeWire:Interface:Node"
            and (p := (o.get("info") or {}).get("props") or {})
            and str(p.get("media.class", "")).startswith("Audio/Source")}
    return any(not a.exe.lower().startswith(ALWAYS_RECORDING)
               for mic in mics for a in recording_apps(mic, dump=dump))


def default_output_name() -> str | None:
    """Onion Board's own mic can be the only output left (the headset unplugged): that's
    nothing to listen on, so it isn't an answer."""
    from soundboard.linux import audio, directmic
    name = audio.default_now("output")
    return None if name == directmic.SINK_DESC else name


class PeakWatcher:
    """No per-program meters on Linux (see the module's note): peak() is None, so the
    Apps tab falls back to each program's playing state."""

    def __init__(self, interval: float = 0.05, rescan: float = 1.5):
        self.interval, self.rescan = interval, rescan

    def peak(self, pid: int) -> float | None:
        return None

    def list_for(self, done) -> bool:
        """Never running here: the Apps tab lists the programs itself."""
        return False

    def start(self):
        pass

    def stop(self):
        pass


# ------------------------------------------------------------------ capture
class _Reader:
    """One `pw-record --target <serial>`, its audio queued as (n, 2) float32."""

    def __init__(self, serial: str):
        self.serial = serial
        self.buf: deque[np.ndarray] = deque()
        self.frames = 0
        self.primed = False
        self.lock = threading.Lock()
        self.proc = subprocess.Popen(
            ["pw-record", "--target", serial, "--rate", str(SR), "--channels", "2",
             "--format", "f32", "--latency", "20ms",
             "--properties", "{ application.name = \"Onion Board\" node.dont-reconnect = true }",
             "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.thread = threading.Thread(target=self._read, daemon=True,
                                       name=f"pw-record-{serial}")
        self.thread.start()

    def _read(self):
        rest = b""
        while True:
            try:
                b = self.proc.stdout.read(8 * CHUNK)
            except (OSError, ValueError):
                break
            if not b:
                break
            b = rest + b
            n = len(b) // 8
            rest = b[n * 8:]
            if n:
                x = np.frombuffer(b[:n * 8], np.float32).reshape(n, 2).copy()
                with self.lock:
                    self.buf.append(x)
                    self.frames += n
                    while self.frames > MAX_BUFFER and len(self.buf) > 1:
                        self.frames -= len(self.buf.popleft())

    def take(self, n: int) -> np.ndarray | None:
        """`n` frames (padded with silence if short), or None while still priming."""
        with self.lock:
            if not self.primed:
                if self.frames < PREBUFFER:
                    return None
                self.primed = True
            out = np.zeros((n, 2), np.float32)
            got = 0
            while got < n and self.buf:
                x = self.buf[0]
                k = min(n - got, len(x))
                out[got:got + k] = x[:k]
                got += k
                if k == len(x):
                    self.buf.popleft()
                else:
                    self.buf[0] = x[k:]
            self.frames -= got
            return out

    @property
    def alive(self) -> bool:
        return self.proc.poll() is None

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.thread.join(1)


class AppCapture:
    """Same interface as the Windows AppCapture: `start(wait=)`, `stop(wait=)`,
    `join()`, `running`, `ready`, `error`, `ended`, `frames`, and
    `sink((n, 2) float32 at 48 kHz)` called from its
    own thread. include_tree=False captures every program *but* `pid`'s tree (instant
    replay passes its own pid)."""

    def __init__(self, pid: int, sink, include_tree: bool = True, name: str = ""):
        self.pid, self.sink, self.include_tree = int(pid), sink, include_tree
        self.name = name or str(pid)
        self.error: str | None = None
        self.ended = False
        self.frames = 0
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._readers: dict[str, _Reader] = {}
        self._thread = threading.Thread(target=self._run, name=f"appcapture-{pid}",
                                        daemon=True)

    def start(self, timeout: float = 6.0, wait: bool = True) -> bool:
        """With wait=False it returns once the thread is going: `ready` turns True
        when the first pw-record readers are up, or `error` says why not."""
        if self.include_tree and not is_running(self.pid):   # whatever the sound server
            self.error = _("That program isn't running any more.")
            self.ended = True
            return False
        ok, why = supported()
        if not ok:
            self.error = why
            return False
        self._thread.start()
        if not wait:
            return True
        if not self._ready.wait(timeout):
            self.error = _("PipeWire didn't answer in time. Switch Send on to try again.")
            self.stop()
            return False
        return self.error is None

    def stop(self, wait: bool = True):
        """With wait=False it only asks the thread to end; the sink gets nothing more
        either way (a new capture of the same program can start at once)."""
        self._stop.set()
        if wait:
            self.join(3)

    def join(self, timeout: float = 3.0):
        if self._thread.is_alive() and threading.current_thread() is not self._thread:
            self._thread.join(timeout)

    @property
    def running(self) -> bool:
        return self._thread.is_alive() and self.error is None and not self.ended

    @property
    def ready(self) -> bool:
        return self._ready.is_set() and self.error is None

    def _wanted(self) -> set[str]:
        me = os.getpid()
        out = set()
        for n in stream_nodes():
            if not n["pid"]:
                continue
            mine = _in_tree(n["pid"], self.pid)
            if self.include_tree and mine:
                out.add(n["serial"])
            elif not self.include_tree and not mine and not _in_tree(n["pid"], me):
                out.add(n["serial"])
        return out

    def _sync(self):
        want = self._wanted()
        for s in list(self._readers):
            r = self._readers[s]
            if s not in want or not r.alive:
                r.stop()
                del self._readers[s]
        for s in want - set(self._readers):
            try:
                self._readers[s] = _Reader(s)
            except OSError as e:
                log.warning("app capture %s: pw-record wouldn't start: %s", self.name, e)

    def _run(self):
        try:
            self._sync()
            self._ready.set()
            next_scan = time.monotonic() + RESCAN_S
            t0 = time.monotonic()
            emitted = 0
            while not self._stop.wait(0.01):
                now = time.monotonic()
                if now >= next_scan:
                    self._sync()
                    next_scan = now + RESCAN_S
                    if self.include_tree and not is_running(self.pid):
                        self.ended = True
                        log.info("app capture %s: the program closed", self.name)
                        return
                n = int((now - t0) * SR) - emitted
                if n <= 0:
                    continue
                emitted += n
                parts = [x for x in (r.take(n) for r in list(self._readers.values()))
                         if x is not None]
                if not parts:
                    continue
                mix = parts[0] if len(parts) == 1 else np.sum(parts, axis=0)
                if self._stop.is_set():   # stopped without waiting: not our sink any more
                    return
                self.frames += n
                try:
                    self.sink(mix)
                except Exception:  # noqa: BLE001 - a bad block mustn't end the capture
                    log.exception("app capture %s: sink failed", self.name)
        except Exception as e:  # noqa: BLE001
            from soundboard.core.diagnostics import errors
            self.error = errors.plain(e)
            log.exception("app capture %s failed", self.name)
        finally:
            self._ready.set()
            for r in self._readers.values():
                r.stop()
            self._readers.clear()
