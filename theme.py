# Copyright (c) 2026 Manuel Ochoa
# This file is part of CommStat.
# Licensed under the GNU General Public License v3.0.
"""
theme.py - Light / dark color theme for the CommStat user interface.

Every themed color has a *job* name (program_background, input_border,
selection_background ...) instead of being typed into a stylesheet. The active
color set fills those names:

  light   today's CommStat colors (the default)
  dark    standard neutral dark colors (added in a later step)
  auto    light or dark, following the operating system
  custom  the user's own colors (Settings > Theme > Custom colors...), built on
          top of light or dark and saved in the [THEMECOLORS] section of config.ini

Colors that carry meaning (StatRep status, how a message arrived, alerts,
connection status, action buttons, map overlays ...) are NOT themed: they live
in FIXED_COLORS and look the same in every mode.

The mode is decided once, the first time a color is asked for, and kept until
CommStat restarts. It comes from (first match wins):
  1. the COMMSTAT_THEME environment variable (light / dark / auto / custom) - for testing
  2. "theme" in the [DIRECTEDCONFIG] section of config.ini
  3. light

Nothing here may stop CommStat from starting: any error while reading the
setting or asking the operating system falls back to light.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple

from config_utils import read_config, write_config
from constants import (
    CONFIG_FILE, DEFAULT_COLORS,
    COLOR_INPUT_TEXT, COLOR_INPUT_BORDER, COLOR_DISABLED_BG, COLOR_DISABLED_TEXT,
    COLOR_BTN_RED, COLOR_BTN_GREEN, COLOR_BTN_BLUE, COLOR_BTN_CYAN, COLOR_BTN_GRAY,
    COLOR_BTN_HELP, COLOR_BTN_CLOSE,
)

MODES = ("light", "dark", "auto", "custom")
DEFAULT_MODE = "light"
SETTING_KEY = "theme"            # [DIRECTEDCONFIG] theme = light | dark | auto | custom
ENV_OVERRIDE = "COMMSTAT_THEME"
CUSTOM_SECTION = "THEMECOLORS"   # [THEMECOLORS] base = light | dark, then <name> = <color>

_HERE = Path(__file__).parent.resolve()

# =============================================================================
# Fixed colors - carry meaning, identical in every mode
# =============================================================================

_FIXED_KEYS = (
    # StatRep condition indicators (tables, map, StatRep dialog)
    "condition_green", "condition_yellow", "condition_red", "condition_gray",
    "condition_purple", "condition_magenta",
    # Panels that are already dark in the light theme
    "newsfeed_background", "newsfeed_foreground",
    "time_background", "time_foreground",
    "feed_background", "feed_foreground",
)

FIXED_COLORS: Dict[str, str] = {key: DEFAULT_COLORS[key] for key in _FIXED_KEYS}
FIXED_COLORS.update({
    # Action buttons
    "button_red":   COLOR_BTN_RED,
    "button_green": COLOR_BTN_GREEN,
    "button_blue":  COLOR_BTN_BLUE,
    "button_cyan":  COLOR_BTN_CYAN,
    "button_gray":  COLOR_BTN_GRAY,
    "button_help":  COLOR_BTN_HELP,
    "button_close": COLOR_BTN_CLOSE,
    "button_text":  "#FFFFFF",
})

# =============================================================================
# Themed colors - one value per job
# =============================================================================

# Light = today's CommStat colors, exactly. Keep every value identical to what
# the code uses now; the light theme must not change a single pixel.
LIGHT_COLORS: Dict[str, str] = {
    # Main window (from DEFAULT_COLORS)
    "program_background":   DEFAULT_COLORS["program_background"],
    "program_foreground":   DEFAULT_COLORS["program_foreground"],
    "menu_background":      DEFAULT_COLORS["menu_background"],
    "menu_foreground":      DEFAULT_COLORS["menu_foreground"],
    "title_bar_background": DEFAULT_COLORS["title_bar_background"],
    "title_bar_foreground": DEFAULT_COLORS["title_bar_foreground"],
    # Data tables
    "data_background":      DEFAULT_COLORS["data_background"],
    "data_foreground":      DEFAULT_COLORS["data_foreground"],
    "grid_line":            "#D2D0CF",   # main-window tables
    "dialog_grid_line":     "#cccccc",   # dialog tables
    # Dialogs / modules
    "module_background":    DEFAULT_COLORS["module_background"],
    "module_foreground":    DEFAULT_COLORS["module_foreground"],
    "module_foreground_strong": "#000000",   # explanatory text drawn in pure black
    "tool_foreground":      "#333333",   # text color handed to Brevity / Grid Finder
    "secondary_foreground": "#444444",   # character counters, muted labels
    # Grey info boxes (e.g. QRZ Settings test result)
    "info_box_background":  "#f0f0f0",
    "info_box_foreground":  "#333333",
    "info_box_muted":       "#555555",
    # Input boxes
    "input_background":          "#FFFFFF",
    "input_foreground":          COLOR_INPUT_TEXT,
    "input_border":              COLOR_INPUT_BORDER,
    "input_focus_border":        "#007bff",
    "input_disabled_background": COLOR_DISABLED_BG,
    "input_disabled_foreground": COLOR_DISABLED_TEXT,
    "placeholder_foreground":    "#8A8A8A",
    "button_disabled_background": "#cccccc",
    "button_disabled_foreground": "#888888",
    # Selection
    "selection_background": "#cce5ff",
    "selection_foreground": "#000000",
    # Tooltips and right-click menus
    "tooltip_background":   "#FFFFE1",
    "tooltip_foreground":   "#000000",
    "tooltip_selection":    "#e6e600",   # highlighted item in the yellow right-click menu
    # Main window
    "toggle_inactive_background": "#DDDDDD",   # map-panel buttons (US, EU, Images ...) when off
    "toggle_inactive_foreground": "#000000",
    "menu_indicator_border":      "#7f7f7f",   # check boxes inside menus
    "menu_indicator_checked":     DEFAULT_COLORS["menu_background"],   # ticked menu check boxes
    "filter_input_border":        "rgba(0,0,0,0.25)",   # custom filter bar boxes
    # Help pages
    "help_background":      "#FFFFFF",
    "help_foreground":      COLOR_INPUT_TEXT,
    "help_heading":         "#555555",
    "help_border":          "#C8C8C8",
    "help_callout_yellow":  "#FFF6DA",   # tinted tip boxes in help pages
    "help_callout_green":   "#F0F7F1",
    "help_callout_pink":    "#FDEEF5",
    "help_callout_blue":    "#EAF2FA",
    "help_table_header":    "#E6E6E6",   # striped example tables in help pages
    "help_table_row":       "#FAFAFA",
    "help_table_row_alt":   "#F2F2F2",
    "help_caption":         "#888888",   # small grey captions in help pages
    "panel_border":         "#999999",   # thin border around boxes on a panel
    "list_group_heading":   "#00008B",   # bold group headings inside drop-down lists
    # Links and note text
    "link":                 "#0000CC",
    "detail_link":          "#0078d7",   # links inside message / RFI / StatRep detail text
    # "Note:", "Tip:", "Limitations:" labels. Three reds are in use today; dark
    # mode will draw all three in one lighter red.
    "note_foreground":        "#CC0000",
    "note_foreground_deep":   "#AA0000",
    "note_foreground_bright": "#FF0000",
}

# Dark = standard neutral dark colors (the style of VS Code and most dark apps).
# CommStat's maroon / blue / orange appear only in light.
_TEXT      = "#E0E0E0"
_TEXT_DIM  = "#A0A0A0"
_BORDER    = "#555555"
_LINK      = "#4FC1FF"
_NOTE_RED  = "#FF6B6B"

DARK_COLORS: Dict[str, str] = {
    # Main window
    "program_background":   "#1E1E1E",
    "program_foreground":   _TEXT,
    "menu_background":      "#37373D",   # menu bar, menu section titles, chosen item
    "menu_foreground":      _TEXT,
    "title_bar_background": "#333337",   # table column headers
    "title_bar_foreground": _TEXT,
    # Data tables
    "data_background":      "#252526",
    "data_foreground":      _TEXT,
    "grid_line":            _BORDER,
    "dialog_grid_line":     _BORDER,
    # Dialogs / modules
    "module_background":    "#2B2B2B",
    "module_foreground":    _TEXT,
    "module_foreground_strong": _TEXT,
    "tool_foreground":      _TEXT,
    "secondary_foreground": _TEXT_DIM,
    "info_box_background":  "#333337",
    "info_box_foreground":  _TEXT,
    "info_box_muted":       _TEXT_DIM,
    # Input boxes
    "input_background":          "#3C3C3C",
    "input_foreground":          _TEXT,
    "input_border":              _BORDER,
    "input_focus_border":        "#3794FF",
    "input_disabled_background": "#2D2D30",
    "input_disabled_foreground": "#6E6E6E",
    "placeholder_foreground":    "#9A9A9A",
    "button_disabled_background": "#3C3C3C",
    "button_disabled_foreground": "#6E6E6E",
    # Selection
    "selection_background": "#264F78",
    "selection_foreground": "#FFFFFF",
    # Tooltips and right-click menus
    "tooltip_background":   "#252526",
    "tooltip_foreground":   _TEXT,
    "tooltip_selection":    "#264F78",
    # Main window
    "toggle_inactive_background": "#3C3C3C",
    "toggle_inactive_foreground": _TEXT,
    "menu_indicator_border":      "#8A8A8A",
    "menu_indicator_checked":     "#3794FF",
    "filter_input_border":        "rgba(255,255,255,0.25)",
    # Help pages
    "help_background":      "#1E1E1E",
    "help_foreground":      _TEXT,
    "help_heading":         "#C8C8C8",
    "help_border":          _BORDER,
    "help_callout_yellow":  "#3A3524",
    "help_callout_green":   "#24352A",
    "help_callout_pink":    "#3A2430",
    "help_callout_blue":    "#23303D",
    "help_table_header":    "#3C3C3C",
    "help_table_row":       "#2B2B2B",
    "help_table_row_alt":   "#303030",
    "help_caption":         _TEXT_DIM,
    "panel_border":         _BORDER,
    "list_group_heading":   "#9CDCFE",
    # Links and note text
    "link":                 _LINK,
    "detail_link":          _LINK,
    "note_foreground":        _NOTE_RED,
    "note_foreground_deep":   _NOTE_RED,
    "note_foreground_bright": _NOTE_RED,
}

_SETS = {"light": LIGHT_COLORS, "dark": DARK_COLORS}

# =============================================================================
# Operating-system light/dark detection
# =============================================================================

# Linux theme names that mean dark. Raspberry Pi OS's dark theme is "PiXnoir";
# many dark themes (e.g. "Midnight-Night") never say "dark".
_DARK_NAME_HINTS = ("dark", "night", "noir", "black")


def _run(cmd, timeout: float = 2.0) -> Optional[str]:
    """Run a small command and return its output, or None if it fails in any way."""
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip().strip("'\"")


def _name_looks_dark(name: Optional[str]) -> bool:
    return bool(name) and any(hint in name.lower() for hint in _DARK_NAME_HINTS)


def _windows_is_dark() -> Optional[bool]:
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        try:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        finally:
            winreg.CloseKey(key)
        return value == 0
    except Exception:
        return None


def _macos_is_dark() -> Optional[bool]:
    # "defaults" prints "Dark" in dark mode and fails (key not set) in light mode.
    out = _run(["defaults", "read", "-g", "AppleInterfaceStyle"])
    return out is not None and out.lower() == "dark"


def _home() -> Path:
    return Path.home()


def _ini_value(path: Path, key: str) -> Optional[str]:
    """The value of "key=value" in a small settings file, or None."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return None
    for line in text.splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip().lower() == key.lower():
            return value.strip().strip("'\"")
    return None


