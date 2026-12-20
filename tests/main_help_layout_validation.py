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
import shutil
import subprocess
import time
import sqlite3
import sys
import tempfile
import types
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def prepare_output(output):
    output = output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError('Validation output must be outside the application checkout')
    output.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'failure.json', 'diagnostics.json'):
        (output/name).unlink(missing_ok=True)
    return output


async def run(output, expected=None, geometry_only=False, geometry_reference=None):
    output = prepare_output(output)
    from PyQt5 import QtCore, QtGui, QtTest, QtWidgets
    from qt_native_runner import QtDelay
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if expected:
        assert app.platformName() == expected, (app.platformName(), expected)
    report = {'platform': app.platformName(), 'application_root': str(ROOT),
              'event_dispatch': 'Coroutine steps return to the native Qt dispatcher through QtDelay timers',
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
        assert not any(b.text() == '?' for b in win.findChildren(QtWidgets.QAbstractButton))
        for container, table in ((win.statrep_container, win.statrep_table), (win.contacts_widget, win.contacts_table)):
            assert not any(label.text() in ('Received status reports', 'Received messages', 'Contacts') for label in container.findChildren(QtWidgets.QLabel)), 'Help added a table heading'
            assert container.layout().indexOf(table) >= 0
        assert win.bottom_splitter.indexOf(win.message_table) >= 0, 'Message table must retain production splitter placement'
        settings = next(a.menu() for a in win.menuBar().actions() if a.text().replace('&', '') == 'Settings')
        assert not any('help' in a.text().lower() for a in settings.actions())
        assert win.grab().save(str(path)), 'Could not save screenshot: ' + str(path)

    def checkpoint():
        (output/'diagnostics.json').write_text(json.dumps(report, indent=2)+'\n')

    async def wait_for(predicate, description, timeout=5000):
        deadline = time.monotonic() + timeout / 1000
        while time.monotonic() < deadline:
            await QtDelay(20)
            if predicate():
                return
            await QtDelay(20)
        report['failure'] = description
        report['focus'] = {'active_window': repr(app.activeWindow()),
                           'focus_widget': repr(app.focusWidget())}
        checkpoint()
        raise AssertionError(description)

    async def activate(win):
        if not win.isVisible():
            win.show()
        if app.platformName() == 'offscreen':
            win.activateWindow()
            await QtDelay(20)
            return
        await wait_for(lambda: win.windowHandle() and win.windowHandle().isExposed(), 'MainWindow not exposed')
        win.raise_(); win.activateWindow()
        if app.platformName() == 'xcb':
            executable = shutil.which('xdotool')
            if not executable:
                raise RuntimeError('Native X11 validation requires xdotool and a window manager')
            subprocess.run([executable, 'windowactivate', '--sync', str(int(win.winId()))],
                           check=True, capture_output=True, text=True, timeout=5)
        await wait_for(win.isActiveWindow, 'MainWindow not natively active')

    async def focus(win, widget):
        await activate(win)
        widget.setFocus(QtCore.Qt.OtherFocusReason)
        await wait_for(widget.hasFocus, 'F1 target did not receive focus: ' + repr(widget))
        assert app.focusWidget() is widget
        report.setdefault('focus_checks', []).append({'target': widget.metaObject().className(),
                'native_active': win.isActiveWindow(), 'target_has_focus': widget.hasFocus()})
        checkpoint()

    async def settled(win):
        # Native mapping, DPI/font and splitter layout requests are asynchronous.
        # Require unchanged real geometry over 250 ms before measuring state.
        previous = None
        stable = 0
        for _ in range(60):
            await QtDelay(50)
            current = (win.width(), win.height(), tuple(win.content_splitter.sizes()),
                       tuple(win.bottom_splitter.sizes()))
            stable = stable + 1 if current == previous else 0
            if stable >= 5:
                return
            previous = current
        report['failure'] = 'MainWindow layout did not settle'
        checkpoint()
        raise AssertionError(report['failure'])

    def state(win, config):
        return {'feed_text': win.feed_text.toPlainText(),
                'network_toggle': win.network_toggle_btn.isChecked(),
                'selected_feed': win.feed_combo.currentText(),
                'map_filter': win._map_filter_state,
                'filter_inputs': {key: edit.text() for key, edit in win._cf_inputs.items()},
                'directed_config': json.loads(json.dumps(config.directed_config)),
                'content_splitter': win.content_splitter.sizes(),
                'bottom_splitter': win.bottom_splitter.sizes(),
                'tables': [{'rows': table.rowCount(), 'columns': table.columnCount(),
                            'cells': [[table.item(r,c).text() if table.item(r,c) else None
                                       for c in range(table.columnCount())] for r in range(table.rowCount())]}
                           for table in (win.statrep_table, win.message_table, win.contacts_table)]}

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
        if geometry_only:
            help_center = None
        else:
            import help_center
        for module in (gui, theme, config_utils, db_utils):
            assert Path(module.__file__).resolve().is_relative_to(ROOT), 'Wrong application root: ' + module.__name__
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
        try:
            for mode in (('classic', 'dark') if geometry_only else ('dark', 'light')):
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
                await activate(win)
                await settled(win)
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
                if geometry_only:
                    win.custom_filter_bar.show()
                    win._map_filter_state = 'custom'
                    references = json.loads(Path(geometry_reference).read_text())['geometry'] if geometry_reference else []
                    for name, width in [('normal', 1500), ('minimum', win.minimumSizeHint().width())]:
                        requested = next((item['owner_size'] for item in references if item['theme'] == mode and item['view'] == name), [width, 900])
                        win.resize(*requested); await settled(win)
                        button = win._cf_help_btn
                        point = button.mapTo(win, QtCore.QPoint(0, 0))
                        policy = button.sizePolicy()
                        palette = button.palette()
                        record = {'theme': mode, 'view': name, 'owner_size': [win.width(), win.height()],
                                  'requested_size': requested,
                                  'rect': [point.x(), point.y(), button.width(), button.height()],
                                  'min': [button.minimumWidth(), button.minimumHeight()],
                                  'max': [button.maximumWidth(), button.maximumHeight()],
                                  'policy': [policy.horizontalPolicy(), policy.verticalPolicy()],
                                  'font': button.font().toString(), 'qss': button.styleSheet(),
                                  'palette': {str(role): palette.color(role).name() for role in (QtGui.QPalette.Button, QtGui.QPalette.ButtonText, QtGui.QPalette.Window, QtGui.QPalette.WindowText)},
                                  'auto_default': button.autoDefault(), 'default': button.isDefault(),
                                  'bar_qss': win.custom_filter_bar.styleSheet()}
                        if geometry_reference:
                            assert record['owner_size'] == requested, 'Minimum size changed: ' + repr(record)
                        report.setdefault('geometry', []).append(record)
                        assert win.grab().save(str(output/f'{mode}-{name}-production-location.png'))
                    win.hide()
                    continue
                for width_name, width in [('normal', 1500), ('minimum', win.minimumSizeHint().width())]:
                    win.resize(width, 900); await settled(win)
                    path = output/f'{mode}-{width_name}-main.png'; capture(win, path)
                    report['layouts'].append({'theme': mode, 'view': 'main', 'size': [win.width(), win.height()], 'screenshot': path.name})
                # Use the production view containers without invoking data loaders.
                win.bottom_splitter.hide(); win.contacts_widget.show(); await settled(win)
                path = output/f'{mode}-contacts.png'; capture(win, path)
                await focus(win, win.contacts_table); QtTest.QTest.keyClick(win.contacts_table, QtCore.Qt.Key_F1); await QtDelay(20)
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic == 'contacts.qrz'
                helpwin.close(); await QtDelay(20)
                report['actions'].append({'theme': mode, 'method': 'F1', 'topic': 'contacts.qrz'})
                report['layouts'].append({'theme': mode, 'view': 'contacts', 'screenshot': path.name})
                win.contacts_widget.hide(); win.bottom_splitter.show(); win.custom_filter_bar.show()
                win._map_filter_state = 'custom'
                remarks = win._cf_inputs['remarks']
                remarks.blockSignals(True); remarks.setText('Unsent SYNTHETIC filter'); remarks.blockSignals(False)
                win.resize(1500, 900); await settled(win)
                path = output/f'{mode}-custom-filter.png'; capture(win, path)
                report['layouts'].append({'theme': mode, 'view': 'custom-filter', 'size': [win.width(), win.height()], 'screenshot': path.name})
                await activate(win); await settled(win)
                before = state(win, config)
                report.setdefault('state_before', {})[mode] = before
                checkpoint()
                expected_topics = {'tour.main', 'receive.status-report', 'receive.messages', 'contacts.qrz',
                                   'map.overlays', 'map.filters', 'map.custom-filter', 'receive.views', 'news.feed-alerts',
                                   'modes.online-offgrid', 'settings.saving'}
                assert set(win._help_topic_actions) == expected_topics
                assert win.help_menu.menuAction() in win.menuBar().actions()
                await activate(win)
                menu_action = win.help_menu.menuAction()
                menu_rect = win.menuBar().actionGeometry(menu_action)
                assert menu_rect.isValid() and not menu_rect.isEmpty()
                QtTest.QTest.mouseClick(win.menuBar(), QtCore.Qt.LeftButton, pos=menu_rect.center())
                await wait_for(lambda: win.help_menu.isVisible(), 'top-level Help menu visible')
                menu_path = output/f'{mode}-help-menu.png'
                assert win.help_menu.grab().save(str(menu_path))
                report.setdefault('menu_captures', []).append({'theme': mode, 'screenshot': menu_path.name})
                overview_action = win._help_topic_actions['tour.main']
                action_rect = win.help_menu.actionGeometry(overview_action)
                assert action_rect.isValid() and not action_rect.isEmpty()
                QtTest.QTest.mouseClick(win.help_menu, QtCore.Qt.LeftButton, pos=action_rect.center())
                await QtDelay(20)
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic == 'tour.main'
                assert not win.help_menu.isVisible()
                helpwin.close(); await QtDelay(20)
                report['actions'].append({'theme': mode, 'method': 'Help menu mouse selection', 'topic': 'tour.main'})
                for topic, action in win._help_topic_actions.items():
                    assert action.property('helpTopic') == topic
                    await activate(win)
                    action.trigger(); await QtDelay(20)
                    helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                    assert helpwin.current_topic == topic, (helpwin.current_topic, topic)
                    helpwin.close(); await QtDelay(20)
                    report['actions'].append({'theme': mode, 'method': 'Help menu action', 'topic': topic})
                win._help_contents_action.trigger(); await QtDelay(20)
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic is None
                helpwin.close(); await QtDelay(20)
                report['actions'].append({'theme': mode, 'method': 'Help menu action', 'topic': None})
                button = win._cf_help_btn
                assert button.text() == 'Help' and button.property('helpTopic') == 'map.custom-filter'
                QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton); await QtDelay(20)
                helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                assert helpwin.current_topic == 'map.custom-filter'
                helpwin.close(); await QtDelay(20)
                report['actions'].append({'theme': mode, 'method': 'Existing Help button', 'topic': 'map.custom-filter'})
                for widget, topic in [(win.statrep_table, 'receive.status-report'), (win.message_table, 'receive.messages'),
                                      (win.feed_combo, 'settings.news-keywords'), (win.network_toggle_btn, 'modes.online-offgrid'),
                                      (win.custom_filter_bar, 'map.custom-filter'), (win.map_widget, 'map.overlays')]:
                    report['current_action'] = {'theme': mode, 'method': 'F1', 'topic': topic}
                    checkpoint()
                    await focus(win, widget); QtTest.QTest.keyClick(widget, QtCore.Qt.Key_F1); await QtDelay(20)
                    helpwin = next(w for w in app.topLevelWidgets() if isinstance(w, help_center.HelpWindow) and w.isVisible())
                    assert helpwin.current_topic == topic, (helpwin.current_topic, topic)
                    helpwin.close(); await QtDelay(20)
                    report['actions'].append({'theme': mode, 'method': 'F1', 'topic': topic})
                await activate(win); await settled(win)
                after = state(win, config)
                differences = {key: {'before': before[key], 'after': after[key]}
                               for key in before if before[key] != after[key]}
                report.setdefault('state_after', {})[mode] = after
                report.setdefault('state_differences', {})[mode] = differences
                checkpoint()
                assert not differences, 'Help changed main-window state: ' + json.dumps(differences, sort_keys=True)
                assert hashlib.sha256(config_path.read_bytes()).hexdigest() == sentinel
                report.setdefault('state_preserved', []).append({'theme': mode, 'database_locked': db.locked, 'config_sha256': sentinel, 'ui_state_equal': before == after})
                win.hide()
        finally:
            # Close only owned windows before ExitStack restores service and
            # persistence methods, including assertion/coroutine failures.
            for helpwin in list(app.topLevelWidgets()):
                if help_center is not None and isinstance(helpwin, help_center.HelpWindow) and any(
                        helpwin.parent() is owner for owner in windows):
                    for timer in helpwin.findChildren(QtCore.QTimer):
                        timer.stop()
                    helpwin.close()
                    helpwin.deleteLater()
            for win in reversed(windows):
                for timer in win.findChildren(QtCore.QTimer):
                    timer.stop()
                win.close()
                win.deleteLater()
            # Safe on coroutine.close(): process deferred object destruction
            # while the guards are installed, without yielding or pumping input.
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert not report.get('forbidden_operation_attempts'), 'A guarded operation was attempted'
    source_paths = [ROOT/'little_gucci.py', ROOT/'ui_helpers.py', ROOT/'help_center.py', ROOT/'docs/help/topics.json', Path(__file__).with_name('qt_native_runner.py'), Path(__file__).resolve()]
    report['source_sha256'] = {(str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else 'test-provider/'+p.name): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_paths if p.exists()}
    report['passed'] = True
    (output/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--application-root', type=Path)
    parser.add_argument('--geometry-only', action='store_true')
    parser.add_argument('--geometry-reference', type=Path)
    parser.add_argument('--expected-platform', choices=['windows', 'xcb', 'cocoa', 'offscreen'])
    args = parser.parse_args()
    if args.application_root:
        ROOT = args.application_root.resolve()
        sys.path.insert(0, str(ROOT))
    try:
        args.output = prepare_output(args.output)
    except ValueError as error:
        parser.error(str(error))
    from qt_native_runner import run_qt_validation
    def failure(error):
        (args.output/'failure.json').write_text(json.dumps(
            {'passed': False, 'traceback': ''.join(traceback.format_exception(error))}, indent=2)+'\n')
    raise SystemExit(run_qt_validation(lambda: run(args.output.resolve(), args.expected_platform, args.geometry_only, args.geometry_reference),
                                      on_failure=failure, timeout_seconds=180))


if __name__ == '__main__':
    main()
