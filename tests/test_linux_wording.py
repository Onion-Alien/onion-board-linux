"""soundboard/linux/wording.py: the app's Windows wording, reworded on Linux as it
reaches the screen; and every "Windows" string in the source is either reworded or
never shown on Linux."""
import ast
import html
import re
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux wording")

ROOT = Path(__file__).resolve().parent.parent


def test_phrases_are_reworded_anywhere_in_a_text_and_html_escaped():
    from soundboard.linux.wording import linux
    assert linux("Sounds kept in it go to the Windows Recycle Bin.") == \
        "Sounds kept in it go to the Trash."
    shown = html.escape("You hear your sounds on X now: it's Windows' default output.")
    assert "the system&#x27;s default output" in linux(shown)
    assert linux(r"see the log in %APPDATA%\OnionBoard.").endswith("/OnionBoard.")
    assert "%APPDATA%" not in linux(r"see the log in %APPDATA%\OnionBoard.")
    assert linux("Nothing Windows-ish here") == "Nothing Windows-ish here"
    assert linux("In Discord, pick CABLE Output as the mic.") == \
        "In Discord, pick Onion Board Cable Output as the mic."
    assert linux(None) is None and linux(3) == 3


def test_short_texts_are_reworded_only_when_whole():
    from soundboard.linux.wording import linux
    assert linux("Windows default") == "Default voice"
    assert linux("Windows default output") == "Windows default output"
    assert linux("Install the free virtual cable") == "Make the virtual cable"


def test_hotkeys_name_the_super_key():
    from soundboard.linux.wording import linux
    from soundboard.features.settings.settings import pretty_key
    assert linux(pretty_key("ctrl+windows+x")) == "Ctrl+Super+X"
    assert linux(pretty_key("left windows")) == "Left Super"


def test_qt_calls_put_linux_wording_on_screen(qapp):
    from PySide6.QtWidgets import QComboBox, QLabel, QPushButton
    assert QLabel("Gone to the Windows Recycle Bin.").text() == "Gone to the Trash."
    label = QLabel()
    label.setText("Couldn't change Windows startup — x")
    assert label.text() == "Couldn't change starting at sign-in — x"
    b = QPushButton("Windows default")
    b.setToolTip("Restart the speech engine to pick up new Windows voices")
    assert b.text() == "Default voice" and "new voices" in b.toolTip()
    combo = QComboBox()
    combo.addItem("Windows default", "Windows default")   # the item's data stays as it is
    assert (combo.itemText(0), combo.itemData(0)) == ("Default voice", "Windows default")


def test_static_message_boxes_are_reworded():
    """QMessageBox.information(parent, title, text): conftest stubs the real ones in
    every test, so the wrapper is checked on a stand-in."""
    from soundboard.linux import wording
    seen = []

    class Box:
        @staticmethod
        def information(parent, title, text, *rest):
            seen.append((title, text))
            return 1
    wording._wrap_static(Box, "information", (1, 2))
    assert Box.information(None, "Windows default", "Windows denied access (x).") == 1
    Box.information(None, title="t", text="Windows reported a problem.")
    assert seen == [("Default voice", "Access was denied (x)."),
                    ("t", "The system reported a problem.")]


# ---------------------------------------------------------------- the source

WORDS = re.compile(r"\bWindows\b|Task Manager|Recycle Bin|%APPDATA%|taskbar|VB-Cable|vb-audio"
                   r"|CABLE (Input|Output)|Voicemeeter")

