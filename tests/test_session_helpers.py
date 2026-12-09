import os
import sys
import unittest
from types import SimpleNamespace

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from session_manager.time_helpers import minutes_to_millis, timeout_update_millis, to_iso_datetime
from session_manager.session_helpers import (
    Session,
    SessionManager,
    clean_description,
    sort_sessions,
)


class RType:
    def __init__(self, val):
        self.val = val


class FakeService:
    def __init__(self, description=None, sessions=()):
        self._inputs = {Session.DESCRIPTION_KEY: RType(description)} if description else {}
        self._sessions = list(sessions)

    def getInput(self, uuid, key):
        return self._inputs.get(key)

    def getMyOpenSessions(self):
        return self._sessions


class FakeClient:
    def __init__(self, session_uuid="current", description=None, sessions=()):
        self._uuid = session_uuid
        service = FakeService(description, sessions)
        self.sf = SimpleNamespace(getSessionService=lambda: service)

    def getSessionId(self):
        return self._uuid


class FakeSession:
    def __init__(self, id, uuid, message=None, started=0, group="mygroup"):
        self.id = RType(id)
        self.uuid = RType(uuid)
        self.message = RType(message) if message is not None else None
        self.started = RType(started)
        self.timeToLive = RType(0)
        self.timeToIdle = RType(600)
        self.userAgent = RType("OMERO.web")
        self.details = SimpleNamespace(
            group = SimpleNamespace(name=RType(group))
        )


class SessionHelpersTest(unittest.TestCase):
    def test_to_iso_datetime(self):
        self.assertEqual(to_iso_datetime(1000), "1970-01-01T00:00:01+00:00")
        self.assertIsNone(to_iso_datetime(None))

    def test_row_hides_uuid_and_shows_description(self):
        client = FakeClient(description="my description")
        row = Session(FakeSession(1, "secret-uuid")).to_row(client)
        self.assertNotIn("secret-uuid", repr(row))
        self.assertEqual(row["description"], "my description")
        self.assertEqual(row["group"], "mygroup")
        self.assertFalse(row["current"])

    def test_row_current_and_undescribed(self):
        row = Session(FakeSession(1, "abc")).to_row(FakeClient("abc"))
        self.assertTrue(row["current"])
        self.assertEqual(row["description"], "")

    def test_sort(self):
        sessions = [Session(FakeSession(i, "x", started=s)) for i, s in [(1, 1000), (2, 2000), (3, 1500)]]
        self.assertEqual([s.id for s in sort_sessions(sessions)], [2, 3, 1])
        
    def test_find_session(self):
        client = FakeClient("b", sessions=[FakeSession(1, "a"), FakeSession(2, "b")])
        manager = SessionManager(client)
        self.assertEqual(manager.find_session(2).id, 2)
        self.assertIsNone(manager.find_session(3))
        self.assertEqual(manager.find_session().id, 2)  # no id means the current session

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
