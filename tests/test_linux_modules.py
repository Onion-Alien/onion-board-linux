"""soundboard/linux/modules.py: an add-on's own environment on Linux (.venv/bin, or
the data folder when the add-on's folder is read-only, as inside the AppImage), and
the python3 it's made from; addons/live-voice/install.sh."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from soundboard.sounds import library
from soundboard.addons import modules

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux add-on environments")

ROOT = Path(__file__).resolve().parent.parent


def _service(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "module.json").write_text(json.dumps({
        "id": "s", "kind": "service", "command": ["{python}", "{dir}/run.py"],
        "install": [["{base_python}", "-m", "venv", "{dir}/.venv"]]}), encoding="utf-8")
    return folder


def _python(env: Path) -> Path:
    py = env / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_bytes(b"")
    return py


def test_the_environment_is_the_folders_own_venv_when_it_can_be_written(tmp_path):
    m = _service(tmp_path / "s")
    (info,) = modules.discover([tmp_path])
    assert info.resolved_command()[0] == "python3" and not info.installed
    py = _python(m / ".venv")
    assert info.resolved_command() == [str(py), f"{m}/run.py"] and info.installed
    assert info._fill("{dir}/.venv", "/usr/bin/python3") == str(m / ".venv")


def test_a_read_only_add_on_keeps_its_environment_in_the_data_folder(tmp_path, monkeypatch):
    """Inside the AppImage the add-on's folder is read-only, and somewhere new each run."""
    m = _service(tmp_path / "mount" / "s")
    real_access = os.access
    monkeypatch.setattr(os, "access", lambda p, mode: False if Path(p) == m
                        else real_access(p, mode))
    (info,) = modules.discover([tmp_path / "mount"])
    env = library.APP_DIR / "envs" / "s"
    assert modules.env_dir(m) == env
    assert info._fill("{dir}/.venv", "/usr/bin/python3") == str(env)   # the venv step
    assert not info.installed
    py = _python(env)
    assert info.installed and info.resolved_command() == [str(py), f"{m}/run.py"]


def test_an_unpacked_appimage_keeps_environments_in_the_data_folder(tmp_path, monkeypatch):
    """--appimage-extract-and-run (or no FUSE) unpacks the AppImage to a temporary
    folder: writable, but gone at the next start. Found on Fedora: AI voices' venv
    went into /tmp/appimage_extracted_*."""
    appdir = tmp_path / "appimage_extracted_1"
    m = _service(appdir / "usr" / "lib" / "onionboard" / "modules" / "s")
    monkeypatch.setenv("APPDIR", str(appdir))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert modules.env_dir(m) == library.APP_DIR / "envs" / "s"
    monkeypatch.setattr(sys, "frozen", False)              # from source: its own .venv
    assert modules.env_dir(m) == m / ".venv"


