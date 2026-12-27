"""Native modal-exec Help probe with timer-separated steps and synthetic data.

No processEvents/sleeps: each step returns to the actual QDialog.exec_ loop.
This is automated native evidence, not human desktop acceptance.
"""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import time
from unittest.mock import patch


def run_modal_exec(output, expected_platform, application_root):
    from PyQt5 import QtCore, QtWidgets, QtTest
    app = QtWidgets.QApplication.instance()
    if app is None:
        raise RuntimeError('Create QApplication before modal validation')
    assert app.platformName() == expected_platform
    assert expected_platform not in ('offscreen', 'minimal')
    root = Path(application_root).resolve()
    output = Path(output).resolve()
    assert not output.is_relative_to(root)
    output.mkdir(parents=True, exist_ok=True)
    report = {'platform': expected_platform, 'method': 'real owner.exec_ with separate QTimer steps',
              'limitations': ['Synthetic dependencies; no station or radio',
                              'Automated native interaction, not human desktop acceptance'], 'forms': []}
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guard:
        os.chdir(folder)
        guard.callback(os.chdir, original)
        def forbidden(*a, **kw):
            raise AssertionError('Unexpected station database, network or settings operation')
        for target, name in ((sqlite3, 'connect'), (socket.socket, 'connect'), (socket, 'create_connection')):
            guard.enter_context(patch.object(target, name, side_effect=forbidden))
        import theme, constants, config_utils, db_utils
        guard.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        guard.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        class Cursor:
            def execute(self, *a): return self
            def cursor(self): return self
            def fetchall(self): return []
            def fetchone(self): return None
        @contextmanager
        def synthetic_db(*a, **kw): yield Cursor()
        guard.enter_context(patch.object(db_utils, 'db_connect', synthetic_db))
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import ui_helpers, js8_connectors, statrep, themes, help_center
        for module in (theme, constants, config_utils, db_utils, ui_helpers, js8_connectors, statrep, themes, help_center):
            assert Path(module.__file__).resolve().is_relative_to(root), module.__name__
        class Manager:
            def get_all_connectors(self, **kw): return []
            def __getattr__(self, name): return forbidden
        class ThemeDB:
            def get_themes(self):
                return [dict(uuid=theme.CLASSIC_UUID, name='Synthetic modal theme', author='Fixture',
                             colors=dict(constants.DEFAULT_COLORS), source='user', is_builtin=False)]
            def __getattr__(self, name): return forbidden
        class Config:
            def get_theme_uuid(self): return theme.CLASSIC_UUID
            def __getattr__(self, name): return forbidden
        host = QtWidgets.QWidget()
        host.setWindowTitle('Synthetic modal-exec host')
        host.show()
        manager = Manager()
        connectors = js8_connectors.JS8ConnectorsDialog(manager, None, parent=host)
        connectors._on_add()
        connectors._iw_rig.setText('Unsaved modal rig')
        connectors._iw_rf_ack.setChecked(False)
        status = statrep.StatRepDialog(None, manager, parent=host)
        status.grid_field.setText('EM83cv')
        status.editor.ota_edit.setPlainText('Unsaved modal radio text')
        palette = themes.ThemesDialog(ThemeDB(), Config(), parent=host)
        palette._colors['module_background'] = '#123456'
        palette._dirty = True
        cases = [(connectors, 'setup.js8-connectors', connectors._iw_rig),
                 (status, 'transmit.status-report', status.grid_field),
                 (palette, 'settings.themes', palette.findChild(QtWidgets.QComboBox))]
        # Constructor queries are over. Even synthetic adapters must now fail.
        for module in (db_utils, ui_helpers, js8_connectors, statrep, themes, help_center):
            if hasattr(module, 'db_connect'):
                guard.enter_context(patch.object(module, 'db_connect', side_effect=forbidden))
        try:
            for owner, topic, field in cases:
                assert field is not None
                failure = []
                live = {'help': None, 'finished': False, 'completed': False}
                timers = []
                def fail(error):
                    if not failure: failure.append(error)
                    live['finished'] = True
                    for timer in timers: timer.stop()
                    QtWidgets.QDialog.done(owner, QtWidgets.QDialog.Rejected)
                def later(callback, delay=100):
                    timer = QtCore.QTimer()
                    timer.setSingleShot(True)
                    timers.append(timer)
                    def invoke():
                        if live['finished']: return
                        try: callback()
                        except BaseException as error: fail(error)
                    timer.timeout.connect(invoke)
                    timer.start(delay)
                def wait(predicate, continuation, description):
                    deadline = time.monotonic() + 5
                    def poll():
                        if predicate(): later(continuation)
                        elif time.monotonic() >= deadline: raise AssertionError(description)
                        else: later(poll, 50)
                    later(poll, 0)
                def modal():
                    assert app.activeModalWidget() is owner, 'Origin lost application modality'
                def request(widget):
                    widget.raise_()
                    widget.activateWindow()
                def preserved():
                    assert not connectors._iw_rf_ack.isChecked()
                    assert status.editor.ota_edit.toPlainText() == 'Unsaved modal radio text'
                    assert palette._colors['module_background'] == '#123456' and palette._dirty
                def start():
                    modal()
                    request(owner)
                    wait(lambda: owner.isActiveWindow() and owner.windowHandle().isExposed(), open_help, 'Origin not active')
                def open_help():
                    modal()
                    buttons = [b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property('helpTopic') and b.text() == 'Help']
                    assert len(buttons) == 1 and buttons[0].text() == 'Help', type(owner).__name__
                    assert len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.text() == 'Help']) == 1
                    assert not any(b.text() == '?' for b in owner.findChildren(QtWidgets.QAbstractButton))
                    button = buttons[0]
                    assert button is not None
                    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
                    live['help'] = owner._commstat_help_window
                    wait(lambda: live['help'].isActiveWindow(), use_help, 'Help not active')
                def use_help():
                    window = live['help']
                    modal()
                    assert window.current_topic == topic and not window.isModal()
                    QtTest.QTest.mouseClick(window.search, QtCore.Qt.LeftButton)
                    QtTest.QTest.keyClicks(window.search, 'RF Ack')
                    assert window.search.text() == 'RF Ack' and window.search.hasFocus()
                    window.navigate('setup.js8-connectors.rf-ack')
                    window._move_history(-1)
                    assert window.current_topic == topic
                    request(owner)
                    wait(lambda: owner.isActiveWindow(), focus_owner, 'Origin cannot activate with Help visible')
                def focus_owner():
                    modal()
                    assert live['help'].isVisible()
                    # A combo click opens a native popup, whose delayed close
                    # can restore focus after the next step. Use keyboard focus
                    # for Themes, which has no editable draft field.
                    if not isinstance(field, QtWidgets.QComboBox):
                        QtTest.QTest.mouseClick(field, QtCore.Qt.LeftButton)
                    field.setFocus(QtCore.Qt.TabFocusReason)
                    wait(field.hasFocus, edit_owner, 'Origin field cannot focus with Help visible')
                def edit_owner():
                    modal()
                    assert live['help'].isVisible()
                    if owner is connectors:
                        field.selectAll()
                        QtTest.QTest.keyClicks(field, 'Edited modal rig')
                        assert field.text() == 'Edited modal rig'
                    elif owner is status:
                        field.selectAll()
                        QtTest.QTest.keyClicks(field, 'EM84ab')
                        assert field.text().upper() == 'EM84AB'
                    else:
                        # Themes has no editable draft text field. Verify native
                        # keyboard focus without altering its unsaved palette.
                        previous_index = field.currentIndex()
                        QtTest.QTest.keyClick(field, QtCore.Qt.Key_Home)
                        assert field.currentIndex() == previous_index
                    preserved()
                    target = connectors._iw_rf_ack if owner is connectors else field
                    later(lambda: focus_f1(target))
                def focus_f1(target):
                    # Finish the previous Tab/native focus event before asking
                    # the registered control to receive the F1 key.
                    request(owner)
                    wait(owner.isActiveWindow, lambda: focus_f1_control(target),
                         type(owner).__name__ + ': origin inactive before F1')
                def focus_f1_control(target):
                    target.setFocus()
                    wait(target.hasFocus, lambda: send_f1(target),
                         type(owner).__name__ + ': F1 target did not receive native focus')
                def send_f1(target):
                    assert target.hasFocus()
                    QtTest.QTest.keyClick(target, QtCore.Qt.Key_F1)
                    expected = 'setup.js8-connectors.rf-ack' if owner is connectors else topic
                    wait(lambda: live['help'].current_topic == expected and live['help'].isActiveWindow(), close_help, 'F1 routing/focus failed')
                def close_help():
                    modal()
                    preserved()
                    stem = type(owner).__name__
                    assert owner.grab().save(str(output / (stem + '-modal-form.png')))
                    assert live['help'].grab().save(str(output / (stem + '-modal-help.png')))
                    QtTest.QTest.keyClick(live['help'], QtCore.Qt.Key_Escape)
                    wait(lambda: getattr(owner, '_commstat_help_window', None) is None, reopen, 'Escape failed to close Help')
                def reopen():
                    modal()
                    live['help'] = help_center.show_context_help(owner, topic)
                    wait(lambda: live['help'].isActiveWindow(), finish, 'Reopened Help not active')
                def finish():
                    modal()
                    preserved()
                    assert live['help'].isVisible()
                    live['help'].close()
                    live['completed'] = True
                    live['finished'] = True
                    QtWidgets.QDialog.done(owner, QtWidgets.QDialog.Rejected)
                owner.setWindowModality(QtCore.Qt.ApplicationModal)
                later(start)
                later(lambda: (_ for _ in ()).throw(TimeoutError('Modal exec watchdog')), 30000)
                owner.exec_()
                live['finished'] = True
                for timer in timers: timer.stop()
                if failure: raise failure[0]
                assert live['completed'], 'Owner exec ended before all checks completed'
                assert len([t for t in timers if t.isActive()]) == 0
                preserved()
                report['forms'].append(dict(window=type(owner).__name__, topic=topic,
                                            modal_exec=True, help_and_owner_native_focus=True,
                                            unsaved_state='preserved', contextual_f1=True,
                                            escape_and_reopen=True))
        except BaseException as error:
            report.update(result='FAIL', error=repr(error))
            (output / 'modal-exec-validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            raise
        finally:
            for owner, _, _ in cases:
                window = getattr(owner, '_commstat_help_window', None)
                if window is not None: window.close()
                owner.hide()
                owner.deleteLater()
            host.hide()
            host.deleteLater()
        assert not list(Path(folder).iterdir()), 'Unexpected fixture files'
    report['result'] = 'PASS'
    (output / 'modal-exec-validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report
