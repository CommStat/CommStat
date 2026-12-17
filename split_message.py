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
"""

from typing import Callable

from PyQt5 import QtGui
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from constants import (
    COLOR_BTN_RED, COLOR_COUNTER_TEXT, COLOR_INPUT_BG, COLOR_INPUT_BORDER, COLOR_INPUT_TEXT,
    DEFAULT_COLORS, FONT_MONO_STACK, FONT_ROBOTO_STACK, INTERNET_RIG, MESSAGE_QUOTE_SEPARATOR,
)
from spell_check import attach_spell_check

OTA_MAX = 150
OTI_MAX = 1500
DELIVERY_LIMITED = "Limited Reach"

_OTA_HEIGHT = 58   # two lines of text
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

        name = QLabel(label)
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

        header = QHBoxLayout()
        header.addWidget(name)
        header.addStretch()
        header.addWidget(self.counter)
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
    hint: placeholder text for both boxes."""

    def __init__(self, clean: Callable[[str], str], oti_height: int = 160, hint: str = ""):
        super().__init__()
        self._clean = clean
        self._auto_text = ""   # last text put in by auto_fill()
        self._copied = ""      # OTA text the OTI field was last given

        self._ota = _Field("OTA (Over the Air)", OTA_MAX, _OTA_HEIGHT, clean)
        self._oti = _Field("OTI (Over the Internet)", OTI_MAX, oti_height, clean)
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
        """Show the fields that will be sent; returns the height this widget now needs."""
        internet_only = rig_name == INTERNET_RIG
        self._ota.setVisible(not internet_only)
        self._oti.setVisible(internet_only or delivery != DELIVERY_LIMITED)
        self.layout().invalidate()
        return self.layout().sizeHint().height()

    def visible_fields(self) -> list:
        """[(name, text box, cleaned text)] for each field that will be sent."""
        return [
            (name, field.edit, self._cleaned(field))
            for name, field in (("OTA", self._ota), ("OTI", self._oti))
            if not field.isHidden()
        ]

    # ── Text to send and store ────────────────────────────────────────────────

    def _cleaned(self, field: _Field) -> str:
        return self._clean(field.text().strip()).strip()

    def ota_text(self) -> str:
        """Cleaned text for JS8Call."""
        return self._cleaned(self._ota)

    def oti_text(self) -> str:
        """Cleaned text for the CommStat server."""
        return self._cleaned(self._oti)

    def record_text(self) -> str:
        """Cleaned text for our own database: the fullest version being sent."""
        return self.ota_text() if self._oti.isHidden() else self.oti_text()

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
