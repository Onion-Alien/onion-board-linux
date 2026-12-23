"""The dock's icon (soundboard/linux/dockicon.py): GNOME shows the icon of the .desktop
file a window belongs to, and an AppImage installs none, so the app writes its own."""
import sys

import pytest

from soundboard.linux import dockicon, portal

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux desktops' dock")


def test_the_first_icon_sets_up_the_desktop_file_and_icon(qapp, monkeypatch):
    from PySide6.QtGui import QGuiApplication

    from soundboard.ui.kit.appearance import theme
    monkeypatch.setattr(dockicon, "_done", False)
    theme.app_icon()   # wrapped at import: the app's first icon does the setup
    assert QGuiApplication.desktopFileName() == portal.APP_ID
    png = dockicon.icon_file()
    assert png.is_file() and png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert png.name == f"{portal.APP_ID}.png" and "hicolor" in png.parts
    text = portal.desktop_entry().read_text(encoding="utf-8")
    assert f"Icon={portal.APP_ID}" in text and "NoDisplay=true" in text
    assert f"StartupWMClass={dockicon.wm_class()}" in text


def test_it_is_done_once(qapp, monkeypatch):
    from soundboard.ui.kit.appearance import theme
    monkeypatch.setattr(dockicon, "_done", False)
    calls = []
    monkeypatch.setattr(portal, "write_desktop_entry", lambda: calls.append(1) or True)
    theme.app_icon()
    theme.app_icon()
    assert calls == [1]


def test_a_failure_never_stops_the_start(qapp, monkeypatch, caplog):
    from soundboard.ui.kit.appearance import theme
    monkeypatch.setattr(dockicon, "_done", False)

    def boom():
        raise OSError("read-only home")
    monkeypatch.setattr(portal, "write_desktop_entry", boom)
    assert not theme.app_icon().isNull()
    assert "dock icon" in caplog.text
