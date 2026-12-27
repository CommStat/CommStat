#!/usr/bin/env python3
"""Compare real legacy Help controls without station startup or operational data.

Run snapshot in a fresh process for each application root/theme. The provider
contains synthetic services only; all constructors and UI helpers come from the
selected application root. Geometry evidence is backend/font/DPI specific.
"""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import inspect
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import types
from unittest.mock import patch


def snapshot(root, output, theme_name, dimensions=None, screenshots=False):
    root = root.resolve(); output = output.resolve()
    if output == root or root in output.parents:
        raise ValueError('Evidence must be outside application root')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    # Never allow the provider checkout to supply a missing production module.
    provider = Path(__file__).resolve().parents[1]
    sys.path[:] = [str(root)] + [p for p in sys.path if p and Path(p).resolve() not in (root, provider)]
    from PyQt5 import QtCore, QtGui, QtWidgets, QtTest
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if theme_name == 'dark':
        palette = app.palette()
        for role, color in [(QtGui.QPalette.Window, '#202830'), (QtGui.QPalette.WindowText, '#ffffff'),
                            (QtGui.QPalette.Base, '#151b20'), (QtGui.QPalette.Text, '#ffffff')]:
            palette.setColor(role, QtGui.QColor(color))
        app.setPalette(palette)
    for font in ('Roboto-Regular.ttf', 'Roboto-Bold.ttf', 'KodeMono-Regular.ttf'):
        path = root/'fonts'/font
        if path.exists(): QtGui.QFontDatabase.addApplicationFont(str(path))
    attempted = []
    def forbidden(*args, **kwargs):
        attempted.append('Forbidden station/network/settings operation')
        raise AssertionError(attempted[-1])
    windows = []
    original = Path.cwd()
    with tempfile.TemporaryDirectory() as temp, ExitStack() as guards:
        os.chdir(temp); guards.callback(os.chdir, original)
        for obj, name in [(sqlite3, 'connect'), (socket.socket, 'connect'), (socket, 'create_connection')]:
            guards.enter_context(patch.object(obj, name, side_effect=forbidden))
        import theme, config_utils, db_utils, constants
        guards.enter_context(patch.object(theme, 'apply_saved', return_value=None))
        guards.enter_context(patch.object(config_utils, 'write_config', side_effect=forbidden))
        class Cursor:
            def execute(self, *a, **kw): return self
            def fetchall(self): return []
            def fetchone(self): return None
            def cursor(self): return self
        @contextmanager
        def empty_db(*a, **kw): yield Cursor()
        guards.enter_context(patch.object(db_utils, 'db_connect', empty_db))
        theme.CLASSIC.update(constants.DEFAULT_COLORS)
        if theme_name == 'dark':
            theme.CLASSIC.update(module_background='#202830', module_foreground='#ffffff',
                                 program_background='#151b20', program_foreground='#ffffff')
        class Map(QtWidgets.QWidget):
            loadFinished = QtCore.pyqtSignal(bool)
            def setHtml(self, *a, **kw): pass
        guards.enter_context(patch.dict(sys.modules, {
            'little_gucci': types.SimpleNamespace(MAP_WHEEL_PX_PER_ZOOM=120, _LINK_COLOR='#0000CC'),
            'folium': types.ModuleType('folium'), 'maidenhead': types.ModuleType('maidenhead'),
            'PyQt5.QtWebEngineWidgets': types.SimpleNamespace(QWebEngineView=Map,
                QWebEngineSettings=types.SimpleNamespace(JavascriptEnabled=1))}))
        import ui_helpers, alert, group_message, group_incident, rfi, js8_direct_message
        import qrz_lookup, statrep, themes, user_settings, watchlists
        import rfi_watch_floor as floor
        import rfi_watcher_reports as reports
        modules = [theme, config_utils, db_utils, constants, ui_helpers, alert, group_message,
                   group_incident, rfi, js8_direct_message, qrz_lookup, statrep, themes,
                   user_settings, watchlists, floor, reports]
        for module in modules:
            assert Path(module.__file__).resolve().is_relative_to(root), 'Wrong application root: '+module.__name__
        for cls, name in [(qrz_lookup._DetailDialogBase, '_start_qrz'),
                          (qrz_lookup.MessageDetailDialog, '_fetch_message_details')]:
            guards.enter_context(patch.object(cls, name, return_value=None))
        for name in ('read_rfi_rows', 'read_presence_rows', 'read_notices', 'load_roster'):
            guards.enter_context(patch.object(floor, name, return_value=[]))
        guards.enter_context(patch.object(floor, 'read_rfi_signature', return_value=(0,0)))
        guards.enter_context(patch.object(floor.RFIWatchFloorWindow, '_qrz_callsigns', return_value=set()))
        for name, value in [('read_reports', []), ('read_report_signature', (0,0)), ('read_qrz_callsigns', set())]:
            guards.enter_context(patch.object(reports, name, return_value=value))
        class Manager:
            def get_all_connectors(self, **kw): return []
            def __getattr__(self, name): return forbidden
        class Data:
            def __getattr__(self, name):
                values={'get_user_settings':('TEST1','EM83','TX'), 'get_notify_enabled':True,
                        'get_default_map':'United States', 'get_all_watchlists_details':[],
                        'get_watchlist_member_counts':{}, 'get_watchlist_active_member_counts':{}}
                return (lambda *a, **kw: values[name]) if name in values else forbidden
            def get_themes(self):
                return [dict(uuid=theme.CLASSIC_UUID,name='Fixture',author='Fixture',colors=dict(constants.DEFAULT_COLORS),source='user',is_builtin=False)]
        class Config:
            def get_theme_uuid(self): return theme.CLASSIC_UUID
            def __getattr__(self, name): return forbidden
        manager=Manager();data=Data()
        constructors=[('alert',lambda:alert.AlertDialog(None,manager)),
            ('group-message',lambda:group_message.GroupMessageDialog(None,manager,internet_available=False)),
            ('incident',lambda:group_incident.GroupIncidentDialog(None,manager)),
            ('rfi',lambda:rfi.RFIDialog()), ('js8-direct',lambda:js8_direct_message.JS8DirectMessageDialog(None,manager)),
            ('status-report',lambda:statrep.StatRepDialog(None,manager)), ('themes',lambda:themes.ThemesDialog(data,Config())),
            ('user-settings',lambda:user_settings.UserSettingsDialog(data)), ('watchlists',lambda:watchlists.WatchlistsDialog(data)),
            ('watch-floor',lambda:floor.RFIWatchFloorWindow()), ('watcher-reports',lambda:reports.WatcherReportsWindow()),
            ('qrz',lambda:qrz_lookup.QRZLookupDialog()),
            ('qrz-compose',lambda:qrz_lookup.QRZLookupDialog(title='Compose a private message',initial_message='Synthetic unsaved message',
                **({'help_topic':'transmit.direct-message'} if 'help_topic' in inspect.signature(qrz_lookup.QRZLookupDialog).parameters else {}))),
            ('message-detail',lambda:qrz_lookup.MessageDetailDialog('fixture','SAMPLE','Synthetic received message',internet_available=False))]
        records={}
        try:
            for case, constructor in constructors:
                win=constructor();windows.append(win)
                for timer in win.findChildren(QtCore.QTimer): timer.stop()
                buttons=[b for b in win.findChildren(QtWidgets.QPushButton) if b.text()=='Help' and b.window() is win]
                assert len(buttons)==1,(case,len(buttons))
                button=buttons[0];win.show();QtTest.QTest.qWait(50)
                natural=[win.width(),win.height()];minimum=[win.minimumSizeHint().width(),win.minimumSizeHint().height()]
                sizes=dimensions[case]['requested_sizes'] if dimensions else [natural, [max(win.minimumWidth(), minimum[0]),max(win.minimumHeight(),minimum[1])]]
                frames=[]
                for frame_index, requested in enumerate(sizes):
                    win.resize(*requested);QtTest.QTest.qWait(50)
                    frames.append(measure(win,button,QtCore,QtGui,QtWidgets))
                    if screenshots:
                        capture_dir=output.with_suffix('');capture_dir.mkdir(exist_ok=True)
                        assert win.grab().save(str(capture_dir/f'{case}-{frame_index}.png'))
                records[case]=dict(requested_sizes=sizes,natural_size=natural,minimum_hint=minimum,frames=frames)
                win.hide()
            for module in modules:
                if hasattr(module,'db_connect'): guards.enter_context(patch.object(module,'db_connect',side_effect=forbidden))
            assert not list(Path(temp).iterdir()), 'Unexpected application files'
        finally:
            for win in windows:
                for timer in win.findChildren(QtCore.QTimer): timer.stop()
                win.hide();win.deleteLater()
            QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete)
        assert not attempted, attempted
    result=dict(platform=app.platformName(),qt=QtCore.qVersion(),theme=theme_name,cases=records,
                source_hashes={m.__name__:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules},guards=attempted)
    output.write_text(json.dumps(result,indent=2)+'\n')


