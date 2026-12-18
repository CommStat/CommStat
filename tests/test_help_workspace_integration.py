"""Main-area and Watch Floor Help with synthetic data; never start the station."""
from contextlib import contextmanager, ExitStack
import ast
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def workspace_forms():
    import socket
    import sqlite3
    import types
    from PyQt5 import QtCore, QtWidgets
    from help_center import bind_context_help, make_context_help_button, with_context_help
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guards:
        os.chdir(folder)
        guards.callback(os.chdir, original)
        def forbidden(*a, **kw):
            raise AssertionError('Unexpected station/network/settings operation')
        for obj, name in ((sqlite3, 'connect'), (socket.socket, 'connect'), (socket, 'create_connection')):
            guards.enter_context(patch.object(obj, name, side_effect=forbidden))
        import theme, config_utils
        guards.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        guards.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        import db_utils
        class Cursor:
            def execute(self, *a, **kw): return self
            def fetchall(self): return []
            def fetchone(self): return None
            def cursor(self): return self
        @contextmanager
        def empty_db(*a, **kw): yield Cursor()
        guards.enter_context(patch.object(db_utils, 'db_connect', empty_db))
        import constants
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        # Watcher Reports' print browser is never constructed or used by Help.
        guards.enter_context(patch.dict(sys.modules, {'PyQt5.QtWebEngineWidgets': types.SimpleNamespace(QWebEngineView=QtWidgets.QWidget, QWebEngineSettings=object)}))
        import rfi_watch_floor as floor
        import rfi_watcher_reports as reports
        import about
        for name in ('read_rfi_rows', 'read_presence_rows', 'read_notices', 'load_roster'):
            guards.enter_context(patch.object(floor, name, return_value=[]))
        guards.enter_context(patch.object(floor, 'read_rfi_signature', return_value=(0, 0)))
        guards.enter_context(patch.object(floor.RFIWatchFloorWindow, '_qrz_callsigns', return_value=set()))
        for name, value in [('read_reports', []), ('read_report_signature', (0, 0)), ('read_qrz_callsigns', set())]:
            guards.enter_context(patch.object(reports, name, return_value=value))
        watch = floor.RFIWatchFloorWindow()
        watch._poll_timer.stop()
        colors = watch.colors
        cases = [(watch, 'rfi.watch-floor'),
                 (floor.RosterDialog(colors), 'rfi.watch-floor'),
                 (floor.RosterEntryDialog(colors), 'rfi.watch-floor'),
                 (floor.ActivityReportDialog([], colors), 'rfi.watch-floor'),
                 (floor.CoverageHistoryDialog([], colors), 'rfi.watch-floor'),
                 (floor.CheckInDialog(colors), 'rfi.watch-floor'),
                 (reports.WatcherReportsWindow(), 'rfi.watcher-reports'),
                 (about.AboutDialog(), 'support.about')]
        cases[-2][0]._poll.stop()
        # Exercise the exact main-window Help method on real Qt tables/fields,
        # without importing/starting its station engine, WebEngine or timers.
        tree = ast.parse((Path(floor.__file__).parent / 'little_gucci.py').read_text(encoding='utf-8'))
        main = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MainWindow')
        method = next(n for n in main.body if isinstance(n, ast.FunctionDef) and n.name == '_setup_context_help')
        from ui_helpers import make_title_strip
        scope = dict(make_title_strip=make_title_strip, bind_context_help=bind_context_help, make_context_help_button=make_context_help_button, with_context_help=with_context_help, QtWidgets=QtWidgets)
        exec(compile(ast.Module(body=[method], type_ignores=[]), 'little_gucci.py', 'exec'), scope)
        shell = QtWidgets.QMainWindow()
        shell.config = types.SimpleNamespace(get_color=lambda role: {'title_bar_background': '#101010', 'title_bar_foreground': '#FFFFFF'}.get(role, constants.DEFAULT_COLORS.get(role)))
        central = QtWidgets.QWidget(shell)
        shell.setCentralWidget(central)
        layout = QtWidgets.QVBoxLayout(central)
        shell.statrep_table = QtWidgets.QTableWidget(1, 5)
        shell.message_table = QtWidgets.QTableWidget(1, 8)
        shell.contacts_table = QtWidgets.QTableWidget(1, 5)
        for attr, table in (('statrep_container', shell.statrep_table), ('message_container', shell.message_table), ('contacts_widget', shell.contacts_table)):
            container = QtWidgets.QWidget()
            setattr(shell, attr, container)
            QtWidgets.QVBoxLayout(container).addWidget(table)
            layout.addWidget(container)
        for table in (shell.statrep_table, shell.message_table, shell.contacts_table):
            table.setHorizontalHeaderLabels([''] * table.columnCount())
            table.horizontalHeader().resizeSection(0, 10)
        shell.map_widget = QtWidgets.QWidget()
        shell.feed_text = QtWidgets.QTextEdit('Synthetic traffic')
        shell.custom_filter_bar = QtWidgets.QWidget()
        shell.network_toggle_btn = QtWidgets.QPushButton('Off-Grid')
        shell.feed_combo = QtWidgets.QComboBox()
        for widget in (shell.map_widget, shell.feed_text, shell.custom_filter_bar, shell.network_toggle_btn, shell.feed_combo): layout.addWidget(widget)
        shell.statusbar = shell.statusBar()
        scope['_setup_context_help'](shell)
        from PyQt5.QtGui import QPalette
        for container in (shell.statrep_container, shell.message_container, shell.contacts_widget):
            heading = container.layout().itemAt(0).widget().findChild(QtWidgets.QLabel)
            heading.ensurePolished()
            assert heading.palette().color(QPalette.WindowText).name() == '#ffffff'
            assert heading.palette().color(QPalette.Window).name() == '#101010'
        cases.append((shell, 'tour.main'))
        for name in ('read_rfi_rows', 'read_presence_rows', 'read_notices', 'load_roster', 'read_rfi_signature'):
            guards.enter_context(patch.object(floor, name, side_effect=forbidden))
        for name in ('read_reports', 'read_report_signature', 'read_qrz_callsigns'):
            guards.enter_context(patch.object(reports, name, side_effect=forbidden))
        for module in (db_utils,):
            guards.enter_context(patch.object(module, 'db_connect', side_effect=forbidden))
        try:
            yield cases
        finally:
            for owner, _topic in cases:
                owner.hide()
                owner.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert not list(Path(folder).iterdir()), 'Unexpected application files'