def test_programs_of_the_system_get_its_own_library_path(monkeypatch):
    """PyInstaller points LD_LIBRARY_PATH at the bundle; Fedora's python3 then loaded
    the bundle's libraries and `python3 -m venv` failed setting up pip (AI voices
    didn't install). Add-on installs and the voice helpers get the user's own path."""
    from soundboard.online.network import net
    from soundboard.linux import host_env
    bundle = "/tmp/_MEI123"
    monkeypatch.setattr(sys, "_MEIPASS", bundle, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", f"{bundle}:{bundle}/PySide6/Qt/lib:/opt/mine")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    assert host_env()["LD_LIBRARY_PATH"] == "/opt/mine"
    assert net.child_env("addons")["LD_LIBRARY_PATH"] == "/opt/mine"
    monkeypatch.setenv("LD_LIBRARY_PATH", bundle)
    assert "LD_LIBRARY_PATH" not in net.child_env("addons")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/local/lib")   # the user had one set
    assert host_env()["LD_LIBRARY_PATH"] == "/usr/local/lib"
    assert "LD_LIBRARY_PATH_ORIG" not in host_env()
    assert "127.0.0.1" in net.child_env("addons")["no_proxy"]      # upstream's part kept


def test_the_appimage_builds_environments_from_a_new_enough_python3(monkeypatch):
    found = {"python3.12": "/usr/bin/python3.12", "python3": "/usr/bin/python3"}
    versions = {"/usr/bin/python3.12": (3, 12), "/usr/bin/python3": (3, 10)}
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(modules.shutil, "which", found.get)
    import soundboard.linux.modules as lm
    monkeypatch.setattr(lm, "_version", versions.get)
    assert modules.base_python() == "/usr/bin/python3.12"
    found.pop("python3.12")
    assert modules.base_python() is None              # only a 3.10: too old
    monkeypatch.delattr(sys, "frozen")
    assert modules.base_python() == sys.executable   # from source: the app's own


@pytest.mark.parametrize("name, download", [("live-voice", "--download base.en"),
                                            ("ai-voices", "--download")])
def test_install_sh_makes_the_environment_where_the_app_looks(tmp_path, name, download):
    """install.sh with a stand-in python3 that records what it was asked to do."""
    addon = tmp_path / name
    addon.mkdir()
    for f in ("install.sh", "requirements.txt"):
        (addon / f).write_bytes((ROOT / "addons" / name / f).read_bytes())
    (addon / "install.sh").chmod(0o755)
    calls = tmp_path / "calls.txt"
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    # "python3 -m venv DIR" makes DIR/bin/python, a copy of this same stand-in
    fake = fake_bin / "python3"
    fake.write_text(f"""#!/bin/sh
echo "$0 $*" >> "{calls}"
case "$1" in
  -c) exit 0 ;;
  -m) [ "$2" = venv ] && mkdir -p "$3/bin" && cp "$0" "$3/bin/python" ;;
esac
exit 0
""")
    fake.chmod(0o755)
    import shutil
    for tool in ("mkdir", "cp", "dirname", "basename"):   # and no other python on PATH
        (fake_bin / tool).symlink_to(shutil.which(tool))
    env = {"PATH": str(fake_bin), "HOME": str(tmp_path)}
    r = subprocess.run(["/bin/sh", str(addon / "install.sh"), "--quiet"], env=env,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = calls.read_text().splitlines()
    assert any(" -m venv .venv" in x for x in lines)
    assert any(x.startswith(".venv/bin/python -m pip install") for x in lines)
    assert any(x.startswith(f".venv/bin/python helper.py {download}") for x in lines)


def test_every_add_on_with_an_install_bat_has_an_install_sh():
    for bat in (ROOT / "addons").glob("*/install.bat"):
        sh = bat.with_name("install.sh")
        assert sh.is_file() and os.access(sh, os.X_OK), sh


def test_ai_voices_card_lists_the_voices_once_installed(qapp, tmp_path):
    """test_aivoice.py's card test with the Linux environment (.venv/bin/python)."""
    from soundboard.speech.ai.aivoice import AiVoiceController
    from soundboard.features.voice.ai.aivoicepanel import AiVoicePanel
    from engine.dsp.voicefx import VoiceChain
    folder = tmp_path / "ai-voices"
    folder.mkdir()
    for f in ("module.json", "voices.json"):
        (folder / f).write_bytes((ROOT / "addons" / "ai-voices" / f).read_bytes())
    _python(folder / ".venv")
    (folder / "model").mkdir()
    for f in ("stream.onnx", "speaker.onnx", "voices.npz"):
        (folder / "model" / f).write_bytes(b"x")
    (info,) = modules.discover([tmp_path])
    p = AiVoicePanel(AiVoiceController(VoiceChain(), lambda e: None), {"voice": "pixie"}, [info])
    try:
        assert not p.ready_box.isHidden() and p.b_get.isHidden()
        assert len(p.voices) >= 3 and p.current_voice() == "pixie"
    finally:
        p.shutdown()
        p.deleteLater()


def test_an_addon_is_made_from_the_systems_python_never_a_download(monkeypatch, tmp_path):
    """Upstream gets a Python from nuget.org when the PC has none: a Windows one."""
    from soundboard.linux import modules as linux_modules
    from soundboard.online.tools import pyget
    monkeypatch.setattr(pyget, "get", lambda *a: pytest.fail("downloaded a Python"))
    monkeypatch.setattr(linux_modules, "base_python", lambda: "/usr/bin/python3")
    assert pyget.for_module(tmp_path, print) == "/usr/bin/python3"
    monkeypatch.setattr(linux_modules, "base_python", lambda: None)
    with pytest.raises(pyget.GetError, match="package manager"):
        pyget.for_module(tmp_path, print)
    # no packages for that python3: upstream then gets Windows' and starts over, for ever here
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert not pyget.get_instead(tmp_path, "/usr/bin/python3", print)


# ------------------------------------------------------------------ set up, half made, broken
def _info(folder: Path) -> modules.ModuleInfo:
    (info,) = modules.discover([folder.parent])
    return info


def _cfg(env: Path, home: Path, version: str = "3.12.3") -> None:
    (env / "pyvenv.cfg").write_text(f"home = {home}\nversion = {version}\n", encoding="utf-8")


def test_an_install_cut_off_by_the_app_closing_isnt_taken_for_installed(tmp_path):
    info = _info(_service(tmp_path / "mods" / "s"))
    _python(info.path / ".venv")
    assert info.installed
    (info.path / modules.INSTALLING).touch()
    assert not info.installed


def test_an_environment_whose_python_is_gone_is_broken(tmp_path):
    info = _info(_service(tmp_path / "mods" / "s"))
    assert not info.broken                      # never set up: nothing broke
    _python(info.path / ".venv")
    assert not info.broken                      # no pyvenv.cfg: can't tell
    home = tmp_path / "usr" / "bin"
    home.mkdir(parents=True)
    _cfg(info.path / ".venv", home)
    assert info.broken and not info.installed   # that Python isn't there
    (home / "python3.13").write_bytes(b"")
    assert info.broken                          # upgraded: 3.13 can't read 3.12's packages
    (home / "python3.12").write_bytes(b"")
    assert not info.broken and info.installed


def test_a_dangling_link_to_the_python_is_broken(tmp_path):
    info = _info(_service(tmp_path / "mods" / "s"))
    py = info.path / ".venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.symlink_to(tmp_path / "gone" / "python3.12")
    _cfg(info.path / ".venv", tmp_path / "gone")
    assert info.broken and not info.installed


def test_a_real_environment_isnt_broken(tmp_path):
    info = _info(_service(tmp_path / "mods" / "s"))
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(info.path / ".venv")],
                   check=True, timeout=120)
    assert not info.broken and info.installed


