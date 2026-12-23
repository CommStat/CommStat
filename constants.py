# Copyright (c) 2025, 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.

"""
CommStat UI and application constants.
Import the names you need explicitly: from constants import NAME, ...
"""

# for theme ideas - https://colorhunt.co/

import base64
from typing import Dict

# =============================================================================
# Application Identity
# =============================================================================

VERSION = "6.3"

# theme names to consider
# 1. DNA Gone Rogue
# 2. Insane Asylum
# 3. Napalm Nightmare
# 4. Chemical Madness
# 5. Conspiracy Theory
# 6. Psychotic Breakdown
# 7. Genetic Anarchy
# 8. Twisted Experiment
# 9. Synthetic Insanity
# 10. Absolute Chaos

# Identifies CommStat in outbound HTTP requests (User-Agent) and the QRZ XML "agent" field.
USER_AGENT = f"CommStat/{VERSION}"

# commstat.app server address (base64 so it isn't a plain-text string in the source).
COMMSRVR_URL = base64.b64decode("aHR0cHM6Ly9jb21tc3RhdC5hcHA=").decode()
DATAFEED_URL = COMMSRVR_URL + "/datafeed-808585.php"

# Links shown in the menu-bar About dialog.
TELEGRAM_INVITE_URL = "https://t.me/+3k3n7O8a1yI1N2E5"
USER_MANUAL_URL = COMMSRVR_URL + "/help.php"

# When True, MainWindow._resolve_dialog_class() re-imports a dialog's module
# from disk every time it's opened, instead of reusing the cached import —
# lets edits to files like maintenance.py show up without restarting
# CommStat. Leave False for normal/shipped runs.
DEV_RELOAD_DIALOGS = False
WINDOW_TITLE = f"CommStat  {VERSION}"
WINDOW_SIZE = (1360, 768)
CONFIG_FILE = "config.ini"
ICON_FILE = "radiation-32.png"
DATABASE_FILE = "traffic.db3"
SOUNDS_DIR = "sounds"


# =============================================================================
# Fonts
# =============================================================================

# Timing
HEARTBEAT_DELAY_MS    = 5000       # initial delay before first CommStat server heartbeat
HEARTBEAT_INTERVAL_MS = 180000     # normal heartbeat interval (3 minutes)
RIG_FETCH_DELAY_MS  = 100    # staggered delay for grid/callsign requests after rig select
RIG_FREQ_DELAY_MS   = 200    # staggered delay for frequency request after rig select

# JS8Call speed modes for the Transmit dialogs: (label, value sent in MODE.SET_SPEED).
# Order matters: the rig's reported speed name is matched to these labels.
SPEED_OPTIONS = [("Slow", 4), ("Normal", 0), ("Fast", 1), ("Turbo", 2), ("Ultra", 8)]

# Rig-dropdown entry that sends through the Internet instead of a radio.
INTERNET_RIG = "INTERNET ONLY"

FONT_ROBOTO   = "Roboto"
FONT_MONO     = "Kode Mono"

# CSS font-family stacks — use in stylesheets for graceful fallback if fonts
# are not installed (e.g. fresh Linux install without bundled .ttf files).
FONT_ROBOTO_STACK = "Roboto"
FONT_MONO_STACK   = "'Kode Mono'"

# =============================================================================
# UI Colors
# =============================================================================

# Input / form field colors (COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, COLOR_DISABLED_BG,
# COLOR_DISABLED_TEXT) follow the theme; they are defined at the end of this file.

# Semantic button colors: the same in every theme
COLOR_BTN_RED   = "#dc3545"
COLOR_BTN_GREEN = "#28a745"
COLOR_BTN_BLUE  = "#007bff"
COLOR_BTN_CYAN  = "#4477ff"  ##17a2b8
COLOR_BTN_GRAY  = "#6c757d"
COLOR_BTN_HELP  = "#e83e8c"  # Help buttons app-wide
COLOR_BTN_CLOSE = "#555555"  # Close/dismiss buttons app-wide

# =============================================================================
# Default Color Scheme: the Classic theme
# =============================================================================
# These are the Classic values. The selected theme (theme.py) replaces the
# themeable ones at the end of this file, before any other module reads them.
# The condition_* colors carry meaning in every theme; a theme only picks how
# bright green/yellow/red/gray are (theme.STATUS_LEVELS). These are "bright".