def _kde_is_dark() -> Optional[bool]:
    scheme = _ini_value(_home() / ".config" / "kdeglobals", "ColorScheme")
    return None if scheme is None else _name_looks_dark(scheme)


def _lxde_is_dark() -> Optional[bool]:
    # LXDE, and Raspberry Pi OS on X11 ("LXDE-pi"; its dark theme is PiXnoir)
    for profile in ("LXDE-pi", "LXDE"):
        name = _ini_value(_home() / ".config" / "lxsession" / profile / "desktop.conf",
                          "sGtk/ThemeName")
        if name:
            return _name_looks_dark(name)
    return None


def _xfce_is_dark() -> Optional[bool]:
    name = _run(["xfconf-query", "-c", "xsettings", "-p", "/Net/ThemeName"])
    return _name_looks_dark(name) if name else None


def _gtk3_settings_is_dark() -> Optional[bool]:
    # ~/.config/gtk-3.0/settings.ini, written by many desktops' appearance tools
    path = _home() / ".config" / "gtk-3.0" / "settings.ini"
    prefer = _ini_value(path, "gtk-application-prefer-dark-theme")
    if prefer is not None and prefer.lower() in ("1", "true"):
        return True
    name = _ini_value(path, "gtk-theme-name")
    return _name_looks_dark(name) if name else None


