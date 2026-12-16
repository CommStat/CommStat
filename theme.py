# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
theme.py - Color themes.

A theme is one row of the `themes` table: a name plus a JSON object of
{"role": "#RRGGBB"}. The selected theme's uuid is the `theme_uuid` key in
config.ini.

constants.py calls apply_saved() as its last step, so the selected theme's
colors replace the Classic values in DEFAULT_COLORS before any other module
copies them. A theme therefore takes effect when CommStat starts.

Anything wrong (no table, no row, bad JSON, a bad color value) leaves the
Classic color in place. Nothing here raises at startup.

This module must not import constants (constants imports it).
"""

import configparser
import json
import re
import sqlite3
import sys
import uuid as _uuid
from typing import Dict, List, Tuple

FORMAT_VERSION = 1
THEME_FILE_EXTENSION = ".commstat-theme"
MAX_NAME_LENGTH = 30

# The built-in Classic theme (today's colors). Selecting it, or selecting
# nothing, leaves DEFAULT_COLORS as constants.py defines it.
CLASSIC_UUID = "00000000-0000-4000-8000-000000000001"
CLASSIC_NAME = "CommStat Classic"

# Themeable roles: (key, label, group, backgrounds this text color sits on).
# The last item is empty for backgrounds and lines; for a text color it lists
# the background roles it must stay readable against.
ROLES: List[Tuple[str, str, str, Tuple[str, ...]]] = [
    ("program_background",   "Window background",        "Main window", ()),
    ("program_foreground",   "Window text",              "Main window", ("program_background",)),
    ("menu_background",      "Menu bar background",      "Main window", ()),
    ("menu_foreground",      "Menu bar text",            "Main window", ("menu_background",)),
    ("dropdown_background",  "Menu dropdown background", "Main window", ()),
    ("dropdown_foreground",  "Menu dropdown text",       "Main window", ("dropdown_background",)),
    ("title_bar_background", "Table header background",  "Main window", ()),
    ("title_bar_foreground", "Table header text",        "Main window", ("title_bar_background",)),
    ("newsfeed_background",  "News ticker background",   "Main window", ()),
    ("newsfeed_foreground",  "News ticker text",         "Main window", ("newsfeed_background",)),
    ("time_background",      "Clock background",         "Main window", ()),
    ("time_foreground",      "Clock text",               "Main window", ("time_background",)),
    ("feed_background",      "Live feed background",     "Main window", ()),
    ("feed_foreground",      "Live feed text",           "Main window", ("feed_background",)),
    ("data_background",      "Table background",         "Tables", ()),
    ("data_foreground",      "Table text",               "Tables", ("data_background",)),
    ("grid_line",            "Table grid lines",         "Tables", ()),
    ("link_foreground",      "Links and callsigns",      "Tables", ("data_background",)),
    ("selection_background", "Selected row background",  "Tables", ()),
    ("selection_foreground", "Selected row text",        "Tables", ("selection_background",)),
    ("module_background",    "Module background",        "Dialogs", ()),
    ("module_foreground",    "Module text",              "Dialogs", ("module_background",)),
    ("note_foreground",      "Note labels",              "Dialogs", ("module_background",)),
    ("muted_foreground",     "Secondary text",           "Dialogs", ("module_background", "input_background")),
    ("input_background",     "Input background",         "Inputs", ()),
    ("input_foreground",     "Input text",               "Inputs", ("input_background",)),
    ("input_border",         "Input border",             "Inputs", ()),
    ("disabled_background",  "Disabled input background", "Inputs", ()),
    ("disabled_foreground",  "Disabled input text",      "Inputs", ()),
    ("tooltip_background",   "Tooltip background",       "Inputs", ()),
    ("tooltip_foreground",   "Tooltip text",             "Inputs", ("tooltip_background",)),
]
ROLE_KEYS = [r[0] for r in ROLES]
ROLE_LABELS = {r[0]: r[1] for r in ROLES}

# Roles added after themes already existed. A theme that does not have one
# uses its own color for the role it was split from, so it looks as it did.
ROLE_FALLBACKS = {
    "dropdown_background": "module_background",
    "dropdown_foreground": "module_foreground",
}

# Status colors (green / yellow / red / gray). They mean the same thing in
# every theme; a theme only picks how bright they are. The level is stored in
# the theme's colors as {"status_level": "medium"}; no entry means "bright",
# which is the Classic condition_* values in constants.py.
STATUS_LEVEL_KEY = "status_level"
STATUS_KEYS = ("condition_green", "condition_yellow", "condition_red", "condition_gray")
STATUS_LEVELS: Dict[str, Dict[str, str]] = {
    "bright": {},
    "medium": {"condition_green": "#1C8A1C", "condition_yellow": "#D9B44A",
               "condition_red": "#A81C1C", "condition_gray": "#5A6268"},
    "dark":   {"condition_green": "#176B17", "condition_yellow": "#B08D2E",
               "condition_red": "#861818", "condition_gray": "#484E53"},
}
STATUS_LEVEL_LABELS = [("Bright", "bright"), ("Medium", "medium"), ("Dark", "dark")]

# Highlighted message rows (Messages table, RFI Watch Floor): RFI pink, RFI
# reply gray, Watcher Report green. They follow the theme's status level too.
# "text" is the text color that reads on all three backgrounds of that level.
RFI_ROW_LEVELS: Dict[str, Dict[str, str]] = {
    "bright": {"rfi": "#FFD1DC", "reply": "#D9D9D9", "report": "#D1FFD1", "text": "#333333"},
    "medium": {"rfi": "#D9A0AE", "reply": "#ABABAB", "report": "#9FCF9F", "text": "#222222"},
    "dark":   {"rfi": "#7A3346", "reply": "#555555", "report": "#2F6B3A", "text": "#F2F2F2"},
}

MIN_TEXT_CONTRAST = 4.5

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

# Filled in by apply_saved().
CLASSIC: Dict[str, str] = {}     # every DEFAULT_COLORS entry before a theme was applied
ACTIVE_UUID = CLASSIC_UUID       # the theme actually in effect for this run
ACTIVE_NAME = CLASSIC_NAME
ACTIVE_STATUS_LEVEL = "bright"   # the active theme's status level


# ── Color helpers ─────────────────────────────────────────────────────────────

def is_hex(value) -> bool:
    return isinstance(value, str) and bool(_HEX_RE.match(value))


def _rgb(color: str) -> Tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def mix(a: str, b: str, t: float) -> str:
    """The color t of the way from a to b (t = 0 gives a, t = 1 gives b)."""
    ra, ga, ba = _rgb(a)
    rb, gb, bb = _rgb(b)
    return "#{:02X}{:02X}{:02X}".format(
        round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def luminance(color: str) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(fg: str, bg: str) -> float:
    """WCAG contrast ratio between two colors, 1 (none) to 21 (black on white)."""
    hi, lo = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable_on(color: str, background: str, minimum: float = 3.0) -> str:
    """*color* if it can be read on *background*; otherwise the same hue pushed
    toward white or black until it can. For fixed-meaning text colors (status
    words, action links) that sit on a themed background."""
    if contrast(color, background) >= minimum:
        return color
    toward = "#FFFFFF" if luminance(background) < 0.4 else "#000000"
    for step in range(1, 11):
        candidate = mix(color, toward, step / 10)
        if contrast(candidate, background) >= MIN_TEXT_CONTRAST:
            return candidate
    return toward


# ── Validation ────────────────────────────────────────────────────────────────

def validate(colors) -> Dict[str, str]:
    """The usable part of a theme's colors: known roles with #RRGGBB values.
    Unknown roles and bad values are dropped, never raised on."""
    if not isinstance(colors, dict):
        return {}
    out = {k: v.upper() for k, v in colors.items() if k in ROLE_LABELS and is_hex(v)}
    level = colors.get(STATUS_LEVEL_KEY)
    if isinstance(level, str) and level.lower() in STATUS_LEVELS:
        out[STATUS_LEVEL_KEY] = level.lower()
    return out


def status_colors(level) -> Dict[str, str]:
    """The four status colors at *level* (an unknown level means bright)."""
    out = {k: CLASSIC[k] for k in STATUS_KEYS if k in CLASSIC}
    out.update(STATUS_LEVELS.get(level, {}))
    return out


def rfi_row_colors(level=None) -> Dict[str, str]:
    """The highlighted-row colors ("rfi", "reply", "report" backgrounds and
    their "text" color) at *level*; None means the active theme's level, an
    unknown level means bright."""
    if level is None:
        level = ACTIVE_STATUS_LEVEL
    return dict(RFI_ROW_LEVELS.get(level, RFI_ROW_LEVELS["bright"]))


def with_fallbacks(colors: Dict[str, str]) -> Dict[str, str]:
    """*colors* plus any ROLE_FALLBACKS role it lacks but has the source for."""
    out = dict(colors)
    for key, source in ROLE_FALLBACKS.items():
        if key not in out and source in out:
            out[key] = out[source]
    return out


def resolved(colors) -> Dict[str, str]:
    """A complete set of themeable colors: Classic with this theme's valid
    colors laid over it. Also carries the theme's status_level."""
    full = {k: CLASSIC[k] for k in ROLE_KEYS if k in CLASSIC}
    full[STATUS_LEVEL_KEY] = "bright"
    full.update(with_fallbacks(validate(colors)))
    return full


