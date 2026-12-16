
# Copyright (c) 2026 Rich Whittington
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
# AI Assistance: Grok (xAI), Claude (Anthropic)

WINDOW_TITLE = "RFI Watcher Reports by KD9DSS"

"""
RFI Watcher Reports for CommStat.

Lists every Watcher Report (messages.rfi = 4) and shows the full message of
the one that is selected. Read-only.
"""

import html
import re
import sqlite3
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PyQt5 import QtGui
from PyQt5.QtCore import Qt, QDate, QMarginsF, QStandardPaths, QTimer, QUrl
from PyQt5.QtWebEngineWidgets import QWebEngineSettings, QWebEngineView
from PyQt5.QtWidgets import (
    QApplication, QCalendarWidget, QDialog, QHBoxLayout, QHeaderView, QLabel, QSplitter,
    QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QAbstractItemView,
)

from constants import COLOR_MUTED_TEXT, COLOR_DISABLED_TEXT, COLOR_GRID_LINE, COLOR_SELECTION_BG, COLOR_SELECTION_FG
from constants import COLOR_INPUT_BG, COLOR_LINK
from constants import (
    DATABASE_FILE, DEFAULT_COLORS, FONT_MONO, FONT_ROBOTO, FONT_ROBOTO_STACK,
    COLOR_BTN_BLUE, COLOR_BTN_GREEN, COLOR_BTN_GRAY, COLOR_BTN_HELP, COLOR_BTN_CLOSE,
    COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, RFI_WATCHER_REPORT,
)
from text_utils import base_callsign
from ui_helpers import (
    make_button, make_title_strip, apply_standard_dialog_chrome, show_error,
    show_help_dialog, show_info, open_external_url,
)

AUTO_REFRESH_MS = 30000
DATETIME_DISPLAY_FMT = "%b-%d  %H:%M"
_DETAIL_HEADER_FG = COLOR_MUTED_TEXT
_WIN_W, _WIN_H = 980, 700

COLUMNS = ["Date Time", "From", "Target", "GID", "Message"]
_FROM_COL = 1
COLUMN_WIDTHS = [130, 95, 95, 70]

_HELP_HTML = """
<div style="font-family: Roboto; font-size: 13px; color: #333333;">
<p>Every message CommStat has saved as a Watcher Report. A report is sent
from the RFI Watch Floor.</p>
<p>Select a row to read the full report below. <b>Print</b> opens that report
in your browser, where you can print it or save it as a PDF. <b>From Date</b> starts at yesterday.
<b>To Date</b> is open until you pick one. Clear on the calendar removes that limit.
The list refreshes itself when a new report arrives. Dates and times are <b>UTC</b>.</p>
</div>
"""


def _connect_ro(path: str) -> sqlite3.Connection:
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def read_reports(path: str):
    conn = _connect_ro(path)
    try:
        rows = conn.execute(
            "SELECT id, global_id, msg_id, datetime, from_callsign, target, message "
            "FROM messages WHERE rfi = ? ORDER BY datetime DESC",
            (RFI_WATCHER_REPORT,),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def read_qrz_callsigns(path: str) -> set:
    """Callsigns in the local QRZ cache (shown bold, as in CommStat's tables)."""
    conn = _connect_ro(path)
    try:
        return {(r[0] or "").upper() for r in conn.execute("SELECT callsign FROM qrz")}
    except sqlite3.Error:
        return set()
    finally:
        conn.close()


def read_report_signature(path: str):
    """(row count, highest id) of the Watcher Report rows (rfi = 4). Changes
    when a report arrives or is deleted; cheap enough to check every 30 s."""
    conn = _connect_ro(path)
    try:
        return tuple(conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM messages"
            " WHERE rfi = ?",
            (RFI_WATCHER_REPORT,),
        ).fetchone())
    finally:
        conn.close()


# Printed reports are PDFs in the user's Downloads folder. Each gets its own
# name (a PDF viewer may still hold the previous one open); they are the
# user's files, so none is ever deleted here.
PRINT_PREFIX = "rfi_watcher_report_"


def _pdf_folder() -> str:
    """The user's Downloads folder; the temp folder if there is none to write to."""
    folder = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
    if folder and os.path.isdir(folder) and os.access(folder, os.W_OK):
        return folder
    return tempfile.gettempdir()


