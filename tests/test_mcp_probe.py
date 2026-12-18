import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, call
from integracoes.luna_mcp_probe import (DENIAL_MESSAGE, EMPTY_STATUS, EXPECTED,
                                       MAX_STATUS_TEXT_CHARS, TRANSFER_TOOLS, check_protocol,
                                       validate_denial, validate_status)

class MCPProbeTests(unittest.TestCase):
    def test_structured_status(self):
        self.assertTrue(validate_status(SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS))))

    def test_legacy_text_status(self):
        result = SimpleNamespace(isError=False, content=[
            SimpleNamespace(type="text", text=json.dumps(EMPTY_STATUS))])
        self.assertTrue(validate_status(result))

    def test_invalid_status(self):
        for data in (None, {}, dict(EMPTY_STATUS, stopped=0),
                     dict(EMPTY_STATUS, file_offer_active=True),
                     dict(EMPTY_STATUS, bridge="connected")):
            self.assertFalse(validate_status(SimpleNamespace(isError=False, structuredContent=data)))
        self.assertFalse(validate_status(SimpleNamespace(isError=True, structuredContent=EMPTY_STATUS)))

    def test_invalid_text(self):
        self.assertFalse(validate_status(SimpleNamespace(isError=False, content=[
            SimpleNamespace(type="text", text="not JSON")])))
        self.assertFalse(validate_status(SimpleNamespace(isError=False, content=[])))

    def test_consistent_dual_representation(self):
        result = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS),
                                 content=[SimpleNamespace(type="text", text=json.dumps(EMPTY_STATUS))])
        self.assertTrue(validate_status(result))

    def test_valid_structured_status_cannot_hide_conflicting_content(self):
        for blocks in (
            [SimpleNamespace(type="text", text=json.dumps(dict(EMPTY_STATUS, bridge="connected")))],
            [SimpleNamespace(type="text", text="not JSON")],
            [SimpleNamespace(type="image")],
            [SimpleNamespace(type="text", text=json.dumps(EMPTY_STATUS))] * 2,
            None,
        ):
            with self.subTest(blocks=blocks):
                self.assertFalse(validate_status(SimpleNamespace(
                    isError=False, structuredContent=dict(EMPTY_STATUS), content=blocks)))

    def test_valid_text_cannot_hide_invalid_structured_status(self):
        result = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS, stopped=0),
                                 content=[SimpleNamespace(type="text", text=json.dumps(EMPTY_STATUS))])
        self.assertFalse(validate_status(result))

    def test_ambiguous_duplicate_keys_are_rejected(self):
        valid = json.dumps(EMPTY_STATUS)
        for prefix in ('{"stopped": true, ', '{"stopped": false, '):
            text = prefix + valid[1:]
            for data in (None, dict(EMPTY_STATUS)):
                with self.subTest(prefix=prefix, structured=data is not None):
                    self.assertFalse(validate_status(SimpleNamespace(
                        isError=False, structuredContent=data,
                        content=[SimpleNamespace(type="text", text=text)])))

    def test_status_text_rejects_oversize_and_non_string(self):
        for text in (json.dumps(EMPTY_STATUS) + " " * MAX_STATUS_TEXT_CHARS,
                     b"{}", None, "", "[" * 1500 + "]" * 1500):
            with self.subTest(length=len(text) if isinstance(text, (str, bytes)) else None):
                self.assertFalse(validate_status(SimpleNamespace(
                    isError=False, structuredContent=dict(EMPTY_STATUS),
                    content=[SimpleNamespace(type="text", text=text)])))

