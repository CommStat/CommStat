# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
news_alerts.py - News Feed Key Words and the News Feed Alert popup.

find_matches() looks for the user's key words in the headlines of the current
news feed. NewsKeywordsDialog (Settings > News Feed Key Words) edits the list,
which is kept in config.ini. NewsAlertDialog is the popup that lists the
matching headlines; clicking one opens its story in the web browser.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

from help_center import bind_context_help, make_context_help_button
from PyQt5 import QtGui
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QAbstractItemView, QListWidget, QListWidgetItem,
)

from constants import (
    DEFAULT_COLORS, COLOR_BTN_BLUE, COLOR_BTN_CLOSE, COLOR_BTN_GREEN, COLOR_BTN_RED,
    COLOR_INPUT_BORDER, COLOR_NOTE_TEXT, COLOR_SELECTION_BG, COLOR_SELECTION_FG,
)
from ui_helpers import (
    accept_and_restore_foreground, apply_standard_dialog_chrome, button_qss, confirm,
    get_foreground_window, make_button, make_input, make_title_strip,
    open_external_url, show_info, DIALOG_TABLE_QSS,
)

# ── Constants ──────────────────────────────────────────────────────────────────

_PANEL_BG = DEFAULT_COLORS.get("module_background", "#DDDDDD")
_PANEL_FG = DEFAULT_COLORS.get("module_foreground", "#000000")
_DATA_BG  = DEFAULT_COLORS.get("data_background",   "#FFFFFF")
_DATA_FG  = DEFAULT_COLORS.get("data_foreground",   "#000000")

_KEYWORDS_TITLE = "News Feed Key Words"
_ALERT_TITLE    = "News Feed Alert"
_MAX_KEYWORD_LEN = 40

# One matching story: (headline, web address, key word)
Story = Tuple[str, str, str]

# The " - 14:05 UTC" that RSSFetcher adds to the end of a headline
_TIME_SUFFIX = re.compile(r" - \d{2}:\d{2} UTC$")


# ── Matching ───────────────────────────────────────────────────────────────────

def _keyword_pattern(keyword: str) -> "re.Pattern":
    """Matches *keyword* as whole words, in any case, with any spacing."""
    words = [re.escape(w) for w in keyword.replace("’", "'").split()]
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)", re.IGNORECASE)


def find_matches(headlines: List[str], links: Dict[str, str],
                 keywords: List[str], seen: Set[str]) -> List[Story]:
    """The stories that contain a key word and have not been reported before.

    Their titles are added to *seen*, so each story is reported only once.
    Headlines without a link (such as "Unable to fetch news...") are skipped."""
    patterns = [(k, _keyword_pattern(k)) for k in keywords if k.strip()]
    stories = []
    for headline in headlines:
        url = links.get(headline, "")
        title = _TIME_SUFFIX.sub("", headline)
        if not url or title in seen:
            continue
        text = title.replace("’", "'")
        keyword = next((k for k, pattern in patterns if pattern.search(text)), None)
        if keyword is not None:
            seen.add(title)
            stories.append((headline, url, keyword))
    return stories


# ── Dialog: News Feed Key Words ────────────────────────────────────────────────

