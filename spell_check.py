# Copyright (c) 2025, 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
spell_check.py - Optional spell checking for free-text message boxes.

Underlines misspelled words in red and adds suggestions plus an
"Add to Dictionary" entry to the right-click menu. Words the user adds are
saved to spell_words.txt in the app directory.

PyEnchant is optional: when it (or the en_US dictionary) is missing,
attach_spell_check() does nothing and the box behaves as before.
"""

import os
import re
import weakref
from typing import List, Optional

from constants import COLOR_INPUT_BG, COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, COLOR_DISABLED_TEXT
from PyQt5 import QtGui, QtWidgets
from PyQt5.QtCore import Qt

try:
    import enchant
    _ENCHANT_AVAILABLE = True
except Exception:
    enchant = None
    _ENCHANT_AVAILABLE = False

_PWL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spell_words.txt")

# Alphanumeric tokens (with internal apostrophes). Tokens containing digits
# (callsigns, grids, times) and @GROUP names are never checked.
_TOKEN_RE = re.compile(r"@?[A-Za-z0-9]+(?:'[A-Za-z]+)*")

_MAX_SUGGESTIONS = 5

_MENU_STYLE = (
    f"QMenu {{ background-color: {COLOR_INPUT_BG}; color: {COLOR_INPUT_TEXT}; border: 1px solid {COLOR_INPUT_BORDER};"
    " font-family: Roboto; font-size: 13px; }"
    "QMenu::item { padding: 4px 20px 4px 12px; }"
    "QMenu::item:selected { background-color: #007bff; color: #ffffff; }"
    f"QMenu::item:disabled {{ color: {COLOR_DISABLED_TEXT}; }}"
    f"QMenu::separator {{ height: 1px; background: {COLOR_INPUT_BORDER}; margin: 4px 8px; }}"
)

_dict = None
_dict_failed = False
_highlighters: "weakref.WeakSet[SpellHighlighter]" = weakref.WeakSet()


def _get_dict():
    """Return the shared en_US dictionary (with personal word list), or None."""
    global _dict, _dict_failed
    if _dict is not None or _dict_failed or not _ENCHANT_AVAILABLE:
        return _dict
    try:
        try:
            if not os.path.exists(_PWL_PATH):
                with open(_PWL_PATH, "a", encoding="utf-8"):
                    pass
            _dict = enchant.DictWithPWL("en_US", _PWL_PATH)
        except Exception:
            # App dir not writable or PWL unusable: fall back to plain dict.
            _dict = enchant.Dict("en_US")
    except Exception:
        _dict_failed = True
        _dict = None
    return _dict


def _should_check(token: str) -> bool:
    if token.startswith("@") or len(token) < 2:
        return False
    return not any(c.isdigit() for c in token)


def _is_correct(d, word: str) -> bool:
    try:
        return d.check(word) or d.check(word.lower()) or d.check(word.capitalize())
    except Exception:
        return True


def _suggest(d, word: str) -> List[str]:
    try:
        suggestions = d.suggest(word.lower() if word.isupper() else word)
    except Exception:
        return []
    if word.isupper():
        suggestions = [s.upper() for s in suggestions]
    # De-duplicate while keeping order.
    seen = set()
    result = []
    for s in suggestions:
        if s not in seen:
            seen.add(s)
            result.append(s)
    return result[:_MAX_SUGGESTIONS]


class SpellHighlighter(QtGui.QSyntaxHighlighter):
    """Red squiggly underline under misspelled words."""

    def __init__(self, document: QtGui.QTextDocument, dictionary) -> None:
        super().__init__(document)
        self._dict = dictionary
        self._fmt = QtGui.QTextCharFormat()
        self._fmt.setUnderlineStyle(QtGui.QTextCharFormat.SpellCheckUnderline)
        self._fmt.setUnderlineColor(QtGui.QColor("#dc3545"))

    def highlightBlock(self, text: str) -> None:
        for m in _TOKEN_RE.finditer(text):
            word = m.group(0)
            if _should_check(word) and not _is_correct(self._dict, word):
                self.setFormat(m.start(), m.end() - m.start(), self._fmt)


def _token_at(edit: QtWidgets.QPlainTextEdit, pos) -> Optional[tuple]:
    """Return (word, absolute_start, absolute_end) for the token at a widget point."""
    cursor = edit.cursorForPosition(pos)
    block = cursor.block()
    col = cursor.positionInBlock()
    for m in _TOKEN_RE.finditer(block.text()):
        if m.start() <= col <= m.end():
            base = block.position()
            return m.group(0), base + m.start(), base + m.end()
    return None


def _replace_range(edit: QtWidgets.QPlainTextEdit, start: int, end: int, text: str) -> None:
    cursor = edit.textCursor()
    cursor.setPosition(start)
    cursor.setPosition(end, QtGui.QTextCursor.KeepAnchor)
    cursor.insertText(text)
    edit.setTextCursor(cursor)


def _add_word(word: str) -> None:
    d = _get_dict()
    if d is None:
        return
    try:
        d.add(word)
    except Exception:
        try:
            d.add_to_session(word)
        except Exception:
            return
    for h in list(_highlighters):
        h.rehighlight()


def _show_menu(edit: QtWidgets.QPlainTextEdit, pos) -> None:
    menu = edit.createStandardContextMenu()
    menu.setStyleSheet(_MENU_STYLE)
    d = _get_dict()
    hit = _token_at(edit, pos) if (d is not None and not edit.isReadOnly()) else None
    if hit is not None:
        word, start, end = hit
        if _should_check(word) and not _is_correct(d, word):
            first = menu.actions()[0] if menu.actions() else None
            suggestions = _suggest(d, word)
            if suggestions:
                for s in suggestions:
                    act = QtWidgets.QAction(s, menu)
                    f = act.font()
                    f.setBold(True)
                    act.setFont(f)
                    act.triggered.connect(
                        lambda _=False, s=s, a=start, b=end: _replace_range(edit, a, b, s)
                    )
                    menu.insertAction(first, act)
            else:
                none_act = QtWidgets.QAction("(no suggestions)", menu)
                none_act.setEnabled(False)
                menu.insertAction(first, none_act)
            add_act = QtWidgets.QAction("Add to Dictionary", menu)
            add_act.triggered.connect(lambda _=False, w=word: _add_word(w))
            menu.insertAction(first, add_act)
            if first is not None:
                menu.insertSeparator(first)
    menu.exec_(edit.mapToGlobal(pos))
    menu.deleteLater()


def attach_spell_check(edit: QtWidgets.QPlainTextEdit) -> None:
    """Enable spell checking on a QPlainTextEdit. No-op without PyEnchant."""
    d = _get_dict()
    if d is None:
        return
    highlighter = SpellHighlighter(edit.document(), d)
    _highlighters.add(highlighter)
    edit._spell_highlighter = highlighter  # keep a strong ref with the widget
    edit.setContextMenuPolicy(Qt.CustomContextMenu)
    edit.customContextMenuRequested.connect(lambda pos, e=edit: _show_menu(e, pos))
