# CommStat appearance and theme specification

**Product owner:** Manny  
**Target:** Existing PyQt5 desktop application  
**Date:** December 2, 2026  
**Purpose:** Add predefined and customizable themes while preserving existing behavior, readability, accessibility, and installation compatibility.

## 1. Desired outcome

Users can:

- Keep the existing CommStat appearance.
- Choose a predefined theme.
- Customize selected appearance colors through color pickers.
- Preview changes before saving.
- Cancel changes or restore defaults.
- Use the application comfortably with common color-vision deficiencies.

Themes must work offline and behave consistently in Python and packaged installations.

## 2. Architectural approach

Separate **theme definitions**, **presentation**, and **persistence**.

| Layer | Responsibility |
| --- | --- |
| Theme definitions | Named colors and their intended meanings |
| Theme manager | Resolve presets and overrides, validate values, notify screens of changes |
| Qt presentation | Apply resolved colors through Qt Style Sheets and existing widget APIs |
| HTML presentation | Apply corresponding colors to supported embedded HTML |
| Local persistence | Remember the selected theme and custom overrides |

Use **Qt Style Sheets, or QSS**, for Qt widgets. Browser CSS is not a replacement for QSS.

Do not assume browser CSS features such as custom properties work in QSS. Generate QSS from validated theme values.

For HTML views, use styling appropriate to the actual renderer. Do not assume Qt rich-text widgets support everything available in Qt WebEngine.

Do not introduce a Qt upgrade or an additional theming dependency solely for this feature.

## 3. Inspect existing implementation first

Review the current repository before implementation. Relevant areas previously identified include:

- `constants.py` and `DEFAULT_COLORS`.
- `ConfigManager` and `get_color()` in `little_gucci.py`.
- `config_utils.py`.
- `ui_helpers.py`.
- Widget-specific `setStyleSheet()` calls.
- Module-level colors captured when files are imported.
- HTML/map rendering.
- Optional modules, including RFI Watch Floor where its source is available.

Identify styles that would override application-level QSS.

Preserve existing color-access interfaces where practical, and route them through the theme manager. Avoid creating a second competing color system.

## 4. Theme definitions

Use semantic names describing purpose, rather than widget coordinates or arbitrary color numbers.

Suggested appearance roles:

- Window background and text.
- Panel background and text.
- Table background, alternate rows, and text.
- Input background, text, and placeholder text.
- Selection background and text.
- Borders.
- Accent.
- Link color.
- Keyboard focus indicator.
- Disabled text and controls.

Retain or map existing names where doing so reduces regression risk.

Define operational colors separately:

- Normal, caution, critical, and unknown status.
- Connection and transmission states.
- Alert priorities.
- Other meaningful map/table indicators.

An appearance preference must not silently change the meaning of operational information.

Store the complete validated preset definitions with the application. User settings should contain only the selected preset and custom overrides.

## 5. Local persistence

Use the existing local configuration system for the first implementation.

Prefer an additive, versioned appearance section in `config.ini`, using the existing configuration read/write helpers. Do not create a separate competing writer.

Requirements:

- Missing appearance settings resolve to **Classic**.
- Invalid values resolve to safe defaults.
- Unknown keys do not crash startup.
- A newer theme definition can add roles without invalidating existing preferences.
- Saving appearance preserves unrelated configuration sections.
- Preferences remain part of the user profile during upgrades and installation migration.
- No server connection is required.

Do not add theme tables to the traffic database or change the database schema for this feature.

If database persistence becomes necessary later, propose that separately with a clear benefit and migration plan.

Do not store arbitrary user-supplied QSS, CSS, executable expressions, or resource URLs. Accept only supported theme identifiers and validated color values.

## 6. Predefined themes

Provide:

1. **Classic:** preserve the current appearance.
2. **Light:** restrained light surfaces and readable text.
3. **Dark:** readable dark surfaces with clearly differentiated controls.
4. **High Contrast:** strong separation between text, surfaces, selection, and focus.
5. **Custom:** a selected base preset plus user overrides.

Existing users remain on Classic unless they choose otherwise.

Do not automatically follow operating-system light/dark changes in the initial implementation. That can be considered later as an explicit preference.

## 7. Appearance controls

Add an Appearance entry in an appropriate existing settings/menu location after reviewing the current navigation.

Provide:

- Preset selector.
- Small representative preview.
- Color pickers for supported appearance roles.
- Apply.
- Cancel.
- Restore Defaults.

The preview should include:

- Normal and selected table rows.
- Normal, focused, and disabled inputs.
- Buttons and links.
- Status examples.

