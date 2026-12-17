"""Build CommStat-User-Manual.pdf from manual.html with Qt WebEngine (already installed with CommStat).
Run from anywhere:  python3 docs/user-manual/build_pdf.py

The page is printed twice: the first print finds the page each chapter starts on, those page
numbers are then filled in on the Contents page, and the second print is saved. Finally a
bookmark list (the chapter list in a PDF viewer's sidebar) is added to the saved file.
No extra packages are needed."""
import json
import re
import sys
from pathlib import Path
from PyQt5.QtCore import QUrl, QMarginsF, QTimer
from PyQt5.QtGui import QPageLayout, QPageSize
from PyQt5.QtWidgets import QApplication
from PyQt5.QtWebEngineWidgets import QWebEnginePage

HERE = Path(__file__).resolve().parent
SRC, OUT = HERE / "manual.html", HERE / "CommStat-User-Manual.pdf"
app = QApplication(sys.argv)
page = QWebEnginePage()
layout = QPageLayout(QPageSize(QPageSize.Letter), QPageLayout.Portrait,
                     QMarginsF(16, 16, 16, 16), QPageLayout.Millimeter)

# Page numbers go into the Contents links as: title ........ 12
FILL_TOC = """(function (pages) {
  document.querySelectorAll('.toc ol a').forEach(function (a) {
    var id = a.getAttribute('href').slice(1);
    a.querySelectorAll('.toc-dots, .toc-pg').forEach(function (e) { e.remove(); });
    var dots = document.createElement('span'); dots.className = 'toc-dots';
    var pg = document.createElement('span'); pg.className = 'toc-pg';
    pg.textContent = pages[id] || '00';
    a.appendChild(dots); a.appendChild(pg);
  });
  if (!document.getElementById('toc-pg-style')) {
    var s = document.createElement('style'); s.id = 'toc-pg-style';
    s.textContent = '.toc ol a { display: flex; align-items: baseline; }'
      + ' .toc-dots { flex: 1; border-bottom: 1px dotted #999; margin: 0 4pt; min-width: 8pt; }'
      + ' .toc-pg { flex: none; }';
    document.head.appendChild(s);
  }
  return Array.prototype.map.call(document.querySelectorAll('.toc ol a'), function (a, i) {
    return [a.getAttribute('href').slice(1), (i + 1) + '. ' + a.firstChild.textContent.trim()];
  });
})(%s)"""


# ---------------------------------------------------------------- reading the PDF
def pdf_objects(data):
    return {int(m.group(1)): m.group(2) for m in
            re.finditer(rb"(?:^|\n)(\d+) 0 obj\s*(.*?)endobj", data, re.S)}


def page_order(objs, num):
    """Page object numbers in reading order, walking the page tree from object num."""
    body = objs[num]
    if re.search(rb"/Type\s*/Pages\b", body):
        kids = re.search(rb"/Kids\s*\[(.*?)\]", body, re.S).group(1)
        out = []
        for k in re.findall(rb"(\d+) 0 R", kids):
            out += page_order(objs, int(k))
        return out
    return [num]


def chapter_pages(data):
    """{chapter id: page number} from the PDF's named destinations."""
    objs = pdf_objects(data)
    root = int(re.search(rb"/Root (\d+) 0 R", data[data.rfind(b"trailer"):]).group(1))
    cat = objs[root]
    pages = page_order(objs, int(re.search(rb"/Pages (\d+) 0 R", cat).group(1)))
    where = {n: i + 1 for i, n in enumerate(pages)}
    dests = objs[int(re.search(rb"/Dests (\d+) 0 R", cat).group(1))]
    return {name.decode(): where[int(ref)] for name, ref in
            re.findall(rb"/([^\s/\[]+)\s*\[(\d+) 0 R", dests)}


# ---------------------------------------------------------------- adding bookmarks
def pdf_text(s):
    return "<FEFF" + s.encode("utf-16-be").hex().upper() + ">"


def add_bookmarks(data, chapters):
    """Append the chapter list as PDF bookmarks (an incremental update: the original
    file is kept as it is and the new objects are added at the end)."""
    objs = pdf_objects(data)
    tail = data[data.rfind(b"trailer"):]
    root = int(re.search(rb"/Root (\d+) 0 R", tail).group(1))
    size = int(re.search(rb"/Size (\d+)", tail).group(1))
    info = re.search(rb"/Info (\d+) 0 R", tail)
    prev = int(re.search(rb"startxref\s+(\d+)", data[data.rfind(b"startxref"):]).group(1))

    top = size
    items = list(range(size + 1, size + 1 + len(chapters)))
    new = {}
    for i, ((dest, title), num) in enumerate(zip(chapters, items)):
        d = f"<< /Title {pdf_text(title)} /Parent {top} 0 R /Dest /{dest}"
        if i:
            d += f" /Prev {items[i - 1]} 0 R"
        if i + 1 < len(items):
            d += f" /Next {items[i + 1]} 0 R"
        new[num] = d + " >>"
    new[top] = f"<< /Type /Outlines /First {items[0]} 0 R /Last {items[-1]} 0 R /Count {len(items)} >>"
    cat = objs[root].strip().decode("latin-1")
    cat = re.sub(r"\s*/(Outlines \d+ 0 R|PageMode /\w+)", "", cat)
    new[root] = cat[:cat.rfind(">>")] + f"\n/Outlines {top} 0 R\n/PageMode /UseOutlines>>"

    out = bytearray(data if data.endswith(b"\n") else data + b"\n")
    offsets = {}
    for num in sorted(new):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n{new[num]}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += b"xref\n"
    for num in sorted(offsets):
        out += f"{num} 1\n{offsets[num]:010d} 00000 n \n".encode()
    trailer = f"trailer\n<</Size {max(new) + 1}\n/Root {root} 0 R"
    if info:
        trailer += f"\n/Info {info.group(1).decode()} 0 R"
    out += f"{trailer}\n/Prev {prev}>>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


# ---------------------------------------------------------------- printing
state = {"pages": {}, "pass": 0, "chapters": []}


def fill_and_print():
    def filled(chapters):
        state["chapters"] = chapters
        page.printToPdf(printed, layout)
    page.runJavaScript(FILL_TOC % json.dumps(state["pages"]), filled)


def printed(qdata):
    data = bytes(qdata)
    state["pass"] += 1
    if not data:
        print("PDF FAILED"); app.quit(); return
    found = chapter_pages(data)
    if found != state["pages"] and state["pass"] < 4:
        state["pages"] = found          # numbers changed: print again with the new ones
        fill_and_print()
        return
    OUT.write_bytes(add_bookmarks(data, state["chapters"]))
    print("PDF written", OUT)
    app.quit()


page.loadFinished.connect(lambda ok: QTimer.singleShot(1500, fill_and_print))
page.load(QUrl.fromLocalFile(str(SRC)))
app.exec_()