class NewsKeywordsDialog(QDialog):
    """Add, edit and delete the key words watched for in the news feed, with
    inline row editing, and turn the search on or off. Every change is saved
    right away."""

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self._keywords: List[str] = config.get_news_keywords()
        self._edit_row: int = -1          # row being edited, -1 = none
        self._adding: bool = False
        self._input: Optional[QLineEdit] = None

        apply_standard_dialog_chrome(self, _KEYWORDS_TITLE, 620, 420)
        self._setup_ui()
        self._show_enabled()
        self._load()

    def _setup_ui(self) -> None:
        self.setStyleSheet(
            f"QDialog {{ background-color:{_PANEL_BG}; color:{_PANEL_FG}; }}"
            f"QLabel {{ font-size:13px; color:{_PANEL_FG}; }}"
        )
        body = QVBoxLayout(self)
        body.setContentsMargins(15, 15, 15, 15)
        body.setSpacing(10)
        bind_context_help(self, "settings.news-keywords")
        body.addWidget(make_title_strip(_KEYWORDS_TITLE))

        self.table = QTableWidget(0, 1)
        self.table.setHorizontalHeaderLabels(["Key Word or Phrase"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setTabKeyNavigation(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setStyleSheet(DIALOG_TABLE_QSS)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(self._on_edit)
        body.addWidget(self.table)

        note = QLabel(
            f"<b><span style='color:{COLOR_NOTE_TEXT}'>Note:</span></b>"
            " An alert appears when a headline in the selected news feed contains one"
            " of these. Only whole words match: <b>war</b> does not match"
            " <b>warning</b>. Upper and lower case are the same."
        )
        note.setWordWrap(True)
        note.setStyleSheet(f"QLabel {{ font-family:Roboto; font-size:13px; color:{_PANEL_FG}; }}")
        body.addWidget(note)

        self.btn_add    = make_button("Add",    COLOR_BTN_GREEN, 80)
        self.btn_edit   = make_button("Edit",   COLOR_BTN_BLUE,  80)
        self.btn_delete = make_button("Delete", COLOR_BTN_RED,   80)
        self.btn_save   = make_button("Save",   COLOR_BTN_GREEN, 80)
        self.btn_cancel = make_button("Cancel", COLOR_BTN_CLOSE, 80)
        self.btn_enabled = make_button("Enabled", COLOR_BTN_GREEN, 100)
        self.btn_close  = make_button("Close",  COLOR_BTN_CLOSE, 80)
        # Enter in the input saves; no button may take it as the dialog's default.
        for button in (self.btn_add, self.btn_edit, self.btn_delete, self.btn_save,
                       self.btn_cancel, self.btn_enabled, self.btn_close):
            button.setAutoDefault(False)

        self.btn_add.clicked.connect(self._on_add)
        self.btn_edit.clicked.connect(self._on_edit)
        self.btn_delete.clicked.connect(self._on_delete)
        self.btn_save.clicked.connect(self._on_save)
        self.btn_cancel.clicked.connect(self._load)
        self.btn_enabled.clicked.connect(self._on_toggle_enabled)
        self.btn_close.clicked.connect(self.accept)

        btn_row = QHBoxLayout()
        self.btn_help = make_context_help_button(self, "settings.news-keywords", "News Feed Key Words")
        btn_row.addWidget(self.btn_help)
        btn_row.setSpacing(8)
        for button in (self.btn_add, self.btn_edit, self.btn_delete,
                       self.btn_save, self.btn_cancel, self.btn_enabled):
            btn_row.addWidget(button)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_close)
        body.addLayout(btn_row)

    def _load(self) -> None:
        """Show the saved key words and leave edit mode."""
        self._edit_row = -1
        self._input = None
        self.table.setRowCount(0)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        for keyword in self._keywords:
            row = self.table.rowCount()
            self.table.insertRow(row)
            item = QTableWidgetItem(keyword)
            item.setFont(QtGui.QFont("Kode Mono"))
            self.table.setItem(row, 0, item)
        self._update_buttons()

    def _update_buttons(self) -> None:
        editing = self._edit_row >= 0
        has_selection = bool(self.table.selectedItems())
        for button in (self.btn_add, self.btn_edit, self.btn_delete):
            button.setVisible(not editing)
        for button in (self.btn_save, self.btn_cancel):
            button.setVisible(editing)
        self.btn_edit.setEnabled(has_selection)
        self.btn_delete.setEnabled(has_selection)
        self.btn_close.setEnabled(not editing)

    def _show_enabled(self) -> None:
        """Show on the button whether the news feed is being searched."""
        enabled = self.config.get_news_keywords_enabled()
        self.btn_enabled.setText("Enabled" if enabled else "Disabled")
        self.btn_enabled.setStyleSheet(button_qss(COLOR_BTN_GREEN if enabled else COLOR_BTN_RED))

    def _on_toggle_enabled(self) -> None:
        self.config.set_news_keywords_enabled(not self.config.get_news_keywords_enabled())
        self._show_enabled()

    def _start_edit(self, row: int, adding: bool) -> None:
        self._edit_row = row
        self._adding = adding
        self._input = make_input(
            placeholder=f"Key word or phrase (max {_MAX_KEYWORD_LEN} chars)",
            default="" if adding else self._keywords[row],
            max_len=_MAX_KEYWORD_LEN,
        )
        self._input.returnPressed.connect(self._on_save)
        self.table.setRowHeight(row, 42)
        self.table.setCellWidget(row, 0, self._input)
        if adding:
            self.table.scrollToBottom()
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self._update_buttons()
        self._input.setFocus()

    def _on_add(self) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self._start_edit(row, adding=True)

    def _on_edit(self) -> None:
        row = self.table.currentRow()
        if self._edit_row < 0 and row >= 0:
            self._start_edit(row, adding=False)

    def _on_save(self) -> None:
        if self._input is None:
            return
        keyword = " ".join(self._input.text().split())
        others = [k.lower() for i, k in enumerate(self._keywords)
                  if self._adding or i != self._edit_row]
        problem = ""
        if not re.search(r"\w", keyword):
            problem = "Please type a key word or phrase."
        elif "," in keyword:
            problem = "A key word cannot contain a comma. Add each key word on its own row."
        elif keyword.lower() in others:
            problem = f"'{keyword}' is already in the list."
        if problem:
            show_info(self, problem, _KEYWORDS_TITLE)
            self._input.setFocus()
            return
        if self._adding:
            self._keywords.append(keyword)
        else:
            self._keywords[self._edit_row] = keyword
        self._store()

    def _on_delete(self) -> None:
        row = self.table.currentRow()
        if self._edit_row >= 0 or row < 0:
            return
        if confirm(self, "Delete Key Word", f"Delete key word '{self._keywords[row]}'?",
                   no_label="Cancel"):
            del self._keywords[row]
            self._store()

    def _store(self) -> None:
        self.config.set_news_keywords(self._keywords)
        self._load()

    def reject(self) -> None:
        """Esc while editing a row cancels the edit instead of closing the window."""
        if self._edit_row >= 0:
            self._load()
        else:
            super().reject()


# ── Dialog: News Feed Alert popup ──────────────────────────────────────────────

class _AlertBanner(QLabel):
    """The middle of a picture across the full width, with the title centered on it.
    The height is fixed; the picture and the title follow the width."""

    def __init__(self, image: str, title: str, height: int):
        super().__init__()
        self.setFixedHeight(height)
        self.setStyleSheet("QLabel { background-color:#000000; border:none; }")
        self._picture = QPixmap(image)
        self._scaled = QPixmap()
        self._title = QLabel(title, self)
        self._title.setAlignment(Qt.AlignCenter)
        self._title.setFont(QtGui.QFont("Roboto Slab", -1, QtGui.QFont.Black))
        self._title.setStyleSheet(
            "QLabel { background-color: rgba(0, 0, 0, 170); color: #FFFFFF;"
            " font-family:'Roboto Slab'; font-size: 18px; font-weight:900; }"
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._picture.isNull():
            self._scaled = self._picture.scaledToWidth(self.width(), Qt.SmoothTransformation)
        self._title.setGeometry(self.width() // 4, (self.height() - 50) // 2, self.width() // 2, 50)

    def paintEvent(self, event) -> None:
        # Painted here, not with setPixmap(), which would stop the popup from getting narrower.
        super().paintEvent(event)
        if not self._scaled.isNull():
            painter = QtGui.QPainter(self)
            painter.drawPixmap(0, min(0, (self.height() - self._scaled.height()) // 2), self._scaled)
            painter.end()


class NewsAlertDialog(QDialog):
    """Popup listing the headlines that contain a key word. Clicking a headline
    opens its story; the popup stays open so the others can be read too. It opens
    at its smallest size and can be made larger."""

    _BG_IMAGE = "00-news-alert.png"
    _WIDTH, _HEIGHT, _BANNER_H = 580, 480, 150

    def __init__(self, parent=None, **link_colors):
        """link_colors: live theme colors for the Off-Grid notice (see open_external_url)."""
        super().__init__(parent)
        apply_standard_dialog_chrome(self, _ALERT_TITLE)
        self.setMinimumSize(self._WIDTH, self._HEIGHT)
        self.resize(self._WIDTH, self._HEIGHT)
        self.setModal(True)
        self._link_colors = link_colors
        # So "Close" can hand focus back to the window the user was working in.
        self._prev_foreground = get_foreground_window()
        self._setup_ui()

    def _setup_ui(self) -> None:
        self.setStyleSheet(f"QDialog {{ background-color:{_PANEL_BG}; }}")
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 12)
        body.setSpacing(10)

        body.addWidget(_AlertBanner(self._BG_IMAGE, _ALERT_TITLE, self._BANNER_H))

        inner = QVBoxLayout()
        inner.setContentsMargins(12, 0, 12, 0)
        inner.setSpacing(10)
        body.addLayout(inner)

        hint = QLabel("Click a headline to open the story.")
        hint.setStyleSheet(
            f"QLabel {{ font-family:Roboto; font-size:13px; color:{_PANEL_FG}; }}")
        bind_context_help(self, "news.feed-alerts")
        inner.addWidget(hint)

        # List rows are always plain text: headlines come from the internet.
        self.list = QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setWordWrap(True)
        self.list.setResizeMode(QListWidget.Adjust)   # wrap the headlines again on resize
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setCursor(Qt.ArrowCursor)
        self.list.setStyleSheet(
            f"QListWidget {{ background-color:{_DATA_BG};"
            f" alternate-background-color:{QtGui.QColor(_DATA_BG).darker(108).name()};"
            f" color:{_DATA_FG}; border:1px solid {COLOR_INPUT_BORDER};"
            f" font-family:'Kode Mono'; font-size:13px; }}"
            "QListWidget::item { padding:4px 6px; }"
            f"QListWidget::item:selected {{ background-color:{COLOR_SELECTION_BG};"
            f" color:{COLOR_SELECTION_FG}; }}"
        )
        viewport = self.list.viewport()
        self.list.setMouseTracking(True)
        self.list.itemEntered.connect(lambda _item: viewport.setCursor(Qt.PointingHandCursor))
        self.list.viewportEntered.connect(lambda: viewport.setCursor(Qt.ArrowCursor))
        self.list.itemClicked.connect(self._open_story)
        inner.addWidget(self.list)

        btn_row = QHBoxLayout()
        self.btn_help = make_context_help_button(self, "news.feed-alerts", "News Feed Alerts")
        btn_row.addWidget(self.btn_help)
        btn_row.addStretch()
        self.btn_close = make_button("Close", COLOR_BTN_CLOSE, 80)
        self.btn_close.clicked.connect(
            lambda: accept_and_restore_foreground(self, self._prev_foreground))
        btn_row.addWidget(self.btn_close)
        inner.addLayout(btn_row)

    def add_stories(self, stories: List[Story]) -> None:
        """Add stories to the list (also while the popup is open)."""
        for headline, url, keyword in stories:
            item = QListWidgetItem(f"{headline}\nKey word: {keyword}", self.list)
            item.setData(Qt.UserRole, url)

    def _open_story(self, item: QListWidgetItem) -> None:
        open_external_url(self, item.data(Qt.UserRole), **self._link_colors)
