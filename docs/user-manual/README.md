# CommStat User Manual

| File | What it is |
|---|---|
| `CommStat-User-Manual.pdf` | The finished manual, for users. |
| `CommStat-User-Manual.docx` | **The editable version.** Update this one when features change. |
| `images/` | The screenshots used in the manual (also embedded inside the `.docx`). |
| `manual.html`, `build_pdf.py` | How the first version was made. Kept for reference only; edit the `.docx` instead. |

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

The note boxes (Note, Tip, Warning) are one-cell tables with a coloured left edge. To make a new one, copy an existing box and change its text.
