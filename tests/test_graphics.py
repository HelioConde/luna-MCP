import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import luna_graphics as graphics
import luna_dashboard
import luna_wininput as native
import luna_workspace as workspace
from luna_history import set_stop, clear_stop, request_update_pause, clear_update_pause


CFG = {"repository": "HelioConde/luna-control", "allowed_author": "HelioConde",
       "allowed_author_id": workspace.OWNER_ID}


def issue(req, now=1000):
    return {"title": graphics.TITLE, "state": "open",
            "created_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            "user": {"login": "HelioConde", "id": workspace.OWNER_ID},
            "body": json.dumps(req)}


class GraphicsTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.state = Path(root.name) / "state"
        self.state.mkdir()
        self.pid = os.getpid()
        with patch.object(graphics.native, "supported", return_value=True):
            self.session = graphics.grant(self.state, CFG, self.pid, now=1000)

    def req(self, action, **fields):
        return {"v": 1, "action": action, "session": self.session["id"], **fields}

    def test_grant_needs_local_windows_and_private_identity(self):
        with patch.object(graphics.native, "supported", return_value=False):
            with self.assertRaises(graphics.GraphicsError):
                graphics.grant(self.state, CFG, self.pid)
        wrong = dict(CFG, allowed_author_id=0)
        with patch.object(graphics.native, "supported", return_value=True):
            with self.assertRaises(graphics.GraphicsError):
                graphics.grant(self.state, wrong, self.pid)

    def test_full_desktop_including_negative_multimonitor_coordinates(self):
        req = self.req("graphics_click", x=-320, y=200)
        self.assertEqual(graphics.parse_issue(issue(req), CFG, workspace.REPO_ID), req)
        req2 = self.req("graphics_move", x=30000, y=-600)
        self.assertEqual(graphics.parse_issue(issue(req2), CFG, workspace.REPO_ID), req2)
        for bad in [
            self.req("graphics_click", x=True, y=2),
            self.req("graphics_click", x=40000, y=2),
            self.req("graphics_click", x=2.5, y=2),
            self.req("graphics_click", x=2, y=1, cmd="powershell"),
        ]:
            self.assertIsNone(graphics.parse_issue(issue(bad), CFG, workspace.REPO_ID))

    def test_reject_untrusted_request_or_any_unlisted_operation(self):
        req = self.req("graphics_click", x=20, y=30)
        self.assertIsNone(graphics.parse_issue(issue(req), CFG, 0))
        changed = issue(req)
        changed["user"]["id"] = 0
        self.assertIsNone(graphics.parse_issue(changed, CFG, workspace.REPO_ID))
        self.assertIsNone(graphics.parse_issue(issue(self.req("graphics_screenshot")),
                                               CFG, workspace.REPO_ID))
        self.assertIsNone(graphics.parse_issue(issue(self.req("graphics_key", key="windows")),
                                               CFG, workspace.REPO_ID))
        self.assertIsNotNone(graphics.parse_issue(issue(self.req("graphics_key", key="enter")),
                                                  CFG, workspace.REPO_ID))
        self.assertIsNone(graphics.parse_issue(issue(self.req("graphics_type", text="a\nb")),
                                               CFG, workspace.REPO_ID))

    def test_grant_expires_and_can_be_revoked_without_workspace(self):
        with patch.object(workspace, "panel_alive", return_value=True):
            self.assertIsNotNone(graphics.active(self.state, self.pid, now=1001))
            self.assertIsNone(graphics.active(self.state, self.pid, now=1300))
            self.assertIsNone(graphics.active(self.state, self.pid + 1, now=1001))
            graphics.revoke(self.state)
            self.assertIsNone(graphics.active(self.state, self.pid, now=1001))

    def test_stop_and_maintenance_fail_closed(self):
        with patch.object(workspace, "panel_alive", return_value=True):
            set_stop(self.state)
            self.assertIsNone(graphics.active(self.state, self.pid, now=1001))
            clear_stop(self.state)
            request_update_pause(self.state)
            self.assertIsNone(graphics.active(self.state, self.pid, now=1001))
            clear_update_pause(self.state)

    def test_active_session_and_screen_coordinates_do_not_grant_file_access(self):
        self.assertFalse(workspace.marker(self.state).exists())
        self.assertNotIn("root", json.loads(graphics.marker(self.state).read_text()))
        self.assertNotIn("exe", json.loads(graphics.marker(self.state).read_text()))

    def test_user_authorized_commands_only_until_cancelled(self):
        req = self.req("graphics_click", x=10, y=20)
        with patch.object(graphics.time, "time", return_value=1001), (
            patch.object(workspace, "panel_alive", return_value=True)
        ), patch.object(graphics.native, "execute", return_value={"ok": True}) as execute:
            report = graphics.run(req, self.state, self.pid, issue(req, now=1001))
            self.assertTrue(report["ok"])
            self.assertEqual(execute.call_args.args[0], "graphics_click")
            graphics.revoke(self.state)
            with self.assertRaises(graphics.GraphicsError):
                graphics.run(req, self.state, self.pid, issue(req, now=1001))

    def test_session_returns_whole_screen_and_approved_operations(self):
        req = {"v": 1, "action": "graphics_session"}
        desktop = {"x": -1280, "y": 0, "width": 3200, "height": 1080}
        with patch.object(graphics.time, "time", return_value=1001), (
            patch.object(workspace, "panel_alive", return_value=True)
        ), patch.object(graphics.native, "bounds", return_value=desktop):
            report = graphics.run(req, self.state, self.pid, issue(req, now=1001))
        self.assertEqual(report["scope"], "whole_desktop")
        self.assertEqual(report["desktop_bounds"], desktop)
        self.assertIn("graphics_key", report["actions"])

    def test_desktop_coordinates_and_every_foreground_window(self):
        expected = {"x": -1280, "y": -100, "width": 3200, "height": 1200}
        with patch.object(native, "bounds", return_value=expected):
            self.assertEqual(native.target_point(-1000, 0), (-1000, 0))
            self.assertEqual(native.target_point(1919, 1099), (1919, 1099))
            with self.assertRaises(native.InputError):
                native.target_point(1920, 0)
            with self.assertRaises(native.InputError):
                native.target_point(-1281, 0)
        user = SimpleNamespace(SetCursorPos=Mock(return_value=True),
                               GetForegroundWindow=Mock(return_value=101))
        with patch.object(native, "_api", return_value=(user, None)), (
             patch.object(native, "bounds", return_value=expected)
        ), patch.object(native, "_send_input") as send:
            self.assertTrue(native.execute("graphics_click", x=-1000, y=200)["ok"])
            send.assert_called_once_with("click", None)
            self.assertEqual(user.SetCursorPos.call_args.args, (-1000, 200))
            self.assertEqual(native.execute("graphics_type", text="ok")["characters"], 2)
            self.assertEqual(native.execute("graphics_key", key="enter")["key"], "enter")
            with self.assertRaises(native.InputError):
                native.execute("graphics_key", key="ctrl_alt_del")
            with self.assertRaises(native.InputError):
                native.execute("graphics_type", text="x", guard=lambda: False)


    def test_automatic_update_never_restores_graphics_permission(self):
        from unittest.mock import Mock
        with patch.object(graphics.native, "supported", return_value=True):
            graphics.grant(self.state, CFG, self.pid)
        self.assertTrue(graphics.marker(self.state).exists())
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.resume_worker = False
        dashboard.update_workspace_root = None
        dashboard.update_target = "a" * 40
        dashboard.update_phase = "apply"
        dashboard.update_text = Mock()
        dashboard.root = Mock()
        dashboard.exit_code = 0
        with patch.object(luna_dashboard, "STATE", self.state):
            dashboard.finish_update("Atualizada", restart=True)
        self.assertFalse(graphics.marker(self.state).exists())
        dashboard.root.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
