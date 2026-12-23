# Contextual Help placement inventory

Issue #10 / PR #12: every newly added module Help launcher belongs at the left of the bottom action row. Existing production Help controls retain their original positions. The main Help menu remains in the menu bar.

## New footer controls

| Area | Windows covered |
|---|---|
| Settings | JS8 Connectors; Groups; QRZ Subscription Settings; Sound Settings; News Feed Keywords |
| News | News Feed Alert; Last 20 News Headlines |
| Transmit | Share YouTube Video; JS8 Email; JS8 SMS |
| Tools | Brevity; Grid Finder; Data Manager; Video Manager; Maintenance; HamQSL image window |
| Watchlists | Watchlist Members; Bulk Add Results; One-click Watchlists |
| Received reports | Status Report Details |
| Watch Floor | Roster; Add/Edit Watcher; Activity Report; Coverage History; Check In; Compose Watcher Report; Reports chooser; On Watch Expiring |
| Other | About CommStat; Detailed Help inside the Help viewer |

These are 30 controls. The viewer's Back, Forward, Contents, search, text-size and PDF controls retain their navigation roles. Its topic-specific Detailed Help action is at the lower left when available. The legacy Watch Floor instruction window receives no recursive Help button.

## Validation contract

`tests/module_help_footer_validation.py` uses real constructors and exact dynamic dialog builders, synthetic data and blocked station/network/write operations. It compares against commit `35e46c749bf383285196ab8cf4546a36e5240810`, measures default and minimum layouts, records screenshots and diagnostics before assertions, and tests 33 cases including two additional QRZ states and the legacy viewer exception. Offscreen checks run at scale factors 1, 1.5 and 2; native CI retains each platform's captures. The source guard rejects the old header Help helper in application windows.

Default window dimensions and explicit size declarations remain unchanged. Minimum-size checks reuse the actual dimensions returned by the baseline platform and honor the candidate widget's enforced minimum size. Advisory minimum-size hints are recorded separately; they do not override an explicit window minimum or the native display's constraints. Coverage History and Compose Watcher Report can acquire wider layout-enforced minimum widths to fit the additional control. Status Report Details reports a larger height hint for its separate Pin row but still fits its actual baseline resize size. None of these changes enlarge default windows.

QRZ Settings retains its 520 × 345 window and existing 80px buttons, using compact footer spacing. Status Report Details keeps Pin immediately above the action footer so its existing button sizes fit. The expiry warning preserves its previous implicit default width using the active font and platform's control spacing.

The pre-existing Compose Watcher Report description can clip at the smallest resize limit; the validator records the matching baseline deficit and rejects any increase. Default-size text must fit. This is separate from footer containment, which must pass at every tested size. Native/fixture evidence does not replace human desktop review or validate operational radio behavior.
