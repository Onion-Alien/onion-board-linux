"""soundboard/linux/lang.py: the Linux wording in every language the app ships, from
assets/lang/linux/<code>.json (each catalog text the wording changes, keyed by its
Linux English)."""
import json
import re
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux wording")

ROOT = Path(__file__).resolve().parent.parent
LANG = ROOT / "assets" / "lang"
CODES = sorted(p.stem for p in LANG.glob("*.json"))
# every way this copy can run: from source, built, an AppImage (whose folder it names)
RUNS = ((False, ""), (True, ""), (True, "/opt/apps/OnionBoard.AppImage"))


def _catalog(code):
    return json.loads((LANG / f"{code}.json").read_text(encoding="utf-8"))


def _linux(code):
    return json.loads((LANG / "linux" / f"{code}.json").read_text(encoding="utf-8"))


def _needed():
    """The Linux English of every catalog text the wording changes, in any run."""
    from soundboard.linux import wording
    msgids = [k for k in _catalog("de") if not k.startswith("_")]
    out = {}
    for frozen, appimage in RUNS:
        say = wording.catalog_wording(frozen, appimage)
        for m in msgids:
            if say(m) != m:
                out.setdefault(say(m), m)
    return out


PLACEHOLDER = re.compile(r"\{[^{}]*\}")
TAG = re.compile(r"</?([a-zA-Z]+)")


def test_every_language_has_a_linux_catalog_with_every_text_and_nothing_stale():
    needed = _needed()
    assert len(needed) > 100
    for code in CODES:
        f = LANG / "linux" / f"{code}.json"
        assert f.is_file(), f"no Linux wording for {code}: {f}"
        have = _linux(code)
        missing = [k for k in needed if k not in have]
        stale = [k for k in have if k not in needed]
        assert not missing, f"{code}: translate these Linux texts: {missing}"
        assert not stale, (f"{code}: no catalog text has this Linux wording any more (the "
                           f"wording or upstream's text changed): {stale}")
    assert sorted(p.stem for p in (LANG / "linux").glob("*.json")) == CODES


def test_translations_keep_placeholders_tags_and_plural_forms():
    from soundboard import i18n
    needed = _needed()
    bad = []
    for code in CODES:
        cat = _catalog(code)
        for en, t in _linux(code).items():
            upstream = cat.get(needed.get(en, ""))
            if isinstance(upstream, list):
                if not (isinstance(t, list) and len(t) == i18n.forms(code) and all(t)):
                    bad.append(f"{code}: {en[:50]!r} needs {i18n.forms(code)} plural forms")
                    continue
                forms = t
            elif not (isinstance(t, str) and t.strip()):
                bad.append(f"{code}: {en[:50]!r} is empty")
                continue
            else:
                forms = [t]
            for form in forms:
                if sorted(PLACEHOLDER.findall(form)) != sorted(PLACEHOLDER.findall(en)) \
                        and not (isinstance(upstream, list) and "{n}" not in form):
                    bad.append(f"{code}: {en[:50]!r} placeholders {PLACEHOLDER.findall(form)}")
                if sorted(TAG.findall(form)) != sorted(TAG.findall(en)):
                    bad.append(f"{code}: {en[:50]!r} tags {TAG.findall(form)}")
    assert not bad, "\n".join(bad)


WINDOWS = re.compile(r"\bWindows\b|Recycle Bin|Task Manager|VB-Cable|Voicemeeter|"
                     r"VB-Audio|\.exe\b|\.bat\b")


def test_no_windows_words_and_the_names_kept():
    bad = []
    for code in CODES:
        for en, t in _linux(code).items():
            text = " ".join(t) if isinstance(t, list) else t
            if WINDOWS.search(text):
                bad.append(f"{code}: {text[:70]!r}")
            for name in ("Onion Board Mic", "CABLE Output", "qpwgraph", "AppImage"):
                if text.count(name) < en.count(name):
                    bad.append(f"{code}: {name!r} translated or dropped in {text[:70]!r}")
    assert not bad, "\n".join(bad)


def test_no_language_says_windows_where_the_english_doesnt(language):
    """A translation can name Windows where upstream's English doesn't ("Start when I
    sign in" → "…sign in to Windows"): its Linux file puts it right."""
    i18n = language
    from soundboard.linux import wording
    left = []
    for code in CODES:
        i18n.set_language(code)
        for msgid in _catalog(code):
            if msgid.startswith("_") or WINDOWS.search(wording.linux(msgid)):
                continue
            t = i18n._catalog.get(msgid)
            text = " ".join(t) if isinstance(t, list) else t or ""
            if re.search(r"\bWindows\b", text):
                left.append(f"{code}: {msgid[:50]!r} → {text[:60]!r}")
    assert not left, "\n".join(left)


