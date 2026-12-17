import json
import unittest
from types import SimpleNamespace
from integracoes.luna_mcp_probe import EMPTY_STATUS, validate_status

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

if __name__ == "__main__":
    unittest.main()
