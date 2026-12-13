"""Settings > About's Linux beta testers card: the names come from assets/testers.txt
(soundboard/linux/testers.py), and the card sits right under the note card."""
from soundboard.linux import testers


def test_names_skip_comments_blanks_and_repeats(tmp_path):
    f = tmp_path / "testers.txt"
    f.write_text("# a comment\n\n  Pixel  \nnebula\tkat\nPixel\n#not a name\n", encoding="utf-8")
    assert testers.names(f) == ["Pixel", "nebula kat"]


def test_a_long_name_is_cut_short(tmp_path):
    f = tmp_path / "testers.txt"
    f.write_text("x" * 80 + "\n", encoding="utf-8")
    (name,) = testers.names(f)
    assert len(name) == testers.MAX_NAME and name.endswith("…")


def test_no_file_no_names(tmp_path):
    assert testers.names(tmp_path / "missing.txt") == []


def test_the_shipped_file_reads():
    assert testers._path().is_file()
    assert all(n and not n.startswith("#") for n in testers.names())


def test_the_card_sits_under_the_note(qapp, monkeypatch):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

    class Page:
        def __init__(self):
            self.dlg = SimpleNamespace()

        def _card(self, title, hint="", icon=""):
            box = QWidget()
            lay = QVBoxLayout(box)
            lay.addWidget(QLabel(title))
            lay.addWidget(QLabel(hint))
            return box, lay

        def _about(self):
            w = QWidget()
            v = QVBoxLayout(w)
            for name in ("about", "contact", "note", "disclaimer"):
                card = QWidget()
                card.setObjectName(name)
                v.addWidget(card)
                if name == "note":
                    self.dlg.alien_note = QLabel(card)
            v.addStretch(1)
            return w

    testers.patch_about(Page)
    monkeypatch.setattr(testers, "names", lambda path=None: ["Pixel", "kai"])
    page = Page()
    w = page._about()
    v = w.layout()
    order = [v.itemAt(i).widget() for i in range(v.count() - 1)]
    assert [w.objectName() for w in order[:3]] == ["about", "contact", "note"]
    assert order[3] is page.dlg.testers_card
    assert order[4].objectName() == "disclaimer"
    pills = [lb.text() for lb in page.dlg.testers_card.findChildren(QLabel)
             if lb.objectName() == "pill"]
    assert pills == ["Pixel", "kai"]
