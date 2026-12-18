import base64
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import luna_transfer as t
import luna_workspace as w
from luna_history import set_stop

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path.home())
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.state = self.base / "state"
        self.pid = os.getpid()
        self.source = self.base / "sample.txt"
        self.source.write_bytes(b"abc" * 22000)

    def info(self):
        return t.run({"action":"transfer_session"}, self.state, self.pid)

    def read(self, offer, offset=0):
        return t.run({"action":"transfer_read","offer":offer,"offset":offset}, self.state, self.pid)

    def receive(self, offer, offset, data, full, sha=None):
        return t.run({"action":"transfer_receive","offer":offer,"offset":offset,
                      "total":len(full),"sha256":sha or hashlib.sha256(full).hexdigest(),
                      "data":base64.b64encode(data).decode()}, self.state, self.pid)

    def test_send_integrity_and_revocation(self):
        offer = t.prepare(self.state, "send", self.source, self.pid)["id"]
        info = self.info()
        first = self.read(offer)
        second = self.read(offer, first["next_offset"])
        reconstructed = base64.b64decode(first["data"]) + base64.b64decode(second["data"])
        self.assertEqual(reconstructed, self.source.read_bytes())
        self.assertEqual(info["sha256"], hashlib.sha256(reconstructed).hexdigest())
        self.assertIsNone(second["next_offset"])
        self.source.write_text("changed", encoding="utf-8")
        with self.assertRaises(t.TransferError):
            self.read(offer)
        t.revoke(self.state)
        with self.assertRaises(t.TransferError):
            self.info()

    def test_receive_and_no_overwrite(self):
        dest = self.base / "download.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        data = b"x" * (t.CHUNK_BYTES + 5)
        self.assertFalse(self.receive(offer,0,data[:t.CHUNK_BYTES],data)["complete"])
        self.assertFalse(dest.exists())
        self.assertTrue(self.receive(offer,t.CHUNK_BYTES,data[t.CHUNK_BYTES:],data)["complete"])
        self.assertEqual(dest.read_bytes(),data)
        with self.assertRaises(t.TransferError):
            t.prepare(self.state, "receive", dest, self.pid)

    def test_wrong_hash_and_stop(self):
        dest = self.base / "received.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        with self.assertRaises(t.TransferError):
            self.receive(offer,0,b"abc",b"abc","0"*64)
        self.assertFalse(dest.exists())
        set_stop(self.state)
        self.assertIsNone(t.active(self.state,self.pid))

    def test_private_request_schema(self):
        cfg = {"repository":"HelioConde/luna-control","allowed_author":"HelioConde","allowed_author_id":w.OWNER_ID}
        issue = {"title":t.TITLE,"state":"open","user":{"login":"HelioConde","id":w.OWNER_ID},
                 "body":json.dumps({"v":1,"action":"transfer_session"})}
        self.assertIsNotNone(t.parse_issue(issue,cfg,w.REPO_ID))
        self.assertIsNone(t.parse_issue(issue,cfg,0))
        self.assertIsNone(t.parse_issue(dict(issue,user={"login":"HelioConde","id":0}),cfg,w.REPO_ID))
        self.assertIsNone(t.parse_issue(dict(issue,body='{"v": true,"action":"transfer_session"}'),cfg,w.REPO_ID))
        invalid = {"v":1,"action":"transfer_receive","offer":"a"*32,"offset":0,"total":1,"sha256":"a"*64,"data":"????"}
        self.assertIsNone(t.parse_issue(dict(issue,body=json.dumps(invalid)),cfg,w.REPO_ID))

    def test_invalid_extension_and_oversize(self):
        bad = self.base / "sample.exe"
        bad.write_bytes(b"123")
        with self.assertRaises(t.TransferError):
            t.prepare(self.state,"send",bad,self.pid)
        self.source.write_bytes(b"x"*(t.MAX_BYTES+1))
        with self.assertRaises(t.TransferError):
            t.prepare(self.state,"send",self.source,self.pid)

    def test_image_magic(self):
        img = self.base / "sample.png"
        img.write_bytes(b"not an image")
        with self.assertRaises(t.TransferError):
            t.prepare(self.state,"send",img,self.pid)


    def test_cancel_partial_receive_invalidates_offer_and_progress(self):
        dest = self.base / "cancelled.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.assertEqual(self.receive(offer, 0, full[:3], full),
                         {"received": 3, "complete": False})
        self.assertEqual(t.progress(self.state, offer),
                         {"received": 3, "complete": False})
        t.revoke(self.state)
        self.assertIsNone(t.active(self.state, self.pid))
        for suffix in (".part", ".meta", ".done"):
            self.assertFalse(t.side(self.state, offer, suffix).exists())
        self.assertFalse(dest.exists())
        with self.assertRaises(t.TransferError):
            self.receive(offer, 3, full[3:], full)
        new = t.prepare(self.state, "receive", dest, self.pid)["id"]
        self.assertNotEqual(offer, new)
        with self.assertRaises(t.TransferError):
            self.receive(offer, 0, full, full)
        self.assertEqual(t.progress(self.state, new),
                         {"received": 0, "complete": False})
        self.assertTrue(self.receive(new, 0, full, full)["complete"])
        self.assertEqual(dest.read_bytes(), full)

    def test_reordered_duplicate_or_changed_manifest_keeps_progress(self):
        dest = self.base / "ordered.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        for offset, chunk, manifest, sha in (
            (0, full[:3], full, None),       # duplicate prefix
            (4, full[4:], full, None),       # missing byte
            (3, b"xyz", b"abcxyz", None),    # different hash
            (3, b"defg", b"abcdefg", None),  # different total
        ):
            with self.subTest(offset=offset, manifest=manifest):
                with self.assertRaises(t.TransferError):
                    self.receive(offer, offset, chunk, manifest, sha)
                self.assertEqual(t.progress(self.state, offer),
                                 {"received": 3, "complete": False})
                self.assertFalse(dest.exists())
        self.assertTrue(self.receive(offer, 3, full[3:], full)["complete"])
        self.assertEqual(dest.read_bytes(), full)

    def test_corrupt_final_chunk_preserves_partial_for_verified_retry(self):
        dest = self.base / "integrity.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        with self.assertRaises(t.TransferError):
            self.receive(offer, 3, b"xyz", full)
        self.assertFalse(dest.exists())
        self.assertEqual(t.progress(self.state, offer),
                         {"received": 3, "complete": False})
        result = self.receive(offer, 3, full[3:], full)
        self.assertEqual(result, {"received": len(full), "complete": True,
                                  "sha256": hashlib.sha256(full).hexdigest()})
        self.assertEqual(t.progress(self.state, offer),
                         {"received": len(full), "complete": True})
        with self.assertRaises(t.TransferError):
            self.receive(offer, 3, full[3:], full)
        self.assertEqual(dest.read_bytes(), full)

    def test_destination_appearing_between_chunks_is_not_overwritten(self):
        dest = self.base / "existing.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        dest.write_bytes(b"synthetic other content")
        with self.assertRaises(t.TransferError):
            self.receive(offer, 3, full[3:], full)
        self.assertEqual(dest.read_bytes(), b"synthetic other content")
        self.assertFalse(t.progress(self.state, offer)["complete"])
        t.revoke(self.state)
        self.assertEqual(dest.read_bytes(), b"synthetic other content")

    def test_destination_appearing_at_publication_is_not_overwritten(self):
        dest = self.base / "publication-race.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        real_link = os.link

        def competing_publication(source, target):
            self.assertEqual(Path(target), dest)
            dest.write_bytes(b"synthetic competing file")
            return real_link(source, target)

        with patch.object(t.os, "link", side_effect=competing_publication) as link:
            with self.assertRaises(OSError):
                self.receive(offer, 3, full[3:], full)
            link.assert_called_once()
        self.assertEqual(dest.read_bytes(), b"synthetic competing file")
        self.assertEqual(t.progress(self.state, offer),
                         {"received": 3, "complete": False})
        self.assertEqual(list(self.base.glob(".luna-receive-*.tmp")), [])

    def test_revocation_during_final_validation_prevents_publication(self):
        dest = self.base / "revoked.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        real_validate = t.validate_bytes

        def validate_then_revoke(path, data):
            real_validate(path, data)
            t.revoke(self.state)

        with patch.object(t, "validate_bytes", side_effect=validate_then_revoke):
            with self.assertRaises(t.TransferError):
                self.receive(offer, 3, full[3:], full)
        self.assertFalse(dest.exists())
        self.assertIsNone(t.active(self.state, self.pid))
        self.assertEqual(list(self.base.glob(".luna-receive-*.tmp")), [])
        for suffix in (".part", ".meta", ".done"):
            self.assertFalse(t.side(self.state, offer, suffix).exists())

    def test_emergency_stop_during_receive_prevents_completion(self):
        dest = self.base / "stopped.txt"
        offer = t.prepare(self.state, "receive", dest, self.pid)["id"]
        full = b"abcdef"
        self.receive(offer, 0, full[:3], full)
        set_stop(self.state)
        with self.assertRaises(t.TransferError):
            self.receive(offer, 3, full[3:], full)
        self.assertFalse(dest.exists())
        self.assertIsNone(t.active(self.state, self.pid))
        self.assertFalse(t.progress(self.state, offer)["complete"])

if __name__ == "__main__":
    unittest.main()
