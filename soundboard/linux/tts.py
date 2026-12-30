"""Linux side of soundboard.speech.tts: the built-in voices are eSpeak NG's (every
distro packages it: `espeak-ng`). Same interface as the Windows SapiTTS (voices,
voice_langs, voice_for, warm_up, refresh, synth, close), so customvoices.VoiceSet
(Piper packs, voice servers, voice programs) builds on it unchanged.

eSpeak has a voice for 100+ languages; the list keeps the ones the app has
translations for, English's accents and the desktop's own language, so the voice
picker stays short. Any eSpeak voice still works when named in config.
"""
from __future__ import annotations

import locale
import logging
import os
import re
import shutil
import subprocess
import threading

import numpy as np

from soundboard.i18n import _

log = logging.getLogger(__name__)

__all__ = ["SapiTTS", "EspeakTTS"]

PREFIX = "eSpeak "
WANTED = ("en", "de", "es", "fr", "ru", "cmn", "zh")   # the translation add-ons' languages
TIMEOUT_S = 30.0
BASE_WPM = 170


class _NoSpeech(RuntimeError):
    """eSpeak can't be used. str() says it to the user; `why`: one word for the count, from
    usagelog.EXTRA's list; `log_level`: what a line it stopped is logged at (tts.Speaker)."""

    def __init__(self, text: str, why: str):
        super().__init__(text)
        self.why = why
        self.log_level = logging.INFO if why == "not-installed" else logging.WARNING


def _not_installed() -> _NoSpeech:
    """No eSpeak: the user's to add, like FFmpeg, so it says how and is no fault."""
    return _NoSpeech(_("Install espeak-ng from your distribution's software app or package "
                       "manager, then try again."), "not-installed")


def _why(e: Exception) -> str:
    """The one word a failed voice listing is counted with, never eSpeak's own words."""
    if isinstance(e, subprocess.TimeoutExpired):
        return "timeout"
    if isinstance(e, PermissionError):
        return "refused"
    if isinstance(e, FileNotFoundError):   # there a moment ago: being updated or removed
        return "not-installed"
    return getattr(e, "why", "other")


def _exe() -> str | None:
    return shutil.which("espeak-ng") or shutil.which("espeak")


def _desktop_lang() -> str:
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var, "")
        if v and v not in ("C", "POSIX") and not v.startswith("C."):
            return v.split(".")[0].replace("_", "-").lower()
    try:
        code = locale.getlocale()[0] or ""
    except ValueError:
        code = ""
    code = code.replace("_", "-").lower()
    return "" if code in ("c", "posix") else code


def parse_voice_list(text: str) -> list[tuple[str, str]]:
    """`espeak-ng --voices` into [(language code, voice name)]."""
    out = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4 and re.fullmatch(r"\d+", parts[0]):
            out.append((parts[1], parts[3].replace("_", " ")))
    return out


def _bcp47(code: str) -> str:
    """eSpeak's code as the app's language tags: 'en-us' -> 'en-US', 'cmn' -> 'zh'."""
    if code.startswith("cmn"):
        return "zh-CN"
    head, _, tail = code.partition("-")
    return f"{head}-{tail.upper()}" if tail and len(tail) == 2 else head


