"""Fixed-size JS8 Connectors layout at native Qt logical scale factors.

Actual constructor, widget factories and inline editor; synthetic services only.
Each scale runs in a fresh offscreen subprocess so QApplication DPI is isolated.
"""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]


def fixture():
    sys.path.insert(0,str(ROOT))
    from PyQt5 import QtCore,QtGui,QtWidgets,QtTest
    app=QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    for name in ('Roboto-Regular.ttf','Roboto-Bold.ttf','RobotoSlab-Bold.ttf','KodeMono-Regular.ttf'):
        assert QtGui.QFontDatabase.addApplicationFont(str(ROOT/'fonts'/name)) >= 0, name
    evidence=Path(os.environ['COMMSTAT_JS8_LAYOUT_EVIDENCE_DIR']).resolve() if os.environ.get('COMMSTAT_JS8_LAYOUT_EVIDENCE_DIR') else None
    if evidence:
        assert not evidence.is_relative_to(ROOT), 'Evidence must be outside the application checkout'
        evidence.mkdir(parents=True,exist_ok=True)
        (evidence/'result.json').unlink(missing_ok=True)
    records=[]
    original=Path.cwd()
    with tempfile.TemporaryDirectory() as folder,ExitStack() as guards:
        os.chdir(folder);guards.callback(os.chdir,original)
        attempts=[]
        def forbidden(*a,**kw):
            attempts.append('Unexpected station, network or settings operation')
            raise AssertionError(attempts[-1])
        for obj,name in ((sqlite3,'connect'),(socket.socket,'connect'),(socket,'create_connection')):
            guards.enter_context(patch.object(obj,name,side_effect=forbidden))
        import theme,config_utils,db_utils,constants
        guards.enter_context(patch.object(theme,'apply_saved',return_value=None))
        guards.enter_context(patch.object(config_utils,'write_config',side_effect=forbidden))
        class Cursor:
            def execute(self,*a,**kw):return self
            def cursor(self):return self
            def fetchall(self):return []
            def fetchone(self):return None
        @contextmanager
        def empty_db(*a,**kw):yield Cursor()
        guards.enter_context(patch.object(db_utils,'db_connect',empty_db))
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        import js8_connectors,ui_helpers
        for module in (js8_connectors,ui_helpers,theme,config_utils,db_utils):
            assert Path(module.__file__).resolve().is_relative_to(ROOT),module.__name__
        for module in (js8_connectors,ui_helpers,db_utils):
            if hasattr(module,'db_connect'):guards.enter_context(patch.object(module,'db_connect',side_effect=forbidden))
        row=dict(id=7,rig_name='Fixture rig',server='127.0.0.1',tcp_port=2442,state='CO',
                 enabled=1,auto_connect=0,rf_ack=0,comment='Synthetic only')
        class Manager:
            def get_all_connectors(self,**kw):return [dict(row)]
            def get_connector_by_id(self,identifier):
                assert identifier==7
                return dict(row)
            def __getattr__(self,name):return forbidden
        palette=app.palette()
        for mode in ('classic','dark'):
            if mode=='dark':
                for role in (QtGui.QPalette.Window,QtGui.QPalette.Base):palette.setColor(role,QtGui.QColor('#202830'))
                for role in (QtGui.QPalette.WindowText,QtGui.QPalette.Text):palette.setColor(role,QtGui.QColor('#ffffff'))
                app.setPalette(palette)
            win=js8_connectors.JS8ConnectorsDialog(Manager(),None)
            try:
                assert win.size()==QtCore.QSize(940,380)
                assert win.minimumSize()==win.maximumSize()==QtCore.QSize(940,380)
                win.show();QtTest.QTest.qWait(30)
                body=win.layout();title=body.itemAt(0).widget();table=body.itemAt(1).widget()
                notes=body.itemAt(2).widget();footer=body.itemAt(3).layout()
                assert title.text()=='JS8 Connectors' and table is win.table
                assert isinstance(notes,QtWidgets.QLabel) and notes.wordWrap()
                assert "? RF Ack" not in notes.text() and "?RF Ack" not in notes.text()
                assert "help:setup.js8-connectors.rf-ack" in notes.text()
                assert body.count()==4 and footer is not None
                assert body.stretch(1)==1 and footer.spacing()==8
                assert title.parentWidget() is win
                title_ref=ui_helpers.make_title_strip('JS8 Connectors')
                assert title.styleSheet()==title_ref.styleSheet()
                title_ref.deleteLater()
                assert not any(b.text()=='?' for b in win.findChildren(QtWidgets.QAbstractButton))
                ref=ui_helpers.make_button('Help',constants.COLOR_BTN_HELP,80)
                assert win.btn_help.styleSheet()==ref.styleSheet()
                assert win.btn_help.minimumSize()==ref.minimumSize()
                ref.deleteLater()
                frame=[0]
                def check_layout(editing):
                    # QMacStyle may lay out every child while root QLayout's
                    # own geometry remains empty. Use the actual owner client
                    # rect minus declared margins as the independent contract.
                    content=win.contentsRect().marginsRemoved(body.contentsMargins())
                    rect=lambda r:[r.x(),r.y(),r.width(),r.height()]
                    diagnostic=dict(mode=mode,editing=editing,platform=app.platformName(),style=app.style().objectName(),
                        visible=win.isVisible(),qt=QtCore.qVersion(),dpr=win.devicePixelRatioF(),root_layout_geometry=rect(body.geometry()),
                        owner=rect(win.rect()),content=rect(content),raw_layout_content=rect(body.contentsRect()),title=rect(title.geometry()),table=rect(table.geometry()),
                        notes=rect(notes.geometry()),footer=rect(footer.geometry()),
                        items=[rect(body.itemAt(i).geometry()) for i in range(body.count())],
                        layout_margins=list(body.getContentsMargins()),notes_required=notes.heightForWidth(notes.width()))
                    frame[0]+=1
                    name=f"{mode}-{frame[0]}-{'editing' if editing else 'list'}"
                    if evidence:
                        shot=win.grab()
                        assert shot.save(str(evidence/(name+'.png')))
                        (evidence/(name+'-diagnostics.json')).write_text(json.dumps(diagnostic,indent=2)+'\n')
                    assert list(body.getContentsMargins())==[15,15,15,15],diagnostic
                    assert win.isVisible() and win.size()==QtCore.QSize(940,380),diagnostic
                    assert title.x()==table.x()==notes.x()==content.x()
                    assert title.width()==table.width()==notes.width()==content.width(),diagnostic
                    assert title.geometry().bottom()<table.y()
                    assert table.geometry().bottom()<notes.y()
                    assert notes.geometry().bottom()<footer.geometry().top()
                    assert notes.height()>=notes.heightForWidth(notes.width()),(notes.height(),notes.heightForWidth(notes.width()))
                    assert footer.geometry().bottom()<=content.bottom()
                    buttons=([win.btn_help,win.btn_save,win.btn_cancel,win.btn_close] if editing else
                             [win.btn_help,win.btn_add,win.btn_edit,win.btn_delete,win.btn_reconnect,win.btn_close])
                    assert len({b.y() for b in buttons})==1
                    assert len({b.height() for b in buttons})==1
                    for button in buttons:
                        assert button.isVisible() and content.contains(button.geometry())
                        assert button.width()>=QtGui.QFontMetrics(button.font()).horizontalAdvance(button.text())
                    assert all(a.geometry().right()<b.x() for a,b in zip(buttons,buttons[1:]))
                    assert win.btn_help.x()==content.left() and win.btn_close.geometry().right()==content.right()
                    assert win.btn_save.isVisible()==editing and win.btn_cancel.isVisible()==editing
                    assert win.btn_add.isVisible()!=editing and win.btn_close.isEnabled()!=editing
                    if evidence:
                        records.append(dict(name=name,size=[win.width(),win.height()],scale=os.environ.get('QT_SCALE_FACTOR','1'),
                            dpr=win.devicePixelRatioF(),screenshot_pixels=[shot.width(),shot.height()],
                            notes_height=notes.height(),notes_required_height=notes.heightForWidth(notes.width()),
                            footer=[[b.text(),b.x(),b.y(),b.width(),b.height()] for b in buttons]))
                check_layout(False)
                win._on_add();QtTest.QTest.qWait(20);check_layout(True)
                win._iw_rig.setText('Unsent fixture rig')
                assert win._iw_rf_ack.property('helpTopic')=='setup.js8-connectors.rf-ack'
                win.btn_cancel.click();QtTest.QTest.qWait(20);check_layout(False)
                assert win.table.rowCount()==1 and win.table.item(0,0).text()==row['rig_name']
                win.table.selectRow(0);win._on_edit();QtTest.QTest.qWait(20);check_layout(True)
                assert win._iw_rig.text()==row['rig_name'] and not win._iw_rf_ack.isChecked()
                win._iw_comment.setText('Unsent edit')
                win.btn_cancel.click();QtTest.QTest.qWait(20);check_layout(False)
                assert win.table.item(0,7).text()==row['comment']
            finally:
                win.hide();win.deleteLater()
                QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete)
        assert not attempts and not list(Path(folder).iterdir())
    if evidence:(evidence/'result.json').write_text(json.dumps({'records':records,'passed':True},indent=2)+'\n')
    print('JS8 fixed940x380: classic/dark, list/add/edit/cancel passed')


class JS8ConnectorsLayoutTests(unittest.TestCase):
    def test_actual_fixed_dialog_layout_at_three_scale_factors(self):
        for scale in ('1','1.5','2'):
            with self.subTest(scale=scale):
                result=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--fixture'],cwd=ROOT,
                    env=dict(os.environ,QT_QPA_PLATFORM='offscreen',QT_SCALE_FACTOR=scale,QT_ENABLE_HIGHDPI_SCALING='1'),
                    capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn('list/add/edit/cancel passed',result.stdout)

if __name__=='__main__':
    if '--fixture' in sys.argv:fixture()
    else:unittest.main()
