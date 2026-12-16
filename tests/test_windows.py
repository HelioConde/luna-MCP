import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock
from luna_bridge import parse_issue, execute
from luna_windows import validate_desktop, window_summary, unpack, inspect_windows, capture_local, call

class WindowsTests(unittest.TestCase):
    def test_default_disabled(self):
        validate_desktop({})
        self.assertIn("desativado", inspect_windows({})["error"])

    def test_config_requires_digest(self):
        with self.assertRaises(ValueError):
            validate_desktop({"windows_mcp":{"enabled":True,"server_exe":"x.exe","sha256":""}})

    def test_invalid_alias(self):
        with self.assertRaises(ValueError):
            validate_desktop({"windows_mcp":{"observed_apps":{"../bad":"notepad"}}})

    def test_remote_action_strict(self):
        issue = {"title":"LUNA","state":"open","user":{"login":"owner"}}
        issue["body"] = '{"v":1,"action":"window_status"}'
        self.assertIsNotNone(parse_issue(issue,"owner"))
        issue["body"] = '{"v":1,"action":"window_status","filter":"secret"}'
        self.assertIsNone(parse_issue(issue,"owner"))
        issue["body"] = '{"v":1,"action":"screenshot","target":"primary_screen"}'
        self.assertIsNone(parse_issue(issue,"owner"))

    def test_remote_summary_only(self):
        raw = {"windows":[{"processName":"Notepad.EXE","title":"secret","handle":"123","pid":2},
                          {"processName":"chrome","title":"private"}]}
        result = window_summary(raw, {"editor":"notepad", "game":"godot"})
        self.assertEqual(result, {"apps":{"editor":1,"game":0}})
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("chrome", json.dumps(result))

    def test_unknown_shape_refused(self):
        with self.assertRaises(ValueError):
            window_summary({"windows":[{"title":"secret"}]}, {"editor":"notepad"})

    def test_result_structured(self):
        r = SimpleNamespace(isError=False, structuredContent={"success":True,"windows":[]})
        self.assertEqual(unpack(r)["windows"], [])

    def test_result_text(self):
        r = SimpleNamespace(isError=False, content=[SimpleNamespace(type="text",text='{"success":true,"windows":[]}')])
        self.assertEqual(unpack(r)["windows"], [])

    def test_error_rejected(self):
        with self.assertRaises(RuntimeError):
            unpack(SimpleNamespace(isError=True))

    def test_forbidden_raw_tool(self):
        import asyncio
        with self.assertRaises(ValueError):
            asyncio.run(call({}, "keyboard_control", {}))

    def test_capture_no_overwrite(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "test.png"
            path.write_bytes(b"old")
            with patch("luna_windows.call", new_callable=AsyncMock) as c:
                with self.assertRaises(ValueError):
                    capture_local({}, path)
                c.assert_not_called()
            self.assertEqual(path.read_bytes(), b"old")

    def test_local_capture_fixed_parameters(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "capture.png"
            async def fake(cfg, tool, args):
                self.assertEqual(tool, "screenshot_control")
                self.assertEqual(args["target"], "primary_screen")
                self.assertEqual(args["outputMode"], "file")
                self.assertFalse(args["annotate"])
                Path(args["outputPath"]).write_bytes(b"\x89PNG\r\n\x1a\n" + b"test")
                return {"success":True}
            with patch("luna_windows.call", side_effect=fake):
                self.assertEqual(capture_local({}, path), path.resolve())

if __name__ == "__main__":
    unittest.main()
