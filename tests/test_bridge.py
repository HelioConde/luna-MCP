import sqlite3
import unittest
from unittest.mock import patch
from luna_bridge import parse_issue, claim, execute, GitHub, retry_delay

def issue(body, author="owner", **kw):
    return {"title": "LUNA", "state": "open", "user": {"login": author},
            "body": body, **kw}

class BridgeTests(unittest.TestCase):
    def test_retry_delay_preserves_existing_polling_cadence(self):
        self.assertEqual(retry_delay(0), 10)
        self.assertEqual(retry_delay(0, fast=True), 5)
        for failures, expected in ((1, 30), (2, 60), (3, 60)):
            with self.subTest(failures=failures):
                self.assertEqual(retry_delay(failures), expected)
                self.assertEqual(retry_delay(failures, fast=True), expected)

    def test_status(self):
        self.assertEqual(parse_issue(issue('{"v":1,"action":"status"}'), "Owner")["action"], "status")
    def test_other_author(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"status"}', "attacker"), "owner"))
    def test_pr(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"status"}', pull_request={}), "owner"))
    def test_shell(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"shell","cmd":"whoami"}'), "owner"))
    def test_extra_fields(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"status","cmd":"x"}'), "owner"))
    def test_bool_version(self):
        self.assertIsNone(parse_issue(issue('{"v":true,"action":"status"}'), "owner"))
    def test_bad_json(self):
        self.assertIsNone(parse_issue(issue("not json"), "owner"))
    def test_bad_app(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"open_app","app":"../cmd"}'), "owner"))
    def test_claim(self):
        db = sqlite3.connect(":memory:")
        self.assertTrue(claim(db, 1, 2))
        self.assertFalse(claim(db, 1, 2))
        self.assertTrue(claim(db, 3, 2))
        db.close()
    def test_openclaw_removed(self):
        self.assertIsNone(parse_issue(issue('{"v":1,"action":"ask_openclaw","prompt":"hi"}'), "owner"))
        with self.assertRaises(ValueError):
            execute({"action":"ask_openclaw","prompt":"hi"}, {})
    def test_unknown_app(self):
        self.assertIn("nao autorizado", execute({"action":"open_app","app":"bad"}, {}))
    def test_public_rejected(self):
        with patch("luna_bridge.shutil.which", return_value="gh"):
            gh = GitHub("owner/repo")
        with patch.object(gh, "api", return_value={"private":False,"visibility":"public","id":1}):
            with self.assertRaises(PermissionError):
                gh.ensure_private()
    def test_private_identity_change(self):
        with patch("luna_bridge.shutil.which", return_value="gh"):
            gh = GitHub("owner/repo")
        gh.repo_id = 1
        with patch.object(gh, "api", return_value={"private":True,"visibility":"private","id":2}):
            with self.assertRaises(PermissionError):
                gh.ensure_private()

if __name__ == "__main__":
    unittest.main()