class EspeakTTS:
    def __init__(self):
        self._lock = threading.Lock()
        self.voices: list[str] = []
        self.voice_langs: dict[str, str] = {}
        self._codes: dict[str, str] = {}      # display name -> eSpeak voice code
        self.error = ""
        self._loaded = False

    # -- voices
    def _load(self):
        exe = _exe()
        if exe is None:
            raise _not_installed()
        p = subprocess.run([exe, "--voices"], capture_output=True, text=True,
                           timeout=TIMEOUT_S, errors="replace")
        if p.returncode != 0:
            raise _NoSpeech(_("eSpeak failed: {error}", error=p.stderr.strip()[:200]), "refused")
        mine = _desktop_lang()
        voices, langs, codes = [], {}, {}
        for code, name in parse_voice_list(p.stdout):
            base = code.split("-")[0]
            if base not in WANTED and code != mine and base != mine.split("-")[0]:
                continue
            label = PREFIX + name
            if label in langs:
                continue
            voices.append(label)
            langs[label] = _bcp47(code)
            codes[label] = code
        # the desktop's own voice first, then American and British English, then the
        # rest as listed
        first = mine.split("-")[0]
        top = ("en-us", "en-gb")

        def rank(v: str):
            code = codes[v]
            return (code != mine, code.split("-")[0] != first,
                    top.index(code) if code in top else len(top),
                    not code.startswith("en"))
        voices.sort(key=rank)
        self.voices, self.voice_langs, self._codes = voices, langs, codes
        self._loaded = True
        log.info("eSpeak ready: %d voices", len(voices))

    def voice_for(self, lang: str, prefer: str = "", among: list[str] | None = None) -> str:
        """As SapiTTS.voice_for: `prefer` if it speaks `lang`, else the first that does;
        a language with a country looks for that country first. `among`: only these."""
        voices = self.voices if among is None else among
        if among is not None and prefer not in among:
            prefer = ""
        want = lang.lower()
        base = want.split("-")[0]

        def tag(name: str) -> str:
            return self.voice_langs.get(name, "").lower()

        def exact(name: str) -> bool:
            return "-" in want and tag(name) == want

        def speaks(name: str) -> bool:
            return tag(name).split("-")[0] == base
        for ok in (exact, speaks):
            if prefer and ok(prefer):
                return prefer
            if v := next((v for v in voices if ok(v)), ""):
                return v
        return ""

    def warm_up(self) -> list[str]:
        with self._lock:
            if not self._loaded:
                try:
                    self._load()
                    self.error = ""
                except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
                    from soundboard.core.diagnostics import errors
                    from soundboard.core.reports import usage
                    self.error = errors.plain(e)
                    why = _why(e)
                    if why == "not-installed":   # like FFmpeg: the user's to add, no fault
                        log.info("text-to-speech unavailable: %s", e)
                        usage.used_once("needs-espeak")
                    else:
                        log.warning("text-to-speech unavailable: %s", e, extra={"why": why})
            return self.voices

    def refresh(self) -> list[str]:
        with self._lock:
            self._loaded = False
        return self.warm_up()

    def _code(self, voice: str) -> str:
        if voice in self._codes:
            return self._codes[voice]
        if voice.startswith(PREFIX):   # saved on another PC: find it by name
            name = voice[len(PREFIX):]
            for label, code in self._codes.items():
                if label[len(PREFIX):] == name:
                    return code
        mine = _desktop_lang()
        return mine if mine else "en-us"

    def synth(self, text: str, voice: str = "", rate: int = 0) -> tuple[np.ndarray, int]:
        """Speak `text` into memory: (float32 mono samples, sample rate)."""
        import io

        import soundfile as sf
        text = " ".join(text.split())
        if not text:
            from soundboard.speech.voices.tts import TTS_RATE
            return np.zeros(0, np.float32), TTS_RATE
        self.warm_up()
        exe = _exe()
        if exe is None:
            raise _not_installed()
        wpm = int(BASE_WPM * 1.08 ** max(-10, min(10, int(rate))))
        # the text goes on stdin: never parsed as an option, whatever it starts with
        p = subprocess.run([exe, "-v", self._code(voice), "-s", str(wpm), "--stdout",
                            "--stdin"], input=text.encode("utf-8"), capture_output=True,
                           timeout=TIMEOUT_S)
        if p.returncode != 0 or not p.stdout:
            raise RuntimeError(_("eSpeak failed: {error}",
                                 error=p.stderr.decode(errors="replace")[:200]))
        data, sr = sf.read(io.BytesIO(p.stdout), dtype="float32", always_2d=False)
        if data.ndim > 1:
            data = data.mean(axis=1)
        return np.ascontiguousarray(data, np.float32), int(sr)

    def close(self):
        pass


SapiTTS = EspeakTTS
