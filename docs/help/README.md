# In-app Help pilot content

Refs #10. This is the text-only pilot for JS8 Connectors/RF Ack, Status Report
and Themes Manager, with RF Ack detail and five supporting setup/mode/troubleshooting topics.
“All Help topics” exports the nine topics bundled in this pilot, not the full
illustrated manual. The Help window and exported PDF use these same topic bodies.

`docs/user-manual/manual.html` is the maintained build input. Keep corresponding
Word instructions synchronized; it remains the editable manual. The manifest
contains only IDs, source anchors, search terms and navigation metadata, never
an independently maintained copy of instructions. Keep David Kane's copyright,
GPL v3 and approved Claude-assistance attribution.

Run with a development Python containing `lxml`:

```
python tools/build_help_topics.py
python tools/build_help_topics.py --check
```

Commit `topics.json` with the source and manifest. The app loads the prepared
JSON using the standard library; it needs no HTML parser package at runtime.
The builder drops figures/captions, styles and unsupported markup. References
to topics outside pilot coverage remain plain text; use the full manual for
those areas. Topic identifiers must remain stable when chapter numbering changes.

Package `docs/help/topics.json` together with the pilot Python modules in full
and incremental archives. Validate the bundle revision and all dependencies in
an isolated installation before release. Existing About links and the installed
illustrated PDF are retained. No website publication is part of this pilot.
