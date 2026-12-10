-- Menu check box and menu section title colors for the built-in themes
--
-- Goes with the theme-work pull request, which adds three theme colors:
--   menu_check_background    fill of a ticked check box in the menus
--   menu_section_background  background of the bold section titles in the menus
--   menu_section_foreground  text of those section titles
--
-- A theme without these colors uses its menu bar colors for them, exactly as
-- before. In the dark themes below that made ticked and unticked boxes hard to
-- tell apart, and the section titles blended into the rest of the menu.
--
-- Changes, for four built-in themes only:
--   check box fill        = the theme's selected row color (selection_background)
--   section title fill    = the theme's main program color (program_background)
--   section title text    = unchanged (still the menu bar text color)
--
-- Each statement only adds the new keys to the theme's colors JSON. No other
-- color is changed. Safe to run more than once. Uses SQLite's json_set.
-- No semicolons inside these comments, so the file can be sent as a db_update.

-- Midnight Slate
UPDATE themes SET
    colors = json_set(colors,
        '$.menu_check_background',   '#2F4F7A',
        '$.menu_section_background', '#1E1F22'),
    updated_at = datetime('now')
WHERE uuid = '00000000-0000-4000-8000-000000000002';

-- High Contrast
UPDATE themes SET
    colors = json_set(colors,
        '$.menu_check_background',   '#FFFF00',
        '$.menu_section_background', '#000000'),
    updated_at = datetime('now')
WHERE uuid = '00000000-0000-4000-8000-000000000004';

-- Night Vision
UPDATE themes SET
    colors = json_set(colors,
        '$.menu_check_background',   '#5C0000',
        '$.menu_section_background', '#0A0000'),
    updated_at = datetime('now')
WHERE uuid = '00000000-0000-4000-8000-000000000005';

-- Dark Matter
UPDATE themes SET
    colors = json_set(colors,
        '$.menu_check_background',   '#264F78',
        '$.menu_section_background', '#1E1E1E'),
    updated_at = datetime('now')
WHERE uuid = '00000000-0000-4000-8000-000000000008';
