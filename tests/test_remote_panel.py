import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import luna_dashboard
import luna_remote_auth as remote
import luna_remote_tunnel as tunnel

URL = "https://pc.example.ts.net"


class RemotePanelTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.state = Path(root.name)
        for target, value in ((luna_dashboard, "STATE"), (remote.workspace, "panel_alive")):
            p = patch.object(target, value, self.state if value == "STATE" else Mock(return_value=True))
            p.start()
            self.addCleanup(p.stop)
        self.disable = patch.object(tunnel, "disable").start()
        self.addCleanup(patch.stopall)

    def panel(self):
        d = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        d.worker = Mock(pid=os.getpid())
        d.worker.poll.return_value = None
        d.update_phase = None
        d.remote_proc = None
        d.remote_var = Mock()
        d.remote_var.get.return_value = True
        return d

    def test_init_revokes_stale_state_and_disables_funnel(self):
        remote.grant(self.state, os.getpid(), URL)
        with patch.object(luna_dashboard, "tk", MagicMock()), patch.object(luna_dashboard, "ttk", MagicMock()), \
                patch.object(luna_dashboard.Dashboard, "refresh"):
            luna_dashboard.Dashboard(MagicMock())
        self.assertIsNone(remote.active(self.state))
        self.disable.assert_called()

    def test_toggle_on_grants_spawns_and_enables(self):
        d = self.panel()
        with patch.object(luna_dashboard.messagebox, "askyesno", return_value=True), \
                patch.object(tunnel, "public_url", return_value=URL), \
                patch.object(tunnel, "enable") as enable, \
                patch.object(luna_dashboard.subprocess, "Popen") as popen:
            d.toggle_remote()
        self.assertEqual(remote.active(self.state)["public_url"], URL)
        self.assertIn("luna_remote_mcp.py", " ".join(map(str, popen.call_args.args[0])))
        enable.assert_called_once_with(remote.PORT)

    def test_toggle_refuses_when_tailscale_missing(self):
        d = self.panel()
        with patch.object(luna_dashboard.messagebox, "askyesno", return_value=True), \
                patch.object(luna_dashboard.messagebox, "showerror") as err, \
                patch.object(tunnel, "public_url", side_effect=tunnel.TunnelError("Tailscale nao instalado")), \
                patch.object(luna_dashboard.subprocess, "Popen") as popen:
            d.toggle_remote()
        popen.assert_not_called()
        self.assertIsNone(remote.active(self.state))
        self.assertIn("Tailscale", err.call_args.args[1])
        d.remote_var.set.assert_called_with(False)

    def test_toggle_refuses_without_bridge(self):
        d = self.panel()
        d.worker.poll.return_value = 0
        with patch.object(luna_dashboard.messagebox, "showerror") as err, \
                patch.object(tunnel, "public_url") as url:
            d.toggle_remote()
        url.assert_not_called()
        err.assert_called_once()

    def test_enable_failure_rolls_back(self):
        d = self.panel()
        with patch.object(luna_dashboard.messagebox, "askyesno", return_value=True), \
                patch.object(luna_dashboard.messagebox, "showerror"), \
                patch.object(tunnel, "public_url", return_value=URL), \
                patch.object(tunnel, "enable", side_effect=tunnel.TunnelError("em uso")), \
                patch.object(luna_dashboard.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = None
            popen.return_value.pid = 4242
            with patch.object(luna_dashboard.subprocess, "run") as run:
                d.toggle_remote()
        self.assertIsNone(remote.active(self.state))
        self.disable.assert_called()
        if os.name == "nt":
            self.assertIn("4242", run.call_args.args[0])
        else:
            popen.return_value.terminate.assert_called()

    def test_toggle_off_stops_everything(self):
        d = self.panel()
        remote.grant(self.state, os.getpid(), URL)
        d.remote_proc = Mock()
        d.remote_proc.poll.return_value = None
        d.remote_var.get.return_value = False
        proc = d.remote_proc
        proc.pid = 4242
        with patch.object(luna_dashboard.subprocess, "run") as run:
            d.toggle_remote()
        self.assertIsNone(remote.active(self.state))
        if os.name == "nt":
            self.assertEqual(run.call_args.args[0], ["taskkill", "/T", "/F", "/PID", "4242"])
        else:
            proc.terminate.assert_called()
        self.assertIsNone(d.remote_proc)
        self.disable.assert_called()

    def test_renew_io_error_does_not_tear_down(self):
        d = self.panel()
        remote.grant(self.state, os.getpid(), URL)
        d.remote_proc = Mock()
        d.remote_proc.poll.return_value = None
        for name in ("remote_button", "remote_approve", "remote_deny", "remote_text"):
            setattr(d, name, Mock())
        with patch.object(remote, "renew", side_effect=PermissionError("in use")), \
                patch.object(luna_dashboard.Dashboard, "stop_remote") as stop_remote:
            d.refresh_remote(True)
        stop_remote.assert_not_called()

    def test_stop_and_update_call_stop_remote(self):
        d = self.panel()
        d.capture = None
        d.update_workspace_root = None
        d.graphics_var = Mock()
        d.update_text = Mock()
        d.root = Mock()
        with patch.object(luna_dashboard.Dashboard, "stop_remote") as stop_remote:
            d.stop()
            with patch.object(luna_dashboard.subprocess, "Popen"):
                d.launch_update("a" * 40)
        self.assertEqual(stop_remote.call_count, 2)

    def test_approve_and_deny_call_decide(self):
        d = self.panel()
        d.remote_shown = "r1"
        with patch.object(remote, "pending", return_value={"id": "r1"}), \
                patch.object(remote, "decide") as decide:
            d.approve_remote(True)
            d.approve_remote(False)
        self.assertEqual([c.args[1:3] for c in decide.call_args_list], [("r1", True), ("r1", False)])

    def test_approve_ignores_request_not_on_screen(self):
        d = self.panel()
        d.remote_shown = "r1"
        with patch.object(remote, "pending", return_value={"id": "r2"}), \
                patch.object(remote, "decide") as decide:
            d.approve_remote(True)
        decide.assert_not_called()


class BridgeStatusTests(unittest.TestCase):
    def test_bridge_status_reports_remote_flag(self):
        import luna_bridge
        with patch.object(luna_bridge.remote, "active", return_value={"id": "x"}):
            with tempfile.TemporaryDirectory() as root:
                result = luna_bridge.status(Path(root))
        self.assertIs(result["remote_mcp_active"], True)


if __name__ == "__main__":
    unittest.main()
