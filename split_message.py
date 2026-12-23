# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
# AI Assistance: Claude (Anthropic), ChatGPT (OpenAI)
"""
split_message.py - The OTA / OTI message fields shared by the Status Report,
Group Message and Incident dialogs.

OTA (Over the Air) is the short text JS8Call transmits. OTI (Over the Internet)
is the full text sent to the CommStat server. Which fields are shown depends on
the rig and the delivery method; a hidden field keeps its text.

Text typed in the OTA field is copied to the start of the OTI field, where the
user can add to it. See _copy_ota_to_oti for when the copy stops.

The Split Mode checkbox above the fields starts checked each time a dialog
opens. Unchecked, only one Message field is shown, and its full text goes both
by radio and by Internet.
"""

from typing import Callable

from PyQt5 import QtGui
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QCheckBox, QGridLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from constants import (
    COLOR_BTN_GREEN, COLOR_BTN_RED, COLOR_COUNTER_TEXT, COLOR_DISABLED_BG, COLOR_DISABLED_TEXT,
    COLOR_INPUT_BG, COLOR_INPUT_BORDER, COLOR_INPUT_TEXT,
    DEFAULT_COLORS, FONT_MONO_STACK, FONT_ROBOTO_STACK, INTERNET_RIG, MESSAGE_QUOTE_SEPARATOR,
)
from spell_check import attach_spell_check

OTA_MAX = 500
OTI_MAX = 1500
DELIVERY_LIMITED = "Limited Reach"

_OTA_HEIGHT = 76   # three lines of text
_LABEL_FG = DEFAULT_COLORS.get("module_foreground", "#000000")

# Same wording in the help popup of all three dialogs.
HELP_HTML = f"""
<h3 style="color:#555555;">OTA and OTI</h3>
<p><b>OTA (Over the Air)</b> is the short text sent by radio, up to {OTA_MAX}
characters. <b>OTI (Over the Internet)</b> is the full text sent to the CommStat
server, up to {OTI_MAX} characters. A line break counts as 2 characters.</p>
<p>What you type in OTA is copied to OTI. Start a new line in OTI to add the
details. A station that copied your OTA text by radio gets the full OTI text
when it next hears from the server.</p>
<ul>
<li><b>Maximum Reach</b> &mdash; OTA by radio and OTI by Internet</li>
<li><b>Limited Reach</b> &mdash; OTA by radio only</li>
<li><b>INTERNET ONLY</b> &mdash; OTI by Internet only</li>
</ul>
<p>To send one full message by radio and by Internet instead, uncheck
<b>Split Mode</b>. One Message field is shown, up to {OTI_MAX} characters. A long
message takes longer to send by radio. Split Mode is checked again the next time
the window opens.</p>
"""


def fit_text(text: str, limit: int, clean: Callable[[str], str], suffix: str = "") -> str:
    """text + suffix, with text shortened (at a word when possible) so that the
    cleaned result is at most *limit* characters."""
    if len(clean(text + suffix)) <= limit:
        return text + suffix
    cut = text[:limit]
    while cut and len(clean(cut + suffix)) > limit:
        cut = cut[:-1]
    if not text[len(cut)].isspace():        # cut in the middle of a word
        words = cut.rsplit(None, 1)
        if len(words) == 2:
            cut = words[0]
    return cut.rstrip() + suffix


