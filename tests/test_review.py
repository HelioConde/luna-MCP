import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime

import luna_review as rev
from luna_update import enable as updates_on, disable as updates_off

CFG = {"repository": "HelioConde/luna-control", "allowed_author": "HelioConde",
       "allowed_author_id": rev.OWNER_ID, "apps": {"privatealias": "C:/secret.exe"},
       "projects": {"secret": "C:/secret"}, "unattended_apps": [],
       "windows_mcp": {"enabled": False}}

class FakeGitHub:
    def __init__(self):
        self.item = None
        self.calls = []
        self.repo_id = rev.REPO_ID
    def ensure_private(self):
        return self.repo_id
    def api(self, endpoint, method="GET", data=None):
        self.calls.append((endpoint, method, data))
        if endpoint == "user":
            return {"id": rev.OWNER_ID}
        if method == "POST":
            self.item = dict(data, number=1, state="open", user={"id": rev.OWNER_ID})
        elif method == "PATCH":
            self.item.update(data)
        return self.item.copy()

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name)
        self.gh = FakeGitHub()
        self.now = 1000000
        p = patch("luna_review.disk_summary", return_value={"disk_free_percent": 4.1})
        p.start()
        self.addCleanup(p.stop)

    def tick(self, offset=0):
        rev.tick(self.gh, CFG, [self.gh.item] if self.gh.item else [],
                 self.state, "0.6.0", self.now + offset)

    def activate(self):
        updates_on(self.state)
        rev.enable(self.state)

    def test_default_off_and_requires_both_switches(self):
        self.tick()
        rev.enable(self.state)
        self.tick()
        self.assertEqual(self.gh.calls, [])

    def test_single_request_and_bounded_payload(self):
        self.activate()
        self.tick()
        self.tick(20)
        posts = [c for c in self.gh.calls if c[1] == "POST"]
        self.assertEqual(len(posts), 1)
        body = posts[0][2]["body"]
        self.assertNotIn("secret", body)
        self.assertNotIn("privatealias", body)
        doc = json.loads(body)
        self.assertEqual(doc["health"]["registered_projects"], 1)
        self.assertEqual(doc["health"]["disk_free_percent"], 4.1)
        self.assertEqual(datetime.fromisoformat(doc["lease_until"]).timestamp(), self.now+rev.LEASE)

    def test_renew_then_disable_cancels(self):
        self.activate()
        self.tick()
        old = json.loads(self.gh.item["body"])["lease_until"]
        self.tick(rev.RENEW)
        self.assertNotEqual(old, json.loads(self.gh.item["body"])["lease_until"])
        rev.disable(self.state)
        self.tick(rev.RENEW+20)
        self.assertEqual(self.gh.item["state"], "closed")
        self.assertIsNone(rev.read_state(self.state)["number"])

    def test_updates_off_revokes(self):
        self.activate()
        self.tick()
        updates_off(self.state)
        self.tick(20)
        self.assertEqual(self.gh.item["state"], "closed")

    def test_wrong_repo_identity_refused(self):
        self.activate()
        self.gh.repo_id = 1
        with self.assertRaises(PermissionError):
            self.tick()
        self.assertEqual(self.gh.calls, [])

    def test_closed_request_does_not_repost_same_day(self):
        self.activate()
        self.tick()
        self.gh.item["state"] = "closed"
        self.tick(rev.RENEW)
        self.tick(rev.RENEW+20)
        self.assertEqual(len([c for c in self.gh.calls if c[1] == "POST"]), 1)
        self.tick(rev.INTERVAL+20)
        self.assertEqual(len([c for c in self.gh.calls if c[1] == "POST"]), 2)

    def test_foreign_issue_is_never_modified(self):
        self.activate()
        self.tick()
        self.gh.item["user"]["id"] = 123
        self.tick(rev.RENEW)
        self.assertEqual(len([c for c in self.gh.calls if c[1] == "PATCH"]), 0)

if __name__ == "__main__":
    unittest.main()
