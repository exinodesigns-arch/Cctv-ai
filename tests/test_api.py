import os,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path

temp=tempfile.TemporaryDirectory()
os.environ["LAB_DATA"]=temp.name
from app.main import app,connect_db
from fastapi.testclient import TestClient

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.c=TestClient(app)
        self.h={"X-Lab-Request":"1"}
        with connect_db() as db: db.execute("DELETE FROM events")
    def test_default_idle(self):
        self.assertEqual(self.c.get("/api/status").json()["mode"],"idle")
        self.assertEqual(self.c.get("/").status_code,200)
        self.assertEqual(self.c.get("/static/app.js").status_code,200)
    def test_no_mutation_without_header(self):
        self.assertEqual(self.c.post("/api/live",json={}).status_code,403)
    def test_invalid_start(self):
        self.assertEqual(self.c.post("/api/live",json={"url":"http://x"},headers=self.h).status_code,400)
        self.assertEqual(self.c.post("/api/live",json={"url":"https://x","minutes":31},headers=self.h).status_code,400)
        self.assertEqual(self.c.post("/api/history",json={"file":"../events.db"},headers=self.h).status_code,400)
    def test_history_inventory(self):
        p=Path(temp.name)/"history"/"test.mp4";p.touch()
        self.assertIn("test.mp4",self.c.get("/api/history/files").json())
        p.unlink()
    def test_date_and_camera_filter(self):
        with connect_db() as db:
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)",("a"*32,"2026-12-26T20:00:00+00:00",2,"person",.8,"history","a.jpg"))
        self.assertEqual(len(self.c.get("/api/events?day=2026-12-27&camera=2&label=person").json()),1)
        self.assertEqual(self.c.get("/api/events?day=2026-12-26").json(),[])
        self.assertEqual(self.c.get("/api/events?day=oops").status_code,400)
        self.assertEqual(self.c.post("/api/purge",json={},headers=self.h).status_code,200)
        self.assertEqual(self.c.get("/api/events").json(),[])
