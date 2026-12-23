"""A Group Message reply needs text above the quoted original. Real dialog; radio,
server and database are replaced, so nothing is ever sent or saved."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from contextlib import contextmanager
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PyQt5 import QtWidgets
APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
APP.setQuitOnLastWindowClosed(False)

import group_message
import netguard
from constants import INTERNET_RIG

QUOTE = "\n\n----------\nOriginal message, long enough to pass on its own"
SENT_QUOTE = "||||----------||Original message, long enough to pass on its own"
EMPTY = "Please enter a reply above the quoted message"
# (rig, delivery, Split Mode)
MODES = [(rig, delivery, split) for split in (True, False)
         for rig, delivery in (("TESTRIG", "Maximum Reach"), ("TESTRIG", "Limited Reach"),
                               (INTERNET_RIG, "Maximum Reach"))]


class Manager:
    def get_all_connectors(self, **_kwargs):
        return []


@contextmanager
def no_database(*_args, **_kwargs):
    class Cursor:
        def execute(self, *_a): return self
        def fetchall(self): return []
        def fetchone(self): return None
    yield Cursor()


class GroupMessageReplyTests(unittest.TestCase):
    def setUp(self):
        self.errors, self.sent, self.saved = [], [], []
        dialog = group_message.GroupMessageDialog
        for target, name, value in [
            (group_message, "db_connect", no_database),
            (group_message, "show_error", lambda _w, text: self.errors.append(text)),
            (group_message, "show_info", lambda *_a: None),
            (group_message, "get_internet_user_settings", lambda: ("W0TST", "EM83", "GA")),
            (group_message, "submit_to_commsrvr", lambda _w, _f, _c, data, *_a, **_k: self.sent.append(data)),
            (netguard, "is_network_enabled", lambda: True),
            (dialog, "_connected_client", lambda *_a: object()),
            (dialog, "_begin_rf_transmit", lambda d, _c: self.sent.append(d._pending_message)),
            (dialog, "_save_to_database", lambda _d, data, *_a: self.saved.append(data["message"])),
        ]:
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def dialog(self, mode, body, saved=False):
        rig, delivery, split = mode
        dlg = group_message.GroupMessageDialog(None, Manager(), internet_available=False)
        self.addCleanup(dlg.deleteLater)
        if saved:
            dlg.set_saved_context("@TEST", body.replace("\n", "||"))
        else:
            dlg.set_group_reply_context("@TEST", body)
        for combo, text in ((dlg.rig_combo, rig), (dlg.delivery_combo, delivery)):
            if combo.findText(text) < 0:
                combo.addItem(text)
            combo.setCurrentText(text)
        dlg.callsign = "W0TST"
        dlg.editor.split_check.setChecked(split)
        return dlg

    def send(self, dlg, action):
        self.errors.clear(), self.sent.clear(), self.saved.clear()
        getattr(dlg, action)()
        return self.sent + self.saved

    def type_reply(self, dlg, text):
        """Type at the top of the first field shown, as the operator does."""
        edit = dlg.editor.visible_fields()[0][1]
        cursor = edit.textCursor()
        cursor.setPosition(0)
        cursor.insertText(text)

    def each(self):
        for mode in MODES:
            for action in ("_transmit", "_save_only"):
                with self.subTest(mode=mode, action=action):
                    yield mode, action

    def test_quote_without_a_reply_is_refused(self):
        for mode, action in self.each():
            for typed in ("", "   ", "\n \n"):
                dlg = self.dialog(mode, QUOTE)
                self.type_reply(dlg, typed)
                before = dlg.editor.oti_edit.toPlainText()
                self.assertEqual(self.send(dlg, action), [])
                self.assertEqual(len(self.errors), 1)
                self.assertEqual(dlg.editor.oti_edit.toPlainText(), before)
                if not mode[2] or mode[0] == INTERNET_RIG:   # the quote is in the first field shown
                    self.assertEqual(self.errors, [EMPTY])

    def test_reply_below_the_minimum_is_refused(self):
        for mode, action in self.each():
            dlg = self.dialog(mode, QUOTE)
            self.type_reply(dlg, "abc")
            self.assertEqual(self.send(dlg, action), [])
            self.assertIn("too short", self.errors[0])

    def test_valid_reply_keeps_the_quote(self):
        for mode, action in self.each():
            dlg = self.dialog(mode, QUOTE)
            self.type_reply(dlg, "Yes, copy\nall")
            out = self.send(dlg, action)
            self.assertEqual((self.errors, len(out)), ([], 1))
            self.assertIn("Yes, copy||all", out[0])
            radio_only = mode[2] and mode[0] != INTERNET_RIG and (action == "_transmit" or mode[1] == "Limited Reach")
            self.assertEqual(SENT_QUOTE in out[0], not radio_only)   # with Split Mode, radio text has no quote

    def test_rewritten_internet_text_needs_a_reply_too(self):
        dlg = self.dialog(("TESTRIG", "Maximum Reach", True), QUOTE)
        dlg.editor.ota_edit.setPlainText("A valid reply")
        dlg.editor.oti_edit.setPlainText(QUOTE)
        self.assertEqual(self.send(dlg, "_transmit"), [])
        self.assertEqual(self.errors, [EMPTY])

    def test_saved_reply(self):
        mode = (INTERNET_RIG, "Maximum Reach", True)
        self.assertEqual(self.send(self.dialog(mode, QUOTE.strip(), saved=True), "_transmit"), [])
        self.assertEqual(self.errors, [EMPTY])
        self.assertEqual(len(self.send(self.dialog(mode, "Valid reply" + QUOTE, saved=True), "_transmit")), 1)

    def test_removing_the_quote_leaves_an_ordinary_message(self):
        dlg = self.dialog((INTERNET_RIG, "Maximum Reach", True), QUOTE)
        dlg.editor.oti_edit.setPlainText("Four")
        self.assertEqual(len(self.send(dlg, "_transmit")), 1)

    def test_ordinary_messages_with_dashes_are_unaffected(self):
        for mode, action in self.each():
            dlg = self.dialog(mode, "")
            self.type_reply(dlg, "---------- net notes")
            self.assertEqual(len(self.send(dlg, action)), 1)
            self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