# strings that say Windows but never reach the screen on Linux: (file, start) → why
NOT_ON_LINUX = {
    ("engine/capture/appaudio.py", ""): "Windows' capture (Linux: soundboard/linux/appaudio.py)",
    ("soundboard/core/startup/autostart.py", "Software\\Microsoft"): "registry keys",
    ("soundboard/features/setup/wizard/setupwizard.py", "Software\\Microsoft"): "registry keys",
    ("soundboard/core/diagnostics/applog.py", "Windows:  "):
        "the log's header (the value says Linux)",
    ("soundboard/online/youtube/ytdl.py", "Mozilla/5.0"): "the web user agent",
    ("soundboard/speech/voices/tts.py", ""):
        "Windows speech (Linux: eSpeak, soundboard/linux/tts.py)",
    ("soundboard/speech/voices/winvoices.py", ""): "Windows' voice installs",
    ("soundboard/features/voice/voicepanel.py", ""):
        "Windows' voice installs (hidden: linux/ui.py)",
    ("engine/playback/engine.py", "vb-audio"): "a device-name hint for spotting cables",
    ("soundboard/online/network/net.py",
     "Installing the virtual cable from the app is switched off"):
        "the cable download's switch, hidden on Linux (linux/ui.py): nothing downloads",
    ("soundboard/core/diagnostics/procdetail.py", "Windows thread pool"): "Windows' thread names "
        "(procdetail reads threads on Windows only)",
    ("soundboard/online/services/aichat.py", "Windows Credential Manager"): "an OSError the Voice "
        "design dialog catches (the key just isn't remembered)",
    ("soundboard/speech/ai/voicetrainer.py", "C:\\Windows"): "Windows' nvidia-smi folder",
    ("soundboard/features/setup/devices/virtualmicbox.py", ""):
        "the mic effect's virtual-mic warning: "
        "Linux's mic is its own (linux/directmic.py), never a virtual mic's",
    ("soundboard/features/settings/settings.py",
     "The setup guide's Install button downloads VB-Cable"):
        "the cable download switch's hint, hidden on Linux (linux/ui.py)",
    # the setup guide's VB-Cable installer: its steps and outcomes (Linux makes its
    # cable: linux/ui.py's install_cable); the rest of the guide does show
    ("soundboard/features/setup/wizard/setupwizard.py", "Click Yes when Windows asks"):
        "installer step",
    ("soundboard/features/setup/wizard/setupwizard.py", "Click <b>Yes</b> when Windows asks"):
        "installer step",
    ("soundboard/features/setup/guides/whatsnew.py", "On Windows, on a network it calls Public"):
        "a past release's note, said to be Windows' (Linux can't tell a Public network)",
    ("soundboard/features/setup/wizard/setupwizard.py",
     "<span style='color:{colour}'>The cable installer"):
        "installer outcome",
    ("soundboard/features/setup/wizard/setupwizard.py",
     "<span style='color:{colour}'>Couldn't start the cable"):
        "installer outcome",
    ("soundboard/features/setup/wizard/setupwizard.py",
     "<b style='color:{colour}'>✓ Installed.</b>"):
        "installer outcome",
    ("soundboard/features/setup/wizard/setupwizard.py",
     "<b style='color:{colour}'>That didn't work.</b>"):
        "installer outcome",
    ("soundboard/features/setup/wizard/setupwizard.py",
     "<b style='color:{colour}'>It still isn't showing"):
        "installer outcome (no restart on Linux)",
    ("soundboard/features/routing/miccontrol.py", "A window opened that downloads VB-Cable"):
        "the VB-Cable installer (linux/ui.py)",
    ("soundboard/features/routing/miccontrol.py", "Windows wouldn't run PowerShell"):
        "the VB-Cable installer (linux/ui.py)",
    ("soundboard/features/routing/miccontrol.py", "Some games just use Windows' main mic"):
        "the mic control panel (Linux sets the default mic: linux/ui.py)",
    ("soundboard/features/routing/miccontrol.py", "(voice chat in many games asks Windows"):
        "the mic control panel (Linux sets the default mic: linux/ui.py)",
    ("soundboard/features/routing/miccontrol.py", "Windows' Smart App Control is blocking"):
        "Windows' Smart App Control on the mic effect (linux/directmic.py has no effect file)",
    ("engine/mic/directmic.py", "Windows' Smart App Control is blocking"):
        "Windows' Smart App Control on the mic effect (linux/directmic.py has no effect file)",
    ("soundboard/ui/window/notices/statuscontrol.py",
     "Windows isn't running Onion Board on this mic"):
        "the mic effect never ran (linux/directmic.py: installed_on() is empty, so never)",
    ("engine/mic/micdiag.py", ""): "the mic effect's start log (Windows' mic effect only)",
    ("engine/playback/enginedevices.py", "Windows' audio service isn't running"):
        "Windows' audio service (asked of its service manager: none on Linux)",
    ("engine/capture/appmics.py", "not Windows"): "a reason in the mic effect's start log",
    ("soundboard/core/diagnostics/applog.py", "Windows-"):
        "the log's Windows version line (only on Windows)",
    ("soundboard/features/setup/guides/whatsnew.py", "When Windows blocks Onion Board in your mic"):
        "a past release's note, about Windows",
    ("soundboard/features/routing/miccontrol.py", "You clicked <b>No</b>"):
        "Windows' admin prompt answered No (Linux asks nothing)",
    ("soundboard/features/routing/miccontrol.py", "Updating Onion Board's part of your mic"):
        "the mic effect's update (never 'outdated' here)",
    # VB-Cable's removal: offered only when its own setup program is on the PC
    ("engine/mic/cableremove.py", ""): "VB-Cable's removal (its setup program: never on Linux)",
    ("soundboard/features/routing/miccontrol.py", "Removing… click Yes"): "VB-Cable's removal",
    ("soundboard/features/routing/miccontrol.py", "✓ The virtual cable is removed"):
        "VB-Cable's removal",
    ("soundboard/ui/window/windowbuild.py", "Uninstalls VB-Cable"): "VB-Cable's removal",
    ("soundboard/ui/window/windowbuild.py", "<b>You don't need the virtual cable any more</b>"):
        "VB-Cable's removal",
    # moved or new upstream: the reason as for its neighbours above
    ("engine/playback/devicelist.py", "vb-audio"): "a device-name hint for spotting cables",
    ("engine/mic/cableformat.py", "vb-audio"): "a device-name hint for spotting cables",
    ("soundboard/control/api/remote.py", "Windows couldn't say whether"):
        "Windows' network types (_network_refusal: Windows only)",
    ("soundboard/core/diagnostics/exitwatch.py", "(?:Windows )"): "patterns read from a crash log",
    ("soundboard/core/diagnostics/exitwatch.py", "Windows fatal"): "patterns read from a crash log",
    ("soundboard/core/diagnostics/exitwatch.py", "Fatal Python error|"):
        "patterns read from a crash log",
    ("soundboard/core/reports/usagenames.py", "taskbar-buttons"):
        "a usage event's name, never shown",
    ("engine/mic/micbase.py", "SOFTWARE\\Microsoft"): "registry keys",
    ("engine/mic/micstate.py", "Software\\Microsoft"): "registry keys",
    ("soundboard/online/network/netconfig.py",
     "Installing the virtual cable from the app is switched"):
        "the cable download's switch, hidden on Linux (linux/ui.py): nothing downloads",
    ("soundboard/online/youtube/ytsites.py", "Mozilla/5.0"): "the web user agent",
    ("soundboard/sounds/boards/packs.py", "Windows XP "): "a meme sound's own name",
    ("soundboard/sounds/boards/packs.py", "The 87 most-played meme sounds"):
        "a meme sound's own name",
    ("soundboard/ui/kit/failreport.py", "Windows {major}"):
        "only with feedback.windows_version(): empty off Windows",
    ("soundboard/features/setup/devices/audiorecovery.py",
     "Onion Board adds a small helper to Windows"):
        "the mic helper's switch, hidden on Linux (linux/ui.py)",
    ("soundboard/features/setup/devices/audiorecovery.py", "Off: Windows asks for permission"):
        "the mic helper's switch, hidden on Linux (linux/ui.py)",
    ("soundboard/features/setup/wizard/cablestep.py", "Software\\Microsoft"): "registry keys",
    ("soundboard/features/setup/wizard/cablestep.py", "Click <b>Yes</b> when Windows asks"):
        "installer step",
    ("soundboard/features/setup/wizard/cablestep.py",
     "<span style='color:{colour}'>The cable installer"):
        "installer outcome",
    ("soundboard/features/setup/wizard/cablestep.py",
     "<span style='color:{colour}'>Couldn't start the cable"):
        "installer outcome",
    ("soundboard/features/setup/wizard/cablestep.py", "<b style='color:{colour}'>✓ Installed.</b>"):
        "installer outcome",
    ("soundboard/features/setup/wizard/cablestep.py",
     "<b style='color:{colour}'>That didn't work.</b>"):
        "installer outcome",
    ("soundboard/features/setup/wizard/cablestep.py",
     "<b style='color:{colour}'>It still isn't showing"):
        "installer outcome (no restart on Linux)",
    ("soundboard/features/setup/guides/whatsnew.py", "Did 2.16.0 switch you to Voicemeeter"):
        "2.17.0's note: Linux leaves it out (linux/ui.py patch_whats_new)",
    ("soundboard/features/setup/guides/whatsnew.py", "It recovers by itself when Windows' sound"):
        "2.17.0's note: Linux leaves it out (linux/ui.py patch_whats_new)",
    ("soundboard/features/setup/guides/whatsnew.py", "The mic effect repairs itself, with no"):
        "2.18.0's note: Linux leaves it out (linux/ui.py patch_whats_new)",
    ("soundboard/features/setup/guides/whatsnew.py", "They install and start even when Windows"):
        "a past release's note, about Windows",
    ("soundboard/features/setup/guides/whatsnew.py", "If Windows switches your sound"):
        "a past release's note, about Windows",
    ("soundboard/features/setup/guides/whatsnew.py", "Windows' file window opens again"):
        "a past release's note, about Windows",
    ("soundboard/features/voice/speech/speechlangs.py", "Installing the {language} voice"):
        "voice installs",
    ("soundboard/features/routing/devicecontrol.py", "Windows plays your PC's sound"):
        "VB-Cable as the default output (cableformat.is_cable_input: never Linux's cable)",
    ("soundboard/features/routing/devicecontrol.py", "Windows had switched"):
        "VB-Cable as the default output (cableformat.is_cable_input: never Linux's cable)",
    ("soundboard/features/routing/miccontrol.py", "The helper is removed"):
        "the mic helper's switch, hidden on Linux (linux/ui.py)",
    ("soundboard/features/routing/miccontrol.py", "The helper is still there"):
        "the mic helper's switch, hidden on Linux (linux/ui.py)",
    ("soundboard/features/setup/setupbuild.py", "Uninstalls VB-Cable"): "VB-Cable's removal",
    ("soundboard/win/systools.py", "C:\\Windows"): "a path, Windows' own tools",
    ("soundboard/ui/window/ffmpegcontrol.py", "Through Windows' winget"):
        "FFmpeg's download: never on Linux (linux/ui.py patch_ffmpeg)",
    # Windows-only parts
    ("soundboard/core/upkeep/cleanup.py", ""): "OnionBoardCleanup.exe, a Windows tool",
    ("engine/mic/michelper.py", ""): "the mic effect's admin helper",
    ("soundboard/features/setup/discordtalk.py", "not on Windows"):
        "an error for the log (Discord's lock)",
    ("soundboard/features/setup/devices/micupdate.py", ""):
        "the mic effect's update (never 'outdated' here)",
    ("soundboard/ui/window/notices/statuscontrol.py",
     "<b style='color:{colour}'>Update your mic part"):
        "the mic effect's update (never 'outdated' here)",
    ("soundboard/ui/window/hotkeycontrol.py", "The game runs as admin"):
        "a game running as admin (Windows' elevation; soundboard/control/adminfront.py)",
    ("soundboard/control/api/remote.py", "Windows calls this network Public"):
        "Windows' network types (soundboard/online/netcategory.py: none off Windows)",
    ("soundboard/core/diagnostics/errors.py", "Windows won't follow"):
        "Windows' folder links (error 448)",
    ("soundboard/core/diagnostics/exitwatch.py", "^"): "patterns read from a crash log",
    ("soundboard/core/diagnostics/exitwatch.py", "Windows recorded it as crashed"):
        "Windows' event log",
    ("soundboard/core/diagnostics/exitwatch.py", "It stopped responding and Windows closed it"):
        "Windows' event log",
    ("soundboard/core/diagnostics/exitwatch.py", "Windows log: "): "Windows' event log",
    ("soundboard/core/reports/usage.py", "taskbar-buttons"): "a usage event's name, never shown",
    ("soundboard/ui/window/mainwindow.py", "taskbar-buttons"): "a usage event's name, never shown",
    ("soundboard/ui/window/updatecontrol.py", "Windows: "):
        "a problem report's label (the value says Linux)",
    ("soundboard/sounds/boards/thumbs.py", "Mozilla/5.0"): "the web user agent",
    ("soundboard/win/thumbbar.py", ""): "the taskbar's buttons (Windows only)",
    ("soundboard/win/recyclebin.py", ""): "Windows' Recycle Bin (never called on Linux)",
    # the Voice tab's Windows voice installs (hidden: linux/ui.py patch_speech_panel)
    ("soundboard/features/voice/speech/speechinstall.py", "Windows asks for permission once"):
        "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py", "Windows settings"): "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py",
     "⚠ Couldn't install the {language} voice"):
        "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py", "Windows' permission prompt"):
        "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py", "✓ Opened Windows settings"):
        "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py", "Couldn't open Windows settings"):
        "voice installs",
    ("soundboard/features/voice/speech/speechinstall.py",
     "The {language} voice is installed, but Windows"):
        "voice installs",
    ("soundboard/features/voice/speech/speechpanel.py", "Installing the {language} voice"):
        "voice installs",
    # "Straight into my mic" (1.9.0): Windows' mic effect (linux/directmic.py is the
    # Linux one); its failures that can't happen here, and its update
    ("engine/mic/directmic.py", ""): "the mic effect (linux/directmic.py answers instead)",
    ("soundboard/ui/window/notices/statuscontrol.py", "Another app may have your mic to itself"):
        "the effect not running on the mic (no effect)",
    ("soundboard/ui/window/notices/statuscontrol.py", "The cable's mic side is off in Windows"):
        "Windows' cable endpoint check (Linux makes its own cable)",
    ("soundboard/addons/modules.py", "C:\\Windows"): "Windows' System32 folder for C++ runtime",
    ("soundboard/core/diagnostics/exitwatch.py", " (Task Manager's End task)"):
        "Windows' event log reason",
    ("soundboard/features/routing/miccontrol.py", "Windows' <b>Voice Clarity</b>"):
        "the Windows mic effect's Voice Clarity warning (no effect on Linux)",
    ("soundboard/features/routing/miccontrol.py", "Windows turned <b>Audio enhancements</b>"):
        "the Windows mic effect's enhancements warning (no effect on Linux)",
    ("soundboard/features/setup/guides/whatsnew.py", "A mic you plug in or switch on in Windows"):
        "a past release's note, about Windows",
    ("soundboard/features/setup/guides/whatsnew.py", "The Setup tab says when the virtual cable's"):
        "a past release's note, about Windows",
    ("soundboard/online/services/messages.py", "Windows: "):
        "a problem report's label (the value says Linux)",
    ("engine/capture/appmics.py", "SOFTWARE\\Microsoft"): "registry keys",
    **{(f, "Windows blocked a part of Onion Board"): "Smart App Control or a PC's rules "
       "refusing a DLL (nativedsp.blocked: Windows' own error numbers)" for f in (
        "soundboard/core/diagnostics/errors.py", "soundboard/ui/window/mainwindow.py",
        "engine/dsp/nativedsp.py")},
    ("soundboard/core/diagnostics/exitwatch.py", "(Provider[@Name='Microsoft-Windows-WHEA"):
        "a search of Windows' event log",
    ("soundboard/core/diagnostics/exitwatch.py", ")) or (Provider[@Name='Microsoft-Windows"):
        "a search of Windows' event log",
    ("soundboard/features/routing/devicecontrol.py", "%s device %r is listed by Windows"):
        "a log line",
    ("soundboard/ui/window/notices/statuscontrol.py", "Windows' <b>Voice Clarity</b> had"):
        "the Windows mic effect's Voice Clarity (no effect on Linux)",
    ("soundboard/win/filedialog.py", "Software\\Microsoft"): "registry keys",
    ("engine/mic/voicemeeter.py", ""): "Voicemeeter's own registry key and DLL",
}