DEFAULT_COLORS: Dict[str, str] = {
    # Main window
    'program_background': '#A52A2A',       # Maroon
    'program_foreground': '#FFFFFF',
    'menu_background': '#3050CC',          # Blue
    'menu_foreground': '#FFFFFF',
    'dropdown_background': '#E4E4E4',      # Menu dropdowns
    'dropdown_foreground': '#242424',
    'title_bar_background': '#F07800',     # Orange
    'title_bar_foreground': '#FFFFFF',
    # News feed marquee
    'newsfeed_background': '#242424',      # Dark gray
    'newsfeed_foreground': '#00FF00',      # Green text
    # Clock display
    'time_background': '#282864',          # Navy blue
    'time_foreground': '#FFFF00',
    # StatRep condition indicators (traffic light)
    #'condition_green': '#28A745',          # Good / normal
    'condition_green': '#20AA20',          # Good / normal
    #'condition_yellow': '#FFFF77',         # Caution / degraded
    'condition_yellow': '#FBEA1D',         # Caution / degraded  old color: #FFDC78
    #'condition_red': '#DC3534',            # Critical / emergency
    'condition_red': '#CC2020',            # Critical / emergency
    'condition_gray': '#6C757D',           # Unknown / no data
    'condition_purple': '#8000FF',         # Event marker
    'condition_magenta': '#FF00FF',        # Attack marker
    # Data tables
    'data_background': '#F5EDD7',          # Cream was F8F6F4
    'data_foreground': '#000000',
    # Live feed display
    'feed_background': '#000000',
    'feed_foreground': '#FFFFFF',
    # Module / dialog background
    'module_background': '#E4E4E4',
    'module_foreground': '#242424',
    'note_foreground': '#AA0000',          # "Note:" labels in dialogs
    'muted_foreground': '#555555',         # Secondary text, help headings
    # Inputs (text boxes, dropdowns, message boxes)
    'input_background': '#FFFFFF',
    'input_foreground': '#333333',
    'input_border': '#cccccc',
    'disabled_background': '#e9ecef',
    'disabled_foreground': '#999999',
    # Tables
    'grid_line': '#D2D0CF',
    'link_foreground': '#0000CC',          # Clickable callsigns and links
    'selection_background': '#cce5ff',
    'selection_foreground': '#000000',
    # Tooltips
    'tooltip_background': '#FFFFE1',
    'tooltip_foreground': '#000000',
}

# =============================================================================
# Watchlist objects (map overlay)
# =============================================================================

# Display name -> hex. The friendly names are what users see and what the
# watchlists table stores.
WATCHLIST_OBJECT_COLORS: Dict[str, str] = {
    'BLACK':  '#000000',
    'BLUE':   '#0000FF',
    'CYAN':   '#00FFFF',
    'GRAY':   '#808080',
    'GREEN':  '#00FF00',
    'ORANGE': '#f07800',
    'PINK':   '#ff66ff',
    'PURPLE': '#8000ff',
    'RED':    '#FF0000',
    'TEAL':   '#008080',
    'WHITE':  '#FFFFFF',
    'YELLOW': '#ffff00',
}
WATCHLIST_OBJECT_SHAPES = ['CIRCLE', 'SQUARE', 'TRIANGLE', 'STAR']
DEFAULT_OBJECT_COLOR = 'PINK'
DEFAULT_OBJECT_SHAPE = 'CIRCLE'


#'PINK':  '#e83e8c',
#'BLUE':  '#336699',
#'GREEN': '#20c997',


# =============================================================================
# Filter / Map / Slideshow
# =============================================================================

DEFAULT_FILTER_START  = "2023-01-01"
MAX_GROUP_NAME_LENGTH = 8
MAP_WIDTH             = 604
MAP_HEIGHT            = 340
SLIDESHOW_INTERVAL    = 5   # minutes between image changes

# =============================================================================
# Timing
# =============================================================================

INTERNET_CHECK_INTERVAL    = 30 * 60 * 1000   # 30 minutes in ms: re-check while offline
INTERNET_MONITOR_INTERVAL  = 5 * 60 * 1000    # 5 minutes in ms: re-check while online, to notice a dropped connection
NEWSFEED_TYPE_INTERVAL_MS  = 60               # ms per character during type-on
NEWSFEED_PAUSE_MS          = 20000            # ms to hold when window is full
NEWSFEED_SCROLL_DURATION_MS = 1000            # total ms for scroll-off phase

