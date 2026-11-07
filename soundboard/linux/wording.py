"""Windows wording → Linux wording, in one place.

The app's text is written for Windows ("Windows' default output", "the Windows
Recycle Bin", "%APPDATA%\\OnionBoard"…) inline all over the upstream modules.
Instead of editing those, install() wraps the Qt calls that put text on screen
(labels, buttons, tooltips, message boxes, combo items, tabs, the tray, the
clipboard) so each string goes through linux() on its way in.

PHRASES are matched anywhere in a text, case-sensitive, also in their
HTML-escaped form (a toast escapes its message). WHOLE are exact whole texts,
for short ones like "Windows default" that mustn't match inside other text.
tests/test_linux_wording.py checks every "Windows" string in the app's source is
either reworded here or never shown on Linux (a Windows-only feature or code path).
"""
from __future__ import annotations

import html
import os
import re
import sys
from pathlib import Path

from soundboard.linux import data_home


def _data_dir() -> str:
    """The data folder as people would type it: ~/.local/share/OnionBoard."""
    p = Path(data_home()) / "OnionBoard"
    try:
        return "~/" + str(p.relative_to(Path.home()))
    except ValueError:
        return str(p)


PHRASES: list[tuple[str, str]] = [
    # the data folder (APPDATA is the XDG data folder on Linux: soundboard/linux)
    ("%APPDATA%\\OnionBoard", _data_dir()),
    # already running (singleinstance.py)
    ("Look for its icon in the taskbar tray (the ^ arrow by the clock)",
     "Look for its icon in the system tray"),
    ("end “Onion Board” in Task Manager and start it again",
     "end “OnionBoard” in your system monitor and start it again"),
    # devices (mainwindow.py): the cable is made by the app, no restart
    ("Still no virtual cable. If you just installed it, restart your PC, Windows often "
     "only shows it after a restart.",
     "Still no virtual cable: press “Make the virtual cable”."),
    ("Windows' default output", "the system's default output"),
    # Settings
    ("Couldn't change Windows startup", "Couldn't change starting at sign-in"),
    ("(from Hugging Face and Windows Update)", "(from Hugging Face)"),
    # files
    ("re-zip it with Windows (Send to → Compressed folder)",
     "re-zip it with your file manager (Compress)"),
    ("the Windows Recycle Bin", "the Trash"),
    # the Voice tab's Reload voices (Windows' voice installs are hidden: linux/ui.py)
    ("pick up new Windows voices", "pick up new voices"),
    # errors.py
    ("Windows' audio system refused", "The sound server refused"),
    ("Windows denied access", "Access was denied"),
    ("Windows reported a problem.", "The system reported a problem."),
    # the Discord check (ui/setup/chatguide.py) listening to Discord through the Apps capture
    ("Windows didn't answer in time.", "The sound server didn't answer in time."),
    # Settings → Remote's prompt for an AI helper (copied to the clipboard)
    ("a free Windows soundboard", "a free soundboard"),
    # custom voices (Piper's Linux release: linux/customvoices.py) and Tor's errors
    ("but no piper.exe (put it in a 'piper' folder there)",
     "but no piper program (put the “piper” folder from Piper's Linux download there)"),
    ("tor.exe", "tor"),
    # the cable's ends are the app's own (linux/vcable.py), not VB-Cable's: the guides'
    # name for the mic to pick before the cable is made, and Settings' OBS tip
    ("CABLE Output", "Onion Board Cable Output"),
    ("CABLE Input", "Onion Board Cable Input"),
    ("install the free virtual cable.", "make the virtual cable (one click, nothing to "
     "download)."),
    # straight into my mic (linux/directmic.py): no admin prompt and no audio
    # restart, Onion Board makes a mic of its own and makes it the default input
    ("Click <b>Yes</b> when Windows asks for permission. Your PC's sound drops out for a "
     "second while Windows reloads it.", "Making Onion Board's mic…"),
    ("Windows took Onion Board off your mic (a driver or Windows update does that). "
     "Windows asks for permission once, and your sounds are back in your mic.",
     "Onion Board's mic isn't there (the sound server restarted, or it couldn't be "
     "made). One click makes it again, and your sounds are back in your mic."),
    ("put your sounds straight into your mic. Windows asks for permission once; after "
     "that Discord and games hear them through your normal mic, with nothing to set "
     "there.",
     "put your sounds straight into your mic. Onion Board makes a mic of its own, "
     "“Onion Board Mic”, with your voice and your sounds in it, and makes it your "
     "default mic: Discord and games on <b>Default</b> hear it, with nothing to set "
     "there."),
    ("set up on another mic</b>", "another mic is the default</b>"),
    # (the Setup tab puts a line break after "Nothing to set." once it's translated)
    ("Discord and games keep your normal mic, and your sounds are in it.",
     "An app on <b>Default</b> hears “Onion Board Mic”, your voice and your sounds. An "
     "app set to your mic by name: pick <b>Default</b> or <b>Onion Board Mic</b> there."),
    ("</b>, your sounds are in it ", "</b>, goes out with your sounds as “Onion Board "
     "Mic” "),
    # the guide's last page: on Windows apps keep the user's mic (the effect is on
    # it); on Linux an app pinned to that mic by name doesn't hear the sounds
    ("Your sounds are in <b style='color:", "Your voice from <b style='color:"),
    ("</b> now, so there's nothing to pick in Discord or your games.",
     "</b> and your sounds go out as “Onion Board Mic”, your default mic: Discord and "
     "games on <b>Default</b> hear them. An app set to a mic by name: pick <b>Default</b> "
     "or <b>Onion Board Mic</b> there."),
    ("Discord and your games keep using the mic they already have:",
     "Discord and games on <b>Default</b> hear “Onion Board Mic”: your voice from"),
    ("Your sounds are in it now, so there's nothing to pick anywhere.",
     "with your sounds in it. An app set to your mic by name: pick <b>Default</b> or "
     "<b>Onion Board Mic</b> there."),
    # Voicemeeter is Windows-only (the route to another device, the sound modes, the
    # guides); sending a device on is a patchbay's job on Linux (qpwgraph)
    ("Voicemeeter, OBS, a mixer", "OBS, a mixer, another sound card"),
    ("Voicemeeter, a mixer, a device OBS captures", "a mixer, a device OBS captures"),
    ("Voicemeeter, a mixer, anything OBS captures", "a mixer, anything OBS captures"),
    ("Streaming, recording, Voicemeeter or a mixer.", "Streaming, recording or a mixer."),
    ("recording, Voicemeeter, a mixer,", "recording, a mixer,"),
    ("OBS, Voicemeeter, a mixer or a capture card", "OBS, a mixer or a capture card"),
    ("), Voicemeeter, a mixer or a capture card", "), a mixer or a capture card"),
    ("Voicemeeter, a mixer or OBS?", "A mixer or OBS?"),
    ("more devices: Voicemeeter, a device OBS captures,", "more devices: a device OBS captures,"),
    ("(Voicemeeter, another soundboard)", "(another soundboard)"),
    ("Voicemeeter / a mixer?", "a mixer?"),
    ("Voicemeeter or a mixer", "a mixer or a patchbay (qpwgraph)"),
    ("Setting up… click Yes when Windows asks", "Setting up…"),
    ("Onion Board was on your mic but needs a quick repair: <b>one click</b>, and "
     "Windows asks for permission once.",
     "Onion Board's mic isn't there any more: <b>one click</b> makes it again."),
    ("On the Setup tab it's one click (Windows asks once); until then nothing changes.",
     "On the Setup tab it's one click; until then nothing changes."),
    # the tray isn't "by the clock" on every desktop
    ("The tray icon (by the clock) opens it again", "The tray icon opens it again"),
    ("right-click its icon by the clock → Exit", "right-click its tray icon → Exit Steam"),
    # self-update: the AppImage replaces itself (linux/updates.py)
    ("Update now downloads it in the background (about 180 MB)",
     "Update now downloads it in the background (about 210 MB)"),
    ("The installer couldn't be started", "The update couldn't be put in place"),
    # add-ons (linux/modules.py, linux/pyget.py): the distribution's python3, the
    # install.sh fallback
    ("install.bat", "install.sh"),
    # FFmpeg comes from the distribution (linux/ffmpegget.py)
    ("Through Windows' winget, or else FFmpeg's own download (about 100 MB). "
     "You can switch this off in Settings → Privacy & security.",
     "Looking for FFmpeg on this computer."),
    ("M4A, AAC and video files need FFmpeg. It's a free download of about 100 MB.",
     "M4A, AAC and video files need FFmpeg. Install the ffmpeg package from your "
     "distribution."),
    ("Download FFmpeg (about 110 MB) so M4A, AAC and video files play and videos can be saved",
     "Check for FFmpeg, which M4A, AAC and video files need, and saving videos"),
    ("It came from winget or another program: that updates it, not the app.",
     "It came from your distribution or another program: that updates it, not the app."),
    ("Low data mode is on, so it wasn't downloaded by itself (about 110 MB).",
     "Install the ffmpeg package from your distribution."),
    ("Windows won't start it", "it won't start"),
    # hotkeys (settings.pretty_key): the Windows key is Super on Linux
    ("Windows+", "Super+"),
    ("Shift or Windows if you like", "Shift or Super if you like"),
    ("Windows keeps {key} for itself", "Your desktop keeps {key} for itself"),
    # the setup guide and the Setup tab, straight into my mic (linux/directmic.py)
    ("when I sign in to Windows (quietly, in the tray)", "when I sign in (quietly, in the tray)"),
    ("Onion Board adds its audio driver to your mic. Windows asks once: click <b>Yes</b>. "
     "Your sound drops out for a second while it sets up.",
     "Onion Board makes a mic of its own, “Onion Board Mic”, with your voice and your "
     "sounds in it, and makes it your default mic."),
    ("Onion Board adds its audio driver to your mic. Your sound drops out for a second "
     "while Windows reloads it.",
     "Onion Board makes a mic of its own, “Onion Board Mic”, with your voice and your "
     "sounds in it, and makes it your default mic."),
    ("One click adds Onion Board's audio driver to this mic, so Discord and games hear "
     "your sounds too. Windows asks once: click <b>Yes</b>.",
     "One click makes Onion Board's own mic, with this one's voice and your sounds, your "
     "default mic, so Discord and games hear your sounds too."),
    ("Your PC's sound drops out for a second while Windows reloads it.",
     "Making Onion Board's mic…"),
    ("Windows is reloading your sound with Onion Board on your mic. This takes a few "
     "seconds.", "Making Onion Board's mic. This takes a moment."),
    ("Windows took Onion Board off your mic. It's going back on: your sound drops out for "
     "a second.", "Onion Board's mic went away (the sound server restarted?). It's being "
     "made again."),
    ("Windows took Onion Board off your mic", "Onion Board's mic went away"),
    ("Windows took it off again", "It went away again"),
    (", and if Windows asks for permission, click <b>Yes</b>.", "."),
    ("A driver or Windows update does that. Click <b>Repair</b>, then <b>Yes</b> when "
     "Windows asks.", "The sound server restarting does that. Click <b>Repair</b>."),
    ("Windows doesn't know your picked mic any more", "Your picked mic isn't there any more"),
    ("(Windows' default mic)", "(the system's default mic)"),
    ("Windows can't find <b>", "Can't find <b>"),
    (" The virtual cable is a download, and Offline mode is on.", ""),
    ("A free virtual cable from VB-Audio. It takes about a minute, and Windows asks once "
     "if that's OK.", "A virtual cable Onion Board makes itself, in a moment: nothing to "
     "download."),
    (" It's a separate driver from another company (VB-Audio), and Windows may need a "
     "restart.", ""),
    ("• <b>You'd rather Onion Board didn't touch your mic.</b> Putting sounds into your "
     "mic adds Onion Board's audio driver to it, and Windows asks you to allow that. With "
     "the cable, Onion Board leaves your mic as it is: the cable is VB-Audio's own free "
     "driver (its installer asks Windows too).",
     "• <b>You'd rather keep your own mic as the default.</b> Putting sounds into your "
     "mic makes Onion Board's own mic your default. With the cable, your default mic "
     "stays as it is: the cable is a device Onion Board makes for itself."),
    # Settings → Audio's recovery (the mic helper is Windows': no admin prompt here)
    ("If anything is found, Windows will ask for permission and audio will briefly stop.",
     "If anything is found, audio will briefly stop."),
    ("Windows will ask for permission. Audio will briefly stop, including calls and games.",
     "Audio will briefly stop, including calls and games."),
    # the Voice tab
    (", and Windows may ask to add its voice too.", "."),
    ("⚠ Windows has no ", "⚠ There's no "),
    ("Windows' speech voice", "The speech voice"),
    # the rest
    ("Windows won't start it", "it won't start"),
    ("On, waiting for Windows to allow it: answer its prompt.",
     "On, waiting to be allowed: answer the prompt."),
    ("On a network Windows calls Public (a café, a hotel), the phone remote doesn't listen "
     "at all, and it switches itself off if the network turns Public.",
     "On Windows, on a network it calls Public (a café, a hotel), the phone remote doesn't "
     "listen at all."),
    ("or Windows ended it while logging off", "or the system ended it at log-out"),
    ("probably ended in Task Manager", "probably ended from a system monitor"),
    ("it was most likely ended in Task Manager", "it was most likely ended from a system "
     "monitor"),
    ("Shift or Windows if you like", "Shift or Super if you like"),
    ("Windows keeps {key} for itself", "Your desktop keeps {key} for itself"),
    # the setup guide and the Setup tab, straight into my mic (linux/directmic.py)
    ("when I sign in to Windows (quietly, in the tray)", "when I sign in (quietly, in the tray)"),
    ("Onion Board adds its audio driver to your mic. Windows asks once: click <b>Yes</b>. "
     "Your sound drops out for a second while it sets up.",
     "Onion Board makes a mic of its own, “Onion Board Mic”, with your voice and your "
     "sounds in it, and makes it your default mic."),
    ("Onion Board adds its audio driver to your mic. Your sound drops out for a second "
     "while Windows reloads it.",
     "Onion Board makes a mic of its own, “Onion Board Mic”, with your voice and your "
     "sounds in it, and makes it your default mic."),
    ("One click adds Onion Board's audio driver to this mic, so Discord and games hear "
     "your sounds too. Windows asks once: click <b>Yes</b>.",
     "One click makes Onion Board's own mic, with this one's voice and your sounds, your "
     "default mic, so Discord and games hear your sounds too."),
    ("Your PC's sound drops out for a second while Windows reloads it.",
     "Making Onion Board's mic…"),
    ("Windows is reloading your sound with Onion Board on your mic. This takes a few "
     "seconds.", "Making Onion Board's mic. This takes a moment."),
    ("Windows took Onion Board off your mic. It's going back on: your sound drops out for "
     "a second.", "Onion Board's mic went away (the sound server restarted?). It's being "
     "made again."),
    ("Windows took Onion Board off your mic", "Onion Board's mic went away"),
    ("Windows took it off again", "It went away again"),
    (", and if Windows asks for permission, click <b>Yes</b>.", "."),
    ("A driver or Windows update does that. Click <b>Repair</b>, then <b>Yes</b> when "
     "Windows asks.", "The sound server restarting does that. Click <b>Repair</b>."),
    ("Windows doesn't know your picked mic any more", "Your picked mic isn't there any more"),
    ("(Windows' default mic)", "(the system's default mic)"),
    ("Windows can't find <b>", "Can't find <b>"),
    (" The virtual cable is a download, and Offline mode is on.", ""),
    ("A free virtual cable from VB-Audio. It takes about a minute, and Windows asks once "
     "if that's OK.", "A virtual cable Onion Board makes itself, in a moment: nothing to "
     "download."),
    (" It's a separate driver from another company (VB-Audio), and Windows may need a "
     "restart.", ""),
    ("• <b>You'd rather Onion Board didn't touch your mic.</b> Putting sounds into your "
     "mic adds Onion Board's audio driver to it, and Windows asks you to allow that. With "
     "the cable, Onion Board leaves your mic as it is: the cable is VB-Audio's own free "
     "driver (its installer asks Windows too).",
     "• <b>You'd rather keep your own mic as the default.</b> Putting sounds into your "
     "mic makes Onion Board's own mic your default. With the cable, your default mic "
     "stays as it is: the cable is a device Onion Board makes for itself."),
    # Settings → Audio's recovery (the mic helper is Windows': no admin prompt here)
    ("If anything is found, Windows will ask for permission and audio will briefly stop.",
     "If anything is found, audio will briefly stop."),
    ("Windows will ask for permission. Audio will briefly stop, including calls and games.",
     "Audio will briefly stop, including calls and games."),
    # the Voice tab
    (", and Windows may ask to add its voice too.", "."),
    ("⚠ Windows has no ", "⚠ There's no "),
    ("Windows' speech voice", "The speech voice"),
    # the rest
    ("Windows won't start it", "it won't start"),
    ("On, waiting for Windows to allow it: answer its prompt.",
     "On, waiting to be allowed: answer the prompt."),
    ("On a network Windows calls Public (a café, a hotel), the phone remote doesn't listen "
     "at all, and it switches itself off if the network turns Public.",
     "On Windows, on a network it calls Public (a café, a hotel), the phone remote doesn't "
     "listen at all."),
    ("or Windows ended it while logging off", "or the system ended it at log-out"),
    ("probably ended in Task Manager", "probably ended from a system monitor"),
    ("it was most likely ended in Task Manager", "it was most likely ended from a system "
     "monitor"),
]



