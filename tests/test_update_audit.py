import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import luna_bridge
import luna_update_audit as audit


class UpdateAccessAuditTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "state"

    def test_only_allowlisted_fields_are_written_and_read(self):
        result = audit.write(self.state, "restored")
        self.assertEqual(result["result"], "restored")
        raw = json.loads(audit.marker(self.state).read_text(encoding="utf-8"))
        self.assertEqual(set(raw), {"v", "result", "recorded_utc"})
        self.assertNotIn("root", raw)
        self.assertNotIn("token", raw)
        self.assertNotIn("session", raw)

    def test_invalid_result_rejected(self):
        with self.assertRaises(ValueError):
            audit.write(self.state, "grant_access")
        self.assertFalse(audit.marker(self.state).exists())

    def test_untrusted_fields_never_leak_to_status(self):
        self.state.mkdir(parents=True)
        audit.marker(self.state).write_text(json.dumps({
            "v": 1, "result": "restored", "recorded_utc": "2026-12-16T13:00:00+00:00",
            "token": "DO-NOT-LEAK", "root": "C:\\secret", "session": "secret"
        }), encoding="utf-8")
        with patch.object(luna_bridge.workspace, "active", return_value=None), (
            patch.object(luna_bridge, "disk_summary", return_value={})
        ):
            status = luna_bridge.status(self.state)
        self.assertEqual(status["last_update_access"]["result"], "restored")
        self.assertFalse(status["expanded_access_active"])
        self.assertNotIn("DO-NOT-LEAK", json.dumps(status))
        self.assertNotIn("secret", json.dumps(status))

    def test_current_access_is_distinct_from_last_restoration(self):
        audit.write(self.state, "reauthorization_required")
        with patch.object(luna_bridge.workspace, "active", return_value={"id": "transient"}), (
            patch.object(luna_bridge, "disk_summary", return_value={})
        ):
            status = luna_bridge.status(self.state)
        self.assertTrue(status["expanded_access_active"])
        self.assertEqual(status["last_update_access"]["result"], "reauthorization_required")
        self.assertNotIn("transient", json.dumps(status))

    def test_corrupt_or_malformed_marker_is_ignored(self):
        self.assertIsNone(audit.read(self.state))
        self.state.mkdir(parents=True)
        for content in ('{bad', '{"v":1,"result":"arbitrary","recorded_utc":"2026"}',
                        '{"v":true,"result":"restored","recorded_utc":"2026"}'):
            audit.marker(self.state).write_text(content, encoding="utf-8")
            self.assertIsNone(audit.read(self.state))

    def test_no_handoff_does_not_claim_revocation(self):
        audit.write(self.state, "no_handoff")
        self.assertEqual(audit.read(self.state)["result"], "no_handoff")


if __name__ == "__main__":
    unittest.main()
