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

That's English. In the other languages the text reaching Qt is already translated,
so the rewording happens a step earlier: catalog_wording() gives a catalog text's
Linux English, and assets/lang/linux/<code>.json has its translation
(soundboard/linux/lang.py swaps it in when a language loads). SAME_EVERYWHERE are
the phrases translations keep word for word (a program, a file, a device name):
linux() rewords those on screen in every language.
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
    ("Windows wouldn't move the old file to the Recycle Bin, so",   # Save over the original
     "The old file couldn't be moved to the Trash, so"),
    ("the Windows Recycle Bin", "the Trash"),
    ("the Recycle Bin", "the Trash"),   # Storage's Shrink (storage.py, shrink.py)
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
    # (the Setup tab puts a line break after "Nothing to set." once it's translated)
    ("Discord and games keep your normal mic, and your sounds are in it.",
     "An app on <b>Default</b> hears “Onion Board Mic”, your voice and your sounds. An "
     "app set to your mic by name: pick <b>Default</b> or <b>Onion Board Mic</b> there."),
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
    ("more devices: Voicemeeter, a device OBS captures,", "more devices: a device OBS captures,"),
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
    ("Windows won't start it", "it won't start"),
    # hotkeys (settings.pretty_key): the Windows key is Super on Linux
    ("Windows+", "Super+"),
    ("Shift or Windows if you like", "Shift or Super if you like"),
    ("Windows keeps {key} for itself", "Your desktop keeps {key} for itself"),
    # the setup guide and the Setup tab, straight into my mic (linux/directmic.py)
    ("when I sign in to Windows (quietly, in the tray)", "when I sign in (quietly, in the tray)"),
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
    ("'>Windows can't open ", "'>Onion Board can't open "),   # a MIDI pad (hotkeypick.py)
    # the remote control over Tailscale: no Public / Private networks to allow here
    (" If Windows asks, allow private networks.", ""),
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
    ("⚠ Windows has no ", "⚠ There's no "),
    ("Windows' speech voice", "The speech voice"),
    # upstream's name for the mic route is "driver": there it goes on the user's own mic;
    # here Onion Board makes a mic of its own (linux/directmic.py) and that's its name
    ("Install the driver on your mic, or the free virtual cable.",
     "Make Onion Board Mic, or the virtual cable."),
    ("Install the driver on your mic instead: it needs no download.",
     "Make Onion Board Mic instead: it needs no download."),
    ("Install the driver on your mic", "Make Onion Board Mic"),
    ("Install driver", "Make Onion Board Mic"),
    ("Repair driver", "Repair Onion Board Mic"),
    ("Update driver", "Update Onion Board Mic"),
    ("Remove driver", "Remove Onion Board Mic"),
    ("Use the driver instead", "Use Onion Board Mic instead"),
    ("Something wrong with the driver?", "Something wrong with Onion Board Mic?"),
    ("Settings → Audio → Sound driver", "Settings → Audio → Onion Board Mic"),
    ("<b>Driver</b>", "<b>Onion Board Mic</b>"),
    ("Onion Board puts your sounds into your real mic, so Discord and games need no virtual "
     "cable and nothing picked",
     "Onion Board makes a mic of its own with your voice and your sounds, your default mic, "
     "so Discord and games on Default need no virtual cable and nothing picked"),
    ("Put Onion Board's driver on ", "Make Onion Board's own mic from "),
    (", so your sounds can go straight into it.", " and your sounds, and make it your default "
     "mic."),
    ("Reinstall Onion Board's driver on ", "Make Onion Board's mic again from "),
    ("Restore your microphones, remove the old driver, then install a fresh copy on your "
     "selected microphone.",
     "Remove Onion Board's mic, then make it again from your selected microphone."),
    ("Restore your microphones and remove Onion Board's driver. Sounds will stop going "
     "straight into your mic.",
     "Remove Onion Board's mic and put your own mic back as the default. Apps will stop "
     "hearing your sounds."),
    (", remove the old driver, then install a fresh copy on it.",
     " as your default, remove Onion Board's mic, then make it again."),
    (" and remove Onion Board's driver from it. Sounds will stop going straight into it.",
     " as your default and remove Onion Board's mic. Apps will stop hearing your sounds."),
    ("The driver goes on one mic at a time.", "Onion Board Mic takes your voice from one mic "
     "at a time."),
    ("and the driver moves to it. The driver works on one mic at a time.",
     "and Onion Board Mic moves to it."),
    ("the driver works on one mic at a time", "Onion Board Mic uses one mic at a time"),
    ("Wait until the driver is done", "Wait until Onion Board Mic is done"),
    ("The driver could not be verified. Restart your PC, then try Repair driver again.",
     "Onion Board Mic could not be checked. Try Repair Onion Board Mic again."),
    ("Driver removed from ", "Onion Board Mic no longer uses "),
    ("Driver installed on ", "Onion Board Mic now uses "),
    ("Driver reinstalled on ", "Onion Board Mic was made again from "),
    ("Driver installed.", "Onion Board Mic is ready."),
    ("Driver reinstalled.", "Onion Board Mic was made again."),
    ("Onion Board's audio driver is installed on <b>", "Onion Board Mic uses <b>"),
    ("</b> and working: Discord and games already hear your sounds.",
     "</b> and works: Discord and games on <b>Default</b> already hear your sounds."),
    ("Onion Board's audio driver is on <b>", "Onion Board Mic uses <b>"),
    ("</b>. Discord and games hear your sounds through it: press Next.",
     "</b> and your sounds: Discord and games on <b>Default</b> hear it. Press Next."),
    ("Press <b>Install driver</b>. Windows asks once: click <b>Yes</b>. Your sound drops out "
     "for a second.",
     "Press <b>Make Onion Board Mic</b>: a mic with your voice and your sounds in it becomes "
     "your default mic."),
    ("Press <b>Install driver</b>. Your sound drops out for a second.",
     "Press <b>Make Onion Board Mic</b>: a mic with your voice and your sounds in it becomes "
     "your default mic."),
    ("Click Yes when Windows asks.", "Making Onion Board's mic…"),
    ("The driver isn't on your mic yet, so only you", "Onion Board Mic isn't made yet, so only "
     "you"),
    ("One click adds Onion Board's audio driver to this mic, so Discord and games hear your "
     "sounds too.",
     "One click makes Onion Board's own mic, with this one's voice and your sounds, your "
     "default mic, so Discord and games hear your sounds too."),
    ("Your sounds are on another mic", "Another mic is the default"),
    # the Setup tab's cable card: nothing to download or install here
    ("install the free virtual cable, or pick <b>Driver</b> above: nothing to install.",
     "make the virtual cable (one click, nothing to download), or pick <b>Onion Board "
     "Mic</b> above."),
    ("the virtual cable is a download, and Offline mode is on. Pick <b>Driver</b> above: "
     "nothing to download.",
     "make the virtual cable (one click, nothing to download), or pick <b>Onion Board "
     "Mic</b> above."),
    # (an app set to the user's mic by name doesn't hear the sounds here)
    ("Discord and games hear your sounds through the mic they already use. Nothing to pick "
     "anywhere.", "Discord and games on Default hear your sounds. Nothing to pick there."),
    # Settings: there's no installer
    ("release pages) and the installer's own downloads.", "release pages)."),
    # the setup guide's other devices
    ("Send your sounds to Voicemeeter or another virtual device, or to nobody.",
     "Send your sounds to another virtual device, or to nobody."),
    ("Pick where your sounds go instead: Voicemeeter or another virtual device.",
     "Pick where your sounds go instead: another virtual device."),
    # an add-on's install failing (addons/modules.py)
    ("Windows refused a file: an antivirus", "The system refused a file: an antivirus"),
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
    ("If Windows' crash log is on, it was most likely ended from outside (Task Manager, "
     "another program).",
     "It was most likely ended from outside (your system monitor, another program)."),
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