def _linux_is_dark() -> Optional[bool]:
    # 1. GTK_THEME environment variable: GTK programs follow it over everything
    env = os.environ.get("GTK_THEME")
    if env:
        return _name_looks_dark(env)
    # 2. Desktops with their own setting. Checked first because gsettings
    #    below still answers there, with a default that isn't used.
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    for hint, check in (("kde", _kde_is_dark), ("xfce", _xfce_is_dark),
                        ("lxde", _lxde_is_dark)):
        if hint in desktop:
            answer = check()
            if answer is not None:
                return answer
    # 3. GNOME 42+ (and others) "prefer-dark" setting
    scheme = _run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"])
    if scheme == "prefer-dark":
        return True
    # 4. Cinnamon (Linux Mint), then GNOME / Raspberry Pi OS on Wayland: theme name
    for schema in ("org.cinnamon.desktop.interface", "org.gnome.desktop.interface"):
        name = _run(["gsettings", "get", schema, "gtk-theme"])
        if name:
            return _name_looks_dark(name)
    # 5. Desktop not named, or gsettings missing: any of the settings files
    for check in (_kde_is_dark, _lxde_is_dark, _gtk3_settings_is_dark):
        answer = check()
        if answer is not None:
            return answer
    if scheme is not None:
        return False   # gsettings answered "default" / "prefer-light"
    return None