# Contacts roster retention. Hourly cleanup deletes rows whose insert_date is
# older than this many hours, keeping the JS8 Direct Message target/relay
# pickers focused on recently-heard stations.
CONTACTS_RETENTION_HOURS   = 6

# =============================================================================
# StatRep Table Headers
# =============================================================================

STATREP_HEADERS = [
    "", "Date Time", "Freq", "From", "To", "GID", "TID", "Grid", "Scope", "Map",
    "Powr", "H2O", "Med", "Comm", "Trvl", "Inet", "Fuel", "Food",
    "Crime", "Civil", "Wthr", "Remarks"
]

# =============================================================================
# StatRep Scope (old/new label compatibility)
# =============================================================================
# The wire/DB representation is always a single digit code ("1"-"5"); the
# combo box + DB + RF/commsrvr text is the display string for that code.
# Codes 1-4 were renamed and code 5 was retired (no successor, but it must
# stay decodable forever since old DB rows / other stations' RF traffic may
# still send it).
#
# SCOPE_USE_NEW_LABELS selects which label set is shown. It is True: the
# renamed labels are live. Everything that picks display text (SCOPE_OPTIONS,
# scope_text_for_code) follows it. Everything that resolves existing/incoming
# text back to a code (scope_code_for_text, SCOPE_RADIUS) understands both
# label sets, so old rows and older stations keep working. Setting it to
# False would bring the old labels back.
SCOPE_USE_NEW_LABELS = True

# Labels used before the rename. Still needed to decode old DB rows and RF traffic.
SCOPE_CODE_TO_TEXT_OLD = {
    "1": "My Location",
    "2": "My Community",
    "3": "My County",
    "4": "My Region",
    "5": "Other Location",
}

# Current labels. Code "5" has no successor; intentionally absent so it is not
# offered in the combo box, while remaining decodable via the OLD map fallback.
SCOPE_CODE_TO_TEXT_NEW = {
    "1": "My QTH",
    "2": "Community",
    "3": "County",
    "4": "Region",
}

SCOPE_CODE_TO_TEXT = SCOPE_CODE_TO_TEXT_NEW if SCOPE_USE_NEW_LABELS else SCOPE_CODE_TO_TEXT_OLD

# Text actually PERSISTED to the DB/RF wire remarks — deliberately distinct
# from SCOPE_CODE_TO_TEXT (the combo box picker stays "My QTH"/"Community"/
# "County"/"Region"; only what gets written on save/receive changed). Every
# statrep write path (local compose in statrep.py, and RF/commsrvr receipt
# parsing in little_gucci.py) should resolve through scope_db_text_for_code(),
# never scope_text_for_code(), so all newly-written rows agree.
SCOPE_CODE_TO_TEXT_DB = {
    "1": "MY QTH",
    "2": "CMNTY",
    "3": "COUNTY",
    "4": "REGION",
}

# Codes no longer offered as a picker choice, but still decodable from
# legacy DB rows / incoming RF traffic (see scope_text_for_code's fallback).
# "Other Location" (5) is retired.
SCOPE_RETIRED_CODES = {"5"}

# (display, code) pairs for building the Scope QComboBox.
SCOPE_OPTIONS = [
    (text, code) for code, text in SCOPE_CODE_TO_TEXT.items()
    if code not in SCOPE_RETIRED_CODES
]

# Reverse lookup covering ALL label sets (old, current-UI, and DB-persisted),
# so stored/incoming text resolves to its code regardless of which set, or
# which app version, produced it.
SCOPE_TEXT_TO_CODE = {}
for _code, _text in SCOPE_CODE_TO_TEXT_OLD.items():
    SCOPE_TEXT_TO_CODE[_text] = _code
for _code, _text in SCOPE_CODE_TO_TEXT_NEW.items():
    SCOPE_TEXT_TO_CODE[_text] = _code
for _code, _text in SCOPE_CODE_TO_TEXT_DB.items():
    SCOPE_TEXT_TO_CODE[_text] = _code
del _code, _text


def scope_code_for_text(text: str) -> str:
    """Display text (any label set: old, current UI, or DB-persisted) ->
    digit code. "" if unrecognized."""
    return SCOPE_TEXT_TO_CODE.get((text or "").strip(), "")