def _shown_strings():
    """(file, line, text) of every string constant in the app that isn't a docstring
    or a log message, with Linux wording applied."""
    from soundboard.linux.wording import linux
    for base in ("soundboard", "engine"):
        for f in sorted((ROOT / base).rglob("*.py")):
            if "linux" in f.parts:
                continue
            rel = f.relative_to(ROOT).as_posix()
            tree = ast.parse(f.read_text(encoding="utf-8"))
            skip = set()
            for n in ast.walk(tree):
                body = getattr(n, "body", None)
                if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and \
                        isinstance(body[0].value, ast.Constant):
                    skip.add(id(body[0].value))
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and \
                        n.func.attr in ("debug", "info", "warning", "error", "exception"):
                    skip.update(id(a) for a in ast.walk(n))
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip:
                    yield rel, n.lineno, linux(n.value)


def test_every_windows_string_is_reworded_or_never_shown_on_linux():
    left = []
    for rel, line, text in _shown_strings():
        if not WORDS.search(text):
            continue
        if any(rel == f and text.startswith(start) for f, start in NOT_ON_LINUX):
            continue
        left.append(f"{rel}:{line}: {text[:90]!r}")
    assert left == [], ("say these the Linux way in soundboard/linux/wording.py, or list "
                        "them in NOT_ON_LINUX with the reason they never show:\n"
                        + "\n".join(left))


