import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import luna_selftest as selftest
import luna_workspace as workspace


CFG = {"repository": "HelioConde/luna-control",
       "allowed_author": "HelioConde",
       "allowed_author_id": workspace.OWNER_ID}


class FakeGitHub:
    repo = "HelioConde/luna-control"

    def __init__(self, tamper=False, repo_id=None):
        self.repo_id = workspace.REPO_ID if repo_id is None else repo_id
        self.issue = None
        self.comments = []
        self.posts = 0
        self.tamper = tamper

    def ensure_private(self):
        return self.repo_id

    def api(self, endpoint, method="GET", data=None):
        if endpoint == "user":
            return {"id": workspace.OWNER_ID}
        if endpoint == "repos/" + self.repo + "/issues" and method == "POST":
            self.posts += 1
            self.issue = {"number": self.posts, "title": data["title"],
                          "body": data["body"], "state": "open",
                          "user": {"id": workspace.OWNER_ID}}
            return dict(self.issue)
        if endpoint.endswith("/comments") and method == "POST":
            item = {"id": len(self.comments) + 1, "body": data["body"],
                    "user": {"id": workspace.OWNER_ID}}
            self.comments.append(item)
            return dict(item)
        if endpoint.endswith("/comments?per_page=100"):
            return list(self.comments)
        if endpoint.endswith("/issues/" + str(self.posts)) and method == "PATCH":
            self.issue["state"] = data["state"]
            return dict(self.issue)
        if endpoint.endswith("/issues/" + str(self.posts)):
            item = dict(self.issue)
            if self.tamper:
                doc = json.loads(item["body"])
                doc["data"] = base64.b64encode(b"tampered").decode("ascii")
                item["body"] = json.dumps(doc)
            return item
        raise AssertionError((endpoint, method))


class AutoSelfTestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"
        self.state.mkdir()
        self.pid = 12345
        self.session = {"id": "a" * 32}

    def run_tick(self, gh, now=4000, session=None):
        with patch.object(selftest.workspace, "active",
                          return_value=session if session is not None else self.session):
            return selftest.tick(gh, CFG, self.state, self.pid, now=now)

    def test_generated_file_roundtrip_and_receipt_not_claimed(self):
        gh = FakeGitHub()
        report = self.run_tick(gh)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["queue_roundtrip"])
        self.assertEqual(report["chatgpt_receipt"], "not_verified")
        self.assertEqual(gh.issue["state"], "closed")
        body = json.loads(gh.issue["body"])
        self.assertEqual(body["filename"], "probe.txt")
        self.assertEqual(len(base64.b64decode(body["data"])), body["size"])
        self.assertNotIn(str(self.state), gh.issue["body"])
        self.assertEqual(len(gh.comments), 1)
        self.assertEqual(selftest.read_state(self.state)["status"], "passed")

    def test_interval_and_new_session(self):
        gh = FakeGitHub()
        self.assertEqual(self.run_tick(gh, now=4000)["status"], "passed")
        self.assertEqual(self.run_tick(gh, now=4001)["status"], "passed")
        self.assertEqual(gh.posts, 1)
        self.assertEqual(self.run_tick(gh, now=5900)["status"], "passed")
        self.assertEqual(gh.posts, 2)
        with patch.object(selftest.workspace, "active", return_value={"id": "b" * 32}):
            self.assertEqual(selftest.tick(gh, CFG, self.state, self.pid, now=5901)["status"], "passed")
        self.assertEqual(gh.posts, 3)

    def test_bad_payload_is_failure_not_success(self):
        gh = FakeGitHub(tamper=True)
        report = self.run_tick(gh)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["queue_roundtrip"])
        self.assertEqual(report["chatgpt_receipt"], "not_verified")
        self.assertEqual(gh.issue["state"], "closed")
        self.assertEqual(gh.posts, 1)
        self.assertEqual(self.run_tick(gh, now=4001)["status"], "failed")
        self.assertEqual(gh.posts, 1)

    def test_wrong_queue_id_fails_closed(self):
        gh = FakeGitHub(repo_id=0)
        report = self.run_tick(gh)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(gh.posts, 0)

    def test_no_workspace_authorization_means_no_network(self):
        gh = FakeGitHub()
        with patch.object(selftest.workspace, "active", return_value=None):
            self.assertIsNone(selftest.tick(gh, CFG, self.state, self.pid, now=4000))
        self.assertEqual(gh.posts, 0)
        self.assertFalse(selftest.state_file(self.state).exists())

    def test_revoked_during_post_cannot_report_success(self):
        gh = FakeGitHub()
        calls = {"n": 0}
        def active(*args):
            calls["n"] += 1
            return self.session if calls["n"] <= 4 else None
        with patch.object(selftest.workspace, "active", side_effect=active):
            report = selftest.tick(gh, CFG, self.state, self.pid, now=4000)
        self.assertNotEqual(report["status"], "passed")
        self.assertFalse(report["queue_roundtrip"])


if __name__ == "__main__":
    unittest.main()