def fixture():
    sys.path.insert(0, str(ROOT))
    from PyQt5 import QtCore, QtWidgets, QtTest
    from help_content import HelpCatalog
    from help_center import show_context_help
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    catalog = HelpCatalog.load()
    with workspace_forms() as cases:
        for owner, default in cases:
            owner.show()
            app.processEvents()
            before = [(w, w.text()) for w in owner.findChildren(QtWidgets.QLineEdit)]
            buttons = [w for w in owner.findChildren(QtWidgets.QToolButton) if w.property('helpTopic')]
            assert buttons, type(owner).__name__
            for button in buttons:
                topic = button.property('helpTopic')
                assert topic in catalog.by_id, topic
                button.click()
                window = owner._commstat_help_window
                assert window.current_topic == topic
                assert not window.isModal()
                window.close()
                app.processEvents()
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            assert before == [(w, w.text()) for w, _ in before]
            assert owner.property('helpTopic') == default
            owner.hide()
        shell = cases[-1][0]
        shell.show()
        field = shell.feed_text
        field.setFocus()
        app.processEvents()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_F1)
        assert shell._commstat_help_window.current_topic == 'tour.main'
        shell._commstat_help_window.close()
        app.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        for widget, topic in ((shell.statrep_table, 'receive.status-report'), (shell.message_table, 'receive.messages')):
            shell.activateWindow()
            widget.setFocus()
            app.processEvents()
            QtTest.QTest.keyClick(widget, QtCore.Qt.Key_F1)
            assert shell._commstat_help_window.current_topic == topic
            shell._commstat_help_window.close()
            app.processEvents()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    print('Workspace Help: 9 contexts passed')


class WorkspaceHelpTests(unittest.TestCase):
    def test_real_watch_floor_and_exact_main_help_method(self):
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--fixture'],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Workspace Help: 9 contexts passed', result.stdout)


if __name__ == '__main__':
    if '--fixture' in sys.argv: fixture()
    else: unittest.main()
