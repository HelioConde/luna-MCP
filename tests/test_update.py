import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from luna_history import request_update_pause, clear_update_pause, update_paused, set_stop, instance_lock
from luna_update import check, apply, enable, disable, enabled, UpdateBlocked, local_head, ci_passed

OLD = "a" * 40
NEW = "b" * 40

class UpdateTests(unittest.TestCase):
    def test_opt_in(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(enabled(root))
            enable(root)
            self.assertTrue(enabled(root))
            disable(root)
            self.assertFalse(enabled(root))

    def test_check_current(self):
        with patch("luna_update.local_head", return_value=OLD), patch("luna_update.remote_head", return_value=OLD), patch("luna_update.ci_passed") as ci:
            self.assertEqual(check(".")["stage"], "current")
            ci.assert_not_called()

    def test_check_waits_ci(self):
        with patch("luna_update.local_head", return_value=OLD), patch("luna_update.remote_head", return_value=NEW), patch("luna_update.ci_passed", return_value=False):
            self.assertEqual(check(".")["stage"], "waiting_ci")

    def test_check_available(self):
        with patch("luna_update.local_head", return_value=OLD), patch("luna_update.remote_head", return_value=NEW), patch("luna_update.ci_passed", return_value=True):
            self.assertEqual(check(".")["target"], NEW)

    def test_origin_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("luna_update.git", side_effect=[root, "https://example.com/other.git"]):
                with self.assertRaises(UpdateBlocked):
                    local_head(root)

    def test_other_branch_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("luna_update.git", side_effect=[root, "https://github.com/HelioConde/luna-MCP.git", "dev"]):
                with self.assertRaises(UpdateBlocked):
                    local_head(root)

    def test_dirty_tree_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            def git(root, *args):
                if args[0] == "remote":
                    return "https://github.com/HelioConde/luna-MCP.git"
                if args[0] == "symbolic-ref":
                    return "main"
                if args[:2] == ("rev-parse", "--show-toplevel"):
                    return str(root)
                if args[:2] == ("rev-parse", "--git-path"):
                    return str(Path(root) / "missing")
                if args[0] == "status":
                    return " M luna_bridge.py"
                raise AssertionError(args)
            with patch("luna_update.git", side_effect=git):
                with self.assertRaises(UpdateBlocked):
                    local_head(root)

    def test_emergency_stop_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            enable(root)
            set_stop(root)
            with patch("luna_update.check") as c:
                with self.assertRaises(UpdateBlocked):
                    apply(root, root, NEW)
                c.assert_not_called()

    def test_live_worker_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            enable(root)
            with instance_lock(root):
                with patch("luna_update.check") as c:
                    with self.assertRaises(RuntimeError):
                        apply(root, root, NEW)
                    c.assert_not_called()

    def test_live_capture_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            enable(root)
            with instance_lock(Path(root) / "capture"):
                with self.assertRaises(RuntimeError):
                    apply(root, root, NEW)

    def test_disabled_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(UpdateBlocked):
                apply(root, root, NEW)

    def test_remote_changed_before_fetch_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            enable(root)
            with patch("luna_update.check", return_value={"stage":"available","current":OLD,"target":NEW}), patch("luna_update.git", side_effect=["", OLD]) as g:
                with self.assertRaises(UpdateBlocked):
                    apply(root, root, NEW)
                self.assertEqual(g.call_count, 2)

    def test_exact_fast_forward(self):
        with tempfile.TemporaryDirectory() as root:
            enable(root)
            with patch("luna_update.check", return_value={"stage":"available","current":OLD,"target":NEW}), patch("luna_update.local_head", return_value=OLD), patch("luna_update.git", side_effect=["",NEW,"","",NEW]) as g:
                result = apply(root, root, NEW)
                self.assertEqual(result, {"stage":"updated","previous":OLD,"current":NEW})
                merge = g.call_args_list[3].args
                self.assertIn("--ff-only", merge)
                self.assertEqual(merge[-1], NEW)

    def test_ci_exact_commit(self):
        import json
        run = {"head_sha":OLD,"head_branch":"main","event":"push","status":"completed","conclusion":"success"}
        with patch("luna_update.shutil.which", return_value="gh"), patch("luna_update.command", return_value=json.dumps({"workflow_runs":[run]})):
            self.assertFalse(ci_passed(".", NEW))
            self.assertTrue(ci_passed(".", OLD))

    def test_maintenance_separate_from_emergency(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(update_paused(root))
            request_update_pause(root)
            self.assertTrue(update_paused(root))
            clear_update_pause(root)
            self.assertFalse(update_paused(root))

if __name__ == "__main__":
    unittest.main()