# ---------------------------------------------------------------- the Voice tab

def test_a_missing_voice_points_at_espeak_not_windows_update(qapp, monkeypatch):
    from test_voicepanel import FakeEngine, _japanese_without_a_voice

    import soundboard.ui.window.mainwindow  # noqa: F401 - its Linux hook patches the Voice tab
    from soundboard.features.voice.voicepanel import VoicePanel
    p = VoicePanel(FakeEngine(), {"enabled": False, "effects": {}}, {"voice": "", "rate": 0})
    try:
        s = p.speech
        _japanese_without_a_voice(s, qapp)
        i = s.installs
        assert i.b_voice_install.isHidden() and i.b_voices.isHidden()
        assert not i.b_voices_check.isHidden()            # Reload voices stays
        assert "espeak-ng" in s.lbl_tr.text() and "Windows" not in s.lbl_tr.text()
    finally:
        p.shutdown()
        p.deleteLater()


def test_a_missing_voice_is_said_in_the_apps_language(qapp):
    from test_voicepanel import FakeEngine, _japanese_without_a_voice

    import soundboard.ui.window.mainwindow  # noqa: F401 - its Linux hook patches the Voice tab
    from soundboard import i18n
    from soundboard.features.voice.voicepanel import VoicePanel
    p = None
    try:
        i18n.set_language("de")
        p = VoicePanel(FakeEngine(), {"enabled": False, "effects": {}}, {"voice": "", "rate": 0})
        s = p.speech
        _japanese_without_a_voice(s, qapp)
        said = s.lbl_tr.text()
        assert "keine Stimme für Japanisch" in said and "espeak-ng" in said
        assert s.installs.b_voices_check.text() in said   # the button it says to press
        assert "voice" not in said and "Japanese" not in said
    finally:
        i18n.set_language("en")
        if p is not None:
            p.shutdown()
            p.deleteLater()


