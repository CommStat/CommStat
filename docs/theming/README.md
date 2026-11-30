# Theming work (branch `theme-work`)

Working files for adding light/dark theming to CommStat. The plan itself is kept outside this repo (in the author's notes).

| File | What it is |
|---|---|
| `color-inventory.md` / `.csv` | Every color in the code, sorted into Fixed (carries meaning) and Themed (decoration) |
| `scan.py`, `classify.py` | Rebuild the inventory |
| `baseline-light/` | Pictures of the main window, menus and dialogs before any theming (2026-11-29, Linux Mint, version 5.9.2). The QRZ password is blacked out |
| `snap_dialogs.py` | Opens CommStat and takes those pictures again |
| `compare_shots.py` | Compares new pictures against `baseline-light/` |
| `test_theme.py` | Checks for `theme.py` (no display needed) |
| `CHANGELOG-theming.md` | What the theming changed, and how new code should use it |

## Checking that Light still looks exactly the same

With CommStat closed, from the CommStat folder:

```bash
python3 -m unittest docs/theming/test_theme.py
QT_QPA_PLATFORMTHEME= python3 docs/theming/snap_dialogs.py /tmp/commstat-shots
python3 -I docs/theming/compare_shots.py /tmp/commstat-shots
```

`snap_dialogs.py` uses the real `config.ini` and `traffic.db3`. If JS8Call isn't running, CommStat turns the JS8 connectors off after 12 failed reconnects; the script turns them back to how they were when it finishes. To try a mode without changing `config.ini`, set `COMMSTAT_THEME=light`, `dark` or `auto` in front of the command.

## Warning: CommStat's self-update overwrites this folder

When the CommStat server announces an update, CommStat downloads `updates/update.zip`. The next start through `commstat.py` (the normal launcher) unpacks it over the program files here, replacing any changed code with the official version. This happened once on 2026-11-29; the work was recovered from git. Commit before starting CommStat from this folder, or start `little_gucci.py` directly (as `snap_dialogs.py` does), which skips the update step.

## Phases

- **Phase 0** (done): inventory and baseline pictures.
- **Phase 1** (done): `theme.py` holds the colors and the light/dark/auto setting (`theme = light` under `[DIRECTEDCONFIG]` in `config.ini`, default light). The main window's `get_color()` reads from it. Nothing looks different.
- **Phase 2** (done): every themed color in the code goes through `theme.color("<job name>")`. Help pages are recolored centrally by `theme.recolor_html()` in `ui_helpers.make_help_dialog`. Fixed colors stay written where they are. `constants.py` still holds the light values that `theme.py` reads. `convert.py` did the mechanical part. The inventory CSV's line numbers are from before Phase 2.
- **Phase 3** (done): the dark colors, the Fusion style and dark Qt palette (dark only), and the Theme section in the Settings menu (Auto / Light / Dark, saved as `theme` in `config.ini`, restart to apply). `baseline-light/01-menu-00-Settings.png` was retaken to include the new section.
- **Fusion everywhere** (done): Light now also uses Qt's Fusion style with its standard light palette. Desktop styles such as Kvantum (via qt5ct on Linux) ignored parts of the stylesheets: half-dark menu bar, cut-off menu names, dark status bar, even in 5.9.2. Light screenshots match the baseline both with and without qt5ct.
- **Phase 3b** (done): Custom theme. Settings > Theme gets **Custom** and **Custom colors...**, a window (`theme_colors.py`) listing every themed color with a swatch; Qt's own color chooser (same on every OS); Start from Light / Start from Dark / Undo Changes; Save, or Save and Restart (CommStat closes as with Exit and starts again); a warning, not a block, when text is too close to its background. Saved in `[THEMECOLORS]` of `config.ini` (`base = light|dark`, then only the changed colors); restart to apply. Fixed colors are never listed and can't be overridden. `baseline-light/01-menu-00-Settings.png` retaken for the two new menu items; the dialog pictures after it are numbered one higher in new runs.
- **Phase 4** (done, Windows and macOS untested): per-system fixes.
  - **Menus:** `_menubar_qss` and `_fix_plain_menu_indent` used to pick the Windows layout for menu check boxes by OS. That layout belongs to Qt's native Windows style; with Fusion everywhere it would have misplaced them, so the choice is now made by style (`_native_windows_style()`).
  - **Windows:** in Dark (or Custom with a dark window background) every CommStat window asks Windows for a dark title bar (`DwmSetWindowAttribute`, attribute 20, or 19 on older Windows 10). Nothing happens on Windows versions that don't support it.
  - **Linux / Raspberry Pi (Auto):** `GTK_THEME` is checked first; KDE, XFCE (`xfconf-query`) and LXDE / Raspberry Pi OS on X11 (`~/.config/lxsession/LXDE-pi/desktop.conf`, PiXnoir = dark) are read before gsettings, whose default answer there isn't the theme in use; `~/.config/gtk-3.0/settings.ini` is the last fallback.
  - **macOS:** nothing to change found. Title bars follow the Mac's own Light/Dark appearance, not CommStat's, so Dark CommStat on a light Mac keeps light title bars (fixing that needs PyObjC; left for later). Needs a tester.
