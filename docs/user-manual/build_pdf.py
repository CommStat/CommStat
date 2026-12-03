"""Build CommStat-User-Manual.pdf from manual.html with Qt WebEngine (already installed with CommStat).
Run from anywhere:  python3 docs/user-manual/build_pdf.py"""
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
def done(path, ok):
    print("PDF written" if ok else "PDF FAILED", path); app.quit()
page.pdfPrintingFinished.connect(done)
page.loadFinished.connect(lambda ok: QTimer.singleShot(1500, lambda: page.printToPdf(str(OUT), layout)))
page.load(QUrl.fromLocalFile(str(SRC)))
app.exec_()