# ---------------------------------------------------------------- the port's own messages

ENGLISH = re.compile(r"\b(the|your|you|and|is|to|with|needs?|pick|made|has|have|again)\b", re.I)


@pytest.fixture
def german(qapp):
    """The app switched to German after its modules were imported in English: a text
    made at import would stay English."""
    import soundboard.ui.window.mainwindow  # noqa: F401 - applies the Linux patches
    from soundboard import i18n
    was = i18n.current()
    i18n.set_language("de")
    yield
    i18n.set_language(was)


@pytest.mark.parametrize("why", ["no-portal", "x11-only", "declined", "failed", "no-answer",
                                 "error", "no-session", ""])
def test_why_hotkeys_dont_work_is_said_in_the_apps_language(german, why):
    from types import SimpleNamespace

    from soundboard.ui.window.hotkeycontrol import HotkeyControl
    said = []
    win = SimpleNamespace(hotkeys=SimpleNamespace(why=why),
                          say=lambda text, *a, **k: said.append(text))
    HotkeyControl.on_hotkeys_failed(SimpleNamespace(mw=win, _failed_said={}), {"f9": "taken"})
    assert len(said) == 1 and not ENGLISH.search(html.unescape(said[0])), said


@pytest.mark.parametrize("works", [True, False])
@pytest.mark.parametrize("route", ["mic", "cable"])
def test_the_cable_and_mic_toasts_are_in_the_apps_language(german, monkeypatch, works, route):
    from types import SimpleNamespace

    from soundboard.features.routing.miccontrol import MicControl
    from soundboard.linux import directmic, vcable
    monkeypatch.setattr(vcable, "install", lambda: works)
    monkeypatch.setattr(vcable, "make_default_mic", lambda: works)
    monkeypatch.setattr(directmic, "ensure", lambda *a, **k: works)
    monkeypatch.setattr(directmic, "by_hand", lambda: False)
    said = []
    ctl = SimpleNamespace(mw=SimpleNamespace(
        cfg=SimpleNamespace(route=route), toast=lambda text, *a, **k: said.append(text),
        devctl=SimpleNamespace(refresh_devices=lambda: None)))
    MicControl.install_cable(ctl)
    MicControl.open_windows_mic(ctl)
    assert len(said) == 2
    assert not [t for t in said if ENGLISH.search(html.unescape(t))]