def contrast_problems(colors) -> List[Tuple[str, str, float]]:
    """(text role, background role, ratio) for every pair under MIN_TEXT_CONTRAST."""
    full = resolved(colors)
    problems = []
    for key, _label, _group, backgrounds in ROLES:
        for bg in backgrounds:
            if key in full and bg in full:
                ratio = contrast(full[key], full[bg])
                if ratio < MIN_TEXT_CONTRAST:
                    problems.append((key, bg, ratio))
    return problems


def clean_name(name) -> str:
    """A theme name made safe to store and show: one line, trimmed, length-limited."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    return name[:MAX_NAME_LENGTH]


def new_uuid() -> str:
    return str(_uuid.uuid4())


# ── Theme files (import / export) ─────────────────────────────────────────────

def to_file_text(theme_uuid: str, name: str, author: str, colors) -> str:
    """The JSON text of a theme file."""
    return json.dumps({
        "commstat_theme": FORMAT_VERSION,
        "uuid": theme_uuid,
        "name": clean_name(name),
        "author": clean_name(author),
        "format_version": FORMAT_VERSION,
        "colors": validate(colors),
    }, indent=2)


def from_file_text(text: str) -> Dict:
    """Parse a theme file. Returns {"uuid", "name", "author", "colors"}.

    Raises ValueError with a message for the user when the file is not a
    usable theme. Unknown roles are dropped; roles the file lacks are simply
    absent (they fall back to Classic when the theme is used)."""
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        raise ValueError("This file is not a CommStat theme (it is not valid JSON).")
    if not isinstance(data, dict) or not isinstance(data.get("colors"), dict):
        raise ValueError("This file is not a CommStat theme (it has no colors).")
    colors = validate(data["colors"])
    if not colors:
        raise ValueError("This theme file has no colors that CommStat recognizes.")
    name = clean_name(data.get("name"))
    if not name:
        raise ValueError("This theme file has no name.")
    theme_uuid = str(data.get("uuid") or "")
    try:
        theme_uuid = str(_uuid.UUID(theme_uuid))
    except ValueError:
        theme_uuid = new_uuid()
    return {"uuid": theme_uuid, "name": name,
            "author": clean_name(data.get("author")), "colors": colors}


# ── Startup ───────────────────────────────────────────────────────────────────

def _selected_uuid(config_path: str) -> str:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(config_path)
        return parser.get("DIRECTEDCONFIG", "theme_uuid", fallback="").strip()
    except (configparser.Error, OSError, UnicodeDecodeError):
        return ""


def _read_theme(db_path: str, theme_uuid: str):
    """(name, colors) for a stored theme, or None."""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        try:
            row = conn.execute(
                "SELECT name, colors FROM themes WHERE uuid = ?", (theme_uuid,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        return row[0], validate(json.loads(row[1]))
    except (ValueError, TypeError):
        return None


def apply_saved(constants_globals: dict) -> None:
    """Lay the selected theme over DEFAULT_COLORS. Called once, by constants.py."""
    global ACTIVE_UUID, ACTIVE_NAME, ACTIVE_STATUS_LEVEL
    default_colors = constants_globals["DEFAULT_COLORS"]
    CLASSIC.clear()
    CLASSIC.update(default_colors)
    ACTIVE_STATUS_LEVEL = "bright"
    try:
        selected = _selected_uuid(constants_globals.get("CONFIG_FILE", "config.ini"))
        if not selected or selected == CLASSIC_UUID:
            return
        theme = _read_theme(constants_globals.get("DATABASE_FILE", "traffic.db3"), selected)
        if theme is None:
            return
        name, colors = theme
        colors = with_fallbacks(colors)
        level = colors.pop(STATUS_LEVEL_KEY, "bright")
        default_colors.update(colors)
        default_colors.update(status_colors(level))
        ACTIVE_UUID, ACTIVE_NAME = selected, name or "Theme"
        ACTIVE_STATUS_LEVEL = level
    except Exception as e:     # a theme must never stop CommStat from starting
        default_colors.clear()
        default_colors.update(CLASSIC)
        ACTIVE_UUID, ACTIVE_NAME = CLASSIC_UUID, CLASSIC_NAME
        ACTIVE_STATUS_LEVEL = "bright"
        print(f"[theme] Could not load the selected theme ({e}); using Classic.")


# ── Qt style and palette (Linux) ──────────────────────────────────────────────

def apply_to_app(app, colors: Dict[str, str]) -> None:
    """Call once, right after the QApplication is created, with DEFAULT_COLORS.

    Linux only; does nothing on Windows and macOS, whose native styles obey
    CommStat's stylesheets. On Linux the desktop can hand every Qt program its
    own style and colors (qt5ct, Kvantum), and some of those ignore parts of
    the stylesheets: the menu bar is drawn half dark with its names cut off,
    and message boxes take the desktop's dark colors even in Classic. Fusion
    is built into Qt and obeys the stylesheets.

    Classic: Fusion's own light palette.
    Other themes: a palette built from the theme's colors, so the parts no
    stylesheet reaches (message boxes, file pickers, scroll bars, plain check
    boxes) match the rest of CommStat. Never raises."""
    if not sys.platform.startswith("linux"):
        return
    try:
        app.setStyle("Fusion")
        if ACTIVE_UUID == CLASSIC_UUID:
            app.setPalette(app.style().standardPalette())
            return
        from PyQt5 import QtGui

        def qc(name: str) -> "QtGui.QColor":
            return QtGui.QColor(colors.get(name, "#808080"))

        P = QtGui.QPalette
        window = qc("module_background")
        roles = {
            P.Window:          window,
            P.WindowText:      qc("module_foreground"),
            P.Base:            qc("input_background"),
            P.AlternateBase:   qc("data_background"),
            P.Text:            qc("input_foreground"),
            P.Button:          qc("input_background"),
            P.ButtonText:      qc("input_foreground"),
            P.BrightText:      QtGui.QColor("#FFFFFF"),
            P.Highlight:       qc("selection_background"),
            P.HighlightedText: qc("selection_foreground"),
            P.ToolTipBase:     qc("tooltip_background"),
            P.ToolTipText:     qc("tooltip_foreground"),
            P.Link:            qc("link_foreground"),
            P.LinkVisited:     qc("link_foreground"),
            P.PlaceholderText: qc("muted_foreground"),
            # 3-D edge shades worked out from the dialog background
            P.Light:           window.lighter(150),
            P.Midlight:        window.lighter(125),
            P.Mid:             window.darker(130),
            P.Dark:            window.darker(200),
            P.Shadow:          QtGui.QColor("#000000"),
        }
        pal = QtGui.QPalette()
        for role, value in roles.items():
            pal.setColor(role, value)
        disabled = qc("disabled_foreground")
        for role in (P.WindowText, P.Text, P.ButtonText, P.HighlightedText):
            pal.setColor(P.Disabled, role, disabled)
        app.setPalette(pal)
    except Exception as e:     # a style must never stop CommStat from starting
        print(f"[theme] Could not set the Fusion style ({e}).")


# ── Title bar (Windows) ───────────────────────────────────────────────────────

# Title bar color per status level. No entry = leave the bar alone.
TITLE_BAR_COLORS = {"dark": "#000000", "medium": "#000000"}
TITLE_BAR_TEXT = "#FFFFFF"


def _color_title_bar(hwnd: int) -> None:
    """Black bar, white text: Windows 11 by exact color, Windows 10 by its
    built-in dark bar (also black)."""
    import ctypes
    from ctypes import wintypes
    set_attr = ctypes.windll.dwmapi.DwmSetWindowAttribute

    def put(attr: int, value: int) -> bool:
        v = ctypes.c_int(value)
        return set_attr(wintypes.HWND(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v)) == 0

    def colorref(hex_color: str) -> int:      # Windows wants 0x00BBGGRR
        r, g, b = _rgb(hex_color)
        return (b << 16) | (g << 8) | r

    # Built-in dark bar: 20 on Win10 2004+ / Win11, 19 on Win10 1809-1909
    put(20, 1) or put(19, 1)
    # Exact colors: Windows 11 only; these calls fail harmlessly on Windows 10
    put(35, colorref(TITLE_BAR_COLORS[ACTIVE_STATUS_LEVEL]))    # DWMWA_CAPTION_COLOR
    put(36, colorref(TITLE_BAR_TEXT))                           # DWMWA_TEXT_COLOR


def _title_bars_wanted() -> bool:
    return sys.platform == "win32" and ACTIVE_STATUS_LEVEL in TITLE_BAR_COLORS


def apply_title_bar(window) -> None:
    """Windows only: color one window's title bar for the active theme's status
    level. Call before window.show(), so it never appears white. Never raises."""
    if not _title_bars_wanted():
        return
    try:
        _color_title_bar(int(window.winId()))
    except Exception as e:     # a title bar must never stop CommStat from starting
        print(f"[theme] Could not set the title bar color ({e}).")


def _refresh_title_bars(_focus_window=None) -> None:
    """Color the title bar of every open window and keep its text white.

    Windows grays the title of a window that is not active and has no setting
    for that color, so each bar is redrawn in its active look."""
    try:
        import ctypes
        from ctypes import wintypes
        from PyQt5.QtCore import Qt
        from PyQt5.QtGui import QGuiApplication
        WM_NCACTIVATE = 0x0086
        for window in QGuiApplication.topLevelWindows():
            # Windows and dialogs only: not menus, dropdown lists or tooltips.
            if (window.isVisible() and window.type() in (Qt.Window, Qt.Dialog)
                    and not window.flags() & Qt.FramelessWindowHint):
                hwnd = int(window.winId())
                looks = (1,)
                if window.property("titleBarHwnd") != hwnd:
                    _color_title_bar(hwnd)
                    window.setProperty("titleBarHwnd", hwnd)
                    looks = (0, 1)      # a new color only shows once the look changes
                for active in looks:
                    ctypes.windll.user32.DefWindowProcW(
                        wintypes.HWND(hwnd), WM_NCACTIVATE, wintypes.WPARAM(active), wintypes.LPARAM(0))
    except Exception as e:
        print(f"[theme] Could not update the title bars ({e}).")


def watch_title_bars(app) -> None:
    """Windows only: apply the title bar colors to every window CommStat opens,
    message boxes included. Focus changes whenever a window opens or stops being
    the active one, so that is when the bars are updated. Call once at startup."""
    if _title_bars_wanted():
        app.focusWindowChanged.connect(_refresh_title_bars)
