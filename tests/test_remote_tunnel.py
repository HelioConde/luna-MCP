import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import luna_remote_tunnel as tunnel


def done(out=""):
    return SimpleNamespace(returncode=0, stdout=out, stderr="")


def serve(proxy):
    return json.dumps({"TCP": {"443": {"HTTPS": True}},
                       "Web": {"pc.ts.net:443": {"Handlers": {"/": {"Proxy": proxy}}}}})


class TunnelTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(tunnel, "_installed", return_value=True)
        p.start()
        self.addCleanup(p.stop)

    def test_public_url_from_status(self):
        out = json.dumps({"BackendState": "Running", "Self": {"DNSName": "conde.tailbb8698.ts.net."}})
        with patch.object(tunnel.subprocess, "run", return_value=done(out)):
            self.assertEqual(tunnel.public_url(), "https://conde.tailbb8698.ts.net")

    def test_public_url_refuses_logged_out(self):
        out = json.dumps({"BackendState": "NeedsLogin", "Self": {"DNSName": ""}})
        with patch.object(tunnel.subprocess, "run", return_value=done(out)):
            with self.assertRaises(tunnel.TunnelError):
                tunnel.public_url()

    def test_public_url_refuses_missing_binary(self):
        with patch.object(tunnel, "_installed", return_value=False), \
                patch.object(tunnel.subprocess, "run") as run:
            with self.assertRaises(tunnel.TunnelError):
                tunnel.public_url()
        run.assert_not_called()

    def test_enable_refuses_foreign_funnel(self):
        with patch.object(tunnel.subprocess, "run", return_value=done(serve("http://127.0.0.1:3000"))) as run:
            with self.assertRaises(tunnel.TunnelError):
                tunnel.enable(8765)
        self.assertFalse(any("--bg" in c.args[0] for c in run.call_args_list))

    def test_enable_runs_bg(self):
        with patch.object(tunnel.subprocess, "run", side_effect=[done("{}"), done()]) as run:
            tunnel.enable(8765)
        self.assertEqual(run.call_args_list[-1].args[0], [str(tunnel.TAILSCALE), "funnel", "--bg", "8765"])

    def test_enable_accepts_own_previous_config(self):
        with patch.object(tunnel.subprocess, "run",
                          side_effect=[done(serve("http://127.0.0.1:8765")), done()]):
            tunnel.enable(8765)

    def test_enable_failure_raises(self):
        bad = SimpleNamespace(returncode=1, stdout="", stderr="Funnel is not enabled")
        with patch.object(tunnel.subprocess, "run", side_effect=[done("{}"), bad]):
            with self.assertRaises(tunnel.TunnelError):
                tunnel.enable(8765)

    def test_disable_turns_off_own_config(self):
        with patch.object(tunnel.subprocess, "run",
                          side_effect=[done(serve("http://127.0.0.1:8765")), done()]) as run:
            tunnel.disable(8765)
        self.assertEqual(run.call_args_list[-1].args[0], [str(tunnel.TAILSCALE), "funnel", "--https=443", "off"])

    def test_disable_leaves_foreign_config(self):
        with patch.object(tunnel.subprocess, "run", return_value=done(serve("http://127.0.0.1:3000"))) as run:
            tunnel.disable(8765)
        self.assertEqual(run.call_count, 1)

    def test_disable_never_raises(self):
        with patch.object(tunnel.subprocess, "run", side_effect=OSError("boom")):
            self.assertIsNone(tunnel.disable())


if __name__ == "__main__":
    unittest.main()