Prefer an isolated preview over immediately recoloring the entire running application.

Apply should update already-open application windows where supported. Identify any exceptions explicitly rather than leaving inconsistent or partially updated screens.

Cancel must leave saved preferences unchanged.

## 8. Support for color-blind users

Accessibility must cover **information meaning**, not just palette selection.

Support users with common red–green and blue–yellow color-vision deficiencies, including protanopia, deuteranopia, and tritanopia.

Requirements:

- Never communicate important status through color alone.
- Pair status colors with clear text, icons, shapes, patterns, or another visible distinction.
- Keep those additional cues available in every theme.
- Make selected, focused, disabled, warning, and critical states distinguishable without relying solely on hue.
- Preserve operational meaning when a palette changes.
- Explain map symbols and status cues in a legend or accessible help.
- Where practical, give important controls and indicators meaningful accessible names.

Consider an **alternative operational palette** independently of Light/Dark appearance. For example, a user may want a dark interface and color-vision-friendly status indicators.

Avoid claiming one palette is universally “color-blind safe.” Evaluate representative screens using simulations for the common deficiencies and obtain feedback from affected users where possible. Simulation supplements user testing.

Do not silently recolor external map tiles, user-selected watchlist colors, or established operational symbols. Propose any such change separately, including compatibility with existing legends and stored preferences.

## 9. Contrast and readability

Use these as design targets:

- Normal text: at least **4.5:1** contrast.
- Large text: at least **3:1**.
- Important control boundaries, focus indicators, and graphical status cues: at least **3:1** against relevant adjacent colors.

These targets alone do not establish complete accessibility compliance.

Validate relevant foreground/background pairs, including selection, inputs, and status labels.

Warn about custom combinations that fail readability targets and offer a safe correction. Do not automatically persist an unreadable combination without explicit confirmation.

Keep Restore Defaults easy to find and keyboard-accessible.

Color-vision simulations and grayscale checks should confirm that important information remains distinguishable.

## 10. HTML guide, PDF, maps, and resources

- Reuse the same semantic theme definitions for embedded content where appropriate.
- Keep guide search, links, and focus states readable.
- Default exported PDFs to a readable light print style, regardless of application theme.
- Do not alter map geography, operational colors, or external tiles through broad CSS filters.
- Verify icons, fonts, images, and other resources remain visible across themes.
- Package all required theme resources locally.

Do not make theming dependent on the planned guide or installer projects being completed first.

## 11. Compatibility and scope boundaries

This feature must not change:

- Radio transmission behavior.
- Message parsing, targeting, or acknowledgments.
- Server endpoints or response formats.
- Database schema or migration behavior.
- Update protocols.
- User identity or rig configuration.
- Existing user data.

Do not modify production server files or settings.

Theme application must not trigger network traffic or transmit messages.

Preserve Classic appearance during the initial internal refactoring. Introduce visible choices only after that refactoring is verified.

## 12. Recommended implementation sequence

**Phase A — Centralize existing appearance**

Introduce consistent theme resolution while retaining Classic behavior. Remove conflicting hardcoded appearance colors incrementally.

**Phase B — Add predefined themes**

Implement and verify Light, Dark, and High Contrast, including non-color operational cues.

**Phase C — Add custom colors**

Add preview, validated overrides, persistence, cancellation, and reset.

Theme import/export and automatic OS-theme following are optional future enhancements, outside the initial scope.

## 13. Verification and acceptance

Verify:

- Missing, partial, invalid, and future-version appearance settings.
- Saving preferences without changing unrelated settings.
- Restart persistence.
- Apply, Cancel, and Restore Defaults.
- Existing windows and newly opened dialogs.
- Populated tables, menus, tooltips, links, inputs, alerts, and focus states.
- Maps, offline views, and RFI views where supported.
- Supported Windows, macOS, and Linux environments.
- Representative display scaling and keyboard navigation.
- Contrast, grayscale, and color-vision simulations.
- No message, RF, database, or update behavior regressions.

Use meaningful automated checks for theme validation, fallback resolution, and settings preservation. Use representative visual/manual checks for rendering and operational cues.

A successful implementation must preserve the existing user’s appearance by default and provide a reliable recovery from poor custom choices.

## 14. Deliverables

Provide Manny with:

- A brief implementation plan based on the actual code.
- Small, reviewable changes.
- Theme definitions and persistence-format documentation.
- Verification results and representative screenshots.
- Known limitations or screens requiring follow-up.
- A short user-guide section explaining presets, customization, accessibility options, and reset.

Manny remains the owner of acceptance and release decisions.
