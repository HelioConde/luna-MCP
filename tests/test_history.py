import tempfile
import json
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch
from luna_history import open_history, record, recent, stopped, set_stop, clear_stop, instance_lock, read_health, write_health, read_latest_health
from luna_bridge import execute
from luna_tools import capabilities

class HistoryTests(unittest.TestCase):
    def test_stop_persists(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(stopped(root))
            set_stop(root)
            self.assertTrue(stopped(root))
            clear_stop(root)
            self.assertFalse(stopped(root))

    def test_stop_blocks_even_preapproved(self):
        with tempfile.TemporaryDirectory() as root:
            set_stop(root)
            with patch("luna_bridge.subprocess.Popen") as popen:
                result = execute({"action":"open_app","app":"editor"}, {"apps":{"editor":"editor.exe"},"unattended_apps":["editor"]}, True, root)
                self.assertIn("Parada", result)
                popen.assert_not_called()

    def test_stop_after_prompt(self):
        with tempfile.TemporaryDirectory() as root:
            def approval(_):
                set_stop(root)
                return True
            with patch("luna_bridge.executable", return_value="editor.exe"), patch("luna_bridge.approve", side_effect=approval), patch("luna_bridge.subprocess.Popen") as popen:
                result = execute({"action":"open_app","app":"editor"}, {"apps":{"editor":"editor.exe"}}, False, root)
                self.assertIn("Parada", result)
                popen.assert_not_called()

    def test_history_stages(self):
        with tempfile.TemporaryDirectory() as root:
            db = open_history(root)
            try:
                record(db, 1, 2, 3, "status", "claimed")
                record(db, 1, 2, 3, "status", "reported")
                rows = recent(root)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0][1:], (3, "status", "reported"))
            finally:
                db.close()

    def test_history_missing(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(recent(root), [])

    def test_latest_health_without_file_offer(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(read_latest_health(root), "unknown")
            write_health(root, "connected")
            self.assertEqual(read_latest_health(root), "connected")
            path = Path(root) / "health.json"
            path.write_text(json.dumps({"pid": 0, "stage": "connected",
                                        "updated": datetime.now(timezone.utc).isoformat()}), encoding="utf-8")
            self.assertEqual(read_latest_health(root), "unknown")

    def test_health_roundtrip_and_wrong_pid(self):
        with tempfile.TemporaryDirectory() as root:
            for stage in ("connected", "error", "stopped"):
                write_health(root, stage)
                self.assertEqual(read_health(root, os.getpid()), stage)
                self.assertEqual(read_health(root, os.getpid() + 1), "unknown")

    def test_health_rejects_malformed_metadata(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "health.json"
            valid = {"pid": os.getpid(), "stage": "connected",
                     "updated": datetime.now(timezone.utc).isoformat()}
            for data in ([], None, {}, dict(valid, pid=float(os.getpid())),
                         dict(valid, updated="invalid"),
                         dict(valid, updated="2026-01-01T00:00:00"),
                         dict(valid, stage="unexpected")):
                with self.subTest(data=data):
                    path.write_text(json.dumps(data), encoding="utf-8")
                    self.assertEqual(read_health(root, os.getpid()), "unknown")
            path.write_text("{", encoding="utf-8")
            self.assertEqual(read_health(root, os.getpid()), "unknown")

    def test_health_rejects_stale_and_future_heartbeat(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "health.json"
            for delta in (-120, 120):
                stamp = datetime.now(timezone.utc) + timedelta(seconds=delta)
                path.write_text(json.dumps({"pid": os.getpid(), "stage": "connected",
                                            "updated": stamp.isoformat()}), encoding="utf-8")
                self.assertEqual(read_health(root, os.getpid()), "stale")

    def test_worker_lock(self):
        with tempfile.TemporaryDirectory() as root:
            with instance_lock(root):
                with self.assertRaises(RuntimeError):
                    with instance_lock(root):
                        self.fail("Lock allowed concurrent worker")
            with instance_lock(root):
                pass

    def test_chatgpt_only(self):
        self.assertNotIn("ask_openclaw", capabilities({"openclaw":{"enabled":True}}, False)["actions"])

if __name__ == "__main__":
    unittest.main()