# sentences in soundboard/linux that stay English: (file, start) → why
STAYS_ENGLISH = {
    ("wording.py", ""): "the rewording table (assets/lang/linux has its translations)",
    ("micreport.py", ""): "the mic report, read by the developer",
    ("customvoices.py", ""): "the voices folder's README file, English on Windows too",
    ("vcable.py", ""): "the sound server's config file",
    ("directmic.py", "Onion Board Mic Input"): "a device's name, as Discord lists it",
    ("midi.py", "in use by another program"): "for the log, as on Windows",
    ("__init__.py", "PortAudio came from"): "--selftest's output",
    ("__init__.py", "file descriptor cannot be"): "Python's own words for a closed socket",
    ("updates.py", "this copy wasn't started from an AppImage"):
        "never shown: Install is only offered to an AppImage (can_install)",
}


def _bare_sentences(tree):
    """(line, text) of every string of four or more plain words that isn't wrapped for
    translation, a docstring, a log line or a fault the tests stop on."""
    skip = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):   # a docstring
            skip.add(id(n.value))
        elif isinstance(n, ast.Call):
            name = getattr(n.func, "attr", getattr(n.func, "id", ""))
            if name in ("_", "ngettext", "debug", "info", "warning", "error", "exception",
                        "log", "AttributeError", "PortalError"):
                skip.update(id(a) for a in ast.walk(n))
    for n in ast.walk(tree):
        if id(n) in skip:
            continue
        if isinstance(n, ast.JoinedStr):
            skip.update(id(v) for v in n.values)
            text = "".join(v.value if isinstance(v, ast.Constant) else "X" for v in n.values)
        elif isinstance(n, ast.Constant) and isinstance(n.value, str):
            text = n.value
        else:
            continue
        if re.search(r"\b[A-Za-z][a-z']*(?:,? [A-Za-z][a-z']*){3}", text):
            yield n.lineno, text


