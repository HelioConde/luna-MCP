import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import luna_update_resume as handoff
import luna_update_audit as audit
import luna_workspace as workspace
import luna_launcher
import luna_dashboard
from luna_history import set_stop, clear_stop, request_update_pause, clear_update_pause


CFG = {"repository": "HelioConde/luna-control",
       "allowed_author": "HelioConde",
       "allowed_author_id": workspace.OWNER_ID}


class UpdateWorkspaceResumeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.state.mkdir()
        self.scope = self.base / "approved"
        self.scope.mkdir()

    def test_single_use_ticket_matches_scope(self):
        token = handoff.prepare(self.state, self.scope, now=2000)
        self.assertEqual(handoff.peek_token(self.state, now=2010), token)
        self.assertEqual(handoff.consume(self.state, token, now=2011), self.scope.resolve())
        self.assertIsNone(handoff.consume(self.state, token, now=2012))
        self.assertFalse(handoff.marker(self.state).exists())

    def test_wrong_token_cannot_recover_or_replay(self):
        token = handoff.prepare(self.state, self.scope, now=2000)
        self.assertIsNone(handoff.consume(self.state, "0" * 32, now=2001))
        self.assertIsNone(handoff.consume(self.state, token, now=2002))

    def test_ticket_expires_and_scope_is_revalidated(self):
        token = handoff.prepare(self.state, self.scope, now=2000)
        self.assertIsNone(handoff.peek_token(self.state, now=2121))
        self.assertIsNone(handoff.consume(self.state, token, now=2121))
        token = handoff.prepare(self.state, self.scope, now=3000)
        self.scope.rmdir()
        self.assertIsNone(handoff.consume(self.state, token, now=3001))

    def test_emergency_stop_and_maintenance_block(self):
        token = handoff.prepare(self.state, self.scope)
        set_stop(self.state)
        self.assertIsNone(handoff.peek_token(self.state))
        self.assertIsNone(handoff.consume(self.state, token))
        clear_stop(self.state)
        request_update_pause(self.state)
        with self.assertRaises(workspace.WorkspaceError):
            handoff.prepare(self.state, self.scope)
        clear_update_pause(self.state)

    def test_dashboard_successful_update_creates_ticket(self):
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.update_workspace_root = str(self.scope)
        dashboard.resume_worker = True
        dashboard.update_target = "b" * 40
        dashboard.update_phase = "apply"
        dashboard.exit_code = 0
        dashboard.update_text = Mock()
        dashboard.root = Mock()
        with patch.object(luna_dashboard, "STATE", self.state), (
            patch.object(luna_dashboard, "auto_enabled", return_value=True)
        ), patch.object(luna_dashboard, "stopped", return_value=False):
            dashboard.finish_update("Atualizada", restart=True)
        self.assertEqual(dashboard.exit_code, 76)
        self.assertTrue(handoff.peek_token(self.state))
        self.assertEqual(audit.read(self.state)["result"], "handoff_prepared")
        dashboard.root.destroy.assert_called_once()
        self.assertIsNone(dashboard.update_workspace_root)

    def test_dashboard_manual_stop_revokes_ticket(self):
        token = handoff.prepare(self.state, self.scope)
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.update_workspace_root = str(self.scope)
        dashboard.worker = None
        dashboard.capture = None
        with patch.object(luna_dashboard, "STATE", self.state):
            dashboard.stop()
        self.assertIsNone(handoff.peek_token(self.state))
        self.assertIsNone(dashboard.update_workspace_root)
        self.assertTrue((self.state / "STOP").exists())
        self.assertIsNone(handoff.consume(self.state, token))

    def test_supervisor_passes_ticket_only_after_successful_update(self):
        token = handoff.prepare(self.state, self.scope)
        with patch.object(luna_launcher, "STATE", self.state), patch.object(
                luna_launcher.subprocess, "call", side_effect=[76, 0]) as run:
            self.assertEqual(luna_launcher.main(), 0)
        first_args = run.call_args_list[0].args[0]
        second_args = run.call_args_list[1].args[0]
        self.assertNotIn("--resume-workspace", first_args)
        self.assertEqual(second_args[-2:], ["--resume-workspace", token])

    def test_launcher_manual_exit_never_grants_ticket(self):
        handoff.prepare(self.state, self.scope)
        with patch.object(luna_launcher, "STATE", self.state), patch.object(
                luna_launcher.subprocess, "call", side_effect=[0]) as run:
            self.assertEqual(luna_launcher.main(), 0)
        self.assertEqual(run.call_count, 1)
        self.assertNotIn("--resume-bridge", run.call_args_list[0].args[0])

    def test_restores_fresh_session_with_new_worker_after_supervised_restart(self):
        token = handoff.prepare(self.state, self.scope)
        root = handoff.consume(self.state, token)
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.worker = None
        dashboard.update_phase = None
        dashboard.workspace_var = Mock()
        dashboard.update_text = Mock()
        dashboard.start = Mock(side_effect=lambda: setattr(
            dashboard, "worker", SimpleNamespace(pid=os.getpid(), poll=lambda: None)))
        with patch.object(luna_dashboard, "STATE", self.state), (
            patch.object(luna_dashboard, "auto_enabled", return_value=True)
        ), patch.object(luna_dashboard, "load_config", return_value=CFG):
            dashboard.start_after_update(root)
        dashboard.workspace_var.set.assert_called_with(True)
        dashboard.update_text.set.assert_called_with(
            "Atualizada | acesso ampliado restaurado automaticamente")
        self.assertEqual(audit.read(self.state)["result"], "restored")
        self.assertIsNotNone(workspace.active(self.state, os.getpid()))
        self.assertEqual(workspace.active(self.state, os.getpid())["root"], str(self.scope.resolve()))
        self.assertIsNone(handoff.consume(self.state, token))


    def test_failed_restore_verification_revokes_session(self):
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.worker = None
        dashboard.update_phase = None
        dashboard.workspace_var = Mock()
        dashboard.update_text = Mock()
        dashboard.start = Mock(side_effect=lambda: setattr(
            dashboard, "worker", SimpleNamespace(pid=os.getpid(), poll=lambda: None)))
        with patch.object(luna_dashboard, "STATE", self.state), (
            patch.object(luna_dashboard, "auto_enabled", return_value=True)
        ), patch.object(luna_dashboard, "load_config", return_value=CFG), (
            patch.object(luna_dashboard.workspace, "active", return_value=None)
        ):
            dashboard.start_after_update(self.scope.resolve())
        dashboard.workspace_var.set.assert_called_with(False)
        dashboard.update_text.set.assert_called_with(
            "Atualizada; acesso ampliado precisa ser autorizado novamente")
        self.assertFalse(workspace.marker(self.state).exists())
        self.assertEqual(audit.read(self.state)["result"], "reauthorization_required")

    def test_missing_handoff_after_update_requires_fresh_approval(self):
        audit.write(self.state, "handoff_prepared")
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.worker = None
        dashboard.update_phase = None
        dashboard.update_text = Mock()
        dashboard.start = Mock()
        with patch.object(luna_dashboard, "STATE", self.state):
            dashboard.start_after_update(None)
        self.assertEqual(audit.read(self.state)["result"], "reauthorization_required")
        dashboard.update_text.set.assert_called_with(
            "Atualizada; acesso ampliado precisa ser autorizado novamente")

    def test_update_without_prior_access_reports_no_handoff(self):
        dashboard = luna_dashboard.Dashboard.__new__(luna_dashboard.Dashboard)
        dashboard.update_workspace_root = None
        dashboard.resume_worker = True
        dashboard.update_target = "c" * 40
        dashboard.update_phase = "apply"
        dashboard.exit_code = 0
        dashboard.update_text = Mock()
        dashboard.root = Mock()
        with patch.object(luna_dashboard, "STATE", self.state), (
            patch.object(luna_dashboard, "auto_enabled", return_value=True)
        ), patch.object(luna_dashboard, "stopped", return_value=False):
            dashboard.finish_update("Atualizada", restart=True)
        self.assertEqual(audit.read(self.state)["result"], "no_handoff")


if __name__ == "__main__":
    unittest.main()