def print_html_as_pdf(owner, page: str, prefix: str, title: str, tag: str = "") -> None:
    """Render an HTML page to a US Letter PDF in the Downloads folder and open it.

    owner is the dialog printing: it parents the error popups and holds the
    off-screen web view (owner._print_view) until the PDF is written. prefix
    starts the file name; tag (e.g. a GID) is added to it. Also used by the
    RFI Watch Floor's Activity Report.
    """
    if getattr(owner, "_print_view", None) is not None:
        return          # a PDF is already being written
    folder = _pdf_folder()
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", tag)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    name = f"{prefix}{safe_tag}_{ts}.pdf" if safe_tag else f"{prefix}{ts}.pdf"
    pdf_path = os.path.join(folder, name)

    view = QWebEngineView()
    # The report is plain HTML; nothing in it needs scripts, so never run any.
    view.settings().setAttribute(QWebEngineSettings.JavascriptEnabled, False)
    owner._print_view = view

    def finish() -> None:
        owner._print_view = None
        view.deleteLater()

    def on_load_finished(ok: bool) -> None:
        if not ok:
            finish()
            show_error(owner, "Could not build the report for printing.", title)
            return
        # US Letter (8.5 x 11 in), half-inch margins (36 pt).
        view.page().printToPdf(
            pdf_path,
            QtGui.QPageLayout(QtGui.QPageSize(QtGui.QPageSize.Letter),
                              QtGui.QPageLayout.Portrait, QMarginsF(36, 36, 36, 36)),
        )

    def on_pdf_done(file_path: str, success: bool) -> None:
        finish()
        if not success:
            show_error(owner, f"Could not write the report file:\n{pdf_path}", title)
        # A local file, so it opens even in Off-Grid mode (no open_external_url).
        elif not QtGui.QDesktopServices.openUrl(QUrl.fromLocalFile(pdf_path)):
            show_error(owner, f"Could not open a PDF viewer for:\n{pdf_path}", title)

    view.loadFinished.connect(on_load_finished)
    view.page().pdfPrintingFinished.connect(on_pdf_done)
    view.setHtml(page, QUrl("http://localhost/"))


def format_message(text: str) -> str:
    if not text:
        return ""
    text = text.replace("----------", "\n\n————————————\n\n")
    text = text.replace("||||", "\n").replace("||", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_REPLY_HEAD_RE = re.compile(r"^\s*RFI\s+(\S+)\s+Reply\s*[-:]?\s*", re.IGNORECASE)
_TRIGGER_RE = re.compile(r"^\s*RFI Watch(?:er| Floor) Report\*?\s*", re.IGNORECASE)
_ANSWER_HEAD_RE = re.compile(
    r"^([A-Z0-9]{3,10})\s+(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)\s*$"
)
_LABEL_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 /]{0,40}):\s*(.*)$")
_RULE_RE = re.compile(r"^[-—]{4,}$")
_BOLD_RE = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")       # **bold**, within one line


def _rich(text: str) -> str:
    """Escape text and turn http(s) addresses into links."""
    out = []
    pos = 0
    for m in _URL_RE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        raw = m.group(0)
        url = raw.rstrip(".,);]")
        extra = raw[len(url):]
        safe = html.escape(url, quote=True)
        out.append(f'<a href="{safe}" style="color:#1565C0;">{html.escape(url)}</a>{html.escape(extra)}')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")


def _rich_bold(line: str) -> str:
    """_rich, with **text** shown in bold. An unmatched ** is left as typed."""
    out = []
    pos = 0
    for m in _BOLD_RE.finditer(line):
        out.append(_rich(line[pos:m.start()]))
        out.append(f"<b>{_rich(m.group(1))}</b>")
        pos = m.end()
    out.append(_rich(line[pos:]))
    return "".join(out)


def _paragraph_html(text: str) -> str:
    lines = text.split("\n")
    chunks = []
    for line in lines:
        label = _LABEL_RE.match(line)
        if label and label.group(1).strip().lower() not in ("http", "https"):
            chunks.append(f"<b>{html.escape(label.group(1).strip())}.</b> {_rich_bold(label.group(2))}")
        else:
            chunks.append(_rich_bold(line))
    return "<br>".join(chunks)


