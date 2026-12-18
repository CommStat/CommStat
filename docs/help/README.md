# Maintained in-app Help

The app bundles 54 text-only topics covering the main workspace, settings, send/receive windows, maps, filters, watchlists, Watch Floor, tools and support. `?` and F1 open the relevant topic; the main Help entry opens Contents. Export to PDF includes the current topic, optional prerequisites, or all bundled topics, using the same local text without screenshots or network access.

`docs/user-manual/manual.html` remains the prose source. `topic_manifest.json` contains stable IDs, source selection, search terms and relationships; `topics.json` is generated. Exact heading selectors are build-time checks only; runtime routing uses semantic IDs. Build with `python tools/build_help_topics.py`; verify with `--check`. Development requires lxml; installed Help does not.

Existing detailed Help remains available, including Watch Floor guidance beyond the guide summary. Existing About links, illustrated manual, Telegram, attribution and GPL v3 remain. Future documentation changes should update the maintained source formats, regenerate this bundle and rerun content/export/entry-point checks.

See [coverage and validation](pilot-review.md). The filename records the original pilot; its scope now covers the full app. Merge/release are held for owner review.
