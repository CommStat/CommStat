"""Synthetic Qt Help regressions; never start CommStat or load station state."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from contextlib import ExitStack
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from PyQt5 import QtCore, QtGui, QtTest, QtWidgets, sip
import help_center
from help_center import HelpWindow, show_context_help, with_context_help
from help_content import HelpCatalog


APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
APP.setQuitOnLastWindowClosed(False)


def events():
    APP.processEvents()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    APP.processEvents()


class HelpCenterTests(unittest.TestCase):
    def setUp(self):
        self.owners = []
        self.catalog = HelpCatalog.load()

    def tearDown(self):
        for owner in self.owners:
            if not sip.isdeleted(owner):
                owner.close()
                owner.deleteLater()
        events()

    def owner(self):
        owner = QtWidgets.QDialog()
        self.owners.append(owner)
        layout = QtWidgets.QVBoxLayout(owner)
        layout.addWidget(with_context_help(owner, QtWidgets.QLabel("JS8 Connectors"), "setup.js8-connectors"))
        field = QtWidgets.QLineEdit("unsaved operator notes", owner)
        layout.addWidget(field)
        owner.show()
        owner.activateWindow()
        field.setFocus()
        events()
        return owner, field

    def viewer(self):
        owner, field = self.owner()
        return owner, field, show_context_help(owner, "setup.js8-connectors")

    def test_help_button_is_named_and_routes_topic(self):
        owner, _ = self.owner()
        button = next(b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property('helpTopic') and b.text() == 'Help')
        self.assertEqual(button.text(), "Help")
        self.assertEqual(button.accessibleName(), "Help with JS8 Connectors")
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
        events()
        self.assertEqual(owner._commstat_help_window.current_topic, "setup.js8-connectors")

    def test_existing_help_button_reused_and_details_follow_current_topic(self):
        owner = QtWidgets.QDialog()
        self.owners.append(owner)
        layout = QtWidgets.QVBoxLayout(owner)
        layout.addWidget(with_context_help(owner, QtWidgets.QLabel("JS8 Connectors"), "setup.js8-connectors", add_button=False))
        button = QtWidgets.QPushButton("Help", owner)
        layout.addWidget(button)
        calls = []
        help_center.reuse_help_button(owner, button, lambda: calls.append("legacy"))
        self.assertEqual(len([b for b in owner.findChildren(QtWidgets.QAbstractButton) if b.property("helpTopic")]), 1)
        owner.show()
        button.click()
        events()
        window = owner._commstat_help_window
        self.assertTrue(window.detailed_help_button.isVisible())
        window.detailed_help_button.click()
        self.assertEqual(calls, ["legacy"])
        window.navigate("settings.themes")
        self.assertFalse(window.detailed_help_button.isVisible())
        window._show_detailed_help()
        self.assertEqual(calls, ["legacy"])
        window.navigate("setup.js8-connectors")
        self.assertTrue(window.detailed_help_button.isVisible())

    def test_f1_routes_nearest_rf_ack_context(self):
        owner, field = self.owner()
        field.setProperty("helpTopic", "setup.js8-connectors.rf-ack")
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_F1)
        events()
        self.assertEqual(owner._commstat_help_window.current_topic, "setup.js8-connectors.rf-ack")

    def test_existing_child_f1_shortcut_retains_priority(self):
        owner, field = self.owner()
        shortcut = QtWidgets.QShortcut(QtGui.QKeySequence("F1"), field)
        shortcut.setContext(QtCore.Qt.WidgetShortcut)
        calls = []
        shortcut.activated.connect(lambda: calls.append("existing"))
        events()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_F1)
        events()
        self.assertEqual(calls, ["existing"])
        self.assertIsNone(getattr(owner, "_commstat_help_window", None))

    def test_custom_widget_f1_handler_gets_first_refusal_once(self):
        class CustomField(QtWidgets.QLineEdit):
            def __init__(self, parent):
                super().__init__(parent)
                self.f1_count = 0
            def keyPressEvent(self, event):
                if event.key() == QtCore.Qt.Key_F1:
                    self.f1_count += 1
                    event.accept()
                else:
                    super().keyPressEvent(event)
        owner, _ = self.owner()
        field = CustomField(owner)
        owner.layout().addWidget(field)
        field.setFocus()
        events()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_F1)
        events()
        self.assertEqual(field.f1_count, 1)
        self.assertIsNone(getattr(owner, "_commstat_help_window", None))
        QtTest.QTest.keyClicks(field, "abc")
        self.assertEqual(field.text(), "abc")

    def test_unhandled_f1_reaches_help_after_one_widget_delivery(self):
        class CountingField(QtWidgets.QLineEdit):
            def __init__(self, parent):
                super().__init__(parent)
                self.f1_count = 0
            def keyPressEvent(self, event):
                if event.key() == QtCore.Qt.Key_F1:
                    self.f1_count += 1
                super().keyPressEvent(event)
        owner, _ = self.owner()
        field = CountingField(owner)
        owner.layout().addWidget(field)
        field.setFocus()
        events()
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_F1)
        events()
        self.assertEqual(field.f1_count, 1)
        self.assertEqual(owner._commstat_help_window.current_topic, "setup.js8-connectors")
        owner._commstat_help_window.close()
        events()
        field.setFocus()
        QtTest.QTest.keyClicks(field, "xyz")
        self.assertEqual(field.text(), "xyz")

    def test_heading_row_keeps_its_height_when_working_table_is_preferred(self):
        owner = QtWidgets.QDialog()
        self.owners.append(owner)
        layout = QtWidgets.QVBoxLayout(owner)
        title = QtWidgets.QLabel('Received messages')
        title.setFixedHeight(36)
        heading = with_context_help(owner, title, 'receive.messages')
        table = QtWidgets.QTableWidget(2, 4)
        table.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Preferred)
        layout.addWidget(heading)
        layout.addWidget(table)
        owner.resize(900, 700)
        owner.show()
        events()
        self.assertEqual(heading.height(), heading.sizeHint().height())
        self.assertGreater(table.height(), 500)

    def test_controller_reuses_per_owner_and_separates_modal_owners(self):
        owner, _ = self.owner()
        first = show_context_help(owner, "setup.js8-connectors")
        self.assertIs(first, show_context_help(owner, "settings.themes"))
        modal = QtWidgets.QDialog(owner)
        self.owners.append(modal)
        modal.setWindowModality(QtCore.Qt.WindowModal)
        modal.show()
        second = show_context_help(modal, "transmit.status-report")
        self.assertIsNot(first, second)
        self.assertIs(second.parentWidget(), modal)
        self.assertFalse(second.isModal())
        modal.accept()
        events()
        self.assertTrue(sip.isdeleted(second))
        self.assertTrue(first.isVisible())

    def test_close_reopen_and_escape_preserve_working_form(self):
        owner, field, window = self.viewer()
        window.close()
        events()
        self.assertTrue(sip.isdeleted(window))
        reopened = show_context_help(owner, "settings.themes")
        self.assertIsNot(window, reopened)
        QtTest.QTest.keyClick(reopened, QtCore.Qt.Key_Escape)
        events()
        self.assertTrue(owner.isVisible())
        self.assertEqual(field.text(), "unsaved operator notes")

    def test_immediate_reopen_survives_old_deferred_destruction(self):
        owner, _, original = self.viewer()
        original.close()
        # No processEvents/DeferredDelete until the replacement exists.
        self.assertIsNone(owner._commstat_help_window)
        replacement = show_context_help(owner, "settings.themes")
        self.assertIsNot(original, replacement)
        replacement.search.setFocus()
        events()
        self.assertTrue(sip.isdeleted(original))
        self.assertIs(owner._commstat_help_window, replacement)
        self.assertEqual(replacement.current_topic, "settings.themes")
        self.assertTrue(replacement.isVisible())
        self.assertIs(APP.focusWidget(), replacement.search)

    def test_unknown_topic_and_missing_bundle_are_friendly(self):
        owner, _ = self.owner()
        window = show_context_help(owner, "missing")
        self.assertIsNone(window.current_topic)
        self.assertIn("requested topic is unavailable", window.browser.toPlainText())
        with tempfile.TemporaryDirectory() as folder:
            unavailable = HelpWindow(owner, content_path=Path(folder) / "missing.json")
            unavailable.show()
            self.assertIsNone(unavailable.catalog)
            self.assertFalse(unavailable.export_button.isEnabled())
            self.assertIn("installed PDF manual", unavailable.browser.toPlainText())
            unavailable.close()
            events()

    def test_search_history_index_and_text_size(self):
        _, field, window = self.viewer()
        window.navigate("transmit.status-report")
        window.back_button.click()
        self.assertEqual(window.current_topic, "setup.js8-connectors")
        window.forward_button.click()
        self.assertEqual(window.current_topic, "transmit.status-report")
        window.search.setText("RF Ack")
        ids = [window.topics.item(i).data(QtCore.Qt.UserRole) for i in range(window.topics.count())]
        self.assertIn("setup.js8-connectors.rf-ack", ids)
        window.search.clear()
        window.index.setCurrentIndex(1)
        names = [window.topics.item(i).text() for i in range(window.topics.count())]
        self.assertEqual(names, sorted(names, key=str.casefold))
        size = window._text_size
        window._resize_text(1)
        self.assertGreater(window._text_size, size)
        self.assertEqual(field.text(), "unsaved operator notes")

    def test_internal_links_navigate_without_external_handler(self):
        _, _, window = self.viewer()
        window._follow_link(QtCore.QUrl("help:setup.js8-connectors.rf-ack"))
        self.assertEqual(window.current_topic, "setup.js8-connectors.rf-ack")
        self.assertIn("RF Ack", window.browser.toPlainText())

    def test_export_options_cancel_never_opens_save_or_writes(self):
        _, field, window = self.viewer()
        with patch.object(QtWidgets.QDialog, "exec_", return_value=QtWidgets.QDialog.Rejected), \
             patch.object(QtWidgets.QFileDialog, "getSaveFileName") as save, \
             patch.object(window, "export_to") as export:
            window._choose_export()
        save.assert_not_called()
        export.assert_not_called()
        self.assertEqual(field.text(), "unsaved operator notes")

    def test_save_cancel_and_overwrite_refusal_preserve_output(self):
        _, field, window = self.viewer()
        with patch.object(QtWidgets.QDialog, "exec_", return_value=QtWidgets.QDialog.Accepted), \
             patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=("", "")), \
             patch.object(window, "export_to") as export:
            window._choose_export()
        export.assert_not_called()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "existing.pdf"
            target.write_bytes(b"original content")
            with patch.object(QtWidgets.QDialog, "exec_", return_value=QtWidgets.QDialog.Accepted), \
                 patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(str(target), "")), \
                 patch.object(QtWidgets.QMessageBox, "question", return_value=QtWidgets.QMessageBox.No), \
                 patch.object(window, "export_to") as export:
                window._choose_export()
            export.assert_not_called()
            self.assertEqual(target.read_bytes(), b"original content")
        self.assertEqual(field.text(), "unsaved operator notes")

    def test_help_actions_and_pdf_export_have_no_station_or_network_side_effects(self):
        owner, field = self.owner()
        operational_modules = {"constants", "config_utils", "db_utils", "netguard", "ui_helpers"}
        before = operational_modules.intersection(sys.modules)
        with ExitStack() as guard, tempfile.TemporaryDirectory() as folder:
            guard.enter_context(patch.object(sqlite3, "connect", side_effect=AssertionError("station database opened")))
            guard.enter_context(patch.object(socket, "create_connection", side_effect=AssertionError("network opened")))
            guard.enter_context(patch.object(socket.socket, "connect", side_effect=AssertionError("network opened")))
            window = show_context_help(owner, "transmit.status-report")
            window.search.setText("rig")
            window._follow_link(QtCore.QUrl("help:settings.themes"))
            window._move_history(-1)
            window.export_to(Path(folder) / "help.pdf", include_prerequisites=True)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["help.pdf"])
            self.assertEqual(field.text(), "unsaved operator notes")
            window.close()
            events()
        self.assertEqual(before, operational_modules.intersection(sys.modules))


if __name__ == "__main__":
    unittest.main()
