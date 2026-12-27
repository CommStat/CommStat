# Copyright (c) 2025, 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
ui_helpers.py - Shared UI helpers for CommStat dialogs.

The styled widget factories (make_button, make_input, make_combobox,
make_checkbox_cell, UpperCaseLineEdit), the shared dialog scaffolding
(apply_standard_dialog_chrome, make_title_strip, DIALOG_TABLE_QSS, wrap_fixed),
the message boxes (show_error, show_info, confirm, confirm_delete_record,
prompt_text), the tooltips (plain_tooltip, message_tooltip), the help dialogs
(make_help_dialog, show_help_dialog), the
popup focus helpers (get_foreground_window, restore_foreground_window,
accept_and_restore_foreground) and the Off-Grid-aware link opener
(open_external_url).
"""

import os
import re
import sqlite3
import sys
from typing import Tuple

from PyQt5 import QtGui
from PyQt5.QtCore import Qt, QTimer, QUrl, pyqtSlot
from PyQt5.QtGui import QClipboard, QDesktopServices, QKeySequence
from PyQt5.QtWidgets import (
    QPushButton, QLineEdit, QCheckBox, QComboBox, QWidget, QHBoxLayout, QMessageBox,
    QDialog, QVBoxLayout, QLabel, QTextBrowser, QStyledItemDelegate, QApplication,
)

from constants import (
    FONT_ROBOTO, FONT_MONO, FONT_ROBOTO_STACK, FONT_MONO_STACK,
    COLOR_BTN_GREEN, COLOR_BTN_RED, COLOR_BTN_GRAY, COLOR_BTN_BLUE, COLOR_BTN_CLOSE,
    COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, COLOR_DISABLED_BG, COLOR_DISABLED_TEXT,
    DEFAULT_COLORS, ICON_FILE,
    COLOR_INPUT_BG, COLOR_SELECTION_BG, COLOR_SELECTION_FG, COLOR_MUTED_TEXT, COLOR_LINK,
)
from db_utils import db_connect


# ── Button ─────────────────────────────────────────────────────────────────────

def button_qss(color: str) -> str:
    """Style sheet of the standard action button in *color*.

    Hover is a darker shade of *color* and pressed a darker one still
    (Qt style sheets have no opacity property, so the shades are computed).
    """
    base = QtGui.QColor(color)
    if base.isValid():
        hover, pressed = base.darker(125).name(), base.darker(150).name()
    else:
        hover = pressed = color
    return (
        f"QPushButton {{ background-color:{color}; color:#ffffff; border:none;"
        f" padding:6px 14px; border-radius:4px; font-family:{FONT_ROBOTO_STACK}; font-size:15px;"
        f" font-weight:bold; }}"
        f"QPushButton:hover {{ background-color:{hover}; }}"
        f"QPushButton:pressed {{ background-color:{pressed}; }}"
        f"QPushButton:disabled {{ background-color:#cccccc; color:#888888; }}"
    )


def make_button(label: str, color: str, min_w: int = 90) -> QPushButton:
    """Standard styled action button: Roboto Bold 15px, colored background."""
    b = QPushButton(label)
    b.setMinimumWidth(min_w)
    b.setStyleSheet(button_qss(color))
    return b


def connect_single(button, handler, window_ms: int = 1000):
    """Connect button.clicked to handler so rapid repeat clicks (e.g. a
    double-click) fire the handler only once. A second click within window_ms
    is ignored. Does NOT touch setEnabled(), so it never interferes with
    validation- or mode-driven enable/disable logic."""
    state = {"busy": False}

    def _wrapped(*_args):
        if state["busy"]:
            return
        state["busy"] = True
        try:
            handler()
        finally:
            QTimer.singleShot(window_ms, lambda: state.update(busy=False))

    button.clicked.connect(_wrapped)
    return _wrapped


# ── Error / info boxes ────────────────────────────────────────────────────────

def show_error(parent, message: str, title: str = "CommStat Error") -> None:
    """Modal critical message box that stays on top of the dialog that raised it."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(message)
    box.setIcon(QMessageBox.Critical)
    box.setWindowFlag(Qt.WindowStaysOnTopHint)
    box.exec_()
    box.deleteLater()   # parented to a long-lived window: free it once closed


def show_info(parent, message: str, title: str = "CommStat") -> None:
    """Modal information message box that stays on top of the dialog that raised it."""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(message)
    box.setIcon(QMessageBox.Information)
    box.setWindowFlag(Qt.WindowStaysOnTopHint)
    box.exec_()
    box.deleteLater()


