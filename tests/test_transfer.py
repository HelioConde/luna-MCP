import base64
import hashlib
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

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

if __name__ == "__main__":
    unittest.main()
