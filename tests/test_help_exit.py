"""Help must stop filtering app events at exit; otherwise Qt calls into Python while
it shuts down, and CommStat crashed on exit with a Help-enabled window open."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt5 import QtCore, QtWidgets
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
APP.setQuitOnLastWindowClosed(False)

import help_center


class CountingKeys(help_center._HelpKeys):
    calls = 0

    def eventFilter(self, watched, event):
        CountingKeys.calls += 1
        return super().eventFilter(watched, event)


class HelpExitTests(unittest.TestCase):
    def test_event_filter_is_removed_when_the_app_quits(self):
        owner = QtWidgets.QWidget()
        self.addCleanup(owner.deleteLater)
        CountingKeys(owner)
        event = QtCore.QEvent(QtCore.QEvent.User)
        APP.sendEvent(owner, event)
        self.assertGreater(CountingKeys.calls, 0)
        APP.aboutToQuit.emit()
        CountingKeys.calls = 0
        APP.sendEvent(owner, event)
        self.assertEqual(CountingKeys.calls, 0)


if __name__ == "__main__":
    unittest.main()
