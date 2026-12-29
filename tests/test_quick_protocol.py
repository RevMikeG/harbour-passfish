import importlib.util
import pathlib
import sys
import unittest
from unittest.mock import patch

root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
spec = importlib.util.spec_from_file_location("passfish_quick_test_service", root / "backend" / "service.py")
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


class QuickProtocolTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.clock = lambda: self.now
        self.gate = service.QuickAccess(self.clock)
        self.gate.ITERATIONS = 10
        self.responses = []
        self.old = service.QUICK
        service.QUICK = self.gate
        self.addCleanup(setattr, service, "QUICK", self.old)
        self.p1 = patch.object(service, "respond", side_effect=lambda conn, obj: self.responses.append(obj))
        self.p2 = patch.object(service, "keyboard_unlock", side_effect=lambda code: (code == "real-session-code", None))
        self.p1.start(); self.p2.start()
        self.addCleanup(self.p1.stop); self.addCleanup(self.p2.stop)

    def call(self, req):
        self.responses.clear()
        service.quick_operation(None, req)
        self.assertEqual(len(self.responses), 1)
        return self.responses[0]

    def test_setup_unlock_and_expiry(self):
        result = self.call({"kind":"quick-setup", "pin":"123456", "code":"real-session-code"})
        self.assertTrue(result["ok"])
        self.assertFalse(self.call({"kind":"quick-unlock", "pin":"000000"})["ok"])
        self.assertTrue(self.call({"kind":"quick-unlock", "pin":"123456"})["ok"])
        self.now += 8*60*60
        self.assertFalse(self.call({"kind":"quick-unlock", "pin":"123456"})["ok"])
        self.assertTrue(self.call({"kind":"quick-status"})["data"]["configured"])
        self.assertFalse(self.call({"kind":"quick-status"})["data"]["available"])

    def test_wrong_primary_never_enables_pin(self):
        self.assertFalse(self.call({"kind":"quick-setup", "pin":"123456", "code":"wrong"})["ok"])
        self.assertFalse(self.gate.enabled())

    def test_invalid_inputs_and_attempt_limit(self):
        self.assertFalse(self.call({"kind":"quick-setup", "pin":"12345", "code":"real-session-code"})["ok"])
        self.assertTrue(self.call({"kind":"quick-setup", "pin":"123456", "code":"real-session-code"})["ok"])
        for _ in range(5):
            self.assertFalse(self.call({"kind":"quick-unlock", "pin":"000000"})["ok"])
        self.assertFalse(self.gate.configured())
        self.assertFalse(self.call({"kind":"quick-unlock", "pin":"123456"})["ok"])


if __name__ == "__main__":
    unittest.main()