# ── User Settings lookup ──────────────────────────────────────────────────────

def get_internet_user_settings() -> Tuple[str, str, str]:
    """Return (callsign, gridsquare, state) from User Settings for Internet-only sends.

    Callsign and state are uppercased; any of them is "" when unset or the DB is unreadable."""
    try:
        with db_connect() as conn:
            row = conn.execute(
                "SELECT callsign, gridsquare, state FROM controls WHERE id = 1"
            ).fetchone()
            if row:
                return (
                    (row[0] or "").strip().upper(),
                    (row[1] or "").strip(),
                    (row[2] or "").strip().upper(),
                )
    except sqlite3.Error:
        pass
    return ("", "", "")


# ── Popup focus helpers (Windows) ─────────────────────────────────────────────
# Unsolicited popups (delivery confirmation, new message, update prompt, late
# delivery failure) can appear while the user is working in another app,
# possibly on another monitor. Each popup records the foreground window when it
# opens so "Close" can hand focus back to it, instead of letting the OS
# activate the CommStat main window.

def get_foreground_window() -> int:
    """Return the Windows foreground window handle, or 0 elsewhere/on failure."""
    if sys.platform != "win32":
        return 0
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow() or 0
    except Exception:
        return 0


def restore_foreground_window(hwnd: int) -> None:
    """Re-activate the window that was in front before the popup appeared."""
    if not hwnd:
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        if user32.IsWindow(hwnd):
            user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


def accept_and_restore_foreground(dialog: QDialog, hwnd: int) -> None:
    """Accept the dialog, then give focus back to hwnd."""
    dialog.accept()
    # Windows activates the owner (the main window) as the dialog hides;
    # switch back once that has settled.
    QTimer.singleShot(0, lambda: restore_foreground_window(hwnd))


# ── Confirmation dialog ───────────────────────────────────────────────────────

def confirm(parent, title: str, text: str,
            yes_label: str = "Yes", no_label: str = "No",
            default_yes: bool = False, on_top: bool = False) -> bool:
    """Styled Yes/No confirmation. Returns True if user clicked the affirmative button.

    on_top: for prompts that can fire unprompted while feature modules are open
    (those are WindowStaysOnTopHint windows). The box becomes application-modal
    and stay-on-top, and is raised once shown, so it lands above every module and
    any popup already open instead of hiding behind them and blocking the app.
    """
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    yes_btn = make_button(yes_label, COLOR_BTN_GREEN)
    no_btn = make_button(no_label, COLOR_BTN_GRAY)
    box.addButton(yes_btn, QMessageBox.YesRole)
    box.addButton(no_btn, QMessageBox.NoRole)
    box.setDefaultButton(yes_btn if default_yes else no_btn)
    if on_top:
        box.setWindowModality(Qt.ApplicationModal)
        box.setWindowFlag(Qt.WindowStaysOnTopHint)
        # Shown last among stay-on-top windows, so raising puts it above them all.
        QTimer.singleShot(0, lambda: (box.raise_(), box.activateWindow()))
    box.exec_()
    answered_yes = box.clickedButton() is yes_btn
    box.deleteLater()
    return answered_yes


def confirm_delete_record(parent, record_kind: str) -> str:
    """Ask whether to also delete a record the user owns from all CommStat users.

    Returns "all" (Yes), "local" (No) or "cancel" (Cancel / dialog closed).
    """
    box = QMessageBox(parent)
    box.setWindowTitle("Confirm Delete")
    box.setText(
        f"You are about to delete a {record_kind}.\n"
        "Do you also want to delete this record from all CommStat users?"
    )
    yes_btn = make_button("Yes", COLOR_BTN_GREEN)
    no_btn = make_button("No", COLOR_BTN_RED)
    cancel_btn = make_button("Cancel", COLOR_BTN_GRAY)
    box.addButton(yes_btn, QMessageBox.YesRole)
    box.addButton(no_btn, QMessageBox.NoRole)
    box.addButton(cancel_btn, QMessageBox.RejectRole)
    box.setDefaultButton(cancel_btn)
    box.setEscapeButton(cancel_btn)
    box.exec_()
    clicked = box.clickedButton()
    box.deleteLater()
    if clicked is yes_btn:
        return "all"
    if clicked is no_btn:
        return "local"
    return "cancel"


# ── Text prompt dialog ─────────────────────────────────────────────────────────

