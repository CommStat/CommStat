"""A deleted 1-click preset can be installed again."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import little_gucci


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
        self.db = little_gucci.DatabaseManager.__new__(little_gucci.DatabaseManager)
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
        self.add_list("US STRATEGIC DAMS", 1)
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
        self.add_list("US STRATEGIC DAMS", 1)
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


if __name__ == "__main__":
    unittest.main()