class ProtocolGuardTests(unittest.IsolatedAsyncioTestCase):
    def make_session(self, results, names=None):
        if names is None:
            names = sorted(EXPECTED)
        status = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS))
        denied = SimpleNamespace(isError=True, content=[SimpleNamespace(type="text", text=DENIAL_MESSAGE)])
        session = SimpleNamespace(
            initialize=AsyncMock(),
            list_tools=AsyncMock(return_value=SimpleNamespace(
                tools=[SimpleNamespace(name=name) for name in names])),
            call_tool=AsyncMock(side_effect=results if results is not None else [status, denied, denied, denied]),
        )
        return session

    async def test_isolated_protocol_checks_all_unapproved_tools(self):
        session = self.make_session(None)
        await check_protocol(session)
        session.initialize.assert_awaited_once()
        session.list_tools.assert_awaited_once()
        self.assertEqual(session.call_tool.await_args_list, [
            call("luna_status", arguments={}),
            call("luna_transfer_info", arguments={}),
            call("luna_read_file_chunk", arguments={"offer": "0" * 32, "offset": 0}),
            call("luna_view_approved_image", arguments={"offer": "0" * 32}),
        ])

    async def test_duplicate_tool_is_rejected_before_calls(self):
        session = self.make_session([], sorted(EXPECTED) + ["luna_status"])
        with self.assertRaisesRegex(RuntimeError, "unexpected tool list"):
            await check_protocol(session)
        session.call_tool.assert_not_awaited()

    async def test_unapproved_success_is_rejected(self):
        for index in range(3):
            denied = SimpleNamespace(isError=True, content=[SimpleNamespace(type="text", text=DENIAL_MESSAGE)])
            status = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS))
            results = [status, denied, denied, denied]
            results[index + 1] = SimpleNamespace(isError=False, content=[])
            session = self.make_session(results)
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "without authorized offer"):
                await check_protocol(session)

    def test_denial_rejects_non_text_or_structured_payloads(self):
        denied = SimpleNamespace(isError=True, content=[SimpleNamespace(type="text", text=DENIAL_MESSAGE)])
        self.assertTrue(validate_denial(denied, "luna_transfer_info"))
        for result in (
            SimpleNamespace(isError=1, content=denied.content),
            SimpleNamespace(isError=True, content=[]),
            SimpleNamespace(isError=True, content=[SimpleNamespace(type="image")]),
            SimpleNamespace(isError=True, structuredContent={"data": "unexpected"}, content=denied.content),
        ):
            self.assertFalse(validate_denial(result, "luna_transfer_info"))

    def test_expected_denial_accepts_only_the_matching_tool_wrapper(self):
        for name in TRANSFER_TOOLS:
            for text in (DENIAL_MESSAGE, f"Error executing tool {name}: {DENIAL_MESSAGE}"):
                with self.subTest(name=name, text=text):
                    result = SimpleNamespace(isError=True, structuredContent={},
                                             content=[SimpleNamespace(type="text", text=text)])
                    self.assertTrue(validate_denial(result, name))
                    self.assertFalse(validate_denial(result, "luna_status"))

    def test_denial_rejects_unrelated_errors_and_ambiguous_blocks(self):
        name = "luna_transfer_info"
        for blocks in (
            [SimpleNamespace(type="text")],
            [SimpleNamespace(type="text", text=None)],
            [SimpleNamespace(type="text", text=b"denied")],
            [SimpleNamespace(type="text", text="")],
            [SimpleNamespace(type="text", text="Internal error")],
            [SimpleNamespace(type="text", text="Unknown tool")],
            [SimpleNamespace(type="text", text="Error executing tool luna_read_file_chunk: " + DENIAL_MESSAGE)],
            [SimpleNamespace(type="text", text=DENIAL_MESSAGE + " additional data")],
            [SimpleNamespace(type="text", text=DENIAL_MESSAGE)] * 2,
            [SimpleNamespace(type="text", text=DENIAL_MESSAGE), SimpleNamespace(type="image")],
        ):
            with self.subTest(blocks=blocks):
                self.assertFalse(validate_denial(SimpleNamespace(
                    isError=True, content=blocks), name))

    async def test_unrelated_error_is_not_an_offer_refusal(self):
        status = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS))
        denied = SimpleNamespace(isError=True, content=[
            SimpleNamespace(type="text", text=DENIAL_MESSAGE)])
        unrelated = SimpleNamespace(isError=True, content=[
            SimpleNamespace(type="text", text="Internal error")])
        for index in range(3):
            results = [status, denied, denied, denied]
            results[index + 1] = unrelated
            session = self.make_session(results)
            with self.subTest(index=index), self.assertRaisesRegex(RuntimeError, "without authorized offer"):
                await check_protocol(session)
            self.assertEqual(session.call_tool.await_count, index + 2)

    def test_status_requires_explicit_boolean_and_valid_content(self):
        for value in (None, 0, ""):
            self.assertFalse(validate_status(SimpleNamespace(isError=value, structuredContent=EMPTY_STATUS)))
        self.assertFalse(validate_status(SimpleNamespace(isError=False, content=None)))

if __name__ == "__main__":
    unittest.main()
