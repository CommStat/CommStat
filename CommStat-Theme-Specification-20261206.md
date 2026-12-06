# CommStat Themes Specification

**Owner:** Manny · **Date:** December 6, 2026

Replaces `CommStat-Theme-Specification-20261202.md`.

## 1. Goals

- **Classic** (today's colors) stays the default. Existing users see no change.
- About 6 built-in themes ship with the app.
- Users can create, name, edit, duplicate, and delete their own themes.
- Themes can be exported to and imported from a file, so they can be shared.
- A theme gallery on the CommStat server lets users upload, browse, and download themes.

## 2. Storage

Themes live in a `themes` table in `traffic.db3`. Each theme is one row, and its colors are stored as JSON in a single column. New color roles can then be added later without a schema change.

```sql
CREATE TABLE themes (
    id             INTEGER PRIMARY KEY,
    uuid           TEXT NOT NULL UNIQUE,
    name           TEXT NOT NULL,
    author         TEXT,                -- callsign
    source         TEXT NOT NULL,       -- builtin | user | imported | server
    is_builtin     INTEGER NOT NULL DEFAULT 0,
    format_version INTEGER NOT NULL DEFAULT 1,
    colors         TEXT NOT NULL,       -- JSON {"role": "#RRGGBB", ...}
    created_at     TEXT,
    updated_at     TEXT
);
```

- **Status:** Manny has already created this table, empty, in `traffic.db3` and `traffic.db3.template`. The built-in theme rows still need to be added.
- The code never creates or alters tables. Manny supplies the SQL. New installs get the table and built-in rows from `traffic.db3.template`. Existing users get them through the existing server `db_update` push (`_handle_db_update` in `little_gucci.py`).
- Until that push arrives, an existing user's database will not have the table. The app must then run in Classic and hide the theme features, without errors.
- Built-in themes have fixed uuids, so a later `db_update` can revise them. They are read-only. To change one, the user duplicates it first.
- The selected theme's uuid is saved in `config.ini` as a `DIRECTEDCONFIG` key, the same way `map_theme` is saved today. This needs no schema change.
- `DEFAULT_COLORS` in `constants.py` stays as the fallback. A theme that is missing, damaged, or lacks a role falls back to the Classic values. Deleting the active theme switches to Classic.

## 3. Color roles

- Start from the `DEFAULT_COLORS` keys in `constants.py` (22 today, 16 without the status colors).
- These are not enough for a full theme. The code also has several hundred hardcoded hex colors across about 30 files (buttons, inputs, borders, and the `COLOR_*` constants). The first task is an inventory of those colors, to decide which become new roles. Without that, a dark theme would leave bright buttons and inputs behind.
- Status colors (`condition_*`) carry operational meaning. Themes do not change them. A separate color-blind-friendly status option may be added later.
- Status must never be shown by color alone. Keep text or shape cues in every theme.

## 4. Applying themes (main work)

- Route all color lookups through `ConfigManager.get_color()` in `little_gucci.py`. Today it only returns `DEFAULT_COLORS`. It becomes the single place that returns the active theme's colors.
- Remove module-level color copies (for example `_PANEL_BG = DEFAULT_COLORS.get(...)` in `alert.py` and `gridfinder.py`) so a theme change reaches open windows.
- Any screen that still needs a restart to pick up a new theme must be listed.

## 5. Theme editor

This is the Appearance dialog in the existing settings menu. It needs:

- A theme list with a small preview.
- Color pickers for each role.
- Apply, Cancel, and Restore Classic buttons.
- A contrast check on each background/foreground pair that warns when text would be hard to read (target 4.5:1).

## 6. Import / export

- The theme file is JSON: uuid, name, author, format_version, colors.
- Color values must be `#RRGGBB`. Names have a length limit. Stylesheet text and URLs are never accepted. The contrast check runs on import.
- Unknown roles are ignored, not rejected, so a theme made in a newer version still loads in an older one.
- If the uuid matches an existing theme, ask before replacing it. An import can never replace a built-in theme.

## 7. Server gallery (last phase)

- New endpoints to upload, list, and download themes, using the same JSON format and validation as file import.
- A downloaded theme is saved by the app with a parameterized insert. User-submitted themes are never delivered as server SQL (unlike Watchlist Presets), because their names and authors are untrusted text.
- Each theme's author is identified by callsign.
- Size and rate limits apply, plus a way to remove bad uploads.
- The browse-and-install dialog can follow the existing Watchlist Presets dialog (`one_click_watchlists.py`).

## 8. Out of scope

The theme work must not change radio and messaging behavior, existing data, or anything outside theming.

## 9. Phases

1. Inventory the hardcoded colors and agree on the role list.
2. Centralize color lookups. Classic looks exactly the same as today.
3. Add the built-in theme rows and the theme picker.
4. Add user-created themes and the editor.
5. Add import and export.
6. Add the server gallery.

## 10. Testing

- A database without the `themes` table runs in Classic.
- Missing or damaged theme data falls back to Classic.
- The selected theme persists across restarts.
- Apply, Cancel, and Restore Classic work as described.
- An import/export round-trip works, and bad theme files are rejected.
- Open windows update when the theme changes.
- Each built-in theme gets a visual check on every main screen.
- No changes to messaging or other existing data.
