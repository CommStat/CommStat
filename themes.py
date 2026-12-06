# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
themes.py - Themes dialog (Settings > Themes).

Choose a color theme, make and edit your own, and import or export theme
files. Themes are rows of the `themes` table; the color rules live in theme.py.

A theme takes effect when CommStat starts, so choosing one offers to close
CommStat. The preview panel shows the selected theme without restarting.
"""

import os
from typing import Dict, List, Optional

from PyQt5 import QtGui
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QColorDialog, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout,
    QWidget,
)

import theme
from constants import (
    DEFAULT_COLORS, FONT_MONO_STACK, FONT_ROBOTO_STACK,
    COLOR_BTN_BLUE, COLOR_BTN_CLOSE, COLOR_BTN_CYAN, COLOR_BTN_GREEN, COLOR_BTN_HELP,
    COLOR_BTN_RED, COLOR_INPUT_BG, COLOR_INPUT_BORDER, COLOR_INPUT_TEXT,
    COLOR_MUTED_TEXT, COLOR_NOTE_TEXT, COLOR_SELECTION_BG, COLOR_SELECTION_FG,
)
from ui_helpers import (
    apply_standard_dialog_chrome, confirm, connect_single, make_button,
    make_title_strip, prompt_text, show_help_dialog,
)

_PANEL_BG = DEFAULT_COLORS.get("module_background", "#E4E4E4")
_PANEL_FG = DEFAULT_COLORS.get("module_foreground", "#242424")

_WIN_W, _WIN_H = 1000, 700
_MAX_THEME_FILE_BYTES = 64 * 1024
_FILE_FILTER = f"CommStat theme (*{theme.THEME_FILE_EXTENSION});;All files (*)"

_HELP_HTML = """
<div style="font-family: Roboto; font-size: 13px; color: #333333;">
<h3 style="color:#555555;">Choosing a Theme</h3>
<p>Pick a theme in the list to see it in the preview, then click
<b>Use This Theme</b>. CommStat applies a theme when it starts, so it offers
to close. Start CommStat again and the new colors are in place.</p>
<p><b>Restore Classic</b> goes back to the original CommStat colors.</p>

<h3 style="color:#555555;">Making Your Own</h3>
<p>Built-in themes cannot be changed. Select any theme and click <b>New</b>
to make a copy with your own name. Click a color box to change that color;
the preview updates as you go. Click <b>Save Changes</b> when you are done.</p>
<p>CommStat warns you if text would be hard to read against its background.
You can fix the colors or save anyway.</p>

<h3 style="color:#555555;">Sharing Themes</h3>
<p><b>Export</b> saves the selected theme as a file you can send to another
operator. <b>Import</b> loads a theme file someone sent you. A theme file
holds colors only.</p>

