# Contextual Help pilot — Issue #10

This pilot implements the approved [Issue #10 specification](https://github.com/CommStat/CommStat/issues/10). It is prepared for review only: no merge, release or website publication is authorized.

Initial base: `6d6c2139a09ff85f221cc6d81d625d4fecc37609`.
Branch: `codex/in-app-help-pilot`.

## Scope and integration boundaries

The three pilot windows are JS8 Connectors/RF Ack, Status Report (including current OTA/OTI fields), and Themes Manager. Additive Help modules provide local topic loading, contextual navigation, search/index, accessible controls and text-only PDF export. Shared/operational callers receive minimal adapters only. Existing About/local PDF, notice/error dialogs, transmissions, databases, updater and theme schema remain outside this change.

The new in-app Help and its exported PDFs contain no screenshots. The illustrated manual remains separate. Help content derives from the maintained manual HTML and the existing Word maintenance workflow; registry metadata does not duplicate prose.

## Coverage inventory

| Entry point | Topic | Dependencies / related instructions |
|---|---|---|
| JS8 Connectors heading / F1 | `setup.js8-connectors` | JS8Call TCP setup; User Settings; RF Ack; connectivity troubleshooting |
| RF Ack control / contextual F1 | `setup.js8-connectors.rf-ack` | JS8 Connectors; JS8Call setup |
| Status Report heading / existing Help / F1 | `transmit.status-report` | User Settings; Groups; JS8 Connectors; online/off-grid; OTA/OTI |
| Themes heading / existing Help / F1 | `settings.themes` | Choosing/restoring a theme; readable status colors |
| Main menu Help / F1 | Contents | Pilot scope, search, index, local topics and existing full manual fallback |

Other feature windows and richer Watch Floor help migrate in later Issue #10 slices, after this pilot is accepted. All Help topics in the export dialog means all topics bundled with this pilot, including its prerequisite guidance; it does not claim complete application coverage.

## Coordination

Active PR #9 edits theme/main-window files. This pilot adds Help adapters without taking its theme behavior changes. Before integration, refresh main and active PRs; reconcile overlapping behavior explicitly and rerun affected checks on the actual candidate. N1MAG owns acceptance. Request review through the draft PR; no collaborator availability or approval is presumed.

## Validation record

Implementation and checks are in progress. Results, exact tested commit and remaining limitations will be recorded here before review handoff. A pending platform check is not a pass.

Required checks: deterministic bundle generation, links/contexts/search, all PDF scopes and atomic save/error behavior, no Help-triggered network/station DB/config/radio actions, form state and modal-owner behavior, themes/keyboard/text scaling, missing-content fallback, update/package completeness and independent review.

Native Windows/macOS/Linux validation and release approval are separate gates. Test fixtures must use synthetic data; never run this pilot against a live station installation or radio.

Rollback: keep the pilot as a scoped reversible branch. If integrated later, revert its commits and remove only pilot assets through the normal reviewed update process; do not mutate user station data.