def prompt_text(parent, title: str, label: str, default: str = "",
                max_len: int = 30, ok_label: str = "Save",
                panel_bg: str = None, prog_bg: str = None,
                prog_fg: str = None, panel_fg: str = None):
    """Ask for a single line of text in a styled dialog. Returns the stripped
    text, or None if the user cancelled or left it empty.

    Same chrome as every other CommStat dialog - Roboto Slab title strip in the
    program colors over a panel-colored body - so a prompt never falls back to
    Qt's unstyled QInputDialog.

    panel_bg / panel_fg / prog_bg / prog_fg: optional live theme colors; callers
    with a running ConfigManager should pass them so the prompt tracks a theme
    change (pass panel_fg with panel_bg, or the labels can end up unreadable).
    """
    panel_bg = panel_bg or DEFAULT_COLORS.get("module_background", "#E4E4E4")
    panel_fg = panel_fg or DEFAULT_COLORS.get("module_foreground", "#000000")
    prog_bg = prog_bg or DEFAULT_COLORS.get("menu_background", "#A52A2A")
    prog_fg = prog_fg or DEFAULT_COLORS.get("menu_foreground", "#FFFFFF")

    dlg = QDialog(parent)
    # Width is fixed, height is left to the layout: macOS and most Linux desktops
    # render the same 13px labels taller than Windows does, and a hardcoded
    # height would clip the button row there.
    apply_standard_dialog_chrome(dlg, title)
    dlg.setFixedWidth(380)
    dlg.setStyleSheet(
        f"QDialog {{ background-color:{panel_bg}; color:{panel_fg}; }}"
        f"QLabel {{ font-size:13px; color:{panel_fg}; }}"
    )

    body = QVBoxLayout(dlg)
    body.setContentsMargins(15, 15, 15, 15)
    body.setSpacing(10)

    body.addWidget(make_title_strip(title, prog_bg, prog_fg))

    field_lbl = QLabel(label)
    field_lbl.setFont(label_font())
    body.addWidget(field_lbl)

    field = make_input(default=default, max_len=max_len)
    body.addWidget(field)
    body.addSpacing(4)

    result = {"text": None}

    def _accept():
        text = field.text().strip()
        if not text:
            return          # Nothing to save; leave the dialog open.
        result["text"] = text
        dlg.accept()

    btn_row = QHBoxLayout()
    btn_row.setSpacing(8)
    btn_row.addStretch()
    ok_btn = make_button(ok_label, COLOR_BTN_GREEN, 80)
    ok_btn.clicked.connect(_accept)
    cancel_btn = make_button("Cancel", COLOR_BTN_CLOSE, 80)
    cancel_btn.clicked.connect(dlg.reject)
    btn_row.addWidget(ok_btn)
    btn_row.addWidget(cancel_btn)
    body.addLayout(btn_row)

    field.returnPressed.connect(_accept)
    field.setFocus()
    dlg.exec_()
    return result["text"]


# ── Input ──────────────────────────────────────────────────────────────────────

def make_input(placeholder: str = "", default: str = "", max_len: int = 0,
               widget: QLineEdit = None, read_only: bool = False) -> QLineEdit:
    """Standard styled QLineEdit: white background, Kode Mono 13px.

    widget: style an existing QLineEdit (or subclass, e.g. UpperCaseLineEdit)
    instead of creating a plain one.
    read_only: make the field read-only and give it the grey "display only"
    look (no blue focus border), so it doesn't look editable."""
    e = widget if widget is not None else QLineEdit()
    e.setReadOnly(read_only)
    if placeholder:
        e.setPlaceholderText(placeholder)
    if default:
        e.setText(default)
    if max_len:
        e.setMaxLength(max_len)
    e.setMinimumHeight(30)
    if read_only:
        e.setStyleSheet(
            f"QLineEdit {{ background-color:{COLOR_DISABLED_BG}; color:{COLOR_INPUT_TEXT};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:2px 6px;"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        )
        return e
    e.setStyleSheet(
        f"QLineEdit {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT}; border:1px solid {COLOR_INPUT_BORDER};"
        f" border-radius:4px; padding:2px 6px; font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        f"QLineEdit:focus {{ border:1px solid {COLOR_BTN_BLUE}; }}"
        f"QLineEdit:disabled {{ background-color:{COLOR_DISABLED_BG}; color:{COLOR_DISABLED_TEXT}; }}"
    )
    return e


