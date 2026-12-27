#!/usr/bin/env python3
"""Guarded actual-module footer geometry snapshots, with pinned pre-move sizes."""
import argparse
import ast
import types
from unittest.mock import patch
from contextlib import ExitStack,contextmanager
import io
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[1]
BASELINE='35e46c749bf383285196ab8cf4546a36e5240810'
# Windows deliberately resized since the baseline: [width, height] added.
INTENDED_GROWTH={'StatRepDetailDialog:receive.status-report':[0,-28],   # title strip and Pin row removed
                 'AboutDialog:support.about':[0,-110],   # User Manual section removed
                 'NewsKeywordsDialog:settings.news-keywords':[100,0],   # Enabled/Disabled button added
                 'VideoManagerDialog:tools.video-manager':[-220,0]}   # default width reduced to 800


def minimum_frame_size(baseline_actual, current_minimum):
    """Honor proven native geometry and QWidget's enforced minimum, not its hint.

    A size hint is advisory: requesting a larger recommendation can exceed a
    hosted desktop even when the explicitly constrained window fits correctly.
    """
    return [max(old, enforced) for old, enforced in zip(baseline_actual, current_minimum)]


def verify_minimum_policy():
    # Actual Windows evidence: screen-clamped StatRep hint and native HFW dialog.
    assert minimum_frame_size([996,748],[996,696]) == [996,748]
    assert minimum_frame_size([314,330],[316,258]) == [316,330]
    # Automatic layout minimums remain binding, including newly added controls.
    assert minimum_frame_size([250,241],[320,241]) == [320,241]
    assert minimum_frame_size([312,282],[316,282]) == [316,282]


