import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import luna_remote_auth as remote
from luna_history import set_stop

URL = "https://conde.example.ts.net"
CB = "https://chatgpt.com/connector/oauth/X"


def client(cid, redirect=CB):
    return {"client_id": cid, "client_name": "ChatGPT", "redirect_uris": [redirect]}


def params(**extra):
    return {"redirect_uri": CB, "state": "s", "code_challenge": "c" * 43,
            "redirect_uri_provided_explicitly": True, "scopes": [], "resource": URL + "/mcp", **extra}


class RemoteAuthTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.state = Path(root.name) / "state"
        self.state.mkdir()
        self.pid = os.getpid()
        alive = patch.object(remote.workspace, "panel_alive", return_value=True)
        alive.start()
        self.addCleanup(alive.stop)
        self.session = remote.grant(self.state, self.pid, URL, now=1000)

    def keep(self, start, until):
        for t in range(start, until + 1, 40):
            remote.renew(self.state, now=t)

    def start(self, cid, now):
        if not remote.get_client(self.state, cid, now=now):
            remote.register_client(self.state, client(cid), now=now)
        return remote.start_authorization(self.state, cid, params(), now=now)

    def connect(self, cid, now):
        rid = self.start(cid, now)
        remote.decide(self.state, rid, True, now=now)
        _, got = remote.poll_authorization(self.state, rid, now=now)
        return remote.issue_tokens(self.state, cid, code=got["code"], now=now)

    def test_grant_requires_https_and_no_stop(self):
        with self.assertRaises(remote.RemoteAuthError):
            remote.grant(self.state, self.pid, "http://x.ts.net", now=1000)
        set_stop(self.state)
        with self.assertRaises(remote.RemoteAuthError):
            remote.grant(self.state, self.pid, URL, now=1000)

    def test_session_is_active_and_renewed(self):
        self.assertEqual(remote.active(self.state, now=1001)["public_url"], URL)
        remote.renew(self.state, now=1030)
        self.assertIsNotNone(remote.active(self.state, now=1060))

    def test_redirect_allowlist(self):
        remote.register_client(self.state, client("a"), now=1000)
        for bad in ("http://chatgpt.com/cb", "https://evil.com/cb", "https://chatgpt.com.evil.com/cb",
                    "https://user@evil.com/cb", "https://chatgpt.com/cb",
                    "https://chatgpt.com/other/connector/oauth/X", "https://chatgpt.com/connector/oauth/X?a=1",
                    "https://chatgpt.com/connector/oauth/X#f", "https://chatgpt.com/connector/oauth/a%2Fb",
                    "https://chatgpt.com/connector/oauth/../X", "https://chatgpt.com:443/connector/oauth/X"):
            with self.assertRaises(remote.RemoteAuthError):
                remote.register_client(self.state, client("b", bad), now=1000)
        self.assertIsNone(remote.get_client(self.state, "b", now=1000))

    def test_full_flow_single_use(self):
        rid = self.start("a", now=1000)
        self.assertEqual(remote.pending(self.state, now=1000)["id"], rid)
        self.assertEqual(remote.poll_authorization(self.state, rid, now=1001), ("waiting", None))
        remote.decide(self.state, rid, True, now=1002)
        status, got = remote.poll_authorization(self.state, rid, now=1003)
        self.assertEqual(status, "approved")
        self.assertEqual(got["params"]["state"], "s")
        self.assertEqual(remote.poll_authorization(self.state, rid, now=1004)[0], "expired")
        self.assertEqual(remote.load_code(self.state, "a", got["code"], now=1004)["client_id"], "a")
        self.assertIsNone(remote.load_code(self.state, "other", got["code"], now=1004))
        tok = remote.issue_tokens(self.state, "a", code=got["code"], now=1005)
        self.assertIsNone(remote.load_code(self.state, "a", got["code"], now=1006))
        self.assertEqual(remote.load_access(self.state, tok["access_token"], now=1006)["client_id"], "a")

    def test_pending_and_code_expire(self):
        rid = self.start("a", now=1000)
        self.keep(1010, 1181)
        self.assertEqual(remote.poll_authorization(self.state, rid, now=1181), ("expired", None))
        rid = self.start("a", now=1190)
        remote.decide(self.state, rid, True, now=1190)
        _, got = remote.poll_authorization(self.state, rid, now=1191)
        self.assertIsNone(remote.load_code(self.state, "a", got["code"], now=1191 + 61))

    def test_pending_shows_connector_id(self):
        self.start("a", now=1000)
        self.assertEqual(remote.pending(self.state, now=1000)["connector"], "X")

    def test_denied(self):
        rid = self.start("a", now=1000)
        remote.decide(self.state, rid, False, now=1001)
        self.assertEqual(remote.poll_authorization(self.state, rid, now=1002), ("denied", None))
        self.assertIsNone(remote.pending(self.state, now=1002))

    def test_live_pending_blocks_new_request(self):
        first = self.start("a", now=1000)
        remote.register_client(self.state, client("b"), now=1001)
        with self.assertRaises(remote.RemoteAuthError):
            remote.start_authorization(self.state, "b", params(), now=1001)
        self.assertEqual(remote.pending(self.state, now=1002)["id"], first)
        remote.decide(self.state, first, False, now=1003)
        remote.poll_authorization(self.state, first, now=1003)
        self.assertIsNotNone(remote.start_authorization(self.state, "b", params(), now=1004))

    def test_new_client_approval_revokes_previous_tokens(self):
        old = self.connect("a", now=1000)
        new = self.connect("b", now=1001)
        self.assertIsNone(remote.load_access(self.state, old["access_token"], now=1002))
        self.assertIsNone(remote.load_refresh(self.state, "a", old["refresh_token"], now=1002))
        self.assertIsNotNone(remote.load_access(self.state, new["access_token"], now=1002))

    def test_access_expires_at_session_deadline(self):
        late = 1000 + remote.MAX_SESSION - 100
        self.keep(1010, late)
        tok = self.connect("a", now=late)
        self.assertLessEqual(tok["expires_in"], 100)
        self.assertIsNone(remote.load_access(self.state, tok["access_token"], now=1000 + remote.MAX_SESSION))

    def test_lease_expiry_kills_tokens(self):
        tok = self.connect("a", now=1000)
        self.assertIsNone(remote.active(self.state, now=1000 + remote.PANEL_LEASE))
        self.assertIsNone(remote.load_access(self.state, tok["access_token"], now=1000 + remote.PANEL_LEASE))

    def test_dead_panel_kills_session(self):
        with patch.object(remote.workspace, "panel_alive", return_value=False):
            self.assertIsNone(remote.active(self.state, now=1001))

    def test_new_session_rejects_old_tokens(self):
        tok = self.connect("a", now=1000)
        remote.grant(self.state, self.pid, URL, now=1001)
        self.assertIsNone(remote.load_access(self.state, tok["access_token"], now=1002))

    def test_client_registration_survives_new_session(self):
        # ChatGPT registers once and reuses its client_id on every reconnect.
        self.connect("a", now=1000)
        remote.revoke(self.state)
        remote.grant(self.state, self.pid, URL, now=5000)
        self.assertEqual(remote.get_client(self.state, "a", now=5001)["client_id"], "a")
        rid = remote.start_authorization(self.state, "a", params(), now=5002)
        self.assertEqual(remote.poll_authorization(self.state, rid, now=5003), ("waiting", None))

    def test_revoke_clears_everything(self):
        tok = self.connect("a", now=1000)
        remote.revoke(self.state)
        self.assertIsNone(remote.active(self.state, now=1001))
        self.assertIsNone(remote.load_access(self.state, tok["access_token"], now=1001))
        self.assertIsNone(remote.pending(self.state, now=1001))

    def test_refresh_rotates(self):
        tok = self.connect("a", now=1000)
        new = remote.issue_tokens(self.state, "a", refresh=tok["refresh_token"], now=1001)
        self.assertIsNone(remote.load_refresh(self.state, "a", tok["refresh_token"], now=1002))
        self.assertIsNone(remote.load_access(self.state, tok["access_token"], now=1002))
        self.assertIsNotNone(remote.load_access(self.state, new["access_token"], now=1002))
        with self.assertRaises(remote.RemoteAuthError):
            remote.issue_tokens(self.state, "a", refresh=tok["refresh_token"], now=1003)

    def test_client_cap_and_ttl(self):
        for i in range(6):
            remote.register_client(self.state, client(f"c{i}"), now=1000 + i)
        self.assertIsNone(remote.get_client(self.state, "c0", now=1006))
        self.assertIsNotNone(remote.get_client(self.state, "c5", now=1006))
        self.keep(1020, 1005 + remote.CLIENT_TTL + 1)
        self.assertIsNone(remote.get_client(self.state, "c5", now=1005 + remote.CLIENT_TTL + 1))

    def test_approved_client_outlives_client_ttl(self):
        self.connect("a", now=1000)
        self.keep(1010, 1000 + remote.CLIENT_TTL + 10)
        self.assertIsNotNone(remote.get_client(self.state, "a", now=1000 + remote.CLIENT_TTL + 10))

    def test_tokens_stored_hashed(self):
        tok = self.connect("a", now=1000)
        raw = (self.state / "REMOTE_MCP_AUTH.json").read_text(encoding="utf-8")
        self.assertNotIn(tok["access_token"], raw)
        self.assertNotIn(tok["refresh_token"], raw)

    def test_save_retries_when_windows_holds_the_file(self):
        real = os.replace
        calls = []
        def flaky(src, dst):
            calls.append(dst)
            if len(calls) == 1:
                raise PermissionError("in use")
            return real(src, dst)
        with patch.object(remote.os, "replace", side_effect=flaky):
            self.assertIsNotNone(remote.renew(self.state, now=1020))
        self.assertEqual(len(calls), 2)
        self.assertEqual(remote.active(self.state, now=1021)["heartbeat"], 1020)

    def test_log_event_has_no_secrets(self):
        remote.log_event(self.state, "approved", "ChatGPT")
        line = json.loads((self.state / "REMOTE_MCP_LOG.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual((line["kind"], line["detail"]), ("approved", "ChatGPT"))


if __name__ == "__main__":
    unittest.main()
