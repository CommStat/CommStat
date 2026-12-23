"""Offline, text-only Help PDF export. No application or station-data imports."""
from datetime import datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import os
import tempfile

from PyQt5.QtCore import QRectF, QSizeF, Qt, QMarginsF
from PyQt5.QtGui import QColor, QFont, QPainter, QTextDocument, QTextTable, QTextFormat, QTextCursor, QPdfWriter, QPageSize, QAbstractTextDocumentLayout, QPalette
from PyQt5.QtWidgets import QApplication


class _TextOnlyHTML(HTMLParser):
    """Accept document text only; resources can never reach QTextDocument."""
    allowed = set('p div span h1 h2 h3 h4 h5 h6 b strong i em u ul ol li table thead tbody tr th td br code pre blockquote a hr dl dt dd sup sub'.split())
    forbidden = set('img script style link base iframe object embed video audio source input form svg'.split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag in self.forbidden:
            raise ValueError('Help PDF must not contain images, scripts or external resources')
        if tag not in self.allowed:
            raise ValueError('Unsupported Help markup: ' + tag)
        if tag == 'a':
            href = dict(attrs).get('href', '')
            # All Help references remain named text. Never emit dangling PDF anchors.
            external = href.startswith(('https://', 'http://'))
            self.links.append(external)
            if external:
                self.parts.append('<a href="' + escape(href, quote=True) + '">')
            return
        self.parts.append('<' + tag + '>')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in ('br', 'hr'):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == 'a':
            if self.links and self.links.pop():
                self.parts.append('</a>')
        elif tag in self.allowed:
            self.parts.append('</' + tag + '>')

    def handle_data(self, data):
        self.parts.append(escape(data))


def _clean_html(body):
    parser = _TextOnlyHTML()
    parser.feed(body)
    parser.close()
    return ''.join(parser.parts)


def _fingerprint(path):
    if path.is_symlink():
        raise ValueError('Cannot export over a symbolic link')
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError('The PDF destination must be a regular file')
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def export_help_pdf(topics, destination, metadata, paper_size='Letter', overwrite=False):
    """Atomically save exactly the supplied topic snapshot as selectable PDF text.

    Requires an existing QApplication. Raises on cancellation-independent engine
    errors; the caller handles Save/overwrite prompts. Internal links are rendered
    as named references, so subset exports contain no broken destinations.
    """
    if QApplication.instance() is None:
        raise RuntimeError('PDF export requires a QApplication')
    if paper_size not in ('Letter', 'A4'):
        raise ValueError('Choose Letter or A4 paper')
    if not topics:
        raise ValueError('Choose at least one Help topic')
    topics = [dict(topic) for topic in topics]
    if len({t['id'] for t in topics}) != len(topics):
        raise ValueError('Duplicate Help topics')
    selected = Path(destination).absolute()
    if selected.is_symlink():
        raise ValueError('Cannot export over a symbolic link')
    # Resolve normal OS aliases such as macOS /var -> /private/var.
    path = selected.parent.resolve() / selected.name
    previous = _fingerprint(path)
    if previous is not None and not overwrite:
        raise FileExistsError(path)
    if not path.parent.is_dir():
        raise FileNotFoundError(path.parent)
    app_version = str(metadata.get('app_version', 'Unknown'))
    revision = str(metadata.get('help_revision', 'Unknown'))
    scope = str(metadata.get('scope', 'Current topic'))
    date = datetime.now().astimezone().strftime('%Y-%m-%d %H:%M %Z')
    parts = ['<h1>CommStat Help</h1>', '<p>' + escape(scope) + '</p>',
             '<p>Application ' + escape(app_version) + ' | Help ' + escape(revision) +
             '<br>Exported ' + escape(date) + '</p>',
             '<p>' + escape(str(metadata.get('attribution', ''))) + '</p>']
    if len(topics) > 1:
        parts.append('<h2>Contents</h2><ol>')
        parts.extend('<li>' + escape(t['title']) + '</li>' for t in topics)
        parts.append('</ol>')
    for topic in topics:
        parts.extend(('<h1>' + escape(topic['title']) + '</h1>', _clean_html(topic['html'])))
    fd, temporary = tempfile.mkstemp(prefix='.commstat-help-', suffix='.pdf', dir=path.parent)
    os.close(fd)
    try:
        _render_pdf(''.join(parts), temporary, paper_size, app_version, revision)
        if Path(temporary).stat().st_size < 100 or not Path(temporary).read_bytes().startswith(b'%PDF-'):
            raise OSError('The PDF could not be generated')
        if _fingerprint(path) != previous:
            raise FileExistsError('Destination changed during export; choose another file')
        if previous is None:
            # Atomic no-clobber publication if another process creates the target.
            os.link(temporary, path)
            os.unlink(temporary)
        else:
            os.replace(temporary, path)
        return path
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _tables(frame):
    result = []
    for child in frame.childFrames():
        if isinstance(child, QTextTable):
            result.append(child)
        result.extend(_tables(child))
    return result


def _keep_tables_together(document, width, height):
    """Move ordinary tables intact; repeat header rows in oversized tables."""
    # An unpaginated clone provides true table heights without page-gap space.
    natural = document.clone()
    natural.documentLayout().setPaintDevice(document.documentLayout().paintDevice())
    natural.setPageSize(QSizeF(width, -1))
    natural.documentLayout().documentSize()
    natural_tables = _tables(natural.rootFrame())
    tables = _tables(document.rootFrame())
    for table, original in zip(tables, natural_tables):
        fmt = table.format()
        # The guide's reference tables have a bold header row. Preserve it on
        # continuation pages when a large table cannot fit a single page.
        cell = table.cellAt(0, 0)
        fragment = cell.firstCursorPosition().block().begin()
        header = (not fragment.atEnd() and
                  fragment.fragment().charFormat().fontWeight() >= QFont.Bold)
        if header:
            fmt.setHeaderRowCount(1)
            table.setFormat(fmt)
        document.documentLayout().documentSize()
        rect = document.documentLayout().frameBoundingRect(table)
        natural_rect = natural.documentLayout().frameBoundingRect(original)
        offset = rect.top() % height
        if natural_rect.height() < height - 4 and offset + natural_rect.height() > height - 2:
            fmt = table.format()
            fmt.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
            table.setFormat(fmt)
    document.documentLayout().documentSize()


def _keep_headings_with_following(document, height):
    """Move a heading with its next paragraph/table instead of leaving it alone."""
    for _pass in range(4):
        changed = False
        block = document.begin()
        while block.isValid():
            if block.blockFormat().headingLevel() > 0:
                following = block.next()
                # Consecutive headings form one group (topic title, then
                # Before you begin). A prior pass may have moved the second
                # heading; clear that artificial break and keep the whole
                # chain with its first body line instead of splitting titles.
                while following.isValid() and (not following.text().strip() or following.blockFormat().headingLevel() > 0):
                    if following.blockFormat().headingLevel() > 0:
                        fmt = following.blockFormat()
                        if fmt.pageBreakPolicy() & QTextFormat.PageBreak_AlwaysBefore:
                            fmt.setPageBreakPolicy(QTextFormat.PageBreak_Auto)
                            QTextCursor(following).setBlockFormat(fmt)
                            document.documentLayout().documentSize()
                    following = following.next()
                if following.isValid():
                    layout = document.documentLayout()
                    heading_rect = layout.blockBoundingRect(block)
                    next_rect = layout.blockBoundingRect(following)
                    # A paginated block rectangle can begin on the previous
                    # page while its first text line is on the next one. Use
                    # actual line geometry, not the enclosing block's margin.
                    heading_line = block.layout().lineAt(0)
                    next_line = following.layout().lineAt(0)
                    heading_top = heading_rect.top() + (heading_line.y() if heading_line.isValid() else 0)
                    next_bottom = next_rect.top() + (next_line.y() + next_line.height() if next_line.isValid() else next_rect.height())
                    if int(heading_top / height) < int((next_bottom - .01) / height):
                        # A preceding keep-table rule may have started the table
                        # on the next page. Move the heading instead and let the
                        # table follow it naturally, preserving repeated headers.
                        table = QTextCursor(following).currentTable()
                        if table is not None:
                            table_format = table.format()
                            table_format.setPageBreakPolicy(QTextFormat.PageBreak_Auto)
                            table.setFormat(table_format)
                        cursor = QTextCursor(block)
                        fmt = block.blockFormat()
                        fmt.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
                        cursor.setBlockFormat(fmt)
                        document.documentLayout().documentSize()
                        changed = True
            block = block.next()
        if not changed:
            break


def _draw_document_page(document, painter, rectangle):
    """Print with explicit ink/paper colors, independent of the OS theme."""
    context = QAbstractTextDocumentLayout.PaintContext()
    palette = QPalette()
    for role in (QPalette.Text, QPalette.WindowText):
        palette.setColor(role, QColor('#202020'))
    for role in (QPalette.Base, QPalette.Window):
        palette.setColor(role, QColor('#FFFFFF'))
    context.palette = palette
    context.clip = rectangle
    document.documentLayout().draw(painter, context)


def _render_pdf(body, filename, paper_size, app_version, revision):
    # File-only QtGui backend: never initialize or enumerate native printers.
    printer = QPdfWriter(str(filename))
    printer.setResolution(96)
    printer.setPageSize(QPageSize(QPageSize.Letter if paper_size == 'Letter' else QPageSize.A4))
    printer.setPageMargins(QMarginsF(0, 0, 0, 0))
    printer.setTitle('CommStat Help')
    printer.setCreator('CommStat Help')
    page = printer.pageLayout().fullRectPixels(printer.resolution())
    margin = printer.resolution() * 0.65
    width, height = page.width() - 2 * margin, page.height() - 2 * margin - 35
    document = QTextDocument()
    # Resolve point sizes against print DPI before HTML creates text layouts.
    # Cocoa screen DPI can differ from the writer's DPI.
    document.documentLayout().setPaintDevice(printer)
    document.setDefaultFont(QFont('Sans Serif', 10))
    document.setDefaultStyleSheet('body { color:#202020; background:white; } h1 { font-size:17pt; } h2 { font-size:13pt; } table { border-collapse:collapse; } td, th { padding:5px; } a { color:#202020; } pre { white-space:pre-wrap; }')
    document.setDocumentMargin(0)
    document.setPageSize(QSizeF(width, height))
    document.setHtml(body)
    _keep_tables_together(document, width, height)
    _keep_headings_with_following(document, height)
    count = max(1, document.pageCount())
    painter = QPainter()
    if not painter.begin(printer):
        raise OSError('Could not start PDF output')
    try:
        for number in range(count):
            if number and not printer.newPage():
                raise OSError('Could not write the next PDF page')
            painter.save()
            painter.translate(margin, margin)
            painter.setClipRect(QRectF(0, 0, width, height))
            painter.translate(0, -number * height)
            _draw_document_page(document, painter, QRectF(0, number * height, width, height))
            painter.restore()
            painter.setPen(QColor('#444444'))
            painter.setFont(QFont('Sans Serif', 8))
            footer = f'CommStat {app_version} | Help {revision} | Page {number + 1} of {count}'
            painter.drawText(QRectF(margin, page.height() - margin, width, 25), Qt.AlignRight, footer)
    finally:
        painter.end()
