#!/usr/bin/env python3
"""Open the isolated Help viewer without starting CommStat or loading station data."""
from pathlib import Path
import argparse
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt5.QtGui import QFont, QFontDatabase
from PyQt5.QtWidgets import QApplication
from help_center import HelpWindow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default=None, help="Optional stable Help topic identifier")
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    font_dir = Path(__file__).resolve().parents[1] / "fonts"
    for name in ("Roboto-Regular.ttf", "Roboto-Bold.ttf", "RobotoSlab-Bold.ttf"):
        QFontDatabase.addApplicationFont(str(font_dir / name))
    app.setFont(QFont("Roboto", 10))
    window = HelpWindow()
    window.setWindowTitle("CommStat Help — isolated full-app preview")
    window.navigate(args.topic)
    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