class UpperCaseLineEdit(QLineEdit):
    """QLineEdit that auto-uppercases typed and pasted characters.

    Use it standalone, or install it inside an editable QComboBox with
    combo.setLineEdit(UpperCaseLineEdit(combo)).

    Typing is uppercased in keyPressEvent. Pasting is handled in three places,
    because QLineEdit has no insertFromMimeData() hook (that belongs to
    QTextEdit) and its own Ctrl+V / context menu / middle-click code paths
    never call back into Python:
      - Ctrl+V / Shift+Insert: intercepted in keyPressEvent;
      - the context-menu Paste item: triggers the paste() slot, which this
        class overrides with @pyqtSlot so Qt dispatches to it;
      - middle-click paste (X11 selection): intercepted in mouseReleaseEvent.
    Pasted text is forced onto one line (line breaks become spaces).
    Dropping text onto the field is not handled.

    Why not a QValidator: on an editable QComboBox with NoInsert, a
    validator that rewrites text inside validate() silently blocks typed
    input until the line edit's text matches an existing item.

    Why not a textChanged / textEdited slot: calling setText() inside a
    signal slot re-enters Qt's signal-dispatch loop and corrupts the C++
    iterator on Linux/Qt5. blockSignals() and QTimer.singleShot() do not
    avoid this.

    An event filter on the line edit was tried as well, but on Windows the
    QLineEdit inside an editable QComboBox does not reliably fire installed
    eventFilters for KeyPress, so typed characters bypass it.
    """

    def _insert_upper(self, mode) -> None:
        text = QApplication.clipboard().text(mode)
        if text:
            self.insert(re.sub(r"[\r\n\t]+", " ", text).upper())

    @pyqtSlot()
    def paste(self) -> None:
        self._insert_upper(QClipboard.Clipboard)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Paste):
            self.paste()
            event.accept()
            return
        text = event.text()
        if text and text != text.upper():
            self.insert(text.upper())
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseReleaseEvent(self, event):
        clipboard = QApplication.clipboard()
        if event.button() == Qt.MiddleButton and clipboard.supportsSelection():
            self.setFocus()
            self._insert_upper(QClipboard.Selection)
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ── Combo box ──────────────────────────────────────────────────────────────────

def make_combobox(items, list_popup: bool = False, editable: bool = False,
                  compact: bool = False) -> QComboBox:
    """
    Standard styled QComboBox matching make_input.
    items: iterable of (label, value) tuples. Stored value via itemData.
    list_popup: use the dropdown-list popup style (combobox-popup:0, roomier
    items, up to 30 rows visible) that the Transmit dialogs use.
    editable: callsign-style editable combo: typed text is uppercased
    (UpperCaseLineEdit), nothing is inserted into the list and there is no
    completer. The items are added first, then the line edit is installed, so
    wire any combo.lineEdit() signals AFTER calling this.
    compact: skip the 30px minimum height (for dense grids of combos).
    """
    cb = QComboBox()
    if not compact:
        cb.setMinimumHeight(30)
    popup_qss = ""
    if list_popup:
        cb.setMaxVisibleItems(30)
        cb.setItemDelegate(QStyledItemDelegate(cb))
        popup_qss = (
            "QComboBox { combobox-popup:0; }"
            "QComboBox QAbstractItemView::item { min-height:22px; padding:0 6px; }"
        )
    cb.setStyleSheet(
        popup_qss +
        f"QComboBox {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT}; border:1px solid {COLOR_INPUT_BORDER};"
        f" border-radius:4px; padding:2px 6px; font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        f"QComboBox:focus {{ border:1px solid {COLOR_BTN_BLUE}; }}"
        f"QComboBox:disabled {{ background-color:{COLOR_DISABLED_BG}; color:{COLOR_DISABLED_TEXT}; }}"
        f"QComboBox QAbstractItemView {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
        f" selection-background-color:{COLOR_SELECTION_BG}; selection-color:{COLOR_SELECTION_FG};"
        f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
    )
    for label, value in items:
        cb.addItem(label, value)
    if editable:
        cb.setEditable(True)
        cb.setInsertPolicy(QComboBox.NoInsert)
        cb.setCompleter(None)
        # setLineEdit() must come after setEditable(True); it replaces the editor.
        cb.setLineEdit(UpperCaseLineEdit(cb))
    return cb


# ── Group / Callsign target pair ───────────────────────────────────────────────
# Transmit dialogs (Status Report, Alerts, YouTube) address either a group or
# a single callsign: a Group combo, the word "or", and a Callsign combo that
# lists the operator's qrz favorites.

