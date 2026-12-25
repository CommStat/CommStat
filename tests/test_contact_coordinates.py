"""Contact details show whichever of latitude and longitude is known."""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]


class CoordinateTests(unittest.TestCase):
    def run_fixture(self, case):
        result = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--fixture", case],
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"Coordinate fixture passed: {case}", result.stdout)

    def test_each_combination(self):
        self.run_fixture("combinations")

    def test_grid_override_still_hides_stale_coordinates(self):
        self.run_fixture("grid-override")


def coordinate_fixture(case):
    """Use real labels with inert map/lookup services and no station access."""
    import importlib.abc

    class NoApplicationDependencies(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname in {"folium", "maidenhead", "little_gucci", "PyQt5.QtWebEngineWidgets"}:
                raise AssertionError(f"Coordinate fixture tried to load application dependency: {fullname}")

    # Make accidental real imports fail even on a developer's fully installed PC.
    sys.meta_path.insert(0, NoApplicationDependencies())
    sys.path.insert(0, str(ROOT))
    from PyQt5 import QtWidgets
    from test_help_transmit_integration import transmit_forms

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    with transmit_forms() as forms:
        owner = next(owner for owner, topic in forms if topic == "contacts.qrz")
        section = owner.qrz_info
        assert Path(sys.modules[type(section).__module__].__file__).resolve() == ROOT / "qrz_lookup.py"
        section._skip_last_seen = True

        def shown(**record):
            section.update_data({"callsign": "N0CALL", **record})
            return re.sub(r"<[^>]+>", "", section.lbl_lat_lon.text())

        if case == "grid-override":
            assert shown(lat=35.5, lon=-80.25, grid_override="EM83") == ""
        elif case == "combinations":
            check_combinations(shown)
        else:
            raise ValueError(f"Unknown coordinate fixture: {case}")
    print(f"Coordinate fixture passed: {case}")


def check_combinations(shown):
    for lat, lon, text in ((35.5, -80.25, "Lat / Lon: 35.5 / -80.25"),
                          (35.5, None, "Lat / Lon: 35.5 / —"),
                          ("", "-80.25", "Lat / Lon: — / -80.25"),
                          (0.0, 32.5, "Lat / Lon: 0.0 / 32.5"),
                          (None, None, ""), ("", "", "")):
        actual = shown(lat=lat, lon=lon)
        assert actual == text, (lat, lon, actual, text)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fixture":
        coordinate_fixture(sys.argv[2])
    else:
        unittest.main()
