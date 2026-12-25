"""Linux support. The Windows modules (winkeys, midi, appaudio…) stay as they are
upstream apart from two small hooks, so new upstream releases merge cleanly:

  at the top     a Windows DLL becomes `NoDLL(...)` off Windows, so the module
                 still imports (its portable parts: tables, parsing, pure helpers)
  at the bottom  `from soundboard.linux.<name> import *` replaces the Windows-only
                 functions and classes with the Linux ones

`NoDLL` accepts the `.argtypes` / `.restype` set-up a module does at import time;
calling anything on it raises, so a Windows path that wasn't overridden fails loudly
instead of silently doing nothing.
"""
from __future__ import annotations

import errno
import os
import select as _select_mod
import sys
from typing import Any

# poll() and the POLL* flags are Linux-only; the type check runs on Windows' stubs
_select: Any = _select_mod

WIN = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")


class _NoFunc:
    def __init__(self, name: str):
        self.__name__ = name

    def __call__(self, *_a, **_k):
        raise OSError(f"{self.__name__} is Windows-only")


class NoDLL:
    """Stands in for ctypes.WinDLL(name) off Windows."""

    def __init__(self, name: str, *_a, **_k):
        self._name = name
        self._funcs: dict[str, _NoFunc] = {}

    def __getattr__(self, attr: str) -> Any:   # (Any: a type checker sees Windows' own)
        if attr.startswith("__"):
            raise AttributeError(attr)
        f = self._funcs.get(attr)
        if f is None:
            f = self._funcs[attr] = _NoFunc(f"{self._name}.{attr}")
        return f


class NoReg:
    """Stands in for the winreg module off Windows, so a Windows-only module still
    imports: its constants (HKEY_CURRENT_USER, KEY_READ…) are 0, any call raises."""

    def __getattr__(self, attr: str) -> Any:   # (Any: a type checker sees winreg's own)
        if attr.startswith("__"):
            raise AttributeError(attr)
        return 0 if attr.isupper() else _NoFunc(f"winreg.{attr}")


def seat(module: str, linux_module) -> None:
    """The end-of-module hook for an upstream module that split into parts (engine,
    library, net, ...): `from soundboard.linux.x import *` only writes that module's own
    globals, and the parts it reads from would keep the Windows code. Going through
    setattr, the module's own __setattr__ sets each name in the part that has it."""
    target = sys.modules[module]
    for name in linux_module.__all__:
        setattr(target, name, getattr(linux_module, name))


def through_upstream(name: str, upstream: str) -> None:
    """A Linux hook module (`name`) imported on its own, before the upstream module it
    patches: import that one now; its last line imports `name` afresh, and that copy
    is the one everyone gets (the import system returns what sys.modules holds)."""
    if upstream in sys.modules:
        return
    import importlib
    del sys.modules[name]
    importlib.import_module(upstream)


class _WhenImported:
    """(sys.meta_path) Calls fn(module) right after `name` is first imported."""

    def __init__(self, name: str, fn):
        self.name, self.fn = name, fn

    def find_spec(self, name, path=None, target=None):
        if name != self.name:
            return None
        sys.meta_path.remove(self)   # (before find_spec: it would ask this finder again)
        import importlib.util
        spec = importlib.util.find_spec(name)
        if spec is None or spec.loader is None:
            return spec
        loader, fn = spec.loader, self.fn

        class Then:
            def create_module(self, spec):
                return loader.create_module(spec)

            def exec_module(self, module):
                loader.exec_module(module)
                fn(module)
        # settable at run time; the stub calls it read-only
        spec.loader = Then()  # pyright: ignore[reportAttributeAccessIssue]
        return spec


def when_imported(name: str, fn) -> None:
    """fn(module) now if `name` is imported, else as soon as it is: a Linux patch for a
    module the app imports late (tests/test_lazy_imports.py) without importing it early."""
    if name in sys.modules:
        fn(sys.modules[name])
    else:
        sys.meta_path.insert(0, _WhenImported(name, fn))


