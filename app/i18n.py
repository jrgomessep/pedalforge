"""The app's language (pt or en): every text goes through t(pt, en). Setting "language": "" follows
Windows, "pt" or "en" forces it. It is set once at startup, before the screens are built (texts in
module-level tables are read on import), so changing it takes effect when the app opens again.
The loader's messages (loader/i18n.py: image building, flashing) follow the same language."""
import sys
from pathlib import Path

from PySide6.QtCore import QLocale

LANGS = ("pt", "en")
_lang = None


def system_lang():
    return "pt" if QLocale.system().name().lower().startswith("pt") else "en"


def set_lang(code):
    global _lang
    _lang = code if code in LANGS else system_lang()
    loader = str(Path(__file__).resolve().parent.parent / "loader")
    if loader not in sys.path:
        sys.path.insert(0, loader)
    import i18n as loader_i18n                   # loader/i18n.py (this module is app.i18n)
    loader_i18n.define(_lang)


def lang():
    if _lang is None:
        set_lang("")
    return _lang


def num(x, decimals=2):
    """A number as the language writes it: 238,10 / 10.952 in Portuguese, 238.10 / 10,952 in English."""
    s = f"{x:,.{decimals}f}"
    return s if lang() == "en" else s.translate(str.maketrans(",.", ".,"))


def t(pt, en):
    """The text in the current language: t("Próximo", "Next")."""
    return pt if lang() == "pt" else en