def test_every_sentence_of_the_linux_code_is_wrapped_for_translation():
    left = []
    for f in sorted((ROOT / "soundboard" / "linux").glob("*.py")):
        for line, text in _bare_sentences(ast.parse(f.read_text(encoding="utf-8"))):
            if not any(f.name == name and text.startswith(start)
                       for name, start in STAYS_ENGLISH):
                left.append(f"{f.name}:{line}: {text[:90]!r}")
    assert left == [], ("wrap these in _() and translate them (docs/TRANSLATING.md), or list "
                        "them in STAYS_ENGLISH with the reason:\n" + "\n".join(left))


# ---------------------------------------------------------------- custom voices

def test_piper_from_its_linux_download_is_found(tmp_path, monkeypatch):
    from soundboard.speech.voices import customvoices
    monkeypatch.setattr(customvoices.shutil, "which", lambda name: None)
    assert customvoices._piper_exe(tmp_path) == ""
    exe = tmp_path / "piper" / "piper"   # piper_linux_x86_64.tar.gz unpacks to piper/piper
    exe.parent.mkdir()
    exe.write_bytes(b"\x7fELF")
    exe.chmod(0o644)                      # lost its exec bit on the way: given back
    assert customvoices._piper_exe(tmp_path) == str(exe)
    assert exe.stat().st_mode & 0o100


