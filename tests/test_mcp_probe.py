import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, call, patch
from integracoes.luna_mcp_probe import (CHECK_STAGES, DENIAL_MESSAGE, EMPTY_STATUS, EXPECTED,
                                       MAX_STATUS_TEXT_CHARS, TRANSFER_TOOLS, ProbeProgress,
                                       check_protocol, main, validate_denial, validate_status)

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

    async def test_progress_confirms_only_verified_checks(self):
        progress = ProbeProgress()
        session = self.make_session(None)
        await check_protocol(session, progress)
        self.assertEqual(tuple(progress.completed), CHECK_STAGES)
        self.assertFalse(progress.invalid_response)

    async def test_initialization_exception_identifies_stage_without_completing_checks(self):
        progress = ProbeProgress()
        session = self.make_session(None)
        session.initialize.side_effect = TimeoutError("PRIVATE_MESSAGE")
        with self.assertRaises(TimeoutError) as caught:
            await check_protocol(session, progress)
        report = progress.failure_report(caught.exception)
        self.assertEqual(report["failure_stage"], "initialize")
        self.assertEqual(report["reason"], "timeout")
        self.assertEqual(report["checks_completed"], [])
        self.assertNotIn("PRIVATE_MESSAGE", json.dumps(report))
        session.list_tools.assert_not_awaited()
        session.call_tool.assert_not_awaited()

    async def test_invalid_list_and_status_report_only_prior_steps(self):
        cases = (
            (self.make_session([], sorted(EXPECTED) + ["bad"]), "tool_list", ["initialize"]),
            (self.make_session([SimpleNamespace(isError=True)]), "status", ["initialize", "tool_list"]),
        )
        for session, stage, completed in cases:
            progress = ProbeProgress()
            with self.subTest(stage=stage), self.assertRaises(RuntimeError) as caught:
                await check_protocol(session, progress)
            report = progress.failure_report(caught.exception)
            self.assertEqual(report["failure_stage"], stage)
            self.assertEqual(report["reason"], "invalid_response")
            self.assertEqual(report["checks_completed"], completed)

    async def test_denial_failure_points_to_the_correct_tool(self):
        status = SimpleNamespace(isError=False, structuredContent=dict(EMPTY_STATUS))
        denied = SimpleNamespace(isError=True, content=[SimpleNamespace(type="text", text=DENIAL_MESSAGE)])
        for index, stage in enumerate(CHECK_STAGES[3:]):
            results = [status, denied, denied, denied]
            results[index + 1] = SimpleNamespace(isError=True, content=[])
            progress = ProbeProgress()
            session = self.make_session(results)
            with self.subTest(stage=stage), self.assertRaises(RuntimeError) as caught:
                await check_protocol(session, progress)
            report = progress.failure_report(caught.exception)
            self.assertEqual(report["failure_stage"], stage)
            self.assertEqual(report["checks_completed"], list(CHECK_STAGES[:3 + index]))
            self.assertEqual(report["reason"], "invalid_response")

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

class ProbeReportTests(unittest.TestCase):
    def run_main(self, side_effect):
        output = StringIO()
        with patch("integracoes.luna_mcp_probe.probe", side_effect=side_effect), redirect_stdout(output):
            result = main()
        return result, json.loads(output.getvalue())

    def test_progress_rejects_unknown_stage_and_out_of_order_completion(self):
        progress = ProbeProgress()
        with self.assertRaises(ValueError):
            progress.begin("PRIVATE")
        self.assertEqual(progress.stage, "dependencies")
        progress.begin("status")
        with self.assertRaises(RuntimeError):
            progress.verified()
        self.assertEqual(progress.completed, [])

    def test_main_reports_dependency_failure_without_exception_payload(self):
        async def fails(progress):
            progress.begin("dependencies")
            raise ImportError("PRIVATE_PATH")
        code, report = self.run_main(fails)
        self.assertEqual(code, 1)
        self.assertEqual(report["reason"], "dependency_unavailable")
        self.assertEqual(report["failure_stage"], "dependencies")
        self.assertFalse(report["remote_mcp_verified"])
        self.assertNotIn("PRIVATE_PATH", json.dumps(report))

    def test_grouped_error_retains_invalid_response_stage(self):
        async def fails(progress):
            progress.begin("status")
            progress.invalid_response = True
            raise ExceptionGroup("PRIVATE_GROUP", [RuntimeError("PRIVATE_TEXT")])
        code, report = self.run_main(fails)
        self.assertEqual(code, 1)
        self.assertEqual(report["error_type"], "ExceptionGroup")
        self.assertEqual(report["reason"], "invalid_response")
        self.assertEqual(report["failure_stage"], "status")
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_main_does_not_report_success_after_incomplete_probe(self):
        async def incomplete(progress):
            progress.begin("initialize")
            progress.verified()
        code, report = self.run_main(incomplete)
        self.assertEqual(code, 1)
        self.assertEqual(report["local_mcp"], "failed")
        self.assertEqual(report["checks_completed"], ["initialize"])
        self.assertNotIn("unapproved_transfers_denied", report)

    def test_main_success_marks_only_local_protocol(self):
        async def passes(progress):
            for stage in CHECK_STAGES:
                progress.begin(stage)
                progress.verified()
            progress.begin("cleanup")
        code, report = self.run_main(passes)
        self.assertEqual(code, 0)
        self.assertEqual(report["local_mcp"], "passed")
        self.assertEqual(report["checks_completed"], list(CHECK_STAGES))
        self.assertTrue(report["unapproved_transfers_denied"])
        self.assertFalse(report["remote_mcp_verified"])

    def test_cleanup_error_is_not_success_even_after_all_checks(self):
        async def fails(progress):
            for stage in CHECK_STAGES:
                progress.begin(stage)
                progress.verified()
            progress.begin("cleanup")
            raise OSError("PRIVATE")
        code, report = self.run_main(fails)
        self.assertEqual(code, 1)
        self.assertEqual(report["failure_stage"], "cleanup")
        self.assertEqual(report["checks_completed"], list(CHECK_STAGES))
        self.assertNotIn("unapproved_transfers_denied", report)


if __name__ == "__main__":
    unittest.main()