def scope_text_for_code(code: str) -> str:
    """Digit code -> current UI display text (for the combo box / console
    debug output). Falls back to the retired OLD text for any code the
    active set no longer defines. "Unknown" if invalid. NOT for DB writes —
    use scope_db_text_for_code() there."""
    return SCOPE_CODE_TO_TEXT.get(code, SCOPE_CODE_TO_TEXT_OLD.get(code, "Unknown"))


def scope_db_text_for_code(code: str) -> str:
    """Digit code -> text to persist to the DB / RF wire remarks. Falls back
    to the current UI text for any code the DB set doesn't define (e.g. the
    retired code "5", which has no successor)."""
    return SCOPE_CODE_TO_TEXT_DB.get(code, scope_text_for_code(code))


# Map-pin radius (px) by scope CODE, so every label set resolves consistently.
SCOPE_RADIUS_BY_CODE = {
    "1": 3,
    "2": 10,
    "3": 16,
    "4": 24,
    "5": 16,  # "Other Location" — retired but historic rows still carry it
}
SCOPE_RADIUS_DEFAULT = 3  # unknown/missing scope, treated like "My Location"/"My QTH"

# Back-compat TEXT-keyed view built from ALL label sets, since map rows key
# off whatever raw text is stored in the DB (old rows keep whichever text
# was current when they were written, forever).
SCOPE_RADIUS = {}
for _code, _text in SCOPE_CODE_TO_TEXT_OLD.items():
    SCOPE_RADIUS[_text] = SCOPE_RADIUS_BY_CODE[_code]
for _code, _text in SCOPE_CODE_TO_TEXT_NEW.items():
    SCOPE_RADIUS[_text] = SCOPE_RADIUS_BY_CODE[_code]
for _code, _text in SCOPE_CODE_TO_TEXT_DB.items():
    SCOPE_RADIUS[_text] = SCOPE_RADIUS_BY_CODE[_code]
del _code, _text

# =============================================================================
# Console Colors (ANSI)
# =============================================================================

class ConsoleColors:
    """ANSI color codes for console output."""
    SUCCESS = "\033[92m"   # Green
    WARNING = "\033[93m"   # Yellow
    ERROR   = "\033[91m"   # Red
    RESET   = "\033[0m"

# =============================================================================
# Default RSS News Feeds
# =============================================================================

DEFAULT_RSS_FEEDS: Dict[str, str] = {
    "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml",
    "AP News":    "https://news.google.com/rss/search?q=when:24h+site:apnews.com&hl=en-US&gl=US&ceid=US:en",
    "BBC World":  "https://feeds.bbci.co.uk/news/world/rss.xml",
    "Fox News":   "https://moxie.foxnews.com/google-publisher/latest.xml",
    "NPR News":   "https://feeds.npr.org/1001/rss.xml",
    "Reuters":    "https://news.google.com/rss/search?q=when:24h+site:reuters.com&hl=en-US&gl=US&ceid=US:en",
}

# =============================================================================
# RFI Watch Floor message tags (messages.rfi = 3, Watcher Reports = 4)
# =============================================================================
# The Watch Floor's Check In / Check Out / Watcher Notice / Watcher Report go out
# as plain group messages. Watcher Reports are saved with rfi = 4, the rest with
# rfi = 3, so Data Manager's "Delete RFI Messages" (rfi > 0) clears them along
# with RFIs (1, 5, 6, 7) and replies (2).
# rfi_watch_floor.py reads check-ins and check-outs back with watch_presence().

RFI_SYSTEM_MESSAGE = 3
RFI_WATCHER_REPORT = 4

# An original RFI carries its own status in messages.rfi. It is sent and received
# as RFI_NEW; rfi_status.update_rfi_statuses() moves it on as replies arrive.
RFI_NEW = 1
RFI_REPLY = 2
RFI_IN_PROCESS = 5          # claimed, not answered yet
RFI_ANSWERED = 6
RFI_CLOSED = 7
RFI_REQUESTS = (RFI_NEW, RFI_IN_PROCESS, RFI_ANSWERED, RFI_CLOSED)   # every original RFI

