"""Experimental in-memory quick-access state. Not yet wired into the app."""
import hashlib
import hmac
import os
import time


def _clock():
    # CLOCK_BOOTTIME includes device suspend on Linux.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class QuickAccess:
    WINDOW_SECONDS = 8 * 60 * 60
    MAX_FAILURES = 5
    ITERATIONS = 200000

    def __init__(self, clock=_clock):
        self._clock = clock
        self._secret = None
        self._salt = None
        self._verifier = None
        self._deadline = None
        self._failures = 0

    def clear(self):
        if self._secret is not None:
            self._secret[:] = b"\x00" * len(self._secret)
        self._secret = self._salt = self._verifier = self._deadline = None
        self._failures = 0

    @staticmethod
    def _valid_pin(pin):
        return isinstance(pin, bytes) and len(pin) == 6 and all(48 <= c <= 57 for c in pin)

    def _current(self):
        if self._deadline is None:
            return False
        if self._clock() >= self._deadline:
            self.clear()
            return False
        return True

    def enroll(self, pin, verified_credential):
        # Caller must first verify the real credential; this class cannot do so.
        if not self._valid_pin(pin) or not isinstance(verified_credential, bytes) or not verified_credential:
            raise ValueError("Invalid quick access input")
        salt = os.urandom(16)
        verifier = hashlib.pbkdf2_hmac("sha256", pin, salt, self.ITERATIONS)
        self.clear()
        self._salt, self._verifier = salt, verifier
        self._secret = bytearray(verified_credential)
        self._deadline = self._clock() + self.WINDOW_SECONDS

    def enabled(self):
        return self._current()

    def unlock(self, pin):
        if not self._current():
            return None
        if not self._valid_pin(pin):
            candidate = b""
        else:
            candidate = hashlib.pbkdf2_hmac("sha256", pin, self._salt, self.ITERATIONS)
        if not hmac.compare_digest(candidate, self._verifier):
            self._failures += 1
            if self._failures >= self.MAX_FAILURES:
                self.clear()
            return None
        self._failures = 0
        # Return a mutable copy. Caller must clear it promptly.
        return bytearray(self._secret)