def _steps(info, *steps):
    info.install_steps = [list(s) for s in steps]
    return info


MAKE = ("import pathlib; p = pathlib.Path({env!r}) / 'bin'; p.mkdir(parents=True, exist_ok=True); "
        "(p / 'python').write_bytes(b'')")
FAIL = "import sys; sys.exit(1)"


@pytest.fixture
def online(monkeypatch):
    from soundboard.core.reports import usage
    from soundboard.online.network import net
    monkeypatch.setattr(usage, "used", lambda *a: None)
    monkeypatch.setattr(net, "allowed", lambda feature: True)
    monkeypatch.setattr(modules, "STEP_RETRY_WAIT_S", (0, 0), raising=False)


def test_a_failed_update_keeps_the_working_environment(tmp_path, online):
    info = _info(_service(tmp_path / "mods" / "s"))
    _python(info.path / ".venv")
    _steps(info, (sys.executable, "-c", FAIL, "-m", "pip"))
    assert not modules.install(info, print)
    assert info.installed


def test_only_the_speech_model_failing_keeps_the_environment(tmp_path, online):
    info = _info(_service(tmp_path / "mods" / "s"))
    env = info.path / ".venv"
    _steps(info, (sys.executable, "-c", MAKE.format(env=str(env))),
           (sys.executable, "-c", FAIL, "helper.py", "--download", "x"))
    assert not modules.install(info, print)
    assert info.installed


