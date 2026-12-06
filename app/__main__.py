"""PedalForge app (PySide6): python -m app"""
import multiprocessing
import sys

from PySide6.QtWidgets import QApplication

from . import i18n, settings
from .theme import QSS


def main():
    multiprocessing.freeze_support()      # the CAB fit runs in worker processes (app/fitpool.py), also in the .exe
    i18n.set_lang(settings.load()["language"])   # before the screens' modules are imported
    from .window import MainWindow
    app = QApplication(sys.argv)
    app.setApplicationName("PedalForge")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    code = app.exec()
    from . import fitpool
    fitpool.shutdown()
    sys.exit(code)


if __name__ == "__main__":
    main()