def report_html(message: str, from_cs: str, target: str, when: str, gid: str,
                heading: bool = True, text_color: str = None) -> str:
    """Turn a stored report reply into a short formatted report.

    text_color: on-screen view passes the input foreground so every piece of
    text uses it; left as None (printed PDF) the report keeps its own colors."""
    c_body = text_color or "#1a1a1a"
    c_title = text_color or "#9b2335"
    c_stamp = text_color or "#555555"
    c_when = text_color or "#666666"
    text = format_message(message or "")
    rfi_id = ""
    head = _REPLY_HEAD_RE.match(text)
    if head:
        rfi_id = head.group(1)
        text = text[head.end():]
    text = _TRIGGER_RE.sub("", text, count=1).strip()

    parts = []          # ("p", text) | ("rule",) | ("answer", call, time, text)
    para = []
    answer = None       # [call, time, [paragraphs]]

    def flush_para():
        nonlocal para
        if not para:
            return
        block = "\n".join(para)
        para = []
        if answer is None:
            parts.append(("p", block))
        else:
            answer[2].append(block)

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            flush_para()
            continue
        if _RULE_RE.match(stripped):
            flush_para()
            if answer is None:
                parts.append(("rule",))
            continue
        who = _ANSWER_HEAD_RE.match(stripped)
        if who:
            flush_para()
            if answer is not None:
                parts.append(("answer", answer[0], answer[1], "\n\n".join(answer[2])))
            answer = [who.group(1), who.group(2), []]
            continue
        para.append(stripped)
    flush_para()
    if answer is not None:
        parts.append(("answer", answer[0], answer[1], "\n\n".join(answer[2])))

    def _h2(title: str) -> str:
        return (
            f'<h2 style="font-size:18px; font-weight:bold; color:{c_body}; margin:20px 0 6px;'
            ' padding-bottom:3px; border-bottom:1px solid #cccccc;">'
            f'{html.escape(title)}</h2>'
        )

    narrative = []
    answers = []
    for part in parts:
        if part[0] == "p":
            narrative.append(
                f'<p style="margin:0 0 10px; line-height:1.4;">{_paragraph_html(part[1])}</p>'
            )
        elif part[0] == "answer":
            _, call, stamp, answer_text = part
            answers.append(
                _h2(f"Answer — {call}")
                + f'<p style="margin:0 0 8px; color:{c_stamp};">{html.escape(stamp)}</p>'
                + f'<p style="margin:0 0 10px; line-height:1.4;">{_paragraph_html(answer_text)}</p>'
            )

    def cell(label, value):
        return (
            f'<td style="font-weight:bold; padding:3px 6px 3px 0; white-space:nowrap;">{html.escape(label)}</td>'
            f'<td style="padding:3px 16px 3px 0; white-space:nowrap;">{html.escape(value)}</td>'
        )

    details = (
        '<table style="border-collapse:collapse; margin:0 0 4px;">'
        '<tr>'
        + cell("From:", from_cs or "")
        + cell("Target:", target or "")
        + cell("GID:", str(gid or ""))
        + (cell("RFI:", rfi_id) if rfi_id else "")      # a stand-alone report has no RFI
        + '</tr></table>'
    )
    title = (
        f'<div style="font-size:28px; font-weight:bold; color:{c_title}; margin:0;">'
        'RFI Watcher Report</div>'
        f'<div style="color:{c_when}; margin:4px 0 8px;">{html.escape(when or "")}</div>'
    ) if heading else ""
    return (
        f'<div style="font-family:Roboto, \'Segoe UI\', Helvetica, Arial, sans-serif;'
        f' font-size:15px; color:{c_body};">'
        + title
        + _h2("Report Details")
        + details
        + (_h2("RFI" if rfi_id else "Report") + "".join(narrative) if narrative else "")
        + "".join(answers)
        + '</div>'
    )


def print_page(message: str, from_cs: str, target: str, when: str, gid: str) -> str:
    """A full HTML document, rendered to PDF; the page margins come from the PDF layout."""
    inner = report_html(message, from_cs, target, when, gid, heading=True)
    safe_gid = html.escape(str(gid or ""))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>RFI Watcher Report {safe_gid}</title>