def _read_only(monkeypatch, folder: Path):
    real_access = os.access
    monkeypatch.setattr(os, "access", lambda p, mode: False if Path(p) == folder
                        else real_access(p, mode))


def test_a_failed_first_install_kept_elsewhere_leaves_nothing_half_made(tmp_path, online,
                                                                        monkeypatch):
    m = _service(tmp_path / "mods" / "s")
    _read_only(monkeypatch, m)
    info = _info(m)
    env = modules.env_dir(m)
    _steps(info, (sys.executable, "-c", MAKE.format(env=str(env))),
           (sys.executable, "-c", FAIL, "-m", "pip"))
    assert not modules.install(info, print)
    assert not env.exists() and not info.installed


def test_a_broken_environment_kept_elsewhere_is_made_again(tmp_path, online, monkeypatch):
    m = _service(tmp_path / "mods" / "s")
    _read_only(monkeypatch, m)
    info = _info(m)
    env = modules.env_dir(m)
    _python(env)
    (env / "old.txt").write_text("from the Python that's gone")
    _cfg(env, tmp_path / "gone")
    assert info.broken
    _steps(info, (sys.executable, "-c", MAKE.format(env=str(env))))
    assert modules.install(info, print)
    assert not (env / "old.txt").exists()


def test_removing_an_environment_kept_elsewhere_removes_it(tmp_path, monkeypatch):
    m = _service(tmp_path / "mods" / "s")
    _read_only(monkeypatch, m)
    info = _info(m)
    _python(modules.env_dir(m))
    modules.remove_env(info)
    assert not modules.env_dir(m).exists() and not info.installed


def test_the_ai_voice_preview_runs_the_environments_own_python(tmp_path):
    from soundboard.speech.ai import aipreview
    info = _info(_service(tmp_path / "mods" / "s"))
    assert aipreview._venv_python(info) == info.path / ".venv" / "bin" / "python"


def test_install_repairs_a_broken_environment(tmp_path, online):
    info = _info(_service(tmp_path / "mods" / "s"))
    env = info.path / ".venv"
    _python(env)
    (env / "old.txt").write_text("x")
    _cfg(env, tmp_path / "gone")
    _steps(info, (sys.executable, "-c", MAKE.format(env=str(env))))
    assert modules.install(info, print)
    assert not (env / "old.txt").exists() and info.installed


def test_the_voice_card_offers_repair_for_a_broken_addon(qapp, tmp_path):
    from soundboard.speech.ai.aivoice import AiVoiceController
    from soundboard.features.voice.ai.aivoicepanel import AiVoicePanel
    from engine.dsp.voicefx import VoiceChain
    info = _info(_service(tmp_path / "mods" / "ai-voices"))
    info.id = "ai-voices"
    _python(info.path / ".venv")
    _cfg(info.path / ".venv", tmp_path / "gone")
    p = AiVoicePanel(AiVoiceController(VoiceChain(), lambda e: None), {}, [info])
    try:
        assert not p.b_install.isHidden() and p.b_install.text() == "Repair"
    finally:
        p.deleteLater()


def test_ai_voices_with_its_piper_can_read_the_language_voices(tmp_path):
    """bin/python's layout: lib/python3.x/site-packages."""
    from soundboard.speech.voices import piper
    info = _info(_service(tmp_path / "mods" / "ai-voices"))
    (info.path / "reader.py").write_text("")
    _python(info.path / ".venv")
    assert not piper.can_read(info)
    (info.path / ".venv" / "lib" / "python3.12" / "site-packages" / "piper").mkdir(parents=True)
    assert piper.can_read(info)

