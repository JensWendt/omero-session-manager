import os
import sys
import unittest
from types import SimpleNamespace

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from session_manager.time_helpers import minutes_to_millis, timeout_update_millis
from session_manager.session_helpers import (
    clean_description,
    find_session,
    session_to_row,
    sort_rows,
    to_iso_datetime,
)


class RType:
    def __init__(self, val):
        self.val = val


class FakeSession:
    def __init__(self, id, uuid, message=None, started=0, group="mygroup"):
        self.id = RType(id)
        self.uuid = RType(uuid)
        self.message = RType(message) if message is not None else None
        self.started = RType(started)
        self.userAgent = RType("OMERO.web")
        self.details = SimpleNamespace(
            group = SimpleNamespace(name=RType(group))
        )


class SessionHelpersTest(unittest.TestCase):
    def test_to_iso_datetime(self):
        self.assertEqual(to_iso_datetime(1000), "1970-01-01T00:00:01+00:00")
        self.assertIsNone(to_iso_datetime(None))

    def test_row_hides_uuid_and_shows_description(self):
        row = session_to_row(FakeSession(1, "secret-uuid"), "other", "my description")
        self.assertNotIn("secret-uuid", repr(row))
        self.assertEqual(row["description"], "my description")
        self.assertEqual(row["group"], "mygroup")
        self.assertFalse(row["current"])

    def test_row_current_and_undescribed(self):
        row = session_to_row(FakeSession(1, "abc"), "abc")
        self.assertTrue(row["current"])
        self.assertEqual(row["description"], "")

    def test_sort_rows(self):
        rows = [{"id": 1, "started": 1}, {"id": 2, "started": 3}, {"id": 3, "started": 2}]
        self.assertEqual([r["id"] for r in sort_rows(rows)], [2, 3, 1])

    def test_find_session(self):
        sessions = [FakeSession(1, "a"), FakeSession(2, "b")]
        self.assertIs(find_session(sessions, 2), sessions[1])
        self.assertIsNone(find_session(sessions, 3))

    def test_minutes_to_millis(self):
        self.assertEqual(minutes_to_millis(""), 0)
        self.assertEqual(minutes_to_millis(None), 0)
        self.assertEqual(minutes_to_millis("10"), 600000)
        self.assertEqual(minutes_to_millis(1.5), 90000)
        self.assertEqual(minutes_to_millis(-1.5), -90000)
        self.assertEqual(minutes_to_millis(0), 0)
        for bad in ("abc", "nan"):
            with self.assertRaises(ValueError):
                minutes_to_millis(bad)

    def test_timeout_update_millis(self):
        self.assertIsNone(timeout_update_millis(""))
        self.assertIsNone(timeout_update_millis(None))
        self.assertEqual(timeout_update_millis("5"), 300000)
        self.assertEqual(timeout_update_millis("0"), 0)
        for bad in ("abc", "nan"):
            with self.assertRaises(ValueError):
                timeout_update_millis(bad)

    def test_clean_description(self):
        self.assertEqual(clean_description("  hi "), "hi")
        self.assertEqual(clean_description(""), "")
        with self.assertRaises(ValueError):
            clean_description("x" * 101)
        with self.assertRaises(ValueError):
            clean_description(None)


if __name__ == "__main__":
    unittest.main()
