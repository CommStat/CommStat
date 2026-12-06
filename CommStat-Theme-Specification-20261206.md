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

- **Status:** Manny has already created this table, empty, in `traffic.db3` and `traffic.db3.template`. The built-in theme rows are in `themes_builtin.sql` (safe to run more than once) and still need to be run on both files and pushed by `db_update`.
- The code never creates or alters tables. Manny supplies the SQL. New installs get the table and built-in rows from `traffic.db3.template`. Existing users get them through the existing server `db_update` push (`_handle_db_update` in `little_gucci.py`).
- Until that push arrives, an existing user's database will not have the table. The app must then run in Classic and hide the theme features, without errors.
- Built-in theme names have two words (for example Dark Matter, Night Vision). Classic is named CommStat Classic.
- Built-in themes have fixed uuids, so a later `db_update` can revise them. They are read-only. To change one, the user duplicates it first.
- The selected theme's uuid is saved in `config.ini` as a `DIRECTEDCONFIG` key, the same way `map_theme` is saved today. This needs no schema change.
- `DEFAULT_COLORS` in `constants.py` stays as the fallback. A theme that is missing, damaged, or lacks a role falls back to the Classic values. Deleting the active theme switches to Classic.

## 3. Color roles

- A theme has 29 roles, listed in `theme.py` (`ROLES`): the 16 original non-status `DEFAULT_COLORS` keys plus 13 added for colors that used to be hardcoded (inputs, disabled inputs, selection, grid lines, links, secondary text, note labels, tooltips).
- Status colors (`condition_*`) carry operational meaning. Themes do not change them. A separate color-blind-friendly status option may be added later.
- Action button colors (Save, Delete, Close, Help and so on) are also the same in every theme.
- Status must never be shown by color alone. Keep text or shape cues in every theme.

## 4. Applying themes (main work)

- **A theme takes effect when CommStat starts.** `constants.py` ends by calling `theme.apply_saved()`, which lays the selected theme over `DEFAULT_COLORS` before any other module copies its colors. Every module then follows the theme without per-module changes.
- Choosing a theme saves the choice and offers to close CommStat. The Themes dialog previews a theme without restarting.
- Switching themes without a restart is a possible later project. It would mean removing every module-level color copy.

## 5. Theme editor

This is **Settings > Themes** (`themes.py`). The entry is hidden when the database has no `themes` table. It has:

- A theme list with a preview panel.
- New (copy the selected theme), Rename, Delete. Built-in themes cannot be changed.
- A color box for each role on user themes.
- Use This Theme and Restore Classic.
- A contrast check on each text/background pair that warns when text would be hard to read (target 4.5:1). The user can go back or save anyway.

## 6. Import / export

- The theme file is JSON: uuid, name, author, format_version, colors. The extension is `.commstat-theme`.
- Color values must be `#RRGGBB`. Names have a length limit. Stylesheet text and URLs are never accepted. The contrast check runs on import.
- Unknown roles are ignored, not rejected, so a theme made in a newer version still loads in an older one.
- If the uuid matches an existing user theme, ask before replacing it. A file that carries a built-in theme's uuid is imported as a new copy, so an import can never replace a built-in theme.

## 7. Server gallery (last phase)

- New endpoints to upload, list, and download themes, using the same JSON format and validation as file import.
- A downloaded theme is saved by the app with a parameterized insert. User-submitted themes are never delivered as server SQL (unlike Watchlist Presets), because their names and authors are untrusted text.
- Each theme's author is identified by callsign.
- Size and rate limits apply, plus a way to remove bad uploads.
- The browse-and-install dialog can follow the existing Watchlist Presets dialog (`one_click_watchlists.py`).

Proposed contract (not built yet; the server side comes first):

| Call | Request | Reply |
| --- | --- | --- |
| List | `GET themes?request=list&cs=<callsign>&build=<n>` | JSON array of `{uuid, name, author, updated_at}` |
| Download | `GET themes?request=get&uuid=<uuid>&cs=<callsign>` | One theme file (the JSON in section 6) |
| Upload | `POST themes` with `cs=<callsign>` and the theme file as the body | The integer id on success, `ERR::<reason>` on failure |

The server runs the same checks as the client on upload: known roles only, `#RRGGBB` values, name of 30 characters or fewer, file of 64 KB or less.

## 8. Out of scope

The theme work must not change radio and messaging behavior, existing data, or anything outside theming.

## 9. Phases

1. Done: role list and hardcoded-color cleanup. Classic looks the same as before.
2. Done: theme loading at startup (`theme.py`).
3. Done: Themes dialog with user themes, the editor, import and export (`themes.py`).
4. To do (Manny): run `themes_builtin.sql` on `traffic.db3` and the template, and push it by `db_update`.
5. To do: server gallery (server endpoints first, then the client dialog).

## 10. Testing

- A database without the `themes` table runs in Classic.
- Missing or damaged theme data falls back to Classic.
- The selected theme persists across restarts.
- Apply, Cancel, and Restore Classic work as described.
- An import/export round-trip works, and bad theme files are rejected.
- A restart shows the chosen theme on the main window and every dialog.
- Each built-in theme gets a visual check on every main screen.
- No changes to messaging or other existing data.