def os_is_dark() -> bool:
    """True when the operating system is set to a dark theme. Unknown counts as light."""
    try:
        if sys.platform == "win32":
            result = _windows_is_dark()
        elif sys.platform == "darwin":
            result = _macos_is_dark()
        else:
            result = _linux_is_dark()
    except Exception as e:   # never let detection stop CommStat
        print(f"[theme] Could not detect the system theme ({e}); using light.")
        result = None
    return bool(result)

# =============================================================================
# Mode and active colors
# =============================================================================

_state: Dict[str, Optional[str]] = {"setting": None, "mode": None}
_custom: dict = {}   # {"base": "light" or "dark", "colors": {name: color}} once read


def _read_setting() -> str:
    env = os.environ.get(ENV_OVERRIDE, "").strip().lower()
    if env in MODES:
        return env
    try:
        config = read_config(_HERE / CONFIG_FILE)
        value = config.get("DIRECTEDCONFIG", SETTING_KEY, fallback=DEFAULT_MODE).strip().lower()
    except Exception:
        return DEFAULT_MODE
    if value not in MODES:
        print(f"[theme] Unknown theme '{value}' in config.ini; using {DEFAULT_MODE}.")
        return DEFAULT_MODE
    return value


def setting() -> str:
    """What the user chose: light, dark, auto or custom."""
    if _state["setting"] is None:
        _state["setting"] = _read_setting()
    return _state["setting"]


