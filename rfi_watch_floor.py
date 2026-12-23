# Copyright (c) 2026 Rich Whittington
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
# Based on the original tkinter RFI Watch Floor (rfi_watch_floor-original.py).
# AI Assistance: Claude (Anthropic)
# 2.2 added "Reports" that can be viewed in "RFI Watcher Reports" app
# 2.2a added column sorting to Roster and Activity Report; added Created column to Activity Report
# 2.2b default sort is callsign ascending (A→Z) for both Roster and Activity Report
# 2.2c updated Help; empty-state message in Activity Report; Presence shown by default for new users
# 2.2d added HTML Report button to Activity Report (opens in browser with Print)
# 2.2e added Save CSV button (Qt file dialog); moved HTML Report and Save CSV to top row, far right
# 2.2f removed Export CSV from HTML report; removed Schedule button from main window
# 2.2g fixed 7-hour On Watch warning so it does not appear after a Check Out
# 2.2h Added watch floor coverage, Reports button, Coverage History with export
# 2.2i Added frequency to Check In; Check In / Check Out send {IN} / {OUT}; new Help

WINDOW_TITLE = "RFI Watch Floor by KD9DSS"

"""
RFI Watch Floor for CommStat.

Lists every RFI (messages.rfi = 1) and RFI reply (rfi = 2), groups each reply
under the RFI it answers, and gives every RFI a status:

    New         no replies yet
    In Process  only claim replies ("I got this", "checking", ...)
    Answered    at least one real reply
    Closed      a reply says the RFI is closed / complete

The right-hand Presence panel (from Rich's V1.7) shows who is on the Watch
Floor ("{IN}" / "{OUT}" messages to the WATCHER group) and the
Watcher Notices ("Notice*" messages to WATCHER).

The database is opened read-only; this window never writes to it. Everything
is sent through CommStat's own dialogs (rfi.RFIDialog, GroupMessageDialog).
"""

import csv
import html
import json
import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from PyQt5 import QtGui
from PyQt5.QtCore import Qt, QByteArray, QDate, QPoint, QTimer
from PyQt5.QtWidgets import (
    QApplication, QBoxLayout, QCalendarWidget, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMenu, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser,
    QTextEdit, QVBoxLayout, QWidget, QAbstractItemView, QFileDialog, QStyle,
)

from config_utils import read_config, write_config
from text_utils import base_callsign
import theme
from spell_check import attach_spell_check
from constants import COLOR_MUTED_TEXT, COLOR_LINK, COLOR_DISABLED_TEXT, COLOR_GRID_LINE, COLOR_SELECTION_BG, COLOR_SELECTION_FG, COLOR_TOOLTIP_BG, COLOR_TOOLTIP_FG
from constants import COLOR_INPUT_BG, RFI_WATCHER_REPORT
from constants import (
    CONFIG_FILE, DATABASE_FILE, DEFAULT_COLORS, FONT_MONO, FONT_ROBOTO, FONT_ROBOTO_STACK,
    COLOR_BTN_BLUE, COLOR_BTN_GREEN, COLOR_BTN_GRAY, COLOR_BTN_RED, COLOR_BTN_HELP,
    COLOR_BTN_CLOSE, COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, COMMSRVR_URL, INTERNET_RIG,
    WATCH_CHECKIN_TAG, WATCH_CHECKOUT_TAG, WATCH_FLOOR_GROUP, watch_presence,
)
from help_center import bind_context_help, reuse_help_button, make_context_help_button

from ui_helpers import (
    make_button, make_input, UpperCaseLineEdit, make_title_strip, make_combobox,
    apply_standard_dialog_chrome, dialog_table_qss, show_error, show_info,
    themed_help_html, confirm, open_external_url, get_internet_user_settings, message_tooltip,
)


# =============================================================================
# Constants
# =============================================================================

TEXT_FILTER_MAX = 30
FILTER_DELAY_MS = 250

CONFIG_SECTION = "RFI_WATCH_FLOOR"
CONFIG_KEY_ROSTER = "roster"                  # JSON list of {callsign, first_name, group}
CONFIG_KEY_DATE_FROM = "date_from"
CONFIG_KEY_WINDOW = "presence_window"
CONFIG_KEY_CHECKIN_FREQ = "checkin_freq"      # last frequency sent with a check-in
CONFIG_KEY_GEOMETRY = "window_geometry"       # Qt saveGeometry(), base64: size, position, maximized
CONFIG_KEY_PRESENCE = "presence_visible"      # "1" = shown (default for new users), "0" = hidden

# Watch Floor presence and notices (all sent to the WATCHER group).
WATCHERS_GROUP = WATCH_FLOOR_GROUP
STANDALONE_GROUP = "COMMSTAT"     # stand-alone Watcher Reports go here
NOTICE_PREFIX = "Notice*"
CHECKIN_EXPIRE_HOURS = 8          # a check-in drops off On Watch after this long
CHECKIN_WARN_HOURS = 7            # warn My Callsign from here until it expires
NOTICE_LIMIT = 20
PRESENCE_WINDOWS = [               # (label, hours)
    ("Last 1 hour", 1), ("Last 6 hours", 6), ("Last 12 hours", 12), ("Last 24 hours", 24),
    ("Last 7 days", 24 * 7), ("All", None),
]
_DEFAULT_PRESENCE_WINDOW = "Last 24 hours"
_ROSTER_STAR = "★"
_URL_RE = re.compile(r"https?://[^\s<>\]\)\"'|]+")

# Only a reply's OWN text is ever checked: the text after the "RFI <id> Reply - "
# label and before the "----------" that starts the quoted RFI.