def get_favorite_callsigns(with_address: bool = False) -> list:
    """Return [(callsign, details), ...] for qrz rows marked favorite, by
    callsign. details is the name, or with *with_address* "name, address,
    city, state" (blank parts skipped)."""
    try:
        with db_connect() as conn:
            rows = conn.execute(
                "SELECT callsign, name, address, city, state FROM qrz "
                "WHERE favorite = 1 ORDER BY callsign"
            ).fetchall()
    except sqlite3.Error as e:
        print(f"Error reading favorite callsigns: {e}")
        return []
    favorites = []
    for cs, *parts in rows:
        if not cs:
            continue
        if not with_address:
            parts = parts[:1]
        details = ", ".join(p.strip() for p in parts if p and p.strip())
        favorites.append((cs.strip().upper(), details))
    return favorites


def mark_callsign_favorite(callsign: str) -> None:
    """Set qrz.favorite = 1 for *callsign*. A callsign with no qrz row is left alone."""
    callsign = (callsign or "").strip().upper()
    if not callsign:
        return
    try:
        with db_connect() as conn:
            conn.execute("UPDATE qrz SET favorite = 1 WHERE callsign = ?", (callsign,))
    except sqlite3.Error as e:
        print(f"Error marking {callsign} as favorite: {e}")