def mode() -> str:
    """What is showing: light or dark. Decided once per run."""
    if _state["mode"] is None:
        chosen = setting()
        if chosen == "auto":
            chosen = "dark" if os_is_dark() else "light"
        elif chosen == "custom":
            chosen = saved_custom()[0]   # custom colors sit on top of light or dark
        _state["mode"] = chosen
    return _state["mode"]


def is_dark() -> bool:
    return mode() == "dark"


def is_custom() -> bool:
    return setting() == "custom"


_active: Dict[str, str] = {}


def colors() -> Dict[str, str]:
    """Every color name -> value for this run (themed set plus the fixed colors).
    Returns a copy, so callers may change it freely."""
    if not _active:
        _active.update(LIGHT_COLORS)
        _active.update(_SETS.get(mode(), {}))   # missing dark names fall back to light
        if is_custom():
            _active.update(saved_custom()[1])
        _active.update(FIXED_COLORS)
    return dict(_active)


# Colors that appear typed into help/notice HTML. recolor_html() swaps exactly
# these (their light values) for the active ones; every other color in the
# HTML - e.g. the green/yellow/red StatRep examples - is left alone.
HTML_COLOR_NAMES = ("help_foreground", "help_heading",
                    "note_foreground", "note_foreground_deep", "note_foreground_bright",
                    "help_callout_yellow", "help_callout_green", "help_callout_pink",
                    "help_callout_blue", "help_table_header", "help_table_row",
                    "help_table_row_alt", "help_caption")


def recolor_html(html: str) -> str:
    """Return help/notice HTML in the active theme's colors. In light mode the
    text is returned unchanged."""
    mapping = {LIGHT_COLORS[name].lower(): color(name) for name in HTML_COLOR_NAMES}
    if all(old == new.lower() for old, new in mapping.items()):
        return html   # light, or custom colors that leave the help pages alone
    pattern = re.compile("|".join(re.escape(hex_) for hex_ in mapping), re.IGNORECASE)
    # one pass, so a replaced color is never replaced again
    return pattern.sub(lambda m: mapping[m.group(0).lower()], html)


def color(name: str, fallback: str = "#FFFFFF") -> str:
    """One color by name. Unknown names give the fallback (and a note on the console)."""
    if not _active:
        colors()
    value = _active.get(name)
    if value is None:
        print(f"[theme] Unknown color name '{name}'")
        return fallback
    return value

# =============================================================================
# Custom colors (Settings > Theme > Custom colors...)
# =============================================================================

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
_RGBA = re.compile(r"^rgba\((\d{1,3}),(\d{1,3}),(\d{1,3}),(0|1|0?\.\d+|1\.0+)\)$")


def is_valid_color(value: str) -> bool:
    """#RRGGBB or rgba(r,g,b,a) - the two forms the themed colors use."""
    value = str(value).strip()
    if _HEX.match(value):
        return True
    m = _RGBA.match(value.replace(" ", ""))
    return bool(m) and all(int(n) <= 255 for n in m.groups()[:3])


def _read_custom() -> Tuple[str, Dict[str, str]]:
    try:
        config = read_config(_HERE / CONFIG_FILE)
        if not config.has_section(CUSTOM_SECTION):
            return "light", {}
        section = config[CUSTOM_SECTION]
        base = section.get("base", "light").strip().lower()
        if base not in _SETS:
            base = "light"
        picked = {}
        for name, value in section.items():
            value = value.strip()
            if name in LIGHT_COLORS and is_valid_color(value):
                picked[name] = value
            elif name != "base":
                print(f"[theme] Ignoring custom color '{name} = {value}' in config.ini.")
        return base, picked
    except Exception as e:
        print(f"[theme] Could not read the custom colors ({e}); using light.")
        return "light", {}


def saved_custom() -> Tuple[str, Dict[str, str]]:
    """The saved custom colors: (base set "light" or "dark", {name: color} that
    differ from that base). Read once per run; returns a copy."""
    if not _custom:
        base, picked = _read_custom()
        _custom["base"] = base
        _custom["colors"] = picked
    return _custom["base"], dict(_custom["colors"])


