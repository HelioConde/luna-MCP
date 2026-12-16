import base64
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import luna_remote_auth as remote

HAS_MCP = importlib.util.find_spec("mcp") is not None
if HAS_MCP:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integracoes"))
    import luna_remote_mcp as server
    from starlette.testclient import TestClient

URL = "https://pc.example.ts.net"
CB = "https://chatgpt.com/connector/oauth/AbC123"
VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
MCP_HEADERS = {"Accept": "application/json, text/event-stream"}
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}


@unittest.skipUnless(HAS_MCP, "mcp not installed")
class RemoteMcpTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.state = Path(root.name)
        alive = patch.object(remote.workspace, "panel_alive", return_value=True)
        alive.start()
        self.addCleanup(alive.stop)
        session = remote.grant(self.state, os.getpid(), URL)
        self.client = TestClient(server.build(self.state, session).streamable_http_app(), base_url=URL)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def register(self, redirect=CB):
        return self.client.post("/register", json={
            "client_name": "ChatGPT", "redirect_uris": [redirect], "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"]})

    def authorize(self, cid):
        r = self.client.get("/authorize", params={
            "response_type": "code", "client_id": cid, "redirect_uri": CB, "state": "st",
            "code_challenge": CHALLENGE, "code_challenge_method": "S256", "resource": URL + "/mcp"},
            follow_redirects=False)
        self.assertEqual(r.status_code, 302)
        loc = urlparse(r.headers["location"])
        self.assertEqual((loc.scheme + "://" + loc.netloc, loc.path), (URL, "/luna/wait"))
        return parse_qs(loc.query)["r"][0]

    def token(self, approve=True):
        cid = self.register().json()["client_id"]
        rid = self.authorize(cid)
        wait = self.client.get("/luna/wait", params={"r": rid}, follow_redirects=False)
        self.assertEqual(wait.status_code, 200)
        self.assertIn("Aguardando", wait.text)
        remote.decide(self.state, rid, approve)
        done = self.client.get("/luna/wait", params={"r": rid}, follow_redirects=False)
        if not approve:
            return done
        self.assertEqual(done.status_code, 302)
        q = parse_qs(urlparse(done.headers["location"]).query)
        self.assertEqual(q["state"], ["st"])
        t = self.client.post("/token", data={"grant_type": "authorization_code", "code": q["code"][0],
                                             "redirect_uri": CB, "client_id": cid, "code_verifier": VERIFIER})
        self.assertEqual(t.status_code, 200, t.text)
        return t.json()["access_token"]

    def test_mcp_without_token_is_401(self):
        self.assertEqual(self.client.post("/mcp", json=INIT, headers=MCP_HEADERS).status_code, 401)

    def test_unknown_paths_404(self):
        for path in ("/", "/.env", "/.git/config", "/consent"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_register_rejects_foreign_redirect(self):
        self.assertEqual(self.register("https://evil.example/cb").status_code, 400)

    def test_flow_with_panel_approval(self):
        h = {**MCP_HEADERS, "Authorization": "Bearer " + self.token()}
        init = self.client.post("/mcp", json=INIT, headers=h)
        self.assertEqual(init.status_code, 200, init.text)
        h["mcp-session-id"] = init.headers["mcp-session-id"]
        self.client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=h)
        tools = self.client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, headers=h)
        for name in ("luna_status", "luna_transfer_info", "luna_read_file_chunk", "luna_view_approved_image"):
            self.assertIn(name, tools.text)

    def test_denied_wait_page_403(self):
        self.assertEqual(self.token(approve=False).status_code, 403)

    def test_foreign_host_header_421(self):
        h = {**MCP_HEADERS, "Authorization": "Bearer " + self.token(), "Host": "evil.example"}
        self.assertEqual(self.client.post("/mcp", json=INIT, headers=h).status_code, 421)

    def test_token_for_other_resource_rejected(self):
        cid = "x"
        remote.register_client(self.state, {"client_id": cid, "redirect_uris": [CB]})
        rid = remote.start_authorization(self.state, cid, {"redirect_uri": CB, "state": None, "scopes": [],
                                                           "code_challenge": CHALLENGE, "resource": "https://other/mcp",
                                                           "redirect_uri_provided_explicitly": True})
        remote.decide(self.state, rid, True)
        _, got = remote.poll_authorization(self.state, rid)
        tok = remote.issue_tokens(self.state, cid, code=got["code"])
        h = {**MCP_HEADERS, "Authorization": "Bearer " + tok["access_token"]}
        self.assertEqual(self.client.post("/mcp", json=INIT, headers=h).status_code, 401)

    def test_session_revoked_mid_use(self):
        h = {**MCP_HEADERS, "Authorization": "Bearer " + self.token()}
        remote.revoke(self.state)
        self.assertEqual(self.client.post("/mcp", json=INIT, headers=h).status_code, 401)


@unittest.skipUnless(HAS_MCP, "mcp not installed")
class WatchdogTests(unittest.TestCase):
    def run_watch(self, seq):
        values = iter(seq)
        with patch.object(server.remote, "active", side_effect=lambda state: next(values)), \
                patch.object(server.remote, "revoke") as revoke, \
                patch.object(server.tunnel, "disable") as disable:
            reason = server.watch("state", "s1", sleep=lambda s: None)
        return reason, revoke, disable

    def test_single_miss_is_tolerated(self):
        ok = {"id": "s1"}
        reason, revoke, _ = self.run_watch([ok, None, ok, None, None, None])
        self.assertEqual(reason, "lost")
        revoke.assert_called_once()

    def test_lost_session_revokes_and_closes_funnel(self):
        reason, revoke, disable = self.run_watch([None, None, None])
        self.assertEqual(reason, "lost")
        revoke.assert_called_once_with("state")
        disable.assert_called_once()

    def test_newer_session_exits_without_touching_it(self):
        reason, revoke, disable = self.run_watch([{"id": "s1"}, {"id": "s2"}])
        self.assertEqual(reason, "replaced")
        revoke.assert_not_called()
        disable.assert_not_called()


if __name__ == "__main__":
    unittest.main()
