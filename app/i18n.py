"""The app's language (pt or en). The whole app is still in Portuguese; new texts (the tour first)
come in both languages through t(). Setting "language": "" follows Windows, "pt" or "en" forces it."""
from PySide6.QtCore import QLocale

LANGS = ("pt", "en")
_lang = None


def system_lang():
    return "pt" if QLocale.system().name().lower().startswith("pt") else "en"


def set_lang(code):
    global _lang
    _lang = code if code in LANGS else system_lang()


def lang():
    if _lang is None:
        set_lang("")
    return _lang


def t(pt, en):
    """The text in the current language: t("Próximo", "Next")."""
    return pt if lang() == "pt" else en