class _CallsignNameDelegate(QStyledItemDelegate):
    """Popup rows read "CALLSIGN, details" while the item text (what lands in
    the combo's line edit when picked) stays the bare callsign."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        details = index.data(Qt.UserRole)
        if option.text and details:
            option.text = f"{option.text}, {details}"


def make_callsign_combo(with_address: bool = False) -> QComboBox:
    """Editable, uppercasing Callsign combo listing qrz favorites as
    "CALLSIGN, Name" (plus address, city, state with *with_address*, for wide
    boxes). Picking one fills in just the callsign; any callsign can also be
    typed."""
    favorites = get_favorite_callsigns(with_address)
    cb = make_combobox([("", None)] + favorites, list_popup=True, editable=True)
    cb.setItemDelegate(_CallsignNameDelegate(cb))
    # The popup sizes itself from the bare callsigns; widen it for the names.
    font = QtGui.QFont(FONT_MONO)
    font.setPixelSize(13)
    metrics = QtGui.QFontMetrics(font)
    widest = max((metrics.horizontalAdvance(f"{cs}, {name}") for cs, name in favorites), default=0)
    if widest:
        cb.view().setMinimumWidth(widest + 40)
    return cb


def make_group_combo(groups) -> QComboBox:
    """List-only Group combo: a blank first entry, then *groups*. A lone group
    is preselected; the blank stays available so it can be cleared."""
    cb = make_combobox([("", None)] + [(g, None) for g in groups], list_popup=True)
    if len(groups) == 1:
        cb.setCurrentIndex(1)
    return cb


def link_group_and_callsign(group_combo: QComboBox, callsign_combo: QComboBox) -> None:
    """Make the Group and Callsign boxes mutually exclusive: choosing a group
    clears the callsign, and entering a callsign blanks the group. Each slot
    only touches the *other* widget."""
    def _on_group(text: str) -> None:
        if text:
            callsign_combo.blockSignals(True)
            callsign_combo.lineEdit().blockSignals(True)
            callsign_combo.setEditText("")
            callsign_combo.lineEdit().blockSignals(False)
            callsign_combo.blockSignals(False)

    def _on_callsign(text: str) -> None:
        if text:
            group_combo.blockSignals(True)
            group_combo.setCurrentIndex(0)
            group_combo.blockSignals(False)

    group_combo.currentTextChanged.connect(_on_group)
    callsign_combo.lineEdit().textChanged.connect(_on_callsign)


def set_group_or_callsign(group_combo: QComboBox, callsign_combo: QComboBox, target: str) -> None:
    """Fill the Group/Callsign pair from a stored target: "@GROUP" selects the
    group (added if it is no longer in the list), anything else is a callsign."""
    target = (target or "").strip().upper()
    if target.startswith("@"):
        group = target.lstrip("@")
        idx = group_combo.findText(group, Qt.MatchFixedString)  # case-insensitive
        if idx < 0:
            group_combo.addItem(group)
            idx = group_combo.count() - 1
        group_combo.setCurrentIndex(idx)
    elif target:
        callsign_combo.setEditText(target)


def make_or_label() -> QLabel:
    """The small "or" between the Group and Callsign boxes."""
    lbl = QLabel("or")
    lbl.setFont(label_font())
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setStyleSheet(
        f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold;"
        f" color:{DEFAULT_COLORS.get('module_foreground', '#000000')}; background:transparent; }}"
    )
    return lbl


# ── Checkbox cell ──────────────────────────────────────────────────────────────

def make_checkbox_cell(checked: bool = False) -> Tuple[QWidget, QCheckBox]:
    """Return (container_widget, checkbox) with the checkbox centered in the cell."""
    container = QWidget()
    container.setStyleSheet("background-color: transparent;")
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setAlignment(Qt.AlignCenter)
    cb = QCheckBox()
    cb.setChecked(checked)
    # The indicator is drawn explicitly: with only a size rule, the Fusion style
    # (Linux default) draws no box at all for an unchecked box. Checked = filled green.
    cb.setStyleSheet(
        "QCheckBox { background-color: transparent; }"
        f"QCheckBox::indicator {{ width:16px; height:16px; background-color:{COLOR_INPUT_BG};"
        f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:3px; }}"
        f"QCheckBox::indicator:checked {{ background-color:{COLOR_BTN_GREEN};"
        f" border:1px solid {COLOR_BTN_GREEN}; }}"
        f"QCheckBox::indicator:disabled {{ background-color:{COLOR_DISABLED_BG};"
        f" border:1px solid {COLOR_INPUT_BORDER}; }}"
        f"QCheckBox::indicator:checked:disabled {{ background-color:{COLOR_DISABLED_TEXT};"
        f" border:1px solid {COLOR_DISABLED_TEXT}; }}"
    )
    layout.addWidget(cb)
    return container, cb


# ── Dialog scaffolding ─────────────────────────────────────────────────────────

_PROG_BG  = DEFAULT_COLORS.get("menu_background",   "#A52A2A")
_PROG_FG  = DEFAULT_COLORS.get("menu_foreground",   "#FFFFFF")
_TITLE_BG = DEFAULT_COLORS.get("title_bar_background", "#F07800")
_TITLE_FG = DEFAULT_COLORS.get("title_bar_foreground", "#FFFFFF")
_DATA_BG  = DEFAULT_COLORS.get("data_background",      "#F8F6F4")
_DATA_FG  = DEFAULT_COLORS.get("data_foreground",      "#000000")

def dialog_table_qss(data_bg: str = None, data_fg: str = None) -> str:
    """Stylesheet shared by every dialog's data table (settings dialogs and siblings).

    data_bg / data_fg: override the default data colors, for windows that receive
    the user's configured colors from the main window (e.g. Grid Finder)."""
    bg = data_bg or _DATA_BG
    fg = data_fg or _DATA_FG
    return (
        f"QTableWidget {{ background-color:{bg}; alternate-background-color:{bg};"
        f" gridline-color:{COLOR_INPUT_BORDER}; color:{fg};"
        f" font-family:'Kode Mono'; font-size:13px; }}"
        f"QTableWidget::item {{ padding:4px 6px; }}"
        f"QHeaderView::section {{ background-color:{_TITLE_BG}; color:{_TITLE_FG};"
        f" padding:5px 6px; border:none; font-family:Roboto; font-size:13px;"
        f" font-weight:bold; }}"
        f"QTableWidget::item:selected {{ background-color:{COLOR_SELECTION_BG}; color:{COLOR_SELECTION_FG}; }}"
    )


DIALOG_TABLE_QSS = dialog_table_qss()


def make_title_strip(text: str, bg: str = None, fg: str = None) -> QLabel:
    """Standard dialog title strip: Roboto Slab Black 16px in the menu bar colors.

    bg / fg: override the default menu bar colors (for dialogs that receive the
    user's configured colors from the main window)."""
    lbl = QLabel(text)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setFont(QtGui.QFont("Roboto Slab", -1, QtGui.QFont.Black))
    lbl.setFixedHeight(36)
    lbl.setStyleSheet(
        f"QLabel {{ background-color:{bg or _PROG_BG}; color:{fg or _PROG_FG};"
        f" font-family:'Roboto Slab'; font-size:16px; font-weight:900;"
        f" padding-top:9px; padding-bottom:9px; }}"
    )
    return lbl