<style>
  body {{ margin: 0; background: #fff; color: #1a1a1a; }}
  a {{ color: #1565C0; }}
</style>
</head>
<body>
<article class="page">{inner}</article>
</body>
</html>
"""


def pick_date(parent, title: str, current: str, panel_bg: str, panel_fg: str,
              prog_bg: str, prog_fg: str):
    """Calendar popup. Returns YYYY-MM-DD, "" to clear, or None if cancelled."""
    dlg = QDialog(parent)
    apply_standard_dialog_chrome(dlg, title)
    dlg.setStyleSheet(f"QDialog {{ background-color:{panel_bg}; }}")
    body = QVBoxLayout(dlg)
    body.setContentsMargins(15, 15, 15, 15)
    body.setSpacing(10)
    body.addWidget(make_title_strip(title, prog_bg, prog_fg))

    cal = QCalendarWidget()
    cal.setGridVisible(True)
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
    cal.setStyleSheet(
        f"QCalendarWidget QWidget {{ font-family:{FONT_ROBOTO_STACK}; font-size:13px;"
        f" color:{COLOR_INPUT_TEXT}; background-color:{COLOR_INPUT_BG}; }}"
        f"QCalendarWidget QAbstractItemView {{ selection-background-color:{COLOR_BTN_BLUE};"
        f" selection-color:#ffffff; }}"
        f"QCalendarWidget QAbstractItemView:disabled {{ color:{COLOR_DISABLED_TEXT}; }}"
        f"QCalendarWidget QToolButton {{ color:{panel_fg}; background-color:{panel_bg};"
        f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; font-weight:bold; padding:4px; }}"
        f"QCalendarWidget QWidget#qt_calendar_navigationbar {{ background-color:{panel_bg}; }}"
        f"QCalendarWidget QSpinBox {{ color:{COLOR_INPUT_TEXT}; background-color:{COLOR_INPUT_BG};"
        f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
        f"QCalendarWidget QMenu {{ color:{COLOR_INPUT_TEXT}; background-color:{COLOR_INPUT_BG};"
        f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
    )
    if current:
        chosen = QDate.fromString(current, "yyyy-MM-dd")
        if chosen.isValid():
            cal.setSelectedDate(chosen)
    body.addWidget(cal)

    result = {"value": None}

    def finish(value):
        result["value"] = value
        dlg.accept()

    cal.activated.connect(lambda day: finish(day.toString("yyyy-MM-dd")))
    row = QHBoxLayout()
    row.setSpacing(8)
    clear_btn = make_button("Clear", COLOR_BTN_GRAY, 80)
    clear_btn.clicked.connect(lambda: finish(""))
    row.addWidget(clear_btn)
    row.addStretch()
    ok_btn = make_button("OK", COLOR_BTN_GREEN, 80)
    ok_btn.clicked.connect(lambda: finish(cal.selectedDate().toString("yyyy-MM-dd")))
    row.addWidget(ok_btn)
    cancel_btn = make_button("Cancel", COLOR_BTN_CLOSE, 80)
    cancel_btn.clicked.connect(dlg.reject)
    row.addWidget(cancel_btn)
    body.addLayout(row)
    dlg.exec_()
    dlg.deleteLater()
    return result["value"]


def display_datetime(value: str) -> str:
    try:
        return datetime.strptime((value or "")[:19], "%Y-%m-%d %H:%M:%S").strftime(DATETIME_DISPLAY_FMT)
    except (ValueError, TypeError):
        return (value or "")[:16]


def apply_grid(table: QTableWidget, data_bg: str, data_fg: str, title_bg: str, title_fg: str) -> None:
    table.setStyleSheet(f"""
        QTableWidget {{
            background-color: {data_bg};
            color: {data_fg};
            font-family: Roboto;
            font-size: 13px;
            gridline-color: {COLOR_GRID_LINE};
            border: 1px solid {COLOR_GRID_LINE};
        }}
        QTableWidget::item:selected {{
            background-color: {COLOR_SELECTION_BG};
            color: {COLOR_SELECTION_FG};
        }}
    """)
    table.horizontalHeader().setStyleSheet(f"""
        QHeaderView::section {{
            background-color: {title_bg};
            color: {title_fg};
            font-family: Roboto;
            font-weight: bold;
            font-size: 13px;
            padding: 4px;
            border: 1px solid {title_bg};
        }}
    """)
    table.horizontalHeader().setFixedHeight(30)
    table.setShowGrid(True)


class WatcherReportsWindow(QDialog):
    """Modeless RFI Watcher Reports window (Tools menu)."""

    def __init__(self, panel_bg: str = None, panel_fg: str = None,
                 prog_bg: str = None, prog_fg: str = None,
                 data_bg: str = None, data_fg: str = None,
                 title_bg: str = None, title_fg: str = None, parent=None):
        # A standalone top-level window (not owned by CommStat's main window),
        # so it can sit behind other windows. CommStat closes it on exit.
        super().__init__(None)
        self._main_window = parent
        self.panel_bg = panel_bg or DEFAULT_COLORS.get("module_background", "#E4E4E4")
        self.panel_fg = panel_fg or DEFAULT_COLORS.get("module_foreground", "#242424")
        self.prog_bg = prog_bg or DEFAULT_COLORS.get("menu_background", "#A52A2A")
        self.prog_fg = prog_fg or DEFAULT_COLORS.get("menu_foreground", "#FFFFFF")
        self.data_bg = data_bg or DEFAULT_COLORS.get("data_background", "#F5EDD7")
        self.data_fg = data_fg or DEFAULT_COLORS.get("data_foreground", "#000000")
        self.title_bg = title_bg or DEFAULT_COLORS.get("title_bar_background", "#F07800")
        self.title_fg = title_fg or DEFAULT_COLORS.get("title_bar_foreground", "#FFFFFF")
        self.db_path = DATABASE_FILE
        self._rows = []
        self._entry_by_row = {}
        self._signature = None
        # Start 10 days back. Message times are UTC, so the date is too.
        self._date_from = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%d")
        self._date_to = ""

        apply_standard_dialog_chrome(self, WINDOW_TITLE)
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
                            | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setMinimumSize(640, 480)
        self.resize(_WIN_W, _WIN_H)
        self.setStyleSheet(
            f"QDialog {{ background-color:{self.panel_bg}; }}"
            f"QLabel {{ color:{self.panel_fg}; font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
            f"QSplitter::handle {{ background-color:{self.panel_bg}; }}"
            f"QSplitter::handle:hover {{ background-color:#999999; }}"
        )
        self._setup_ui()
        self.reload()
        self._print_view = None     # off-screen web view while a PDF is being written
        self._poll = QTimer(self)
        self._poll.setInterval(AUTO_REFRESH_MS)
        self._poll.timeout.connect(self._poll_for_changes)
        self._poll.start()

    def _poll_for_changes(self) -> None:
        """Reload only when a report arrived or was deleted, so the report being
        read is not redrawn (and scrolled to the top) every 30 seconds."""
        if not self.isVisible():
            return
        try:
            signature = read_report_signature(self.db_path)
        except (sqlite3.Error, OSError):
            return          # busy or gone; try again next tick (no popup every 30 s)
        if signature != self._signature:
            self.reload()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._poll.isActive():
            self._poll.start()

    def closeEvent(self, event) -> None:
        self._poll.stop()
        super().closeEvent(event)

    def _setup_ui(self) -> None:
        body = QVBoxLayout(self)
        body.setContentsMargins(15, 15, 15, 10)
        body.setSpacing(10)
        body.addWidget(make_title_strip("RFI Watcher Reports", self.prog_bg, self.prog_fg))

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setWordWrap(False)
        apply_grid(self.table, self.data_bg, self.data_fg, self.title_bg, self.title_fg)
        header = self.table.horizontalHeader()
        for col, width in enumerate(COLUMN_WIDTHS):
            header.setSectionResizeMode(col, QHeaderView.Interactive)
            self.table.setColumnWidth(col, width)
        header.setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.cellClicked.connect(self._on_cell_clicked)

        self.detail = QTextBrowser()
        self.detail.setReadOnly(True)
        self.detail.setOpenLinks(False)
        self.detail.setTextInteractionFlags(Qt.TextBrowserInteraction)
        self.detail.anchorClicked.connect(
            lambda url: open_external_url(self, url, panel_bg=self.panel_bg,
                                          prog_bg=self.prog_bg, prog_fg=self.prog_fg))
        self.detail.setStyleSheet(
            f"QTextBrowser {{ background-color:{self.data_bg}; color:{self.data_fg};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:6px;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:15px; }}"
        )

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.addWidget(self.table)
        splitter.addWidget(self.detail)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        body.addWidget(splitter, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.from_btn = make_button(self._date_from, COLOR_BTN_BLUE, 120)
        self.from_btn.setToolTip("From Date")
        self.from_btn.clicked.connect(lambda: self._pick_date("from"))
        buttons.addWidget(self.from_btn)
        self.to_btn = make_button("To Date", COLOR_BTN_BLUE, 120)
        self.to_btn.setToolTip("To Date")
        self.to_btn.clicked.connect(lambda: self._pick_date("to"))
        buttons.addWidget(self.to_btn)
        refresh = make_button("Refresh DB", COLOR_BTN_GREEN, 110)
        refresh.clicked.connect(self.reload)
        buttons.addWidget(refresh)
        buttons.addStretch()
        print_btn = make_button("Print", COLOR_BTN_BLUE, 80)
        print_btn.setToolTip("Open the selected report in the browser")
        print_btn.clicked.connect(self._print_report)
        buttons.addWidget(print_btn)
        help_btn = make_button("Help", COLOR_BTN_HELP, 80)
        help_btn.clicked.connect(self._on_help)
        buttons.addWidget(help_btn)
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        body.addLayout(buttons)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(
            f"QLabel {{ color:{self.panel_fg}; font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
        )
        body.addWidget(self.status_lbl)

    def reload(self) -> None:
        selected = self._selected()
        keep_id = selected["id"] if selected else None
        try:
            self._signature = read_report_signature(self.db_path)
            self._rows = [r for r in read_reports(self.db_path) if self._in_range(r.get("datetime") or "")]
        except (sqlite3.Error, OSError) as e:
            show_error(self, f"Could not read the database:\n{self.db_path}\n\n{e}", "RFI Watcher Reports")
            return
        try:
            qrz_callsigns = read_qrz_callsigns(self.db_path)
        except (sqlite3.Error, OSError):
            qrz_callsigns = set()
        roboto = QtGui.QFont(FONT_ROBOTO)
        roboto.setPixelSize(13)
        mono = QtGui.QFont(FONT_MONO)
        mono.setPixelSize(13)
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.setRowCount(len(self._rows))
        self._entry_by_row = {}
        for row, rec in enumerate(self._rows):
            snippet = format_message(rec.get("message") or "")
            snippet = _REPLY_HEAD_RE.sub("", snippet)
            snippet = _TRIGGER_RE.sub("", snippet)
            snippet = _BOLD_RE.sub(r"\1", snippet).replace("\n", " ")[:140]
            values = [
                display_datetime(rec.get("datetime") or ""),
                rec.get("from_callsign") or "",
                rec.get("target") or "",
                str(rec.get("global_id") or ""),
                snippet,
            ]
            self._entry_by_row[row] = rec
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFont(mono if col == len(COLUMNS) - 1 else roboto)
                if col == _FROM_COL and value:
                    # Clickable: opens QRZ Lookup, where a message can be sent.
                    link = QtGui.QFont(roboto)
                    link.setUnderline(True)
                    if base_callsign(value) in qrz_callsigns:
                        link.setBold(True)
                        item.setToolTip("Exists in QRZ local cache")
                    else:
                        item.setToolTip("Open QRZ Lookup / send a message")
                    item.setFont(link)
                    item.setForeground(QtGui.QColor(COLOR_LINK))
                if col == 3:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)
        self.table.blockSignals(False)
        self.table.setUpdatesEnabled(True)
        self.status_lbl.setText(f"{len(self._rows)} report{'s' if len(self._rows) != 1 else ''}")
        keep_row = next((r for r, e in self._entry_by_row.items() if e["id"] == keep_id), None)
        if keep_row is not None:
            self.table.selectRow(keep_row)
            self._on_select()
        else:
            self.table.clearSelection()
            self.detail.clear()

    def select_report(self, record_id) -> bool:
        """Select the report with this messages.id (a callsign click in the
        main Messages grid). Widens the date range if the report is outside it."""
        def find():
            return next((r for r, e in self._entry_by_row.items() if e["id"] == record_id), None)

        self.reload()
        row = find()
        if row is None:
            try:
                rec = next((r for r in read_reports(self.db_path) if r["id"] == record_id), None)
            except (sqlite3.Error, OSError):
                rec = None
            if rec is None:
                return False
            day = (rec.get("datetime") or "")[:10]
            if self._date_from and day < self._date_from:
                self._date_from = day
                self.from_btn.setText(day or "From Date")
            if self._date_to and day > self._date_to:
                self._date_to = ""
                self.to_btn.setText("To Date")
            self.reload()
            row = find()
            if row is None:
                return False
        self.table.selectRow(row)
        self.table.scrollToItem(self.table.item(row, 0), QAbstractItemView.PositionAtCenter)
        self._on_select()
        return True

    def _on_cell_clicked(self, row: int, col: int) -> None:
        """A From callsign opens QRZ Lookup with that callsign filled in — the
        same module CommStat opens from its Contacts table — to send a message."""
        if col != _FROM_COL:
            return
        item = self.table.item(row, col)
        callsign = item.text().strip().upper() if item else ""
        if not callsign:
            return
        from qrz_lookup import QRZLookupDialog
        dlg = QRZLookupDialog(
            module_background=self.panel_bg,
            module_foreground=self.panel_fg,
            program_background=self.prog_bg,
            program_foreground=self.prog_fg,
            refresh_callback=getattr(self._main_window, "_load_message_data", None),
            parent=self,
        )
        dlg.cs_edit.setText(callsign)
        dlg._search()
        dlg.msg_edit.setFocus()
        dlg.exec_()
        dlg.deleteLater()
        self.reload()       # a lookup may have added the callsign to the QRZ cache (bold)

    def _print_report(self) -> None:
        rec = self._selected()
        if rec is None:
            show_info(self, "Select a report first.", "RFI Watcher Reports")
            return
        page = print_page(
            rec.get("message") or "",
            rec.get("from_callsign") or "",
            rec.get("target") or "",
            rec.get("datetime") or "",
            rec.get("global_id") or "",
        )
        print_html_as_pdf(self, page, PRINT_PREFIX, "RFI Watcher Reports",
                          tag=str(rec.get("global_id") or ""))

    def _in_range(self, dt: str) -> bool:
        day = (dt or "")[:10]
        if not day:
            return True
        if self._date_from and day < self._date_from:
            return False
        if self._date_to and day > self._date_to:
            return False
        return True

    def _pick_date(self, which: str) -> None:
        current = self._date_from if which == "from" else self._date_to
        title = "From Date" if which == "from" else "To Date"
        value = pick_date(self, title, current, self.panel_bg, self.panel_fg, self.prog_bg, self.prog_fg)
        if value is None:
            return
        if which == "from":
            self._date_from = value
            self.from_btn.setText(value or "From Date")
        else:
            self._date_to = value
            self.to_btn.setText(value or "To Date")
        self.reload()

    def _selected(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        return self._entry_by_row.get(rows[0].row())

    def _on_select(self) -> None:
        rec = self._selected()
        if rec is None:
            self.detail.clear()
            return
        self.detail.document().setDefaultStyleSheet(
            f"body {{ background-color:{self.data_bg}; }}"
        )
        self.detail.setHtml(report_html(
            rec.get("message") or "",
            rec.get("from_callsign") or "",
            rec.get("target") or "",
            rec.get("datetime") or "",
            rec.get("global_id") or "",
            text_color=COLOR_INPUT_TEXT,
        ))
        self._activate_links()

    def _activate_links(self) -> None:
        """QTextBrowser ignores <a> tags inside this styled view. Mark each
        http(s) address the same way the Watch Floor does, so a click opens it."""
        cursor = self.detail.textCursor()
        cursor.beginEditBlock()
        text = self.detail.toPlainText()
        for match in _URL_RE.finditer(text):
            url = match.group(0).rstrip(".,);]")
            if not url:
                continue
            cursor.setPosition(match.start())
            cursor.setPosition(match.start() + len(url), QtGui.QTextCursor.KeepAnchor)
            fmt = cursor.charFormat()
            fmt.setAnchor(True)
            fmt.setAnchorHref(url)
            fmt.setFontUnderline(True)
            fmt.setForeground(QtGui.QColor("#1565C0"))
            cursor.mergeCharFormat(fmt)
        cursor.endEditBlock()
        self.detail.moveCursor(QtGui.QTextCursor.Start)

    def _on_help(self) -> None:
        show_help_dialog(self, "RFI Watcher Reports Help", _HELP_HTML, width=520,
                         panel_bg=self.panel_bg, prog_bg=self.prog_bg, prog_fg=self.prog_fg)


if __name__ == "__main__":
    import sys
    from PyQt5.QtCore import QCoreApplication

    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    window = WatcherReportsWindow()
    window.show()
    sys.exit(app.exec_())
