"""Open CommStat's main window, then open each menu dialog in turn, save a picture, close it.

Run from the CommStat folder (with CommStat closed):
    QT_QPA_PLATFORMTHEME= python3 docs/theming/snap_dialogs.py <out_dir> [--dry]
--dry only lists which menu items would be opened. Skips toggles, Exit, websites,
delete/reset/backup/update items and the export items. Uses the real config and
database. If JS8Call is not running, CommStat disables the JS8 connectors after
12 failed reconnects and saves that; this script puts the saved on/off states back
when it finishes. Live data (clock, news, messages) changes between runs, so only
the dialogs, not the main window, are expected to match picture-for-picture.
"""
import os, re, sys
sys.path.insert(0, os.getcwd())
from PyQt5 import QtWidgets
from PyQt5.QtCore import QTimer

OUT = sys.argv[1]
DRY = "--dry" in sys.argv
os.makedirs(OUT, exist_ok=True)

SKIP = re.compile(r"exit|quit|http|www|website|delete|clear|purge|reset|backup|restore|"
                  r"update|download|install|import|export|remove|wipe|send|transmit now|refresh|"
                  r"restart|log ?out|test", re.I)

import sqlite3
import little_gucci as lg

DB = os.path.join(os.getcwd(), "traffic.db3")
with sqlite3.connect(DB) as _c:
    SAVED_CONNECTORS = _c.execute("SELECT id, enabled FROM js8_connectors").fetchall()


def restore_connectors():
    with sqlite3.connect(DB) as c:
        c.executemany("UPDATE js8_connectors SET enabled = ? WHERE id = ?",
                      [(en, i) for i, en in SAVED_CONNECTORS])
    print("JS8 connector on/off states restored:", SAVED_CONNECTORS)

state = {"queue": [], "main": None, "n": 0}


def safe(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:50]


def walk(menu, path):
    for a in menu.actions():
        if a.isSeparator():
            continue
        text = a.text().replace("&", "").strip()
        if a.menu():
            yield from walk(a.menu(), path + [text])
            continue
        yield a, path + [text]


def start():
    app = QtWidgets.QApplication.instance()
    mains = [w for w in app.topLevelWidgets() if isinstance(w, QtWidgets.QMainWindow) and w.isVisible()]
    main = state["main"] = mains[0]
    main.grab().save(os.path.join(OUT, "00-main-window.png"))
    bar = main.menuBar()
    menus = []
    for a in bar.actions():
        if a.menu():
            menus.append((a, a.menu()))
    # pictures of each open menu
    for i, (a, m) in enumerate(menus):
        m.popup(main.mapToGlobal(bar.actionGeometry(a).bottomLeft()))
        QtWidgets.QApplication.processEvents()
        m.grab().save(os.path.join(OUT, f"01-menu-{i:02d}-{safe(a.text())}.png"))
        m.hide()
    for a, m in menus:
        for act, path in walk(m, [a.text().replace("&", "")]):
            label = " > ".join(path)
            if act.isCheckable():
                print("SKIP (toggle):", label); continue
            if not act.isEnabled():
                print("SKIP (disabled):", label); continue
            if label in ("Tools > Status Reports","Tools > Watchlist Callsigns","Tools > Watchlist Members"):
                print("SKIP (export):", label); continue
            if SKIP.search(label):
                print("SKIP (word):", label); continue
            print("OPEN:", label)
            state["queue"].append((act, label))
    if DRY:
        app.quit(); return
    QTimer.singleShot(500, step)


def step():
    app = QtWidgets.QApplication.instance()
    if not state["queue"]:
        print("DONE"); app.quit(); return
    act, label = state["queue"].pop(0)
    before = set(id(w) for w in app.topLevelWidgets() if w.isVisible())
    state["n"] += 1
    n = state["n"]
    QTimer.singleShot(3000, lambda: capture(before, label, n))
    act.trigger()   # may block in a modal exec_(); capture() still runs inside it


def capture(before, label, n):
    app = QtWidgets.QApplication.instance()
    new = [w for w in app.topLevelWidgets()
           if w.isVisible() and id(w) not in before and not isinstance(w, QtWidgets.QMenu)
           and w is not state["main"]]
    if not new:
        print(f"  (no window) {label}")
    for k, w in enumerate(new):
        fn = os.path.join(OUT, f"{10 + n:03d}-{safe(label)}{'-' + str(k) if k else ''}.png")
        w.grab().save(fn)
        print(f"  saved {os.path.basename(fn)}  [{type(w).__name__} {w.width()}x{w.height()}]")
    for w in new:
        if isinstance(w, QtWidgets.QDialog):
            w.reject()
        else:
            w.close()
    QTimer.singleShot(800, step)


_orig_exec = QtWidgets.QApplication.exec_


def exec_patched(*a, **k):
    QTimer.singleShot(12000, start)
    return _orig_exec()


QtWidgets.QApplication.exec_ = exec_patched
QtWidgets.QApplication.exec = exec_patched
try:
    lg.main()
finally:
    restore_connectors()
