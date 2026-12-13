"""The dock / taskbar icon on Linux desktops. GNOME (and KDE on Wayland) show a window's
icon from the .desktop file it belongs to, not the icon the window sets: with no match
the dock shows a generic gear. An AppImage installs no .desktop file and no icon, so
the first time the app's icon is made (soundboard/core/app.py, before any window):
the app says which .desktop file it is (Wayland's app id), writes that file (hidden,
portal.write_desktop_entry, with StartupWMClass for X11) and puts its icon where the
desktop looks for it (~/.local/share/icons/hicolor/256x256/apps)."""
from __future__ import annotations

import logging
from pathlib import Path

log = logging.getLogger(__name__)

SIZE = 256
_done = False


def icon_file() -> Path:
    from soundboard.linux import data_home, portal
    return (Path(data_home()) / "icons" / "hicolor" / f"{SIZE}x{SIZE}" / "apps"
            / f"{portal.APP_ID}.png")


def wm_class() -> str:
    """The class X11 windows carry (Qt: the application's name)."""
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.applicationName()


def setup(icon) -> None:
    """Once, with the app's QIcon: desktop file name, .desktop file, icon file."""
    global _done
    if _done:
        return
    _done = True
    try:
        from PySide6.QtGui import QGuiApplication
        from soundboard.linux import portal
        QGuiApplication.setDesktopFileName(portal.APP_ID)
        p = icon_file()
        pix = icon.pixmap(SIZE, SIZE)
        if not pix.isNull():
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp.png")
            if pix.save(str(tmp), "PNG"):
                tmp.replace(p)
        portal.write_desktop_entry()
    except Exception:  # noqa: BLE001 - a missing icon is never worth a failed start
        log.warning("couldn't set up the dock icon", exc_info=True)


def install(theme) -> None:
    """Wrap theme.app_icon so its first call also does setup()."""
    orig = theme.app_icon

    def app_icon(*a, **kw):
        icon = orig(*a, **kw)
        setup(icon)
        return icon

    theme.app_icon = app_icon
