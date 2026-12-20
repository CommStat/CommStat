#!/usr/bin/env python3
"""Native Qt GUI validation using real forms and synthetic station dependencies.

Run only in an isolated checkout/package. This never starts the CommStat main
window. X11 under Xvfb is a native xcb backend with a virtual display, not a
physical Linux desktop or human acceptance test.
"""
import argparse
import faulthandler
import time
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))

from qt_native_runner import QtDelay, run_qt_validation


async def run(output, expected):
    from PyQt5 import QtCore, QtGui, QtTest, QtWidgets
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    actual = app.platformName()
    assert actual == expected, f"Expected native {expected}, got {actual}"
    assert actual not in {'offscreen', 'minimal'}, 'Native validation cannot use a headless Qt plugin'
    output.mkdir(parents=True, exist_ok=True)
    report = {'platform': actual, 'os': platform.platform(), 'python': platform.python_version(),
              'qt': QtCore.QT_VERSION_STR, 'display': os.environ.get('DISPLAY'),
              'method': 'automated native Qt windows, widget mouse/key events and focus checks',
              'event_dispatch': 'QTimer-separated steps through the normal Qt event loop',
              'activation_method': ('xdotool EWMH windowactivate --sync through the X11 window manager'
                                    if actual == 'xcb' else 'Qt native window raise/activate request'),
              'limitations': ['Synthetic station dependencies; no real station or radio',
                              'Automated validation is not human desktop acceptance',
                              'PDF output engine and native options Cancel checked; native OS Save chooser is not automated',
                              'X11 may use an Xvfb virtual display; Windows may use a hosted desktop'],
              'forms': [], 'exports': []}
    original_cwd = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guards:
        os.chdir(folder)
        guards.callback(os.chdir, original_cwd)
        def forbidden(*args, **kwargs):
            raise AssertionError('Unexpected station database, network or settings operation')
        guards.enter_context(patch.object(sqlite3, 'connect', side_effect=forbidden))
        guards.enter_context(patch.object(socket.socket, 'connect', side_effect=forbidden))
        guards.enter_context(patch.object(socket, 'create_connection', side_effect=forbidden))
        import theme
        guards.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        import config_utils
        guards.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        import db_utils
        class EmptyCursor:
            def execute(self, *args): return self
            def fetchall(self): return []
            def fetchone(self): return None
            def cursor(self): return self
        @contextmanager
        def synthetic_database(*args, **kwargs):
            yield EmptyCursor()
        guards.enter_context(patch.object(db_utils, 'db_connect', synthetic_database))
        import constants
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import ui_helpers
        import js8_connectors
        import statrep
        import themes
        from help_center import show_context_help
        import help_center
        for module in (js8_connectors, statrep, themes, help_center):
            assert Path(module.__file__).resolve().is_relative_to(ROOT), 'Wrong application root: ' + module.__name__
        for name in ('Roboto-Regular.ttf', 'Roboto-Bold.ttf'):
            QtGui.QFontDatabase.addApplicationFont(str(ROOT / 'fonts' / name))
        class Manager:
            def get_all_connectors(self, **kwargs): return []
            def __getattr__(self, name): return forbidden
        class ThemeDB:
            def get_themes(self):
                return [{'uuid': theme.CLASSIC_UUID, 'name': 'Synthetic validation theme',
                         'author': 'Fixture', 'colors': dict(constants.DEFAULT_COLORS),
                         'source': 'user', 'is_builtin': False}]
            def __getattr__(self, name): return forbidden
        class Config:
            def get_theme_uuid(self): return theme.CLASSIC_UUID
            def __getattr__(self, name): return forbidden
        async def events():
            await QtDelay(50)
        async def activate(widget):
            # Show hidden windows once. Subsequent focus requests only raise
            # and activate them, preserving their existing modal lifecycle.
            if not widget.isVisible():
                widget.show()
            # Mapping is asynchronous. Activate only once the native window is
            # exposed, so Cocoa/X11 cannot discard a premature focus request.
            exposed_deadline = time.monotonic() + 5
            while not widget.windowHandle().isExposed() and time.monotonic() < exposed_deadline:
                await QtDelay(20)
            assert widget.windowHandle().isExposed(), 'Window not exposed'
            widget.raise_()
            widget.activateWindow()
            if actual == 'xcb':
                # Model the user explicitly choosing a window. Openbox may
                # reject an application's later activation request as focus
                # stealing when its Help window currently owns focus. Ask the
                # real WM through EWMH rather than bypassing native focus with
                # QApplication.setActiveWindow. Qt focus/input assertions below
                # remain mandatory; a rejected/failed WM request fails the test.
                executable = shutil.which('xdotool')
                if not executable:
                    raise RuntimeError('Native X11 validation requires xdotool and a window manager')
                await QtDelay(20)
                subprocess.run([executable, 'windowactivate', '--sync', str(int(widget.winId()))],
                               check=True, capture_output=True, text=True, timeout=5)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                await QtDelay(20)
                if widget.windowHandle().isExposed() and widget.isActiveWindow():
                    break
            assert widget.windowHandle().isExposed(), 'Window not exposed'
            assert widget.isActiveWindow(), 'Window not active: ' + type(widget).__name__
            await events()
        host = QtWidgets.QWidget()
        host.setWindowTitle('Synthetic validation host')
        host.resize(500, 300)
        await activate(host)
        manager = Manager()
        connectors = js8_connectors.JS8ConnectorsDialog(manager, None, parent=host)
        connectors._on_add()
        connectors._iw_rig.setText('Unsaved synthetic rig')
        connectors._iw_rf_ack.setChecked(False)
        report_form = statrep.StatRepDialog(None, manager, parent=host)
        report_form.editor.ota_edit.setPlainText('Unsaved synthetic radio text')
        report_form.grid_field.setText('EM83cv')
        theme_form = themes.ThemesDialog(ThemeDB(), Config(), parent=host)
        theme_form._colors['module_background'] = '#123456'
        theme_form._dirty = True
        cases = [(connectors, 'setup.js8-connectors', connectors._iw_rig),
                 (report_form, 'transmit.status-report', report_form.grid_field),
                 (theme_form, 'settings.themes', theme_form.findChild(QtWidgets.QComboBox))]
        # From this point on even the synthetic query adapters must not be used
        # by Help. Constructors above are the only permitted query clients.
        with patch.object(ui_helpers, 'db_connect', side_effect=forbidden), \
             patch.object(statrep, 'db_connect', side_effect=forbidden):
            for owner, topic, field in cases:
                stem = type(owner).__name__
                print('CHECK', stem, 'start', flush=True)
                owner.setWindowModality(QtCore.Qt.ApplicationModal)
                await activate(owner)
                print('CHECK', stem, 'owner active', flush=True)
                assert app.activeModalWidget() is owner
                buttons = [b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property('helpTopic') and b.text() == 'Help']
                assert len(buttons) == 1 and buttons[0].text() == 'Help', type(owner).__name__
                assert len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.text() == 'Help']) == 1
                assert not any(b.text() == '?' for b in owner.findChildren(QtWidgets.QAbstractButton))
                button = buttons[0]
                QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
                await events()
                help_window = owner._commstat_help_window
                assert help_window.current_topic == topic
                await activate(help_window)
                print('CHECK', stem, 'help active', flush=True)
                assert not help_window.isModal()
                assert app.activeModalWidget() is owner, 'Help unexpectedly changed modality'
                # Help accepts native-window focus and actual widget input.
                QtTest.QTest.mouseClick(help_window.search, QtCore.Qt.LeftButton)
                QtTest.QTest.keyClicks(help_window.search, 'RF Ack')
                assert help_window.search.text() == 'RF Ack'
                assert help_window.search.hasFocus()
                help_window.navigate('setup.js8-connectors.rf-ack')
                help_window._move_history(-1)
                assert help_window.current_topic == topic
                # The originating application-modal form remains editable while
                # the non-modal child Help window stays visible.
                await activate(owner)
                QtTest.QTest.mouseClick(field, QtCore.Qt.LeftButton)
                if isinstance(field, QtWidgets.QComboBox):
                    field.hidePopup()
                    field.setFocus(QtCore.Qt.TabFocusReason)
                await events()
                assert field.hasFocus(), 'Working form cannot receive focus with Help open'
                if owner is connectors:
                    field.selectAll()
                    QtTest.QTest.keyClicks(field, 'Help edit rig')
                    assert field.text() == 'Help edit rig'
                    assert not owner._iw_rf_ack.isChecked()
                elif owner is report_form:
                    field.selectAll()
                    QtTest.QTest.keyClicks(field, 'EM83cv')
                    assert field.text().upper() == 'EM83CV'
                    assert owner.editor.ota_edit.toPlainText() == 'Unsaved synthetic radio text'
                else:
                    assert owner._colors['module_background'] == '#123456' and owner._dirty
                print('CHECK', stem, 'form edited', flush=True)
                assert help_window.isVisible()
                # Focused RF Ack control routes F1 precisely, other controls use
                # their window topic. This is a real keyboard event, not .click().
                f1_field = owner._iw_rf_ack if owner is connectors else field
                f1_field.setFocus()
                QtTest.QTest.keyClick(f1_field, QtCore.Qt.Key_F1)
                await events()
                expected_topic = 'setup.js8-connectors.rf-ack' if owner is connectors else topic
                assert help_window.current_topic == expected_topic
                await activate(help_window)
                print('CHECK', stem, 'f1 complete', flush=True)
                assert owner.grab().save(str(output / (stem + '-form.png')))
                assert help_window.grab().save(str(output / (stem + '-help.png')))
                help_window.close()
                # Reopen before deferred deletion, then verify the old instance
                # cannot remove the new one or steal its focus.
                print('CHECK', stem, 'closed', flush=True)
                new = show_context_help(owner, topic)
                await events()
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                await events()
                assert owner._commstat_help_window is new and new.isVisible()
                await activate(new)
                if owner is report_form:
                    canceled = []
                    def cancel_export_options():
                        active = app.activeModalWidget()
                        assert active is not None and active.windowTitle() == 'Export Help to PDF'
                        active.reject()
                        canceled.append(True)
                    QtCore.QTimer.singleShot(150, cancel_export_options)
                    new._choose_export()
                    assert canceled == [True], 'Native export options Cancel did not run'
                    report['native_export_options_cancel'] = True
                    for scope, all_topics, prerequisites, size in [('current', False, False, 'Letter'),
                                                                ('all', True, False, 'A4'),
                                                                ('prerequisites', False, True, 'Letter')]:
                        target = output / ('help-' + scope + '.pdf')
                        new.export_to(target, all_topics=all_topics, include_prerequisites=prerequisites,
                                      paper_size=size, overwrite=target.exists())
                        assert target.read_bytes().startswith(b'%PDF-')
                        report['exports'].append({'scope': scope, 'paper': size, 'file': target.name,
                                                  'bytes': target.stat().st_size})
                QtTest.QTest.keyClick(new, QtCore.Qt.Key_Escape)
                await events()
                assert owner.isVisible()
                report['forms'].append({'window': stem, 'topic': topic, 'application_modal': True,
                                        'native_exposed_and_active': True, 'help_and_form_focus': True,
                                        'unsaved_state': 'preserved', 'contextual_f1': True,
                                        'close_reopen_escape': True})
                # Hide instead of rejecting a dirty theme form (which rightly
                # asks to save). Destruction does not mutate synthetic settings.
                owner.hide()
                owner.deleteLater()
                QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                await events()
        # Full-app entry points share these real-form factories with offscreen
        # regressions. The factories substitute station services only, not Help.
        from test_help_settings_integration import settings_forms
        from test_help_transmit_integration import transmit_forms, state
        from test_help_workspace_integration import workspace_forms
        for factory in (settings_forms, transmit_forms, workspace_forms):
            with factory() as extended:
                for owner, topic in extended:
                    stem = type(owner).__name__ + "-" + topic
                    module = sys.modules[type(owner).__module__]
                    if getattr(module, "__file__", None) and not type(owner).__module__.startswith("PyQt5"):
                        assert Path(module.__file__).resolve().is_relative_to(ROOT), 'Wrong packaged module: ' + stem
                    for editor in owner.findChildren(QtWidgets.QPlainTextEdit):
                        if not editor.isReadOnly():
                            editor.setPlainText('Unsaved synthetic message')
                    before = state(owner)
                    owner.setWindowModality(QtCore.Qt.ApplicationModal)
                    await activate(owner)
                    buttons = [button for button in owner.findChildren(QtWidgets.QAbstractButton)
                               if button.property('helpTopic') and button.text() == 'Help']
                    menu_owner = hasattr(owner, '_help_topic_actions')
                    assert len(buttons) == (0 if menu_owner else 1), (stem, len(buttons))
                    assert all(b.text() == 'Help' for b in buttons), stem
                    assert len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.text() == 'Help']) == (0 if menu_owner else 1), stem
                    if menu_owner:
                        buttons = [owner._help_topic_actions['tour.main']]
                    assert not any(b.text() == '?' for b in owner.findChildren(QtWidgets.QAbstractButton)), stem
                    for button in buttons:
                        target_topic = button.property('helpTopic')
                        if isinstance(button, QtWidgets.QAction): button.trigger()
                        else: QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
                        await events()
                        window = owner._commstat_help_window
                        assert window.current_topic == target_topic, (stem, target_topic)
                        await activate(window)
                        assert not window.isModal()
                        assert app.activeModalWidget() is owner
                        window.search.setFocus()
                        QtTest.QTest.keyClicks(window.search, 'setup')
                        assert window.search.text() == 'setup'
                        await activate(owner)
                        focus_target = owner.feed_text if isinstance(button, QtWidgets.QAction) else button
                        focus_target.setFocus()
                        assert focus_target.hasFocus(), stem
                        assert window.isVisible(), stem
                        assert state(owner) == before, stem
                        window.close()
                        await events()
                        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                        await activate(owner)
                        focus_target = owner.feed_text if isinstance(button, QtWidgets.QAction) else button
                        focus_target.setFocus()
                        QtTest.QTest.keyClick(focus_target, QtCore.Qt.Key_F1)
                        await events()
                        window = owner._commstat_help_window
                        assert window.current_topic == target_topic, (stem, 'F1', target_topic)
                        assert state(owner) == before, stem
                        assert owner.grab().save(str(output / (stem + '-form.png')))
                        assert window.grab().save(str(output / (stem + '-help.png')))
                        window.close()
                        await events()
                        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                    assert state(owner) == before, stem
                    report['forms'].append({'window': stem, 'topic': topic,
                                            'native_exposed_and_active': True, 'application_modal': True,
                                            'help_and_form_focus': True, 'unsaved_state': 'preserved',
                                            'contextual_f1': True, 'full_app_factory': factory.__name__,
                                            'entry_points': len(buttons)})
                    owner.hide()
                    print('CHECK', stem, 'full-app pass', flush=True)
        host.deleteLater()
        assert not list(Path(folder).iterdir()), 'Unexpected application files in isolated cwd'
    assert Path.cwd() == original_cwd
    from modal_help_validation import run_modal_exec
    report['modal_exec'] = run_modal_exec(output / 'modal-exec', expected, ROOT)
    report['result'] = 'PASS'
    (output / 'native-validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    faulthandler.cancel_dump_traceback_later()


def main():
    global ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--application-root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expected-platform', choices=['windows', 'xcb', 'cocoa'], required=True)
    args = parser.parse_args()
    previous_root = ROOT
    ROOT = args.application_root.resolve()
    sys.path[:] = [p for p in sys.path if p != str(previous_root)]
    sys.path.insert(0, str(ROOT))
    output = args.output.resolve()
    assert not output.is_relative_to(ROOT), 'Keep evidence outside the application installation'
    from PyQt5 import QtCore, QtWidgets
    output.mkdir(parents=True, exist_ok=True)
    # A failed rerun must never leave an earlier success report looking current.
    for name in ('native-validation.json', 'native-failure.json'):
        (output / name).unlink(missing_ok=True)
    def failure(error):
        (output / 'native-failure.json').write_text(json.dumps({'result': 'FAIL', 'error': repr(error),
                                                              'expected_platform': args.expected_platform}), encoding='utf-8')

    raise SystemExit(run_qt_validation(lambda: run(output, args.expected_platform), failure))


if __name__ == '__main__':
    main()