class _Field(QWidget):
    """One labeled text box with a live "N of MAX" counter and a hard limit.

    The limit is measured on the cleaned text (a line break is sent as "||"),
    which is what is transmitted and stored."""

    def __init__(self, label: str, limit: int, height: int, clean: Callable[[str], str]):
        super().__init__()
        self.limit = limit
        self._clean = clean

        self.name = name = QLabel(label)
        name.setStyleSheet(
            f"QLabel {{ color:{_LABEL_FG}; background-color:transparent;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold; }}"
        )
        self.counter = QLabel()

        self.edit = QPlainTextEdit()
        attach_spell_check(self.edit)
        self.edit.setFixedHeight(height)
        self.edit.setStyleSheet(
            f"QPlainTextEdit {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:2px 4px;"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        )

        # Three equal columns, so a widget put in the middle one (the Split Mode
        # checkbox, see SplitMessageEditor.set_center) is centered over the box.
        self.header = header = QGridLayout()
        header.setContentsMargins(0, 0, 0, 0)
        # The labels fill their columns (no alignment flag): with one, the grid
        # keeps the counter at its first width and clips "N of MAX" as N grows.
        self.counter.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        header.addWidget(name, 0, 0)
        header.addWidget(self.counter, 0, 2)
        for col in range(3):
            header.setColumnStretch(col, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(header)
        layout.addWidget(self.edit)

        self.enforce_limit()

    def text(self) -> str:
        return self.edit.toPlainText()

    def set_text(self, text: str) -> None:
        """Replace the text without emitting textChanged."""
        self.edit.blockSignals(True)
        self.edit.setPlainText(text)
        self.edit.blockSignals(False)
        self.enforce_limit()

    def enforce_limit(self) -> None:
        """Cut the text at the limit and refresh the counter."""
        raw = self.text()
        count = len(self._clean(raw))
        if count > self.limit:
            pos = self.edit.textCursor().position()
            raw = raw[:self.limit]   # first, so a large paste is not cut one character at a time
            while raw and len(self._clean(raw)) > self.limit:
                raw = raw[:-1]
            count = len(self._clean(raw))
            self.edit.blockSignals(True)
            self.edit.setPlainText(raw)
            self.edit.blockSignals(False)
            cursor = self.edit.textCursor()
            cursor.setPosition(min(pos, len(raw)))
            self.edit.setTextCursor(cursor)
        color = COLOR_BTN_RED if count >= self.limit else COLOR_COUNTER_TEXT
        self.counter.setText(f"{count} of {self.limit}")
        self.counter.setStyleSheet(
            f"QLabel {{ color:{color}; background-color:transparent;"
            f" font-family:{FONT_MONO_STACK}; font-size:13px; }}"
        )


class SplitMessageEditor(QWidget):
    """The OTA and OTI fields of a transmit dialog.

    clean: the dialog's function that turns typed text into transmit text.
    oti_height: height of the OTI box in pixels.
    hint: placeholder text for both boxes.

    split_changed is emitted when the Split Mode checkbox is toggled; the dialog
    then calls update_fields() again to show the right fields and fit itself."""

    split_changed = pyqtSignal()

    def __init__(self, clean: Callable[[str], str], oti_height: int = 160, hint: str = ""):
        super().__init__()
        self._clean = clean
        self._split = True
        self._auto_text = ""   # last text put in by auto_fill()
        self._copied = ""      # OTA text the OTI field was last given

        self._ota = _Field("OTA (Over the Air)", OTA_MAX, _OTA_HEIGHT, clean)
        self._oti = _Field("OTI (Over the Internet)", OTI_MAX, oti_height, clean)

        self.split_check = QCheckBox("Split Mode")
        self.split_check.setChecked(True)
        self.split_check.setToolTip("Uncheck to send one full message by radio and by Internet")
        # Indicator drawn explicitly, as in ui_helpers.make_checkbox_cell: the
        # Fusion style (Linux default) draws no box for an unchecked box otherwise.
        self.split_check.setStyleSheet(
            f"QCheckBox {{ color:{_LABEL_FG}; background-color:transparent;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold; spacing:6px; }}"
            f"QCheckBox::indicator {{ width:16px; height:16px; background-color:{COLOR_INPUT_BG};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:3px; }}"
            f"QCheckBox::indicator:checked {{ background-color:{COLOR_BTN_GREEN};"
            f" border:1px solid {COLOR_BTN_GREEN}; }}"
            f"QCheckBox::indicator:disabled {{ background-color:{COLOR_DISABLED_BG};"
            f" border:1px solid {COLOR_INPUT_BORDER}; }}"
            f"QCheckBox::indicator:checked:disabled {{ background-color:{COLOR_DISABLED_TEXT};"
            f" border:1px solid {COLOR_DISABLED_TEXT}; }}"
        )
        self.split_check.toggled.connect(self._on_split_toggled)
        self.ota_edit = self._ota.edit
        self.oti_edit = self._oti.edit
        if hint:
            self.ota_edit.setPlaceholderText(hint)
            self.oti_edit.setPlaceholderText(hint)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._ota)
        layout.addWidget(self._oti)

        self.ota_edit.textChanged.connect(self._on_ota_changed)
        self.oti_edit.textChanged.connect(self._oti.enforce_limit)

    # ── Which fields are shown ────────────────────────────────────────────────

    def update_fields(self, rig_name: str, delivery: str) -> int:
        """Show the fields that will be sent; returns the height this widget now needs.
        With Split Mode off only the Message (OTI) field is shown. The Split Mode
        checkbox is hidden for INTERNET ONLY, which sends no radio text."""
        internet_only = rig_name == INTERNET_RIG
        self._ota.setVisible(self._split and not internet_only)
        self._oti.setVisible(not self._split or internet_only or delivery != DELIVERY_LIMITED)
        # The checkbox sits centered in the header of the top box shown.
        top = self._oti if self._ota.isHidden() else self._ota
        top.header.addWidget(self.split_check, 0, 1, Qt.AlignCenter)
        self.split_check.setVisible(not internet_only)
        self.layout().invalidate()
        return self.layout().sizeHint().height()

    def visible_fields(self) -> list:
        """[(name, text box, cleaned text)] for each field that will be sent;
        name is "OTA message", "OTI message", or "Message" with Split Mode off."""
        if not self._split:
            return [("Message", self.oti_edit, self._cleaned(self._oti))]
        return [
            (name, field.edit, self._cleaned(field))
            for name, field in (("OTA message", self._ota), ("OTI message", self._oti))
            if not field.isHidden()
        ]

    def _on_split_toggled(self, checked: bool) -> None:
        self._split = checked
        self._oti.name.setText("OTI (Over the Internet)" if checked else "Message")
        self.split_changed.emit()

    # ── Text to send and store ────────────────────────────────────────────────

    def _cleaned(self, field: _Field) -> str:
        return self._clean(field.text().strip()).strip()

    def ota_text(self) -> str:
        """Cleaned text for JS8Call: the full Message when Split Mode is off."""
        return self._cleaned(self._ota if self._split else self._oti)

    def oti_text(self) -> str:
        """Cleaned text for the CommStat server."""
        return self._cleaned(self._oti)

    def record_text(self) -> str:
        """Cleaned text for our own database: the fullest version being sent."""
        return self.oti_text() if not self._split or not self._oti.isHidden() else self.ota_text()

    # ── Filling the fields ────────────────────────────────────────────────────

    def set_texts(self, ota: str, oti: str) -> None:
        self._ota.set_text(ota)
        self._oti.set_text(oti)
        self._copied = self._ota.text()

    def load(self, text: str) -> None:
        """Fill both fields from one stored text (a saved draft, a quoted reply...):
        OTI gets all of it, OTA its first paragraph. A quoted reply starts with
        blank lines, so its OTA starts empty."""
        first_paragraph = text.split("\n\n", 1)[0]
        self.set_texts(fit_text(first_paragraph, OTA_MAX, self._clean), text)

    def load_forward(self, original: str, suffix: str) -> None:
        """Fill both fields with *original* + *suffix*, shortening only the original."""
        original = original.rstrip()
        if not original:
            suffix = suffix.lstrip(" -")
        self.set_texts(fit_text(original, OTA_MAX, self._clean, suffix),
                       fit_text(original, OTI_MAX, self._clean, suffix))

    def auto_fill(self, text: str) -> None:
        """Put a default in both fields, unless the user has changed either one."""
        untouched = ("", self._auto_text)
        if self._ota.text().strip() in untouched and self._oti.text().strip() in untouched:
            self._auto_text = text
            self.set_texts(text, text)

    def insert_at_end(self, text: str) -> None:
        """Append to the OTA field (which copies to OTI), or to OTI when OTA is hidden."""
        edit = self.oti_edit if self._ota.isHidden() else self.ota_edit
        edit.moveCursor(QtGui.QTextCursor.End)
        edit.insertPlainText(text)

    def set_read_only(self, read_only: bool) -> None:
        self.ota_edit.setReadOnly(read_only)
        self.oti_edit.setReadOnly(read_only)

    # ── OTA -> OTI copy ───────────────────────────────────────────────────────

    def _on_ota_changed(self) -> None:
        self._ota.enforce_limit()
        self._copy_ota_to_oti()

    def _copy_ota_to_oti(self) -> None:
        """Replace the OTA text at the start of the OTI field with the new one.

        Only done while the OTI is blank, equals the OTA, or is the OTA followed
        by a new line. Otherwise the user has rewritten it and it is left alone.
        Also skipped when it would push the user's own text past the limit;
        quoted text in a reply may be cut instead."""
        ota, oti = self._ota.text(), self._oti.text()
        if not oti.strip() and "\n" not in oti:
            rest = ""
        elif oti == self._copied or oti.startswith(self._copied + "\n"):
            rest = oti[len(self._copied):]
        else:
            return
        is_quote = rest.lstrip("\n").startswith(MESSAGE_QUOTE_SEPARATOR)
        if len(self._clean(ota + rest)) > OTI_MAX and not is_quote:
            return
        self._oti.set_text(ota + rest)
        self._copied = ota
