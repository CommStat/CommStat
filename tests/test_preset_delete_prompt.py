"""The delete prompt says what deleting a 1-click preset removes."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PyQt5 import QtWidgets

import watchlists


class DeletePromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def delete(self, scope, answer=True):
        """Click Delete on MY DAMS. Returns (prompt text or None, database, error box)."""
        db = Mock()
        db.get_all_watchlists_details.return_value = [{"name": "MY DAMS", "comment": ""}]
        db.get_watchlist_member_counts.return_value = {}
        db.get_watchlist_active_member_counts.return_value = {}
        db.get_preset_delete_scope.return_value = scope
        dialog = watchlists.WatchlistsDialog(db)
        self.addCleanup(dialog.deleteLater)
        dialog.table.selectRow(0)
        with patch.object(watchlists, "confirm", return_value=answer) as confirm, \
                patch.object(watchlists.QMessageBox, "critical") as critical:
            dialog.btn_delete.click()
        return (confirm.call_args[0][2] if confirm.called else None), db, critical

    def test_preset_prompt_names_dataset_count_and_other_lists(self):
        text, db, _ = self.delete({"preset": 3, "contacts": 58, "other_lists": ["MY LIST", "TRIP"]})
        for part in ("MY DAMS", "US Strategic Dams", "all 58 contacts", "every watchlist",
                     "MY LIST", "TRIP", "other contacts are not deleted"):
            self.assertIn(part, text)
        db.remove_watchlist.assert_called_once_with("MY DAMS")

    def test_preset_prompt_without_other_lists(self):
        text, _, _ = self.delete({"preset": 3, "contacts": 58, "other_lists": []})
        self.assertIn("US Strategic Dams", text)
        self.assertNotIn("will lose contacts", text)

    def test_unidentified_preset_prompt_says_contacts_stay(self):
        text, _, _ = self.delete({"preset": 1, "contacts": 0, "other_lists": []})
        self.assertIn("will stay in your contacts list", text)

    def test_own_list_prompt_is_unchanged(self):
        text, _, _ = self.delete({"preset": 0, "contacts": 0, "other_lists": []})
        self.assertEqual(text, "Delete watchlist 'MY DAMS'?")

    def test_cancel_deletes_nothing(self):
        _, db, _ = self.delete({"preset": 3, "contacts": 58, "other_lists": []}, answer=False)
        db.remove_watchlist.assert_not_called()

    def test_failed_lookup_deletes_nothing(self):
        text, db, critical = self.delete(None)
        self.assertIsNone(text)
        critical.assert_called_once()
        db.remove_watchlist.assert_not_called()


if __name__ == "__main__":
    unittest.main()
