"""PedalForge app (PySide6): python -m app"""
import sys

from PySide6.QtWidgets import QApplication

from .theme import QSS
from .window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PedalForge")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