def save_custom(base: str, chosen: Dict[str, str]) -> bool:
    """Save custom colors to [THEMECOLORS] in config.ini. Only colors that
    differ from the base set are written, so colors added to CommStat later
    still get a sensible value. Takes effect at the next start."""
    base = base if base in _SETS else "light"
    start = dict(LIGHT_COLORS)
    start.update(_SETS[base])
    config = read_config(_HERE / CONFIG_FILE)
    if config.has_section(CUSTOM_SECTION):
        config.remove_section(CUSTOM_SECTION)
    config.add_section(CUSTOM_SECTION)
    config.set(CUSTOM_SECTION, "base", base)
    for name in LIGHT_COLORS:
        value = chosen.get(name)
        if value and is_valid_color(value) and value.lower() != start[name].lower():
            config.set(CUSTOM_SECTION, name, value)
    if not write_config(config, _HERE / CONFIG_FILE):
        return False
    _custom["base"] = base          # so the window shows them if opened again
    _custom["colors"] = {name: config.get(CUSTOM_SECTION, name)
                         for name in config.options(CUSTOM_SECTION) if name != "base"}
    return True


def base_colors(base: str) -> Dict[str, str]:
    """Every themed color of the light or dark set (no fixed colors)."""
    result = dict(LIGHT_COLORS)
    result.update(_SETS.get(base, {}))
    return result


def to_rgb(value: str) -> Optional[Tuple[int, int, int]]:
    """(r, g, b) of a #RRGGBB or rgba() color; the alpha is ignored."""
    value = str(value).strip()
    if _HEX.match(value):
        return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
    m = _RGBA.match(value.replace(" ", ""))
    if m:
        return tuple(int(n) for n in m.groups()[:3])
    return None