def win_dll(name: str, **kw) -> Any:
    """ctypes.WinDLL(name, **kw) on Windows, a NoDLL elsewhere."""
    if WIN:
        import ctypes
        return ctypes.WinDLL(name, **kw)
    return NoDLL(name)


def winfunctype(*args):
    """ctypes.WINFUNCTYPE on Windows; CFUNCTYPE elsewhere (never called by Windows)."""
    import ctypes
    return (ctypes.WINFUNCTYPE if WIN else ctypes.CFUNCTYPE)(*args)


def data_home() -> str:
    """$XDG_DATA_HOME, or ~/.local/share."""
    import os
    from pathlib import Path
    return os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")


# What 2.12.0 beta 1 left in ~/OnionBoard: the start breadcrumb and the early crash file
# were written before APPDATA pointed at the data folder (soundboard/__init__.py now sets
# it first).
STRAY_FILES = frozenset({"starting.txt", "native-crash.txt", "startup-stall.txt"})


def tidy_stray_home_folder() -> bool:
    """Remove ~/OnionBoard when it holds nothing but those files (anything else in it:
    left alone). True when it was removed."""
    from pathlib import Path
    stray = Path.home() / "OnionBoard"
    try:
        if stray.is_symlink() or not stray.is_dir():
            return False
        if stray.resolve() == (Path(data_home()) / "OnionBoard").resolve():
            return False
        files = list(stray.iterdir())
        if any(f.name not in STRAY_FILES or not f.is_file() or f.is_symlink() for f in files):
            return False
        for f in files:
            f.unlink()
        stray.rmdir()
        return True
    except OSError:
        return False


def config_home() -> str:
    """$XDG_CONFIG_HOME, or ~/.config."""
    import os
    from pathlib import Path
    return os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")


RESET = "PYINSTALLER_RESET_ENVIRONMENT"   # PyInstaller's: a copy started with it begins afresh


def free_library_path() -> None:
    """In a built copy: put the library path back as the user had it, in this process's
    own environment, so for every program started from here (also by Qt and yt-dlp).

    PyInstaller's loader points LD_LIBRARY_PATH at the bundle before it starts Python.
    The PC's own programs then loaded the bundle's older libraries: Arch's ffmpeg stopped
    with exit 127 ("symbol lookup error: libass.so.9: undefined symbol
    FcConfigSetDefaultSubstitute"), so the app called a good FFmpeg broken; node and gio
    too. The app itself needs the variable no longer: the system's loader read it once,
    when the process started, and keeps using that.

    The app's own copies (the helpers, a restart) do need the bundle's path. Started from
    a running copy, PyInstaller's loader takes it as already set; RESET makes it set
    everything up afresh. LD_LIBRARY_PATH_ORIG stays when the user had a path: yt-dlp puts
    that one back for the programs it starts."""
    bundle = getattr(sys, "_MEIPASS", None)
    if not getattr(sys, "frozen", False) or not bundle:
        return
    path = host_env().get("LD_LIBRARY_PATH")
    if path is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = path
    os.environ[RESET] = "1"


def host_env(env: dict[str, str] | None = None,
             bundle: str | None = None) -> dict[str, str]:
    """`env` (default: this process's) for a program of the user's own system started
    from a built copy: the library path PyInstaller's loader pointed at the bundle is
    put back as it was. With the bundle's path, Fedora's python3 loaded the bundle's
    older libraries and `python3 -m venv` couldn't set up pip, so add-ons (AI voices)
    didn't install from the AppImage. The Qt folders PyInstaller's PySide6 hook set go too:
    the desktop's own Qt programs would look for their plugins in the bundle. From source:
    `env` as it is."""
    import os
    env = dict(os.environ if env is None else env)
    bundle = bundle if bundle is not None else getattr(sys, "_MEIPASS", None)
    if "LD_LIBRARY_PATH_ORIG" in env:
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG")
    elif "LD_LIBRARY_PATH" in env and bundle:
        root = os.path.abspath(bundle)
        keep = [p for p in env["LD_LIBRARY_PATH"].split(os.pathsep)
                if p and not os.path.abspath(p).startswith(root)]
        if keep:
            env["LD_LIBRARY_PATH"] = os.pathsep.join(keep)
        else:
            del env["LD_LIBRARY_PATH"]
    for k in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        if bundle and os.path.abspath(env.get(k) or "/").startswith(os.path.abspath(bundle)):
            del env[k]
    return env


