"""Real settings/tool Help entry points with synthetic, guarded dependencies."""
from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def settings_forms(application_root=None):
    """Yield (real owner, topic) pairs; no live station state or operational calls."""
    import socket
    import sqlite3
    from PyQt5 import QtCore, QtWidgets
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guard:
        os.chdir(folder)
        guard.callback(os.chdir, original)
        def forbidden(*args, **kwargs):
            raise AssertionError('Unexpected settings, station database, sound or network operation')
        guard.enter_context(patch.object(sqlite3, 'connect', side_effect=forbidden))
        guard.enter_context(patch.object(socket.socket, 'connect', side_effect=forbidden))
        guard.enter_context(patch.object(socket, 'create_connection', side_effect=forbidden))
        import theme
        guard.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        import config_utils
        guard.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        import db_utils
        class Cursor:
            def execute(self, *args): return self
            def cursor(self): return self
            def fetchall(self): return []
            def fetchone(self): return None
        @contextmanager
        def synthetic_db(*args, **kwargs): yield Cursor()
        guard.enter_context(patch.object(db_utils, 'db_connect', synthetic_db))
        import constants
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import user_settings, groups, qrz_settings, sound_settings, news_alerts
        import watchlists, watchlist_members, one_click_watchlists
        import gridfinder, brevity, data_manager, maintenance, video_manager
        if application_root is not None:
            expected_root = Path(application_root).resolve()
            for module in (user_settings, groups, qrz_settings, sound_settings, news_alerts, watchlists, watchlist_members, one_click_watchlists, gridfinder, brevity, data_manager, maintenance, video_manager):
                assert Path(module.__file__).resolve().is_relative_to(expected_root), module.__name__
        class Data:
            blocked = False
            def __getattr__(self, name):
                values = {'get_user_settings': ('TEST1', 'EM83', 'TX'), 'get_notify_enabled': True,
                          'get_default_map': 'United States', 'get_all_groups_details': [],
                          'get_qrz_settings': ('synthetic', 'not-a-real-password', False),
                          'get_all_watchlists_details': [], 'get_watchlist_member_counts': {},
                          'get_watchlist_active_member_counts': {}, 'get_watchlist_members': [],
                          'preset_installed': False, 'get_all_videos': [], 'get_table_stats': (0, None)}
                def get(*args, **kwargs):
                    if self.blocked or name not in values: return forbidden()
                    return values[name]
                return get
        class Config:
            blocked = False
            def get_news_keywords(self):
                if self.blocked: return forbidden()
                return ['synthetic alert']
            def get_news_keywords_enabled(self):
                if self.blocked: return forbidden()
                return True
            def get_sound_file(self, event):
                if self.blocked: return forbidden()
                return 'synthetic.wav'
            def get_sound_enabled(self, event):
                if self.blocked: return forbidden()
                return False
            def __getattr__(self, name): return forbidden
        class Player:
            def __getattr__(self, name): return forbidden
        data, config = Data(), Config()
        cases = [
            (user_settings.UserSettingsDialog(data), 'setup.user'),
            (groups.GroupsDialog(data), 'setup.groups'),
            (qrz_settings.QRZSettingsDialog(data), 'settings.qrz'),
            (sound_settings.SoundSettingsDialog(config, Player()), 'settings.sounds'),
            (news_alerts.NewsKeywordsDialog(config), 'settings.news-keywords'),
            (news_alerts.NewsAlertDialog(), 'news.feed-alerts'),
            (watchlists.WatchlistsDialog(data), 'watchlists.manage'),
            (watchlist_members.WatchlistMembersDialog(data, 1, 'Synthetic'), 'watchlists.members'),
            (watchlist_members._BulkFailedDialog('Synthetic', ['TEST1']), 'watchlists.members'),
            (one_click_watchlists.OneClickWatchlistsDialog(data, forbidden, 'TEST1'), 'watchlists.one-click'),
            (gridfinder.GridFinderApp(), 'tools.grid-finder'),
            (brevity.BrevityApp(), 'tools.brevity'),
            (data_manager.DataManagerDialog(data), 'tools.data-manager'),
            (maintenance.MaintenanceDialog(callsign='TEST1'), 'tools.maintenance'),
            (video_manager.VideoManagerDialog(data), 'tools.video-manager'),
        ]
        # No query/getter, let alone operational setter, is permitted during Help.
        cases[0][0].table.selectRow(0)
        cases[0][0]._on_edit()
        cases[1][0]._on_add()
        cases[2][0].table.selectRow(0)
        cases[2][0]._on_edit()
        cases[4][0]._on_add()
        cases[6][0]._on_add()
        data.blocked = config.blocked = True
        guard.enter_context(patch.object(db_utils, 'db_connect', side_effect=forbidden))
        import ui_helpers
        guard.enter_context(patch.object(ui_helpers, 'db_connect', side_effect=forbidden))
        for module in (user_settings, groups, qrz_settings, sound_settings, news_alerts,
                       watchlists, watchlist_members, one_click_watchlists,
                       gridfinder, brevity, data_manager, maintenance, video_manager):
            if hasattr(module, 'db_connect'):
                guard.enter_context(patch.object(module, 'db_connect', side_effect=forbidden))
        try:
            yield cases
        finally:
            for owner, _topic in cases:
                owner.hide()
                owner.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert not list(Path(folder).iterdir()), 'Unexpected application files in fixture cwd'


