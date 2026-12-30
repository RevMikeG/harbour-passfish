import importlib.util
import pathlib
import json
import multiprocessing
import os
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

p = pathlib.Path(__file__).resolve().parents[1] / "backend/service.py"
sys.path.insert(0,str(p.parent))
spec = importlib.util.spec_from_file_location("backend", p)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

class BackendTests(unittest.TestCase):
    def setUp(self):
        self.integrity_patch=patch.object(b,"verified_cli",return_value=True)
        self.integrity_patch.start()
        self.addCleanup(self.integrity_patch.stop)

    def test_keyring_metadata_only(self):
        path="/home/defaultuser/.local/share/harbour-passfish/service-session"
        scoped=b.hashlib.sha256(path.encode()).hexdigest()
        rows=[
            "01234567 I--Q--- 1 perm 3f010000 1000 1000 user keyring-rs:cli-local-key:"+scoped+"@ProtonPassCLI: 43",
            "01234568 I--Q--- 1 perm 3f010000 1000 1000 user keyring-rs:cli-local-key@ProtonPassCLI: 43",
            "01234569 I--Q--- 1 perm 3f010000 1000 1000 user keyring-rs:cli-local-key:other@ProtonPassCLI: 43",
            "01234570 I--Q--- 1 perm 3f010000 1000 1000 user OTHER_PRIVATE_DESCRIPTION: 32",
        ]
        self.assertEqual(b.keyring_metadata(rows,path),{"scoped":1,"legacy":1,"other":1})

    def test_service_probe_fixed_inputs(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b.subprocess,"run") as run:
            run.return_value=Mock(returncode=0,stdout=b"PASS native probe fingerprint: "+b"a"*64+b"\n",stderr=b"")
            b.service_diagnostic(conn,"storage-probe-read")
            self.assertEqual(run.call_args.args[0],[b.APP,"--native-service-collection-probe"])
            self.assertEqual(run.call_args.kwargs["input"],b"custom-read\n")
            self.assertIn(b"a"*64,conn.sendall.call_args.args[0])
            run.return_value=Mock(returncode=1,stdout=b"UNEXPECTED_PRIVATE_DATA",stderr=b"FAIL native probe read (error 11): PRIVATE_DETAIL")
            b.service_diagnostic(conn,"storage-probe-read")
            self.assertEqual(conn.sendall.call_args.args[0],b"FAIL service native probe (error 11)\r\n")

    def test_modern_scoped_kernel_metadata(self):
        path="/home/defaultuser/.local/share/harbour-passfish/service-session"
        scoped=b.hashlib.sha256(path.encode()).hexdigest()
        entries=["123 I--Q--- 1 perm 3f010000 1000 1000 user keyring:ProtonPassCLI@cli-local-key:"+scoped+": 43"]
        self.assertEqual(b.keyring_metadata(entries,path),{"scoped":1,"legacy":0,"other":0})

    def test_confirmed_cli_282_keyring_format(self):
        path="/home/defaultuser/.local/share/harbour-passfish/service-session/.session"
        digest=b.hashlib.sha256(path.encode()).hexdigest()
        rows=["123 I--Q--- 1 perm 3f010000 100000 100000 user keyring:cli-local-key:"+digest+"@ProtonPassCLI: 43"]
        self.assertEqual(b.keyring_metadata(rows,path),{"scoped":1,"legacy":0,"other":0})

    def test_metadata_uses_cli_session_subdirectory(self):
        from unittest.mock import Mock, mock_open
        conn=Mock()
        with tempfile.TemporaryDirectory() as tmp, patch.object(b,"SESSION",pathlib.Path(tmp)), \
             patch("builtins.open",mock_open(read_data="")), \
             patch.object(b,"keyring_metadata",return_value={"scoped":0,"legacy":0,"other":0}) as metadata:
            b.service_diagnostic(conn,"keyring-check")
            self.assertEqual(metadata.call_args.args[1],str(pathlib.Path(tmp)/".session"))

    def test_native_backup_requires_open_gate(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b.subprocess,"run") as run:
            b.native_key_operation(conn,"native-key-backup")
            run.assert_not_called()
            self.assertIn(b"unlock Passfish",conn.sendall.call_args.args[0])

    def test_native_restore_keeps_gate_closed(self):
        from unittest.mock import Mock
        gate=b.AccessGate()
        gate.open()
        conn=Mock()
        with patch.object(b,"GATE",gate), patch.object(b,"KEYBOARD_ENABLED",True), patch.object(b.subprocess,"run") as run:
            run.return_value=Mock(returncode=0,stdout=b"PASS native Proton key restored\n",stderr=b"")
            b.native_key_operation(conn,"native-key-restore")
            self.assertFalse(gate.allowed())
            self.assertFalse(b.KEYBOARD_ENABLED)
            self.assertEqual(run.call_args.kwargs["input"],b"restore\n")
            self.assertEqual(run.call_args.args[0],[b.APP,"--native-proton-key-helper"])
            self.assertEqual(conn.sendall.call_args.args[0],b"PASS native Proton key restored\r\n")

    def test_native_restore_no_unexpected_output(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b.subprocess,"run") as run:
            run.return_value=Mock(returncode=1,stdout=b"ARBITRARY_SENSITIVE_DATA",stderr=b"UNEXPECTED_DATA")
            b.native_key_operation(conn,"native-key-restore")
            self.assertEqual(conn.sendall.call_args.args[0],b"FAIL native Proton key operation\r\n")

    def test_native_marker_blocks_accidental_login_unlock(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(b,"SESSION",pathlib.Path(tmp)/"service-session"), \
             patch.object(b,"NATIVE_KEY_READY",False), patch.object(b,"GATE",b.AccessGate()), patch.object(b,"cli_call") as cli:
            marker=b.native_marker()
            marker.parent.mkdir()
            marker.write_bytes(b"dummy marker")
            self.assertIn("forget",b.auth_begin("login"))
            self.assertIn("Restore",b.auth_begin("unlock"))
            self.assertTrue(marker.exists())
            cli.assert_not_called()
            self.assertIsNone(b.auth_begin("logout"))
            self.assertFalse(marker.exists())

    def test_marker_outside_cli_directory(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(b,"SESSION",pathlib.Path(tmp)/"service-session"):
            self.assertEqual(b.native_marker(),pathlib.Path(tmp)/"native-state"/b.NATIVE_MARKER)

    def test_native_gui_unlock_restores_before_cli(self):
        from unittest.mock import Mock
        conn=Mock()
        gate=b.AccessGate()
        with patch.object(b,"native_marker_present",return_value=True), patch.object(b,"NATIVE_KEY_READY",False), \
             patch.object(b,"GATE",gate), patch.object(b,"native_key_action",return_value=(True,b"PASS")) as action, \
             patch.object(b,"respond") as response:
            self.assertTrue(b.prepare_native_auth(conn,"unlock"))
            action.assert_called_once_with("restore")
            self.assertFalse(gate.allowed())
            self.assertEqual(response.call_args_list[0].args[1],{"event":"native","value":"restore"})

    def test_native_gui_logout_restores_then_forgets(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b,"native_marker_present",return_value=True), patch.object(b,"NATIVE_KEY_READY",False), \
             patch.object(b,"native_key_action",return_value=(True,b"PASS")) as action, patch.object(b,"respond"):
            self.assertTrue(b.prepare_native_auth(conn,"logout"))
            self.assertEqual([c.args[0] for c in action.call_args_list],["restore","forget"])

    def test_failed_native_restore_stops_gui_unlock(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b,"native_marker_present",return_value=True), patch.object(b,"NATIVE_KEY_READY",False), \
             patch.object(b,"native_key_action",return_value=(False,b"FAIL native key")) as action, \
             patch.object(b,"cli_call") as cli, patch.object(b,"respond") as response:
            b.gui_terminal(conn,"gui-unlock")
            action.assert_called_once_with("restore")
            cli.assert_not_called()
            self.assertFalse(response.call_args.args[1]["ok"])

    def test_gui_logout_failed_forget_does_not_call_cli(self):
        from unittest.mock import Mock
        conn=Mock()
        with patch.object(b,"native_marker_present",return_value=True), patch.object(b,"NATIVE_KEY_READY",True), \
             patch.object(b,"native_key_action",return_value=(False,b"FAIL native key")) as action, \
             patch.object(b,"cli_call") as cli, patch.object(b,"respond") as response:
            b.gui_terminal(conn,"gui-logout")
            action.assert_called_once_with("forget")
            cli.assert_not_called()
            self.assertFalse(response.call_args.args[1]["ok"])

    def test_lock_does_not_start_cli_before_native_restore(self):
        with patch.object(b,"native_marker_present",return_value=True), patch.object(b,"NATIVE_KEY_READY",False), \
             patch.object(b,"GATE",b.AccessGate()),patch.object(b,"secure_directory"), \
             patch.object(b,"cli_call") as cli,patch.object(b,"respond") as response:
            b.standard(None,{"kind":"lock"})
            cli.assert_not_called()
            self.assertFalse(response.call_args.args[1]["ok"])

    def test_native_ui_status_only_booleans(self):
        self.assertEqual(set(b.native_ui_status()),{"saved","ready","unlocked","has_session","keyboard_enabled","cli_available","quick_configured","quick_available"})
        self.assertTrue(all(isinstance(v,bool) for v in b.native_ui_status().values()))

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

    def test_totp_rfc6238_vectors(self):
        # RFC 6238 Appendix B public test keys, never real accounts.
        vectors=[("SHA1",b"12345678901234567890",[94287082,7081804,14050471,89005924,69279037,65353130]),
                 ("SHA256",b"12345678901234567890123456789012",[46119246,68084774,67062674,91819424,90698825,77737706]),
                 ("SHA512",b"1234567890123456789012345678901234567890123456789012345678901234",[90693936,25091201,99943326,93441116,38618901,47863826])]
        for algo,key,expected in vectors:
            seed=b.base64.b32encode(key).decode()
            uri="otpauth://totp/test?secret="+seed+"&algorithm="+algo+"&digits=8"
            for now,code in zip([59,1111111109,1111111111,1234567890,2000000000,20000000000],expected):
                value=b.totp_value(uri,now)
                self.assertEqual(value["code"],str(code).zfill(8))
                self.assertEqual(value["expires_ms"],(now//30+1)*30000)
                self.assertNotIn(seed,repr(value))

    def test_totp_period_and_validation(self):
        seed=b.base64.b32encode(b"12345678901234567890").decode()
        uri="otpauth://totp/test?secret="+seed
        self.assertEqual(b.totp_value(uri+"&period=60",59)["expires_ms"],60000)
        self.assertEqual(len(b.totp_value(uri,59)["code"]),6)
        for invalid in ("otpauth://hotp/test?secret="+seed,uri+"&digits=5",uri+"&period=0",
                        uri+"&algorithm=MD5",uri+"&secret=ABC", "otpauth://totp/test?secret=!!"):
            with self.assertRaises(ValueError): b.totp_value(invalid,59)

    def test_totp_does_not_refresh_gate(self):
        seed=b.base64.b32encode(b"12345678901234567890").decode()
        root={"item":{"id":"i","share_id":"s","content":{"title":"Dummy","content":{"Login":
              {"password":"DUMMY_PASSWORD","totp_uri":"otpauth://totp/test?secret="+seed}}}}}
        req={"kind":"totp","share":"s","item":"i"}
        with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,json.dumps(root).encode(),b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.standard(None,req)
            cli.assert_not_called()
            b.GATE.open()
            deadline=b.GATE.deadline
            b.standard(None,req)
            self.assertEqual(b.GATE.deadline,deadline)
            self.assertTrue(reply.call_args.args[1]["ok"])
            self.assertNotIn(seed,repr(reply.call_args))
            self.assertNotIn("DUMMY_PASSWORD",repr(reply.call_args))
            detail=b.sanitize("detail",root)
            self.assertTrue(detail["item"]["content"]["has_totp"])
            self.assertNotIn(seed,repr(detail))

    def test_note_create_and_reveal(self):
        body="DUMMY_NOTE\nsecond line"
        req={"kind":"create-note","share":"s","fields":{"title":"Dummy","note":body}}
        self.assertEqual(b.operation(req),["item","create","note","--share-id","s","--from-template","-"])
        for form in ("Note",{"Note":{}},{"Note":None}):
            item={"item":{"id":"i","share_id":"s","content":{"title":"Dummy","note":body,"content":form}}}
            detail=b.sanitize("detail",item)
            self.assertNotIn("DUMMY_NOTE",repr(detail))
            self.assertTrue(detail["item"]["content"]["is_note"])
            self.assertEqual(b.sanitize("reveal-note",item)["item"]["content"]["note"],body)
        with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,b"",b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.standard(None,req)
            cli.assert_not_called()
            b.GATE.open()
            b.standard(None,req)
            args,payload=cli.call_args.args
            self.assertNotIn("DUMMY_NOTE",repr(args))
            self.assertEqual(json.loads(payload)["note"],body)
            self.assertTrue(reply.call_args.args[1]["ok"])

    def test_generator_validates_options_and_output(self):
        fields={"mode":"random","length":24,"numbers":True,"uppercase":True,"symbols":False}
        req={"kind":"generate","fields":fields}
        self.assertEqual(b.operation(req),["password","generate","random","--length","24","--numbers","true","--uppercase","true","--symbols","false"])
        for invalid in (dict(fields,length=5),dict(fields,numbers="true"),dict(fields,mode="other"),dict(fields,length=True)):
            with self.assertRaises(ValueError): b.operation({"kind":"generate","fields":invalid})
        dummy=b"A1"*12
        self.assertEqual(b.generated_value(dummy+b"\n",fields),{"value":dummy.decode()})
        with self.assertRaises(ValueError): b.generated_value(b"unexpected",fields)
        phrase=dict(fields,mode="passphrase",length=5)
        self.assertEqual(b.operation({"kind":"generate","fields":phrase})[:3],["password","generate","passphrase"])
        self.assertEqual(b.generated_value(b"one-two-three-four-five\n",phrase),{"value":"one-two-three-four-five"})

    def test_create_alias_allowlist(self):
        req={"kind":"create-alias","share":"s","fields":{"prefix":"test-shop"}}
        self.assertEqual(b.operation(req),["item","alias","create","--share-id","s","--prefix","test-shop","--output","json"])
        for prefix in ("", "-x", "x-", "x@y", "x y", "x\ny", "A", "x"*33, "--help"):
            with self.assertRaises(ValueError): b.operation(dict(req,fields={"prefix":prefix}))
        for fields in ({"prefix":"x","mailbox":"other"},{"prefix":"x","suffix":"example.invalid"}):
            with self.assertRaises(ValueError): b.operation(dict(req,fields=fields))
        for kind in ("disable-alias","delete-alias","reverse-alias"):
            with self.assertRaises(ValueError): b.operation({"kind":kind,"share":"s","item":"i"})

    def test_alias_detail_uses_authoritative_address_only(self):
        for content in ("Alias",{"Alias":{}},{"Alias":None}):
            root={"item":{"id":"i","share_id":"s","alias_email":"dummy@example.invalid",
                          "content":{"title":"Dummy alias","note":"DUMMY_SECRET","extra_fields":["DUMMY_SECRET"],"content":content}}}
            result=b.sanitize("detail",root)["item"]["content"]
            self.assertTrue(result["is_alias"])
            self.assertEqual(result["alias_email"],"dummy@example.invalid")
            self.assertNotIn("DUMMY_SECRET",repr(result))
            self.assertFalse(result["is_login"])
            del root["item"]["alias_email"]
            result=b.sanitize("detail",root)["item"]["content"]
            self.assertTrue(result["is_alias"])
            self.assertNotIn("alias_email",result)
        root={"item":{"id":"i","share_id":"s","alias_email":"dummy@example.invalid",
                      "content":{"title":"Dummy","content":{"Login":{"password":"DUMMY"}}}}}
        self.assertNotIn("alias_email",b.sanitize("detail",root)["item"]["content"])

    def test_alias_create_is_gated_and_returns_sanitized_address(self):
        req={"kind":"create-alias","share":"s","fields":{"prefix":"dummy"}}
        raw=json.dumps({"id":"i","alias":"dummy@example.invalid","extra":"DUMMY_SECRET"}).encode()
        with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,raw,b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.standard(None,req)
            cli.assert_not_called()
            b.GATE.open()
            b.standard(None,req)
            cli.assert_called_once_with(b.operation(req))
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"alias":"dummy@example.invalid"}})

    def test_unknown_alias_output_is_not_retried(self):
        req={"kind":"create-alias","share":"s","fields":{"prefix":"dummy"}}
        for raw in (b"not json",b'{"id":"i","alias":"bad address"}',b'{"id":"i"}'):
            with patch.object(b,"secure_directory"), patch.object(b,"GATE",b.AccessGate()), \
                 patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,raw,b"")) as cli, \
                 patch.object(b,"respond") as reply:
                b.GATE.open()
                b.standard(None,req)
                self.assertEqual(cli.call_count,1)
                self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{}})

    def test_keyboard_opt_in_requires_unlocked_gate_and_real_lock(self):
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",False), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,b"",b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.keyboard_operation(None,{"kind":"kbd-enable"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            cli.assert_not_called()
            b.GATE.open()
            b.keyboard_operation(None,{"kind":"kbd-enable"})
            self.assertTrue(reply.call_args.args[1]["ok"])
            cli.assert_called_once_with(["session","lock"])
            self.assertTrue(b.KEYBOARD_ENABLED)
            self.assertFalse(b.GATE.allowed())
            b.keyboard_operation(None,{"kind":"kbd-disable"})
            self.assertFalse(b.KEYBOARD_ENABLED)

    def test_keyboard_failed_lock_never_enables_access(self):
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",False), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],1,b"",b"session has no lock")), \
             patch.object(b,"respond") as reply:
            b.GATE.open()
            b.keyboard_operation(None,{"kind":"kbd-enable"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            self.assertFalse(b.KEYBOARD_ENABLED)
            self.assertFalse(b.GATE.allowed())

    def test_keyboard_reads_require_opt_in_and_unlocked_gate(self):
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",False), \
             patch.object(b,"cli_call") as cli, patch.object(b,"respond") as reply:
            b.GATE.open()
            b.keyboard_operation(None,{"kind":"kbd-vaults"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            b.KEYBOARD_ENABLED=True
            b.GATE.close()
            b.keyboard_operation(None,{"kind":"kbd-vaults"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            cli.assert_not_called()

    def test_keyboard_list_contains_only_active_logins_and_metadata(self):
        entries=[{"id":"i","share_id":"s","title":"Test","item_type":"login","state":"active","password":"DUMMY_SECRET"},
                 {"id":"j","share_id":"s","title":"Note","item_type":"note","state":"active"},
                 {"id":"k","share_id":"s","title":"Trashed","item_type":"login","state":"trashed"},
                 {"id":"l","share_id":"other","title":"Other","item_type":"login","state":"active"}]
        raw=json.dumps({"items":entries}).encode()
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",True), \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,raw,b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.GATE.open()
            b.keyboard_operation(None,{"kind":"kbd-items","share":"s"})
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"items":[{"id":"i","share_id":"s","title":"Test"}]}})
            self.assertEqual(cli.call_args.args[0][-2:],["--filter-type","login"])

    def test_keyboard_field_is_single_value_from_active_login_only(self):
        login={"username":"dummy","email":"dummy@example.invalid","password":"DUMMY_PASSWORD","totp_uri":"DUMMY_SEED"}
        item={"id":"i","share_id":"s","state":"active","content":{"note":"DUMMY_NOTE","content":{"Login":login}}}
        req={"kind":"kbd-field","share":"s","item":"i","field":"username"}
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",True), \
             patch.object(b,"cli_call",side_effect=lambda *a:b.subprocess.CompletedProcess([],0,json.dumps({"item":item}).encode(),b"")), \
             patch.object(b,"respond") as reply:
            b.GATE.open()
            b.keyboard_operation(None,req)
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"value":"dummy"}})
            b.keyboard_operation(None,dict(req,field="password"))
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"value":"DUMMY_PASSWORD"}})
            for variant in (dict(req,item="wrong"),dict(req,share="wrong"),dict(req,field="totp_uri")):
                b.keyboard_operation(None,variant)
                self.assertFalse(reply.call_args.args[1]["ok"])
            login["password"]="DUMMY\nCOMMAND"
            b.keyboard_operation(None,dict(req,field="password"))
            self.assertFalse(reply.call_args.args[1]["ok"])
            item["state"]="trashed"
            b.keyboard_operation(None,req)
            self.assertFalse(reply.call_args.args[1]["ok"])

    def test_web_origin_exact_scheme_host_port_and_no_paths(self):
        self.assertEqual(b.web_origin("https://EXAMPLE.com:443/login?key=DUMMY#test"),"https://example.com")
        self.assertEqual(b.web_origin("https://example.com:8443"),"https://example.com:8443")
        self.assertEqual(b.web_origin("http://example.com:80"),"http://example.com")
        self.assertEqual(b.web_origin("https://[2001:db8::1]:443/path"),"https://[2001:db8::1]")
        for value in ("https://example.com@evil.test","file:///tmp/x","https://example.com:0",
                      "https://example.com\n","https://example.com\\evil.test","https://x..test","https://example.com:bad"):
            self.assertEqual(b.web_origin(value),"")
        self.assertEqual(b.url_field_origins(b'["https://example.com/path","https://example.org"]'),
                         {"https://example.com","https://example.org"})
        self.assertEqual(b.url_field_origins(b'{"password":"DUMMY","url":"https://example.com"}'),set())
        self.assertNotIn("https://example.com",b.url_field_origins(b"https://example.com.evil.test"))

    def test_saved_browser_origin_only_active_tab(self):
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder)/"test.sqlite"
            with b.sqlite3.connect(path) as conn:
                conn.executescript("""
                    CREATE TABLE settings(name,value);
                    CREATE TABLE tab(tab_id,tab_history_id);
                    CREATE TABLE tab_history(id,link_id);
                    CREATE TABLE link(link_id,url);
                    INSERT INTO settings VALUES ('activeTabId','2');
                    INSERT INTO tab VALUES (1,10),(2,20);
                    INSERT INTO tab_history VALUES (10,100),(20,200);
                    INSERT INTO link VALUES (100,'https://other.test'),(200,'https://example.com/a?DUMMY');
                """)
            self.assertEqual(b.saved_browser_origin(path),"https://example.com")
            self.assertEqual(b.saved_browser_origin(pathlib.Path(folder)/"absent.sqlite"),"")
            with b.sqlite3.connect(path) as conn:
                conn.execute("UPDATE settings SET value='1'")
            self.assertEqual(b.saved_browser_origin(path),"https://other.test")

    def test_keyboard_site_matching_is_gated_and_url_field_only(self):
        req={"kind":"kbd-match-site","share":"s","item":"i","origin":"https://example.com"}
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",False), \
             patch.object(b,"saved_browser_origin",return_value="https://example.com") as site, \
             patch.object(b,"cli_call",return_value=b.subprocess.CompletedProcess([],0,b"https://example.com/login\n",b"")) as cli, \
             patch.object(b,"respond") as reply:
            b.GATE.open()
            b.keyboard_operation(None,req)
            cli.assert_not_called()
            site.assert_not_called()
            b.KEYBOARD_ENABLED=True
            b.GATE.close()
            b.keyboard_operation(None,{"kind":"kbd-site"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            site.assert_not_called()
            b.GATE.open()
            b.keyboard_operation(None,{"kind":"kbd-site"})
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"origin":"https://example.com"}})
            b.keyboard_operation(None,dict(req,origin="https://example.org"))
            self.assertFalse(reply.call_args.args[1]["ok"])
            cli.assert_not_called()
            b.keyboard_operation(None,req)
            cli.assert_called_once_with(["item","view","--share-id","s","--item-id","i","--field","url","--output","human"])
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"match":True,"available":True}})
            cli.return_value=b.subprocess.CompletedProcess([],0,b"https://example.com.evil.test",b"")
            b.keyboard_operation(None,req)
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"match":False,"available":True}})
            site.side_effect=["https://example.com","https://other.test"]
            b.keyboard_operation(None,req)
            self.assertFalse(reply.call_args.args[1]["ok"])

    def test_keyboard_recents_are_bounded_and_cleared_by_lock(self):
        now=[1]
        gate=b.AccessGate(clock=lambda:now[0],timeout=10)
        gate.open()
        for i in range(30):
            gate.remember("vault",str(i))
        self.assertEqual(len(gate.recent),20)
        gate.remember("vault","20")
        self.assertEqual(gate.recent[0],("vault","20"))
        self.assertEqual(gate.recent.count(("vault","20")),1)
        now[0]=12
        self.assertFalse(gate.allowed())
        self.assertEqual(gate.recent,[])

    def test_keyboard_recent_only_when_opted_in_and_unlocked(self):
        with patch.object(b,"GATE",b.AccessGate()), patch.object(b,"KEYBOARD_ENABLED",True), \
             patch.object(b,"cli_call") as cli, patch.object(b,"respond") as reply:
            b.GATE.open()
            b.GATE.remember("s","i")
            b.keyboard_operation(None,{"kind":"kbd-recent"})
            self.assertEqual(reply.call_args.args[1],{"ok":True,"data":{"items":[{"share_id":"s","id":"i"}]}})
            b.keyboard_operation(None,{"kind":"kbd-disable"})
            self.assertEqual(b.GATE.recent,[])
            b.keyboard_operation(None,{"kind":"kbd-recent"})
            self.assertFalse(reply.call_args.args[1]["ok"])
            cli.assert_not_called()

    def test_keyboard_unlock_requires_actual_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            fake=pathlib.Path(folder)/"fake-cli"
            fake.write_text("#!/usr/bin/env python3\nimport getpass,sys\n"
                            "if sys.argv[-1]=='lock': raise SystemExit(0)\n"
                            "value=getpass.getpass('Enter lock code: ')\n"
                            "raise SystemExit(0 if value=='DUMMY_CODE' else 1)\n")
            fake.chmod(0o700)
            with patch.object(b,"CLI",fake), patch.object(b,"GATE",b.AccessGate()), \
                 patch.object(b,"KEYBOARD_LAST_ATTEMPT",-1000000):
                ok,error=b.keyboard_unlock("DUMMY_CODE")
                self.assertTrue(ok,error)
                self.assertTrue(b.GATE.allowed())
                b.KEYBOARD_LAST_ATTEMPT=-1000000
                ok,error=b.keyboard_unlock("WRONG")
                self.assertFalse(ok)
                self.assertFalse(b.GATE.allowed())
                fake.write_text("#!/bin/sh\nexit 0\n")
                b.KEYBOARD_LAST_ATTEMPT=-1000000
                ok,error=b.keyboard_unlock("DUMMY_CODE")
                self.assertFalse(ok)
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
                    self.assertEqual(result["event"],"done")
                    self.assertTrue(result["ok"])
                    self.assertTrue(result["status"]["unlocked"])
            finally:
                client.close()
                proc.join(4)
                if proc.is_alive():
                    proc.kill()
                    proc.join()
                b.CLI,b.SESSION=old_cli,old_session

if __name__ == "__main__":
    unittest.main()
