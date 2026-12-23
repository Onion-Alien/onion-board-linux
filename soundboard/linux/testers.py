"""Settings > About on Linux: a "Linux beta testers" card right under the note from
the author, thanking the testers by name.

The names live in assets/testers.txt (one per line, shipped beside the catalogs), so
adding one is a one-line change with no code. With none yet the card says the reader's
name could be there: the Discord is where testers are asked for, so it doubles as the
invitation.
"""
from __future__ import annotations

import sys
from pathlib import Path

FILE_NAME = "testers.txt"
MAX_NAME = 32   # Discord's own limit for a name or a nickname; longer ones end in "…"
# a pill's least height: QLabel#pill's corners are 10 px, and Qt draws square corners
# on a box less than twice that tall (an 8.5pt line with its padding is 19 px)
PILL_H = 21


def _path() -> Path:
    """assets/testers.txt, or in the frozen app the copy at the bundle's root."""
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / FILE_NAME   # pyright: ignore[reportAttributeAccessIssue]
    return Path(__file__).resolve().parents[2] / "assets" / FILE_NAME


def names(path: Path | None = None) -> list[str]:
    """The testers' names in the file's order: blank and # lines skipped, each name
    once, any over MAX_NAME cut short. No file (or an unreadable one): none."""
    try:
        text = (path or _path()).read_text(encoding="utf-8-sig")
    except OSError:
        return []
    out: list[str] = []
    for line in text.splitlines():
        name = " ".join(line.split())   # tabs, doubled spaces
        if not name or name.startswith("#"):
            continue
        if len(name) > MAX_NAME:
            name = name[:MAX_NAME - 1].rstrip() + "…"
        if name not in out:
            out.append(name)
    return out


def _pill(name: str):
    """A name in an outlined pill (QLabel#pill, muted tone: a Settings card's QWidget
    rule clears the pill's own fill). Wider than the card's row (a long name in a
    narrow window), it shrinks and ends in "…", the whole name in its tooltip."""
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtWidgets import QLabel

    class NamePill(QLabel):
        def __init__(self):
            super().__init__(name)
            self.setObjectName("pill")
            self.setProperty("tone", "muted")
            self.setTextFormat(Qt.TextFormat.PlainText)   # a name is never markup
            self.setProperty("keepline", True)   # one line, cut short (Settings wraps labels)

        def _extra(self) -> int:   # padding and border round the words
            return super().sizeHint().width() - self.fontMetrics().horizontalAdvance(self.text())

        def sizeHint(self):   # the whole name's, even while it's shown cut short
            h = max(super().sizeHint().height(), PILL_H)
            return QSize(self._extra() + self.fontMetrics().horizontalAdvance(name), h)

        def minimumSizeHint(self):
            least = self._extra() + self.fontMetrics().horizontalAdvance("MM…")
            return QSize(min(self.sizeHint().width(), least), self.sizeHint().height())

        def resizeEvent(self, e):
            room = self.width() - self._extra()
            shown = self.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, room)
            if shown != self.text():
                self.setText(shown)
                self.setToolTip("" if shown == name else name)
            super().resizeEvent(e)

    return NamePill()


def card(page, people: list[str] | None = None):
    """The card: a heading, a thank-you line and each name in a pill, wrapping onto
    more lines as the window narrows. `page` is the About page (its _card)."""
    from PySide6.QtWidgets import QWidget

    from soundboard.i18n import _
    from soundboard.ui.kit.panels.panellayouts import Flow
    people = names() if people is None else people
    if people:
        hint = _("Thanks to everyone who tried Onion Board on Linux first and told me "
                 "what broke.")
    else:
        hint = _("Your name could be here: help test the Linux version on the Discord.")
    box, cv = page._card(_("Linux beta testers"), hint, icon="like")
    page.dlg.testers_card = box
    if people:
        holder = QWidget()
        flow = Flow(holder, gap=8)
        for name in people:
            flow.addWidget(_pill(name))
        cv.addWidget(holder)
    return box


def patch_about(page_cls):
    """Settings > About: the testers' card goes right after the note card."""
    orig_about = page_cls._about

    def _about(self):
        w = orig_about(self)
        v = w.layout()
        note = getattr(self.dlg, "alien_note", None)
        for i in range(v.count()):
            item = v.itemAt(i).widget()
            if item is not None and note is not None and item.isAncestorOf(note):
                v.insertWidget(i + 1, card(self))
                break
        else:
            v.insertWidget(max(v.count() - 1, 0), card(self))
        return w

    page_cls._about = _about