_UPSTREAM = len(PHRASES)   # (the ones after it are this copy's own: update_phrases)
PHRASES += update_phrases(bool(getattr(sys, "frozen", False)), os.environ.get("APPIMAGE", ""))

WHOLE: dict[str, str] = {
    "Windows default": "Default voice",   # the Voice tab's voice list
    "I've installed it: check again": "Check again",   # the Setup tab: nothing to install
    "Start with Windows": "Start when I sign in",
    # the Setup tab's cable card (_update_flow sets it on every refresh): Linux makes
    # the cable itself (linux/vcable.py), nothing is downloaded or installed
    "Install the free virtual cable": "Make the virtual cable",
    "Windows": "Super", "Left Windows": "Left Super", "Right Windows": "Right Super",
    # the mic route's button and its Settings card ("driver" in the phrases above)
    "Driver": "Onion Board Mic", "Sound driver": "Onion Board Mic",
    "Driver removed": "Onion Board Mic removed",
    "Total (Task Manager)": "Total (system monitor)",   # resourcedetail.py's RAM
}


# kept word for word in every language's translation, so linux() rewords them on
# screen whatever the language (the catalogs' tests check they're still there)
SAME_EVERYWHERE = {"%APPDATA%\\OnionBoard", "tor.exe", "install.bat", "CABLE Output",
                   "CABLE Input", "Windows+"}


