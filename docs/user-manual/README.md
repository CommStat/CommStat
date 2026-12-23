# CommStat User Manual

Guide for CommStat 6.2. Documentation revised December 22, 2026.

| File | What it is |
|---|---|
| `CommStat-User-Manual.pdf` | The finished manual, for users. |
| `CommStat-User-Manual.docx` | **The editable version.** Update this one when features change. |
| `images/` | The screenshots used in the manual (also embedded inside the `.docx`). |
| `manual.html` | Matching HTML content for the website Help page. Keep its wording and screenshots in sync with the editable manual. |
| `build_pdf.py` | The original HTML-to-PDF builder, retained for reference. The current PDF is exported from the editable Word manual. |

## Updating the manual

1. Open `CommStat-User-Manual.docx` in **Microsoft Word** or the free **LibreOffice Writer**.
2. Edit the text. Keep using the built-in styles so the layout stays consistent:
   - **Heading 1** for a chapter. Each one starts on a new page and appears in the Contents list.
   - **Heading 2** and **Heading 3** for sections inside a chapter.
   - **Normal** for body text.
3. To add or replace a screenshot, use **Insert → Picture** (Word) or **Insert → Image** (LibreOffice). Please use sample data only, with no real callsigns.
4. Bring the Contents page up to date after adding or renaming chapters:
   - Word: right-click the Contents list → **Update Field** → **Update entire table**.
   - LibreOffice: **Tools → Update → Update All**.
5. Save the `.docx`, then export a new PDF over `CommStat-User-Manual.pdf`:
   - Word: **File → Save As** → choose **PDF**.
   - LibreOffice: **File → Export as PDF**.

6. Apply the same content changes to `manual.html` and replace the matching files
   in `images/`. Keep the short instructions, menu paths and sample-only screenshots
   used throughout this manual. Do not edit a generated website copy independently.
7. Update the documentation revision date. Check the online chapter links, PDF
   Contents and bookmarks, screenshots, and both desktop and phone layouts before
   publication. Use the program download actually listed on the website; an
   incremental update zip is not a fresh installation package.

The `.docx` remains the editable master. The HTML is its maintained web
representation, and the PDF is a dated snapshot. Submit their updates together
so readers receive the same guidance in every format. Website publication is a
separate review step from merging documentation changes.

The note boxes (Note, Tip, Warning) are one-cell tables with a colored left edge. To make a new one, copy an existing box and change its text.

## In-app Help pilot

The Issue #10 full-app Help derives 54 text-only topics from this HTML through
`tools/build_help_topics.py` and `docs/help/topic_manifest.json`. Its source
anchors are stable context targets. Figures remain in the illustrated manual;
they are excluded from the in-app bundle and runtime Help exports. Keep wording
changes synchronized with Word, then rebuild and check the generated bundle.
The pilot reconciles Status Report's separate OTA/OTI fields with current code.
These repository changes are for pilot review; the existing website is unchanged.