def update_phrases(frozen: bool, appimage: str) -> list[tuple[str, str]]:
    """A built copy that can't update itself isn't "running from source": say why.
    linux/updates.py updates only an AppImage whose folder the user can write to."""
    if not frozen:
        return []   # really from source: git pull is right
    if not appimage:
        why = ("This copy isn't the AppImage, so it can't update itself: get the new "
               "version from the release page")
    else:
        why = (f"This AppImage is in a folder you can't write to "
               f"({os.path.dirname(appimage)}), so it can't replace itself: move it to "
               "one you can (your home folder, say), or get the new one from the release page")
    return [("This copy runs from source, so it only tells you: update it with git pull.",
             f"{why}. It only tells you when one is out."),
            ("This copy runs from source: update it with <code>git pull</code>.",
             html.escape(why) + ".")]


PHRASES += update_phrases(bool(getattr(sys, "frozen", False)), os.environ.get("APPIMAGE", ""))

WHOLE: dict[str, str] = {
    "Windows default": "Default voice",   # the Voice tab's voice list
    "I've installed it: check again": "Check again",   # the Setup tab: nothing to install
    "Start with Windows": "Start when I sign in",
    # the Setup tab's cable card (_update_flow sets it on every refresh): Linux makes
    # the cable itself (linux/vcable.py), nothing is downloaded or installed
    "Install the free virtual cable": "Make the virtual cable",
    "Windows": "Super", "Left Windows": "Left Super", "Right Windows": "Right Super",
}