def fixture():
    sys.path.insert(0, str(ROOT))
    from PyQt5 import QtWidgets, QtCore, QtTest
    from help_content import HelpCatalog
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    catalog = HelpCatalog.load()
    with settings_forms(application_root=ROOT) as cases:
        for owner, topic in cases:
            assert topic in catalog.by_id, 'Missing topic: ' + topic
            owner.show()
            app.processEvents()
            field = next((w for w in owner.findChildren(QtWidgets.QLineEdit) if w.isVisible() and w.isEnabled() and not w.isReadOnly()), None)
            if field is not None:
                field.setText('TEST')
            # Grid Finder updates its result table after a 400 ms debounce.
            # Finish that real query before the Help baseline; a slow font
            # lookup must not make the pre-existing query look like a Help edit.
            if type(owner).__name__ == 'GridFinderApp':
                for _ in range(100):
                    if not owner.debounce_timer.isActive():
                        break
                    QtTest.QTest.qWait(20)
                assert not owner.debounce_timer.isActive(), 'Grid query did not settle'
            def read_state(widget):
                if isinstance(widget, QtWidgets.QLineEdit): return widget.text()
                if isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)): return widget.toPlainText()
                if isinstance(widget, QtWidgets.QComboBox): return widget.currentIndex(), widget.currentText()
                if isinstance(widget, QtWidgets.QCheckBox): return widget.isChecked()
                if isinstance(widget, QtWidgets.QTableWidget):
                    return tuple(tuple(widget.item(r,c).text() if widget.item(r,c) else None for c in range(widget.columnCount())) for r in range(widget.rowCount()))
            kinds = (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit, QtWidgets.QComboBox, QtWidgets.QCheckBox, QtWidgets.QTableWidget)
            snapshot = [(widget, read_state(widget)) for widget in owner.findChildren(QtWidgets.QWidget) if isinstance(widget, kinds)]
            owner.show()
            buttons = owner.findChildren(QtWidgets.QAbstractButton)
            buttons = [b for b in buttons if b.property('helpTopic') == topic and b.text() == 'Help']
            assert len(buttons) == 1, (type(owner).__name__, len(buttons))
            assert buttons[0].text() == 'Help'
            assert not any(b.text() == '?' for b in owner.findChildren(QtWidgets.QAbstractButton))
            assert len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.text() == 'Help']) == 1
            buttons[0].click()
            window = owner._commstat_help_window
            assert window.current_topic == topic
            window.search.setText('setup')
            window.navigate('setup.js8-connectors')
            window._move_history(-1)
            window.close()
            app.processEvents()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            differences = [(type(widget).__name__, widget.objectName(), value, read_state(widget))
                           for widget, value in snapshot if read_state(widget) != value]
            assert not differences, (type(owner).__name__, differences)
            if field is not None:
                field.setFocus()
            QtTest.QTest.keyClick(field or owner, QtCore.Qt.Key_F1)
            app.processEvents()
            assert owner._commstat_help_window.current_topic == topic, type(owner).__name__
            owner._commstat_help_window.close()
            app.processEvents()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    print('Real settings/tools Help verified: ' + str(len(cases)))


class SettingsHelpIntegrationTests(unittest.TestCase):
    def test_real_settings_tools_contexts_preserve_form_state(self):
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--fixture'],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Real settings/tools Help verified: 15', result.stdout)


if __name__ == '__main__':
    if '--fixture' in sys.argv: fixture()
    else: unittest.main()
