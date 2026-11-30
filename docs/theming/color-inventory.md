# CommStat-Improved — Color Inventory (Phase 0)

Made 2026-11-29 on branch `theme-work`, from `main` at "Version 5.9.2". **For David to approve before any code changes.**

Every color in the 27 Python files was found by `scan.py` and sorted by `classify.py`. The full line-by-line list is in [color-inventory.csv](color-inventory.csv), sorted by group. Rerun both scripts after the code changes to keep the list current:

```bash
python3 -I docs/theming/scan.py . && python3 -I docs/theming/classify.py
```

(Run from a scratch folder; they write `raw_inventory.csv` / `color_inventory.csv` into the current folder.)

## Totals

| | Uses | Meaning |
|---|---|---|
| **Fixed** | 302 | Carry meaning. Same in Light, Dark and Custom |
| **Themed** | 208 | Decoration. Light = today's value, Dark = the standard dark set |
| **Not a real color** | 129 | Comments, `transparent`, and backup values in code that are never shown |

## Fixed — never themed

| Group | Uses | What it is | Notes |
|---|---|---|---|
| F1 StatRep condition | 32 | Green / yellow / red / gray / purple (event) / magenta (attack) in tables, the StatRep dialog, QRZ status grid, map pins | **There are 4 different versions of these colors** — see "Things to know" below |
| F2 Message source / SNR | 3 (+ condition colors) | Gray = saved only, purple = Internet, magenta = Internet only, green/yellow/red = RF signal strength | |
| F3 RFI rows | 3 | Pink / gray RFI highlight and its text | |
| F4 Alert levels | 22 | Yellow, orange, red, black alerts; the alert display's dark panel | |
| F5 Connection / rig status | 24 | ONLINE/OFFLINE button, rig Connected/Disconnected/Disabled, QRZ active/inactive, on/off switch track | |
| F6 Filter-button states | 12 | Green = active, orange = has pins / unplayed video | The gray "inactive" state is themed (T2) |
| F7 Attention yellow | 8 | Bright yellow "Forward Mode – RF + Internet" label, the reply-target box | |
| F8 Action buttons | 76 | Add/Save green, Edit blue, Delete red, Close/Cancel dark gray, Help pink, purple, teal, the map's alert buttons | Same in every mode; their white text works on dark too |
| F9 Map overlays and map pages | 73 | Earthquake, wildfire, watchlist object colors, map popups, map control buttons | The map has its own theme setting (`map_theme`) and is left alone |
| F10 Already-dark panels | 29 | News feed, clock, live feed, filter bar border, video/slideshow pages | Already dark, so they look right in both |
| F11 Printable report | 19 | The QRZ / station HTML report (white page, black text) | Stays light like paper — **please confirm** |
| F12 Search highlight | 1 | Gold highlight on search matches | |

## Themed — Light = today, Dark = standard dark set

Each group becomes one or a few **job names** in `theme.py`. Phase 3b's color picker would list these same job names.

| Group | Uses | Today (Light) | Dark |
|---|---|---|---|
| T1 Program, menu, title bar | 6 | Maroon `#A52A2A`, blue `#3050CC`, orange `#F07800`, white text | `#1E1E1E` / `#2B2B2B`, text `#E0E0E0` |
| T2 Dialog panels | 35 | Gray `#E4E4E4` / `#DDDDDD`, info boxes `#f0f0f0`, dark text | `#2B2B2B`, text `#E0E0E0` |
| T3 Data tables | 16 | Cream `#F5EDD7`, grid lines `#D2D0CF` / `#cccccc`, orange headers | `#252526` (alt rows `#2D2D30`), grid `#555555` |
| T4 Input boxes | 43 | White, text `#333333`, border `#cccccc`, disabled `#e9ecef`, blue focus `#007bff` | `#3C3C3C`, text `#E0E0E0`, border `#555555`, disabled `#6E6E6E` |
| T5 Selection highlight | 8 | Light blue `#cce5ff` | `#264F78` |
| T6 Tooltips and right-click menus | 6 | Pale yellow `#FFFFE1`, black text | `#2B2B2B`, text `#E0E0E0` |
| T7 Help text and callouts | 64 | White page, text `#333333`, headings `#555555`, tinted tip boxes (`#FFF6DA`, `#F0F7F1`, `#FDEEF5`, `#EAF2FA`), striped example tables, navy Brevity group headers | Dark page, light text, darker tinted tip boxes. Colored headings (green MAP, purple CUSTOM, pink watchlist) keep their color to match their buttons |
| T8 Links | 3 | Blue `#0000CC` / `#0078d7` | `#4FC1FF` |
| T9 Note / warning text | 16 | Red "Note:", "Tip:", "Limitations:" (`#AA0000`, `#CC0000`, `#FF0000`) and the red ✕ delete mark | Still red, lighter so it reads on dark (about `#FF6B6B`) |
| T10 Secondary text and borders | 11 | Counters `#444444`, grays `#555555` / `#888888` / `#999999` | `#A0A0A0`, borders `#555555` |

## Things to know (decisions needed are marked ❓)

1. **There are four different sets of StatRep status colors today.** All stay as they are (fixed); this is just so you know:
   - Tables (from `constants.py`): green `#20AA20`, yellow `#FFDC78`, red `#CC2020`, gray `#6C757D`.
   - StatRep dialog buttons (`statrep.py`): green `#28a745`, yellow `#ffc107`, red `#dc3545`, gray `#6c757d`.
   - QRZ status grid (`qrz_lookup.py`): pure `rgb(0,128,0)` green, `rgb(255,255,0)` yellow, `rgb(255,0,0)` red, `rgb(128,128,128)` gray.
   - **Map pins** (`little_gucci.py`): the map library's own named colors — status 1 **green**, 2 **orange** (not yellow), 3 **red**, anything else **black** (not gray). Event/attack pins do use the `constants.py` purple and magenta.
   Making them match would be a separate change to raise with Manuel, not part of theming.
2. ❓ **Printable report (F11)** — keep it white like paper in every mode? (Recommended.)
3. **Note / warning red text (T9)** is listed as themed only so it can be a lighter red in dark mode; it stays red.
4. **Colored help headings** keep their color in dark mode; they may need a slightly lighter version for contrast. That will be checked in Phase 3.
5. Every dialog file copies its colors into its own variables **when it loads** (the `_PANEL_BG = DEFAULT_COLORS.get(...)` lines — 89 of the "not a real color" uses). This is why the theme must be chosen before those files load, and why the plan uses restart to apply.
6. The table above is grouped automatically. A handful of lines could be in the wrong group; anything that looks wrong in the CSV can be moved before Phase 2.
