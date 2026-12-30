import json
import os
import tempfile
import time
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from fastapi.testclient import TestClient

from app import rtsp
from synthetic_rtsp import synthetic_server, wait_for

scratch = tempfile.TemporaryDirectory()
with patch.dict(os.environ, LAB_DATA=scratch.name):
    from app import main

EXAMPLE = Path(__file__).resolve().parents[1] / "rtsp.example.json"


class DirectTests(unittest.TestCase):
    def setUp(self):
        data = Path(scratch.name)
        self.enterContext(patch.object(main, "DATA", data))
        self.enterContext(patch.dict(os.environ, RTSP_ENABLED="1",
                                     TELEGRAM_BOT_TOKEN="", TELEGRAM_CHAT_ID=""))
        self.client = TestClient(main.app)
        self.headers = {"X-Lab-Request": "1"}
        (data / "events").mkdir(exist_ok=True)
        self.path = data / "rtsp.json"
        self.cfg = dict(json.loads(EXAMPLE.read_text()), username="test@only", password="x:/#%?")
        self.path.write_text(json.dumps(self.cfg))

    def post(self, **body):
        return self.client.post("/api/rtsp", json=body, headers=self.headers)

    def test_private_substreams_and_encoding(self):
        channels = rtsp.configured_channels(self.path)
        self.assertEqual(list(channels), [1, 2, 3, 4])
        for i, url in channels.items():
            self.assertEqual(url, f"rtsp://test%40only:x%3A%2F%23%25%3F@192.168.1.50:554/cam/realmonitor?channel={i}&subtype=1")
        self.cfg.update(paths={"3": "/specific/stream"})
        self.path.write_text(json.dumps(self.cfg))
        self.assertEqual(list(rtsp.configured_channels(self.path)), [3])

    def test_private_only(self):
        bad = [{"host": x} for x in ["example.org", "8.8.8.8", "127.0.0.1", "169.254.169.254",
                                      "192.168.1.1@other", "172.32.0.1", "::1", "0.0.0.0", None]]
        bad += [{"port": 65536}, {"port": True}, {"username": ""}, {"password": "x\n"},
                {"paths": {}}, {"paths": {"5": "/x"}}, {"paths": {"2": "//other"}},
                {"paths": {"1": "/x", "2": "/x"}}, {"paths": {"1": "rtsp://example.org"}},
                {"paths": {"1": "/x\r\nHost:test"}}]
        for change in bad:
            self.path.write_text(json.dumps(dict(self.cfg, **change)))
            with self.subTest(change=change), self.assertRaises(ValueError):
                rtsp.configured_channels(self.path)

    @patch.object(main, "start_job")
    def test_start_gates(self, start):
        self.assertEqual(self.client.post("/api/rtsp", json={"confirm": True}).status_code, 403)
        del os.environ["RTSP_ENABLED"]
        self.assertEqual(self.post(confirm=True).status_code, 403)
        os.environ["RTSP_ENABLED"] = "1"
        for value in (False, "yes", 1, None):
            self.assertEqual(self.post(confirm=value).status_code, 403)
        for opts in ({"minutes": 0}, {"minutes": 31}, {"interval": 1}, {"interval": 31},
                     {"minutes": True}, {"url": "rtsp://example.org"}):
            self.assertEqual(self.post(confirm=True, **opts).status_code, 400)
        self.path.write_text("sensitive-invalid-config")
        response = self.post(confirm=True)
        self.assertEqual(response.status_code, 400)
        self.assertNotIn("sensitive", response.text)
        self.path.unlink()
        self.assertEqual(self.post(confirm=True).status_code, 400)
        start.assert_not_called()

    def test_no_stale_or_repeat(self):
        import multiprocessing
        slot = rtsp.Slot(multiprocessing.get_context("spawn"))
        slot.publish(np.zeros((12, 20, 3), dtype=np.uint8))
        _, stamp, frame = slot.latest(0)
        self.assertEqual(frame.shape, (12,20,3))
        self.assertIsNone(slot.latest(stamp)[2])
        slot.stamp.value = time.monotonic() - 10
        self.assertEqual(slot.latest(0), ("stalled", 0, None))

    def test_session_with_four_streams_and_mock_detector(self):
        # Isolate the database even if test_api was imported first.
        db = Path(scratch.name) / "session.db"
        self.enterContext(patch.object(main, "DB", db))
        with main.connect_db() as con:
            con.execute("CREATE TABLE events(id TEXT PRIMARY KEY, stamp TEXT, camera INTEGER, "
                        "label TEXT, confidence REAL, source TEXT, image TEXT)")
        detector = Mock()
        detector.predict.return_value = [Mock(boxes=[SimpleNamespace(cls=np.array(0), conf=np.array(.88))])]
        with (synthetic_server() as server,
              patch.object(main, "configured_channels", return_value=server.urls),
              patch.object(main, "load_model", return_value=detector),
              patch.object(main, "alert") as alerts,
              patch.object(main, "urlopen", side_effect=AssertionError("No external delivery")) as network):
            try:
                self.assertEqual(self.post(confirm=True, minutes=1, interval=2).status_code, 200)
                self.assertEqual(self.post(confirm=True).status_code, 409)
                wait_for(lambda: main.status()["processed"] >= 8, timeout=24)
                status = self.client.get("/api/status").json()
                self.assertEqual(status["mode"], "rtsp")
                self.assertNotIn("127.0.0.1", str(status))
                self.assertNotIn("test@only", str(status))
                events = self.client.get("/api/events?source=rtsp").json()
                self.assertEqual(sorted(e["camera"] for e in events), [1,2,3,4])
                self.assertTrue(all(e["label"] == "person" for e in events))
                self.assertEqual(sorted(call.args[1] for call in alerts.call_args_list), [1,2,3,4])
                self.assertTrue(all(call.args[0][0].shape == (96,160,3)
                                    for call in detector.predict.call_args_list))
                network.assert_not_called()
            finally:
                self.client.post("/api/stop", json={}, headers=self.headers)
                if main.worker:
                    main.worker.join(5)
            self.assertEqual(main.status()["mode"], "idle")
            self.assertEqual(main.status()["cameras"], {})