def _table() -> dict[str, str]:
    t = {}
    for old, new in PHRASES:
        t[old] = new
        t.setdefault(html.escape(old), html.escape(new))
        t.setdefault(html.escape(old, quote=False), html.escape(new, quote=False))
    return t


_MAP = _table()
_RE = re.compile("|".join(re.escape(k) for k in sorted(_MAP, key=len, reverse=True)))


active = True   # tests of upstream's own text switch it off (tests/platform_hooks.py)


def linux(text):
    """`text` in Linux wording; anything that isn't a str comes back as it is."""
    if type(text) is not str or not active:
        return text
    whole = WHOLE.get(text)
    if whole is not None:
        return whole
    return _RE.sub(lambda m: _MAP[m.group(0)], text) if _RE.search(text) else text


# ---------------------------------------------------------------- the Qt calls

FIRST = "first"   # the first str argument is the text: (text, data) or (icon, text, data)


def _wrap(cls, name: str, args=(0,), kwargs: tuple[str, ...] = ()):
    """Make cls.name pass its text arguments through linux(): positional `args`
    (indexes after self, or FIRST) and keyword `kwargs`."""
    orig = getattr(cls, name, None)
    if orig is None or getattr(orig, "_linux_wording", False):
        return

    def wrapper(self, *a, **k):
        if a:
            if args == FIRST:
                i = next((i for i, v in enumerate(a) if type(v) is str), None)
                if i is not None:
                    a = (*a[:i], linux(a[i]), *a[i + 1:])
            else:
                a = tuple(linux(v) if i in args else v for i, v in enumerate(a))
        for key in kwargs:
            if key in k:
                k[key] = linux(k[key])
        return orig(self, *a, **k)

    wrapper._linux_wording = True
    wrapper.__name__ = name
    setattr(cls, name, wrapper)


