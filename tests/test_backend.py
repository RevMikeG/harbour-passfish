import importlib.util
import pathlib
import json
import multiprocessing
import os
import socket
import tempfile
import unittest
from unittest.mock import patch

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

    def test_gate_expires_and_starts_closed(self):
        now = [0]
        gate = b.AccessGate(lambda: now[0])
        self.assertFalse(gate.allowed())
        gate.open()
        now[0] = 299
        self.assertTrue(gate.allowed())
        now[0] = 300
        self.assertFalse(gate.allowed())
        gate.open()
        gate.close()
        self.assertFalse(gate.allowed())

    def test_locked_gate_blocks_all_data_requests(self):
        requests = [{"kind": "vaults"}, {"kind": "items", "share": "s"},
                    {"kind": "detail", "share": "s", "item": "i"},
                    {"kind": "reveal", "share": "s", "item": "i"}]
        with patch.object(b, "secure_directory"), patch.object(b, "GATE", b.AccessGate()), \
             patch.object(b, "cli_call") as cli, patch.object(b, "respond") as reply:
            for req in requests:
                b.standard(None, req)
                self.assertFalse(reply.call_args.args[1]["ok"])
            cli.assert_not_called()

    def test_lock_failure_still_closes_gate(self):
        with patch.object(b, "secure_directory"), patch.object(b, "GATE", b.AccessGate()), \
             patch.object(b, "cli_call", return_value=b.subprocess.CompletedProcess([], 1, b"", b"failure")), \
             patch.object(b, "respond") as reply:
            b.GATE.open()
            b.standard(None, {"kind": "lock"})
            self.assertFalse(b.GATE.allowed())
            self.assertFalse(reply.call_args.args[1]["ok"])

    def test_auth_gate_requires_challenge(self):
        with patch.object(b, "GATE", b.AccessGate()), \
             patch.object(b, "cli_call", return_value=b.subprocess.CompletedProcess([], 0, b"", b"")) as cli:
            self.assertIsNone(b.auth_begin("unlock"))
            cli.assert_called_once_with(["session", "lock"])
            for status, challenged, submitted in ((0, False, False), (0, True, False), (1, True, True)):
                ok, _ = b.auth_finish("unlock", status, challenged, submitted, b"Session is not locked")
                self.assertFalse(ok)
                self.assertFalse(b.GATE.allowed())
            self.assertTrue(b.auth_finish("unlock", 0, True, True, b"")[0])
            self.assertTrue(b.GATE.allowed())
            b.auth_begin("login")
            self.assertFalse(b.auth_finish("login", 0, False, False, b"")[0])
            self.assertFalse(b.GATE.allowed())
            self.assertTrue(b.auth_finish("login", 0, True, False, b"")[0])
            b.auth_begin("create-lock")
            ok, msg = b.auth_finish("create-lock", 1, False, False, b"Session already has a lock")
            self.assertFalse(ok)
            self.assertIn("already configured", msg)
            self.assertFalse(b.GATE.allowed())

    def test_graphical_unlock_pty(self):
        if not hasattr(os, "fork"):
            self.skipTest("Unix PTY required")
        for no_prompt in (True, False):
            with self.subTest(no_prompt=no_prompt), tempfile.TemporaryDirectory() as folder:
                fake=pathlib.Path(folder)/"fake-cli"
                fake.write_text("#!/usr/bin/env python3\n"
                                "import getpass, sys\n"
                                "if sys.argv[2] == 'lock': raise SystemExit(0)\n"
                                + ("print('Session is not locked')\n" if no_prompt else
                                   "value=getpass.getpass('Enter lock code: ')\n"
                                   "raise SystemExit(0 if value == 'DUMMY_TEST_ONLY' else 1)\n"))
                fake.chmod(0o700)
                client, server = socket.socketpair()
                def child():
                    client.close()
                    with server, patch.object(b, "CLI", fake), patch.object(b, "SESSION", pathlib.Path(folder)/"session"):
                        b.gui_terminal(server, "gui-unlock")
                proc=multiprocessing.get_context("fork").Process(target=child)
                proc.start()
                server.close()
                client.settimeout(8)
                try:
                    with client.makefile("rb") as reader:
                        event=json.loads(reader.readline())
                        if not no_prompt:
                            self.assertEqual(event, {"event": "prompt", "value": "lock-code"})
                            client.sendall(b'{"kind":"input","value":"DUMMY_TEST_ONLY"}\n')
                            event=json.loads(reader.readline())
                        self.assertEqual(event["event"], "done")
                        self.assertEqual(event["ok"], not no_prompt)
                finally:
                    client.close()
                    proc.join(4)
                    if proc.is_alive():
                        proc.kill()
                        proc.join()

    def test_mutation_allowlist(self):
        fields={"title":"Dummy", "username":"dummy", "email":"demo@example.invalid",
                "password":"DUMMY_SECRET", "urls":["https://example.invalid"]}
        create={"kind":"create-login","share":"s","fields":fields}
        self.assertEqual(b.operation(create), ["item","create","login","--share-id","s","--from-template","-"])
        self.assertNotIn("DUMMY_SECRET", repr(b.operation(create)))
        for fields in ({"password":"DUMMY"}, {"note":"DUMMY"}, {"urls":"DUMMY"}, {"title":""},
                       {"email":"bad\ninput"}, {"--flag":"x"}):
            with self.assertRaises(ValueError):
                b.operation({"kind":"edit-login","share":"s","item":"i","fields":fields})
        self.assertEqual(b.operation({"kind":"edit-login","share":"s","item":"i","fields":{"title":"new=title"}}),
                         ["item","update","--share-id","s","--item-id","i","--field","title=new=title"])
        self.assertEqual(b.operation({"kind":"trash-login","share":"s","item":"i"}),
                         ["item","trash","--share-id","s","--item-id","i"])
        for kind in ("delete", "item-delete", "untrash"):
            with self.assertRaises(ValueError): b.operation({"kind":kind,"share":"s","item":"i"})

    def test_create_only_sends_secret_over_stdin(self):
        req={"kind":"create-login","share":"s","fields":{"title":"Dummy","username":"u","email":"e",
             "password":"DUMMY_TEST_ONLY","urls":[]}}
        with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,b"DUMMY_OUTPUT",b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.standard(None,req)
            cli.assert_not_called()
            b.GATE.open()
            b.standard(None,req)
            args,payload=cli.call_args.args
            self.assertNotIn("DUMMY_TEST_ONLY",repr(args))
            self.assertEqual(json.loads(payload)["password"],"DUMMY_TEST_ONLY")
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{}})

    def test_edit_and_trash_require_matching_active_login(self):
        item={"item":{"id":"i","share_id":"s","state":"Active","content":{"content":{"Login":{"password":"DUMMY"}}}}}
        def result(root):
            return b.subprocess.CompletedProcess([],0,json.dumps(root).encode(),b"")
        for kind in ("edit-login","trash-login"):
            req={"kind":kind,"share":"s","item":"i"}
            if kind=="edit-login": req["fields"]={"title":"Changed"}
            for bad in ({}, {"item":dict(item["item"],state="Trashed")}, {"item":dict(item["item"],id="wrong")},
                        {"item":dict(item["item"],content={"content":{"Note":{}}})}):
                with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
                     patch.object(b,"cli_call",return_value=result(bad)) as cli, patch.object(b,"respond") as reply:
                    b.GATE.open()
                    b.standard(None,req)
                    self.assertEqual(cli.call_count,1)
                    self.assertFalse(reply.call_args.args[1]["ok"])
            with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
                 patch.object(b,"cli_call",side_effect=[result(item),b.subprocess.CompletedProcess([],0,b"Success",b"")]) as cli, \
                 patch.object(b,"respond") as reply:
                b.GATE.open()
                b.standard(None,req)
                self.assertEqual(cli.call_count,2)
                self.assertEqual(cli.call_args.args[0],b.operation(req))
                self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{}})

    def test_write_timeout_not_retried(self):
        req={"kind":"create-login","share":"s","fields":{"title":"Dummy","username":"","email":"","password":"x","urls":[]}}
        with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
             patch.object(b,"cli_call",side_effect=b.subprocess.TimeoutExpired("fake",25)) as cli, \
             patch.object(b,"respond") as reply:
            b.GATE.open()
            b.standard(None,req)
            self.assertEqual(cli.call_count,1)
            self.assertIn("outcome unknown",reply.call_args.args[1]["error"])
            self.assertFalse(b.GATE.allowed())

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
