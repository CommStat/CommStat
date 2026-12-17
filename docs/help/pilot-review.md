# Contextual Help pilot — Issue #10

This is the approved [Issue #10](https://github.com/CommStat/CommStat/issues/10) pilot, prepared in [draft PR #12](https://github.com/CommStat/CommStat/pull/12). Do not merge or release before owner acceptance. No website deployment is included.

Initial base: `6d6c2139a09ff85f221cc6d81d625d4fecc37609`.
Core implementation: `f3c8918098bac1c27667edb60fea37b4d3a2f70e`; subsequent review corrections are on the same branch. Issue #10 and the PR checks record the exact final tested head.
Branch: `codex/in-app-help-pilot`.

## What changed

- Consistent app-owned `?` controls in JS8 Connectors, Status Report and Themes Manager; direct RF Ack Help link and contextual F1. Existing F1 shortcuts and custom input handlers retain priority.
- Owner-scoped, modeless Help with Contents, alphabetical index, topic search/excerpts, Back/Forward, text sizing, dependency/related-topic navigation and safe close/reopen behavior. Help can coexist with an existing modal form.
- Nine local, generated text-only topics. Registry metadata contains routing/search information, not another prose source. Word/HTML instructions are synchronized for current OTA/OTI behavior, RF Ack default-enabled warning and Themes details; the illustrated manual remains separate.
- Text-only Current topic / All pilot topics / optional prerequisites PDF export, Letter/A4, metadata, attribution, readable pagination and safe save/cancel/error handling. Direct Qt PDF output avoids initializing a system printer backend. References remain named text rather than broken PDF destinations.
- A minimal main-menu Help entry, retaining About and its website/local PDF links. Existing notice/error helpers and unconverted feature Help are unchanged.

Operational logic, radio/message formats, settings/database schema, updater/installer and theme roles are unchanged. Help modules do not import operational modules or use station records.

## Coverage inventory

| Entry point | Topic | Dependencies / related instructions |
|---|---|---|
| JS8 Connectors heading / F1 | `setup.js8-connectors` | JS8Call TCP setup; RF Ack; connectivity troubleshooting |
| RF Ack tip link / checkbox F1 | `setup.js8-connectors.rf-ack` | JS8 Connectors; JS8Call setup; default-enabled warning |
| Status Report heading / existing Help / F1 | `transmit.status-report` | User Settings; Groups; JS8 Connectors; online/off-grid; OTA/OTI |
| Themes heading / existing Help / F1 | `settings.themes` | Choosing/restoring/editing a theme; readable status colors |
| Main menu Help / F1 | Contents | Pilot scope, search, index, local topics and About's full manual fallback |

Supporting topics: Preparing JS8Call, User Settings, Manage Groups, Online/Off-Grid and Connection troubleshooting. “All Help topics” means all nine bundled pilot topics, not complete application coverage. Other feature windows and detailed Watch Floor migration remain later Issue #10 slices.

## Review locally

From this branch, with Python/PyQt5 installed:

```
python tools/preview_help.py
python tools/preview_help.py --topic transmit.status-report
```

The standalone viewer does not start CommStat or load station data. External links in that isolated viewer explain that they are available inside CommStat; the real app uses its existing Off-Grid-aware link handler.

Try `RF Ack`, `rig`, `StatRep` and `OTA` searches; follow prerequisites and use Back; change text size; export Current topic, All topics, and Current with prerequisites. Verify the PDF text stays legible and that saving/canceling leaves other files untouched. The in-app topic bodies and exports contain no screenshots.

## Verification

Local automated results on the implementation candidate:

- **45 checks pass locally across the test toolchains:** 17 catalog/search/validation tests, 14 Help-window tests, 10 PDF/save/pagination tests, one real-three-dialog integration test, one existing-updater packaging test, and two build/encoding regressions. The Qt runtime Python passes 43 and skips the two lxml-only checks; the build Python runs those two successfully. Hosted CI installs both dependencies and must run all 45.
- Actual JS8 Connectors, Status Report and Themes dialogs run with synthetic dependencies in a disposable process. Help preserves unsaved rig/RF Ack settings, grid and both OTA/OTI texts, and dirty theme colors. Guards fail on unexpected station database, network or settings-write activity.
- The existing update extraction function installs nested Help assets into an isolated folder and preserves synthetic config/station files. The installed Help components open and export offline without application or native printer-backend imports. This is not a production installer/release test.
- Native macOS Cocoa: all 14 Help-window tests pass, plus the real three-dialog fixture. Offscreen checks are reported separately from these native Qt checks. No live station application or radio is used.
- Light, dark and high-contrast presentations inspected; text size, selected-topic contrast, keyboard focus, missing-bundle/unknown-topic fallback, custom F1 priority and immediate close/reopen checked.
- Actual text-only exports inspected page by page: Current topic **2 pages**, All pilot topics **8 pages**, Current with prerequisites **5 pages**; zero images. Split reference-table rows and orphan headings found during review were corrected and rechecked.
- Updated illustrated manual remains **48 pages**, with all 19 Contents destinations preserved. Every changed page was rendered/inspected; unchanged pages matched the previously inspected manual.
- Deterministic bundle `--check`, compilation and whitespace checks pass. The first Windows hosted run exposed a build-tool default-encoding problem; explicit UTF-8 reads/writes and checkout-line-ending normalization now have regression tests. Independent code/content/export review completed; lifecycle, routing and print-layout findings were corrected before handoff.

Commands:

```
python -m pip install PyQt5==5.15.11 lxml==6.2.1
python tools/build_help_topics.py --check
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

For native macOS, set `QT_QPA_PLATFORM=cocoa` for `test_help_center.py` and `tests/test_help_integration.py --fixture`. Environment syntax differs on Windows. Native interactive Windows/Linux behavior remains pending; hosted offscreen CI does not replace that gate.

A read-only-permissions GitHub Actions workflow runs the generated-content check and isolated suite on Windows, macOS and Linux. Its live checks on PR #12 are authoritative for hosted results; local passes must not be presented as CI passes.

## Coordination and remaining gates

The shared-file changes are thin adapters in `js8_connectors.py`, `statrep.py`, `themes.py` and `little_gucci.py`. Active PR #9 edits Themes/main-window behavior; its work is not copied or overwritten. A non-mutating merge-tree check against its current head `aa04bb8ff927ecedff72bc9260fba834da4b9de8` found no textual conflict; this does not replace semantic review or rechecking future changes. Inspect current main and active PRs again before merge, reconcile semantic overlap and rerun affected tests. N1MAG owns acceptance; normal PR review offers an asynchronous coordination record without assuming Manny's availability or approval.

Still pending before integration/release:

- Owner review of the pilot interaction, topic wording and exported PDFs.
- Hosted checks at the final PR head; native Windows/Linux focus/modality and export checks.
- Validation of the selected real full/update release packages on supported platforms.
- Current-main/concurrent-work reconciliation, required reviews and explicit merge/release approval.

This pilot does not close Issue #10. Passing local tests is not a zero-regression guarantee or release approval.

Rollback: keep the branch isolated until acceptance. If integrated later, revert its scoped commits through review and deliver matching code/content together; do not alter user station data. New-file export requires an atomic no-clobber save supported by the destination filesystem; an unsupported destination reports a save error and preserves existing files.
