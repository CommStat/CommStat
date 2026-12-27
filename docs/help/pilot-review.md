# Full-app contextual Help — Issue #10

[Issue #10](https://github.com/CommStat/CommStat/issues/10) tracks this work in [PR #12](https://github.com/CommStat/CommStat/pull/12), branch `codex/in-app-help-pilot`. N1MAG accepted the original pilot and authorized full-app expansion and testing. **Do not merge or release.** No website deployment is included.

Original base: `6d6c2139a09ff85f221cc6d81d625d4fecc37609`. Current integration/package baseline: `9b4223b8430878cbe70d82134f35f14f9adc2dc6` (includes the separately reviewed Linux installer fixes). Issue/PR checks record the exact tested head. Earlier 52-test pilot evidence is historical and does not establish validation of expanded coverage. The latest owner/Manny navigation direction supersedes the question-mark entry design: the top-level Help menu covers all main-window functions, the Settings Help link is removed, and module windows use Help buttons. Earlier runs exercising `?` controls remain historical evidence; affected tests, native checks and package candidates must be rerun for the revised implementation before acceptance.

## Coverage

| Window / area | Shared contextual Help |
|---|---|
| Main workspace | Top-level Help menu offers Main Window Guide, main-area topic entries and All Help Topics, covering received reports/messages/Contacts, maps/view controls, News, Online/Off-Grid, Custom Filtering, saving/filter rules and other main-window functions; contextual F1 remains available |
| Settings | User, Groups, JS8 Connectors/RF Ack, QRZ subscription, Sounds, News Keywords, Themes |
| Transmit | Status Report, Group Message, Group/Callsign Alert, Group Incident, RFI, Internet Direct Message, JS8 Direct Message, JS8 Email, JS8 SMS, Share Video |
| Received details / contacts | Status Report details, Message details and QRZ lookup |
| Watchlists | Manage Watchlists, Members, Bulk Add Results and One-click Watchlists |
| Tools | Brevity, Grid Finder, Data Manager, Maintenance and Video Manager; online HamQSL image windows |
| Watch Floor | Main window, Presence, Roster/add-edit watcher, Check In, Activity Report, Coverage History and Compose Watcher Report; Watcher Reports window |
| Other | News Feed Alert, last-20-headlines window and About |

54 topics cover the guide, including installation, setup, filters/overlays, receiving views, saving, troubleshooting and support. Stable IDs route instructions and relationships. Overview pages contain introductory text and child links, not copies of every child chapter. Images, captions and screenshot-dependent cues are excluded. Exact source headings/paragraph boundaries are validated at build time; no parser dependency is added to the installed app.

Normal transient confirmation/error prompts, OS file/color choosers, worker widgets and passive banners do not receive a second Help system. They retain their existing behavior. Existing module Help buttons are reused and wired to the relevant shared topic, with detailed guidance retained, especially Watch Floor's more extensive operating instructions. Modules without Help receive a consistently labeled Help button. Remove all app-added question-mark icons and duplicate heading controls. The Settings menu's separate saving Help link is removed; the same detailed saving/filter guidance remains discoverable from main Help. This expansion does not claim that the guide summary replaces every legacy instruction.

## Behavior and boundaries

All newly added Help controls across the UI belong in lower-left footers, including auxiliary and dynamically constructed dialogs. A complete placement inventory and the 33-case regression contract are in [footer-placement.md](footer-placement.md). This rule is app-wide; validating one module does not establish placement in other windows. Existing production Help locations and the main Help menu remain protected.

Existing production Help buttons must keep their shipped positions, layout rows/columns and order, alignment, dimensions, fonts, theme colors, and default-button behavior. Use the original title widgets and layout structure; contextual routing must not introduce title wrappers or extra headings that shift existing controls. This applies to every pre-existing module Help button and the main Custom Filtering Help button. The baseline is the actual website `commstat-6.2.zip`, whose 47 Python files match production tag `v6.2` (`6d6c2139a09ff85f221cc6d81d625d4fecc37609`). Automated comparisons cover Classic and dark fixtures at normal and minimum sizes; new Help buttons in modules that previously had none remain part of the approved expansion. The approved main Help menu and removal of Settings Help remain in scope.

The same owner-scoped modeless viewer supplies Contents, alphabetical index, search/excerpts, history, text sizing, dependencies and PDF export. Existing F1 shortcuts/custom handlers retain priority. Module Help buttons preserve the owner's default context. Main Help is a QMenu containing Main Window Guide, main-area topic entries including Saving and Filtering, and All Help Topics. Main Window Guide opens the overview; All Help Topics opens Contents. The existing Custom Filtering Help button is retained and reuses contextual Help, with Detailed Help preserving its original instructions. Topic-specific Detailed Help callbacks retain richer legacy instructions. The overview must cover all main-window functions and provide relevant dependencies/related links without a second set of heading buttons. There are no added main Help header rows or heading controls. Removing previous heading controls must leave table geometry, filter widgets and the two-pane splitter order and sizing semantics unchanged.

Current topic, All Help topics and optional prerequisites export from the exact local bundle, with Letter/A4, version/revision/date, the GPL v3 license statement. File-only Qt PDF output uses safe atomic saving. Cross-references in PDF are named references; no unsupported internal-destination promises. The illustrated manual remains separate.

Operational logic, radio/message formats, persistence schemas, updater behavior and theme roles are unchanged. QRZ contact memos already autosave on focus loss; adding Help does not disable that behavior. Unsaved-message tests do not claim that autosaving memo fields avoid their existing save actions.

JS8 Connectors keeps its existing fixed 940 × 380 logical-pixel window size. Its title fills only the existing inner content width; the connector table is followed by wrapped notes and a bottom action row. The newly added Help control sits before Add/Edit/Delete/Reconnect, with Close at the right; existing Save/Cancel visibility, Close disabling, field/tab behavior and RF Ack contextual help remain. The RF Ack link uses its descriptive label without a question-mark prefix. JS8 Connectors had no production Help button, so this placement does not move a pre-existing Help control in another module.

## Validation

`tests/production_help_layout_validation.py` compares all pre-existing Help controls against pinned production constructors on each native platform. It checks 14 module cases and the main Custom Filtering button in Classic/dark fixtures at normal/minimum sizes, including full geometry/style records. Unit checks repeat the comparison offscreen and reject a one-pixel change. Source imports must come from the selected application root. Native reports and paired screenshots are retained with the other CI evidence.

The expanded suite includes catalog/search/link/cycle validation, source/build freshness and extraction boundaries, viewer lifecycle/F1/accessibility/theme behavior, PDF scopes/pagination/safe-save failures, exact-ref source ZIP and updater checks, and real-window synthetic integration.

Real-form fixtures cover the original three pilot dialogs plus 15 settings/tool windows, 12 transmit/receive/contact windows and nine workspace/Watch Floor contexts. The original workspace-method fixture remains, and an additional validator now runs the actual MainWindow constructor and unchanged menu/header/splitter/table/control builders in light and dark layouts at normal and minimum sizes. Browser/map/audio/TCP/writer services and startup loads are replaced or suppressed; no operational station engine is started. For the revised navigation it must check the real top-level Help entry and F1 routes, absence of the Settings Help action and all question-mark/duplicate heading controls, unsubmitted filters, table rows, toggle/feed/configuration state and splitter sizes. Module integration must verify that an existing Help button is reused (exactly one Help entry per module), that modules without one receive a Help button, and that detailed legacy instructions remain available. Earlier `?`-based validator results do not establish these new assertions. Module title rows retain their natural height; main tables have no added Help heading rows. Constructor services return synthetic data. During Help, guards reject station/network/settings operations and preserve drafts, selections and field values. QRZ map/browser/lookup workers and Watcher Report print-browser services are substituted; the actual dialogs, fields and Help are real. No live database or radio is used.

Hosted CI runs the isolated suite on Windows/macOS/Linux. Separate native Windows (`windows`), Linux (`xcb`, Xvfb/Openbox) and macOS (`cocoa`) jobs exercise exposed/active windows, modal-owner/modeless Help, contextual clicks/F1, simultaneous owner/Help focus, state preservation and native PDF output from the checkout and full/upgraded disposable installs. The native runner uses timer-separated coroutine steps that return to the normal Qt application dispatcher between native window, focus and input transitions; it does not manually pump events or sleep in a GUI callback. It shows hidden windows only once; later focus requests raise/activate the existing window. It retains strict native active-window, field-focus and editing assertions. A separate timer-driven check exercises the three real pilot forms through their actual modal `exec_()` loops, without synchronous event pumping between steps. Exceptions before or after a yielded step fail the process and invalidate earlier success reports. Invalid steps and early event-loop exit also fail, closing coroutines and releasing fixture guards; cleanup is synchronous so it cannot be interrupted by cancellation.

The earlier macOS activation failure was not a verified application defect: the corrected runner and the independent modal-exec checks pass without changing production window ownership, modality or focus behavior. Original control runs also passed, so no deterministic repeated-show root cause is claimed. Evidence is automated hosted/virtual-display interaction, not human physical desktop signoff. OS Save chooser interaction is not automated; surrounding cancel/overwrite/error behavior and PDF generation are tested. Native Cocoa also exposed white PDF body text inherited from the system dark palette. PDF page drawing now supplies explicit dark-ink/white-paper paint colors; regression tests cover a white application text palette and verify that the PDF writer uses this rendering path. This changes print colors, not the UI palette or guide wording. Both the document and the natural table-measurement clone use the PDF writer's DPI before layout, keeping printed text size independent of screen DPI.

Unpublished full/update source ZIP candidates include all Help assets. The update test applies existing updater functions to the explicit baseline above, preserves synthetic configuration/database sentinels and compares every installed payload hash. Archives normalize Git text bytes and Unix ZIP metadata. These are source ZIPs, not newly designed native installers; other legacy baselines and full operational station startup are outside this evidence. Candidate/evidence artifacts are retained for 14 days; the issue links the final run.

The final acceptance record must include exact-head CI, native/package reports, every unique exported PDF page review, independent findings/fixes and current-main reconciliation. Repeat affected checks if upstream or candidate changes. Local passes must not be presented as hosted CI passes.

## Review and delivery

Standalone preview, without loading station data:

```
python tools/preview_help.py
python tools/preview_help.py --topic rfi.watch-floor
```

Checks (Python/PyQt5, pandas and development-only lxml/pypdfium2):

```
python tools/build_help_topics.py --check
QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v
```

PR #12 remains the review package. Application adapters are explicit and thin across the files listed above; global notices/error helpers are not changed. Fetch current main/active PRs before integration; respect required reviews and resolve semantic overlap. No collaborator approval is presumed.

Rollback: revert the scoped Help commits/adapters, leaving existing legacy Help/About/manual paths and installed station data intact. Merge, release/version inclusion and publication require separate owner authorization.