def wrap_fixed(input_widget: QWidget, width_px: int) -> QWidget:
    """Wrap a fixed-width input for use with QTableWidget.setCellWidget.

    Qt force-stretches a widget installed directly via setCellWidget, ignoring
    its maximum width. The container fills the cell while the input keeps its
    fixed width (input on the left, stretch on the right)."""
    input_widget.setFixedWidth(width_px)
    container = QWidget()
    layout = QHBoxLayout(container)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)
    layout.addWidget(input_widget)
    layout.addStretch()
    return container


def make_button_cell(button: QPushButton) -> QWidget:
    """Wrap a button for QTableWidget.setCellWidget so the cell keeps its padding
    (a widget set directly stretches to fill the whole cell)."""
    cell = QWidget()
    cell.setStyleSheet("background-color: transparent;")
    layout = QHBoxLayout(cell)
    layout.setContentsMargins(6, 4, 10, 4)
    layout.addWidget(button)
    return cell


# ── Tooltips ───────────────────────────────────────────────────────────────────

def plain_tooltip(text: str) -> str:
    """A tooltip that always shows `text` as typed, with long lines wrapped. Qt renders a
    tooltip as rich text when it merely looks like markup, and messages can contain "<"."""
    return Qt.convertFromPlainText(str(text), Qt.WhiteSpaceNormal)


def message_tooltip(message: str) -> str:
    """The full text of a stored message ("||" = new line) as a tooltip, "" if empty."""
    text = str(message or "").replace("||", "\n").strip()
    return plain_tooltip(text) if text else ""


# ── Fonts ──────────────────────────────────────────────────────────────────────

def label_font() -> QtGui.QFont:
    """Roboto Bold — for QLabel headings within dialogs."""
    return QtGui.QFont(FONT_ROBOTO, -1, QtGui.QFont.Bold)


def mono_font() -> QtGui.QFont:
    """Kode Mono — for table cells and data display."""
    return QtGui.QFont(FONT_MONO)


# ── Dialog chrome ──────────────────────────────────────────────────────────────

def apply_standard_dialog_chrome(dialog, title: str, w: int = 0, h: int = 0) -> None:
    """Set window flags, title, optional fixed size, and app icon for any CommStat dialog."""
    dialog.setWindowFlags(
        Qt.Window |
        Qt.CustomizeWindowHint |
        Qt.WindowTitleHint |
        Qt.WindowCloseButtonHint |
        Qt.WindowStaysOnTopHint
    )
    dialog.setWindowTitle(title)
    if w and h:
        dialog.setFixedSize(w, h)
    if os.path.exists(ICON_FILE):
        dialog.setWindowIcon(QtGui.QIcon(ICON_FILE))


# ── Help dialogs ───────────────────────────────────────────────────────────────

# Every CommStat help popup shares this shape: a Roboto Slab title strip in the
# program colors, an HTML body, and a Close button. Feature modules supply only
# the body — the scaffolding lives here so all five popups stay identical and
# nobody re-implements the chrome.
_HELP_BODY_CSS = f"""
QTextBrowser {{ background-color: {COLOR_INPUT_BG}; color: {COLOR_INPUT_TEXT}; border: 1px solid #C8C8C8; padding: 10px;
    font-family: {FONT_ROBOTO_STACK}; font-size: 13px; }}
"""


def themed_help_html(body_html: str) -> str:
    """Help text is written in the Classic colors. Under another theme, swap the
    body text, heading and link colors for the theme's, and on a dark help
    background dim the pale highlight boxes so the text on them stays readable.
    Classic is returned unchanged."""
    import theme
    if theme.ACTIVE_UUID == theme.CLASSIC_UUID:
        return body_html
    text_color = r"(?i)((?<![-\w])color:\s*)"
    html = re.sub(text_color + "#333333", lambda m: m.group(1) + COLOR_INPUT_TEXT, body_html)
    html = re.sub(text_color + "#555555", lambda m: m.group(1) + COLOR_MUTED_TEXT, html)
    html = re.sub(text_color + "#0000CC", lambda m: m.group(1) + COLOR_LINK, html)
    if theme.luminance(COLOR_INPUT_BG) < 0.4:
        def dim(m):
            color = m.group(2)
            if theme.luminance(color) > 0.6:
                color = theme.mix(COLOR_INPUT_BG, color, 0.22)
            return m.group(1) + color
        html = re.sub(r'(?i)(background-color:\s*|bgcolor=")(#[0-9a-f]{6})', dim, html)
    return html