def snapshot(args):
    root=args.application_root.resolve();out=args.output.resolve()
    if out==root or root in out.parents or out==ROOT or ROOT in out.parents:raise ValueError('Evidence must be outside selected source')
    out.mkdir(parents=True,exist_ok=True);(out/'result.json').unlink(missing_ok=True)
    sys.path[:]=[str(root)]+[p for p in sys.path if p and Path(p).resolve() not in (root,ROOT)]
    from PyQt5 import QtCore,QtGui,QtWidgets,QtTest
    app=QtWidgets.QApplication([]);app.setQuitOnLastWindowClosed(False)
    native_messages=[]
    def qt_message(kind,context,message):
        native_messages.append(dict(kind=int(kind),message=message))
        print(message,file=sys.stderr)
    old_handler=QtCore.qInstallMessageHandler(qt_message)
    assert app.platformName()==args.expected_platform
    for p in (root/'fonts').glob('*.ttf'):QtGui.QFontDatabase.addApplicationFont(str(p))
    from test_help_settings_integration import settings_forms
    from test_help_transmit_integration import transmit_forms
    from test_help_workspace_integration import workspace_forms
    references=json.loads(args.reference.read_text())['cases'] if args.reference else {}
    cases={};diagnostics=[];failures=[]
    with ExitStack() as guards:
        settings=guards.enter_context(settings_forms(application_root=root))
        # Each factory freezes its own query aliases before yielding. Reopen
        # only the shared synthetic constructor cursor for the next factory;
        # sqlite/network/write guards remain installed throughout.
        import db_utils,ui_helpers
        class EmptyCursor:
            def execute(self,*a,**kw):return self
            def fetchall(self):return []
            def fetchone(self):return None
            def cursor(self):return self
        @contextmanager
        def constructor_db(*a,**kw):yield EmptyCursor()
        guards.enter_context(patch.object(ui_helpers,'db_connect',constructor_db))
        transmit=guards.enter_context(transmit_forms())
        guards.enter_context(patch.object(ui_helpers,'db_connect',constructor_db))
        workspace=guards.enter_context(workspace_forms())
        import js8_connectors,help_center
        class Manager:
            def get_all_connectors(self,**kw):return []
            def __getattr__(self,name):raise AssertionError('Unexpected JS8 service: '+name)
        js8=js8_connectors.JS8ConnectorsDialog(Manager(),None)
        guards.callback(js8.deleteLater)
        selected=[(w,t) for w,t in settings if type(w).__name__ not in ('UserSettingsDialog','WatchlistsDialog')]
        selected += [(w,t) for w,t in transmit if type(w).__name__ in ('JS8MailDialog','JS8SMSDialog','VideoDialog','StatRepDetailDialog')]
        selected += [(w,t) for w,t in workspace if type(w).__name__ not in ('RFIWatchFloorWindow','WatcherReportsWindow','QMainWindow')]
        selected.append((js8,'setup.js8-connectors'))
        import qrz_settings
        qrz_list=qrz_settings.QRZSettingsDialog(types.SimpleNamespace(get_qrz_settings=lambda:('synthetic','fixture',False)))
        guards.callback(qrz_list.deleteLater)
        selected.append((qrz_list,'settings.qrz.list'))
        import rfi_watch_floor as floor
        legacy=floor.WatchFloorHelpDialog(workspace[0][0].colors)
        guards.callback(legacy.deleteLater)
        selected.append((legacy,'legacy.watchfloor-help'))
        viewer_owner=QtWidgets.QDialog();guards.callback(viewer_owner.deleteLater)
        help_center.register_detailed_help(viewer_owner,'setup.js8-connectors',lambda:None)
        viewer=help_center.HelpWindow(viewer_owner);viewer.navigate('setup.js8-connectors')
        guards.callback(viewer.deleteLater);selected.append((viewer,'viewer.details'))
        def capture_case(owner,topic):
            module=sys.modules[type(owner).__module__]
            if not type(owner).__module__.startswith('PyQt5'):
                assert Path(module.__file__).resolve().is_relative_to(root),type(owner).__name__
            key=type(owner).__name__+':'+topic
            if type(owner).__name__ in ('QDialog','_ThemedDialog'):key+=':'+owner.windowTitle()
            owner.show();QtTest.QTest.qWait(30)
            container=owner.centralWidget() if isinstance(owner,QtWidgets.QMainWindow) else owner
            body=container.layout()
            natural=[owner.width(),owner.height()]
            minimum=[max(owner.minimumWidth(),owner.minimumSizeHint().width()),max(owner.minimumHeight(),owner.minimumSizeHint().height())]
            growth=INTENDED_GROWTH.get(key,[0,0])
            requested=[[a+b for a,b in zip(frame['size'],growth)] for frame in references[key]['frames']] if references else [natural,minimum]
            declarations=[]
            if not type(owner).__module__.startswith('PyQt5'):
                tree=ast.parse(Path(module.__file__).read_text(encoding='utf-8'))
                cls=next((n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==type(owner).__name__),None)
                if cls:
                    declarations=[ast.unparse(n) for n in ast.walk(cls) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='self' and n.func.attr in ('resize','setFixedSize','setMinimumSize','setMaximumSize')]
            record=dict(declarations=declarations,natural=natural,minimum_hint=minimum,minimum=[owner.minimumWidth(),owner.minimumHeight()],maximum=[owner.maximumWidth(),owner.maximumHeight()],requested=requested,frames=[])
            for index,size in enumerate(requested):
                baseline_requested=list(size)
                enforced_minimum=[owner.minimumWidth(),owner.minimumHeight()]
                if args.reference and index==1:
                    size=minimum_frame_size(baseline_requested,enforced_minimum)
                frame_before=owner.frameGeometry()
                frame_overhead=[max(0,frame_before.width()-owner.width()),max(0,frame_before.height()-owner.height())]
                screen=owner.screen() or app.primaryScreen()
                available=screen.availableGeometry()
                message_start=len(native_messages)
                owner.resize(*size);QtTest.QTest.qWait(30)
                buttons=[b for b in owner.findChildren(QtWidgets.QPushButton) if b.text()=='Help' and b.window() is owner]
                assert len(buttons)==(0 if topic=='legacy.watchfloor-help' or topic=='viewer.details' else 1),(key,len(buttons))
                button=(owner.detailed_help_button if topic=='viewer.details' else (buttons[0] if buttons else next(b for b in owner.findChildren(QtWidgets.QPushButton) if b.text()=='Close')))
                rect=lambda r:[r.x(),r.y(),r.width(),r.height()]
                frame=dict(case=key,baseline_requested=baseline_requested,baseline_actual=baseline_requested if args.reference else None,
                    enforced_minimum=enforced_minimum,minimum_hint_recommendation=minimum,
                    minimum_hint_delta=[minimum[i]-references[key]['minimum_hint'][i] for i in range(2)] if args.reference else None,
                    screen_name=screen.name(),available_screen=rect(available),screen_geometry=rect(screen.geometry()),
                    frame_before=rect(frame_before),frame_after=rect(owner.frameGeometry()),frame_overhead=frame_overhead,
                    estimated_available_client=[max(0,available.width()-frame_overhead[0]),max(0,available.height()-frame_overhead[1])],
                    native_resize_messages=native_messages[message_start:],
                    baseline_original_request=references[key]['frames'][index]['requested'] if args.reference else None,
                    actual_minus_requested=[owner.width()-size[0],owner.height()-size[1]],
                    hint_exceeds_estimated_client=[minimum[0]>available.width()-frame_overhead[0],minimum[1]>available.height()-frame_overhead[1]],minimum_growth=[size[0]-baseline_requested[0],size[1]-baseline_requested[1]],size=[owner.width(),owner.height()],requested=size,platform=app.platformName(),dpr=owner.devicePixelRatioF(),
                    button=rect(button.geometry()),button_min=[button.minimumWidth(),button.minimumHeight()],
                    button_qss=button.styleSheet(),button_font=button.font().toString(),
                    root_layout=rect(body.geometry()),margins=list(body.getContentsMargins()),notes=[])
                def find(layout):
                    for n in range(layout.count()):
                        item=layout.itemAt(n)
                        if item.widget() is button:return layout,n
                        if item.layout():
                            found=find(item.layout())
                            if found:return found
                    return None
                for label in owner.findChildren(QtWidgets.QLabel):
                    if label.isVisible() and label.wordWrap() and label.window() is owner:
                        frame['notes'].append(dict(rect=rect(label.geometry()),required_height=label.heightForWidth(label.width()),text=label.text()))
                first=body.itemAt(0).widget()
                if first is not None:
                    frame['header']=dict(type=type(first).__name__,minimum_width=first.minimumWidth(),minimum_hint=[first.minimumSizeHint().width(),first.minimumSizeHint().height()],hint=[first.sizeHint().width(),first.sizeHint().height()])
                    if first.layout():
                        frame['header']['spacing']=first.layout().spacing()
                        frame['header']['children']=[dict(type=type(first.layout().itemAt(i).widget()).__name__,hint=[first.layout().itemAt(i).widget().sizeHint().width(),first.layout().itemAt(i).widget().sizeHint().height()],minimum_hint=[first.layout().itemAt(i).widget().minimumSizeHint().width(),first.layout().itemAt(i).widget().minimumSizeHint().height()],minimum_width=first.layout().itemAt(i).widget().minimumWidth()) for i in range(first.layout().count()) if first.layout().itemAt(i).widget()]
                footer=find(body);frame['footer_index']=footer[1] if footer else None
                if footer:
                    row=footer[0];frame['footer']=rect(row.geometry())
                    frame['row_buttons']=[dict(text=row.itemAt(i).widget().text(),rect=rect(row.itemAt(i).widget().geometry())) for i in range(row.count()) if isinstance(row.itemAt(i).widget(),QtWidgets.QAbstractButton)]
                frame['inherited_clipping']=[]
                if args.reference and index==1:
                    old_notes=references[key]['frames'][index]['notes']
                    for note in frame['notes']:
                        deficit=note['required_height']-note['rect'][3]
                        for original in old_notes:
                            old_deficit=original['required_height']-original['rect'][3]
                            if deficit>0 and note['text']==original['text'] and old_deficit>0 and deficit<=old_deficit:
                                frame['inherited_clipping'].append(dict(text=note['text'],baseline_deficit=old_deficit,candidate_deficit=deficit))
                path=out/(key.replace(':','-')+f'-{index}.png');assert owner.grab().save(str(path))
                diagnostic=out/(path.stem+'.json');diagnostic.write_text(json.dumps(frame,indent=2)+'\n');diagnostics.append(frame)
                if args.reference:
                    try:
                        assert frame['size']==size,frame
                        assert natural==[a+b for a,b in zip(references[key]['natural'],growth)],(key,'Default actual size changed',references[key]['natural'],natural)
                        # A fixed-size window's maximum moves with its size; 16777215 is Qt's "no maximum".
                        maximum=[a if a==16777215 else a+b for a,b in zip(references[key]['maximum'],growth)]
                        assert record['declarations']==references[key]['declarations'] and record['maximum']==maximum,frame
                        assert footer and isinstance(footer[0],QtWidgets.QHBoxLayout),frame
                        row,n=footer;widgets=[row.itemAt(i).widget() for i in range(row.count()) if row.itemAt(i).widget()]
                        if topic!='legacy.watchfloor-help':assert widgets[0] is button,frame
                        content=container.contentsRect().marginsRemoved(body.contentsMargins())
                        point=button.mapTo(container,QtCore.QPoint());visual=QtCore.QRect(point,button.size())
                        assert content.contains(visual),frame
                        for widget in widgets:
                            if not widget.isVisible():continue
                            bounds=QtCore.QRect(widget.mapTo(container,QtCore.QPoint()),widget.size())
                            assert content.contains(bounds),(frame,widget.metaObject().className(),rect(bounds),rect(content))
                        visible=[w for w in widgets if w.isVisible()]
                        assert all(a.mapTo(container,QtCore.QPoint()).x()+a.width() <= b.mapTo(container,QtCore.QPoint()).x() for a,b in zip(visible,visible[1:])),frame
                        close=[w for w in widgets if isinstance(w,QtWidgets.QPushButton) and w.text() in ('Close','Cancel','OK') and w.isVisible()]
                        assert close and all(button.y()==w.y() for w in close),frame
                        if topic!='legacy.watchfloor-help':assert button.x()==row.geometry().left(),frame
                        # The footer must be the final vertical content, not a title row.
                        assert row.geometry().top()>owner.height()/2,frame
                        for item_index in range(body.count()):
                            widget=body.itemAt(item_index).widget()
                            if widget is not None and widget.isVisible():
                                assert widget.geometry().bottom() < row.geometry().top(),(frame,type(widget).__name__,rect(widget.geometry()))
                        for label in owner.findChildren(QtWidgets.QLabel):
                            if label.isVisible() and label.wordWrap() and label.window() is owner:
                                inherited=any(n['text']==label.text() for n in frame['inherited_clipping'])
                                assert label.height()>=label.heightForWidth(label.width()) or inherited,(key,label.text(),label.height(),label.heightForWidth(label.width()))
                    except AssertionError as error:
                        failures.append(dict(case=key,frame=index,error=str(error)))
                record['frames'].append(frame)
            cases[key]=record;owner.hide()
        for owner,topic in selected:capture_case(owner,topic)
        qrz_list._on_test_done(False,'Synthetic QRZ login failed: review the username and password.\nThis is a local result; no network request was made.')
        capture_case(qrz_list,'settings.qrz.status')
        # Dynamic dialogs use exact application builder methods. Only modal
        # execution and the external image-fetch service are replaced.
        import ui_helpers,constants
        tree=ast.parse((root/'little_gucci.py').read_text(encoding='utf-8'))
        main=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MainWindow')
        methods=[n for n in main.body if isinstance(n,ast.FunctionDef) and n.name in ('_on_last20_clicked','_show_image_dialog')]
        scope={name:getattr(ui_helpers,name) for name in dir(ui_helpers)}
        scope.update({name:getattr(constants,name) for name in dir(constants) if name.isupper()})
        class InertFetch:
            def __init__(self,*a,**kw):pass
            def start(self):pass
        scope.update(QtWidgets=QtWidgets,QtGui=QtGui,Qt=QtCore.Qt,QTimer=QtCore.QTimer,
                     threading=types.SimpleNamespace(Thread=InertFetch),netguard=types.SimpleNamespace(guard=lambda *a:True))
        scope.update({name:getattr(help_center,name) for name in ('with_context_help','bind_context_help','make_context_help_button')})
        exec(compile(ast.Module(body=methods,type_ignores=[]),'selected-main-dialogs','exec'),scope)
        shell=QtWidgets.QMainWindow();guards.callback(shell.deleteLater)
        shell.config=types.SimpleNamespace(get_color=lambda name:constants.DEFAULT_COLORS.get(name,'#333333'))
        shell.headlines=['Synthetic headline'];shell.feed_combo=QtWidgets.QComboBox(shell);shell.feed_combo.addItem('Synthetic feed')
        shell.rss_fetcher=types.SimpleNamespace(links={});shell._help_theme_colors=lambda:{}
        shell._open_external_link=lambda *a:(_ for _ in ()).throw(AssertionError('Unexpected browser action'))
        active_topic=['settings.news-keywords']
        def modal_capture(dialog):
            capture_case(dialog,active_topic[0]);dialog.reject();return QtWidgets.QDialog.Rejected
        with patch.object(QtWidgets.QDialog,'exec_',modal_capture):
            scope['_on_last20_clicked'](shell)
            active_topic[0]='tools.hamqsl'
            scope['_show_image_dialog'](shell,'HamQSL','https://invalid.example/image','Synthetic attribution','Loading fixture','Fixture error')
            active_topic[0]='rfi.watcher-reports'
            workspace[0][0]._compose_report('Synthetic watcher report')
            active_topic[0]='rfi.watch-floor'
            workspace[0][0]._open_reports()
        watch=workspace[0][0]
        watch._my_callsign='TEST1'
        with patch.object(floor,'hours_since',return_value=floor.CHECKIN_WARN_HOURS):
            from datetime import datetime,timezone
            watch._check_my_expiry({'TEST1':'Synthetic check-in'},{},datetime.now(timezone.utc))
        capture_case(watch._expiry_dlg,'rfi.watch-floor')
        watch._close_expiry_warning()
        assert len(cases)==33,sorted(cases)
        QtCore.QCoreApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete)
    QtCore.qInstallMessageHandler(old_handler)
    (out/'result.json').write_text(json.dumps(dict(cases=cases,passed=not failures,failures=failures,application_root=str(root),source_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.glob('*.py')}),indent=2)+'\n')
    assert not failures,json.dumps(failures,indent=2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--application-root',type=Path,default=ROOT);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--expected-platform',default='offscreen');parser.add_argument('--reference',type=Path)
    parser.add_argument('--snapshot',action='store_true');parser.add_argument('--scale',default='1')
    args=parser.parse_args()
    verify_minimum_policy()
    if args.snapshot:
        snapshot(args);return
    root=args.application_root.resolve();out=args.output.resolve()
    if out==root or root in out.parents or out==ROOT or ROOT in out.parents:raise ValueError('Output must be outside checkout')
    out.mkdir(parents=True,exist_ok=True);(out/'result.json').unlink(missing_ok=True)
    baseline_commit=subprocess.run(['git','rev-parse',BASELINE],cwd=root,check=True,capture_output=True,text=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix='commstat-footer-baseline-') as folder:
        baseline=Path(folder)/'source';baseline.mkdir()
        data=subprocess.run(['git','archive','--format=tar',baseline_commit],cwd=root,check=True,capture_output=True,timeout=30).stdout
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:archive.extractall(baseline,filter='data')
        for label,source,extra in [('baseline',baseline,[]),('candidate',root,['--reference',str(out/'baseline/result.json')])]:
            command=[sys.executable,str(Path(__file__).resolve()),'--snapshot','--application-root',str(source),'--output',str(out/label),'--expected-platform',args.expected_platform]+extra
            result=subprocess.run(command,cwd=out,env=dict(os.environ,QT_QPA_PLATFORM=args.expected_platform,QT_SCALE_FACTOR=args.scale),capture_output=True,text=True,timeout=90)
            (out/(label+'.log')).write_text(result.stdout+'\n'+result.stderr)
            if result.returncode:raise RuntimeError(label+' footer snapshot failed: '+result.stdout+result.stderr)
    (out/'result.json').write_text(json.dumps(dict(passed=True,baseline_commit=baseline_commit,scale=args.scale,platform=args.expected_platform,cases=33),indent=2)+'\n')

if __name__=='__main__':main()