def _rewording(phrases, whole):
    """A function that rewords a text by `phrases` (anywhere in it, HTML-escaped too)
    and `whole` (the whole text)."""
    table = {}
    for old, new in phrases:
        table[old] = new
        table.setdefault(html.escape(old), html.escape(new))
        table.setdefault(html.escape(old, quote=False), html.escape(new, quote=False))
    found = re.compile("|".join(re.escape(k) for k in sorted(table, key=len, reverse=True)))

    def reword(text: str) -> str:
        w = whole.get(text)
        if w is not None:
            return w
        return found.sub(lambda m: table[m.group(0)], text) if found.search(text) else text
    return reword


_reword = _rewording(PHRASES, WHOLE)

active = True   # tests of upstream's own text switch it off (tests/platform_hooks.py)


def linux(text):
    """`text` in Linux wording; anything that isn't a str comes back as it is."""
    if type(text) is not str or not active:
        return text
    return _reword(text)


FOLDER = "{appimage_folder}"   # in catalog_wording(): filled in by linux/lang.py


def catalog_wording(frozen: bool | None = None, appimage: str | None = None):
    """A function giving a catalog text's (an upstream English msgid's) Linux English:
    the key of its translation in assets/lang/linux/<code>.json. SAME_EVERYWHERE stay
    as they are, and an AppImage's folder is FOLDER. `frozen` and `appimage` default to
    this copy's own."""
    if frozen is None:
        frozen = bool(getattr(sys, "frozen", False))
    if appimage is None:
        appimage = os.environ.get("APPIMAGE", "")
    upstream = [(old, new) for old, new in PHRASES[:_UPSTREAM]
                if old not in SAME_EVERYWHERE]
    built = update_phrases(frozen, appimage and FOLDER + "/OnionBoard.AppImage")
    return _rewording(upstream + built, WHOLE)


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


def install_with_qt() -> None:
    """install() once Qt's widgets are imported: the app's own import stays free of them
    (tests/core/test_prewarm.py), and nothing can set a text before the wrapping is in."""
    from soundboard.linux import when_imported
    when_imported("PySide6.QtWidgets", lambda _module: install())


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
    from soundboard.ui.kit.controls.wrapbutton import _Wraps
    _wrap(_Wraps, "setText")   # (WrapButton, WrapCheck: their own setText keeps the words)
    _wrap(QSystemTrayIcon, "showMessage", (0, 1))
    _wrap(QSystemTrayIcon, "setToolTip")
    for name in ("information", "warning", "question", "critical"):
        _wrap_static(QMessageBox, name, (1, 2))   # (parent, title, text, …)


__all__: list[str] = []
