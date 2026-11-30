# Theming — Change Log and Developer Guide

Branch `theme-work`, built on CommStat 5.9.2 (commit `eb6bec7`).

This document has two parts:

1. **[Change log](#part-1--change-log)** — what was added, what changed in the existing CommStat code, and what did *not* change.
2. **[Developer guide](#part-2--developer-guide-how-the-theming-is-plumbed)** — how the theming works inside, and exactly what new code (a new dialog, module or add-on) must do to follow the user's theme.

---

## Part 1 — Change log

### Summary for users

- **Settings → Theme** offers **Auto (follow system)**, **Light (Default)**, **Dark** and **Custom**, plus **Custom colors…**. The choice is saved in `config.ini` and shows after CommStat restarts.
- **Light** looks exactly as CommStat 5.9.2 did. This was checked by comparing screenshots of the main window, every menu and every dialog against pictures taken before any change.
- **Dark** uses standard neutral dark colors, similar to VS Code and most dark apps.
- **Auto** picks Light or Dark from the operating system's setting on Windows, macOS, Linux and the Raspberry Pi.
- **Custom colors…** lets the user choose every decorative color, starting from Light or Dark. **Save** keeps them for the next start; **Save and Restart** closes CommStat the normal way and starts it again straight away with the new colors.
- **Colors that carry meaning never change** in any theme: StatRep status green / yellow / red / gray (and the purple / magenta markers), alert colors, action-button colors, connection status, the news / time / feed panels and map overlays.
- CommStat now always draws its widgets with Qt's **Fusion** style. That fixes a 5.9.2 problem on Linux desktops that use the Kvantum style (through qt5ct): the menu bar was half dark gray, menu names were cut off until hovered, and the status bar was dark gray.

### New files

| File | What it is |
|---|---|
| `theme.py` | The heart of the theming. It holds every color, decides the theme at start-up, detects the operating system's light/dark setting, reads and saves custom colors, recolors help HTML, sets up the Qt style and palette, and on Windows asks for dark title bars. |
| `theme_colors.py` | The **Custom colors…** window (`CustomColorsDialog`). |
| `docs/theming/README.md` | Working notes for the theming branch: phases, how to re-check Light, and the self-update warning. |
| `docs/theming/CHANGELOG-theming.md` | This document. |
| `docs/theming/test_theme.py` | 47 automatic checks. They need no display, no `config.ini` and no network. |
| `docs/theming/color-inventory.md` / `.csv`, `scan.py`, `classify.py` | The inventory of every color that was in the code (639 uses: 302 fixed, 208 themed, 129 not a color), and the scripts that build it. The CSV line numbers are from before the conversion. |
| `docs/theming/baseline-light/` | 33 reference screenshots of 5.9.2 in Light (the QRZ password is blacked out). |
| `docs/theming/snap_dialogs.py`, `compare_shots.py` | Take a new set of screenshots and compare them with the reference pictures. |
| `docs/theming/convert.py` | The helper that did the mechanical part of converting files. |

### Changes to existing CommStat code

The rule throughout was: **the light value of every color stays exactly what it was.** A typed color such as `"#FFFFFF"` or `DEFAULT_COLORS.get("module_background", "#DDDDDD")` was replaced by a call that asks `theme.py` for the color by the *job* it does, such as `_c("input_background")` or `_c("module_background")`. In Light, that call returns the very same value.

#### `little_gucci.py` (main window)

- Imports `theme` and `from theme import color as _c`.
- `ConfigManager.colors` now comes from `theme.colors()`, so `ConfigManager.get_color()` returns the active theme's colors. Every existing `self.config.get_color("...")` call kept working without change.
- `ConfigManager` gained `get_ui_theme()` / `set_ui_theme()`. They read and write `theme = …` under `[DIRECTEDCONFIG]` in `config.ini`.
- `main()` calls `theme.apply_to_app(app)` right after creating the `QApplication`, before any window is built.
- **Settings menu:** a new **Theme** section (Auto / Light (Default) / Dark / Custom radio items and **Custom colors…**). It is handled by `_set_ui_theme()` and `_on_custom_colors()`.
- **Restart:** `MainWindow.restart_commstat()` (used by **Save and Restart**) checks it can find its own program file, then closes the window exactly as **Exit** does and quits. Only after `app.exec_()` has returned, with every connection closed, does `main()` start a new copy (`_start_new_copy()`, `QProcess.startDetached` with the same Python, script, arguments, folder and environment). The two copies never run at the same time. A restart started through `commstat.py` skips that launcher's update step.
- Hard-coded decorative colors were converted to `_c("…")`, for example the link color (`_LINK_COLOR = _c("link")`, which `qrz_lookup.py` also imports), menu check boxes, grid lines, tooltips and the map-panel toggle buttons.
- The menu check-box layout is now chosen by the **Qt style** in use (new `_native_windows_style()`), not by the operating system. The old Windows-only layout belongs to Qt's native Windows style. Now that Windows also uses Fusion, the Windows-only layout would have put menu check boxes in the wrong place. The old layout is kept for anyone who runs a native Windows style.
- The unused `DEFAULT_COLORS` import was removed.

#### `ui_helpers.py` (shared widgets)

- Every shared widget reads its colors through `_c()`: `make_button` (disabled state), `make_input`, `make_combobox`, `make_checkbox_cell`, `make_title_strip`, `dialog_table_qss()` and the help-dialog CSS. The message boxes (`show_info`, `confirm` …) need no change: they take their colors from the Qt palette that `apply_to_app()` sets, and their buttons are fixed action colors.
- `make_help_dialog()` passes the help body through `recolor_html()`, so every help popup follows the theme without each module doing it.

#### Feature modules

Each of these now imports `from theme import color as _c` (some also import `recolor_html`) and reads its decorative colors by name. Fixed colors were left exactly where they were.

| Group | Files |
|---|---|
| Settings dialogs | `user_settings.py`, `groups.py`, `js8_connectors.py`, `qrz_settings.py`, `sound_settings.py`, `watchlists.py`, `watchlist_members.py`, `one_click_watchlists.py` |
| Transmit dialogs | `statrep.py`, `group_message.py`, `rfi.py`, `alert.py`, `group_incident.py`, `js8_direct_message.py`, `js8mail.py`, `js8sms.py`, `video.py` |
| Tools and help | `brevity.py`, `gridfinder.py`, `data_manager.py`, `video_manager.py`, `maintenance.py` (its descriptions go through `recolor_html()`), `help.py` |
| QRZ | `qrz_lookup.py` |

Special cases:

- `qrz_lookup.py`: the **printable StatRep report** (`_build_print_html`) stays black-on-white in every theme, because it is meant for paper. The gold Brevity highlight got an explicit black text color so it stays readable in Dark.
- `statrep.py` and `group_incident.py` hand Brevity and Grid Finder their text color as `_c("tool_foreground")`.

#### `constants.py`

No values changed. Comments now say that `DEFAULT_COLORS` and the `COLOR_INPUT_*` / `COLOR_DISABLED_*` constants are the **Light theme's values, read through `theme.py`**, and that new drawing code should ask `theme.color()` instead. The `COLOR_BTN_*` action-button colors are fixed and may still be used directly.

#### `config.ini` (new keys, all optional)

```ini
[DIRECTEDCONFIG]
theme = light            ; light | dark | auto | custom   (missing or unknown = light)

[THEMECOLORS]            ; written only by Custom colors…
base = dark              ; light | dark - the set the custom colors start from
menu_background = #2E5E3E
link = #4FC1FF           ; only colors that differ from the base are saved
```

An older CommStat that reads this `config.ini` simply ignores both keys.

### What did not change

- **No color value in Light.** The screenshot comparison shows the same pixels as 5.9.2 for all 27 reference pictures of menus and dialogs (the live-data pictures excluded), both with and without a desktop Qt style. The only intended differences are the new items in the Settings menu.
- **No fixed (meaning) color in any theme.** The tests check this.
- **No behavior apart from colors.** No database, network, JS8Call or message-handling code was touched.
- **Qt 5 / PyQt5.** Nothing needs PyQt6, and no new package is required.
- **Python versions.** No f-string reuses its own quote character inside `{...}`, which only Python 3.12+ allows. A test fails if one is ever added.

### Known limits

- **The theme applies at start-up.** Changing it needs a restart, because many modules build their stylesheets when they are imported. **Save and Restart** in Custom colors does that restart automatically; true live switching is planned for later.
- **macOS title bars** follow the Mac's own Light/Dark setting, not CommStat's. Fixing that needs PyObjC, which was left for later.
- **Not tested yet:** Windows (menus, dark title bars), macOS, and Auto on a real Raspberry Pi.
- **Self-update hazard while developing:** starting CommStat through `commstat.py` unpacks any pending `updates/update.zip` over the program files. Commit first, or start `little_gucci.py` directly.

---

## Part 2 — Developer guide: how the theming is plumbed

### The idea in one paragraph

Code never types a decorative color. It asks `theme.py` for a color by its **job name** (`"module_background"`, `"input_border"`, `"link"` …). `theme.py` decides once, at start-up, which set of values fills those names (Light, Dark or the user's Custom colors) and always adds the **fixed** meaning colors on top, which no theme may change. Because the answer is decided before any window is built, any module may look colors up at import time and put them into stylesheets.

### How a color gets from `config.ini` to the screen

```
CommStat starts (little_gucci.main)
        │
        ▼
QApplication created ──► theme.apply_to_app(app)
                              │  1. setting()  - COMMSTAT_THEME env var, else
                              │                  [DIRECTEDCONFIG] theme in config.ini, else "light"
                              │  2. mode()     - "auto" → ask the OS (os_is_dark)
                              │                  "custom" → its base, light or dark
                              │  3. Qt style = Fusion on every OS
                              │  4. Qt palette = Fusion's light palette (Light)
                              │                  or one built from theme colors (Dark / Custom)
                              │  5. Windows + dark windows → dark title bars
                              ▼
colors() builds the active table once:
        LIGHT_COLORS                  every job name with its Light value
      + DARK_COLORS                   (Dark, or Custom on a dark base)
      + [THEMECOLORS] from config.ini (Custom only, checked)
      + FIXED_COLORS                  always last, so nothing can override them
        │
        ├──► _c("name") / theme.color("name")     modules, ui_helpers
        ├──► ConfigManager.get_color("name")      main window
        └──► recolor_html(html)                   help pages and notices
```

### The pieces of `theme.py`

| Name | What it is for |
|---|---|
| `LIGHT_COLORS` | Every themed job name, with today's (5.9.2) value. **This is the master list of names.** |
| `DARK_COLORS` | One dark value for every name in `LIGHT_COLORS`. A test makes sure none is missing. |
| `FIXED_COLORS` | Colors that carry meaning: `condition_*`, `newsfeed_*`, `time_*`, `feed_*`, `button_*`. They are the same in every theme and can't be overridden. |
| `color(name, fallback)` | One color for this run. An unknown name prints a warning and returns `fallback`. Usually imported as `_c`. |
| `colors()` | A **copy** of the whole active table (themed plus fixed colors). |
| `setting()` / `mode()` / `is_dark()` / `is_custom()` | What the user chose, and what is showing (`"light"` / `"dark"`). |
| `recolor_html(html)` | Swaps the Light help-page colors (`HTML_COLOR_NAMES`) in a piece of HTML for the active ones, in one pass. It returns the very same string when nothing would change (always the case in Light). |
| `apply_to_app(app)` | Called once by `main()`. It sets the style, palette and Windows title bars. |
| `PICKER_GROUPS` | The rows of the Custom colors window: every themed name exactly once, each with a plain-English label. |
| `READABILITY_PAIRS`, `hard_to_read()`, `contrast_ratio()` | Text/background pairs checked by the Custom colors readability warning. |
| `saved_custom()` / `save_custom()` / `base_colors()` | Read and write `[THEMECOLORS]`. |
| `os_is_dark()` and the `_*_is_dark()` helpers | Operating-system detection for Auto. Any failure counts as light. |

Rule built into `theme.py`: **nothing in it may stop CommStat from starting.** A bad `config.ini`, a missing program, an unexpected operating system or a bad custom color all fall back to Light.

### Recipe: making new code follow the theme

#### 1. Import the lookup

```python
from theme import color as _c                 # most modules
from theme import color as _c, recolor_html   # if you show HTML with colors in it
```

Put this import next to the other CommStat imports (after `from constants import …`), not above the PyQt5 imports.

#### 2. Ask for colors by job, never type them

```python
# Wrong - fixed forever, ignores Dark and Custom:
label.setStyleSheet("QLabel { color: #000000; background-color: #DDDDDD; }")

# Right:
label.setStyleSheet(
    f"QLabel {{ color:{_c('module_foreground')}; background-color:{_c('module_background')}; }}"
)
```

Inside an f-string written with `"`, use `'` around the name (`f"{_c('x')}"`), and the other way round. Reusing the same quote only works on Python 3.12+, and `test_theme.py` will fail.

#### 3. Prefer the shared helpers. They are already themed.

| Need | Use (from `ui_helpers.py`) |
|---|---|
| A dialog window | `apply_standard_dialog_chrome(dialog, title)`, then a `QDialog { background-color: _c('module_background') }` stylesheet |
| Title strip | `make_title_strip(text)` |
| Action button | `make_button(label, COLOR_BTN_GREEN / RED / BLUE / GRAY / CLOSE …)`. Button colors are fixed on purpose. |
| Text box | `make_input(...)` |
| Drop-down | `make_combobox(...)` |
| Check box in a table | `make_checkbox_cell(...)` |
| Data table | `table.setStyleSheet(dialog_table_qss())` |
| Help popup | `show_help_dialog(parent, title, html)`. The HTML is recolored automatically. |
| Message boxes | `show_info`, `show_error`, `confirm`, `prompt_text` |

A new dialog built only from these helpers needs almost no colors of its own. `theme_colors.py` is a short, complete example.

#### 4. Choosing a name — which job is it?

| You are coloring… | Use |
|---|---|
| A dialog's background / normal text | `module_background` / `module_foreground` |
| Text that must stay strongly dark in Light | `module_foreground_strong` |
| Muted text: counters, hints | `secondary_foreground` |
| Main window background / title strips | `program_background` / `program_foreground` |
| Menu bar, menu section titles | `menu_background` / `menu_foreground` |
| Table background / text / column headings | `data_background` / `data_foreground` / `title_bar_background` + `title_bar_foreground` |
| Grid lines | `grid_line` (main window), `dialog_grid_line` (dialogs) |
| Selected row | `selection_background` / `selection_foreground` |
| Input boxes | `input_background`, `input_foreground`, `input_border`, `input_focus_border`, `placeholder_foreground`, `input_disabled_background` / `_foreground` |
| Disabled buttons | `button_disabled_background` / `_foreground` |
| Grey information boxes | `info_box_background`, `info_box_foreground`, `info_box_muted` |
| Thin border around a box on a panel | `panel_border` |
| Tooltips, the yellow right-click menus | `tooltip_background`, `tooltip_foreground`, `tooltip_selection` |
| Links | `link`, or `detail_link` inside message / RFI / StatRep detail text |
| "Note:" / "Tip:" labels | `note_foreground` (also `_deep`, `_bright`) |
| Help pages | `help_background`, `help_foreground`, `help_heading`, `help_border`, `help_caption`, `help_callout_*`, `help_table_*` |

The full list, with the Light and Dark values side by side, is `LIGHT_COLORS` and `DARK_COLORS` in `theme.py`.

#### 5. Fixed colors: when the color *means* something

If the color tells the user something, such as a status, how a message arrived, an alert level, or a connection state, it must look the same in every theme:

- Use a `FIXED_COLORS` name (`_c("condition_green")`, `_c("button_red")` …), a `COLOR_BTN_*` constant, or type the value. A typed value is fine **only** for colors that carry meaning.
- Text drawn on a fixed color should be fixed too (usually `#FFFFFF` or `#000000`). Otherwise it can become unreadable when the background around it changes.
- If a new meaning color is used in several places, add it to `FIXED_COLORS` in `theme.py` (and to `DEFAULT_COLORS` / `_FIXED_KEYS` if it belongs with the status colors).

#### 6. Adding a brand-new themed color

When no existing job fits:

1. Add the name to `LIGHT_COLORS` with the exact value you want in Light, and a comment saying what it colors.
2. Add the same name to `DARK_COLORS`. The test `test_every_light_name_has_a_dark_value` fails until you do.
3. Add it to one group in `PICKER_GROUPS` with a plain-English label. A test checks that every themed name appears there exactly once.
4. If text sits on it, consider adding the text/background pair to `READABILITY_PAIRS`.
5. If it appears typed inside help HTML, add it to `HTML_COLOR_NAMES` so `recolor_html()` swaps it.
6. Run the tests (below).

Users' saved custom colors keep working: a name they never changed simply takes the new base value.

#### 7. HTML with colors in it

Help pages and notices may contain typed colors. Write them in their **Light** values and pass the HTML through `recolor_html()`. `make_help_dialog()` / `show_help_dialog()` already do this. Only the `HTML_COLOR_NAMES` colors are swapped; everything else in the HTML, such as the green/yellow/red StatRep examples, is left alone on purpose.

Printable output meant for paper (like the QRZ StatRep report) should stay black on white and not be recolored.

#### 8. Timing: colors are fixed for the whole run

- It is fine to look colors up at import time (`_PANEL_BG = _c("module_background")` at the top of a module). The theme is decided before any window opens and doesn't change until restart.
- Don't call `theme.apply_to_app()` again, and don't call `app.setStyle()` / `app.setPalette()` in a module. Run as part of CommStat, a module gets the app-wide style and palette automatically. (A tool that can also run on its own, like `gridfinder.py`'s `__main__`, may set Fusion for its standalone run.)
- Avoid `setPalette()` on individual widgets for colors. Use stylesheets with `_c()` names, so Custom colors apply.

#### 9. Window chrome on Windows

New windows need nothing extra. `apply_to_app()` installs an event filter that gives every top-level window and dialog a dark title bar on Windows whenever CommStat's windows are dark.

#### 10. Checking your work

From the CommStat folder, with CommStat closed:

```bash
python3 -m unittest docs/theming/test_theme.py
```

```bash
COMMSTAT_THEME=dark python3 little_gucci.py
```

`COMMSTAT_THEME` (`light` / `dark` / `auto` / `custom`) tries a theme without touching `config.ini`. Look at your new window in Light **and** Dark. To check that Light still matches 5.9.2 pixel for pixel:

```bash
QT_QPA_PLATFORMTHEME= python3 docs/theming/snap_dialogs.py /tmp/commstat-shots
```

```bash
python3 -I docs/theming/compare_shots.py /tmp/commstat-shots
```

A new menu item moves the numbers of the dialog pictures after it by one, so compare those by name.

### Quick checklist for an add-on

- [ ] `from theme import color as _c`, no typed decorative colors
- [ ] Shared `ui_helpers` widgets used wherever possible
- [ ] Meaning colors use `FIXED_COLORS` / `COLOR_BTN_*`, with fixed text on them
- [ ] HTML with colors goes through `recolor_html()` (or `show_help_dialog`)
- [ ] No `setStyle` / `setPalette` calls in the module
- [ ] f-strings safe for Python before 3.12
- [ ] Looked at in Light and Dark; `test_theme.py` passes