<h3 style="color:#555555;">Colors That Never Change</h3>
<p>The status colors (green, yellow, red, gray) and the action buttons
(Save, Delete, Close and so on) are the same in every theme, so they always
mean the same thing. Status is also shown in words, never by color alone.</p>
</div>
"""


def _text_on(color: str) -> str:
    """Black or white, whichever reads better on *color*."""
    return "#000000" if theme.luminance(color) > 0.4 else "#FFFFFF"


class _Preview(QFrame):
    """A small mock of the main window and a dialog, drawn in a theme's colors."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pvRoot")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)

        def label(name: str, text: str = "") -> QLabel:
            lbl = QLabel(text)
            lbl.setObjectName(name)
            lbl.setTextFormat(Qt.RichText)
            return lbl

        outer.addWidget(label("pvMenu", "Settings &nbsp;&nbsp; Transmit &nbsp;&nbsp; Filter &nbsp;&nbsp; Map &nbsp;&nbsp; Tools"))

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(label("pvProgText", "News:"))
        top.addWidget(label("pvNews", "Sample headline in the news ticker"), 1)
        top.addWidget(label("pvClock", "18:53:37"))
        outer.addLayout(top)

        table = QVBoxLayout()
        table.setSpacing(0)
        table.addWidget(label("pvHeader", "Date Time &nbsp;&nbsp;&nbsp;&nbsp;&nbsp; From &nbsp;&nbsp;&nbsp;&nbsp;&nbsp; Remarks"))
        self._rows = [label("pvRow"), label("pvRowSel"), label("pvRow")]
        for row in self._rows:
            table.addWidget(row)
        outer.addLayout(table)

        outer.addWidget(label("pvFeed", "[IC-7300] Live feed text"))

        panel = QFrame()
        panel.setObjectName("pvPanel")
        grid = QGridLayout(panel)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self._panel_text = label("pvPanelText")
        grid.addWidget(self._panel_text, 0, 0, 1, 2)
        grid.addWidget(label("pvTip", "Tooltip"), 0, 2, Qt.AlignRight)
        self._input = QLineEdit("Input text")
        self._input.setObjectName("pvInput")
        self._input.setReadOnly(True)
        self._input.setFocusPolicy(Qt.NoFocus)
        self._disabled = QLineEdit("Disabled input")
        self._disabled.setObjectName("pvDisabled")
        self._disabled.setEnabled(False)
        grid.addWidget(self._input, 1, 0)
        grid.addWidget(self._disabled, 1, 1)
        chips = QHBoxLayout()
        chips.setSpacing(4)
        for text, key in (("Green", "condition_green"), ("Yellow", "condition_yellow"),
                          ("Red", "condition_red"), ("Unknown", "condition_gray")):
            chip = QLabel(text)
            color = DEFAULT_COLORS[key]
            chip.setAlignment(Qt.AlignCenter)
            chip.setStyleSheet(
                f"QLabel {{ background-color:{color}; color:{_text_on(color)};"
                f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold;"
                f" padding:3px 8px; border-radius:3px; }}"
            )
            chips.addWidget(chip)
        grid.addLayout(chips, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        outer.addWidget(panel)

    def set_colors(self, c: Dict[str, str]) -> None:
        link = c["link_foreground"]
        self._rows[0].setText(f"Dec-06 18:46 &nbsp;&nbsp; <span style='color:{link};'><u>K9DGY</u></span> &nbsp;&nbsp; Table text")
        self._rows[1].setText("Dec-06 18:43 &nbsp;&nbsp; <u>K4THR</u> &nbsp;&nbsp; Selected row")
        self._rows[2].setText(f"Dec-06 18:38 &nbsp;&nbsp; <span style='color:{link};'><u>KG4AQH</u></span> &nbsp;&nbsp; Table text")
        self._panel_text.setText(
            "Dialog text &nbsp;&nbsp; "
            f"<b><span style='color:{c['note_foreground']};'>Note:</span></b> &nbsp;&nbsp; "
            f"<span style='color:{c['muted_foreground']};'>Secondary text</span>"
        )
        base = f"font-family:{FONT_ROBOTO_STACK}; font-size:13px;"
        row = f"padding:4px 8px; border:1px solid {c['grid_line']}; border-top:none;"
        self.setStyleSheet(
            f"QFrame#pvRoot {{ background-color:{c['program_background']}; border:1px solid {COLOR_INPUT_BORDER}; }}"
            f"QLabel#pvMenu {{ background-color:{c['menu_background']}; color:{c['menu_foreground']};"
            f" {base} font-weight:bold; padding:4px 8px; }}"
            f"QLabel#pvProgText {{ color:{c['program_foreground']}; {base} font-weight:bold; background:transparent; }}"
            f"QLabel#pvNews {{ background-color:{c['newsfeed_background']}; color:{c['newsfeed_foreground']};"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; padding:4px 8px; }}"
            f"QLabel#pvClock {{ background-color:{c['time_background']}; color:{c['time_foreground']};"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; padding:4px 10px; }}"
            f"QLabel#pvHeader {{ background-color:{c['title_bar_background']}; color:{c['title_bar_foreground']};"
            f" {base} font-weight:bold; padding:4px 8px; }}"
            f"QLabel#pvRow {{ background-color:{c['data_background']}; color:{c['data_foreground']}; {base} {row} }}"
            f"QLabel#pvRowSel {{ background-color:{c['selection_background']}; color:{c['selection_foreground']}; {base} {row} }}"
            f"QLabel#pvFeed {{ background-color:{c['feed_background']}; color:{c['feed_foreground']};"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; padding:4px 8px; }}"
            f"QFrame#pvPanel {{ background-color:{c['module_background']}; }}"
            f"QLabel#pvPanelText {{ color:{c['module_foreground']}; {base} background:transparent; }}"
            f"QLabel#pvTip {{ background-color:{c['tooltip_background']}; color:{c['tooltip_foreground']};"
            f" border:1px solid {c['tooltip_foreground']}; {base} padding:2px 6px; }}"
            f"QLineEdit#pvInput {{ background-color:{c['input_background']}; color:{c['input_foreground']};"
            f" border:1px solid {c['input_border']}; border-radius:4px; padding:3px 6px;"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
            f"QLineEdit#pvDisabled {{ background-color:{c['disabled_background']}; color:{c['disabled_foreground']};"
            f" border:1px solid {c['input_border']}; border-radius:4px; padding:3px 6px;"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        )


