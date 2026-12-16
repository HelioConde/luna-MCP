import tempfile
import unittest
from unittest.mock import patch
from luna_history import open_history, record, recent, stopped, set_stop, clear_stop, instance_lock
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
