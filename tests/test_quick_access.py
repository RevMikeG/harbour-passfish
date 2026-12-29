import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("quick_access", Path(__file__).resolve().parents[1] / "backend" / "quick_access.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Clock:
    def __init__(self):
        self.now = 100
    def __call__(self):
        return self.now


class QuickAccessTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.gate = module.QuickAccess(self.clock)
        self.gate.ITERATIONS = 10  # Test state transitions, not KDF speed.
        self.gate.enroll(b"123456", b"synthetic-session-lock")

    def test_success_is_copy_and_does_not_extend_window(self):
        self.clock.now += 60
        value = self.gate.unlock(b"123456")
        self.assertEqual(value, b"synthetic-session-lock")
        value[:] = b"\x00" * len(value)
        self.assertEqual(self.gate.unlock(b"123456"), b"synthetic-session-lock")
        self.clock.now = 100 + 8 * 60 * 60
        self.assertIsNone(self.gate.unlock(b"123456"))
        self.assertFalse(self.gate.enabled())
        self.assertTrue(self.gate.configured())
        self.gate.reactivate(b"verified-session-lock")
        self.assertEqual(self.gate.unlock(b"123456"), b"verified-session-lock")

    def test_five_failures_disable(self):
        for _ in range(5):
            self.assertIsNone(self.gate.unlock(b"000000"))
        self.assertFalse(self.gate.enabled())
        self.assertIsNone(self.gate.unlock(b"123456"))

    def test_clear_and_fresh_instance_require_main_credential(self):
        self.gate.clear()
        self.assertFalse(self.gate.enabled())
        self.assertIsNone(module.QuickAccess(self.clock).unlock(b"123456"))

    def test_invalid_pin_does_not_replace_existing_state(self):
        with self.assertRaises(ValueError):
            self.gate.enroll(b"12345", b"new")
        self.assertEqual(self.gate.unlock(b"123456"), b"synthetic-session-lock")


if __name__ == "__main__":
    unittest.main()
