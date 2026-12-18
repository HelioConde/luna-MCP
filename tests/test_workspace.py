import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

import luna_workspace as w
from luna_history import set_stop, clear_stop, request_update_pause

CFG = {"repository": "HelioConde/luna-control", "allowed_author": "HelioConde",
       "allowed_author_id": w.OWNER_ID}

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.state = self.base / "state"
        self.state.mkdir()
        self.pid = os.getpid()
        self.session = w.create_session(self.state, self.root, self.pid)
        self.issue = {"created_at": datetime.fromtimestamp(self.session["issued"], timezone.utc).isoformat(),
                      "title": w.TITLE, "state": "open", "user": {"login": "HelioConde", "id": w.OWNER_ID}}

    def request(self, a, path=None, **fields):
        d = {"v": 1, "action": a}
        if a != "workspace_session":
            d.update(session=self.session["id"], path=path, **fields)
        return d

    def parse(self, req):
        return w.parse_issue(dict(self.issue, body=json.dumps(req)), CFG, w.REPO_ID)

    def run_action(self, a, path=None, **fields):
        req = self.request(a, path, **fields)
        self.assertEqual(self.parse(req), req)
        return w.run(req, self.state, self.pid, self.issue)

    def test_session_default_revocable_and_expiring(self):
        self.assertTrue(self.run_action("workspace_session")["active"])
        self.assertIsNone(w.active(self.state, self.pid+1))
        self.assertIsNone(w.active(self.state, self.pid, self.session["heartbeat"] + w.PANEL_LEASE_SECONDS))
        w.revoke(self.state)
        with self.assertRaises(w.WorkspaceError):
            w.run(self.request("workspace_session"), self.state, self.pid, self.issue)

    def test_write_read_replace_and_hash_conflict(self):
        created = self.run_action("workspace_write", "scene.gd", expected_sha256=None, text="var vida = 3\n")
        found = self.run_action("workspace_read", "scene.gd", offset=0)
        self.assertEqual(found["text"], "var vida = 3\n")
        self.assertEqual(found["sha256"], created["sha256"])
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_write", "scene.gd", expected_sha256=None, text="overwrite")
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_replace", "scene.gd", expected_sha256="0"*64, old="3", new="4")
        result = self.run_action("workspace_replace", "scene.gd", expected_sha256=found["sha256"], old="3", new="4")
        self.assertTrue(result["written"])
        self.assertEqual((self.root / "scene.gd").read_text(), "var vida = 4\n")
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_replace", "scene.gd", expected_sha256=found["sha256"], old="4", new="5")

    def test_list_and_mkdir_hide_protected_names(self):
        self.run_action("workspace_mkdir", "scripts")
        (self.root / "example.py").write_text("print(1)")
        (self.root / ".env").write_text("hidden")
        (self.root / "credentials.json").write_text("hidden")
        entries = self.run_action("workspace_list", "")["entries"]
        self.assertEqual({e["name"] for e in entries}, {"scripts", "example.py"})

    def test_paths_and_unapproved_actions_rejected(self):
        for path in ("../outside.txt", "/etc/a.txt", "C:/a.txt", "foo\\bar.txt", ".git/config", ".env",
                     "foo.txt:stream", "CON.txt", "foo. ", "credentials.json", "secrets.txt"):
            self.assertIsNone(self.parse(self.request("workspace_read", path, offset=0)), path)
        self.assertIsNone(self.parse(self.request("terminal", "", command="whoami")))
        self.assertIsNone(self.parse(self.request("workspace_delete", "a.txt")))

    def test_no_wrong_identity_or_repository(self):
        req = self.request("workspace_session")
        bad = dict(self.issue, user={"id": 7, "login": "HelioConde"}, body=json.dumps(req))
        self.assertIsNone(w.parse_issue(bad, CFG, w.REPO_ID))
        self.assertIsNone(w.parse_issue(dict(self.issue, body=json.dumps(req)), CFG, 1))
        cfg = dict(CFG, allowed_author_id=None)
        self.assertIsNone(w.parse_issue(dict(self.issue, body=json.dumps(req)), cfg, w.REPO_ID))

    def test_stop_and_maintenance(self):
        set_stop(self.state)
        self.assertIsNone(w.active(self.state, self.pid))
        clear_stop(self.state)
        request_update_pause(self.state)
        self.assertIsNone(w.active(self.state, self.pid))

    def test_stale_request_wrong_session_and_forbidden_types(self):
        req = self.request("workspace_list", "")
        req["session"] = "0"*32
        with self.assertRaises(w.WorkspaceError):
            w.run(req, self.state, self.pid, self.issue)
        old = dict(self.issue, created_at=datetime.fromtimestamp(self.session["issued"]-1, timezone.utc).isoformat())
        with self.assertRaises(w.WorkspaceError):
            w.run(self.request("workspace_session"), self.state, self.pid, old)
        (self.root / "binary.exe").write_bytes(b"binary")
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_read", "binary.exe", offset=0)

    def test_hardlink_and_symlink_refused(self):
        outside = self.base / "outside.txt"
        outside.write_text("private")
        try:
            os.link(outside, self.root / "linked.txt")
        except OSError:
            self.skipTest("hard links unavailable")
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_read", "linked.txt", offset=0)
        try:
            (self.root / "symlink.txt").symlink_to(outside)
        except OSError:
            return
        with self.assertRaises(w.WorkspaceError):
            self.run_action("workspace_read", "symlink.txt", offset=0)

    def test_continues_beyond_one_hour_only_with_live_panel_renewal(self):
        started = self.session["heartbeat"]
        for seconds in range(30, 7230, 30):
            current = w.renew(self.state, self.pid, now=started + seconds)
            self.assertIsNotNone(current)
            self.assertEqual(current["id"], self.session["id"])
        current = w.active(self.state, self.pid, now=started + 7200)
        self.assertIsNotNone(current)
        with patch.object(w, "panel_alive", return_value=False):
            self.assertIsNone(w.active(self.state, self.pid, now=started + 7200))
            self.assertIsNone(w.renew(self.state, self.pid, now=started + 7200))
        self.assertIsNone(w.active(self.state, self.pid, now=started + 7200 + w.PANEL_LEASE_SECONDS))
        w.revoke(self.state)
        self.assertIsNone(w.renew(self.state, self.pid, now=started + 7200))

    def test_revoke_and_stop_never_renew(self):
        w.revoke(self.state)
        self.assertIsNone(w.renew(self.state, self.pid))
        self.assertFalse(w.marker(self.state).exists())
        w.create_session(self.state, self.root, self.pid)
        set_stop(self.state)
        self.assertIsNone(w.renew(self.state, self.pid))

    def test_disk_scope_protects_system_and_other_profiles(self):
        disk = self.base / "disk"
        disk.mkdir()
        owner = disk / "Users" / "Owner"
        owner.mkdir(parents=True)
        (owner / "Documents").mkdir()
        (owner / "AppData").mkdir()
        (disk / "Users" / "Other").mkdir()
        (disk / "Windows").mkdir()
        (disk / "Program Files").mkdir()
        (disk / "Projects").mkdir()
        (disk / "OTHER~9").mkdir()
        install = disk / "InstalledLuna"
        install.mkdir()
        local_state = disk / "PrivateState"
        local_state.mkdir()
        with patch.object(w, "is_c_drive_root", side_effect=lambda p: Path(p) == disk), patch.object(w.Path, "home", return_value=owner), patch.object(w, "ROOT", install):
            self.assertEqual(w.validate_root(disk, local_state), disk)
            self.assertEqual(w.locate(disk, "Projects", local_state), disk / "Projects")
            self.assertEqual(w.locate(disk, "Users/Owner/Documents", local_state), owner / "Documents")
            for path in ("Windows", "Program Files", "Users/Other", "Users/Owner/AppData",
                         "OTHER~9", "InstalledLuna", "PrivateState"):
                with self.subTest(path=path):
                    with self.assertRaises(w.WorkspaceError):
                        w.locate(disk, path, local_state)
            session = w.create_session(local_state, disk, self.pid)
            req = {"v": 1, "action": "workspace_list", "session": session["id"], "path": ""}
            # Use the session timestamp, as in setUp, to avoid differences between
            # Windows clock APIs. The authorization checks remain unchanged.
            issue = dict(self.issue, created_at=datetime.fromtimestamp(session["issued"], timezone.utc).isoformat())
            entries = w.run(req, local_state, self.pid, issue)["entries"]
            self.assertEqual({entry["name"] for entry in entries}, {"Projects", "Users"})

    @unittest.skipUnless(os.name == "nt", "Windows drive test")
    def test_real_c_root_validates_without_file_mutation(self):
        self.assertEqual(w.validate_root("C:/", self.state), Path("C:/"))

    def test_root_protected(self):
        with self.assertRaises(w.WorkspaceError):
            w.validate_root(self.state, self.state)
        with self.assertRaises(w.WorkspaceError):
            w.validate_root(Path(w.ROOT), self.state)

if __name__ == "__main__":
    unittest.main()
