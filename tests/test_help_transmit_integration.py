"""Real transmit-window Help adapters with synthetic dependencies, never a station."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from contextlib import contextmanager


class TransmitHelpIntegrationTests(unittest.TestCase):
    def test_transmit_forms_keep_unsaved_values_and_legacy_help(self):
        result = subprocess.run([sys.executable, str(Path(__file__).resolve()), '--fixture'],
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Transmit contextual Help: 12 real windows passed', result.stdout)


def create_transmit_cases(manager, guards, QtCore, QtWidgets):
    """Real forms; caller supplies synthetic dependency guards and manager.

    Map/browser services and lookup workers are explicitly outside this fixture.
    """
    import alert, group_message, group_incident, rfi, js8_direct_message, js8mail, js8sms, video
    from unittest.mock import patch
    cases=[(alert.AlertDialog(None,manager),'transmit.alert'),
           (group_message.GroupMessageDialog(None,manager,internet_available=False),'transmit.group-message'),
           (group_incident.GroupIncidentDialog(None,manager),'transmit.incident'),
           (rfi.RFIDialog(),'transmit.rfi'),
           (js8_direct_message.JS8DirectMessageDialog(None,manager),'transmit.js8-direct'),
           (js8mail.JS8MailDialog(None,manager),'transmit.js8-email'),
           (js8sms.JS8SMSDialog(None,manager),'transmit.js8-sms'),
           (video.VideoDialog(),'transmit.video')]
    # QRZ dialogs retain real fields/layout/controllers. Only their map and
    # lookup workers are replaced: those services are outside Help scope.
    import types
    class LocalMap(QtWidgets.QWidget):
        loadFinished = QtCore.pyqtSignal(bool)
        def setHtml(self,*a,**kw): pass
    guards.enter_context(patch.dict(sys.modules, {
        'little_gucci': types.SimpleNamespace(MAP_WHEEL_PX_PER_ZOOM=120, _LINK_COLOR='#0000CC'),
        'folium': types.ModuleType('folium'),
        'maidenhead': types.ModuleType('maidenhead'),
        'PyQt5.QtWebEngineWidgets': types.SimpleNamespace(QWebEngineView=LocalMap, QWebEngineSettings=types.SimpleNamespace(JavascriptEnabled=1))}))
    import qrz_lookup
    guards.enter_context(patch.object(qrz_lookup,'QWebEngineView',LocalMap))
    for cls,name in [(qrz_lookup._DetailDialogBase,'_start_qrz'),
                     (qrz_lookup.StatRepDetailDialog,'_load_statrep'),
                     (qrz_lookup.MessageDetailDialog,'_fetch_message_details')]:
        guards.enter_context(patch.object(cls,name,return_value=None))
    cases.extend([(qrz_lookup.QRZLookupDialog(),'contacts.qrz'),
                  (qrz_lookup.QRZLookupDialog(title='Compose a private message',help_topic='transmit.direct-message',initial_message='Unsaved synthetic direct message'),'transmit.direct-message'),
                  (qrz_lookup.StatRepDetailDialog('fixture','SAMPLE',internet_available=False),'receive.status-report'),
                  (qrz_lookup.MessageDetailDialog('fixture','SAMPLE','Synthetic received message',internet_available=False),'receive.messages')])
    return cases


@contextmanager
def transmit_forms():
    """Yield real forms with constructor-only synthetic dependencies, no app startup."""
    from contextlib import contextmanager, ExitStack
    import socket
    import sqlite3
    import tempfile
    from unittest.mock import patch
    from PyQt5 import QtCore, QtWidgets, QtTest
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as folder, ExitStack() as guards:
        os.chdir(folder)
        guards.callback(os.chdir, original)
        def forbidden(*a, **kw):
            raise AssertionError('Unexpected station/network/settings operation')
        guards.enter_context(patch.object(sqlite3, 'connect', side_effect=forbidden))
        guards.enter_context(patch.object(socket.socket, 'connect', side_effect=forbidden))
        guards.enter_context(patch.object(socket, 'create_connection', side_effect=forbidden))
        import theme
        guards.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        import config_utils
        guards.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        import db_utils
        class Cursor:
            def execute(self,*a,**kw): return self
            def fetchall(self): return []
            def fetchone(self): return None
            def cursor(self): return self
        @contextmanager
        def empty_db(*a,**kw): yield Cursor()
        guards.enter_context(patch.object(db_utils, 'db_connect', empty_db))
        import constants
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import ui_helpers
        class Manager:
            def get_all_connectors(self,**kw): return []
            def __getattr__(self,name): return forbidden
        manager=Manager()
        cases=create_transmit_cases(manager, guards, QtCore, QtWidgets)
        # Constructor-only synthetic reads end here. Any Help-triggered query
        # through a module-local alias or the shared DB adapter now fails.
        for name in {'db_utils','ui_helpers'} | {type(owner).__module__ for owner,_ in cases}:
            module=sys.modules.get(name)
            if module is not None and hasattr(module,'db_connect'):
                guards.enter_context(patch.object(module,'db_connect',side_effect=forbidden))
        try:
            yield cases
        finally:
            for owner,_ in cases:
                owner.hide();owner.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete)
            app.processEvents()
        assert not list(Path(folder).iterdir()), 'Unexpected fixture application files'
    assert Path.cwd()==original


def state(owner):
    from PyQt5 import QtWidgets
    return ([x.text() for x in owner.findChildren(QtWidgets.QLineEdit) if x.window() is owner],
            [x.toPlainText() for x in owner.findChildren(QtWidgets.QPlainTextEdit) if x.window() is owner] +
            [x.toPlainText() for x in owner.findChildren(QtWidgets.QTextEdit) if x.window() is owner],
            [x.currentText() for x in owner.findChildren(QtWidgets.QComboBox) if x.window() is owner])


def fixture():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from PyQt5 import QtWidgets,QtCore
    app=QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    with transmit_forms() as cases:
        for owner,topic in cases:
            for editor in owner.findChildren(QtWidgets.QPlainTextEdit):
                editor.setPlainText('Unsaved synthetic message')
            before=state(owner)
            owner.show();app.processEvents()
            buttons=[b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property('helpTopic') and b.text() == 'Help']
            assert len(buttons)==1,(type(owner).__name__,len(buttons))
            assert buttons[0].text()=='Help'
            assert not any(b.text()=='?' for b in owner.findChildren(QtWidgets.QAbstractButton))
            assert len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.text() == 'Help']) == 1
            buttons[0].click();app.processEvents()
            window=owner._commstat_help_window
            assert window.current_topic==topic,(topic,window.current_topic)
            window.navigate('setup.user');window._move_history(-1)
            assert window.current_topic==topic
            assert state(owner)==before,type(owner).__name__
            if topic in {'transmit.alert','transmit.group-message','transmit.incident','transmit.rfi','transmit.js8-direct'}:
                assert any(b.text()=='Help' for b in owner.findChildren(QtWidgets.QPushButton))
            window.close();app.processEvents()
            QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete)
            assert state(owner)==before
    print('Transmit contextual Help: 12 real windows passed')


if __name__=='__main__':
    if '--fixture' in sys.argv: fixture()
    else: unittest.main()
