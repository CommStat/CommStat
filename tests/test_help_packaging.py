"""Exercise the existing update extraction with a complete local Help bundle."""
import ast
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
HELP_FILES = ("help_center.py", "help_content.py", "help_export.py", "docs/help/topics.json")


class HelpPackagingTests(unittest.TestCase):
    def test_existing_updater_installs_nested_help_without_changing_station_files(self):
        with tempfile.TemporaryDirectory() as folder:
            install = Path(folder)
            updates = install / "updates"
            updates.mkdir()
            for name in ("config.ini", "traffic.db3"):
                (install / name).write_bytes(b"synthetic operator data to preserve")
            archive = updates / "update.zip"
            with zipfile.ZipFile(archive, "w") as package:
                for name in HELP_FILES:
                    package.write(ROOT / name, name)
                package.writestr("config.ini", "must never replace settings")
                package.writestr("traffic.db3", "must never replace station data")
            # Execute only the existing updater functions, never its startup,
            # database initialization, launcher, or live installation paths.
            source = ast.parse((ROOT / "commstat.py").read_text(encoding='utf-8'))
            functions = [node for node in source.body if isinstance(node, ast.FunctionDef)
                         and node.name in {"is_protected", "apply_update"}]
            self.assertEqual(len(functions), 2)
            namespace = {"zipfile": zipfile, "PROTECTED_FILES": {"config.ini", "traffic.db3"},
                         "SCRIPT_DIR": install, "UPDATE_FOLDER": updates, "UPDATE_ZIP": archive,
                         "print": lambda *_args: None}
            exec(compile(ast.Module(body=functions, type_ignores=[]), "commstat.py", "exec"), namespace)
            self.assertTrue(namespace["apply_update"]())
            for name in HELP_FILES:
                self.assertEqual((install / name).read_bytes(), (ROOT / name).read_bytes())
            for name in ("config.ini", "traffic.db3"):
                self.assertEqual((install / name).read_bytes(), b"synthetic operator data to preserve")
            self.assertFalse(updates.exists())
            code = """
from unittest.mock import patch
import socket, sqlite3
from PyQt5.QtWidgets import QApplication
app = QApplication([])
def forbidden(*args, **kwargs):
    raise AssertionError('Help attempted station/network activity')
with patch.object(sqlite3, 'connect', side_effect=forbidden), patch.object(socket.socket, 'connect', side_effect=forbidden):
    from help_center import HelpWindow
    window = HelpWindow()
    assert window.catalog is not None and {'setup.js8-connectors', 'transmit.status-report', 'rfi.watch-floor', 'tools.maintenance', 'contacts.qrz'}.issubset(window.catalog.by_id)
    window.navigate('transmit.status-report')
    window.export_to('offline-help.pdf', all_topics=True)
    assert 'constants' not in __import__('sys').modules
    assert 'PyQt5.QtPrintSupport' not in __import__('sys').modules
print('Isolated updated Help opens and exports offline')
"""
            result = subprocess.run([sys.executable, "-c", code], cwd=install,
                                    env=dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1"),
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((install / "offline-help.pdf").read_bytes().startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
