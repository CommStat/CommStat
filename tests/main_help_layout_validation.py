#!/usr/bin/env python3
"""Actual MainWindow layout/Help validation with synthetic, inert services.

Runs the real constructor and UI builders, never application main(), station
startup, map rendering, radio/network connections or persistent settings writes.
Use --expected-platform for native CI; offscreen runs are layout evidence only.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import types
import traceback
import threading
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def prepare_output(output):
    output = output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError('Validation output must be outside the application checkout')
    output.mkdir(parents=True, exist_ok=True)
    (output/'result.json').unlink(missing_ok=True)
    return output


def run(output, expected=None):
    output = prepare_output(output)
    from PyQt5 import QtCore, QtGui, QtTest, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if expected:
        assert app.platformName() == expected, (app.platformName(), expected)
    report = {'platform': app.platformName(), 'application_root': str(ROOT),
              'boundary': 'Actual MainWindow constructor and UI/layout builders; inert map/audio/TCP/writer services and suppressed startup loads',
              'limitations': ['Synthetic data; no operational station/radio/map/network validation',
                              'Qt widget events, not human desktop acceptance',
                              'Existing FILTER overlays may cover table column text at narrow widths; their production layout is unchanged',
                              'Dark/light colors are synthetic contrast fixtures, not all built-in themes'],
              'layouts': [], 'actions': [], 'service_calls': []}

    def forbidden(*args, **kwargs):
        report['forbidden_operation_attempts'] = report.get('forbidden_operation_attempts', 0) + 1
        raise AssertionError('Unexpected station query, settings write or network operation')

    class Signal:
        def connect(self, *args): pass

    class Service:
        locked = False
        def __init__(self, *args, **kwargs): pass
        def __getattr__(self, name):
            if name.startswith('any_'): return Signal()
            if name in ('get_all_connectors', 'get_connected_clients', 'get_connected_rig_names'):
                def read(*args, **kwargs):
                    if self.locked: return forbidden()
                    return []
                return read
            if name in ('stop', 'disconnect_all'): return lambda: None
            return forbidden

    class Database:
        locked = False
        def __getattr__(self, name):
            values = {'get_default_map': 'us', 'get_user_settings': ('TEST1', 'AA00', 'CO'),
                      'get_all_groups': ['SYNTHETIC'], 'get_qrz_settings': ('', '', False),
                      'get_rfi_module_enabled': True, 'themes_available': True,
                      'get_watchlist_member_counts': {}, 'get_map_filters': [], 'has_unplayed_video': False}
            if name not in values: return forbidden
            def read(*args, **kwargs):
                if self.locked: return forbidden()
                report['service_calls'].append(name)
                return values[name]
            return read

    def capture(win, path):
        for container in (win.statrep_container, win.message_container, win.contacts_widget):
            if not container.isVisible():
                continue
            wrapper = container.layout().itemAt(0).widget()
            label = wrapper.findChild(QtWidgets.QLabel)
            button = wrapper.findChild(QtWidgets.QToolButton)
            maximum = max(label.height(), button.height()) + 2
            assert wrapper.height() <= maximum, (label.text(), wrapper.height(), maximum)
            assert wrapper.height() >= button.height() >= 30
            assert label.geometry().right() < button.geometry().left()
            assert QtGui.QFontMetrics(label.font()).horizontalAdvance(label.text()) <= label.width()
        assert win.grab().save(str(path)), 'Could not save screenshot: ' + str(path)

    original = Path.cwd()
    with tempfile.TemporaryDirectory(prefix='commstat-main-help-') as folder, ExitStack() as stack:
        os.chdir(folder)
        stack.callback(os.chdir, original)
        for target, name in [(socket.socket, 'connect'), (socket, 'create_connection'), (sqlite3, 'connect')]:
            stack.enter_context(patch.object(target, name, side_effect=forbidden))
        import config_utils, db_utils, theme, netguard
        stack.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        stack.enter_context(patch.object(db_utils, 'db_connect', side_effect=forbidden))
        stack.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        stack.enter_context(patch.object(netguard, 'add_listener', return_value=None))
        stack.enter_context(patch.object(netguard, '_user_enabled', False))
        for name in ('_write_to_disk', 'set_user_enabled', 'set_reachable'):
            stack.enter_context(patch.object(netguard, name, side_effect=forbidden))
        stack.enter_context(patch.object(QtGui.QDesktopServices, 'openUrl', side_effect=forbidden))
        class Page(QtCore.QObject):
            def setBackgroundColor(self, *args): pass
            def runJavaScript(self, *args): pass
            def setWebChannel(self, *args): pass
        class WebView(QtWidgets.QWidget):
            loadFinished = QtCore.pyqtSignal(bool)
            def __init__(self, parent=None):
                super().__init__(parent); self._page = Page(self)
                self.setStyleSheet('background:#d9e4df;border:1px solid #687b73;')
                label = QtWidgets.QLabel('Map / browser engine replaced for isolated layout validation', self)
                label.move(12, 12)
            def setPage(self, page): self._page = page
            def page(self): return self._page
            def setHtml(self, *args): pass
            def setUrl(self, *args): pass
        # Map-only imports are inert as well: no Chromium/folium/maidenhead
        # installation is needed to validate Qt's real controls and layouts.
        web_widgets = types.ModuleType('PyQt5.QtWebEngineWidgets')
        for name, value in {'QWebEngineView': WebView, 'QWebEnginePage': Page,
                            'QWebEngineProfile': QtCore.QObject, 'QWebEngineSettings': QtCore.QObject}.items():
            setattr(web_widgets, name, value)
        web_core = types.ModuleType('PyQt5.QtWebEngineCore')
        for name in ('QWebEngineUrlSchemeHandler', 'QWebEngineUrlScheme', 'QWebEngineUrlRequestJob'):
            setattr(web_core, name, QtCore.QObject)
        multimedia = types.ModuleType('PyQt5.QtMultimedia')
        multimedia.QSoundEffect = QtCore.QObject
        folium_stub = types.ModuleType('folium')
        maidenhead_stub = types.ModuleType('maidenhead')
        folium_stub.__getattr__ = lambda name: forbidden
        maidenhead_stub.__getattr__ = lambda name: forbidden
        stack.enter_context(patch.dict(sys.modules, {'PyQt5.QtWebEngineWidgets': web_widgets,
                            'PyQt5.QtWebEngineCore': web_core, 'PyQt5.QtMultimedia': multimedia, 'folium': folium_stub, 'maidenhead': maidenhead_stub}))
        import little_gucci as gui
        import help_center
        assert Path(gui.__file__).resolve() == ROOT/'little_gucci.py'
        for name in ('_BackgroundWriter', 'SoundPlayer', 'ConnectorManager', 'TCPConnectionPool'):
            stack.enter_context(patch.object(gui, name, Service))
        stack.enter_context(patch.object(gui, 'QWebEngineView', WebView))
        stack.enter_context(patch.object(gui, 'CustomWebEnginePage', Page))
        # These are service startup/persistence boundaries; UI builders are real.
        suppressed = ('_log_startup_status', '_load_initial_data', '_apply_restored_view',
                      '_save_window_position', '_setup_radar_refresh_timer',
                      '_refresh_newsfeed_for_resize', '_on_map_pane_resized', '_load_map', '_purge_old_contacts')
        for name in suppressed:
            stack.enter_context(patch.object(gui.MainWindow, name, return_value=None))
        for font in (ROOT/'fonts').glob('*.ttf'):
            QtGui.QFontDatabase.addApplicationFont(str(font))
        config_path = Path(folder)/'config.ini'
        config_path.write_text('[DIRECTEDCONFIG]\nselected_rss_feed=Disable\n', encoding='utf-8')
        sentinel = hashlib.sha256(config_path.read_bytes()).hexdigest()
        windows = []
        for mode in ('dark', 'light'):
            config = gui.ConfigManager(str(config_path))
            if mode == 'dark':
                config.colors.update(program_background='#171C22', program_foreground='#F5F5F5',
                                     title_bar_background='#0D1117', title_bar_foreground='#FFFFFF',
                                     menu_background='#26313D', menu_foreground='#FFFFFF',
                                     data_background='#202830', data_foreground='#FFFFFF')
            if mode == 'light':
                config.colors.update(program_background='#F5F5F5', program_foreground='#111111',
                                     title_bar_background='#E3E3E3', title_bar_foreground='#111111',
                                     menu_background='#EEEEEE', menu_foreground='#111111',
                                     data_background='#FFFFFF', data_foreground='#111111')
            db = Database()
            Service.locked = False
            win = gui.MainWindow(config, db); windows.append(win)
            for timer in win.findChildren(QtCore.QTimer): timer.stop()
            win.show(); app.processEvents()
            if app.platformName() != 'offscreen':
                win.raise_(); win.activateWindow(); QtTest.QTest.qWait(100)
                assert win.windowHandle() and win.windowHandle().isExposed(), 'MainWindow not exposed'
            report.setdefault('native_exposure', []).append(bool(win.windowHandle().isExposed()))
            for timer in win.findChildren(QtCore.QTimer): timer.stop()
            # Freeze synthetic state after construction. Help may not query it.
            db.locked = True
            Service.locked = True
            for name in dir(config):
                if name.startswith(('set_', 'save')) and callable(getattr(config, name)):
                    stack.enter_context(patch.object(config, name, side_effect=forbidden))
            stack.enter_context(patch.object(gui, 'write_config', side_effect=forbidden))
            stack.enter_context(patch.object(gui, 'db_connect', side_effect=forbidden))
            # Real UI widgets contain synthetic rows, retaining actual headers.
            for table in (win.statrep_table, win.message_table, win.contacts_table):
                table.blockSignals(True); table.setRowCount(2)
                for col in range(table.columnCount()):
                    table.setItem(0, col, QtWidgets.QTableWidgetItem('SYNTHETIC' if col else '1'))
                table.blockSignals(False)
            win.feed_text.setPlainText('Synthetic traffic — Help must preserve this text.')
            for width_name, width in [('normal', 1500), ('minimum', win.minimumSizeHint().width())]:
                win.resize(width, 900); app.processEvents()
                path = output/f'{mode}-{width_name}-main.png'; capture(win, path)
                report['layouts'].append({'theme': mode, 'view': 'main', 'size': [win.width(), win.height()], 'screenshot': path.name})
            # Use the production view containers without invoking data loaders.
            win.bottom_splitter.hide(); win.contacts_widget.show(); app.processEvents()
            path = output/f'{mode}-contacts.png'; capture(win, path)
            contacts_button = next(b for b in win.findChildren(QtWidgets.QToolButton) if b.property('helpTopic') == 'contacts.qrz')
            QtTest.QTest.mouseClick(contacts_button, QtCore.Qt.LeftButton); app.processEvents()
            helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
            assert helpwin.current_topic == 'contacts.qrz'
            helpwin.close(); app.processEvents()
            win.contacts_table.setFocus(); QtTest.QTest.keyClick(win.contacts_table, QtCore.Qt.Key_F1); app.processEvents()
            helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
            assert helpwin.current_topic == 'contacts.qrz'
            helpwin.close(); app.processEvents()
            report['actions'].extend([{'theme': mode, 'method': '? mouse click', 'topic': 'contacts.qrz'}, {'theme': mode, 'method': 'F1', 'topic': 'contacts.qrz'}])
            report['layouts'].append({'theme': mode, 'view': 'contacts', 'screenshot': path.name})
            win.contacts_widget.hide(); win.bottom_splitter.show(); win.custom_filter_bar.show()
            win._map_filter_state = 'custom'
            remarks = win._cf_inputs['remarks']
            remarks.blockSignals(True); remarks.setText('Unsent SYNTHETIC filter'); remarks.blockSignals(False)
            win.resize(1500, 900); app.processEvents()
            path = output/f'{mode}-custom-filter.png'; capture(win, path)
            report['layouts'].append({'theme': mode, 'view': 'custom-filter', 'size': [win.width(), win.height()], 'screenshot': path.name})
            # Test actual heading rows with allocated full-window geometry.
            for container, table in [(win.statrep_container, win.statrep_table), (win.message_container, win.message_table)]:
                wrapper = container.layout().itemAt(0).widget()
                label = wrapper.findChild(QtWidgets.QLabel)
                button = wrapper.findChild(QtWidgets.QToolButton)
                assert wrapper.height() <= max(label.height(), button.height()) + 2
                assert wrapper.height() >= button.height() >= 30
                assert label.geometry().right() < button.geometry().left()
                assert QtGui.QFontMetrics(label.font()).horizontalAdvance(label.text()) <= label.width()
                assert wrapper.geometry().bottom() < table.geometry().top()
            before = (win.feed_text.toPlainText(), win.network_toggle_btn.isChecked(), win.feed_combo.currentText(),
                      win._map_filter_state, tuple(e.text() for e in win._cf_inputs.values()), json.dumps(config.directed_config, sort_keys=True), tuple(win.content_splitter.sizes()), tuple(win.bottom_splitter.sizes()),
                      tuple(t.rowCount() for t in (win.statrep_table, win.message_table, win.contacts_table)))
            buttons = win.findChildren(QtWidgets.QToolButton)
            expected_topics = {'receive.status-report', 'receive.messages', 'contacts.qrz',
                               'settings.news-keywords', 'modes.online-offgrid', 'map.overlays', 'map.custom-filter'}
            seen = set()
            for button in buttons:
                topic = button.property('helpTopic')
                if topic not in expected_topics: continue
                if topic == 'contacts.qrz':
                    seen.add(topic); continue  # Already clicked while contacts visible.
                assert button.isVisible(), topic
                QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton); app.processEvents()
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic == topic, (helpwin.current_topic, topic)
                helpwin.close(); app.processEvents(); seen.add(topic)
                report['actions'].append({'theme': mode, 'method': '? mouse click', 'topic': topic})
            assert expected_topics <= seen, expected_topics-seen
            for widget, topic in [(win.statrep_table, 'receive.status-report'), (win.message_table, 'receive.messages'),
                                  (win.feed_combo, 'settings.news-keywords'), (win.network_toggle_btn, 'modes.online-offgrid'),
                                  (win.custom_filter_bar, 'map.custom-filter'), (win.map_widget, 'map.overlays')]:
                widget.setFocus(); QtTest.QTest.keyClick(widget, QtCore.Qt.Key_F1); app.processEvents()
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic == topic, (helpwin.current_topic, topic)
                helpwin.close(); app.processEvents()
                report['actions'].append({'theme': mode, 'method': 'F1', 'topic': topic})
            after = (win.feed_text.toPlainText(), win.network_toggle_btn.isChecked(), win.feed_combo.currentText(),
                     win._map_filter_state, tuple(e.text() for e in win._cf_inputs.values()), json.dumps(config.directed_config, sort_keys=True), tuple(win.content_splitter.sizes()), tuple(win.bottom_splitter.sizes()),
                     tuple(t.rowCount() for t in (win.statrep_table, win.message_table, win.contacts_table)))
            assert before == after, 'Help changed main-window state'
            assert hashlib.sha256(config_path.read_bytes()).hexdigest() == sentinel
            report.setdefault('state_preserved', []).append({'theme': mode, 'database_locked': db.locked, 'config_sha256': sentinel, 'ui_state_equal': before == after})
            win.hide()
        for win in windows: win.close()
        app.processEvents()
    assert not report.get('forbidden_operation_attempts'), 'A guarded operation was attempted'
    report['source_sha256'] = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'little_gucci.py', ROOT/'help_center.py', ROOT/'docs/help/topics.json', Path(__file__).resolve()]}
    report['passed'] = True
    (output/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expected-platform', choices=['windows', 'xcb', 'cocoa', 'offscreen'])
    args = parser.parse_args()
    try:
        args.output = prepare_output(args.output)
    except ValueError as error:
        parser.error(str(error))
    watchdog = threading.Timer(60, lambda: os._exit(124))
    watchdog.daemon = True
    watchdog.start()
    from PyQt5 import QtCore, QtWidgets
    app = QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    outcome = []
    def execute():
        try:
            run(args.output.resolve(), args.expected_platform)
            outcome.append(0)
        except BaseException:
            traceback.print_exc()
            outcome.append(1)
        app.exit(outcome[-1])
    # Cocoa needs an ordinary running Qt application event loop. Do not drive
    # native window creation through an external processEvents/pump loop.
    QtCore.QTimer.singleShot(0, execute)
    app.exec_()
    watchdog.cancel()
    raise SystemExit(outcome[-1] if outcome else 1)


if __name__ == '__main__':
    main()