PACTL_DIR = "pactl-bin"   # in a built copy: the pactl the build ships (build-linux.sh)


def bundled_pactl(bundle: str | None = None) -> str | None:
    """The pactl a built copy carries, if there's one."""
    import os
    bundle = bundle if bundle is not None else getattr(sys, "_MEIPASS", None)
    if not bundle:
        return None
    p = os.path.join(bundle, PACTL_DIR, "pactl")
    return p if os.access(p, os.X_OK) else None


def pactl() -> str | None:
    """The pactl the app runs (the sound server's device lists, the cable, the mic):
    the system's (pulseaudio-utils), else the one a built copy carries. Ubuntu 26.04's
    desktop runs PipeWire's pulse server but has no pactl: the app found no speakers
    or mics at all there."""
    import shutil
    return shutil.which("pactl") or bundled_pactl()


def pactl_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for pactl, and for shells that call it by name: the system's
    own pactl gets the system's libraries (host_env); the bundle's gets the bundle's
    (its libpulse) and has its folder on PATH."""
    import os
    import shutil
    env = dict(os.environ if env is None else env)
    if shutil.which("pactl", path=env.get("PATH")):
        return host_env(env)
    exe = bundled_pactl()
    if exe:
        env["PATH"] = os.path.dirname(exe) + os.pathsep + env.get("PATH", "")
        # (this process's own has it no longer: free_library_path)
        env["LD_LIBRARY_PATH"] = os.path.dirname(os.path.dirname(exe))
    return env


def use_bundled_portaudio() -> str | None:
    """In a built copy, make sounddevice load the PortAudio the build ships
    (build-linux.sh: ALSA only, no JACK) instead of searching the system for one.

    sounddevice asks ctypes.util.find_library("portaudio"), which only knows the
    system's libraries: without the distribution's libportaudio2 (most desktops)
    the app stopped at start with "PortAudio library not found", and with it the
    app ran on that copy, not its own. Returns the path used, or None (from source,
    or no bundled copy). Must run before sounddevice is imported."""
    import os
    if not getattr(sys, "frozen", False):
        return None
    path = os.path.join(getattr(sys, "_MEIPASS", ""), "libportaudio.so.2")
    if not os.path.isfile(path):
        return None
    import ctypes.util
    find = ctypes.util.find_library
    if getattr(find, "_bundled", None) == path:
        return path

    def find_library(name):
        return path if name == "portaudio" else find(name)
    find_library._bundled = path
    ctypes.util.find_library = find_library
    return path


# Where distributions keep the certificate authorities, as one file or a hashed folder
CA_FILES = (
    "/etc/ssl/certs/ca-certificates.crt",                  # Debian, Ubuntu, Arch, Gentoo
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",   # Fedora, RHEL
    "/etc/pki/tls/certs/ca-bundle.crt",                    # older Fedora, RHEL
    "/etc/ssl/ca-bundle.pem",                              # openSUSE
    "/etc/ssl/cert.pem",                                   # Alpine, Arch
)
CA_DIRS = ("/etc/ssl/certs", "/etc/pki/tls/certs")


def use_system_certificates(files=CA_FILES, dirs=CA_DIRS) -> str | None:
    """Point OpenSSL at this distribution's certificate authorities when its built-in
    place has none.

    A built copy carries the build machine's OpenSSL (Ubuntu's), which looks in
    /usr/lib/ssl; Fedora keeps them under /etc/pki, so every secure connection
    (update check, radio, voice downloads) failed with "certificate verify failed".
    Sets SSL_CERT_FILE (or SSL_CERT_DIR), which Python, Qt and FFmpeg's OpenSSL all
    read, and returns what it set; leaves a user's own setting and a working
    default alone."""
    import os
    import ssl
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return None
    paths = ssl.get_default_verify_paths()
    if os.path.isfile(paths.openssl_cafile or ""):
        return None
    capath = paths.openssl_capath or ""
    if os.path.isdir(capath) and any(n.endswith(".0") for n in os.listdir(capath)):
        return None
    for f in files:
        if os.path.isfile(f):
            os.environ["SSL_CERT_FILE"] = f
            return f
    for d in dirs:
        if os.path.isdir(d) and any(n.endswith(".0") for n in os.listdir(d)):
            os.environ["SSL_CERT_DIR"] = d
            return d
    return None


def selftest_problems() -> list[str]:
    """What `--selftest` checks on top of upstream's on Linux (a built copy)."""
    problems = []
    if LINUX and getattr(sys, "frozen", False):
        import os
        import sounddevice
        here = os.path.realpath(getattr(sys, "_MEIPASS", ""))
        lib = os.path.realpath(sounddevice._libname)
        if os.path.dirname(lib) != here:
            problems.append(f"PortAudio came from {lib}, not the build's own")
    return problems


