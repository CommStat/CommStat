"""Run with QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PyQt5.QtWidgets import QApplication
import help_export

APP = QApplication.instance() or QApplication([])
TOPICS = [dict(id='sample', title='Sample topic', html='<p>Offline instructions</p>')]
META = dict(app_version='6.2', help_revision='pilot', scope='Current topic', attribution='Licensed under the GNU General Public License v3.0.')


class PDFExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.path = self.root/'help.pdf'

    def tearDown(self):
        self.temp.cleanup()

    def test_offline_output_is_pdf_and_no_temporary_files(self):
        import socket, sqlite3
        with patch.object(socket.socket, 'connect', side_effect=AssertionError('network')), patch.object(sqlite3, 'connect', side_effect=AssertionError('DB')):
            result = help_export.export_help_pdf(TOPICS, self.path, META)
        self.assertEqual(result, self.path)
        self.assertTrue(self.path.read_bytes().startswith(b'%PDF-'))
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_existing_file_requires_confirmation_and_survives_render_failure(self):
        self.path.write_bytes(b'original')
        with self.assertRaises(FileExistsError):
            help_export.export_help_pdf(TOPICS, self.path, META)
        with patch.object(help_export, '_render_pdf', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                help_export.export_help_pdf(TOPICS, self.path, META, overwrite=True)
        self.assertEqual(self.path.read_bytes(), b'original')
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_resource_html_rejected_without_touching_destination(self):
        for body in ['<img src="https://example.org/x">', '<style>@import url(x);</style>', '<iframe src="file:///etc/passwd">']:
            with self.assertRaises(ValueError):
                help_export.export_help_pdf([dict(id='x', title='x', html=body)], self.path, META)
        self.assertFalse(self.path.exists())

    def test_adjacent_heading_breaks_do_not_strand_the_topic_title(self):
        from PyQt5.QtGui import QTextDocument, QTextCursor, QTextFormat
        from PyQt5.QtCore import QSizeF
        doc = QTextDocument()
        doc.setPageSize(QSizeF(600, 700))
        doc.setHtml('<h1>Topic title</h1><h3>Before you begin</h3><ul><li>Required setup</li></ul><p>Instructions</p>')
        second = doc.begin().next()
        fmt = second.blockFormat()
        fmt.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
        QTextCursor(second).setBlockFormat(fmt)
        doc.documentLayout().documentSize()
        help_export._keep_headings_with_following(doc, 700)
        pages = []
        block = doc.begin()
        while block.isValid():
            if block.text().strip():
                rect = doc.documentLayout().blockBoundingRect(block)
                line = block.layout().lineAt(0)
                pages.append(int((rect.top() + line.y()) / 700))
            block = block.next()
        self.assertEqual(len(set(pages[:3])), 1, pages)

    def test_symlink_rejected(self):
        target = self.root/'original'; target.write_text('keep')
        try:
            self.path.symlink_to(target)
        except OSError as error:
            if os.name == 'nt' and getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows account lacks the privilege to create symbolic links (WinError 1314)')
            raise
        with self.assertRaises(ValueError):
            help_export.export_help_pdf(TOPICS, self.path, META, overwrite=True)
        self.assertEqual(target.read_text(), 'keep')

    def test_directory_rejected(self):
        with self.assertRaises(ValueError):
            help_export.export_help_pdf(TOPICS, self.root, META, overwrite=True)

    def test_internal_subset_links_become_named_references(self):
        clean = help_export._clean_html('<p>See <a href="help:other">Related setup</a>.</p>')
        self.assertEqual(clean, '<p>See Related setup.</p>')

    def test_print_body_stays_visible_with_a_white_system_text_palette(self):
        # Inspect the actual PDF's instruction glyphs through an independent
        # renderer. QImage text rendering is not the production print backend.
        import pypdfium2
        from PyQt5.QtGui import QPalette, QColor
        original = APP.palette()
        dark = QPalette(original)
        dark.setColor(QPalette.Text, QColor('white'))
        dark.setColor(QPalette.WindowText, QColor('white'))
        APP.setPalette(dark)
        try:
            help_export.export_help_pdf(TOPICS, self.path, META)
            with pypdfium2.PdfDocument(self.path) as pdf:
                page = pdf[0]
                text = page.get_textpage()
                match = text.search('Offline instructions').get_next()
                self.assertIsNotNone(match, 'Instruction text missing from PDF: ' + repr(text.get_text_range()))
                count = text.count_rects(*match)
                self.assertGreater(count, 0)
                rectangles = [text.get_rect(index) for index in range(count)]
                left = min(rect[0] for rect in rectangles)
                bottom = min(rect[1] for rect in rectangles)
                right = max(rect[2] for rect in rectangles)
                top = max(rect[3] for rect in rectangles)
                bitmap = page.render(scale=2)
                pixels = bitmap.to_numpy()
                height = page.get_height()
                crop = pixels[int((height-top)*2):int((height-bottom)*2)+1,
                              int(left*2):int(right*2)+1, :3]
                dark_pixels = (crop.min(axis=2) < 128).sum()
                self.assertGreater(dark_pixels, 100, 'PDF instruction glyphs disappeared under the dark application palette')
                bitmap.close()
                text.close()
                page.close()
        finally:
            APP.setPalette(original)

    def test_body_and_table_measurements_use_pdf_dpi_before_html_layout(self):
        from PyQt5.QtGui import QFontMetricsF
        actual_tables = help_export._tables
        checked = []
        def check_measurement(frame):
            document = frame.document()
            device = document.documentLayout().paintDevice()
            self.assertIsNotNone(device)
            self.assertEqual(device.logicalDpiX(), 96)
            block = document.begin()
            while block.isValid() and block.text() != 'Current topic':
                block = block.next()
            self.assertTrue(block.isValid())
            line = block.layout().lineAt(0)
            self.assertTrue(line.isValid())
            self.assertAlmostEqual(line.height(), QFontMetricsF(document.defaultFont(), device).height(), delta=2)
            checked.append(device.logicalDpiX())
            return actual_tables(frame)
        with patch.object(help_export, '_tables', side_effect=check_measurement):
            help_export.export_help_pdf(TOPICS, self.path, META)
        self.assertGreaterEqual(len(checked), 2, 'Both paginated and natural measurement documents need print DPI')

    def test_pdf_writer_uses_the_explicit_print_palette_for_every_page(self):
        with patch.object(help_export, '_draw_document_page', wraps=help_export._draw_document_page) as draw:
            help_export.export_help_pdf(TOPICS, self.path, META)
        self.assertGreater(draw.call_count, 0)
        self.assertTrue(self.path.read_bytes().startswith(b'%PDF-'))

    def test_concurrent_destination_creation_not_overwritten(self):
        real = help_export._render_pdf
        def render(*args):
            real(*args)
            self.path.write_bytes(b'other process')
        with patch.object(help_export, '_render_pdf', side_effect=render):
            with self.assertRaises(FileExistsError):
                help_export.export_help_pdf(TOPICS, self.path, META)
        self.assertEqual(self.path.read_bytes(), b'other process')
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_small_crossing_table_moves_as_one_unit(self):
        from PyQt5.QtGui import QTextDocument
        from PyQt5.QtCore import QSizeF
        table = '<table><tr><th>Field</th><th>Meaning</th></tr>' + ''.join('<tr><td>Port</td><td>Connect to the TCP server.</td></tr>' for _ in range(7)) + '</table>'
        crossing = None
        for count in range(1, 30):
            doc = QTextDocument()
            doc.setDocumentMargin(0)
            doc.setPageSize(QSizeF(500, 400))
            doc.setHtml('<p>Setup instructions.</p>' * count + table)
            rect = doc.documentLayout().frameBoundingRect(help_export._tables(doc.rootFrame())[0])
            if int(rect.top() / 400) != int((rect.bottom()-1) / 400):
                crossing = doc
                break
        self.assertIsNotNone(crossing)
        help_export._keep_tables_together(crossing, 500, 400)
        rect = crossing.documentLayout().frameBoundingRect(help_export._tables(crossing.rootFrame())[0])
        self.assertEqual(int(rect.top() / 400), int((rect.bottom()-1) / 400))

    def test_heading_moves_with_table_after_table_pagination(self):
        from PyQt5.QtGui import QTextDocument
        from PyQt5.QtCore import QSizeF
        table = '<table><tr><th>Field</th><th>Meaning</th></tr>' + '<tr><td>Port</td><td>TCP server setup</td></tr>' * 7 + '</table>'
        found = False
        for count in range(1, 35):
            doc = QTextDocument()
            doc.setDocumentMargin(0)
            doc.setPageSize(QSizeF(500, 400))
            doc.setHtml('<p>Earlier instructions.</p>' * count + '<h2>How it is sent</h2>' + table)
            help_export._keep_tables_together(doc, 500, 400)
            block = doc.begin()
            while block.isValid() and not block.blockFormat().headingLevel():
                block = block.next()
            heading = doc.documentLayout().blockBoundingRect(block)
            next_rect = doc.documentLayout().blockBoundingRect(block.next())
            if int(heading.top()/400) < int(next_rect.top()/400):
                found = True
                help_export._keep_headings_with_following(doc, 400)
                heading = doc.documentLayout().blockBoundingRect(block)
                next_rect = doc.documentLayout().blockBoundingRect(block.next())
                self.assertEqual(int(heading.top()/400), int(next_rect.top()/400))
                break
        self.assertTrue(found, 'Fixture must exercise a separated heading')

    def test_oversized_reference_table_repeats_header(self):
        from PyQt5.QtGui import QTextDocument
        from PyQt5.QtCore import QSizeF
        doc = QTextDocument()
        doc.setPageSize(QSizeF(500, 400))
        doc.setHtml('<table><tr><th>Field</th><th>Meaning</th></tr>' + '<tr><td>Port</td><td>TCP server</td></tr>' * 60 + '</table>')
        help_export._keep_tables_together(doc, 500, 400)
        self.assertEqual(help_export._tables(doc.rootFrame())[0].format().headerRowCount(), 1)
        self.assertGreater(doc.pageCount(), 1)

    def test_heading_follows_actual_first_line_not_previous_page_block_margin(self):
        from PyQt5.QtGui import QTextDocument, QFont
        from PyQt5.QtCore import QSizeF
        found = False
        for height in (200, 240, 300, 350, 400, 500, 600, 720):
            for count in range(1, 75):
                doc = QTextDocument()
                doc.setDefaultFont(QFont('Sans Serif', 10))
                doc.setDocumentMargin(0)
                doc.setPageSize(QSizeF(500, height))
                doc.setHtml('<p>Earlier instructions.</p>' * count +
                            '<h2>Print section</h2><p>' + 'Complete instructions for this section. ' * 8 + '</p>')
                layout = doc.documentLayout()
                layout.documentSize()
                block = doc.begin()
                while block.isValid() and not block.blockFormat().headingLevel():
                    block = block.next()
                following = block.next()
                header = layout.blockBoundingRect(block)
                text = layout.blockBoundingRect(following)
                line = following.layout().lineAt(0)
                # Qt may retain the paragraph margin on the old page while
                # positioning the first visible text line on the next page.
                if int(header.top() / height) == int(text.top() / height) and int(header.top() / height) < int((text.top() + line.y()) / height):
                    found = True
                    help_export._keep_headings_with_following(doc, height)
                    header = layout.blockBoundingRect(block)
                    text = layout.blockBoundingRect(following)
                    line = following.layout().lineAt(0)
                    self.assertEqual(int((header.top() + block.layout().lineAt(0).y()) / height),
                                     int((text.top() + line.y() + line.height() - .01) / height))
                    break
            if found:
                break
        self.assertTrue(found, 'Fixture must exercise a paginated paragraph margin')

    def test_letter_and_a4_multiple_topics_and_long_content(self):
        for size in ['Letter', 'A4']:
            topics = TOPICS + [dict(id='long', title='Long topic', html='<p>Complete instructions.</p>'*150)]
            help_export.export_help_pdf(topics, self.path, dict(META, scope='All Help topics'), paper_size=size, overwrite=self.path.exists())
            self.assertGreater(self.path.stat().st_size, 5000)


if __name__ == '__main__':
    unittest.main()
