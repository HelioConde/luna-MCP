"""Synthetic configuration fixtures. No Tailscale installation or process."""
import json
import unittest

from integracoes.luna_remote_config import ConfigState, MAX_STATUS_CHARS, classify_status


AUTHORITY = "luna.example.invalid:443"
PORT = 8765


def fixture(target="http://127.0.0.1:8765"):
    return {"TCP": {"443": {"HTTPS": True}},
            "Web": {AUTHORITY: {"Handlers": {"/": {"Proxy": target}}}}}


class RemoteConfigTests(unittest.TestCase):
    def classify(self, config):
        return classify_status(0, json.dumps(config), AUTHORITY, PORT)

    def test_known_empty_layout(self):
        self.assertEqual(self.classify({}), ConfigState.EMPTY)
        self.assertEqual(self.classify({"TCP": {}, "Web": {}}), ConfigState.EMPTY)

    def test_exact_proxy_layout_is_not_an_ownership_grant(self):
        self.assertEqual(self.classify(fixture()), ConfigState.MATCHING_LAYOUT)
        self.assertNotEqual(self.classify(fixture()), ConfigState.EMPTY)

    def test_other_services_never_classify_as_empty_or_matching(self):
        cases = [
            fixture("http://127.0.0.1:3000"),
            {"TCP": {"443": {"TCPForward": "127.0.0.1:3000"}}, "Web": {}},
            {"TCP": {"443": {"HTTPS": True}, "8443": {"HTTPS": True}},
             "Web": fixture()["Web"]},
            {"TCP": fixture()["TCP"], "Web": {"other.example.invalid:443": fixture()["Web"][AUTHORITY]}},
            {"TCP": fixture()["TCP"], "Web": {AUTHORITY: {"Handlers": {
                "/": {"Proxy": "http://127.0.0.1:8765"}, "/other": {"Proxy": "http://127.0.0.1:3000"}}}}},
            {"TCP": {"443": {"HTTPS": 1}}, "Web": fixture()["Web"]},
        ]
        for config in cases:
            with self.subTest(config=config):
                self.assertEqual(self.classify(config), ConfigState.OTHER)

    def test_unrecognized_shapes_fail_closed(self):
        for config in (
            None, [], {"TCP": {}}, {"Web": {}},
            {"TCP": [], "Web": {}},
            {"TCP": {}, "Web": None},
            dict(fixture(), UnknownField={}),
            {"Unexpected": {}},
        ):
            with self.subTest(config=config):
                self.assertEqual(self.classify(config), ConfigState.UNKNOWN)

    def test_failed_status_or_invalid_output_is_unknown(self):
        for code, output in (
            (1, "{}"), (False, "{}"), (0, ""), (0, "not JSON"),
            (0, '{"Web":{},"Web":{}}'), (0, '{"TCP":NaN,"Web":{}}'),
            (0, " " * (MAX_STATUS_CHARS + 1)),
        ):
            with self.subTest(code=code, output=output[:40]):
                self.assertEqual(classify_status(code, output, AUTHORITY, PORT), ConfigState.UNKNOWN)

    def test_invalid_expected_endpoint_rejected(self):
        for authority, port in (
            ("", PORT), ("https://example.invalid:443", PORT),
            ("example.invalid:8443", PORT), ("../example:443", PORT),
            (AUTHORITY, True), (AUTHORITY, 0), (AUTHORITY, 65536),
        ):
            with self.subTest(authority=authority, port=port):
                self.assertEqual(classify_status(0, "{}", authority, port), ConfigState.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
