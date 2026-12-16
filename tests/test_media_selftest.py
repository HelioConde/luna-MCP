import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import luna_media_selftest as media
import luna_selftest as selftest
import luna_workspace as workspace
from tests.test_selftest import CFG, FakeGitHub


class MediaSelfTestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"
        self.state.mkdir()
        self.pid = 12345
        self.session = {"id": "a" * 32}

    def run_tick(self, gh, now=4000, session=None):
        with patch.object(workspace, "active",
                          return_value=session if session is not None else self.session):
            return media.tick(gh, CFG, self.state, self.pid, now=now)

    def test_generated_png_roundtrip_and_no_native_receipt_claim(self):
        gh = FakeGitHub()
        report = self.run_tick(gh)
        self.assertEqual(report["status"], "passed")
        self.assertTrue(report["queue_roundtrip"])
        self.assertEqual(report["chatgpt_receipt"], "not_verified")
        self.assertEqual(report["file_kind"], "png")
        body = json.loads(gh.issue["body"])
        image = base64.b64decode(body["data"])
        self.assertTrue(image.startswith(media.PNG_MAGIC))
        self.assertEqual(body["filename"], "probe.png")
        self.assertEqual(len(image), body["size"])
        self.assertEqual(hashlib.sha256(image).hexdigest(), body["sha256"])
        self.assertNotIn(str(self.state), gh.issue["body"])
        self.assertEqual(gh.issue["state"], "closed")
        self.assertEqual(len(gh.comments), 1)
        self.assertEqual(media.read_state(self.state)["status"], "passed")

    def test_png_is_valid_zlib_image_without_third_party_libraries(self):
        import struct
        import zlib
        png = media.make_png("11" * 16)
        self.assertEqual(png[:8], media.PNG_MAGIC)
        offset = 8
        chunks = []
        while offset < len(png):
            size = struct.unpack(">I", png[offset:offset+4])[0]
            kind = png[offset+4:offset+8]
            data = png[offset+8:offset+8+size]
            checksum = struct.unpack(">I", png[offset+8+size:offset+12+size])[0]
            self.assertEqual(zlib.crc32(kind + data) & 0xffffffff, checksum)
            chunks.append((kind, data))
            offset += size + 12
        self.assertEqual([c[0] for c in chunks], [b"IHDR", b"IDAT", b"IEND"])
        self.assertEqual(zlib.decompress(chunks[1][1]).count(b"\x00"), 8 + 8 * 8 * 0)

    def test_second_tick_is_rate_limited_until_thirty_minutes(self):
        gh = FakeGitHub()
        self.assertEqual(self.run_tick(gh)["status"], "passed")
        self.assertEqual(self.run_tick(gh, now=4001)["status"], "passed")
        self.assertEqual(gh.posts, 1)
        self.assertEqual(self.run_tick(gh, now=5900)["status"], "passed")
        self.assertEqual(gh.posts, 2)

    def test_tampered_queue_payload_fails_closed(self):
        gh = FakeGitHub(tamper=True)
        report = self.run_tick(gh)
        self.assertEqual(report["status"], "failed")
        self.assertFalse(report["queue_roundtrip"])
        self.assertEqual(gh.issue["state"], "closed")
        self.assertEqual(len(gh.comments), 0)
        self.assertEqual(gh.posts, 1)

    def test_wrong_queue_never_posts(self):
        gh = FakeGitHub(repo_id=0)
        self.assertEqual(self.run_tick(gh)["status"], "failed")
        self.assertEqual(gh.posts, 0)

    def test_inactive_or_revoked_workspace_never_posts(self):
        gh = FakeGitHub()
        with patch.object(workspace, "active", return_value=None):
            self.assertIsNone(media.tick(gh, CFG, self.state, self.pid, now=4000))
        self.assertEqual(gh.posts, 0)
        self.assertFalse(media.state_file(self.state).exists())

    def test_revocation_mid_transfer_cannot_report_success(self):
        gh = FakeGitHub()
        calls = {"n": 0}
        def active(*args):
            calls["n"] += 1
            return self.session if calls["n"] <= 3 else None
        with patch.object(workspace, "active", side_effect=active):
            report = media.tick(gh, CFG, self.state, self.pid, now=4000)
        self.assertNotEqual(report["status"], "passed")
        self.assertFalse(report["queue_roundtrip"])


if __name__ == "__main__":
    unittest.main()