def test_words_kept_in_every_language_are_still_there_for_linux_to_reword():
    """SAME_EVERYWHERE (tor.exe, %APPDATA%\\OnionBoard…) are reworded on screen, in any
    language: every catalog's translation has to keep them as they are."""
    from soundboard.linux import wording
    lost = []
    for code in CODES:
        cat = _catalog(code)
        for msgid, t in cat.items():
            for word in wording.SAME_EVERYWHERE:
                if word in msgid and isinstance(t, str) and t and word not in t:
                    lost.append(f"{code}: {word!r} in {t[:70]!r}")
    assert not lost, "\n".join(lost)


# ---------------------------------------------------------------- in the app

@pytest.fixture
def language():
    from soundboard import i18n
    from soundboard.linux import wording
    was, active = i18n.current(), wording.active
    wording.active = True
    yield i18n
    wording.active = active
    i18n.set_language(was)


def test_a_language_loads_with_its_linux_wording(language):
    from soundboard.linux import wording
    i18n = language
    assert getattr(i18n.set_language, "_linux_lang", False)   # linux/__init__ put it in
    i18n.set_language("de")
    de = _linux("de")
    assert i18n._("Install driver") == de["Make Onion Board Mic"]
    assert i18n._("Start with Windows") == de["Start when I sign in"]
    text = i18n._("You hear your sounds on {name} now: it's Windows' default output.",
                  name="X")
    assert text == de["You hear your sounds on {name} now: it's the system's default output."] \
        .format(name="X")
    n = i18n.ngettext("Frees about {size} by saving {n} sound again at this quality. The old "
                      "file goes to the Recycle Bin.", "", 3, size="1 MB")
    assert n == de["Frees about {size} by saving {n} sound again at this quality. The old file "
                   "goes to the Trash."][1].format(size="1 MB", n=3)
    # upstream's own tests see upstream's own translation
    wording.active = False
    assert i18n._("Install driver") == _catalog("de")["Install driver"]


def test_a_text_without_its_linux_translation_is_english_linux_words(language, tmp_path,
                                                                     monkeypatch):
    i18n = language
    (tmp_path / "linux").mkdir()
    (tmp_path / "fr.json").write_text(json.dumps(
        {"Install driver": "Installer le pilote", "Ready": "Prêt"}), encoding="utf-8")
    (tmp_path / "linux" / "fr.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(i18n, "LANG_DIR", tmp_path)
    i18n.set_language("fr")
    assert i18n._("Ready") == "Prêt"
    assert i18n._("Install driver") == "Install driver"   # → "Make Onion Board Mic" on screen


def test_the_appimage_folder_goes_into_the_update_text(language, monkeypatch):
    from soundboard.linux import lang, wording
    i18n = language
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("APPIMAGE", "/opt/a<b>/OnionBoard.AppImage")
    i18n.set_language("de")
    msgid = "<p>This copy runs from source: update it with <code>git pull</code>.</p>"
    text = i18n._(msgid)
    assert "/opt/a&lt;b&gt;" in text and wording.FOLDER not in text
    assert "git pull" not in text
    assert lang._folder("{version} x") == "/opt/a<b>"


def test_the_language_picker_speaks_each_language_the_linux_way(language):
    i18n = language
    i18n.set_language("en")
    fr = _linux("fr")
    assert i18n.in_language("fr", lambda: i18n._("Driver")) == fr["Onion Board Mic"]
    assert i18n._("Driver") == "Driver"   # English: linux() rewords it on screen


def test_each_language_is_worked_out_once(language, monkeypatch):
    """set_language runs at every start and again for each language Settings offers in
    its own words: the Linux translations are matched up once per language."""
    from soundboard.linux import lang
    i18n = language
    made = []
    real = lang.overlay
    monkeypatch.setattr(lang, "_made", {})
    monkeypatch.setattr(lang, "overlay", lambda *a: made.append(a[0]) or real(*a))
    for _ in range(3):
        i18n.set_language("de")
        i18n.in_language("fr", lambda: i18n._("Driver"))
    assert made == ["de", "fr"]
    assert i18n._("Install driver") == _linux("de")["Make Onion Board Mic"]
