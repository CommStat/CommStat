"""Contact details show whichever of latitude and longitude is known."""
import os
import re
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt5 import QtCore, QtWidgets

QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts)
import qrz_lookup


class CoordinateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def shown(self, **record):
        section = qrz_lookup._QRZInfoSection(skip_last_seen=True)
        self.addCleanup(section.deleteLater)
        section.update_data({"callsign": "N0CALL", **record})
        return re.sub(r"<[^>]+>", "", section.lbl_lat_lon.text())

    def test_each_combination(self):
        for lat, lon, text in ((35.5, -80.25, "Lat / Lon: 35.5 / -80.25"),
                               (35.5, None, "Lat / Lon: 35.5 / —"),
                               ("", "-80.25", "Lat / Lon: — / -80.25"),
                               (0.0, 32.5, "Lat / Lon: 0.0 / 32.5"),
                               (None, None, ""), ("", "", "")):
            with self.subTest(lat=lat, lon=lon):
                self.assertEqual(self.shown(lat=lat, lon=lon), text)

    def test_grid_override_still_hides_stale_coordinates(self):
        self.assertEqual(self.shown(lat=35.5, lon=-80.25, grid_override="EM83"), "")


if __name__ == "__main__":
    unittest.main()