def test_voices_folder_readme_is_in_linux_terms():
    from soundboard.speech.voices import customvoices
    assert "piper.exe" not in customvoices.README and "C:/" not in customvoices.README
    from soundboard.linux import customvoices as linux_customvoices
    assert linux_customvoices.piper_download() in customvoices.README


@pytest.mark.parametrize("machine, name", [
    ("x86_64", "piper_linux_x86_64.tar.gz"), ("AMD64", "piper_linux_x86_64.tar.gz"),
    ("aarch64", "piper_linux_aarch64.tar.gz"), ("arm64", "piper_linux_aarch64.tar.gz"),
    ("riscv64", "piper_linux_x86_64.tar.gz")])
def test_the_readme_names_piper_s_download_for_the_machine(machine, name):
    from soundboard.linux import customvoices as linux_customvoices
    assert linux_customvoices.piper_download(machine) == name


# built at run time, not literals: settings.pretty_key title-cases "windows" key names
_BUILT = {"Windows+", "Windows", "Left Windows", "Right Windows"}


def test_every_rewording_still_matches_upstreams_text():
    """An upstream merge that rewords a text leaves its entry here matching nothing,
    and the Windows wording back on screen: each entry must still be in the source."""
    from soundboard.linux import wording
    consts = []
    for base in ("soundboard", "engine"):
        for f in ROOT.joinpath(base).rglob("*.py"):
            if "linux" in f.relative_to(ROOT).parts:
                continue
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    consts.append(n.value)
                elif isinstance(n, ast.JoinedStr):   # an f-string: its fixed parts
                    consts.append("".join(v.value if isinstance(v, ast.Constant) else "\0"
                                          for v in n.values))
    text = "\n".join(consts)
    stale = [old for old, _ in wording.PHRASES if old not in text and old not in _BUILT]
    stale += [w for w in wording.WHOLE if w not in consts and w not in _BUILT]
    assert not stale, f"reworded upstream, update soundboard/linux/wording.py: {stale}"


def test_the_mic_route_has_no_driver_on_linux():
    """Upstream's mic route is a driver on the user's mic; here it's a mic of its own."""
    from soundboard.linux.wording import linux
    assert linux("Install driver") == "Make Onion Board Mic"
    assert linux("Install driver  →") == "Make Onion Board Mic  →"
    assert linux("Driver") == "Onion Board Mic"
    assert linux("Sound driver") == "Onion Board Mic"
    assert "driver" not in linux("Driver installed on Blue Yeti. Test it in your voice chat.")
    assert "driver" not in linux("Put Onion Board's driver on Blue Yeti, so your sounds can go "
                                 "straight into it.").lower()
    assert linux("Windows refused a file: an antivirus may be blocking the add-on's folder") \
        == "The system refused a file: an antivirus may be blocking the add-on's folder"
    assert "Voicemeeter" not in linux("Send your sounds to Voicemeeter or another virtual "
                                      "device, or to nobody.")