if not WIN:
    free_library_path()   # before the app starts any other program
    use_bundled_portaudio()
    use_system_certificates()
    # Every "%APPDATA%\OnionBoard" in the app (library, splash, tor, ytdl…) reads the
    # APPDATA variable: pointing it at the XDG data folder puts all of it in
    # ~/.local/share/OnionBoard without touching those modules. app.py imports this
    # package before anything reads it.
    import os as _os
    _os.environ.setdefault("APPDATA", data_home())
    if LINUX:
        tidy_stray_home_folder()
    # the app's Windows wording, reworded for Linux as it reaches the screen
    # (soundboard/linux/wording.py: one table, no edits in the upstream modules)
    from soundboard.linux import wording as _wording
    _wording.install_with_qt()
    # ...and in every language: the catalogs' texts the wording changes take their
    # Linux translations (soundboard/linux/lang.py, assets/lang/linux/)
    from soundboard.linux import lang as _lang
    when_imported("soundboard.i18n", _lang.install)
    # the dock's icon: a .desktop file and an icon file the desktop can find
    from soundboard.linux import dockicon as _dockicon
    when_imported("soundboard.ui.kit.appearance.theme", _dockicon.install)
    # Clean mic: RNNoise as librnnoise.so (soundboard/linux/cleanmic.py)
    from soundboard.linux import cleanmic as _cleanmic
    when_imported("engine.dsp.voicefx.cleanmic", _cleanmic.install)


def poll_select(rlist, wlist, xlist, timeout: float | None = None):
    """select.select() for sockets, pipes and devices, by poll(): the same answer, and
    the same ValueError for a closed socket (fileno() -1), for any file number. Linux's
    select() refuses a file number of 1024 or more, and an app that has the radio's
    globe, a few windows and their threads open can be past that."""
    wanted: dict[int, int] = {}
    for items, event in ((rlist, _select.POLLIN), (wlist, _select.POLLOUT),
                         (xlist, _select.POLLPRI)):
        for obj in items:
            fd = _fd(obj)
            if fd < 0:
                raise ValueError(f"file descriptor cannot be a negative integer ({fd})")
            wanted[fd] = wanted.get(fd, 0) | event
    poller = _select.poll()
    for fd, events in wanted.items():
        poller.register(fd, events)
    ms = None if timeout is None else max(0, int(timeout * 1000 + 0.999))
    got = dict(poller.poll(ms))
    if any(ev & _select.POLLNVAL for ev in got.values()):
        raise OSError(errno.EBADF, os.strerror(errno.EBADF))
    # select() counts a hung-up or failed file as readable and writable, poll() apart
    done = _select.POLLHUP | _select.POLLERR
    return ([o for o in rlist if got.get(_fd(o), 0) & (_select.POLLIN | done)],
            [o for o in wlist if got.get(_fd(o), 0) & (_select.POLLOUT | done)],
            [o for o in xlist if got.get(_fd(o), 0) & _select.POLLPRI])


def _fd(obj) -> int:
    return obj if isinstance(obj, int) else obj.fileno()

