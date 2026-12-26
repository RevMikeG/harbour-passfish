import importlib.util
import pathlib
import json
import multiprocessing
import os
import socket
import tempfile
import unittest

p = pathlib.Path(__file__).resolve().parents[1] / "backend/service.py"
spec = importlib.util.spec_from_file_location("backend", p)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

class BackendTests(unittest.TestCase):
    def test_operations_allowlisted(self):
        self.assertEqual(b.operation({"kind":"vaults"}), ["vault","list","--output","json"])
        for req in ({"kind":"export"}, {"kind":"items","share":"--help"},
                    {"kind":"vaults","args":["logout"]}, {"kind":"login"}):
            with self.assertRaises(ValueError): b.operation(req)

    def test_detail_only_needed(self):
        root = {"item":{"id":"dummy","share_id":"dummy","content":{
            "title":"test","note":"DUMMY_NOTE","content":{"Login":{
                "username":"demo","email":"demo@example.invalid","urls":[],
                "password":"DUMMY_PASSWORD","totp_uri":"DUMMY_TOTP","passkeys":["DUMMY"]}},
            "extra_fields":["DUMMY_EXTRA"]}}}
        detail = b.sanitize("detail",root)
        self.assertNotIn("DUMMY_",repr(detail))
        self.assertIn("demo",repr(detail))
        reveal=b.sanitize("reveal",root)
        self.assertIn("DUMMY_PASSWORD", repr(reveal))
        self.assertNotIn("DUMMY_TOTP", repr(reveal))
        self.assertNotIn("demo@example.invalid",repr(reveal))

    def test_metadata(self):
        vaults=b.sanitize("vaults",{"vaults":[{"name":"demo","share_id":"id","secret":"DUMMY"}]})
        self.assertEqual(vaults,{"vaults":[{"name":"demo","share_id":"id"}]})

    def test_auth_url_allowlist(self):
        valid = b"https://account.proton.me/desktop/login?app=pass#payload=DUMMY%3Acode"
        self.assertEqual(b.approved_url(valid), valid.decode())
        for raw in (b"https://account.proton.me.evil.invalid/desktop/login?app=pass#payload=x",
                    b"http://account.proton.me/desktop/login?app=pass#payload=x",
                    b"https://account.proton.me@evil.invalid/desktop/login?app=pass#payload=x",
                    b"https://account.proton.me/other?app=pass#payload=x"):
            self.assertIsNone(b.approved_url(raw))
        remainder,event=b.next_auth_event(b"ordinary output\r\n"+valid+b"\r\n","gui-login")
        self.assertEqual(event["event"],"url")
        self.assertEqual(event["value"],valid.decode())

    def test_known_prompts(self):
        _,event=b.next_auth_event(b"Enter Pass extra password: ","gui-login")
        self.assertEqual(event,{"event":"prompt","value":"extra-password"})
        _,event=b.next_auth_event(b"Re-enter lock code: ","gui-create-lock")
        self.assertEqual(event["value"],"confirm-lock-code")
        _,event=b.next_auth_event(b"Enter lock code: ","gui-login")
        self.assertIsNone(event)

    def test_auth_input_restricted(self):
        self.assertEqual(b.auth_input({"kind":"input","value":"DUMMY"},"lock-code"),b"DUMMY\n")
        for req,prompt in (({"kind":"input","value":"DUMMY"},None),
                           ({"kind":"input","value":"DUMMY\nextra"},"lock-code"),
                           ({"kind":"input","value":"DUMMY","other":True},"lock-code")):
            with self.assertRaises(ValueError): b.auth_input(req,prompt)

    def test_graphical_pty_flow(self):
        if not hasattr(os, "fork"):
            self.skipTest("Unix PTY required")
        with tempfile.TemporaryDirectory() as folder:
            fake=pathlib.Path(folder)/"fake-cli"
            fake.write_text("#!/usr/bin/env python3\n"
                            "import getpass\n"
                            "print('https://account.proton.me/desktop/login?app=pass#payload=DUMMY', flush=True)\n"
                            "value=getpass.getpass('Enter Pass extra password: ')\n"
                            "raise SystemExit(0 if value == 'DUMMY_TEST_ONLY' else 1)\n")
            fake.chmod(0o700)
            old_cli,old_session=b.CLI,b.SESSION
            b.CLI=fake
            b.SESSION=pathlib.Path(folder)/"session"
            client,server=socket.socketpair()
            def child():
                client.close()
                with server:
                    b.gui_terminal(server,"gui-login")
            proc=multiprocessing.get_context("fork").Process(target=child)
            proc.start()
            server.close()
            client.settimeout(8)
            try:
                with client.makefile("rb") as reader:
                    url=json.loads(reader.readline())
                    prompt=json.loads(reader.readline())
                    self.assertEqual(url["event"],"url")
                    self.assertEqual(prompt,{"event":"prompt","value":"extra-password"})
                    client.sendall(b'{"kind":"input","value":"DUMMY_TEST_ONLY"}\n')
                    result=json.loads(reader.readline())
                    self.assertEqual(result,{"event":"done","ok":True})
            finally:
                client.close()
                proc.join(4)
                if proc.is_alive():
                    proc.kill()
                    proc.join()
                b.CLI,b.SESSION=old_cli,old_session

if __name__ == "__main__":
    unittest.main()
