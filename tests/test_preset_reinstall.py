"""A deleted 1-click preset can be installed again."""
import ast
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import constants


def database_methods(*names):
    """The named DatabaseManager methods, read from little_gucci.py. Importing the
    whole app would need the map and web packages, which this test does not use."""
    tree = ast.parse((ROOT / "little_gucci.py").read_text(encoding="utf-8"))
    manager = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "DatabaseManager")
    manager.body = [n for n in manager.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(manager.body) == len(names), "DatabaseManager method missing or renamed"
    scope = dict(vars(constants), Dict=Dict, Optional=Optional)
    exec(compile(ast.Module(body=[manager], type_ignores=[]), "little_gucci.py", "exec"), scope)
    return scope["DatabaseManager"]


DatabaseManager = database_methods(
    "preset_installed", "remove_watchlist", "update_watchlist", "get_preset_delete_scope")


class PresetInstalledTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "traffic.db3")
        self.sql("CREATE TABLE qrz (id INTEGER PRIMARY KEY, type INTEGER, callsign TEXT)",
                 "CREATE TABLE watchlists (id INTEGER PRIMARY KEY, name TEXT, comment TEXT,"
                 " object_color TEXT, object_shape TEXT, preset INTEGER DEFAULT 0)",
                 "CREATE TABLE watchlistMembers (watchlist_id INTEGER, member_id INTEGER)",
                 "INSERT INTO qrz VALUES (1, 3, 'SAMPLE DAM')")
        self.db = DatabaseManager()
        self.db.db_path = self.path
        self.db._execute = self.execute

    def sql(self, *statements):
        conn = sqlite3.connect(self.path)
        for statement in statements:
            conn.execute(statement)
        conn.commit()
        conn.close()

    def execute(self, op, default=None):
        conn = sqlite3.connect(self.path)
        try:
            return op(conn.cursor(), conn)
        finally:
            conn.close()

    def add_list(self, name, preset):
        self.sql(f"INSERT INTO watchlists (id, name, preset) VALUES (9, '{name}', {preset})",
                 "INSERT INTO watchlistMembers VALUES (9, 1)")

    def test_installed_until_deleted_even_when_renamed(self):
        self.assertFalse(self.db.preset_installed(3))
        self.add_list("US STRATEGIC DAMS", 3)
        self.assertTrue(self.db.preset_installed(3))
        self.assertFalse(self.db.preset_installed(4))
        self.assertTrue(self.db.update_watchlist("US STRATEGIC DAMS", "MY DAMS"))
        self.assertTrue(self.db.preset_installed(3))
        self.assertTrue(self.db.remove_watchlist("MY DAMS"))
        self.assertFalse(self.db.preset_installed(3))

    def rows(self, query):
        return self.execute(lambda cursor, conn: cursor.execute(query).fetchall())

    def test_deleting_preset_removes_only_its_own_places(self):
        self.sql("INSERT INTO qrz VALUES (2, 3, 'DAM TWO'), (3, 1, 'N0CALL'), (4, 5, 'AIRPORT')",
                 "INSERT INTO watchlists (id, name, preset) VALUES (8, 'MY LIST', 0)",
                 "INSERT INTO watchlistMembers VALUES (8, 1), (8, 3)")
        self.add_list("US STRATEGIC DAMS", 3)
        self.sql("INSERT INTO watchlistMembers VALUES (9, 2), (9, 3), (9, 4)")
        self.assertTrue(self.db.remove_watchlist("US STRATEGIC DAMS"))
        self.assertEqual(self.rows("SELECT id FROM qrz ORDER BY id"), [(3,), (4,)])
        self.assertEqual(self.rows("SELECT * FROM watchlistMembers"), [(8, 3)])
        self.assertEqual(self.rows("SELECT name FROM watchlists"), [("MY LIST",)])

    def test_deleting_own_watchlist_keeps_every_contact(self):
        self.add_list("MY LIST", 0)
        self.assertTrue(self.db.remove_watchlist("MY LIST"))
        self.assertEqual(self.rows("SELECT id FROM qrz"), [(1,)])

    def test_preset_place_in_own_watchlist_is_not_an_install(self):
        self.add_list("MY LIST", 0)
        self.assertFalse(self.db.preset_installed(3))

    def edited_dams_preset(self, *members):
        """Two dams (1, 2) and two airports (4, 5), each with its own preset, an own
        list holding a dam, an airport and an ordinary contact (3), and the dams
        preset (list 9) edited to hold only the given members."""
        self.sql("INSERT INTO qrz VALUES (2, 3, 'DAM TWO'), (3, 1, 'N0CALL'),"
                 " (4, 5, 'AIRPORT'), (5, 5, 'AIRPORT TWO')",
                 "INSERT INTO watchlists (id, name, preset) VALUES (7, 'AIRPORTS', 5),"
                 " (8, 'MY LIST', 0), (9, 'DAMS', 3)",
                 "INSERT INTO watchlistMembers VALUES (7, 4), (7, 5), (8, 1), (8, 3), (8, 4)",
                 *(f"INSERT INTO watchlistMembers VALUES (9, {m})" for m in members))

    def test_deleting_edited_preset_removes_its_own_dataset_only(self):
        for case, members in (("mixed majority", (1, 4, 5)), ("tie", (1, 4)),
                              ("foreign only", (4, 5, 3)), ("empty", ())):
            with self.subTest(case):
                self.sql("DELETE FROM qrz WHERE id > 1", "DELETE FROM watchlists",
                         "DELETE FROM watchlistMembers",
                         "INSERT OR IGNORE INTO qrz VALUES (1, 3, 'SAMPLE DAM')")
                self.edited_dams_preset(*members)
                self.assertTrue(self.db.preset_installed(3))
                self.assertTrue(self.db.preset_installed(5))
                self.assertEqual(self.db.get_preset_delete_scope("dams"),
                                 {"preset": 3, "contacts": 2, "other_lists": ["MY LIST"]})
                self.assertTrue(self.db.remove_watchlist("DAMS"))
                self.assertEqual(self.rows("SELECT id FROM qrz ORDER BY id"), [(3,), (4,), (5,)])
                self.assertEqual(self.rows("SELECT * FROM watchlistMembers ORDER BY 1, 2"),
                                 [(7, 4), (7, 5), (8, 3), (8, 4)])
                self.assertFalse(self.db.preset_installed(3))
                self.assertTrue(self.db.preset_installed(5))

    def test_added_contact_does_not_mark_another_preset_installed(self):
        self.add_list("AIRPORTS", 5)   # its only member is a dam
        self.assertFalse(self.db.preset_installed(3))
        self.assertTrue(self.db.preset_installed(5))

    def test_unidentified_older_preset_keeps_every_contact(self):
        self.add_list("US STRATEGIC DAMS", 1)
        self.assertFalse(self.db.preset_installed(3))
        self.assertEqual(self.db.get_preset_delete_scope("US STRATEGIC DAMS"),
                         {"preset": 1, "contacts": 0, "other_lists": []})
        self.assertTrue(self.db.remove_watchlist("US STRATEGIC DAMS"))
        self.assertEqual(self.rows("SELECT id FROM qrz"), [(1,)])
        self.assertEqual(self.rows("SELECT * FROM watchlistMembers"), [])

    def test_scope_of_missing_watchlist_is_none(self):
        self.assertIsNone(self.db.get_preset_delete_scope("NO SUCH LIST"))


if __name__ == "__main__":
    unittest.main()