def contrast_ratio(a: str, b: str) -> float:
    """WCAG contrast ratio of two colors: 1 (same) to 21 (black on white)."""
    def lum(rgb):
        def chan(c):
            c = c / 255
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b_ = (chan(c) for c in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b_
    ra, rb = to_rgb(a), to_rgb(b)
    if ra is None or rb is None:
        return 21.0
    hi, lo = sorted((lum(ra), lum(rb)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# Text color / background color pairs the readability warning checks.
READABILITY_PAIRS = (
    ("program_foreground", "program_background"),
    ("menu_foreground", "menu_background"),
    ("title_bar_foreground", "title_bar_background"),
    ("data_foreground", "data_background"),
    ("module_foreground", "module_background"),
    ("input_foreground", "input_background"),
    ("selection_foreground", "selection_background"),
    ("tooltip_foreground", "tooltip_background"),
    ("toggle_inactive_foreground", "toggle_inactive_background"),
    ("info_box_foreground", "info_box_background"),
    ("help_foreground", "help_background"),
    ("link", "help_background"),
    ("note_foreground", "help_background"),
)
READABLE_RATIO = 2.5   # below this, text is hard to read (the Light column headings are 2.8)


def hard_to_read(chosen: Dict[str, str]) -> list:
    """(text name, background name, ratio) for each pair that is too close."""
    return [(fg, bg, contrast_ratio(chosen[fg], chosen[bg]))
            for fg, bg in READABILITY_PAIRS
            if fg in chosen and bg in chosen
            and contrast_ratio(chosen[fg], chosen[bg]) < READABLE_RATIO]


# The Custom colors window lists these, in this order. Every themed color is
# here exactly once; the fixed colors (status, alerts, action buttons ...) never are.
PICKER_GROUPS = (
    ("Main window", (
        ("program_background", "Title strips and main window background"),
        ("program_foreground", "Title strip text"),
        ("menu_background", "Menu bar"),
        ("menu_foreground", "Menu bar text"),
        ("menu_indicator_checked", "Ticked items in menus"),
        ("menu_indicator_border", "Check box edges in menus"),
        ("toggle_inactive_background", "Map buttons when off (US, EU ...)"),
        ("toggle_inactive_foreground", "Map button text when off"),
        ("filter_input_border", "Filter bar box edges"),
    )),
    ("Tables", (
        ("title_bar_background", "Column headings"),
        ("title_bar_foreground", "Column heading text"),
        ("data_background", "Table background"),
        ("data_foreground", "Table text"),
        ("grid_line", "Main window grid lines"),
        ("dialog_grid_line", "Window grid lines"),
        ("selection_background", "Selected row"),
        ("selection_foreground", "Selected row text"),
    )),
    ("Windows", (
        ("module_background", "Window background"),
        ("module_foreground", "Window text"),
        ("module_foreground_strong", "Strong window text"),
        ("secondary_foreground", "Muted text (counters, hints)"),
        ("tool_foreground", "Brevity and Grid Finder text"),
        ("panel_border", "Box edges on a window"),
        ("info_box_background", "Grey info boxes"),
        ("info_box_foreground", "Info box text"),
        ("info_box_muted", "Info box muted text"),
        ("list_group_heading", "Group headings in drop-down lists"),
    )),
    ("Input boxes and buttons", (
        ("input_background", "Input box"),
        ("input_foreground", "Input box text"),
        ("input_border", "Input box edge"),
        ("input_focus_border", "Input box edge while typing"),
        ("placeholder_foreground", "Hint text in empty boxes"),
        ("input_disabled_background", "Input box when unavailable"),
        ("input_disabled_foreground", "Input text when unavailable"),
        ("button_disabled_background", "Button when unavailable"),
        ("button_disabled_foreground", "Button text when unavailable"),
    )),
    ("Tooltips and right-click menus", (
        ("tooltip_background", "Tooltip and right-click menu"),
        ("tooltip_foreground", "Tooltip text"),
        ("tooltip_selection", "Highlighted right-click item"),
    )),
    ("Help pages", (
        ("help_background", "Help page background"),
        ("help_foreground", "Help page text"),
        ("help_heading", "Help headings"),
        ("help_border", "Help page edge"),
        ("help_caption", "Small captions"),
        ("help_callout_yellow", "Tip box (yellow)"),
        ("help_callout_green", "Tip box (green)"),
        ("help_callout_pink", "Tip box (pink)"),
        ("help_callout_blue", "Tip box (blue)"),
        ("help_table_header", "Example table heading"),
        ("help_table_row", "Example table row"),
        ("help_table_row_alt", "Example table other row"),
    )),
    ("Links and notes", (
        ("link", "Links"),
        ("detail_link", "Links in message details"),
        ("note_foreground", "Note: labels"),
        ("note_foreground_deep", "Note: labels (deep red)"),
        ("note_foreground_bright", "Note: labels (bright red)"),
    )),
)

# =============================================================================
# Qt style and palette
# =============================================================================

def apply_to_app(app) -> None:
    """Call once, right after the QApplication is created.

    Both modes use Qt's Fusion style. Fusion is built into Qt on every OS, and
    it fully obeys CommStat's stylesheets. Some desktop styles don't: on Linux
    the Kvantum style (set through qt5ct) drew the menu bar half dark with the
    menu names cut off, and the status bar dark gray, even in the original
    CommStat. With Fusion, CommStat looks the same on Windows, macOS and Linux.

    Light: Fusion's own light palette, so a desktop color scheme (such as a
    dark qt5ct scheme) can't darken message boxes and other unstyled parts.
    Dark and Custom: a palette built from the theme's colors, so the parts no
    stylesheet reaches - message boxes, file pickers, scroll bars, plain
    menus - match the rest of CommStat."""
    app.setStyle("Fusion")
    if mode() != "dark" and not is_custom():
        app.setPalette(app.style().standardPalette())
        return
    from PyQt5 import QtGui

    def qc(name: str) -> "QtGui.QColor":
        return QtGui.QColor(color(name))

    pal = QtGui.QPalette()
    roles = {
        QtGui.QPalette.Window:          qc("module_background"),
        QtGui.QPalette.WindowText:      qc("module_foreground"),
        QtGui.QPalette.Base:            qc("input_background"),
        QtGui.QPalette.AlternateBase:   qc("data_background"),
        QtGui.QPalette.Text:            qc("input_foreground"),
        QtGui.QPalette.Button:          qc("input_background"),
        QtGui.QPalette.ButtonText:      qc("module_foreground"),
        QtGui.QPalette.BrightText:      QtGui.QColor("#FFFFFF"),
        QtGui.QPalette.Highlight:       qc("selection_background"),
        QtGui.QPalette.HighlightedText: qc("selection_foreground"),
        QtGui.QPalette.ToolTipBase:     qc("tooltip_background"),
        QtGui.QPalette.ToolTipText:     qc("tooltip_foreground"),
        QtGui.QPalette.Link:            qc("link"),
        QtGui.QPalette.LinkVisited:     qc("link"),
        QtGui.QPalette.PlaceholderText: qc("placeholder_foreground"),
    }
    if is_custom():
        # 3-D edge shades worked out from the custom panel color
        window = qc("module_background")
        roles.update({
            QtGui.QPalette.Light:    window.lighter(150),
            QtGui.QPalette.Midlight: window.lighter(125),
            QtGui.QPalette.Mid:      window.darker(130),
            QtGui.QPalette.Dark:     window.darker(200),
            QtGui.QPalette.Shadow:   QtGui.QColor("#000000"),
        })
    else:
        roles.update({
            QtGui.QPalette.Light:    QtGui.QColor("#4A4A4A"),
            QtGui.QPalette.Midlight: QtGui.QColor("#3A3A3A"),
            QtGui.QPalette.Mid:      QtGui.QColor("#303030"),
            QtGui.QPalette.Dark:     QtGui.QColor("#1A1A1A"),
            QtGui.QPalette.Shadow:   QtGui.QColor("#000000"),
        })
    for role, value in roles.items():
        pal.setColor(role, value)
    disabled = qc("input_disabled_foreground")
    for role in (QtGui.QPalette.WindowText, QtGui.QPalette.Text,
                 QtGui.QPalette.ButtonText, QtGui.QPalette.HighlightedText):
        pal.setColor(QtGui.QPalette.Disabled, role, disabled)
    app.setPalette(pal)
    if sys.platform == "win32" and wants_dark_title_bar():
        _dark_title_bars_on_windows(app)


def wants_dark_title_bar() -> bool:
    """True when CommStat's windows are dark (Dark, or Custom with a dark window
    background), so the operating system's title bars should be dark too."""
    return contrast_ratio(color("module_background"), "#000000") < 4.5   # closer to black than white


# Windows 10 (build 18985+) and 11 draw a dark title bar when asked through
# DwmSetWindowAttribute; earlier Windows 10 builds used attribute 19 instead of 20.
_DWMWA_USE_IMMERSIVE_DARK_MODE = (20, 19)


def _set_windows_title_bar_dark(hwnd: int) -> bool:
    """Ask Windows to draw one window's title bar dark. Never raises."""
    try:
        import ctypes
        from ctypes import wintypes
        on = ctypes.c_int(1)
        for attribute in _DWMWA_USE_IMMERSIVE_DARK_MODE:
            result = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), ctypes.c_uint(attribute),
                ctypes.byref(on), ctypes.sizeof(on))
            if result == 0:          # S_OK
                return True
    except Exception as e:           # older Windows, no dwmapi ...
        print(f"[theme] Could not make the title bar dark ({e}).")
    return False


def _dark_title_bars_on_windows(app) -> None:
    """Make the title bar of every CommStat window dark as it opens (Windows only;
    on other systems the desktop draws title bars)."""
    from PyQt5.QtCore import QEvent, QObject, Qt
    from PyQt5.QtWidgets import QWidget

    class _TitleBars(QObject):
        def eventFilter(self, obj, event):
            if (event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow()
                    and obj.windowType() in (Qt.Window, Qt.Dialog)
                    and not obj.property("commstat_dark_title")):
                obj.setProperty("commstat_dark_title", True)
                _set_windows_title_bar_dark(int(obj.winId()))
            return False

    app._commstat_title_bars = _TitleBars(app)   # kept on the app so it is not freed
    app.installEventFilter(app._commstat_title_bars)