def measure(owner,button,QtCore,QtGui,QtWidgets):
    rect=lambda r:[r.x(),r.y(),r.width(),r.height()]
    size=lambda s:[s.width(),s.height()]
    def layouts(layout):
        for index in range(layout.count()):
            item=layout.itemAt(index)
            entry=dict(kind=type(layout).__name__,index=index,alignment=int(item.alignment()),
                       margins=list(layout.getContentsMargins()),spacing=layout.spacing())
            if isinstance(layout,QtWidgets.QGridLayout): entry['grid']=list(layout.getItemPosition(index))
            if isinstance(layout,QtWidgets.QBoxLayout): entry['stretch']=layout.stretch(index)
            if item.widget() is button:return [entry]
            if item.layout():
                sub=layouts(item.layout())
                if sub is not None:return [entry]+sub
        return None
    parent=button.parentWidget();chain=[];path=None
    while parent is not None:
        chain.append(dict(type=type(parent).__name__,qss=parent.styleSheet(),name=parent.objectName()))
        if path is None and parent.layout():path=layouts(parent.layout())
        if parent is owner:break
        parent=parent.parentWidget()
    policy=button.sizePolicy();font=button.font();palette=button.palette()
    return dict(owner_size=size(owner.size()),button_rect=rect(QtCore.QRect(button.mapTo(owner,QtCore.QPoint()),button.size())),
        layout_path=path,parent_chain=chain,minimum=size(button.minimumSize()),maximum=size(button.maximumSize()),
        hint=size(button.sizeHint()),minimum_hint=size(button.minimumSizeHint()),
        policy=[int(policy.horizontalPolicy()),int(policy.verticalPolicy()),policy.horizontalStretch(),policy.verticalStretch(),policy.retainSizeWhenHidden()],
        qss=button.styleSheet(),font=[font.family(),font.pointSizeF(),font.pixelSize(),font.weight(),font.italic()],
        palette=[palette.color(role).name() for role in (QtGui.QPalette.Button,QtGui.QPalette.ButtonText,QtGui.QPalette.Window,QtGui.QPalette.WindowText)],
        auto_default=button.autoDefault(),default=button.isDefault(),flat=button.isFlat(),checkable=button.isCheckable())


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--application-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--theme',choices=['classic','dark'],default='classic')
    parser.add_argument('--screenshots',action='store_true');parser.add_argument('--baseline',type=Path);parser.add_argument('--expected-platform')
    args=parser.parse_args()
    baseline=json.loads(args.baseline.read_text())['cases'] if args.baseline else None
    snapshot(args.application_root,args.output,args.theme,baseline,args.screenshots)
    if args.expected_platform:
        assert json.loads(args.output.read_text())['platform']==args.expected_platform

if __name__=='__main__':main()