class ThemesDialog(QDialog):
    """Settings > Themes."""

    def __init__(self, db, config, parent=None):
        super().__init__(parent)
        self.db = db
        self.config = config
        self._themes: List[Dict] = []
        self._current: Optional[Dict] = None       # the selected theme
        self._colors: Dict[str, str] = {}          # full colors shown in the editor
        self._dirty = False
        self._swatches: Dict[str, QPushButton] = {}

        apply_standard_dialog_chrome(self, "Themes", _WIN_W, _WIN_H)
        self._setup_ui()
        self._load(select_uuid=self._selected_uuid())

    # ── UI construction ────────────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        label_qss = (f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:13px;"
                     f" color:{_PANEL_FG}; background:transparent; }}")
        self.setStyleSheet(
            f"QDialog {{ background-color:{_PANEL_BG}; color:{_PANEL_FG}; }}" + label_qss
        )

        body = QVBoxLayout(self)
        body.setContentsMargins(15, 15, 15, 15)
        body.setSpacing(10)
        body.addWidget(make_title_strip("Themes"))

        middle = QHBoxLayout()
        middle.setSpacing(12)

        # ── Left: theme list ──────────────────────────────────────────────────
        left = QVBoxLayout()
        left.setSpacing(8)
        self.list = QListWidget()
        self.list.setFixedWidth(250)
        self.list.setStyleSheet(
            f"QListWidget {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
            f" border:1px solid {COLOR_INPUT_BORDER}; font-family:{FONT_ROBOTO_STACK}; font-size:14px; }}"
            f"QListWidget::item {{ padding:6px 8px; }}"
            f"QListWidget::item:selected {{ background-color:{COLOR_SELECTION_BG}; color:{COLOR_SELECTION_FG}; }}"
        )
        self.list.currentRowChanged.connect(self._on_row_changed)
        left.addWidget(self.list, 1)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.new_btn = make_button("New", COLOR_BTN_GREEN, 70)
        self.rename_btn = make_button("Rename", COLOR_BTN_BLUE, 70)
        self.delete_btn = make_button("Delete", COLOR_BTN_RED, 70)
        for btn, handler in ((self.new_btn, self._on_new), (self.rename_btn, self._on_rename),
                             (self.delete_btn, self._on_delete)):
            connect_single(btn, handler)
            row1.addWidget(btn)
        left.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.import_btn = make_button("Import", COLOR_BTN_CYAN, 70)
        self.export_btn = make_button("Export", COLOR_BTN_CYAN, 70)
        connect_single(self.import_btn, self._on_import)
        connect_single(self.export_btn, self._on_export)
        row2.addWidget(self.import_btn)
        row2.addWidget(self.export_btn)
        left.addLayout(row2)
        middle.addLayout(left)

        # ── Right: preview and color editor ───────────────────────────────────
        right = QVBoxLayout()
        right.setSpacing(8)
        self.name_lbl = QLabel("")
        self.name_lbl.setStyleSheet(
            f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:15px; font-weight:bold;"
            f" color:{_PANEL_FG}; background:transparent; }}"
        )
        right.addWidget(self.name_lbl)

        self.preview = _Preview()
        right.addWidget(self.preview)

        self.hint_lbl = QLabel("")
        self.hint_lbl.setWordWrap(True)
        self.hint_lbl.setTextFormat(Qt.RichText)
        self.hint_lbl.setStyleSheet(label_qss)
        right.addWidget(self.hint_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            f"QScrollArea {{ background-color:{_PANEL_BG}; border:1px solid {COLOR_INPUT_BORDER}; }}"
        )
        holder = QWidget()
        holder.setObjectName("themeRoles")
        holder.setStyleSheet(f"QWidget#themeRoles {{ background-color:{_PANEL_BG}; }}" + label_qss)
        grid = QGridLayout(holder)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(5)
        grid_row = 0
        column = 0
        group_shown = None
        for key, text, group, _backgrounds in theme.ROLES:
            if group != group_shown:
                if column:
                    grid_row += 1
                    column = 0
                heading = QLabel(group)
                heading.setStyleSheet(
                    f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold;"
                    f" color:{COLOR_MUTED_TEXT}; background:transparent; padding-top:4px; }}"
                )
                grid.addWidget(heading, grid_row, 0, 1, 4)
                grid_row += 1
                group_shown = group
            lbl = QLabel(text)
            lbl.setStyleSheet(label_qss)
            swatch = QPushButton()
            swatch.setFixedSize(96, 26)
            swatch.setCursor(Qt.PointingHandCursor)
            swatch.setToolTip(f"Change the {text.lower()} color")
            swatch.setAccessibleName(text)
            swatch.clicked.connect(lambda _checked=False, k=key: self._on_pick_color(k))
            self._swatches[key] = swatch
            grid.addWidget(lbl, grid_row, column * 2)
            grid.addWidget(swatch, grid_row, column * 2 + 1)
            column += 1
            if column == 2:
                column = 0
                grid_row += 1
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        scroll.setWidget(holder)
        right.addWidget(scroll, 1)
        middle.addLayout(right, 1)
        body.addLayout(middle, 1)

        # ── Bottom buttons ────────────────────────────────────────────────────
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        help_btn = make_button("Help", COLOR_BTN_HELP, 80)
        help_btn.clicked.connect(self._on_help)
        bottom.addWidget(help_btn)
        self.classic_btn = make_button("Restore Classic", COLOR_BTN_CLOSE, 120)
        connect_single(self.classic_btn, self._on_restore_classic)
        bottom.addWidget(self.classic_btn)
        bottom.addStretch()
        self.save_btn = make_button("Save Changes", COLOR_BTN_GREEN, 120)
        self.discard_btn = make_button("Discard Changes", COLOR_BTN_CLOSE, 130)
        connect_single(self.save_btn, self._on_save)
        connect_single(self.discard_btn, self._on_discard)
        bottom.addWidget(self.save_btn)
        bottom.addWidget(self.discard_btn)
        self.use_btn = make_button("Use This Theme", COLOR_BTN_BLUE, 130)
        connect_single(self.use_btn, self._on_use)
        bottom.addWidget(self.use_btn)
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.close)
        bottom.addWidget(close_btn)
        body.addLayout(bottom)

    # ── Data ───────────────────────────────────────────────────────────────────

    def _selected_uuid(self) -> str:
        """The theme CommStat will use the next time it starts."""
        return self.config.get_theme_uuid() or theme.CLASSIC_UUID

    def _load(self, select_uuid: str = "") -> None:
        self._themes = self.db.get_themes()
        selected = self._selected_uuid()
        if selected not in [t['uuid'] for t in self._themes]:
            selected = theme.CLASSIC_UUID
        self.list.blockSignals(True)
        self.list.clear()
        target_row = 0
        for i, t in enumerate(self._themes):
            text = t['name']
            if t['is_builtin']:
                text += "  (built-in)"
            if t['uuid'] == selected:
                text += "  - in use"
            item = QListWidgetItem(text)
            if t['uuid'] == selected:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            self.list.addItem(item)
            if t['uuid'] == select_uuid:
                target_row = i
        self.list.blockSignals(False)
        self.list.setCurrentRow(target_row)
        self._show_theme(self._themes[target_row])

    def _show_theme(self, t: Dict) -> None:
        self._current = t
        self._colors = theme.resolved(t['colors'])
        self._dirty = False
        self._refresh()

    def _refresh(self) -> None:
        t = self._current
        editable = not t['is_builtin']
        by = f"  by {t['author']}" if t['author'] else ""
        self.name_lbl.setText(t['name'] + by + ("  (unsaved changes)" if self._dirty else ""))
        self.preview.set_colors(self._colors)
        for key, swatch in self._swatches.items():
            color = self._colors[key]
            swatch.setEnabled(editable)
            swatch.setText(color)
            swatch.setStyleSheet(
                f"QPushButton {{ background-color:{color}; color:{_text_on(color)};"
                f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:3px;"
                f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
            )
        if editable:
            self.hint_lbl.setText("Click a color box to change it. The preview updates as you go.")
        else:
            self.hint_lbl.setText(
                f"<b><span style='color:{COLOR_NOTE_TEXT};'>Note:</span></b> Built-in themes"
                " cannot be changed. Click <b>New</b> to make a copy you can edit."
            )
        self.rename_btn.setEnabled(editable)
        self.delete_btn.setEnabled(editable)
        self.save_btn.setVisible(self._dirty)
        self.discard_btn.setVisible(self._dirty)

    def _on_row_changed(self, row: int) -> None:
        if row < 0 or row >= len(self._themes):
            return
        target = self._themes[row]
        if self._current is not None and target['uuid'] == self._current['uuid']:
            return
        if not self._leave_current():
            # Stay on the theme being edited.
            self.list.blockSignals(True)
            self.list.setCurrentRow(self._row_of(self._current['uuid']))
            self.list.blockSignals(False)
            return
        self._show_theme(target)

    def _row_of(self, theme_uuid: str) -> int:
        for i, t in enumerate(self._themes):
            if t['uuid'] == theme_uuid:
                return i
        return 0

    def _leave_current(self) -> bool:
        """With unsaved color changes, ask what to do. False means stay put."""
        if not self._dirty:
            return True
        if confirm(self, "Unsaved Changes",
                   f"Save your changes to \"{self._current['name']}\"?",
                   yes_label="Save", no_label="Discard", default_yes=True):
            return self._save_current()
        self._dirty = False
        return True

    def _names_in_use(self, except_uuid: str = "") -> List[str]:
        return [t['name'].lower() for t in self._themes if t['uuid'] != except_uuid]

    def _unique_name(self, name: str, except_uuid: str = "") -> str:
        taken = self._names_in_use(except_uuid)
        if name.lower() not in taken:
            return name
        n = 2
        while True:
            suffix = f" {n}"
            candidate = name[:theme.MAX_NAME_LENGTH - len(suffix)] + suffix
            if candidate.lower() not in taken:
                return candidate
            n += 1

    def _ask_name(self, title: str, default: str, except_uuid: str = "") -> Optional[str]:
        """Prompt for a theme name that no other theme uses. None if cancelled."""
        while True:
            name = prompt_text(self, title, "Theme name:", default=default,
                               max_len=theme.MAX_NAME_LENGTH)
            if name is None:
                return None
            name = theme.clean_name(name)
            if not name:
                continue
            if name.lower() in self._names_in_use(except_uuid):
                self._notice("Themes", f"A theme named \"{name}\" already exists. Choose another name.")
                default = name
                continue
            return name

    def _notice(self, title: str, text: str) -> None:
        from html import escape
        show_help_dialog(
            self, title,
            f'<div style="font-family: Roboto; font-size: 13px;"><p>{escape(text)}</p></div>',
            width=420, height=220,
        )

    def _callsign(self) -> str:
        try:
            return (self.db.get_user_settings()[0] or "").strip().upper()
        except Exception:
            return ""

    # ── Editing ────────────────────────────────────────────────────────────────

    def _on_pick_color(self, key: str) -> None:
        if self._current is None or self._current['is_builtin']:
            return
        picked = QColorDialog.getColor(
            QtGui.QColor(self._colors[key]), self, theme.ROLE_LABELS[key])
        if not picked.isValid():
            return
        color = picked.name().upper()
        if color == self._colors[key].upper():
            return
        self._colors[key] = color
        self._dirty = True
        self._refresh()

    def _contrast_ok(self, colors: Dict[str, str], action: str) -> bool:
        """Warn about hard-to-read text. True when fine or the user accepts it."""
        problems = theme.contrast_problems(colors)
        if not problems:
            return True
        lines = "\n".join(
            f"  {theme.ROLE_LABELS[fg]} on {theme.ROLE_LABELS[bg].lower()}  ({ratio:.1f} to 1)"
            for fg, bg, ratio in problems[:6]
        )
        more = f"\n  and {len(problems) - 6} more" if len(problems) > 6 else ""
        return confirm(
            self, "Hard-to-Read Colors",
            "Some text may be hard to read in this theme "
            f"(the target is {theme.MIN_TEXT_CONTRAST} to 1 or better):\n\n{lines}{more}\n\n"
            f"{action} anyway?",
            yes_label=f"{action} Anyway", no_label="Go Back",
        )

    def _save_current(self) -> bool:
        t = self._current
        if not self._contrast_ok(self._colors, "Save"):
            return False
        if not self.db.save_theme(t['uuid'], t['name'], t['author'], self._colors, t['source'] or "user"):
            self._notice("Themes", "The theme could not be saved.")
            return False
        self._dirty = False
        was_active = t['uuid'] == theme.ACTIVE_UUID
        self._load(select_uuid=t['uuid'])
        if was_active:
            self._offer_restart("Your changes are saved.")
        return True

    def _on_save(self) -> None:
        self._save_current()

    def _on_discard(self) -> None:
        self._show_theme(self._current)

    def _on_new(self) -> None:
        if not self._leave_current():
            return
        source = self._current
        name = self._ask_name("New Theme", self._unique_name(f"My {source['name']}"[:theme.MAX_NAME_LENGTH]))
        if name is None:
            return
        new_uuid = theme.new_uuid()
        if not self.db.save_theme(new_uuid, name, self._callsign(), theme.resolved(source['colors'])):
            self._notice("Themes", "The theme could not be created.")
            return
        self._load(select_uuid=new_uuid)

    def _on_rename(self) -> None:
        t = self._current
        if t is None or t['is_builtin'] or not self._leave_current():
            return
        name = self._ask_name("Rename Theme", t['name'], except_uuid=t['uuid'])
        if name is None or name == t['name']:
            return
        if not self.db.save_theme(t['uuid'], name, t['author'], t['colors'], t['source'] or "user"):
            self._notice("Themes", "The theme could not be renamed.")
            return
        self._load(select_uuid=t['uuid'])

    def _on_delete(self) -> None:
        t = self._current
        if t is None or t['is_builtin']:
            return
        if not confirm(self, "Delete Theme", f"Delete the theme \"{t['name']}\"?",
                       yes_label="Delete", no_label="Cancel"):
            return
        if not self.db.delete_theme(t['uuid']):
            self._notice("Themes", "The theme could not be deleted.")
            return
        self._dirty = False
        was_selected = t['uuid'] == self._selected_uuid()
        if was_selected:
            self.config.set_theme_uuid("")       # back to Classic at the next start
        self._load(select_uuid=theme.CLASSIC_UUID)
        if was_selected and t['uuid'] == theme.ACTIVE_UUID:
            self._offer_restart("That theme was in use. CommStat will use Classic.")

    # ── Import / export ────────────────────────────────────────────────────────

    def _on_import(self) -> None:
        if not self._leave_current():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Import Theme", "", _FILE_FILTER)
        if not path:
            return
        try:
            if os.path.getsize(path) > _MAX_THEME_FILE_BYTES:
                raise ValueError("This file is too large to be a CommStat theme.")
            with open(path, "r", encoding="utf-8") as f:
                data = theme.from_file_text(f.read())
        except (OSError, UnicodeDecodeError):
            self._notice("Import Theme", "The file could not be read.")
            return
        except ValueError as e:
            self._notice("Import Theme", str(e))
            return

        existing = next((t for t in self._themes if t['uuid'] == data['uuid']), None)
        if existing is not None and existing['is_builtin']:
            data['uuid'] = theme.new_uuid()      # never replaces a built-in theme
            existing = None
        if existing is not None:
            if not confirm(self, "Import Theme",
                           f"You already have this theme as \"{existing['name']}\".\n\n"
                           "Replace it with the imported one?",
                           yes_label="Replace", no_label="Cancel"):
                return
        name = self._unique_name(data['name'], except_uuid=data['uuid'])
        if not self._contrast_ok(data['colors'], "Import"):
            return
        if not self.db.save_theme(data['uuid'], name, data['author'], data['colors'], "imported"):
            self._notice("Import Theme", "The theme could not be saved.")
            return
        self._load(select_uuid=data['uuid'])
        if data['uuid'] == theme.ACTIVE_UUID:
            self._offer_restart("The theme in use was replaced.")

    def _on_export(self) -> None:
        t = self._current
        if t is None or not self._leave_current():
            return
        safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in t['name']).strip() or "theme"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Theme", safe + theme.THEME_FILE_EXTENSION, _FILE_FILTER)
        if not path:
            return
        if not path.lower().endswith(theme.THEME_FILE_EXTENSION):
            path += theme.THEME_FILE_EXTENSION
        text = theme.to_file_text(t['uuid'], t['name'], t['author'] or self._callsign(),
                                  theme.resolved(t['colors']))
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            self._notice("Export Theme", f"The file could not be written: {e}")
            return
        self._notice("Export Theme", f"Saved \"{t['name']}\" to {path}")

    # ── Choosing a theme ───────────────────────────────────────────────────────

    def _on_use(self) -> None:
        if self._current is None or not self._leave_current():
            return
        self._use(self._current)

    def _on_restore_classic(self) -> None:
        if not self._leave_current():
            return
        classic = self._themes[self._row_of(theme.CLASSIC_UUID)]
        self._use(classic)

    def _use(self, t: Dict) -> None:
        self.config.set_theme_uuid("" if t['uuid'] == theme.CLASSIC_UUID else t['uuid'])
        self._load(select_uuid=t['uuid'])
        if t['uuid'] == theme.ACTIVE_UUID:
            self._notice("Themes", f"\"{t['name']}\" is the theme already in use.")
            return
        self._offer_restart(f"\"{t['name']}\" is now your theme.")

    def _offer_restart(self, lead: str) -> None:
        """A theme is applied at startup: offer to close CommStat now."""
        main_window = self.parent()
        if confirm(
            self, "Themes",
            f"{lead}\n\nCommStat shows theme colors when it starts.\n\nClose CommStat now?",
            default_yes=True, on_top=True,
        ):
            self.accept()
            # Deferred so exec_() in MainWindow._on_themes unwinds first; close()
            # runs closeEvent() (saves state, disconnects).
            if main_window is not None:
                QTimer.singleShot(0, main_window.close)

    def _on_help(self) -> None:
        show_help_dialog(self, "Themes Help", _HELP_HTML, width=520)

    def reject(self) -> None:
        if self._leave_current():
            super().reject()

    def closeEvent(self, event) -> None:
        if self._leave_current():
            event.accept()
        else:
            event.ignore()
