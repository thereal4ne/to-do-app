import unittest
from datetime import datetime
from unittest.mock import patch

from app import app


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self.result = None
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, params=None):
        query = " ".join(query.lower().split())
        params = params or ()
        if query.startswith("select 1"):
            self.result = (1,)
        elif query.startswith("insert into users"):
            username, password_hash = params
            if any(user["username"] == username for user in self.db.users.values()):
                from psycopg2 import IntegrityError
                raise IntegrityError("duplicate username")
            user = {"id": self.db.next_user, "username": username, "password_hash": password_hash}
            self.db.users[self.db.next_user] = user
            self.db.next_user += 1
            self.result = dict(user)
        elif query.startswith("select id, username, password_hash from users"):
            self.result = next((dict(user) for user in self.db.users.values() if user["username"] == params[0]), None)
        elif query.startswith("insert into notes"):
            user_id, title, tag = params
            note = {"id": self.db.next_note, "user_id": user_id, "title": title, "tag": tag,
                    "created_at": datetime(2024, 1, 1)}
            self.db.notes[self.db.next_note] = note
            self.db.next_note += 1
            self.result = dict(note)
        elif query.startswith("select id, title, tag, created_at from notes"):
            self.result = [dict(note) for note in self.db.notes.values() if note["user_id"] == params[0]]
        elif query.startswith("delete from notes"):
            note_id, user_id = params
            self.rowcount = int(note_id in self.db.notes and self.db.notes[note_id]["user_id"] == user_id)
            if self.rowcount:
                del self.db.notes[note_id]

    def fetchone(self):
        return self.result

    def fetchall(self):
        return self.result


class FakeConnection:
    def __init__(self):
        self.users = {}
        self.notes = {}
        self.next_user = 1
        self.next_note = 1

    def cursor(self, *args, **kwargs):
        return FakeCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class QuickNotesApiTests(unittest.TestCase):
    def setUp(self):
        self.database = FakeConnection()
        self.connection_patch = patch("app.get_connection", return_value=self.database)
        self.connection_patch.start()
        self.addCleanup(self.connection_patch.stop)
        app.config.update(TESTING=True, SECRET_KEY="test-secret")
        self.client = app.test_client()

    def test_health_checks_postgres(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"status": "ok", "database": "postgresql"})

    def test_register_login_and_logout(self):
        response = self.client.post("/api/register", json={"username": "sam", "password": "secret-pass"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["user"]["username"], "sam")
        self.assertNotEqual(self.database.users[1]["password_hash"], "secret-pass")
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        self.assertEqual(self.client.post("/api/logout").status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        response = self.client.post("/api/login", json={"username": "sam", "password": "secret-pass"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/me").json["user"]["username"], "sam")

    def test_register_validation_and_duplicate_username(self):
        self.assertEqual(self.client.post("/api/register", json={"username": "", "password": "x"}).status_code, 400)
        self.client.post("/api/register", json={"username": "sam", "password": "x"})
        self.assertEqual(self.client.post("/api/register", json={"username": "sam", "password": "x"}).status_code, 409)

    def test_authenticated_note_creation_and_scoping(self):
        self.assertEqual(self.client.get("/api/notes").status_code, 401)
        self.client.post("/api/register", json={"username": "sam", "password": "secret-pass"})
        response = self.client.post("/api/notes", json={"title": "A thought", "tag": "ideas"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["note"]["title"], "A thought")
        self.assertEqual(self.client.get("/api/notes").json["notes"][0]["tag"], "ideas")
        self.assertEqual(self.client.delete("/api/notes/1").status_code, 200)


if __name__ == "__main__":
    unittest.main()