WATCH_FLOOR_GROUP = "WATCHER"
WATCH_CHECKIN_TAG = "{IN}"
WATCH_CHECKOUT_TAG = "{OUT}"
WATCH_FLOOR_NOTICE_TAG = "NOTICE*"
MESSAGE_QUOTE_SEPARATOR = "----------"       # starts the quoted original in a reply
WATCH_FLOOR_REPORT_TAGS = ("RFI WATCHER REPORT*", "RFI WATCH FLOOR REPORT*")


def _to_watch_floor(target: str) -> bool:
    return (target or "").strip().lstrip("@").upper() == WATCH_FLOOR_GROUP


def watch_presence(message: str, target: str) -> str:
    """"in" for a Watch Floor check-in, "out" for a check-out, else "".

    The keyword ({IN} or {OUT}, any case) may be anywhere in the message's own
    text; the first one counts. Only messages to WATCHER count, so explaining
    the keywords to another group checks nobody in. Quoted text is ignored, so
    replying to a check-in does not check you in."""
    if not _to_watch_floor(target):
        return ""
    own = (message or "").split(MESSAGE_QUOTE_SEPARATOR, 1)[0].upper()
    found = [(own.find(tag), kind) for tag, kind in
             ((WATCH_CHECKIN_TAG, "in"), (WATCH_CHECKOUT_TAG, "out")) if tag in own]
    return min(found)[1] if found else ""


def is_watch_floor_message(message: str, target: str) -> bool:
    """True when a plain group message is RFI Watch Floor traffic: a check-in or
    check-out, a Watcher Notice to WATCHER, or a Watcher Report (any case)."""
    text = (message or "").strip().upper()
    if not text:
        return False
    if watch_presence(message, target):
        return True
    if any(tag in text for tag in WATCH_FLOOR_REPORT_TAGS):
        return True
    return _to_watch_floor(target) and WATCH_FLOOR_NOTICE_TAG in text


def watch_floor_rfi_flag(message: str, target: str) -> int:
    """messages.rfi value for a plain group message: RFI_WATCHER_REPORT (4) for
    a Watcher Report, RFI_SYSTEM_MESSAGE (3) for other Watch Floor traffic,
    0 for anything else."""
    text = (message or "").upper()
    if any(tag in text for tag in WATCH_FLOOR_REPORT_TAGS):
        return RFI_WATCHER_REPORT
    return RFI_SYSTEM_MESSAGE if is_watch_floor_message(message, target) else 0


# =============================================================================
# Active theme
# =============================================================================
# Must stay at the end of this file: it replaces the Classic colors above with
# the selected theme's, and the names below are then read from the result.

import theme as _theme

_theme.apply_saved(globals())

COLOR_INPUT_BG      = DEFAULT_COLORS['input_background']
COLOR_INPUT_TEXT    = DEFAULT_COLORS['input_foreground']
COLOR_INPUT_BORDER  = DEFAULT_COLORS['input_border']
COLOR_DISABLED_BG   = DEFAULT_COLORS['disabled_background']
COLOR_DISABLED_TEXT = DEFAULT_COLORS['disabled_foreground']
COLOR_SELECTION_BG  = DEFAULT_COLORS['selection_background']
COLOR_SELECTION_FG  = DEFAULT_COLORS['selection_foreground']
COLOR_GRID_LINE     = DEFAULT_COLORS['grid_line']
COLOR_LINK          = DEFAULT_COLORS['link_foreground']
COLOR_MUTED_TEXT    = DEFAULT_COLORS['muted_foreground']
COLOR_NOTE_TEXT     = DEFAULT_COLORS['note_foreground']
COLOR_TOOLTIP_BG    = DEFAULT_COLORS['tooltip_background']
COLOR_TOOLTIP_FG    = DEFAULT_COLORS['tooltip_foreground']

# Character counters under message boxes: dialog text softened one sixth of the
# way toward the dialog background (#444444 in Classic), so it stays readable
# on any theme's dialog background.
COLOR_COUNTER_TEXT = _theme.mix(
    DEFAULT_COLORS['module_foreground'], DEFAULT_COLORS['module_background'], 1 / 6)

# Application-wide tooltip style.
APP_TOOLTIP_QSS = (
    f"QToolTip {{ background-color: {COLOR_TOOLTIP_BG}; color: {COLOR_TOOLTIP_FG};"
    f" border: 1px solid {COLOR_TOOLTIP_FG}; }}"
)
