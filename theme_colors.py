# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
theme_colors.py - Settings > Theme > Custom colors... window.

Lists every themed color (theme.PICKER_GROUPS) with a swatch. Clicking a swatch
opens Qt's color chooser (Qt's own, not the operating system's, so it looks the
same on Windows, macOS and Linux). Fixed colors that carry meaning - StatRep
status, alerts, action buttons, how a message arrived - are never listed.

Saving writes the colors to [THEMECOLORS] in config.ini; the caller then sets
the Theme to Custom. Like the other themes, it shows after a restart:
"Save and Restart" sets restart_requested so the caller restarts CommStat.
"""

from PyQt5 import QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QColorDialog, QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

import theme
from constants import COLOR_BTN_BLUE, COLOR_BTN_CLOSE, COLOR_BTN_GRAY, COLOR_BTN_GREEN
from theme import color as _c
from ui_helpers import (
    apply_standard_dialog_chrome, confirm, label_font, make_button, make_title_strip,
    mono_font, show_error,
)

# label of every color name, for the readability warning
_LABELS = {name: label for _group, rows in theme.PICKER_GROUPS for name, label in rows}


def _to_qcolor(value: str) -> QtGui.QColor:
    rgb = theme.to_rgb(value) or (255, 255, 255)
    qcolor = QtGui.QColor(*rgb)
    if value.strip().startswith("rgba"):
        alpha = float(value.strip()[:-1].split(",")[-1])
        qcolor.setAlphaF(alpha)
    return qcolor


def _from_qcolor(qcolor: QtGui.QColor, with_alpha: bool) -> str:
    if with_alpha and qcolor.alpha() < 255:
        return (f"rgba({qcolor.red()},{qcolor.green()},{qcolor.blue()},"
                f"{round(qcolor.alphaF(), 2)})")
    return qcolor.name().upper()


class CustomColorsDialog(QDialog):
    """Pick the colors for the Custom theme. exec_() returns Accepted once saved."""

    def __init__(self, parent=None):
        super().__init__(parent)
        apply_standard_dialog_chrome(self, "Custom Colors")
        self.setMinimumSize(560, 560)
        self.resize(600, 720)
        self.setStyleSheet(
            f"QDialog {{ background-color:{_c('module_background')}; }}"
            f"QLabel {{ color:{_c('module_foreground')}; }}"
            f"QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; border:none; }}"
        )

        if theme.is_custom() or theme.saved_custom()[1]:
            self._base, saved = theme.saved_custom()
        else:
            self._base, saved = theme.mode(), {}
        self._colors = theme.base_colors(self._base)
        self._colors.update(saved)
        self._opened_with = (self._base, dict(self._colors))
        self._swatches = {}   # name -> (button, code label)
        self.restart_requested = False   # True when closed with "Save and Restart"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)
        layout.addWidget(make_title_strip("Custom Colors"))

        intro = QLabel(
            "Click a color to change it. Status, alert, message-type and button "
            "colors keep their meaning and are not listed. Saved colors show "
            "after CommStat restarts.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(4, 0, 12, 0)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(4)
        grid.setColumnStretch(0, 1)
        row = 0
        for group, rows in theme.PICKER_GROUPS:
            heading = QLabel(group)
            heading.setFont(label_font())
            heading.setStyleSheet("font-size:14px; padding-top:8px;")
            grid.addWidget(heading, row, 0, 1, 3)
            row += 1
            for name, label in rows:
                grid.addWidget(QLabel(label), row, 0)
                swatch = QPushButton()
                swatch.setFixedSize(64, 22)
                swatch.setCursor(Qt.PointingHandCursor)
                swatch.setToolTip(f"Change: {label}")
                swatch.clicked.connect(lambda _checked, n=name: self._pick(n))
                grid.addWidget(swatch, row, 1)
                code = QLabel()
                code.setFont(mono_font())
                code.setMinimumWidth(150)
                grid.addWidget(code, row, 2)
                self._swatches[name] = (swatch, code)
                row += 1
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        layout.addWidget(scroll, 1)

        self._base_label = QLabel()
        layout.addWidget(self._base_label)

        starts = QHBoxLayout()
        starts.setSpacing(8)
        for text, base in (("Start from Light", "light"), ("Start from Dark", "dark")):
            btn = make_button(text, COLOR_BTN_BLUE, 140)
            btn.clicked.connect(lambda _checked, b=base: self._start_from(b))
            starts.addWidget(btn)
        reset = make_button("Undo Changes", COLOR_BTN_GRAY, 120)
        reset.setToolTip("Go back to the colors this window opened with")
        reset.clicked.connect(self._undo)
        starts.addWidget(reset)
        starts.addStretch()
        layout.addLayout(starts)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch()
        save = make_button("Save", COLOR_BTN_GREEN, 90)
        save.setToolTip("Save; the colors show the next time CommStat starts")
        save.clicked.connect(lambda: self._save(restart=False))
        save_restart = make_button("Save and Restart", COLOR_BTN_GREEN, 150)
        save_restart.setToolTip("Save, then close CommStat and start it again "
                                "with the new colors (JS8Call reconnects)")
        save_restart.clicked.connect(lambda: self._save(restart=True))
        cancel = make_button("Cancel", COLOR_BTN_CLOSE, 90)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(save)
        buttons.addWidget(save_restart)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        self._refresh()

    # -- showing ---------------------------------------------------------------

    def _refresh(self) -> None:
        for name, (swatch, code) in self._swatches.items():
            value = self._colors[name]
            swatch.setStyleSheet(
                f"QPushButton {{ background-color:{value}; border:1px solid {_c('panel_border')};"
                f" border-radius:3px; }}")
            code.setText(value.upper() if value.startswith("#") else value)
        self._base_label.setText(
            f"Built on the {self._base.capitalize()} colors; colors not changed here follow them.")

    # -- actions ---------------------------------------------------------------

    def _pick(self, name: str) -> None:
        current = self._colors[name]
        with_alpha = current.startswith("rgba")
        dialog = QColorDialog(_to_qcolor(current), self)
        dialog.setWindowTitle(_LABELS.get(name, name))
        dialog.setOption(QColorDialog.DontUseNativeDialog, True)   # same on every OS
        dialog.setOption(QColorDialog.ShowAlphaChannel, with_alpha)
        dialog.setCurrentColor(_to_qcolor(current))   # setting options can reset it
        if dialog.exec_() == QDialog.Accepted and dialog.selectedColor().isValid():
            self._colors[name] = _from_qcolor(dialog.selectedColor(), with_alpha)
            self._refresh()

    def _start_from(self, base: str) -> None:
        if not confirm(self, "Custom Colors",
                       f"Replace every color in this window with the {base.capitalize()} colors?"):
            return
        self._base = base
        self._colors = theme.base_colors(base)
        self._refresh()

    def _undo(self) -> None:
        self._base, colors = self._opened_with
        self._colors = dict(colors)
        self._refresh()

    def _save(self, restart: bool = False) -> None:
        close = theme.hard_to_read(self._colors)
        if close:
            lines = "\n".join(f"  • {_LABELS.get(fg, fg)} on {_LABELS.get(bg, bg)}"
                              for fg, bg, _ratio in close)
            if not confirm(self, "Custom Colors",
                           "This text may be hard to read, because its color is close "
                           f"to its background:\n\n{lines}\n\nSave anyway?",
                           yes_label="Save Anyway", no_label="Go Back"):
                return
        if not theme.save_custom(self._base, self._colors):
            show_error(self, "The custom colors could not be saved to config.ini.")
            return
        self.restart_requested = restart
        self.accept()
