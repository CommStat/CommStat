"""Real pilot forms with synthetic dependencies in a disposable child process."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class PilotCallerIntegrationTests(unittest.TestCase):
    def test_real_pilot_forms_preserve_unsaved_state_during_help(self):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--fixture"],
                                capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("JS8 Connectors, Status Report, Themes: state preserved", result.stdout)


def fixture():
    evidence_dir = Path(os.environ["COMMSTAT_HELP_EVIDENCE_DIR"]).resolve() if os.environ.get("COMMSTAT_HELP_EVIDENCE_DIR") else None
    from contextlib import contextmanager, ExitStack
    import socket
    import sqlite3
    import tempfile
    from unittest.mock import patch
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from PyQt5 import QtWidgets, QtCore
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    original_cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guard:
        os.chdir(folder)
        # Windows cannot remove the process's current directory. Restore it
        # before TemporaryDirectory exits, including when an assertion fails.
        guard.callback(os.chdir, original_cwd)
        def forbidden(*args, **kwargs):
            raise AssertionError("Unexpected station, network or settings operation")
        guard.enter_context(patch.object(sqlite3, "connect", side_effect=forbidden))
        guard.enter_context(patch.object(socket.socket, "connect", side_effect=forbidden))
        guard.enter_context(patch.object(socket, "create_connection", side_effect=forbidden))
        import theme
        guard.enter_context(patch.object(theme, "apply_saved", return_value=None))
        import config_utils
        guard.enter_context(patch.object(config_utils, "write_config", side_effect=forbidden))
        import db_utils
        class EmptyCursor:
            def execute(self, *args): return self
            def fetchall(self): return []
            def fetchone(self): return None
            def cursor(self): return self
        @contextmanager
        def synthetic_database(*args, **kwargs):
            yield EmptyCursor()
        guard.enter_context(patch.object(db_utils, "db_connect", synthetic_database))
        import constants
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import ui_helpers
        import js8_connectors
        import statrep
        import themes
        class Manager:
            def get_all_connectors(self, **kwargs): return []
            def __getattr__(self, name): return forbidden
        class ThemeDB:
            def get_themes(self):
                return [{"uuid": theme.CLASSIC_UUID, "name": "Fixture Theme", "author": "Fixture",
                         "colors": dict(constants.DEFAULT_COLORS), "source": "user", "is_builtin": False}]
            def __getattr__(self, name): return forbidden
        class Config:
            def get_theme_uuid(self): return theme.CLASSIC_UUID
            def __getattr__(self, name): return forbidden
        manager = Manager()
        connectors = js8_connectors.JS8ConnectorsDialog(manager, None)
        connectors._on_add()
        connectors._iw_rig.setText("Unsaved test rig")
        connectors._iw_rf_ack.setChecked(False)
        report = statrep.StatRepDialog(None, manager)
        report.grid_field.setText("EM83cv")
        report.editor.ota_edit.setPlainText("Unsaved radio text")
        report_state = (report.grid_field.text(), report.editor.ota_edit.toPlainText(), report.editor.oti_edit.toPlainText())
        theme_dialog = themes.ThemesDialog(ThemeDB(), Config())
        theme_dialog._colors["module_background"] = "#123456"
        theme_dialog._dirty = True
        for owner, topic in [(connectors, "setup.js8-connectors.rf-ack"),
                             (report, "transmit.status-report"), (theme_dialog, "settings.themes")]:
            owner.show()
            with patch.object(ui_helpers, "db_connect", side_effect=forbidden), \
                 patch.object(statrep, "db_connect", side_effect=forbidden):
                next(b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property('helpTopic') and b.text() == 'Help').click()
                window = owner._commstat_help_window
                expected = "setup.js8-connectors" if owner is connectors else topic
                assert window.current_topic == expected
                if owner is connectors:
                    tip = next(label for label in owner.findChildren(QtWidgets.QLabel) if "help:setup.js8-connectors.rf-ack" in label.text())
                    tip.linkActivated.emit("help:setup.js8-connectors.rf-ack")
                    assert window.current_topic == "setup.js8-connectors.rf-ack"
                if evidence_dir is not None:
                    assert not evidence_dir.is_relative_to(Path(folder)), "Evidence must remain outside disposable application cwd"
                    evidence_dir.mkdir(parents=True, exist_ok=True)
                    app.processEvents()
                    stem = type(owner).__name__
                    assert owner.grab().save(str(evidence_dir / (stem + "-form.png")))
                    assert window.grab().save(str(evidence_dir / (stem + "-help.png")))
                window.navigate("setup.js8-connectors")
                window._move_history(-1)
                window.search.setText("RF Ack")
                window.close()
                app.processEvents()
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert connectors._iw_rig.text() == "Unsaved test rig"
        assert not connectors._iw_rf_ack.isChecked()
        assert (report.grid_field.text(), report.editor.ota_edit.toPlainText(), report.editor.oti_edit.toPlainText()) == report_state
        assert theme_dialog._colors["module_background"] == "#123456" and theme_dialog._dirty
        for owner in [connectors, report, theme_dialog]: owner.deleteLater()
        app.processEvents()
        assert not list(Path(folder).iterdir()), "Fixture unexpectedly wrote application files"
        print("JS8 Connectors, Status Report, Themes: state preserved")
    assert Path.cwd() == original_cwd


if __name__ == "__main__":
    if "--fixture" in sys.argv: fixture()
    else: unittest.main()
