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

- **The original 45 checks pass locally across the test toolchains:** 17 catalog/search/validation tests, 14 Help-window tests, 10 PDF/save/pagination tests, one real-three-dialog integration test, one existing-updater packaging test, and two build/encoding regressions. The Qt runtime Python passes 43 and skips the two lxml-only checks; the build Python runs those two successfully. Hosted CI installs both dependencies. Five additional candidate-archive checks and one PDF margin regression bring the suite to 51; a cross-host archive/EOL regression brings the final count to 52.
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

For native macOS, set `QT_QPA_PLATFORM=cocoa` for `test_help_center.py` and `tests/test_help_integration.py --fixture`. Environment syntax differs on Windows. Native Windows and Linux/X11 validation is now provided by a separate hosted job using the real `windows` and `xcb` backends, exposed/active windows, application-modal forms, edits while Help stays visible, F1, close/reopen, native export-options cancellation and PDF output. Linux uses Xvfb/Openbox; Windows uses a hosted Win32 session. These are automated native-backend checks, not physical-desktop or human acceptance. The native OS Save chooser is not automated; its surrounding cancel/overwrite logic is covered by isolated tests.

A read-only-permissions GitHub Actions workflow runs the generated-content check and isolated suite on Windows, macOS and Linux. Its live checks on PR #12 are authoritative for hosted results; local passes must not be presented as CI passes.

## Coordination and remaining gates

The shared-file changes are thin adapters in `js8_connectors.py`, `statrep.py`, `themes.py` and `little_gucci.py`. Active PR #9 edits Themes/main-window behavior; its work is not copied or overwritten. A non-mutating merge-tree check against its current head `aa04bb8ff927ecedff72bc9260fba834da4b9de8` found no textual conflict; this does not replace semantic review or rechecking future changes. Inspect current main and active PRs again before merge, reconcile semantic overlap and rerun affected tests. N1MAG owns acceptance; normal PR review offers an asynchronous coordination record without assuming Manny's availability or approval.

## Native and package validation

Automated native and package gates passed on Windows and Linux/X11 at `5fe60bc6ab9eb53dac38e61de1c9392962d24634`: [validation run](https://github.com/CommStat/CommStat/actions/runs/50184705325). All 51 then-current regression/build tests passed on Windows, macOS and Linux; both native jobs passed checkout/full/upgraded form tests and offline exports. Per-archive/member hashes and Unix executable metadata were checked on each host. The subsequent cross-host comparison exposed Git checkout line-ending conversion in archive generation; builds now force LF output, with a regression that checks committed text bytes under both host Git settings. Final cross-host checksum evidence is recorded in Issue #10. Subsequent documentation-only commits must retain green checks at the current PR head.

Visual review found a platform-font-dependent orphan heading in Letter exports. The PDF paginator now uses actual first-line positions/heights rather than block margins; a real Qt regression covers this case. Native screenshots and exported PDF pages are retained with the candidate manifests. The Windows corrected export was checked page by page; the Linux candidate receives the same artifact review before readiness.

The owner accepted the preview and requested the remaining validation. The separate native jobs exercise **all three real pilot dialogs from the checkout, the extracted full candidate, and the baseline upgraded by the existing updater**. Module-origin assertions ensure the packaged dialogs load from the installation under test. Database/network/config-write guards remain active, with synthetic station/config sentinels checked after update and native validation.

`tools/build_help_candidate.py` creates deterministic `full.zip`, `baseline.zip` and `incremental.zip` plus member/checksum and validation manifests from an explicit committed ref. No user config/station files, access notes, rules or development tools are distributed. Archive paths, duplicate members, hashes and case-insensitive protected names are checked. Unix executable metadata is pinned even on Windows builds.

```
python tools/build_help_candidate.py --ref HEAD --base 6d6c2139a09ff85f221cc6d81d625d4fecc37609 --output /outside-the-checkout/candidates --validate --native-validator /absolute/path/to/tests/native_help_validation.py --expected-platform windows
```

For Linux use `--expected-platform xcb` inside an X11 session, or the documented CI Xvfb/Openbox job. Outputs/evidence must remain outside the application root. The artifacts are **unpublished source ZIP candidates**, not released installers. The incremental archive is validated only against the explicitly recorded baseline commit; do not route it to arbitrary older or same-version installations without a separately validated upgrade baseline/release decision.

Evidence is retained as `help-validation-<runner>-<head SHA>` artifacts on the latest PR workflow run, including manifests, native screenshots, current/all/prerequisite PDFs and per-installation reports. Every claimed native/package result must match the candidate SHA in those manifests. A deliberately failing native validator is tested to block the package acceptance report. Initial runner setup failures (history depth, X11 dependency and artifact-path handling) were corrected without changing operational code.

Remaining gates:

- Final hosted checks/evidence at the exact PR head and any repository-required reviews.
- Owner merge authorization, then separately approved release selection/routing. Do not infer either from preview acceptance.
- Recheck current main and active PRs before integration. Native OS Save-chooser/human physical-desktop signoff is not claimed by the automation.

This pilot does not close Issue #10. Passing local tests is not a zero-regression guarantee or release approval.

Rollback: keep the branch isolated until acceptance. If integrated later, revert its scoped commits through review and deliver matching code/content together; do not alter user station data. New-file export requires an atomic no-clobber save supported by the destination filesystem; an unsupported destination reports a save error and preserves existing files.