def make_help_dialog(parent, title: str, body_html: str,
                     width: int = 460, height: int = 0,
                     panel_bg: str = None, prog_bg: str = None,
                     prog_fg: str = None) -> QDialog:
    """Build (but do not show) a standard CommStat help dialog.

    Args:
        parent:     Dialog parent.
        title:      Shown both in the OS title bar and the colored title strip.
        body_html:  Rich-text body. Qt supports a subset of HTML/CSS —
                    headings, <b>/<i>, <ul>, <table bgcolor=…> all render.
        width:      Dialog width.
        height:     Fixed height; 0 makes the dialog resizable, which is the
                    better default once the body is long enough to scroll.
        panel_bg / prog_bg / prog_fg:
                    Optional live theme colors. Callers with access to the
                    running ConfigManager can pass them so the popup tracks a
                    theme change; everyone else gets the DEFAULT_COLORS values.

    Returns the QDialog so callers can exec_() or show() it.
    """
    panel_bg = panel_bg or DEFAULT_COLORS.get("module_background", "#E4E4E4")
    prog_bg = prog_bg or DEFAULT_COLORS.get("menu_background", "#A52A2A")
    prog_fg = prog_fg or DEFAULT_COLORS.get("menu_foreground", "#FFFFFF")

    dlg = QDialog(parent)
    apply_standard_dialog_chrome(dlg, title)
    if height:
        dlg.setFixedSize(width, height)
    else:
        dlg.setMinimumSize(min(width, 620), 420)
        dlg.resize(width, 560)
    dlg.setStyleSheet(f"QDialog {{ background-color: {panel_bg}; }}")

    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(15, 15, 15, 15)
    layout.setSpacing(10)

    layout.addWidget(make_title_strip(title, prog_bg, prog_fg))

    body = QTextBrowser()
    body.setOpenLinks(False)            # links are opened by open_external_url (Off-Grid aware)

    def _on_link(url: QUrl) -> None:
        if not url.scheme() and url.fragment():      # in-page anchor
            body.scrollToAnchor(url.fragment())
            return
        open_external_url(dlg, url, panel_bg=panel_bg, prog_bg=prog_bg, prog_fg=prog_fg)

    body.anchorClicked.connect(_on_link)
    body.setStyleSheet(_HELP_BODY_CSS)
    body.setHtml(themed_help_html(body_html))
    body.moveCursor(QtGui.QTextCursor.Start)
    layout.addWidget(body, 1)

    btn_row = QHBoxLayout()
    btn_row.setSpacing(8)
    btn_row.addStretch()
    close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
    close_btn.clicked.connect(dlg.close)
    btn_row.addWidget(close_btn)
    layout.addLayout(btn_row)

    return dlg


def show_offgrid_notice(parent, feature: str, needs: str = "opens an external website", **colors) -> None:
    """Styled popup for a feature that is disabled while Off-Grid Mode is on.

    feature: the menu/button label, e.g. "Live Radiation Map".
    needs:   what it does, completing '"<feature>" <needs> and is disabled ...'.
    colors:  optional panel_bg / prog_bg / prog_fg (live theme) for the popup."""
    from html import escape
    body = (
        '<div style="font-family: Roboto; font-size: 13px;">'
        f"<p>&ldquo;{escape(feature)}&rdquo; {needs} and is disabled while Off-Grid Mode is on.</p>"
        "<p>Switch back to ONLINE in the header to use it.</p></div>"
    )
    show_help_dialog(parent, "Off-Grid Mode", body, width=420, **colors)


def open_external_url(parent, url, **colors) -> None:
    """Open a link in the OS browser, unless Off-Grid Mode is on (then show the styled notice).

    url:    a QUrl or a string. Only http and https links are ever opened.
    colors: optional panel_bg / prog_bg / prog_fg (live theme) for the Off-Grid notice.
    Use this for every link the user can click, so none of them bypasses Off-Grid Mode."""
    import netguard
    if isinstance(url, str):
        url = QUrl(url)
    if url.scheme().lower() not in ("http", "https"):
        return
    if not netguard.guard(f"{url.host()} link"):
        show_offgrid_notice(parent, url.host() or url.toString(), **colors)
        return
    if not QDesktopServices.openUrl(url):
        show_error(parent, f"Could not open the link in your web browser:\n{url.toString()}")


def show_help_dialog(parent, title: str, body_html: str,
                     width: int = 460, height: int = 0, **colors) -> None:
    """Build and modally show a standard CommStat help dialog, then free it."""
    dlg = make_help_dialog(parent, title, body_html, width, height, **colors)
    dlg.exec_()
    dlg.deleteLater()
