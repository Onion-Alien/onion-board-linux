"""The Linux wording in every language, not only English.

linux/wording.py rewords English as it reaches the screen; a translated text has
none of its English left to match. So when a language loads, each catalog text the
Linux wording changes takes its translation from assets/lang/linux/<code>.json
instead: the same format as the app's catalogs (English → translation), keyed by the
text's Linux English (wording.catalog_wording()), so a rewording that changes leaves
its old translation unused and tests/test_linux_lang.py names it.

A text with no Linux translation falls back to English, which linux() rewords: right
but in English, never Windows' words in the reader's language. The catalog keeps
upstream's own translations underneath: with the wording off (upstream's own tests,
tests/platform_hooks.py) a lookup gives those.
"""
from __future__ import annotations

import html
import os

from soundboard.linux import wording

FOLDER_NAME = "linux"   # beside the catalogs: assets/lang/linux, shipped as lang/linux


class LinuxCatalog(dict):
    """A language's catalog with the Linux translations over it (while the wording is
    on: i18n's _() and ngettext() look texts up with .get())."""

    def __init__(self, catalog: dict, linux: dict):
        super().__init__(catalog)
        self.linux = linux

    def get(self, key, default=None):
        if wording.active and key in self.linux:
            return self.linux[key]
        return super().get(key, default)


def _folder(msgid: str) -> str:
    """The AppImage's folder as it goes into `msgid`'s translation: escaped for rich
    text, braces doubled where the text is filled in."""
    folder = os.path.dirname(os.environ.get("APPIMAGE", ""))
    if "<" in msgid:
        folder = html.escape(folder)
    if "{" in msgid:
        folder = folder.replace("{", "{{").replace("}", "}}")
    return folder


def overlay(code: str, catalog: dict, lang_dir) -> dict:
    """msgid → its Linux translation (None: none yet, use the English) for every text
    in `catalog` the Linux wording changes, and every one the Linux file has."""
    import json
    try:
        own = json.loads((lang_dir / FOLDER_NAME / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        own = {}
    say = wording.catalog_wording()
    out: dict = {}
    for msgid in catalog:
        if msgid.startswith("_"):
            continue
        key = say(msgid)
        # (a text the wording leaves alone still takes its Linux translation if it has
        # one: "Start when I sign in" is "…sign in to Windows" in some languages)
        if key == msgid and msgid not in own:
            continue
        t = own.get(key)
        if isinstance(t, str) and wording.FOLDER in t:
            t = t.replace(wording.FOLDER, _folder(msgid))
        ok = (isinstance(t, str) and t) or (isinstance(t, list) and t and all(t))
        out[msgid] = t if ok else None
    return out


_made: dict = {}   # overlay() per language: it rewords ~5,500 texts (tens of ms)


def _overlay(code: str, catalog: dict, lang_dir) -> dict:
    """overlay(), once per language: set_language runs at every start and again for
    each language Settings and the set-up offer in their own words."""
    import sys
    # (the update texts name how this copy runs and the AppImage's folder)
    key = (code, str(lang_dir), bool(getattr(sys, "frozen", False)),
           os.environ.get("APPIMAGE", ""))
    if key not in _made:
        _made[key] = overlay(code, catalog, lang_dir)
    return _made[key]


def install(i18n) -> None:
    """Make i18n.set_language put the Linux translations over each catalog it loads."""
    if getattr(i18n.set_language, "_linux_lang", False):
        return
    upstream = i18n.set_language

    def set_language(code):
        used = upstream(code)
        if i18n._catalog:
            i18n._catalog = LinuxCatalog(i18n._catalog,
                                         _overlay(used, i18n._catalog, i18n.LANG_DIR))
        return used

    set_language._linux_lang = True
    i18n.set_language = set_language
    if i18n._catalog and not isinstance(i18n._catalog, LinuxCatalog):
        i18n._catalog = LinuxCatalog(i18n._catalog,
                                     _overlay(i18n._lang, i18n._catalog, i18n.LANG_DIR))


__all__: list[str] = []
