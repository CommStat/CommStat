"""RFI statuses saved by 6.2 are corrected at startup, without a server or new traffic."""
import ast
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from constants import RFI_ANSWERED, RFI_CLOSED, RFI_IN_PROCESS, RFI_NEW, RFI_REPLY, RFI_WATCHER_REPORT
from db_utils import db_connect
from rfi_status import update_rfi_statuses

DAY = "2026-12-20"


class RFIStartupUpdateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = str(Path(folder.name) / "traffic.db3")
        with db_connect(self.path) as conn:
            conn.execute(
                "CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, global_id INTEGER, datetime TEXT, "
                "msg_id TEXT, from_callsign TEXT, target TEXT, message TEXT, rfi INTEGER DEFAULT (0))")

    def add(self, gid, message, rfi, target="@TEST", msg_id="", day=DAY):
        with db_connect(self.path) as conn:
            return conn.execute(
                "INSERT INTO messages (global_id, datetime, msg_id, from_callsign, target, message, rfi) "
                "VALUES (?, ?, ?, 'W0TST', ?, ?, ?)",
                (gid, day + " 10:00:00", msg_id, target, message, rfi)).lastrowid

    def rows(self):
        with db_connect(self.path) as conn:
            return {r[0]: r[1:] for r in conn.execute("SELECT * FROM messages")}

    def update(self):
        with db_connect(self.path) as conn:
            return update_rfi_statuses(conn)

    def check(self, expected):
        """Run the update; only the expected statuses may change, and a second run changes nothing."""
        before = self.rows()
        self.update()
        after = self.rows()
        for key, row in before.items():
            self.assertEqual(after[key], row[:-1] + (expected.get(key, row[-1]),))
        self.assertEqual(self.update(), 0)
        self.assertEqual(self.rows(), after)

    def test_each_status(self):
        expected = {}
        for gid, replies, status in [
            (101, [], RFI_NEW),
            (102, ["I got this"], RFI_IN_PROCESS),
            (103, ["I got this", "Water is running in all areas"], RFI_ANSWERED),
            (104, ["Water is running in all areas", "Closed"], RFI_CLOSED),
            (105, ["Closed roads on I-75, use US-41"], RFI_ANSWERED),
            (106, ["RFI Watcher Report* All quiet"], RFI_NEW),
        ]:
            expected[self.add(gid, f"Need status {gid}", RFI_NEW)] = status
            for text in replies:
                self.add(gid + 1000, f"RFI {gid} Reply - {text}||||----------||Need status {gid}", RFI_REPLY)
        self.add(9000, "RFI Watcher Report* All quiet", RFI_WATCHER_REPORT)
        self.add(9001, "RFI 101 Reply - not RFI traffic", 0)
        self.check(expected)

    def test_reply_saved_before_its_rfi(self):
        self.add(2001, "RFI 201 Reply - Closed", RFI_REPLY)
        self.check({self.add(201, "Need status", RFI_NEW): RFI_CLOSED})

    def test_status_never_moves_back(self):
        key = self.add(301, "Need status", RFI_CLOSED)
        self.add(3001, "RFI 301 Reply - I got this", RFI_REPLY)
        self.check({key: RFI_CLOSED})

    def test_unmatched_and_ambiguous_replies_change_nothing(self):
        self.add(401, "Need status", RFI_NEW)
        self.add(4001, "RFI 999 Reply - Closed", RFI_REPLY)                    # no such RFI
        self.add(4002, "RFI 401 Reply - Closed", RFI_REPLY, target="@OTHER")   # another group
        for gid in (402, 403):                                                 # one message ID, two RFIs
            self.add(gid, f"Need status {gid}", RFI_NEW, msg_id="A12")
        self.add(4003, "RFI A12 Reply - Closed", RFI_REPLY)
        self.add(404, "Need status 404", RFI_NEW, msg_id="B34")
        self.add(4004, "RFI B34 Reply - Closed", RFI_REPLY, day="2026-12-21")  # another day
        self.check({})

    def test_failure_changes_nothing_and_a_retry_works(self):
        keys = []
        for gid in (501, 502):
            keys.append(self.add(gid, f"Need status {gid}", RFI_NEW))
            self.add(gid + 5000, f"RFI {gid} Reply - Closed", RFI_REPLY)
        with db_connect(self.path) as conn:
            conn.execute(f"CREATE TRIGGER fail BEFORE UPDATE ON messages WHEN OLD.id = {keys[1]} "
                         "BEGIN SELECT RAISE(ABORT, 'injected'); END")
        before = self.rows()
        with self.assertRaises(sqlite3.Error):
            self.update()
        self.assertEqual(self.rows(), before)
        with db_connect(self.path) as conn:
            conn.execute("DROP TRIGGER fail")
        self.check(dict.fromkeys(keys, RFI_CLOSED))

    def test_runs_before_the_main_window(self):
        tree = ast.parse((ROOT / "little_gucci.py").read_text(encoding="utf-8"))
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        lines = {ast.unparse(n.func): n.lineno for n in ast.walk(main) if isinstance(n, ast.Call)}
        self.assertLess(lines["DatabaseManager"], lines["db.update_rfi_statuses"])
        self.assertLess(lines["db.update_rfi_statuses"], lines["MainWindow"])


if __name__ == "__main__":
    unittest.main()