def _wrap_static(cls, name: str, args: tuple[int, ...]):
    """The same for a static method (QMessageBox.information(parent, title, text…))."""
    func = getattr(cls, name, None)
    if func is None or getattr(func, "_linux_wording", False):
        return

    def wrapper(*a, **k):
        a = tuple(linux(v) if i in args else v for i, v in enumerate(a))
        for key in ("title", "text"):
            if key in k:
                k[key] = linux(k[key])
        return func(*a, **k)

    wrapper._linux_wording = True
    setattr(cls, name, staticmethod(wrapper))


_installed = False


def install() -> None:
    """Wrap Qt's text calls (once). Text set from C++ (Qt's own dialogs) is untouched."""
    global _installed
    if _installed:
        return
    _installed = True
    from PySide6.QtGui import QAction, QClipboard
    from PySide6.QtWidgets import (QAbstractButton, QCheckBox, QComboBox, QGroupBox, QLabel,
                                   QLineEdit, QMenu, QMessageBox, QPushButton, QRadioButton,
                                   QSystemTrayIcon, QTabWidget, QWidget)
    # constructors whose first argument can be the text: QLabel("…"), QPushButton("…")
    for cls in (QLabel, QPushButton, QCheckBox, QRadioButton, QGroupBox):
        _wrap(cls, "__init__", (0,), ("text", "title"))
    _wrap(QAction, "__init__", FIRST)   # (text, parent) or (icon, text, parent)
    for cls, name in ((QLabel, "setText"), (QAbstractButton, "setText"),
                      (QAction, "setText"), (QAction, "setToolTip"),
                      (QWidget, "setToolTip"), (QWidget, "setWindowTitle"),
                      (QGroupBox, "setTitle"), (QLineEdit, "setPlaceholderText"),
                      (QMessageBox, "setText"), (QMessageBox, "setInformativeText"),
                      (QClipboard, "setText"), (QMenu, "setTitle")):
        _wrap(cls, name)
    _wrap(QMenu, "addAction", FIRST)       # (text, …) or (icon, text, …)
    _wrap(QComboBox, "addItem", FIRST)     # (text, data) or (icon, text, data)
    _wrap(QComboBox, "insertItem", FIRST)  # (index, text, data) or (index, icon, text…)
    _wrap(QComboBox, "setItemText", (1,))
    _wrap(QTabWidget, "addTab", FIRST)     # (widget, text) or (widget, icon, text)
    _wrap(QTabWidget, "insertTab", FIRST)
    _wrap(QTabWidget, "setTabText", (1,))
    _wrap(QTabWidget, "setTabToolTip", (1,))
    _wrap(QMessageBox, "__init__", (1, 2))   # (icon, title, text, …)
    _wrap(QSystemTrayIcon, "showMessage", (0, 1))
    _wrap(QSystemTrayIcon, "setToolTip")
    for name in ("information", "warning", "question", "critical"):
        _wrap_static(QMessageBox, name, (1, 2))   # (parent, title, text, …)


__all__: list[str] = []
