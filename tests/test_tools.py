import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from luna_bridge import execute, parse_issue
from luna_tools import validate_permissions, capabilities, fresh_mutation, project_status

def issue(data, uid=123):
    return {"title":"LUNA", "state":"open", "user":{"login":"owner", "id":uid},
            "body":json.dumps(data)}

class ToolsTests(unittest.TestCase):
    def test_author_id(self):
        i = issue({"v":1, "action":"status"})
        self.assertIsNone(parse_issue(i, "owner", 456))
        self.assertIsNotNone(parse_issue(i, "owner", 123))

    def test_project_path_rejected(self):
        i = issue({"v":1, "action":"project_status", "project":"../secret"})
        self.assertIsNone(parse_issue(i, "owner"))

    def test_project_alias_accepted(self):
        i = issue({"v":1, "action":"project_status", "project":"game"})
        self.assertEqual(parse_issue(i, "owner")["project"], "game")

    def test_capabilities(self):
        c = capabilities({"apps":{"editor":"secret"}, "projects":{"game":"secret"}}, True)
        self.assertEqual(c["apps"], ["editor"])
        self.assertEqual(c["projects"], ["game"])
        self.assertNotIn("secret", str(c))

    def test_invalid_preapproval(self):
        with self.assertRaises(ValueError):
            validate_permissions({"apps":{}, "unattended_apps":["editor"]})

    def test_stale_actions(self):
        now = datetime.now(timezone.utc)
        self.assertTrue(fresh_mutation({"created_at":now.isoformat()}, now))
        self.assertFalse(fresh_mutation({"created_at":(now-timedelta(minutes=16)).isoformat()}, now))
        self.assertFalse(fresh_mutation({"created_at":(now+timedelta(seconds=5)).isoformat()}, now))
        self.assertFalse(fresh_mutation({}, now))

    def test_unattended_agent_denied(self):
        with patch("luna_bridge.approve") as approve:
            result = execute({"action":"ask_openclaw","prompt":"hi"}, {"openclaw":{"enabled":True}}, True)
            self.assertIn("interativo", result)
            approve.assert_not_called()

    def test_unattended_app_not_preapproved(self):
        with patch("luna_bridge.executable", return_value="editor.exe"), patch("luna_bridge.subprocess.Popen") as popen, patch("luna_bridge.approve") as approve:
            result = execute({"action":"open_app","app":"editor"}, {"apps":{"editor":"editor.exe"}}, True)
            self.assertIn("recusou", result)
            popen.assert_not_called()
            approve.assert_not_called()

    def test_preapproved_app(self):
        with patch("luna_bridge.executable", return_value="editor.exe"), patch("luna_bridge.subprocess.Popen") as popen, patch("luna_bridge.approve") as approve:
            execute({"action":"open_app","app":"editor"}, {"apps":{"editor":"editor.exe"}, "unattended_apps":["editor"]}, True)
            self.assertEqual(popen.call_args.args[0], ["editor.exe"])
            self.assertFalse(popen.call_args.kwargs["shell"])
            approve.assert_not_called()

    def test_unknown_project(self):
        self.assertIn("error", project_status("unknown", {}))

    def test_project_output_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("luna_tools.shutil.which", return_value="git"), patch("luna_tools.subprocess.run", return_value=subprocess.CompletedProcess([],0,b" M private.txt\x00A  secret.txt\x00")):
                result = project_status("game", {"projects":{"game":folder}})
            self.assertEqual(result["tracked_changes"], 2)
            self.assertNotIn("private.txt", str(result))
            self.assertNotIn(folder, str(result))
            self.assertFalse(result["untracked_checked"])

if __name__ == "__main__":
    unittest.main()