# A claim is a reply that STARTS with one of these (whole words) and is short.
CLAIM_PHRASES = [
    "i got this", "got this", "i got it", "got it", "i have this", "i have it",
    "checking", "i will respond", "i will reply", "will reply", "on it",
]
CLAIM_MAX_LEN = 80
_CLAIM_RE = re.compile(
    r"^(?:" + "|".join(re.escape(p) for p in sorted(CLAIM_PHRASES, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# A close is a reply that IS one of these, ignoring case and punctuation
# ("Closed*", "Closed.", "RFI complete", "Has been answered, thank you").
_CLOSE_RE = re.compile(
    r"^(?:rfi )?(?:closed|complete|completed|is closed|is complete|has been answered"
    r"|answered thank you|answered thanks)(?: thank you| thanks)?$"
)

# "RFI 3810 Reply - ", "RFI Y24 Reply - ", or "RFI Reply - "
_REPLY_PREFIX_RE = re.compile(r"^\s*RFI(?:\s+[A-Z0-9]+)?\s+Reply\s*[-:]?\s*", re.IGNORECASE)
# The Global ID in a reply's label, else anywhere (e.g. in the quoted RFI).
_GID_LABEL_RE = re.compile(r"^\s*RFI\s+(\d+)\s+Reply\b", re.IGNORECASE)
_GID_ANY_RE = re.compile(r"\bRFI\s+(\d+)\b", re.IGNORECASE)
QUOTE_SEPARATOR = "----------"
REPORT_TRIGGER = "RFI Watcher Report*"
_OLD_REPORT_TRIGGER = "RFI Watch Floor Report*"
REPORT_LIMIT = 1500          # CommStat's message limit (split_message.OTI_MAX)

AUTO_REFRESH_MS = 30000

STATUSES = ("New", "In Process", "Answered", "Closed")
NOT_CLOSED = "Not Closed"          # filter: New + In Process + Answered
FILTER_BUTTONS = ("New", "In Process", NOT_CLOSED, "Closed")

# Filter button colors.
STATUS_BTN_COLORS = {
    "New":        "#c62828",
    "In Process": "#ef6c00",
    NOT_CLOSED:   COLOR_BTN_GREEN,
    "Closed":     COLOR_BTN_GRAY,
}
STATUS_DESCRIPTIONS = {
    "New":        "no replies",
    "In Process": "claimed",
    NOT_CLOSED:   "still open",
    "Closed":     "finished",
}
_SELECTED_BTN_BG = "#90ee90"
_SELECTED_BTN_FG = "#111111"

# Stored dates and times are UTC, so the date filter is too.
_FROM_LABEL = "From Date"
_TO_LABEL = "To Date"


def _status_btn_qss(name: str, selected: bool) -> str:
    """Status filter button style: make_button's look, or the selected look."""
    if selected:
        return (
            f"QPushButton {{ background-color:{_SELECTED_BTN_BG}; color:{_SELECTED_BTN_FG};"
            f" border:2px solid #2e7d32; padding:5px 13px; border-radius:4px;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:15px; font-weight:bold; }}"
        )
    base = QtGui.QColor(STATUS_BTN_COLORS[name])
    return (
        f"QPushButton {{ background-color:{base.name()}; color:#ffffff; border:none;"
        f" padding:6px 14px; border-radius:4px; font-family:{FONT_ROBOTO_STACK};"
        f" font-size:15px; font-weight:bold; }}"
        f"QPushButton:hover {{ background-color:{base.darker(125).name()}; }}"
        f"QPushButton:pressed {{ background-color:{base.darker(150).name()}; }}"
    )

_MUTED_FG = COLOR_MUTED_TEXT
_LINK_COLOR = COLOR_LINK       # same as CommStat's clickable callsigns
_DETAIL_HEADER_FG = COLOR_MUTED_TEXT
_CLAIM_FG, _CLAIM_BG = "#b35900", "#ffe8cc"
_CLOSE_FG, _CLOSE_BG = "#1a5f1a", "#d4edda"

COLUMNS = ["Status", "Type", "Date Time", "From", "Target", "GID", "RFI / Reply", "Message"]
_FROM_COL = COLUMNS.index("From")
_MESSAGE_COL = COLUMNS.index("Message")
_GID_COL = COLUMNS.index("GID")
# Message cell colors by messages.rfi, the same as CommStat's Messages table:
# RFI pink, reply gray, Watcher Report green, at the theme's status level.
_RFI_ROW_COLORS = theme.rfi_row_colors()
_MESSAGE_CELL_BG = {1: _RFI_ROW_COLORS["rfi"], 2: _RFI_ROW_COLORS["reply"],
                    RFI_WATCHER_REPORT: _RFI_ROW_COLORS["report"]}
_MESSAGE_CELL_FG = _RFI_ROW_COLORS["text"]
_SEPARATOR_ROW_H = 8         # the empty row between reports and RFI groups
COLUMN_WIDTHS = [95, 65, 130, 95, 95, 70, 120]   # Message stretches
# Date Time column, same as CommStat's Status Report / message tables ("Nov-24  21:10").
DATETIME_DISPLAY_FMT = "%b-%d  %H:%M"

_WIN_W = 1360
_WIN_H = 768
_PRESENCE_W = 380

# Sections (RFI list, Full Message, notices, presence lists, button groups)
# get a thin outline, like the framed sections in Rich's V1.7.
_SECTION_NAME = "wfSection"
_SECTION_BORDER = "#a0a0a0"

# Help pages: (topic, HTML). Written in the Classic colors; themed_help_html
# swaps them for the active theme's.
_HELP_TABLE = '<table cellpadding="6" cellspacing="0" border="1" style="border-collapse:collapse;">'
_HELP_TOPICS = [
    ("Getting started", f"""
<p>RFI Watch Floor shows every RFI and reply in the database, groups replies under
the RFI they answer, and gives each RFI a status. The list refreshes itself when new
RFI traffic arrives. Dates and times are <b>UTC</b>.</p>
<h3>The main window</h3>
{_HELP_TABLE}
<tr><th>Part</th><th>What it is for</th></tr>
<tr><td><b>RFI list</b></td><td>Every RFI and its replies. Click a row to see the full
message below. Click the From callsign to open the message with its QRZ details.</td></tr>
<tr><td><b>Status filters</b></td><td>New, In Process, Not Closed, Closed. The number
under each button is its count. Click again to show everything.</td></tr>
<tr><td><b>Date filters</b></td><td>From Date and To Date limit the list. The From Date
is remembered between sessions.</td></tr>
<tr><td><b>Full Message</b></td><td>The complete text of the selected RFI or reply.
Links can be clicked.</td></tr>
<tr><td><b>Presence panel</b></td><td>Who is On Watch, who has Signed Out, and recent
Watcher Notices. Show or hide it with the Presence button.</td></tr>
<tr><td><b>Action buttons</b></td><td>Create RFI, I Got This, Answer, Close RFI, and
Create Watcher Report.</td></tr>
</table>
<h3>A typical watch</h3>
<ol>
<li>Open the Watch Floor. Presence is shown by default for new users.</li>
<li>Click <b>Not Closed</b> to see everything that still needs attention.</li>
<li>Check In if you can look at CommStat at least once an hour.</li>
<li>Claim an RFI with <b>I Got This</b>, then <b>Answer</b> it.</li>
<li>Check Out when you leave.</li>
</ol>
"""),
    ("Status and filters", f"""
<p>Each RFI has one status based on its replies. Only the reply's own words are
checked, never the RFI quoted beneath it.</p>
{_HELP_TABLE}
<tr><th>Status</th><th>Meaning</th></tr>
<tr><td bgcolor="#ffe6e6"><b>New</b></td><td>No replies yet.</td></tr>
<tr><td bgcolor="#fff3cd"><b>In Process</b></td><td>Someone claimed it but has not
answered yet. A claim is a short reply that starts with "I got this", "Got it",
"Checking", ...</td></tr>
<tr><td bgcolor="#d4edda"><b>Answered</b></td><td>At least one reply contains a real
answer.</td></tr>
<tr><td bgcolor="#e9ecef"><b>Closed</b></td><td>A reply that is only "Closed" (or
"Closed*", "Complete", "RFI closed") was sent.</td></tr>
</table>
<p>A reply such as "Highway 12 is closed" is an answer, not a close.</p>
<h3>Filters</h3>
<p>Click a filter to show only those RFIs; click it again to show everything.
<b>Not Closed</b> shows New, In Process and Answered RFIs: start a shift there to see
everything that still needs attention.</p>
"""),
    ("Working with RFIs", """
<h3>Creating</h3>
<p><b>Create RFI</b> opens CommStat's RFI window to start a new request, addressed to
WATCHER. The group cannot be changed.</p>
<h3>Claiming, answering, closing</h3>
<p>Select an RFI, then:</p>
<ul>
<li><b>I Got This</b> claims it.</li>
<li><b>Answer</b> sends the real answer.</li>
<li><b>Close RFI</b> marks it finished.</li>
</ul>
<p>Each opens the RFI Reply window, already filled in for that RFI's group.</p>
<p>Best practice: claim with I Got This if you can provide the answer, put the answer in
Answer, and let the station that sent the RFI close it.</p>
<h3>How replies are matched</h3>
<p>A reply is matched to its RFI by the <b>Global ID</b> in its "RFI &lt;id&gt; Reply"
label. Older replies are matched by an "RFI &lt;message ID&gt;" label on the same day, or
by the quoted RFI text; a quoted-text match is marked <b>[content/forced match]</b>.
Replies that match no RFI are listed at the bottom under <i>Unmatched replies</i> (hidden
while a status filter is on).</p>
"""),
    ("Watcher Reports", """
<p><b>Create Watcher Report</b> does not need an RFI. It opens a compose window for a
group message to COMMSTAT that starts with <i>RFI Watcher Report*</i>. <b>Publish</b>
opens CommStat's Group Message window once the text is within 1500 characters (each line
break counts as 2). Reports are listed with the RFIs, Type <i>Report</i>.</p>
<h3>Bold text</h3>
<p>Put two asterisks on each side of the text: <b>**Road closures**</b>. It shows in bold
in the RFI Watcher Reports window and in the printed PDF. The bold text must start and end
on the same line. Each asterisk counts as a character.</p>
<h3>Viewing reports</h3>
<p>Open <b>RFI Watcher Reports</b> from CommStat's Tools menu. Select a row to read the
full report below. <b>Print</b> opens the report as a PDF.</p>
"""),
    ("Watch Floor Presence", f"""
<p>The panel on the right shows who is watching for RFIs. <b>Show</b> picks how far back
to look.</p>
{_HELP_TABLE}
<tr><th>Pane</th><th>What it shows</th></tr>
<tr><td><b>On Watch</b></td><td>Stations whose latest check-in is under 8 hours old and
newer than any check-out. Freq is the frequency they gave when checking in, if any.</td></tr>
<tr><td><b>Signed Out</b></td><td>Stations whose latest action is a check-out inside the
Show window.</td></tr>
<tr><td><b>Watcher Notices</b></td><td>Recent one-way notices to the WATCHER group.</td></tr>
</table>
<p>A ★ and first name appear for stations on your Roster. Click a callsign to open the
full message with its QRZ details. Right-click a callsign to add it to the Roster. Last
Seen is the time since that message: <b>24m</b> is 24 minutes, <b>3h</b> is 3 hours.</p>
"""),
    ("Check In and Check Out", f"""
<p><b>Check In</b> sends <b>{WATCH_CHECKIN_TAG}</b> to the WATCHER group and puts you
<b>On Watch</b>.</p>
<ul>
<li>If you are monitoring RF, enter the frequency in MHz. It is sent after the keyword,
for example <b>{WATCH_CHECKIN_TAG} 7.110</b>.</li>
<li>If you are only monitoring over the internet, leave the frequency blank.</li>
<li>The last frequency you used is remembered.</li>
<li>To send over the air, pick your radio under Rig in the Group Message window.</li>
</ul>
<p><b>Check Out</b> sends <b>{WATCH_CHECKOUT_TAG}</b> and moves you to <b>Signed Out</b>.</p>
<p>CommStat looks for these keywords anywhere in a message to the WATCHER group.</p>
<h3>How long a check-in lasts</h3>
<p>A check-in lasts <b>8 hours</b>. You are warned when yours is 7 hours old, so you can
check in again. After 8 hours you drop off On Watch.</p>
<p>Best practice: check in if you can look at CommStat at least once an hour. Check out
when you are away.</p>
"""),
    ("Watcher Notices", """
<p>Short one-way messages to the WATCHER group that start with <i>Notice*</i>.
<b>Watcher Notice</b> opens a Group Message already filled in. Click a notice's callsign
to read the whole notice with the sender's QRZ details. Use notices for updates that are
not formal RFIs.</p>
"""),
    ("Roster", """
<p><b>Roster</b> keeps your own list of known Watchers (callsign, first name, group).
Roster members show a ★ and their first name in the presence lists and the Activity
Report.</p>
<ul>
<li>Right-click a callsign in a presence list to add or edit it.</li>
<li>Open the Roster window to add, edit, or remove entries.</li>
<li>Click a column header to sort. The roster opens sorted by callsign (A to Z).</li>
</ul>
"""),
    ("Activity Report", """
<p>Open <b>Reports</b>, then <b>Activity Report</b>. For a date range it shows how many
RFIs each station <b>Created</b>, claimed, and answered, how many times it checked in, its
hours on watch, and when it was last heard.</p>
<ul>
<li><b>Hours</b> is the time on watch inside the date range, to the nearest hour. Checking
in again before 8 hours are up continues the same watch.</li>
<li>Roster members are always listed; other stations appear only when they have
activity.</li>
<li>Click any column header to sort. The report opens sorted by callsign (A to Z).</li>
<li><b>Print</b> opens the report as a PDF, ready to print.</li>
<li><b>Save CSV</b> saves it as a spreadsheet file. Both keep the current sort.</li>
</ul>
"""),
    ("Coverage", """
<p>The line at the top of the Presence panel shows how much of the Show window had at
least one station on watch, for example:</p>
<p><b>On Floor 9 of 12 hrs 75% coverage</b></p>
<p>It is not shown when Show is set to All.</p>
<h3>Coverage History</h3>
<p>Open <b>Reports</b>, then <b>Coverage History</b>, for the coverage of each UTC day from
the first check-in to today. Today is measured against the hours that have passed so far.
<b>Export CSV</b> saves the table.</p>
"""),
    ("Tips and best practice", """
<ul>
<li>Start a shift on <b>Not Closed</b> so you see everything that still needs attention.</li>
<li>Claim an RFI with I Got This only if you can answer it.</li>
<li>Put the real answer in Answer. Let the station that sent the RFI close it.</li>
<li>Check In when you are available and Check Out when you leave.</li>
<li>Include your frequency when you check in if you are monitoring RF.</li>
<li>Use Watcher Notices for short updates that are not formal RFIs.</li>
<li>Use Create Watcher Report for longer pieces that should be easy to find later.</li>
<li>Keep your Roster current so names and stars appear in Presence and reports.</li>
</ul>
"""),
]


# =============================================================================
# Message helpers (no Qt)
# =============================================================================

def gid_number(gid: str) -> Optional[int]:
    try:
        return int((gid or "").strip())
    except ValueError:
        return None


def own_text(message: str) -> str:
    """A reply's own words: the text before the quoted RFI ("----------"), with
    stored newlines ("||") as spaces and the "RFI <id> Reply - " label removed."""
    text = (message or "").split(QUOTE_SEPARATOR, 1)[0]
    text = text.replace("||", " ")
    text = _REPLY_PREFIX_RE.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" -—|")


def _plain(text: str) -> str:
    """Lowercase with punctuation removed: "Closed*" -> "closed"."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", text.lower())).strip()


def is_close(message: str) -> bool:
    """True when the reply's own text is only a close ("Closed", "Closed*", "RFI complete")."""
    return bool(_CLOSE_RE.match(_plain(own_text(message))))


def is_claim(message: str) -> bool:
    """True when the reply only claims the RFI: it starts with a claim phrase
    and is short. An empty reply counts as a claim."""
    text = own_text(message)
    if not _plain(text):
        return True
    return len(text) <= CLAIM_MAX_LEN and bool(_CLAIM_RE.match(text))


def has_report_trigger(text: str) -> bool:
    """True when text contains a Watcher Report trigger (current or older form)."""
    upper = (text or "").upper()
    return REPORT_TRIGGER.upper() in upper or _OLD_REPORT_TRIGGER.upper() in upper


def is_report(message: str) -> bool:
    """True when the message's OWN text is a Watcher Report (the trigger may sit
    after the "RFI <id> Reply - " label). A message that only quotes a report
    is not one."""
    return has_report_trigger(own_text(message))


def is_answer(message: str) -> bool:
    return not is_report(message) and not is_claim(message) and not is_close(message)


def compute_status(items: List[dict]) -> str:
    # A report is neither a claim, an answer nor a close: it never moves a status.
    replies = [m for m in items if m["rfi"] == 2 and not is_report(m["full"])]
    if not replies:
        return "New"
    if any(is_close(rep["full"]) for rep in replies):
        return "Closed"
    if any(is_answer(rep["full"]) for rep in replies):
        return "Answered"
    return "In Process"


def _reply_kind(message: str) -> str:
    """"close", "claim" or "" (an answer), for highlighting in the detail pane."""
    if is_close(message):
        return "close"
    if is_claim(message):
        return "claim"
    return ""


def build_rfi_maps(rows: List[dict]):
    """(rfis, gid_to_key) for the RFI rows (rfi = 1).

    Every RFI is keyed by its database row id, never by its message ID: message
    IDs come from the time of day and repeat, so two RFIs can share one.
    rfis: {row id: {"mid", "day", "target", "message"}}; gid_to_key: {global id: row id}."""
    rfis: Dict[int, dict] = {}
    gid_to_key: Dict[str, int] = {}
    for r in rows:
        if r["rfi"] != 1:
            continue
        rfis[r["id"]] = {
            "mid": (r["msg_id"] or "").upper(),
            "day": (r["datetime"] or "")[:10],
            "target": (r["target"] or "").upper(),
            "message": r["message"] or "",
        }
        if r["global_id"]:
            gid_to_key[str(r["global_id"])] = r["id"]
    return rfis, gid_to_key


def match_reply_to_rfi(reply: dict, rfis, gid_to_key) -> Tuple[Optional[int], bool]:
    """Return (RFI row id, forced) for a reply, or (None, False) when unmatched.

    forced is True for a match made only from the quoted RFI text."""
    full = reply["message"] or ""
    reply_day = (reply["datetime"] or "")[:10]
    reply_target = (reply["target"] or "").upper()

    def same_group(key: int) -> bool:
        return rfis[key]["target"] == reply_target

    # 1. Global ID: from the "RFI <gid> Reply" label, else any "RFI <gid>" (the quote).
    label = _GID_LABEL_RE.match(full)
    gids = [label.group(1)] if label else []
    gids += [g for g in _GID_ANY_RE.findall(full) if g not in gids]
    for gid in gids:
        key = gid_to_key.get(gid)
        if key is not None and same_group(key):
            return key, False

    # 2. Older "RFI <message ID>" label (IDs repeat, so same day and group only,
    #    and only when exactly one RFI fits).
    fits = [key for key, info in rfis.items()
            if info["mid"] and info["day"] == reply_day and same_group(key)
            and re.search(rf"\bRFI\s+{re.escape(info['mid'])}\b", full, re.IGNORECASE)]
    if len(fits) == 1:
        return fits[0], False

    # 3. The quoted RFI text, when it fits exactly one RFI.
    if QUOTE_SEPARATOR in full:
        quoted = full.split(QUOTE_SEPARATOR, 1)[1].strip(" |")[:60].upper()
        if quoted:
            fits = [key for key, info in rfis.items()
                    if quoted in info["message"].upper() and same_group(key)]
            if len(fits) == 1:
                return fits[0], True

    return None, False


def match_all(rows: List[dict]) -> Dict[int, Tuple[Optional[int], bool]]:
    """{row id: (RFI row id, forced)} for every row. An RFI maps to itself;
    rows that are not RFI traffic (stand-alone reports, rfi = 0) match nothing."""
    maps = build_rfi_maps(rows)
    result = {}
    for r in rows:
        if r["rfi"] == 1:
            result[r["id"]] = (r["id"], False)
        elif r["rfi"] == 2:
            result[r["id"]] = match_reply_to_rfi(r, *maps)
        else:
            result[r["id"]] = (None, False)
    return result


def build_view(rows: List[dict], matches: Dict[int, Tuple[Optional[int], bool]], filters: dict):
    """Filter, group and order the rows for the table.

    filters keys: id, from, target, gid, text, date_from, date_to, status
    (one of STATUSES, NOT_CLOSED, or "").

    Returns (entries, status_counts, unmatched_count). Each entry
    is a row dict, {"note": text}, or {"separator": True}. Replies that match
    no RFI are listed last, under an "Unmatched replies" note, and only while
    no status filter is on. Stand-alone Watcher Reports are listed among the
    RFIs (newest GID first), each on its own, and are hidden by any status filter.
    """
    fid = filters.get("id", "").strip().upper()
    ffrom = filters.get("from", "").strip().upper()
    ftarget = filters.get("target", "").strip().upper()
    fgid = filters.get("gid", "").strip().upper()
    ftext = filters.get("text", "").strip().lower()
    date_from = filters.get("date_from", "")
    date_to = filters.get("date_to", "")
    want = filters.get("status", "")

    rfi_mid = {r["id"]: (r["msg_id"] or "").upper() for r in rows if r["rfi"] == 1}
    matched = []
    for r in rows:
        gid = str(r["global_id"] or "")
        msg_id = (r["msg_id"] or "").upper()
        key, forced = matches.get(r["id"], (None, False))
        rid = rfi_mid.get(key, "") if key is not None else ""
        if fid and fid not in rid and fid not in msg_id:
            continue
        if ffrom and ffrom not in (r["from_callsign"] or "").upper():
            continue
        if ftarget and ftarget not in (r["target"] or "").upper():
            continue
        if fgid and fgid not in gid.upper():
            continue
        day = (r["datetime"] or "")[:10]
        if date_from and day and day < date_from:
            continue
        if date_to and day and day > date_to:
            continue
        matched.append({
            "row_id": r["id"], "gid": gid, "datetime": r["datetime"] or "",
            "from": r["from_callsign"] or "", "target": r["target"] or "",
            "key": key, "rid": rid, "msg_id": msg_id, "forced": forced,
            "full": r["message"] or "", "rfi": r["rfi"],
        })

    # A stand-alone report is a row saved with rfi = 4 (Watcher Report). An
    # unattached reply that only quotes a report is left out of the list.
    standalone, kept = [], []
    for m in matched:
        attached = m["rfi"] == 2 and m["key"] is not None
        if m["rfi"] == 1 or attached:
            kept.append(m)
        elif m["rfi"] == RFI_WATCHER_REPORT:
            m["standalone"] = True
            m["status"] = ""
            standalone.append(m)
        elif m["rfi"] == 2 and (is_report(m["full"]) or not has_report_trigger(m["full"])):
            kept.append(m)          # an ordinary unmatched reply
    matched = kept

    # Grouped by the RFI's row id, so RFIs that share a message ID stay apart.
    groups: Dict[int, List[dict]] = defaultdict(list)
    no_id = []
    for m in matched:
        (groups[m["key"]] if m["key"] is not None else no_id).append(m)

    if ftext:
        def searchable(m):
            return " ".join((m["full"], m["datetime"], m["from"], m["target"],
                             m["msg_id"], m["rid"], m["gid"])).lower()
        groups = {rid: items for rid, items in groups.items()
                  if any(ftext in searchable(it) for it in items)}
        no_id = [m for m in no_id if ftext in searchable(m)]
        standalone = [m for m in standalone if ftext in searchable(m)]

    status_counts = {s: 0 for s in STATUSES}
    group_status: Dict[int, str] = {}
    for rid, items in groups.items():
        st = compute_status(items)
        group_status[rid] = st
        for it in items:
            it["status"] = st
        status_counts[st] += 1

    if want in STATUSES:
        groups = {rid: items for rid, items in groups.items() if group_status[rid] == want}
    elif want == NOT_CLOSED:
        groups = {rid: items for rid, items in groups.items() if group_status[rid] != "Closed"}
    if want:
        standalone = []             # reports have no status

    def item_key(it):
        # Newest first inside a group, as in CommStat's Messages table: replies
        # by newest GID (one with no GID yet on top), then the RFI itself.
        n = gid_number(it["gid"])
        return (1 if it["rfi"] == 1 else 0, 0 if n is None else 1, -(n or 0))

    def group_key(rid_items):
        # Groups whose RFI is missing (or has no GID) first, then newest GID first.
        nums = [gid_number(it["gid"]) for it in rid_items[1] if it["rfi"] == 1]
        if not nums or None in nums:
            return (0, 0)
        return (1, -max(nums))

    ordered = [(group_key(pair), pair[1]) for pair in groups.items()]
    for m in standalone:
        n = gid_number(m["gid"])
        ordered.append(((0, 0) if n is None else (1, -n), [m]))

    entries: List[dict] = []
    for _key, items in sorted(ordered, key=lambda pair: pair[0]):
        entries.extend(sorted(items, key=item_key))
        entries.append({"separator": True})
    unmatched_count = len(no_id)
    if no_id and not want:
        no_id.sort(key=lambda m: -(gid_number(m["gid"]) or 0))
        entries.append({"note": "Unmatched replies (no RFI found for these)"})
        entries.extend(no_id)
    return entries, status_counts, unmatched_count


def format_message(text: str) -> str:
    """Stored message -> display text ("||" are newlines, "----------" starts the quote)."""
    if not text:
        return ""
    text = text.replace("----------", "\n\n————————————\n\n")
    text = text.replace("||||", "\n").replace("||", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# =============================================================================
# Message text (no Qt)
# =============================================================================

_RFI_PREFIX_RE = re.compile(r"^\s*RFI(?:\s+[A-Z0-9]+)?\s*-\s*", re.IGNORECASE)


def _stored_lines(text: str) -> str:
    """Stored "||" newlines -> real ones, blank runs collapsed."""
    text = text.replace("||", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def rfi_question(message: str) -> str:
    """An RFI's question, without the "RFI <gid> - " label."""
    return _stored_lines(_RFI_PREFIX_RE.sub("", message or "", count=1))


def reply_answer(message: str) -> str:
    """A reply's own text with its line breaks kept (no label, no quoted RFI)."""
    own = (message or "").split(QUOTE_SEPARATOR, 1)[0]
    return _stored_lines(_REPLY_PREFIX_RE.sub("", own, count=1)).strip(" -—|\n")


# =============================================================================
# Presence, notices and activity (no Qt)
# =============================================================================

Interval = Tuple[datetime, datetime]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hours_since(dt_str: str, now: Optional[datetime] = None) -> Optional[float]:
    """Hours since a stored UTC "YYYY-MM-DD HH:MM:SS", or None if it can't be read."""
    try:
        then = datetime.strptime((dt_str or "")[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return max(0.0, ((now or _utc_now()) - then).total_seconds() / 3600.0)


def format_elapsed(dt_str: str, now: Optional[datetime] = None) -> str:
    """Time since a stored UTC time, short: "now", "23m", "1h", "2d" (largest
    whole unit)."""
    hours = hours_since(dt_str, now)
    if hours is None:
        return "—"
    minutes = int(hours * 60)
    for size, unit in ((1440, "d"), (60, "h"), (1, "m")):
        if minutes >= size:
            return f"{minutes // size}{unit}"
    return "now"


# A frequency in MHz: digits, a point, digits ("7.110"). The point is required
# so "{IN} 73 to all" is not read as one.
_FREQ = r"\d{1,4}\.\d{1,6}"
_FREQ_RE = re.compile(_FREQ)
_CHECKIN_FREQ_RE = re.compile(
    re.escape(WATCH_CHECKIN_TAG) + r"(?:\s|\|\|)*(" + _FREQ + r")(?=$|[\s|,;]|MHZ)", re.IGNORECASE)


def extract_frequency(message: str) -> str:
    """The frequency given right after {IN}, or ""."""
    m = _CHECKIN_FREQ_RE.search(message or "")
    return m.group(1) if m else ""


def _within(dt_str: str, max_hours: Optional[float], now: datetime) -> bool:
    if max_hours is None:
        return True
    hours = hours_since(dt_str, now)
    return hours is not None and hours <= max_hours


def _is_checkout(row: dict) -> bool:
    return watch_presence(row["message"], row["target"]) == "out"


def _parse_dt(dt_str: str) -> Optional[datetime]:
    try:
        return datetime.strptime((dt_str or "")[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _merge(intervals: List[Interval]) -> List[Interval]:
    """Sorted, with overlapping intervals joined so no time is counted twice."""
    merged: List[Interval] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def watch_intervals(presence_rows: List[dict], now: datetime) -> Dict[str, List[Interval]]:
    """{callsign: [(start, end)]}: when each station was really on watch.
    A check-in ends at the next check-out, after CHECKIN_EXPIRE_HOURS, or now,
    whichever comes first."""
    ins: Dict[str, List[datetime]] = defaultdict(list)
    outs: Dict[str, List[datetime]] = defaultdict(list)
    for r in presence_rows:
        cs = (r["from_callsign"] or "").strip().upper()
        dt = _parse_dt(r["datetime"])
        if cs and dt is not None and dt < now:
            (outs if _is_checkout(r) else ins)[cs].append(dt)
    return {cs: _merge([(start, min([start + timedelta(hours=CHECKIN_EXPIRE_HOURS), now]
                                    + [out for out in outs[cs] if out > start]))
                        for start in starts])
            for cs, starts in ins.items()}


def hours_within(merged: List[Interval], start: datetime, end: datetime) -> float:
    """Hours of merged intervals that fall between start and end."""
    return sum(max(0.0, (min(e, end) - max(s, start)).total_seconds())
               for s, e in merged) / 3600.0


def coverage_text(covered: float, total: float) -> str:
    """"7.5 of 24 hrs 31% coverage"."""
    pct = int(100 * covered / total + 1e-6) if total else 0
    return f"{round(covered, 1):g} of {round(total, 1):g} hrs {pct}% coverage"


def compute_presence(rows: List[dict], max_hours: Optional[float],
                     now: Optional[datetime] = None):
    """Split check-in / check-out messages into (on_watch, signed_out, latest_in, latest_out).

    on_watch / signed_out: [(callsign, datetime)] newest first.
    On Watch: the latest check-in is under CHECKIN_EXPIRE_HOURS old, newer than
    any check-out, and inside the Show window. Signed Out: the latest action is
    a check-out inside the Show window. latest_in / latest_out: {callsign: newest
    check-in / check-out}, at any age."""
    now = now or _utc_now()
    latest_in: Dict[str, str] = {}
    latest_out: Dict[str, str] = {}
    for r in rows:
        cs = (r["from_callsign"] or "").strip().upper()
        dt = r["datetime"] or ""
        if not cs:
            continue
        latest = latest_out if _is_checkout(r) else latest_in
        if dt > latest.get(cs, ""):
            latest[cs] = dt

    on_watch, seen = [], set()
    for cs, dt in latest_in.items():
        hours = hours_since(dt, now)
        if hours is None or hours > CHECKIN_EXPIRE_HOURS:
            continue
        if latest_out.get(cs, "") > dt or not _within(dt, max_hours, now):
            continue
        seen.add(cs)
        on_watch.append((cs, dt))
    signed_out = [(cs, dt) for cs, dt in latest_out.items()
                  if cs not in seen and _within(dt, max_hours, now)]
    on_watch.sort(key=lambda x: x[1], reverse=True)
    signed_out.sort(key=lambda x: x[1], reverse=True)
    return on_watch, signed_out, latest_in, latest_out


def activity_counts(rows: List[dict], date_from: str = "", date_to: str = "",
                    presence_rows: Optional[List[dict]] = None,
                    now: Optional[datetime] = None) -> Dict[str, dict]:
    """{callsign: {"created", "claimed", "answered", "checked_in", "hours", "last"}} from the
    RFI traffic and Watch Floor check-ins in a date range.
    A close or a report is neither a claim nor an answer (a report still counts
    as being heard). hours is whole hours on watch within the range."""
    counts: Dict[str, dict] = {}

    def rec_for(cs: str) -> dict:
        return counts.setdefault(cs, {"created": 0, "claimed": 0, "answered": 0,
                                      "checked_in": 0, "hours": 0, "last": ""})

    def in_range(dt: str) -> bool:
        day = (dt or "")[:10]
        if date_from and day and day < date_from:
            return False
        if date_to and day and day > date_to:
            return False
        return True

    for r in rows:
        dt = r.get("datetime") or ""
        if not in_range(dt):
            continue
        cs = (r.get("from_callsign") or "").strip().upper()
        if not cs:
            continue
        message = r.get("message") or ""
        if r.get("rfi") not in (1, 2) and not is_report(message):
            continue                # only quotes a report: not this station's activity
        rec = rec_for(cs)
        if r.get("rfi") == 1:
            rec["created"] += 1
        elif r.get("rfi") == 2:
            if is_close(message) or is_report(message):
                pass
            elif is_claim(message):
                rec["claimed"] += 1
            else:
                rec["answered"] += 1
        if dt > rec["last"]:
            rec["last"] = dt

    for r in (presence_rows or []):
        if _is_checkout(r):
            continue
        dt = r.get("datetime") or ""
        if not in_range(dt):
            continue
        cs = (r.get("from_callsign") or "").strip().upper()
        if not cs:
            continue
        rec = rec_for(cs)
        rec["checked_in"] += 1
        if dt > rec["last"]:
            rec["last"] = dt

    # A check-in before the range can still have hours inside it.
    start = _parse_dt(f"{date_from} 00:00:00") or datetime.min
    last_day = _parse_dt(f"{date_to} 00:00:00")
    end = last_day + timedelta(days=1) if last_day else datetime.max
    for cs, merged in watch_intervals(presence_rows or [], now or _utc_now()).items():
        hours = hours_within(merged, start, end)
        if hours > 0:
            rec_for(cs)["hours"] = int(round(hours))
    return counts


# =============================================================================
# Database / config
# =============================================================================

def _connect_ro(path: str) -> sqlite3.Connection:
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


# messages.rfi values the Watch Floor lists: RFI (1), reply (2), Watcher Report (4).
_RFI_WHERE = f"rfi IN (1, 2, {RFI_WATCHER_REPORT})"


def read_rfi_rows(path: str) -> List[dict]:
    """Read every RFI, RFI reply and Watcher Report row (RFI traffic is small, so
    there is no row limit that could split an RFI from its replies). Read-only.
    Watcher Reports are the rows saved with rfi = 4."""
    conn = _connect_ro(path)
    try:
        rows = conn.execute(
            "SELECT id, global_id, msg_id, datetime, from_callsign, target, message, rfi "
            "FROM messages WHERE " + _RFI_WHERE + " ORDER BY datetime DESC",
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def read_rfi_signature(path: str) -> Tuple[int, int]:
    """(row count, highest id) of the RFI traffic and Watcher Reports: changes
    when any arrives or is deleted."""
    conn = _connect_ro(path)
    try:
        count, max_id = conn.execute(
            "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM messages WHERE " + _RFI_WHERE,
        ).fetchone()
    finally:
        conn.close()
    return count, max_id


def read_presence_rows(path: str) -> List[dict]:
    """Every Watch Floor check-in and check-out message. Read-only."""
    conn = _connect_ro(path)
    try:
        rows = conn.execute(
            "SELECT id, msg_id, from_callsign, target, datetime, message FROM messages"
            " WHERE message LIKE ? OR message LIKE ?",
            (f"%{WATCH_CHECKIN_TAG}%", f"%{WATCH_CHECKOUT_TAG}%"),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows if watch_presence(r["message"], r["target"])]


def read_notices(path: str) -> List[dict]:
    """Watcher Notices: messages to the WATCHER group containing "Notice*", newest first."""
    conn = _connect_ro(path)
    try:
        rows = conn.execute(
            "SELECT id, msg_id, datetime, from_callsign, target, message FROM messages"
            " WHERE UPPER(REPLACE(COALESCE(target, ''), '@', '')) = ?"
            "   AND UPPER(COALESCE(message, '')) LIKE ?"
            " ORDER BY datetime DESC LIMIT 200",
            (WATCHERS_GROUP, f"%{NOTICE_PREFIX.upper()}%"),
        ).fetchall()
    finally:
        conn.close()
    return [dict(r) for r in rows]


def _cfg_get(key: str, default: str = "") -> str:
    return read_config(CONFIG_FILE).get(CONFIG_SECTION, key, fallback=default)


def _cfg_set(key: str, value: str) -> None:
    config = read_config(CONFIG_FILE)
    if not config.has_section(CONFIG_SECTION):
        config.add_section(CONFIG_SECTION)
    config.set(CONFIG_SECTION, key, value)
    write_config(config, CONFIG_FILE)


def load_roster() -> List[dict]:
    """The Watcher roster: [{"callsign", "first_name", "group"}]."""
    try:
        data = json.loads(_cfg_get(CONFIG_KEY_ROSTER, "[]") or "[]")
    except ValueError:
        return []
    roster = []
    for e in data if isinstance(data, list) else []:
        if isinstance(e, dict) and str(e.get("callsign", "")).strip():
            roster.append({
                "callsign": str(e["callsign"]).strip().upper(),
                "first_name": str(e.get("first_name", "")).strip(),
                "group": str(e.get("group", "")).strip(),
            })
    return roster


def save_roster(roster: List[dict]) -> None:
    _cfg_set(CONFIG_KEY_ROSTER, json.dumps(roster))


def my_callsign() -> str:
    """This station's callsign from CommStat's User Settings ("" when unset)."""
    return get_internet_user_settings()[0]


# =============================================================================
# Date picker
# =============================================================================

def pick_date(parent, title: str, current: str, panel_bg: str, panel_fg: str,
              prog_bg: str, prog_fg: str) -> Optional[str]:
    """Styled calendar popup. Returns "YYYY-MM-DD", "" (Clear), or None (Cancel)."""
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
        d = QDate.fromString(current, "yyyy-MM-dd")
        if d.isValid():
            cal.setSelectedDate(d)
    body.addWidget(cal)

    result = {"value": None}

    def _finish(value):
        result["value"] = value
        dlg.accept()

    cal.activated.connect(lambda d: _finish(d.toString("yyyy-MM-dd")))

    btn_row = QHBoxLayout()
    btn_row.setSpacing(8)
    clear_btn = make_button("Clear", COLOR_BTN_GRAY, 80)
    clear_btn.clicked.connect(lambda: _finish(""))
    btn_row.addWidget(clear_btn)
    btn_row.addStretch()
    ok_btn = make_button("OK", COLOR_BTN_GREEN, 80)
    ok_btn.clicked.connect(lambda: _finish(cal.selectedDate().toString("yyyy-MM-dd")))
    btn_row.addWidget(ok_btn)
    cancel_btn = make_button("Cancel", COLOR_BTN_CLOSE, 80)
    cancel_btn.clicked.connect(dlg.reject)
    btn_row.addWidget(cancel_btn)
    body.addLayout(btn_row)

    dlg.exec_()
    dlg.deleteLater()
    return result["value"]


# =============================================================================
# Shared dialog pieces
# =============================================================================

def _make_label(text: str, fg: str, bold: bool = False, size: int = 13) -> QLabel:
    lbl = QLabel(text)
    weight = " font-weight:bold;" if bold else ""
    lbl.setStyleSheet(
        f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:{size}px;{weight}"
        f" color:{fg}; background:transparent; }}"
    )
    return lbl


def _make_table(headers: List[str], data_bg: str, data_fg: str) -> QTableWidget:
    """Read-only, row-select table in the standard dialog style."""
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setStyleSheet(dialog_table_qss(data_bg, data_fg))
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setWordWrap(False)
    table.setShowGrid(False)
    return table


class _SortItem(QTableWidgetItem):
    """A table cell that sorts by its UserRole value when one is set (e.g. the
    stored "YYYY-MM-DD HH:MM:SS" behind a "Nov-24  21:10" display)."""

    def __lt__(self, other) -> bool:
        mine, theirs = self.data(Qt.UserRole), other.data(Qt.UserRole)
        if mine is not None and theirs is not None:
            return mine < theirs
        return super().__lt__(other)


def _fill_table(table: QTableWidget, rows: List[List], align=None,
                mono_cols: Optional[set] = None) -> None:
    """Replace a table's contents. align: {column: Qt alignment}.
    mono_cols: main-grid style, Roboto except these Kode Mono (message) columns;
    None = Kode Mono everywhere (the dialog tables).
    A value can be a number (sorts numerically) or a (text, sort key) pair.
    Turn sorting off on the table while filling, or rows move mid-fill."""
    mono = QtGui.QFont(FONT_MONO)
    mono.setPixelSize(13)
    roboto = QtGui.QFont(FONT_ROBOTO)
    roboto.setPixelSize(13)
    table.setRowCount(len(rows))
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            item = _SortItem()
            if isinstance(value, tuple):
                item.setText(str(value[0]))
                item.setData(Qt.UserRole, value[1])
            elif isinstance(value, (int, float)):
                item.setData(Qt.DisplayRole, value)
            else:
                item.setText("" if value is None else str(value))
            item.setFont(mono if mono_cols is None or c in mono_cols else roboto)
            if align and c in align:
                item.setTextAlignment(align[c] | Qt.AlignVCenter)
            table.setItem(r, c, item)


def _style_links(table: QTableWidget, col: int, rows: Optional[List[int]] = None) -> None:
    """Style a column's callsigns as links, like the clickable callsigns in
    CommStat's message table (clicking opens the QRZ / message detail).
    rows: only these rows (default: all)."""
    for r in (range(table.rowCount()) if rows is None else rows):
        item = table.item(r, col)
        if item is None or not item.text():
            continue
        font = item.font()
        font.setUnderline(True)
        item.setFont(font)
        # The link color is adjusted to stay readable on whatever is behind it.
        brush = item.background()
        behind = (brush.color().name() if brush.style() != Qt.NoBrush
                  else DEFAULT_COLORS.get("data_background", "#F5EDD7"))
        item.setForeground(QtGui.QColor(theme.readable_on(_LINK_COLOR, behind, theme.MIN_TEXT_CONTRAST)))
        item.setToolTip("Open QRZ details and this message")


def apply_main_grid_style(table: QTableWidget, colors: dict) -> None:
    """CommStat's grid look (MainWindow._setup_table_widget): its stylesheet with
    no cell padding (so the same 30 px rows), grid lines, and a 30 px header in
    the title-bar colors. colors: data_bg, data_fg, title_bg, title_fg."""
    title_bg = colors.get("title_bg") or DEFAULT_COLORS.get("title_bar_background", "#F07800")
    title_fg = colors.get("title_fg") or DEFAULT_COLORS.get("title_bar_foreground", "#FFFFFF")
    table.setStyleSheet(f"""
        QTableWidget {{
            background-color: {colors["data_bg"]};
            color: {colors["data_fg"]};
            font-family: Roboto;
            font-size: 13px;
            gridline-color: {COLOR_GRID_LINE};
            border: 1px solid {COLOR_GRID_LINE};
        }}
        QTableWidget QHeaderView::section {{
            background-color: {title_bg};
            color: {title_fg};
            font-family: Roboto;
            font-weight: bold;
            padding: 4px;
            border: 1px solid {title_bg};
        }}
        QTableWidget::item:selected {{
            background-color: {COLOR_SELECTION_BG};
            color: {COLOR_SELECTION_FG};
        }}
        QToolTip {{
            background-color: {COLOR_TOOLTIP_BG};
            color: {COLOR_TOOLTIP_FG};
            border: 1px solid {COLOR_TOOLTIP_FG};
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
        }}
    """)
    table.horizontalHeader().setFixedHeight(30)
    table.setShowGrid(True)


def _bold_qrz_cached(table: QTableWidget, col: int, qrz_callsigns: set,
                     rows: Optional[List[int]] = None) -> None:
    """Bold a column's callsigns that are in the local QRZ cache, as
    CommStat's grids do (with the same tooltip)."""
    for r in (range(table.rowCount()) if rows is None else rows):
        item = table.item(r, col)
        if item is None or base_callsign(item.text()) not in qrz_callsigns:
            continue
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        item.setToolTip("Exists in QRZ local cache")


class _EqualStretchSplitter(QSplitter):
    """A splitter that gives every section the same share of a resize (QSplitter
    shares it in proportion to each section's size), so sections the user has
    dragged keep their difference while all grow and shrink by equal amounts."""

    def resizeEvent(self, event) -> None:
        before = self.sizes()
        super().resizeEvent(event)
        if not before or sum(before) <= 0 or self.count() == 0:
            return
        delta = sum(self.sizes()) - sum(before)
        if delta == 0:
            return
        n = self.count()
        mins = [max(self.widget(i).minimumSizeHint().height(), self.widget(i).minimumHeight())
                for i in range(n)]
        sizes = list(before)
        # Share the change equally; a section at its minimum stops shrinking
        # and the rest of the change is shared by the others.
        remaining, open_idx = delta, list(range(n))
        while remaining and open_idx:
            share, extra = divmod(abs(remaining), len(open_idx))
            sign = 1 if remaining > 0 else -1
            still_open = []
            for k, i in enumerate(open_idx):
                step = sign * (share + (1 if k < extra else 0))
                new = sizes[i] + step
                if new < mins[i]:
                    step = mins[i] - sizes[i]       # shrink only to the minimum
                    new = mins[i]
                else:
                    still_open.append(i)
                sizes[i] = new
                remaining -= step
            if still_open == open_idx:
                break
            open_idx = still_open
        self.setSizes(sizes)


class _ColumnFilterBar(QWidget):
    """A strip above a table whose widgets are kept exactly over their columns:
    each widget gets its column's x-position and width, and follows column
    resizing, window resizing and horizontal scrolling. A key may be a column
    or a (first, last) column span."""

    _GAP = 2        # px inset on each side, so neighbouring boxes don't touch

    def __init__(self, parent=None):
        super().__init__(parent)
        self._table: Optional[QTableWidget] = None
        self._widgets: Dict = {}

    def attach(self, table: QTableWidget, widgets: Dict) -> None:
        self._table, self._widgets = table, widgets
        height = 0
        for w in widgets.values():
            w.setParent(self)
            w.show()
            height = max(height, w.sizeHint().height(), w.minimumHeight())
        self.setFixedHeight(height)
        header = table.horizontalHeader()
        header.sectionResized.connect(lambda *_: self.reposition())
        header.sectionMoved.connect(lambda *_: self.reposition())
        header.geometriesChanged.connect(self.reposition)
        table.horizontalScrollBar().valueChanged.connect(lambda *_: self.reposition())
        self.reposition()

    def reposition(self) -> None:
        if self._table is None:
            return
        header = self._table.horizontalHeader()
        viewport = self._table.viewport()
        # Viewport x=0 in this bar's coordinates (they share a parent, but
        # mapping through global coordinates also covers frames and margins).
        origin = self.mapFromGlobal(viewport.mapToGlobal(QPoint(0, 0))).x()
        right_edge = origin + viewport.width()
        for key, w in self._widgets.items():
            first, last = key if isinstance(key, tuple) else (key, key)
            cols = [c for c in range(first, last + 1) if not header.isSectionHidden(c)]
            if not cols:
                w.hide()
                continue
            left = origin + header.sectionViewportPosition(cols[0]) + self._GAP
            width = (header.sectionViewportPosition(cols[-1]) + header.sectionSize(cols[-1])
                     - header.sectionViewportPosition(cols[0]) - 2 * self._GAP)
            # Clip to the visible part of the table (scrolled-off columns).
            visible_left, visible_right = max(left, origin), min(left + width, right_edge)
            if visible_right - visible_left < 12:
                w.hide()
                continue
            w.setGeometry(visible_left, 0, visible_right - visible_left, self.height())
            w.show()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.reposition()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.reposition()


class _ThemedDialog(QDialog):
    """Modal dialog with the Watch Floor's colors and title strip."""

    def __init__(self, title: str, colors: dict, parent=None, help_topic="rfi.watch-floor"):
        super().__init__(parent)
        self.colors = colors
        apply_standard_dialog_chrome(self, title)
        self.setStyleSheet(f"QDialog {{ background-color:{colors['panel_bg']}; }}")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(15, 15, 15, 15)
        self.body.setSpacing(10)
        # Retain the detailed legacy Help's own navigation; working dialogs
        # receive the shared viewer without changing their modal operation.
        title_strip = make_title_strip(title, colors["prog_bg"], colors["prog_fg"])
        if help_topic is None:
            self.body.addWidget(title_strip)
        else:
            bind_context_help(self, help_topic)
            self.body.addWidget(title_strip)

    def add_help_to_footer(self, footer) -> None:
        """Put only the new contextual control at the start of the footer."""
        topic = self.property("helpTopic")
        if topic:
            footer.insertWidget(0, make_context_help_button(self, topic, self.windowTitle()))

    def label(self, text: str, bold: bool = False, muted: bool = False) -> QLabel:
        return _make_label(text, _MUTED_FG if muted else self.colors["panel_fg"], bold)


class RosterEntryDialog(_ThemedDialog):
    """Add or edit one roster entry. The callsign is fixed when given."""

    def __init__(self, colors: dict, entry: Optional[dict] = None,
                 lock_callsign: bool = False, parent=None):
        # A full entry (with a first name field) is being edited; a bare callsign is new.
        super().__init__("Edit Watcher" if entry and "first_name" in entry else "Add Watcher",
                         colors, parent)
        entry = entry or {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        self.callsign = make_input(widget=UpperCaseLineEdit(), max_len=12,
                                   default=entry.get("callsign", ""), read_only=lock_callsign)
        self.first_name = make_input(max_len=30, default=entry.get("first_name", ""))
        self.group = make_input(widget=UpperCaseLineEdit(), max_len=20, default=entry.get("group", ""))
        for row, (caption, edit) in enumerate((("Callsign:", self.callsign),
                                               ("First Name:", self.first_name),
                                               ("Group:", self.group))):
            grid.addWidget(self.label(caption, bold=True), row, 0)
            edit.setFixedWidth(220)
            grid.addWidget(edit, row, 1)
        self.body.addLayout(grid)

        btns = QHBoxLayout()
        btns.addStretch()
        save_btn = make_button("Save", COLOR_BTN_GREEN, 80)
        save_btn.clicked.connect(self._save)
        btns.addWidget(save_btn)
        cancel_btn = make_button("Cancel", COLOR_BTN_CLOSE, 80)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)
        self.add_help_to_footer(btns)
        self.body.addLayout(btns)
        (self.first_name if lock_callsign else self.callsign).setFocus()

    def _save(self) -> None:
        if not self.callsign.text().strip():
            show_info(self, "Enter a callsign.", "Roster")
            return
        self.accept()

    def entry(self) -> dict:
        return {"callsign": self.callsign.text().strip().upper(),
                "first_name": self.first_name.text().strip(),
                "group": self.group.text().strip().upper()}


def edit_roster_entry(parent, colors: dict, entry: Optional[dict] = None,
                      lock_callsign: bool = False) -> Optional[dict]:
    """Run RosterEntryDialog; returns the entry, or None when cancelled."""
    dlg = RosterEntryDialog(colors, entry, lock_callsign, parent)
    result = dlg.entry() if dlg.exec_() == QDialog.Accepted else None
    dlg.deleteLater()
    return result


def upsert_roster(roster: List[dict], entry: dict, replace: str = "") -> List[dict]:
    """Roster with entry added; drops any old entry for its callsign (and for replace)."""
    drop = {entry["callsign"], (replace or "").upper()}
    return [e for e in roster if e["callsign"] not in drop] + [entry]


class RosterDialog(_ThemedDialog):
    """Manage the Watcher roster (stored in config.ini)."""

    def __init__(self, colors: dict, parent=None):
        super().__init__("Watcher Roster", colors, parent)
        self.resize(560, 520)
        self.roster = load_roster()
        mine = my_callsign() or "(not set)"
        self.body.addWidget(self.label(
            f"My Callsign: {mine}   (from CommStat's User Settings; used for the On Watch reminder)",
            muted=True))

        self.table = _make_table(["Callsign", "First Name", "Group"],
                                 colors["data_bg"], colors["data_fg"])
        apply_main_grid_style(self.table, colors)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)       # callsign A→Z
        self.table.doubleClicked.connect(lambda _i: self._edit())
        self.body.addWidget(self.table, 1)

        btns = QHBoxLayout()
        for text, color, slot in (("Add", COLOR_BTN_GREEN, self._add),
                                  ("Edit", COLOR_BTN_BLUE, self._edit),
                                  ("Delete", COLOR_BTN_RED, self._delete)):
            b = make_button(text, color, 80)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch()
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        self.add_help_to_footer(btns)
        self.body.addLayout(btns)
        self._refresh()

    def _refresh(self) -> None:
        self.roster.sort(key=lambda e: e["callsign"])
        header = self.table.horizontalHeader()
        col, order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        self.table.setSortingEnabled(False)
        _fill_table(self.table, [[e["callsign"], e["first_name"], e["group"]] for e in self.roster],
                    mono_cols=set())
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(col, order)                 # keep the user's sort

    def _selected(self) -> Optional[dict]:
        """The selected entry, found by callsign: the table can be sorted, so
        its row numbers do not match self.roster."""
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        callsign = item.text() if item else ""
        return next((e for e in self.roster if e["callsign"] == callsign), None)

    def _store(self) -> None:
        save_roster(self.roster)
        self._refresh()

    def _add(self) -> None:
        entry = edit_roster_entry(self, self.colors)
        if entry:
            self.roster = upsert_roster(self.roster, entry)
            self._store()

    def _edit(self) -> None:
        old = self._selected()
        if old is None:
            show_info(self, "Select a Watcher first.", "Roster")
            return
        entry = edit_roster_entry(self, self.colors, old)
        if entry:
            self.roster = upsert_roster(self.roster, entry, replace=old["callsign"])
            self._store()

    def _delete(self) -> None:
        old = self._selected()
        if old is None:
            show_info(self, "Select a Watcher first.", "Roster")
            return
        if confirm(self, "Roster", f"Remove {old['callsign']} from the roster?"):
            self.roster = [e for e in self.roster if e["callsign"] != old["callsign"]]
            self._store()


class ActivityReportDialog(_ThemedDialog):
    """RFIs created, claims, answers and check-ins per station for a date range."""

    HEADERS = ("Callsign", "Name", "Created", "Claimed", "Answered", "Checked In", "Hours", "Last Heard")

    def __init__(self, rows: List[dict], colors: dict, date_from: str = "",
                 date_to: str = "", presence_rows: Optional[List[dict]] = None,
                 parent=None):
        super().__init__("Activity Report", colors, parent)
        self.resize(840, 560)
        self.rows = rows
        self.presence_rows = presence_rows or []
        self.date_from, self.date_to = date_from, date_to

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.from_btn = make_button(date_from or _FROM_LABEL, COLOR_BTN_BLUE, 120)
        self.from_btn.clicked.connect(lambda: self._pick("from"))
        ctrl.addWidget(self.from_btn)
        self.to_btn = make_button(date_to or _TO_LABEL, COLOR_BTN_BLUE, 120)
        self.to_btn.clicked.connect(lambda: self._pick("to"))
        ctrl.addWidget(self.to_btn)
        ctrl.addStretch()
        # Report buttons, far right
        print_btn = make_button("Print", "#6a1b9a", 110)
        print_btn.setToolTip("Open the report as a PDF, ready to print")
        print_btn.clicked.connect(self._print_report)
        ctrl.addWidget(print_btn)
        csv_btn = make_button("Save CSV", COLOR_BTN_GREEN, 100)
        csv_btn.setToolTip("Save the report as a CSV file (you choose the location)")
        csv_btn.clicked.connect(self._save_csv)
        ctrl.addWidget(csv_btn)
        self.body.addLayout(ctrl)

        self.table = _make_table(list(self.HEADERS), colors["data_bg"], colors["data_fg"])
        apply_main_grid_style(self.table, colors)
        header = self.table.horizontalHeader()
        for col, width in enumerate((100, 140, 80, 85, 85, 90, 70)):
            self.table.setColumnWidth(col, width)
        header.setSectionResizeMode(len(self.HEADERS) - 1, QHeaderView.Stretch)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.AscendingOrder)       # callsign A→Z
        self.body.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        self.summary = self.label("", muted=True)
        bottom.addWidget(self.summary)
        bottom.addStretch()
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.accept)
        bottom.addWidget(close_btn)
        self.add_help_to_footer(bottom)
        self.body.addLayout(bottom)
        self._build()

    def _pick(self, which: str) -> None:
        title = _FROM_LABEL if which == "from" else _TO_LABEL
        current = self.date_from if which == "from" else self.date_to
        c = self.colors
        value = pick_date(self, title, current, c["panel_bg"], c["panel_fg"], c["prog_bg"], c["prog_fg"])
        if value is None:
            return
        (self.from_btn if which == "from" else self.to_btn).setText(value or title)
        if which == "from":
            self.date_from = value
        else:
            self.date_to = value
        self._build()

    def _build(self) -> None:
        counts = activity_counts(self.rows, self.date_from, self.date_to, self.presence_rows)
        roster = {e["callsign"]: e for e in load_roster()}
        blank = {"created": 0, "claimed": 0, "answered": 0, "checked_in": 0, "hours": 0, "last": ""}
        rows = []
        for cs in set(roster) | set(counts):
            rec = counts.get(cs, blank)
            name = f"{_ROSTER_STAR} {roster[cs]['first_name']}".strip() if cs in roster else ""
            rows.append([cs, name, rec["created"], rec["claimed"], rec["answered"], rec["checked_in"],
                         rec["hours"],
                         (RFIWatchFloorWindow._display_datetime(rec["last"]), rec["last"])])
        header = self.table.horizontalHeader()
        col, order = header.sortIndicatorSection(), header.sortIndicatorOrder()
        self.table.setSortingEnabled(False)       # no re-sorting while filling
        _fill_table(self.table, rows, align={c: Qt.AlignCenter for c in (2, 3, 4, 5, 6)},
                    mono_cols=set())
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(col, order)       # keep the user's sort across date changes
        if not rows:
            self.summary.setText("No stations found in this date range.")
        else:
            self.summary.setText(f"{len(rows)} stations  |  click a header to sort  |  "
                                 f"{_ROSTER_STAR} = on your roster")

    def _table_rows(self) -> List[List[str]]:
        """The table's text, in its current (sorted) order."""
        return [[(self.table.item(r, c).text() if self.table.item(r, c) else "")
                 for c in range(self.table.columnCount())]
                for r in range(self.table.rowCount())]

    def _save_csv(self) -> None:
        """Save the table, in its current sort, as a CSV the user places."""
        if self.table.rowCount() == 0:
            show_info(self, "No stations to save in this date range.", "Activity Report")
            return
        start = os.path.join(os.path.expanduser("~"), "activity_report.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Save Activity Report as CSV", start,
                                              "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            # utf-8-sig so Excel shows the roster star correctly
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(self.HEADERS)
                writer.writerows(self._table_rows())
        except OSError as e:
            show_error(self, f"Could not save the CSV:\n\n{e}", "Save CSV")
            return
        show_info(self, f"Saved:\n{path}", "CSV Saved")

    def _print_report(self) -> None:
        """Write the table, in its current sort, to a US Letter PDF and open it."""
        if self.table.rowCount() == 0:
            show_info(self, "No stations to report in this date range.", "Activity Report")
            return
        esc = html.escape
        body_rows = []
        for row in self._table_rows():
            cells = "".join(("<td class='num'>" if 2 <= i <= 6 else "<td>") + esc(v) + "</td>"
                            for i, v in enumerate(row))
            body_rows.append(f"  <tr>{cells}</tr>")
        title = "RFI Watch Floor — Activity Report"
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  /* Page margins come from the PDF layout. */
  body {{ font-family: Roboto, "Segoe UI", Arial, sans-serif; margin: 0; color: #222; }}
  /* Title matches the RFI Watcher Report and Status Report PDFs. */
  h1 {{ margin: 0 0 0.25rem 0; font-size: 28px; font-weight: bold; color: #9b2335; }}
  .meta {{ color: #555; margin-bottom: 1.5rem; font-size: 0.95rem; }}
  /* A compact grid: one line per station, Name takes the spare width. */
  table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
  th, td {{ border: 1px solid #ccc; padding: 3px 8px; text-align: left; white-space: nowrap; }}
  th {{ background: #f5f5f5; font-weight: 600; }}
  th:nth-child(2) {{ width: 100%; }}
  thead {{ display: table-header-group; }}
  tr {{ page-break-inside: avoid; }}
  tr:nth-child(even) {{ background: #fafafa; }}
  .num {{ text-align: center; }}
</style>
</head>
<body>
<h1>{title}</h1>
<div class="meta">
  Date range: {esc(self.date_from or "beginning")} to {esc(self.date_to or "today")}<br>
  Generated: {_utc_now().strftime("%Y-%m-%d %H:%M UTC")}<br>
  Stations: {len(body_rows)}
</div>
<table>
<thead><tr>{"".join(f"<th>{esc(h)}</th>" for h in self.HEADERS)}</tr></thead>
<tbody>
{chr(10).join(body_rows)}
</tbody>
</table>
</body>
</html>
"""
        from rfi_watcher_reports import print_html_as_pdf
        print_html_as_pdf(self, page, "rfi_activity_report_", "Activity Report")


class CoverageHistoryDialog(_ThemedDialog):
    """How much of each UTC day had at least one station on watch."""

    HEADERS = ("Date", "Coverage")

    def __init__(self, presence_rows: List[dict], colors: dict, parent=None):
        super().__init__("Coverage History", colors, parent)
        self.resize(460, 520)
        self.rows = self.daily_coverage(presence_rows, _utc_now())
        self.body.addWidget(self.label("Daily coverage (UTC)", bold=True))

        table = _make_table(list(self.HEADERS), colors["data_bg"], colors["data_fg"])
        apply_main_grid_style(table, colors)
        table.setColumnWidth(0, 140)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        _fill_table(table, self.rows, mono_cols=set())
        self.table = table
        self.body.addWidget(table, 1)

        btns = QHBoxLayout()
        csv_btn = make_button("Export CSV", COLOR_BTN_GREEN, 110)
        csv_btn.clicked.connect(self._save_csv)
        btns.addWidget(csv_btn)
        btns.addStretch()
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        self.add_help_to_footer(btns)
        self.body.addLayout(btns)

    @staticmethod
    def daily_coverage(presence_rows: List[dict], now: datetime) -> List[List[str]]:
        """[date, coverage] from the first check-in's day to today. Today is
        measured against the hours that have passed so far."""
        merged = _merge([iv for ivs in watch_intervals(presence_rows, now).values() for iv in ivs])
        if not merged:
            return []
        rows = []
        day = merged[0][0].replace(hour=0, minute=0, second=0, microsecond=0)
        while day < now:
            end = min(day + timedelta(days=1), now)
            total = (end - day).total_seconds() / 3600.0
            rows.append([day.strftime("%a %Y-%m-%d"),
                         coverage_text(hours_within(merged, day, end), total)])
            day += timedelta(days=1)
        return rows

    def _save_csv(self) -> None:
        start = os.path.join(os.path.expanduser("~"), "coverage_history.csv")
        path, _ = QFileDialog.getSaveFileName(self, "Save Coverage History as CSV", start,
                                              "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(self.HEADERS)
                writer.writerows(self.rows)
        except OSError as e:
            show_error(self, f"Could not save the CSV:\n\n{e}", "Save CSV")
            return
        show_info(self, f"Saved:\n{path}", "CSV Saved")


class CheckInDialog(_ThemedDialog):
    """Ask for an optional frequency before a check-in is sent."""

    def __init__(self, colors: dict, parent=None):
        super().__init__("Check In", colors, parent)
        self.body.addWidget(self.label("If you are monitoring RF, enter the frequency in MHz.\n"
                                       "If you are only monitoring over the internet, leave it blank."))
        row = QHBoxLayout()
        row.addWidget(self.label("Frequency:", bold=True))
        self.freq = make_input("7.110", _cfg_get(CONFIG_KEY_CHECKIN_FREQ).strip(), max_len=11)
        self.freq.setFixedWidth(120)
        row.addWidget(self.freq)
        row.addStretch()
        self.body.addLayout(row)

        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = make_button("Check In", COLOR_BTN_GREEN, 90)
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._ok)
        btns.addWidget(ok_btn)
        cancel_btn = make_button("Cancel", COLOR_BTN_CLOSE, 80)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)
        self.add_help_to_footer(btns)
        self.body.addLayout(btns)
        self.freq.setFocus()
        self.freq.selectAll()

    def _ok(self) -> None:
        freq = self.freq.text().strip()
        if freq and not _FREQ_RE.fullmatch(freq):
            show_info(self, "Enter the frequency in MHz, for example 7.110, or leave it blank.", "Check In")
            self.freq.setFocus()
            return
        _cfg_set(CONFIG_KEY_CHECKIN_FREQ, freq)
        self.accept()

    def message(self) -> str:
        return f"{WATCH_CHECKIN_TAG} {self.freq.text().strip()}".strip()


class WatchFloorHelpDialog(_ThemedDialog):
    """Help with a searchable topic list on the left."""

    def __init__(self, colors: dict, parent=None):
        super().__init__("RFI Watch Floor Help", colors, parent, help_topic=None)
        self.resize(860, 600)
        # Plain text of each topic, so Search also finds words inside the pages.
        self._plain = [(title + " " + html.unescape(re.sub(r"<[^>]+>", "", page))).lower()
                       for title, page in _HELP_TOPICS]
        panes = QHBoxLayout()
        panes.setSpacing(8)

        side = QVBoxLayout()
        self.search = make_input("Search help...")
        self.search.setFixedWidth(210)
        self.search.textChanged.connect(self._filter)
        side.addWidget(self.search)
        self.topics = QListWidget()
        self.topics.setFixedWidth(210)
        self.topics.addItems([title for title, _page in _HELP_TOPICS])
        self.topics.setStyleSheet(
            f"QListWidget {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; outline:0;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
            f"QListWidget::item {{ border:none; padding:6px; }}"
            f"QListWidget::item:selected {{ background-color:{COLOR_SELECTION_BG}; color:{COLOR_SELECTION_FG}; }}"
        )
        self.topics.currentRowChanged.connect(self._show_topic)
        side.addWidget(self.topics, 1)
        panes.addLayout(side)

        self.page = QTextBrowser()
        self.page.setOpenLinks(False)
        self.page.setStyleSheet(
            f"QTextBrowser {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:10px;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
        )
        panes.addWidget(self.page, 1)
        self.body.addLayout(panes, 1)

        btns = QHBoxLayout()
        btns.addStretch()
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(self.accept)
        btns.addWidget(close_btn)
        self.add_help_to_footer(btns)
        self.body.addLayout(btns)
        self.topics.setCurrentRow(0)

    def _show_topic(self, row: int) -> None:
        if row < 0:
            return
        title, page = _HELP_TOPICS[row]
        self.page.setHtml(themed_help_html(
            f'<div style="font-family: Roboto; font-size: 13px; color: #333333;"><h2>{title}</h2>{page}</div>'))

    def _filter(self, text: str) -> None:
        """List only the topics containing the text; keep a listed one open."""
        query = text.strip().lower()
        shown = [i for i, plain in enumerate(self._plain) if query in plain]
        for i in range(self.topics.count()):
            self.topics.item(i).setHidden(i not in shown)
        if shown and self.topics.currentRow() not in shown:
            self.topics.setCurrentRow(shown[0])


# =============================================================================
# Window
# =============================================================================

class RFIWatchFloorWindow(QDialog):
    """Modeless RFI Watch Floor window (Tools menu)."""

    def __init__(self, refresh_callback: Optional[Callable[[], None]] = None,
                 panel_bg: str = None, panel_fg: str = None,
                 prog_bg: str = None, prog_fg: str = None,
                 data_bg: str = None, data_fg: str = None, parent=None):
        # A standalone top-level window, not owned by CommStat's main window: an
        # owned window always stays in front of its owner (Windows), and the
        # Watch Floor must be able to sit in the background. The main window is
        # kept only for its TCP pool / rig info; CommStat closes this on exit.
        super().__init__(None)
        self._main_window = parent
        self.refresh_callback = refresh_callback
        self.panel_bg = panel_bg or DEFAULT_COLORS.get("module_background", "#E4E4E4")
        self.panel_fg = panel_fg or DEFAULT_COLORS.get("module_foreground", "#242424")
        self.prog_bg = prog_bg or DEFAULT_COLORS.get("menu_background", "#A52A2A")
        self.prog_fg = prog_fg or DEFAULT_COLORS.get("menu_foreground", "#FFFFFF")
        self.data_bg = data_bg or DEFAULT_COLORS.get("data_background", "#F5EDD7")
        self.data_fg = data_fg or DEFAULT_COLORS.get("data_foreground", "#000000")

        self.db_path = DATABASE_FILE        # CommStat's own database (constants.py)
        self._rows: List[dict] = []
        self._rows_by_id: Dict[int, dict] = {}
        self._matches: Dict[int, Tuple[str, bool]] = {}
        self._entry_by_row: Dict[int, dict] = {}    # table row -> entry
        self._status_filter = ""
        self._date_from = _cfg_get(CONFIG_KEY_DATE_FROM).strip()
        self._date_to = ""
        self.colors = {"panel_bg": self.panel_bg, "panel_fg": self.panel_fg,
                       "prog_bg": self.prog_bg, "prog_fg": self.prog_fg,
                       "data_bg": self.data_bg, "data_fg": self.data_fg,
                       "title_bg": self._main_color("title_bar_background"),
                       "title_fg": self._main_color("title_bar_foreground")}

        # Presence panel
        self._roster: Dict[str, dict] = {}
        self._notices: List[dict] = []
        self._presence_msgs: Dict[QTableWidget, List[Optional[dict]]] = {}   # table -> row messages
        self._presence_equalized = False
        self._my_callsign = my_callsign()
        self._expiry_warned = False
        self._expiry_warned_for = ""   # datetime of the check-in already warned about
        self._expiry_dlg: Optional[QDialog] = None      # the open 7-hour warning

        self._filter_timer = QTimer(self)
        self._filter_timer.setSingleShot(True)
        self._filter_timer.setInterval(FILTER_DELAY_MS)
        self._filter_timer.timeout.connect(self._render)

        self._signature: Optional[Tuple[int, int]] = None
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(AUTO_REFRESH_MS)
        self._poll_timer.timeout.connect(self._poll_for_changes)

        apply_standard_dialog_chrome(self, WINDOW_TITLE)
        # An ordinary window (no stay-on-top) with its own taskbar entry and
        # minimize / maximize buttons, so it can go behind other programs.
        self.setWindowFlags(Qt.Window | Qt.WindowTitleHint | Qt.WindowSystemMenuHint
                            | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint)
        self.setMinimumSize(750, 580)
        screen = None
        if parent is not None and isinstance(parent, QWidget):
            # Prefer the screen that contains the parent (multi-monitor safe).
            scr = None
            if hasattr(parent, "screen"):
                try:
                    scr = parent.screen()
                except Exception:
                    scr = None
            if scr is not None:
                try:
                    screen = scr.availableGeometry()
                except Exception:
                    screen = None
            if screen is None:
                try:
                    screen = QApplication.desktop().availableGeometry(parent)
                except Exception:
                    screen = None
        if screen is None:
            try:
                screen = QApplication.primaryScreen().availableGeometry()
            except Exception:
                screen = None
        if screen is not None:
            self.resize(min(_WIN_W, int(screen.width() * 0.95)), min(_WIN_H, int(screen.height() * 0.92)))
        else:
            self.resize(_WIN_W, _WIN_H)
        # Size and position from the last time it was closed (CommStat centers
        # the window only when nothing was saved).
        self.geometry_restored = self._restore_geometry()
        # Width the Presence panel adds to the window (panel + splitter handle).
        # Re-measured each time the panel is hidden; this is the first-use default.
        self._presence_extra = _PRESENCE_W + 20
        self.setStyleSheet(
            f"QDialog {{ background-color:{self.panel_bg}; }}"
            f"QLabel {{ color:{self.panel_fg}; font-family:{FONT_ROBOTO_STACK}; font-size:13px; }}"
            # Splitter dividers blend into the background; they show only on hover.
            f"QSplitter::handle {{ background-color:{self.panel_bg}; }}"
            f"QSplitter::handle:hover {{ background-color:#999999; }}"
            # Thin outline around each section (see _section).
            f"QFrame#{_SECTION_NAME} {{ border:1px solid {_SECTION_BORDER}; border-radius:6px; }}"
        )

        self._setup_ui()
        self._restore_presence_visibility()
        self.reload()
        self._poll_timer.start()

    # -------------------------------------------------------------------------
    # UI construction
    # -------------------------------------------------------------------------

    def _label(self, text: str, bold: bool = False, color: str = None, size: int = 13) -> QLabel:
        lbl = QLabel(text)
        weight = " font-weight:bold;" if bold else ""
        lbl.setStyleSheet(
            f"QLabel {{ font-family:{FONT_ROBOTO_STACK}; font-size:{size}px;{weight}"
            f" color:{color or self.panel_fg}; background:transparent; }}"
        )
        return lbl

    @staticmethod
    def _section(layout_cls=QVBoxLayout) -> Tuple[QFrame, QBoxLayout]:
        """An outlined section frame and its layout."""
        frame = QFrame()
        frame.setObjectName(_SECTION_NAME)
        lay = layout_cls(frame)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        return frame, lay

    def _setup_ui(self) -> None:
        body = QVBoxLayout(self)
        body.setContentsMargins(15, 15, 15, 10)
        body.setSpacing(10)

        # Left: controls, filters + RFI list, and Full Message.
        # Right: Presence.
        list_box, list_lay = self._section()
        list_lay.setSpacing(4)
        list_lay.addWidget(self._build_filters())
        list_lay.addWidget(self._build_table(), 1)
        self._attach_filters()
        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.addWidget(list_box)
        splitter.addWidget(self._build_detail())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        self.main_splitter = QSplitter(Qt.Horizontal)
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(8)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(10)
        bind_context_help(self, 'rfi.watch-floor')
        left_lay.addWidget(make_title_strip("RFI Watch Floor", self.prog_bg, self.prog_fg))
        left_lay.addLayout(self._build_controls())
        left_lay.addWidget(splitter, 1)
        self.main_splitter.addWidget(left)
        self.presence_panel = self._build_presence()
        self.main_splitter.addWidget(self.presence_panel)
        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setStretchFactor(1, 0)
        self.main_splitter.setSizes([max(400, self.width() - _PRESENCE_W), _PRESENCE_W])
        body.addWidget(self.main_splitter, 1)

        body.addLayout(self._build_buttons())

        self.status_lbl = self._label("", color=self.panel_fg)
        body.addWidget(self.status_lbl)

    def _build_controls(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(24)

        # Date range + Help underneath
        date_col = QVBoxLayout()
        date_col.setSpacing(6)

        date_btns = QHBoxLayout()
        date_btns.setSpacing(6)
        self.from_btn = make_button(self._date_from or _FROM_LABEL, COLOR_BTN_BLUE, 110)
        self.from_btn.clicked.connect(lambda: self._pick_date("from"))
        date_btns.addWidget(self.from_btn)
        self.to_btn = make_button(_TO_LABEL, COLOR_BTN_BLUE, 110)
        self.to_btn.clicked.connect(lambda: self._pick_date("to"))
        date_btns.addWidget(self.to_btn)
        date_col.addLayout(date_btns)

        # Help under From Date (Close is in the lower right, as in every module)
        under_btns = QHBoxLayout()
        under_btns.setSpacing(6)
        help_btn = make_button("Help", COLOR_BTN_HELP, 110)
        reuse_help_button(self, help_btn, self._on_help)
        under_btns.addWidget(help_btn)
        under_btns.addStretch()
        date_col.addLayout(under_btns)

        row.addLayout(date_col)
        row.setAlignment(date_col, Qt.AlignTop)

        # Status filters
        status_col = QVBoxLayout()
        status_col.setSpacing(4)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        self._status_btns = {}
        self._status_counts = {}
        for col, name in enumerate(FILTER_BUTTONS):
            btn = make_button(name, STATUS_BTN_COLORS[name], 105)
            btn.setStyleSheet(_status_btn_qss(name, False))
            btn.setToolTip(STATUS_DESCRIPTIONS[name])
            btn.clicked.connect(lambda _=False, n=name: self._toggle_status(n))
            grid.addWidget(btn, 0, col)
            count = self._label("—", bold=True, size=15)
            count.setAlignment(Qt.AlignCenter)
            grid.addWidget(count, 1, col)
            self._status_btns[name] = btn
            self._status_counts[name] = count

        # Hide Presence to the right of the Closed filter, separated by ~1 inch
        spacer = QWidget()
        spacer.setFixedWidth(50)
        grid.addWidget(spacer, 0, len(FILTER_BUTTONS))

        self.presence_toggle_btn = make_button("Hide Presence", COLOR_BTN_BLUE, 120)
        self.presence_toggle_btn.setToolTip("Hide or show the Watch Floor Presence panel")
        self.presence_toggle_btn.clicked.connect(self._toggle_presence)
        grid.addWidget(self.presence_toggle_btn, 0, len(FILTER_BUTTONS) + 1)

        # Refresh DB directly below Hide Presence
        self.refresh_btn = make_button("Refresh DB", COLOR_BTN_GREEN, 120)
        self.refresh_btn.setToolTip("Re-read the database now")
        self.refresh_btn.clicked.connect(self.reload)
        grid.addWidget(self.refresh_btn, 1, len(FILTER_BUTTONS) + 1)

        status_col.addLayout(grid)
        row.addLayout(status_col)
        row.setAlignment(status_col, Qt.AlignTop)
        row.addStretch()
        return row

    def _build_filters(self) -> QWidget:
        """Filter boxes that sit directly above their columns in the RFI list
        (the column name is the placeholder). Positioned by _ColumnFilterBar
        once the table exists, so they follow column resizing and scrolling."""
        def add(placeholder, edit):
            make_input(widget=edit, placeholder=placeholder)
            edit.setMinimumWidth(0)
            edit.textChanged.connect(lambda _t: self._filter_timer.start())
            return edit

        self.f_from = add("From", UpperCaseLineEdit())
        self.f_from.setMaxLength(12)
        self.f_target = add("Target", UpperCaseLineEdit())
        self.f_target.setMaxLength(12)
        self.f_gid = add("GID", QLineEdit())
        self.f_gid.setMaxLength(10)
        self.f_id = add("RFI / Reply", UpperCaseLineEdit())
        self.f_id.setMaxLength(10)
        self.f_text = add("Message - search text", QLineEdit())
        self.f_text.setMaxLength(TEXT_FILTER_MAX)

        # Clear over the unfiltered columns, flush left (starting at the Status column).
        self.clear_filters_btn = make_button("Clear", COLOR_BTN_GRAY, 0)
        self.clear_filters_btn.setToolTip("Clear every filter, the date range and the status filter")
        self.clear_filters_btn.clicked.connect(self._clear_filters)
        self.filter_buttons = QWidget()
        btn_lay = QHBoxLayout(self.filter_buttons)
        btn_lay.setContentsMargins(0, 0, 0, 0)
        btn_lay.setSpacing(6)
        btn_lay.addWidget(self.clear_filters_btn)
        btn_lay.addStretch()

        self.filter_bar = _ColumnFilterBar()
        return self.filter_bar

    def _attach_filters(self) -> None:
        """Place each filter box over its column (called after _build_table)."""
        self.filter_bar.attach(self.table, {
            (0, COLUMNS.index("Date Time")): self.filter_buttons,
            COLUMNS.index("From"): self.f_from,
            COLUMNS.index("Target"): self.f_target,
            COLUMNS.index("GID"): self.f_gid,
            COLUMNS.index("RFI / Reply"): self.f_id,
            COLUMNS.index("Message"): self.f_text,
        })

    def _build_table(self) -> QWidget:
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        # Same look as CommStat's Status Report / Messages grids: their
        # stylesheet (no cell padding, so the same row height), grid lines and
        # header colors.
        self._apply_main_grid_style(self.table)
        self.table.verticalHeader().setVisible(False)
        # Qt's default minimum row height would undo the thin separator rows.
        self.table.verticalHeader().setMinimumSectionSize(_SEPARATOR_ROW_H)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setWordWrap(False)
        header = self.table.horizontalHeader()
        for col, width in enumerate(COLUMN_WIDTHS):
            header.setSectionResizeMode(col, QHeaderView.Interactive)
            self.table.setColumnWidth(col, width)
        header.setSectionResizeMode(len(COLUMNS) - 1, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_select)
        self.table.cellClicked.connect(self._on_table_cell_clicked)
        return self.table

    def _qrz_callsigns(self) -> set:
        """Callsigns in CommStat's local QRZ cache (empty if unavailable)."""
        db = getattr(self._main_window, "db", None)
        try:
            return db.get_qrz_callsigns() if db is not None else set()
        except Exception:
            return set()

    def _main_color(self, key: str) -> str:
        """A color from CommStat's settings (the main window's config), else the default."""
        config = getattr(self._main_window, "config", None)
        if config is not None and hasattr(config, "get_color"):
            return config.get_color(key)
        return DEFAULT_COLORS.get(key, "#FFFFFF")

    def _apply_main_grid_style(self, table: QTableWidget) -> None:
        apply_main_grid_style(table, self.colors)

    def _build_detail(self) -> QWidget:
        wrap, lay = self._section()

        self.detail = QTextBrowser()
        self.detail.setReadOnly(True)
        self.detail.setOpenLinks(False)       # links go through open_external_url (Off-Grid aware)
        self.detail.anchorClicked.connect(
            lambda url: open_external_url(self, url, panel_bg=self.panel_bg,
                                          prog_bg=self.prog_bg, prog_fg=self.prog_fg))
        self.detail.setStyleSheet(
            f"QTextBrowser {{ background-color:{self.data_bg}; color:{self.data_fg};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:6px;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:15px; }}"
        )
        lay.addWidget(self.detail, 1)
        return wrap

    def _build_presence(self) -> QWidget:
        """Right-hand panel: Watcher Notices, On Watch and Signed Out."""
        panel = QWidget()
        panel.setMinimumWidth(220)
        lay = QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # Matching heading over the Presence section
        lay.addWidget(make_title_strip("Watch Floor Presence", self.prog_bg, self.prog_fg))
        panel.setProperty("helpTopic", "rfi.watch-floor")
        top = QHBoxLayout()
        top.setSpacing(6)
        self.notice_btn = make_button("Watcher Notice", COLOR_BTN_BLUE, 120)
        self.notice_btn.setToolTip("Send a Notice* to the WATCHER group")
        self.notice_btn.clicked.connect(self._send_notice)
        top.addWidget(self.notice_btn)
        top.addStretch()
        top.addWidget(self._label("Show:", bold=True))
        self.window_combo = make_combobox([(label, hours) for label, hours in PRESENCE_WINDOWS],
                                          list_popup=True)
        saved = _cfg_get(CONFIG_KEY_WINDOW, _DEFAULT_PRESENCE_WINDOW)
        idx = self.window_combo.findText(saved)
        self.window_combo.setCurrentIndex(idx if idx >= 0 else
                                          self.window_combo.findText(_DEFAULT_PRESENCE_WINDOW))
        self.window_combo.currentIndexChanged.connect(self._on_window_changed)
        top.addWidget(self.window_combo)
        lay.addLayout(top)

        # How much of the Show window had at least one station on watch
        self.coverage_lbl = self._label("", bold=True, size=16)
        self.coverage_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.coverage_lbl)

        split = _EqualStretchSplitter(Qt.Vertical)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(8)

        # Watcher Notices (click a callsign for the full message)
        notices, nl = self._section()
        nl.addWidget(self._label("Watcher Notices", bold=True))
        self.notices_table = _make_table(["From", "Date Time", "Message"], self.data_bg, self.data_fg)
        self._apply_main_grid_style(self.notices_table)
        self.notices_table.setColumnWidth(0, 80)
        self.notices_table.setColumnWidth(1, 105)
        self.notices_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.notices_table.cellClicked.connect(self._on_notice_cell_clicked)
        # Small minimums so the whole window fits a 1360 x 768 minimum size.
        self.notices_table.setMinimumHeight(71)
        nl.addWidget(self.notices_table, 1)
        split.addWidget(notices)

        # On Watch
        on_w, ol = self._section()
        check_row = QHBoxLayout()
        check_row.setSpacing(6)
        check_row.addWidget(self._label("On Watch", bold=True))
        check_row.addStretch()
        self.checkin_btn = make_button("Check In", COLOR_BTN_GREEN, 90)
        self.checkin_btn.setToolTip(f"Send {WATCH_CHECKIN_TAG} to the WATCHER group, with your frequency if you like")
        self.checkin_btn.clicked.connect(self._check_in)
        check_row.addWidget(self.checkin_btn)
        ol.addLayout(check_row)
        self.on_watch_table = self._make_presence_table(with_freq=True)
        ol.addWidget(self.on_watch_table, 1)
        split.addWidget(on_w)

        # Signed Out
        out_w, sl = self._section()
        out_row = QHBoxLayout()
        out_row.setSpacing(6)
        out_title = self._label("Signed Out", bold=True)
        out_row.addWidget(out_title)
        out_row.addStretch()
        self.checkout_btn = make_button("Check Out", COLOR_BTN_RED, 90)
        self.checkout_btn.setToolTip(f"Send {WATCH_CHECKOUT_TAG} to the WATCHER group")
        self.checkout_btn.clicked.connect(lambda: self._send_watcher_message(WATCH_CHECKOUT_TAG))
        out_row.addWidget(self.checkout_btn)
        sl.addLayout(out_row)
        self.signed_out_table = self._make_presence_table()
        sl.addWidget(self.signed_out_table, 1)
        split.addWidget(out_w)

        # Watcher Notices, On Watch and Signed Out: equal heights when the
        # window opens (see _equalize_presence), equal share of any vertical
        # resize, and the dividers can still be dragged (not remembered).
        for i in range(3):
            split.setStretchFactor(i, 1)
        self.presence_split = split
        lay.addWidget(split, 1)
        return panel

    def _equalize_presence(self) -> None:
        """Give the three presence sections the same height."""
        split = self.presence_split
        total = sum(split.sizes())
        if total > 0:
            third = total // 3
            split.setSizes([third, third, total - 2 * third])

    def _make_presence_table(self, with_freq: bool = False) -> QTableWidget:
        headers = ["", "Callsign", "Name"] + (["Freq"] if with_freq else []) + ["Last Seen"]
        table = _make_table(headers, self.data_bg, self.data_fg)
        self._apply_main_grid_style(table)
        for col, width in enumerate((22, 70, 80) + ((55,) if with_freq else ())):
            table.setColumnWidth(col, width)
        table.horizontalHeader().setSectionResizeMode(len(headers) - 1, QHeaderView.Stretch)
        table.cellClicked.connect(lambda r, c, t=table: self._on_presence_cell_clicked(t, r, c))
        table.setContextMenuPolicy(Qt.CustomContextMenu)
        table.customContextMenuRequested.connect(
            lambda pos, t=table: self._presence_menu(t, pos))
        return table

    def _build_buttons(self) -> QHBoxLayout:
        """Framed button groups: RFI actions and Create Watcher Report flush left,
        Roster / Reports and Close flush right."""
        row = QHBoxLayout()
        row.setSpacing(8)

        def group() -> Tuple[QFrame, QBoxLayout]:
            box, lay = self._section(QHBoxLayout)
            lay.setContentsMargins(8, 6, 8, 6)
            lay.setSpacing(6)
            return box, lay

        # 1. RFI actions
        rfi_box, rfi = group()

        self.create_btn = make_button("Create RFI", "#ef6c00")
        self.create_btn.setToolTip("Start a new RFI addressed to WATCHER")
        self.create_btn.clicked.connect(self._create_rfi)
        rfi.addWidget(self.create_btn)

        self.got_btn = make_button("I Got This", COLOR_BTN_GREEN)
        self.got_btn.setToolTip("Claim the selected RFI")
        self.got_btn.clicked.connect(lambda: self._reply("I got this"))
        rfi.addWidget(self.got_btn)

        self.answer_btn = make_button("Answer", COLOR_BTN_BLUE)
        self.answer_btn.setToolTip("Send the real answer to the selected RFI")
        self.answer_btn.clicked.connect(lambda: self._reply(""))
        rfi.addWidget(self.answer_btn)

        self.close_rfi_btn = make_button("Close RFI", COLOR_BTN_GRAY)
        self.close_rfi_btn.setToolTip("Mark the selected RFI finished")
        self.close_rfi_btn.clicked.connect(lambda: self._reply("Closed*"))
        rfi.addWidget(self.close_rfi_btn)
        row.addWidget(rfi_box)
        self._reply_btns = (self.got_btn, self.answer_btn, self.close_rfi_btn)

        # Watcher Report: not tied to an RFI, so kept apart from the RFI actions
        row.addSpacing(40)
        report_box, report = group()
        self.standalone_btn = make_button("Create Watcher Report", "#6a1b9a")
        self.standalone_btn.setToolTip("Compose a Watcher Report that is not tied to an RFI. Sent to COMMSTAT.")
        self.standalone_btn.clicked.connect(self._standalone_report)
        report.addWidget(self.standalone_btn)
        row.addWidget(report_box)

        row.addStretch()

        # Manage (flush right) — hides with the Presence panel
        manage_box, manage = group()
        roster_btn = make_button("Roster", COLOR_BTN_BLUE)
        roster_btn.clicked.connect(self._open_roster)
        manage.addWidget(roster_btn)
        report_btn = make_button("Reports", "#6a1b9a")
        report_btn.setToolTip("Activity Report and Coverage History")
        report_btn.clicked.connect(self._open_reports)
        manage.addWidget(report_btn)
        row.addWidget(manage_box)
        self.manage_box = manage_box          # hide/show with Presence

        # Close: lower right corner, same label and size as every CommStat module
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.setToolTip("Close the RFI Watch Floor window")
        close_btn.clicked.connect(self.close)
        row.addWidget(close_btn)
        return row

    # -------------------------------------------------------------------------
    # Data
    # -------------------------------------------------------------------------

    def reload(self) -> None:
        """Re-read the database and redraw."""
        try:
            self._rows = read_rfi_rows(self.db_path)
            self._signature = read_rfi_signature(self.db_path)
        except (sqlite3.Error, OSError) as e:
            self._rows = []
            self._signature = None
            show_error(self, f"Could not read the database:\n{self.db_path}\n\n{e}", "RFI Watch Floor")
        self._rows_by_id = {r["id"]: r for r in self._rows}
        self._matches = match_all(self._rows)
        self._render()
        self._refresh_presence()

    def _poll_for_changes(self) -> None:
        """Auto-refresh: reload the RFI list only when RFI traffic was added or
        removed; the presence panel is redrawn every tick (Last Seen moves on)."""
        if not self.isVisible():
            return
        try:
            signature = read_rfi_signature(self.db_path)
        except (sqlite3.Error, OSError):
            return          # busy or gone; try again next tick (no popup every 30 s)
        if signature != self._signature:
            self.reload()
        else:
            self._refresh_presence()

    def closeEvent(self, event) -> None:
        self._poll_timer.stop()
        self._close_expiry_warning()
        self._save_geometry()
        # Presence visibility is saved immediately on toggle; re-save for safety
        _cfg_set(CONFIG_KEY_PRESENCE, "1" if self.presence_panel.isVisible() else "0")
        super().closeEvent(event)

    def _restore_geometry(self) -> bool:
        """Apply the size and position saved at the last close. Qt moves the
        window back onto a screen if the saved one is gone. True if applied."""
        saved = _cfg_get(CONFIG_KEY_GEOMETRY).strip()
        if not saved:
            return False
        return self.restoreGeometry(QByteArray.fromBase64(saved.encode("ascii")))

    def _restore_presence_visibility(self) -> None:
        """Restore whether the Presence panel was hidden last time.
        Window size is left as restored from the last close (no extra shrink)."""
        if _cfg_get(CONFIG_KEY_PRESENCE, "1") == "0":
            self.presence_panel.setVisible(False)
            self.manage_box.setVisible(False)
            self.presence_toggle_btn.setText("Show Presence")
            self.main_splitter.setSizes([self.width(), 0])

    def _save_geometry(self) -> None:
        try:
            _cfg_set(CONFIG_KEY_GEOMETRY, bytes(self.saveGeometry().toBase64()).decode("ascii"))
        except OSError:
            pass        # config.ini locked or read-only: keep the old value

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._poll_timer.isActive():
            self._poll_timer.start()
        if not self._presence_equalized:
            # After the first layout pass, once the splitter has its real height.
            self._presence_equalized = True
            QTimer.singleShot(0, self._equalize_presence)

    def _filters(self) -> dict:
        return {
            "id": self.f_id.text(), "from": self.f_from.text(),
            "target": self.f_target.text(), "gid": self.f_gid.text(),
            "text": self.f_text.text(), "date_from": self._date_from,
            "date_to": self._date_to, "status": self._status_filter,
        }

    def _render(self) -> None:
        selected = self._selected_entry()
        keep_row_id = selected["row_id"] if selected else None
        entries, counts, unmatched = build_view(self._rows, self._matches, self._filters())

        # Same fonts as CommStat's Status Report / Messages tables: Roboto,
        # with Kode Mono only for the message text.
        roboto = QtGui.QFont(FONT_ROBOTO)
        roboto.setPixelSize(13)
        mono = QtGui.QFont(FONT_MONO)
        mono.setPixelSize(13)
        fonts = {False: (roboto, mono)}
        fonts[True] = tuple(QtGui.QFont(f) for f in fonts[False])     # note rows: italic
        for f in fonts[True]:
            f.setItalic(True)
        qrz_callsigns = self._qrz_callsigns()

        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        self.table.clearContents()
        self.table.clearSpans()         # separator rows span every column
        self.table.setRowCount(len(entries))
        self._entry_by_row = {}
        shown = 0
        # Rows are reused across refreshes, so every row gets its height set:
        # a thin strip for separators, the normal height for the rest.
        row_h = self.table.verticalHeader().defaultSectionSize()
        for row, entry in enumerate(entries):
            if entry.get("separator"):
                self.table.setRowHeight(row, _SEPARATOR_ROW_H)
                # One unselectable cell across the row, in the module
                # background color, so the strip reads as a gap.
                gap = QTableWidgetItem("")
                gap.setFlags(Qt.NoItemFlags)
                gap.setBackground(QtGui.QColor(self.panel_bg))
                self.table.setItem(row, 0, gap)
                self.table.setSpan(row, 0, 1, self.table.columnCount())
                continue
            self.table.setRowHeight(row, row_h)
            if entry.get("note"):
                values = ["", "Note", "", "", "", "", "", entry["note"]]
                is_note = True
            else:
                values = self._row_values(entry)
                is_note = False
                self._entry_by_row[row] = entry
                shown += 1
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFont(fonts[is_note][1 if col == _MESSAGE_COL else 0])
                if col == _GID_COL:
                    item.setTextAlignment(Qt.AlignCenter)     # as in the Status Report
                # Rows show the theme's data colors from the grid stylesheet,
                # except the Message cell, colored by type (RFI, reply, report)
                # the same as CommStat's Messages table.
                cell_bg = _MESSAGE_CELL_BG.get(entry.get("rfi"))
                if col == _MESSAGE_COL and not is_note and cell_bg:
                    item.setBackground(QtGui.QColor(cell_bg))
                    item.setForeground(QtGui.QColor(_MESSAGE_CELL_FG))
                if col == _MESSAGE_COL and not is_note:
                    item.setToolTip(message_tooltip(entry["full"]))     # full text on hover
                self.table.setItem(row, col, item)
            if row in self._entry_by_row:
                _style_links(self.table, _FROM_COL, rows=[row])
                _bold_qrz_cached(self.table, _FROM_COL, qrz_callsigns, rows=[row])
        self.table.blockSignals(False)
        self.table.setUpdatesEnabled(True)

        for name in ("New", "In Process", "Closed"):
            self._status_counts[name].setText(str(counts[name]))
        self._status_counts[NOT_CLOSED].setText(str(sum(counts[s] for s in STATUSES if s != "Closed")))
        summary = (f"Showing {shown} of {len(self._rows)}  |  "
                   + " · ".join(f"{counts[s]} {s}" for s in STATUSES))
        if unmatched:
            summary += f" · {unmatched} unmatched repl{'y' if unmatched == 1 else 'ies'}"
        self.status_lbl.setText(summary)

        # Keep the selected message selected (and shown) across refreshes.
        keep_row = next((r for r, e in self._entry_by_row.items() if e["row_id"] == keep_row_id), None)
        if keep_row is not None:
            self.table.selectRow(keep_row)
            self._on_select()
        else:
            self.table.clearSelection()
            self.detail.clear()

    @staticmethod
    def _display_datetime(value: str, fmt: str = DATETIME_DISPLAY_FMT) -> str:
        """"2026-11-24 21:10:00" -> "Nov-24  21:10" (display only; sorting and
        filtering use the stored value)."""
        try:
            return datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S").strftime(fmt)
        except (ValueError, TypeError):
            return (value or "")[:16]

    @staticmethod
    def _row_values(m: dict) -> List[str]:
        snippet = m["full"].replace("||", " ").replace("\n", " ")[:100]
        if m["forced"]:
            snippet = "[content/forced match] " + snippet
        display_id = m["rid"] or m["msg_id"]
        if m["rfi"] == 2 and m["msg_id"] and m["msg_id"] != m["rid"]:
            display_id = f"{m['rid'] or '?'} / {m['msg_id']}"
        return [
            m.get("status", ""),
            "Report" if m["rfi"] == RFI_WATCHER_REPORT else ("Reply" if m["rfi"] == 2 else "RFI"),
            RFIWatchFloorWindow._display_datetime(m["datetime"]),
            m["from"], m["target"], m["gid"], display_id, snippet,
        ]

    def _selected_entry(self) -> Optional[dict]:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self._entry_by_row.get(rows[0].row())

    # -------------------------------------------------------------------------
    # Detail pane
    # -------------------------------------------------------------------------

    def _on_select(self) -> None:
        entry = self._selected_entry()
        # A stand-alone report has no RFI to claim, answer or close.
        for btn in self._reply_btns:
            btn.setEnabled(not (entry or {}).get("standalone"))
        if entry is None:
            self.detail.clear()
            return
        row = self._rows_by_id.get(entry["row_id"])
        if row is None:
            return
        key = self._matches.get(row["id"], (None, False))[0]
        rfi_row = self._rows_by_id.get(key) if key is not None else None
        rid = (rfi_row["msg_id"] or "").upper() if rfi_row else ""
        rfi_gid = rfi_row["global_id"] if rfi_row else ""

        # (header, highlighted part, rest, kind): kind is "claim", "close" or ""
        # and applies only to a reply's own text, never to the quoted RFI.
        blocks: List[Tuple[str, str, str, str]] = []
        if entry.get("standalone"):
            # A report stands alone: just its own message.
            blocks.append((
                f"{row['from_callsign'] or ''}  |  {row['target'] or ''}  |  "
                f"{row['datetime'] or ''}  |  Report ID: {row['msg_id'] or ''}  |  "
                f"Report GID: {row['global_id'] or ''}",
                "", format_message(row["message"] or ""), "",
            ))
            self._show_blocks(blocks)
            return
        if row["rfi"] == 2 or rfi_row is None:
            if row["rfi"] == 2:
                header = (f"{row['from_callsign'] or ''}  |  {row['target'] or ''}  |  "
                          f"{row['datetime'] or ''}  |  Orig ID: {rid}  |  Orig GID: {rfi_gid}  |  "
                          f"Reply ID: {row['msg_id'] or ''}  |  Reply GID: {row['global_id']}")
                raw = row["message"] or ""
                own, sep, quote = raw.partition(QUOTE_SEPARATOR)
                rest = format_message(sep + quote) if sep else ""
                blocks.append((header, format_message(own), "\n\n" + rest if rest else "",
                               _reply_kind(raw)))
            else:
                header = (f"{row['from_callsign'] or ''}  |  {row['target'] or ''}  |  "
                          f"{row['datetime'] or ''}  |  RFI ID: {rid}  |  RFI GID: {row['global_id']}")
                blocks.append((header, "", format_message(row["message"] or ""), ""))
        else:
            blocks.append((
                f"{rfi_row['from_callsign'] or ''}  |  {rfi_row['target'] or ''}  |  "
                f"{rfi_row['datetime'] or ''}  |  RFI ID: {rid}  |  RFI GID: {rfi_gid}",
                "", format_message(rfi_row["message"] or ""), "",
            ))
            replies = sorted(
                (r for r in self._rows if r["rfi"] == 2 and self._matches.get(r["id"], (None,))[0] == key),
                key=lambda r: r["datetime"] or "",
            )
            for r in replies:
                own = (r["message"] or "").split(QUOTE_SEPARATOR)[0].strip()
                body = "\n".join("    " + line for line in format_message(own).splitlines())
                blocks.append((
                    f"    {r['from_callsign'] or ''}  |  {r['target'] or ''}  |  "
                    f"{r['datetime'] or ''}  |  Orig ID: {rid}  |  Orig GID: {rfi_gid}  |  "
                    f"Reply ID: {r['msg_id'] or ''}  |  Reply GID: {r['global_id']}",
                    body, "", _reply_kind(r["message"] or ""),
                ))
        self._show_blocks(blocks)

    def _show_blocks(self, blocks: List[Tuple[str, str, str, str]]) -> None:
        def fmt(size, fg, bg=None, bold=False):
            f = QtGui.QTextCharFormat()
            f.setFontFamily("Roboto")
            f.setProperty(QtGui.QTextFormat.FontPixelSize, size)
            f.setForeground(QtGui.QColor(fg))
            if bg:
                f.setBackground(QtGui.QColor(bg))
            f.setFontWeight(QtGui.QFont.Bold if bold else QtGui.QFont.Normal)
            return f

        header_fmt = fmt(13, _DETAIL_HEADER_FG)
        body_fmt = fmt(15, self.data_fg)
        claim_fmt = fmt(15, _CLAIM_FG, _CLAIM_BG, bold=True)
        close_fmt = fmt(15, _CLOSE_FG, _CLOSE_BG, bold=True)

        self.detail.clear()
        cursor = self.detail.textCursor()
        separator = "-" * 40
        kind_fmt = {"claim": claim_fmt, "close": close_fmt}

        def insert(text: str, base: QtGui.QTextCharFormat) -> None:
            """Insert text, making each http(s) link clickable."""
            pos = 0
            for m in _URL_RE.finditer(text):
                cursor.insertText(text[pos:m.start()], base)
                link = QtGui.QTextCharFormat(base)
                link.setAnchor(True)
                link.setAnchorHref(m.group(0))
                link.setForeground(QtGui.QColor(COLOR_BTN_BLUE))
                link.setFontUnderline(True)
                cursor.insertText(m.group(0), link)
                pos = m.end()
            cursor.insertText(text[pos:], base)

        for header, own, rest, kind in blocks:
            cursor.insertText(header + "\n", header_fmt)
            if own:
                insert(own, kind_fmt.get(kind, body_fmt))
            insert(rest + "\n", body_fmt)
            cursor.insertText(separator + "\n", header_fmt)
        self.detail.moveCursor(QtGui.QTextCursor.Start)

    # -------------------------------------------------------------------------
    # Controls
    # -------------------------------------------------------------------------

    def _pick_date(self, which: str) -> None:
        current = self._date_from if which == "from" else self._date_to
        title = _FROM_LABEL if which == "from" else _TO_LABEL
        value = pick_date(self, title, current, self.panel_bg, self.panel_fg,
                          self.prog_bg, self.prog_fg)
        if value is None:
            return
        btn = self.from_btn if which == "from" else self.to_btn
        btn.setText(value or title)
        if which == "from":
            self._date_from = value
            _cfg_set(CONFIG_KEY_DATE_FROM, value)     # remembered between sessions
        else:
            self._date_to = value
        self._render()

    def _style_status_btn(self, name: str, selected: bool) -> None:
        btn = self._status_btns[name]
        btn.setText(f"[{name}]" if selected else name)
        btn.setStyleSheet(_status_btn_qss(name, selected))

    def _toggle_status(self, name: str) -> None:
        self._status_filter = "" if self._status_filter == name else name
        for n in self._status_btns:
            self._style_status_btn(n, n == self._status_filter)
        self._render()

    def _clear_filters(self) -> None:
        for edit in (self.f_from, self.f_target, self.f_gid, self.f_id, self.f_text):
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
        self._date_from = self._date_to = ""
        _cfg_set(CONFIG_KEY_DATE_FROM, "")
        self.from_btn.setText(_FROM_LABEL)
        self.to_btn.setText(_TO_LABEL)
        self._status_filter = ""
        for n in self._status_btns:
            self._style_status_btn(n, False)
        self._filter_timer.stop()
        self._render()

    def _on_help(self) -> None:
        dlg = WatchFloorHelpDialog(self.colors, self)
        dlg.exec_()
        dlg.deleteLater()

    def _toggle_presence(self) -> None:
        """Show or hide the Watch Floor Presence panel.

        A normal window shrinks or grows by the panel's width, starting from its
        CURRENT width (so a resize while hidden is kept). A maximized or
        full-screen window keeps its size; only the splitter changes, so its
        normal size is untouched when it is un-maximized."""
        hiding = self.presence_panel.isVisible()
        resize_window = not (self.isMaximized() or self.isFullScreen())
        handle = self.main_splitter.handleWidth()
        if hiding:
            # Measure before hiding: what the panel really takes up right now.
            self._presence_extra = self.presence_panel.width() + handle

        self.presence_panel.setVisible(not hiding)
        self.manage_box.setVisible(not hiding)          # Roster / Activity Report
        self.presence_toggle_btn.setText("Show Presence" if hiding else "Hide Presence")

        if hiding:
            if resize_window:
                self.resize(max(self.minimumWidth(), self.width() - self._presence_extra),
                            self.height())
        else:
            width = self.width()
            if resize_window:
                width += self._presence_extra
                try:
                    avail = self.screen().availableGeometry().width()       # Qt 5.14+
                except Exception:
                    avail = QApplication.desktop().availableGeometry(self).width()
                width = min(width, avail)
                self.resize(width, self.height())
            panel_w = max(self.presence_panel.minimumWidth(), self._presence_extra - handle)
            self.main_splitter.setSizes([max(400, width - panel_w), panel_w])

        # Remember the choice
        _cfg_set(CONFIG_KEY_PRESENCE, "0" if hiding else "1")

    # -------------------------------------------------------------------------
    # Replies
    # -------------------------------------------------------------------------

    def _reply(self, prefill: str) -> None:
        entry = self._selected_entry()
        if entry is None:
            show_info(self, "Select an RFI first.", "RFI Watch Floor")
            return
        if entry["rfi"] != 1:
            show_info(self, "Select the original RFI (not a reply) to send a reply.", "RFI Watch Floor")
            return

        group = entry["target"].lstrip("@")
        gid = gid_number(entry["gid"]) or 0
        # Quote the original the same way CommStat's Reply / GRP Reply does: the
        # reply text goes on the first line, a blank line, then the separator.
        quoted = "\n\n----------\n" + entry["full"].replace("||", "\n")
        body = prefill + quoted

        from rfi import RFIDialog
        dlg = RFIDialog(refresh_callback=self._after_reply, parent=self)
        dlg.set_reply_context(group, body, gid)
        # Cursor on the first line, above the separator: at the start for
        # Answer (as Reply does), after the text for I Got This / Close RFI.
        cursor = dlg.message_edit.textCursor()
        cursor.setPosition(len(prefill))
        dlg.message_edit.setTextCursor(cursor)
        dlg.message_edit.setFocus()
        dlg.exec_()
        dlg.deleteLater()

    def _after_reply(self) -> None:
        self.reload()
        if self.refresh_callback:
            self.refresh_callback()

    def _create_rfi(self) -> None:
        """A new RFI, addressed to WATCHER (the group is locked)."""
        from rfi import RFIDialog
        dlg = RFIDialog(refresh_callback=self._after_reply, parent=self)
        dlg._select_group(WATCHERS_GROUP)
        dlg.group_combo.setEnabled(False)
        dlg.exec_()
        dlg.deleteLater()

    def _standalone_report(self) -> None:
        """Compose a Watcher Report (no RFI), then send it to COMMSTAT."""
        text = self._compose_report(REPORT_TRIGGER + "\n\n")
        if text is not None:
            self._send_watcher_message(text, STANDALONE_GROUP)

    def _compose_report(self, draft: str) -> Optional[str]:
        """Let the user write the report until it fits CommStat's limit.
        Returns the text, or None when cancelled. The count is measured the
        way the Group Message window measures it (a line break is "||"), so
        that window never trims the report."""
        from group_message import GroupMessageDialog
        sent_length = lambda text: len(GroupMessageDialog._clean_message(text))

        dlg = QDialog(self)
        apply_standard_dialog_chrome(dlg, "Compose Watcher Report")
        dlg.setStyleSheet(f"QDialog {{ background-color:{self.panel_bg}; }}")
        dlg.resize(760, 560)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(15, 15, 15, 15)
        lay.setSpacing(10)
        bind_context_help(dlg, "rfi.watcher-reports")
        lay.addWidget(make_title_strip("Compose Watcher Report", self.prog_bg, self.prog_fg))
        lay.addWidget(self._label(
            f"Write the report below. It is sent to {STANDALONE_GROUP} and must keep "
            f"\"{REPORT_TRIGGER}\" in its text. CommStat sends at most {REPORT_LIMIT} "
            "characters (a line break counts as 2). Publish opens CommStat's Group "
            "Message window to send it."))
        lay.itemAt(lay.count() - 1).widget().setWordWrap(True)

        edit = QTextEdit()
        edit.setAcceptRichText(False)
        edit.setPlainText(draft)
        edit.setStyleSheet(
            f"QTextEdit {{ background-color:{self.data_bg}; color:{self.data_fg};"
            f" border:1px solid {COLOR_INPUT_BORDER}; border-radius:4px; padding:6px;"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:15px; }}"
        )
        edit.moveCursor(QtGui.QTextCursor.End)
        attach_spell_check(edit)
        lay.addWidget(edit, 1)

        count = self._label("", bold=True, size=14)
        lay.addWidget(count)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(make_context_help_button(dlg, "rfi.watcher-reports", "Compose Watcher Report"))
        buttons.addStretch()
        publish = make_button("Publish", COLOR_BTN_GREEN, 100)
        cancel = make_button("Cancel", COLOR_BTN_CLOSE, 90)
        buttons.addWidget(publish)
        buttons.addWidget(cancel)
        lay.addLayout(buttons)

        def refresh() -> None:
            text = edit.toPlainText()
            total = sent_length(text)
            if not has_report_trigger(text):
                msg, ok = f"Keep \"{REPORT_TRIGGER}\" in the report", False
            elif total > REPORT_LIMIT:
                msg, ok = f"{total} / {REPORT_LIMIT}  —  remove {total - REPORT_LIMIT}", False
            else:
                msg, ok = f"{total} / {REPORT_LIMIT}", True
            count.setText(msg)
            count.setStyleSheet(
                f"QLabel {{ color:{'#1a5f1a' if ok else '#c62828'}; font-family:{FONT_ROBOTO_STACK};"
                f" font-size:14px; font-weight:bold; background:transparent; }}"
            )
            publish.setEnabled(ok)

        edit.textChanged.connect(refresh)
        publish.clicked.connect(dlg.accept)
        cancel.clicked.connect(dlg.reject)
        refresh()
        accepted = dlg.exec_() == QDialog.Accepted
        text = edit.toPlainText()
        dlg.deleteLater()
        return text if accepted else None

    def _send_watcher_message(self, body: str, group: str = WATCHERS_GROUP) -> None:
        """Open CommStat's Group Message dialog addressed to group (WATCHER unless
        given), with the Internet rig selected when it is available."""
        from group_message import GroupMessageDialog
        main = self._main_window
        # Run from a terminal (__main__) there is no CommStat main window.
        standalone = not isinstance(main, QWidget)
        dlg = GroupMessageDialog(
            getattr(main, "tcp_pool", None), getattr(main, "connector_manager", None),
            self._after_reply, internet_available=getattr(main, "_internet_available", None),
            parent=self,
        )
        dlg.set_group_reply_context(group, body)
        # Inside CommStat, INTERNET ONLY is listed only when it may be used (it is
        # left out with no Internet or in Off-Grid mode): select it if present,
        # never add it. Standalone testing has no rigs at all, so add it there.
        idx = dlg.rig_combo.findText(INTERNET_RIG)
        if idx < 0 and standalone:
            dlg.rig_combo.addItem(INTERNET_RIG)
            idx = dlg.rig_combo.findText(INTERNET_RIG)
        if idx >= 0:
            dlg.rig_combo.setCurrentIndex(idx)
        dlg.message_edit.moveCursor(QtGui.QTextCursor.End)
        dlg.exec_()
        dlg.deleteLater()

    def _check_in(self) -> None:
        dlg = CheckInDialog(self.colors, self)
        accepted, body = dlg.exec_() == QDialog.Accepted, dlg.message()
        dlg.deleteLater()
        if accepted:
            self._send_watcher_message(body)

    def _send_notice(self) -> None:
        self._send_watcher_message(NOTICE_PREFIX + " ")

    # -------------------------------------------------------------------------
    # Presence panel
    # -------------------------------------------------------------------------

    def _on_window_changed(self) -> None:
        _cfg_set(CONFIG_KEY_WINDOW, self.window_combo.currentText())
        self._refresh_presence()

    def _refresh_presence(self) -> None:
        """Redraw On Watch, Signed Out and Watcher Notices; warn when my check-in is about to expire."""
        try:
            presence_rows = read_presence_rows(self.db_path)
            notices = read_notices(self.db_path)
        except (sqlite3.Error, OSError):
            return          # busy or gone; the next poll tries again
        self._roster = {e["callsign"]: e for e in load_roster()}
        now = _utc_now()
        max_hours = self.window_combo.currentData()
        on_watch, signed_out, latest_in, latest_out = compute_presence(presence_rows, max_hours, now)

        # The message behind each row (latest check-in for On Watch, latest
        # check-out for Signed Out), opened when the callsign is clicked.
        by_key = {}
        for r in presence_rows:
            key = ((r["from_callsign"] or "").strip().upper(), r["datetime"] or "", _is_checkout(r))
            if key not in by_key or r["id"] > by_key[key]["id"]:
                by_key[key] = r
        self._presence_msgs = {
            self.on_watch_table: [by_key.get((cs, dt, False)) for cs, dt in on_watch],
            self.signed_out_table: [by_key.get((cs, dt, True)) for cs, dt in signed_out],
        }

        # Star centered; the rest flush left.
        qrz_callsigns = self._qrz_callsigns()
        for table, people in ((self.on_watch_table, on_watch), (self.signed_out_table, signed_out)):
            rows = []
            for (cs, dt), msg in zip(people, self._presence_msgs[table]):
                info = self._roster.get(cs)
                row = [_ROSTER_STAR if info else "", cs, info["first_name"] if info else ""]
                if table is self.on_watch_table:
                    row.append(extract_frequency(msg["message"]) if msg else "")
                rows.append(row + [format_elapsed(dt, now)])
            _fill_table(table, rows, {0: Qt.AlignCenter}, mono_cols=set())
            _style_links(table, 1)
            _bold_qrz_cached(table, 1, qrz_callsigns)

        # Notices: keep the selected one selected.
        keep = self._selected_notice()
        keep_id = keep["id"] if keep else None
        self._notices = [n for n in notices if _within(n["datetime"], max_hours, now)][:NOTICE_LIMIT]
        self.notices_table.blockSignals(True)
        _fill_table(self.notices_table, [
            [n["from_callsign"] or "", self._display_datetime(n["datetime"] or ""),
             (n["message"] or "").replace("||", " ")[:80]] for n in self._notices],
            align={1: Qt.AlignLeft}, mono_cols={2})
        for i, n in enumerate(self._notices):
            self.notices_table.item(i, 2).setToolTip(message_tooltip(n["message"]))
        # The From callsign is a link (opens CommStat's message / QRZ detail),
        # bold when in the local QRZ cache.
        _style_links(self.notices_table, 0)
        _bold_qrz_cached(self.notices_table, 0, qrz_callsigns)
        row = next((i for i, n in enumerate(self._notices) if n["id"] == keep_id), None)
        if row is not None:
            self.notices_table.selectRow(row)
        else:
            self.notices_table.clearSelection()
        self.notices_table.blockSignals(False)

        if max_hours:
            merged = _merge([iv for ivs in watch_intervals(presence_rows, now).values() for iv in ivs])
            covered = hours_within(merged, now - timedelta(hours=max_hours), now)
            self.coverage_lbl.setText("On Floor " + coverage_text(covered, max_hours))
        self.coverage_lbl.setVisible(bool(max_hours))       # "All" has no length to measure against

        self._check_my_expiry(latest_in, latest_out, now)

    def _selected_notice(self) -> Optional[dict]:
        rows = self.notices_table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._notices):
            return None
        return self._notices[rows[0].row()]

    def _on_table_cell_clicked(self, row: int, col: int) -> None:
        """RFI list: the From callsign opens the QRZ / message detail for that
        RFI or reply; Previous / Next step through the rows shown."""
        entry = self._entry_by_row.get(row)
        if col != _FROM_COL or entry is None:
            return
        msg = self._rows_by_id.get(entry["row_id"])
        if msg is None:
            return
        shown = [self._rows_by_id[e["row_id"]] for _r, e in sorted(self._entry_by_row.items())
                 if e["row_id"] in self._rows_by_id]
        self._open_message_detail(msg, shown)

    def _on_notice_cell_clicked(self, row: int, col: int) -> None:
        if col == 0 and 0 <= row < len(self._notices):
            self._open_message_detail(self._notices[row], self._notices)

    def _on_presence_cell_clicked(self, table: QTableWidget, row: int, col: int) -> None:
        msgs = self._presence_msgs.get(table, [])
        if col == 1 and 0 <= row < len(msgs) and msgs[row]:
            self._open_message_detail(msgs[row], [m for m in msgs if m])

    def _open_message_detail(self, notice: dict, siblings: List[dict]) -> None:
        """Open the same QRZ / message detail window CommStat opens when a
        callsign in its message table is clicked. siblings: the messages that
        Previous / Next step through (the list the click came from)."""
        callsign = (notice["from_callsign"] or "").strip()
        if not callsign:
            return
        from qrz_lookup import MessageDetailDialog
        main = self._main_window
        dlg = MessageDetailDialog(
            notice["id"], callsign, notice["message"] or "",
            getattr(main, "_internet_available", True),
            commsrvr_url=COMMSRVR_URL,
            module_background=self.panel_bg,
            module_foreground=self.panel_fg,
            data_background=self.data_bg,
            program_background=self.prog_bg,
            program_foreground=self.prog_fg,
            msg_id=notice.get("msg_id") or "",
            tcp_pool=getattr(main, "tcp_pool", None),
            connector_manager=getattr(main, "connector_manager", None),
            refresh_callback=self._after_reply,
            record_id_provider=lambda: [m["id"] for m in siblings],
            parent=self,
        )
        dlg.record_deleted.connect(self._after_reply)
        accepted = dlg.exec_() == 1
        dlg.deleteLater()
        if accepted:
            self._after_reply()

    def _check_my_expiry(self, latest_in: Dict[str, str], latest_out: Dict[str, str],
                         now: datetime) -> None:
        """Warn when My Callsign's check-in is close to dropping off On Watch.
        Once per check-in: a newer check-in can warn again without reopening the
        window. No warning after a check-out (already off On Watch)."""
        if not self._my_callsign:
            return
        checkin_dt = latest_in.get(self._my_callsign, "")
        if checkin_dt != self._expiry_warned_for or latest_out.get(self._my_callsign, "") > checkin_dt:
            self._close_expiry_warning()        # checked in again, or out
        if latest_out.get(self._my_callsign, "") > checkin_dt:
            return
        if checkin_dt != self._expiry_warned_for:
            self._expiry_warned = False
        if self._expiry_warned:
            return
        hours = hours_since(checkin_dt, now)
        if hours is None or not CHECKIN_WARN_HOURS <= hours < CHECKIN_EXPIRE_HOURS:
            return
        self._expiry_warned = True
        self._expiry_warned_for = checkin_dt
        # Not modal, so the Watch Floor can be used (and refreshes) behind it.
        dlg = _ThemedDialog("On Watch Expiring", self.colors, self)
        dlg.body.addWidget(dlg.label(
            f"Your Check In ({self._my_callsign}) is {hours:.1f} hours old.\n\n"
            f"You will drop off On Watch at {CHECKIN_EXPIRE_HOURS} hours.\n"
            "Click Check In again to stay on the list."))
        btns = QHBoxLayout()
        btns.addStretch()
        ok_btn = make_button("OK", COLOR_BTN_BLUE, 80)
        ok_btn.clicked.connect(dlg.close)
        btns.addWidget(ok_btn)
        dlg.add_help_to_footer(btns)
        dlg.body.addLayout(btns)
        # Preserve this auto-sized dialog's previous implicit header width.
        # The contextual control now occupies the footer instead of that width.
        title_strip = dlg.body.itemAt(0).widget()
        help_button = btns.itemAt(0).widget()
        header_spacing = dlg.style().pixelMetric(QStyle.PM_LayoutHorizontalSpacing)
        if header_spacing < 0:
            header_spacing = dlg.style().layoutSpacing(
                title_strip.sizePolicy().controlType(), help_button.sizePolicy().controlType(), Qt.Horizontal
            )
        title_strip.setMinimumWidth(
            title_strip.minimumSizeHint().width()
            + max(help_button.minimumWidth(), help_button.minimumSizeHint().width())
            + max(0, header_spacing)
        )
        self._expiry_dlg = dlg
        dlg.show()

    def _close_expiry_warning(self) -> None:
        if self._expiry_dlg is not None:
            self._expiry_dlg.close()
            self._expiry_dlg.deleteLater()
            self._expiry_dlg = None

    def _presence_menu(self, table: QTableWidget, pos) -> None:
        item = table.itemAt(pos)
        if item is None:
            return
        callsign_item = table.item(item.row(), 1)
        callsign = callsign_item.text().strip().upper() if callsign_item else ""
        if not callsign:
            return
        menu = QMenu(self)
        menu.setStyleSheet(
            f"QMenu {{ background-color:{COLOR_INPUT_BG}; color:{COLOR_INPUT_TEXT};"
            f" font-family:{FONT_ROBOTO_STACK}; font-size:13px; border:1px solid {COLOR_INPUT_BORDER}; }}"
            f"QMenu::item {{ padding:5px 18px; }}"
            f"QMenu::item:selected {{ background-color:{COLOR_SELECTION_BG}; color:{COLOR_SELECTION_FG}; }}"
        )
        action = menu.addAction(f"Edit {callsign} in Roster" if callsign in self._roster
                                else f"Add {callsign} to Roster")
        if menu.exec_(table.viewport().mapToGlobal(pos)) is action:
            self._add_to_roster(callsign)
        menu.deleteLater()

    def _add_to_roster(self, callsign: str) -> None:
        current = self._roster.get(callsign, {"callsign": callsign})
        entry = edit_roster_entry(self, self.colors, current, lock_callsign=True)
        if entry:
            save_roster(upsert_roster(load_roster(), entry))
            self._refresh_presence()

    # -------------------------------------------------------------------------
    # Roster / Activity Report
    # -------------------------------------------------------------------------

    def _open_roster(self) -> None:
        dlg = RosterDialog(self.colors, self)
        dlg.exec_()
        dlg.deleteLater()
        self._refresh_presence()

    def _open_reports(self) -> None:
        """Choose the Activity Report or the Coverage History."""
        dlg = _ThemedDialog("Reports", self.colors, self)
        dlg.setFixedSize(340, 240)
        dlg.body.addWidget(dlg.label("Choose a report", bold=True))
        for code, (name, color) in enumerate((("Activity Report", COLOR_BTN_BLUE),
                                              ("Coverage History", "#6a1b9a")), start=1):
            btn = make_button(name, color, 240)
            btn.clicked.connect(lambda _checked=False, c=code: dlg.done(c))
            dlg.body.addWidget(btn)
        dlg.body.addStretch()
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = make_button("Close", COLOR_BTN_CLOSE, 80)
        close_btn.clicked.connect(dlg.reject)
        close_row.addWidget(close_btn)
        dlg.add_help_to_footer(close_row)
        dlg.body.addLayout(close_row)
        choice = dlg.exec_()
        dlg.deleteLater()
        if choice == 1:
            self._open_activity_report()
        elif choice == 2:
            self._open_coverage_history()

    def _open_coverage_history(self) -> None:
        try:
            presence_rows = read_presence_rows(self.db_path)
        except (sqlite3.Error, OSError) as e:
            show_error(self, f"Could not read the database:\n{self.db_path}\n\n{e}", "Coverage History")
            return
        dlg = CoverageHistoryDialog(presence_rows, self.colors, self)
        if dlg.rows:
            dlg.exec_()
        else:
            show_info(self, "No check-ins found.", "Coverage History")
        dlg.deleteLater()

    def _open_activity_report(self) -> None:
        try:
            presence_rows = read_presence_rows(self.db_path)
        except (sqlite3.Error, OSError):
            presence_rows = []
        dlg = ActivityReportDialog(self._rows, self.colors, self._date_from, self._date_to,
                                   presence_rows, self)
        dlg.exec_()
        dlg.deleteLater()


# =============================================================================
# Standalone launch (for development / testing from terminal)
# =============================================================================
if __name__ == "__main__":
    import sys
    from PyQt5.QtCore import QCoreApplication

    # Required so later imports of QtWebEngineWidgets (used by CommStat's
    # delivery-failure dialog) do not raise ImportError.
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)

    app = QApplication(sys.argv)

    # Minimal dummy parent so code that does getattr(self._main_window, ...) doesn't crash.
    # Most features that need real CommStat objects (TCP pool, etc.) will still be limited.
    class _DummyMain:
        def __getattr__(self, name):
            return None

    window = RFIWatchFloorWindow(parent=_DummyMain())
    window.show()
    sys.exit(app.exec_())
