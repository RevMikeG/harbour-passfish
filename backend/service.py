#!/usr/bin/python3
"""Passfish development backend: narrowly scoped IPC around official Pass CLI."""
import base64
import binascii
import hashlib
import hmac
import http.client
import ctypes
import errno
import json
import os
import platform
import pty
import resource
import re
import select
import signal
import socket
import sqlite3
import stat
import struct
import sys
import subprocess
import termios
import time
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
# In isolated mode, explicitly load only modules from the installed backend directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli_install
from quick_access import QuickAccess

UID = os.getuid()
APP = "/usr/bin/harbour-passfish"
RUNTIME = Path("/run/user") / str(UID) / "passfish"
SOCKET = RUNTIME / "backend.sock"
LEGACY_CLI = Path.home() / "protonpass-test/bin/pass-cli"
SESSION = Path.home() / ".local/share/harbour-passfish/service-session"
MANAGED_CLI = SESSION.parent / "cli/pass-cli"
CLI = LEGACY_CLI
DEV_PROBE_FLAG = Path("/usr/share/harbour-passfish/backend/dev-probes.enabled")
NATIVE_MARKER = "passfish-native-restore-v1"
NATIVE_KEY_READY = False
MAX_REQUEST = 32768
MAX_RESPONSE = 8 * 1024 * 1024

def join_private_keyring():
    if platform.machine() != "aarch64":
        raise RuntimeError("Unsupported architecture")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    # KEYCTL_JOIN_SESSION_KEYRING with NULL creates a new anonymous session.
    result = libc.syscall(ctypes.c_long(219), ctypes.c_long(1), ctypes.c_void_p(0))
    if result < 0:
        raise OSError(ctypes.get_errno(), "Cannot create private kernel keyring")

def secure_directory(path):
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    s = path.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != UID or s.st_mode & 0o077:
        raise RuntimeError("Unsafe private directory")

def environment():
    env = {k: v for k, v in os.environ.items() if not k.startswith("PROTON_PASS_")}
    env.update(PROTON_PASS_SESSION_DIR=str(SESSION), PROTON_PASS_KEY_PROVIDER="keyring",
               PROTON_PASS_LINUX_KEYRING="kernel", PROTON_PASS_NO_UPDATE_CHECK="1")
    return env

def authorized(conn):
    try:
        pid, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        actual = os.readlink("/proc/%d/exe" % pid)
        s = os.stat(APP)
        exe = os.stat("/proc/%d/exe" % pid)
        return (uid == UID and actual == APP and s.st_uid == 0 and not (s.st_mode & 0o022)
                and (s.st_dev, s.st_ino) == (exe.st_dev, exe.st_ino))
    except OSError:
        return False

def peer_identity(conn):
    """Identify a live peer across PID reuse; fail closed on missing process data."""
    try:
        pid, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid != UID or pid <= 0:
            return None
        stat_text = Path("/proc/%d/stat" % pid).read_text(encoding="ascii")
        tail = stat_text.rsplit(")", 1)[1].split()
        start_time = int(tail[19])
        return (pid, start_time) if start_time > 0 else None
    except (OSError, ValueError, IndexError, UnicodeError):
        return None


def request(conn):
    data = bytearray()
    while len(data) < MAX_REQUEST:
        b = conn.recv(1)
        if not b:
            raise ValueError("Disconnected")
        if b == b"\n":
            value = json.loads(data)
            if not isinstance(value, dict):
                raise ValueError("Not an object")
            return value
        data.extend(b)
    raise ValueError("Oversize request")

def identifier(value):
    if not isinstance(value, str) or not value or len(value) > 512 or value.startswith("-"):
        raise ValueError("Bad identifier")
    if not all(33 <= ord(c) <= 126 for c in value):
        raise ValueError("Bad identifier")
    return value

MUTATIONS = frozenset(("create-login", "create-note", "create-alias", "edit-login", "trash-login"))
EDIT_FIELDS = ("title", "username", "email")

def field_text(value, maximum, required=False):
    if (not isinstance(value, str) or len(value.encode("utf-8")) > maximum
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or (required and not value.strip())):
        raise ValueError("Invalid login field")
    return value

def login_template(fields):
    if not isinstance(fields, dict) or set(fields) != {"title", "username", "email", "password", "urls"}:
        raise ValueError("Invalid login template")
    urls = fields["urls"]
    if not isinstance(urls, list) or len(urls) > 5:
        raise ValueError("Invalid URLs")
    return {"title": field_text(fields["title"], 512, True),
            "username": field_text(fields["username"], 1024),
            "email": field_text(fields["email"], 1024),
            "password": field_text(fields["password"], 4096),
            "urls": [field_text(url, 2048, True) for url in urls]}

def edit_fields(fields):
    if not isinstance(fields, dict) or not fields or not set(fields) <= set(EDIT_FIELDS):
        raise ValueError("Invalid editable fields")
    return {name: field_text(fields[name], 512 if name == "title" else 1024, name == "title")
            for name in EDIT_FIELDS if name in fields}

def note_template(fields):
    if not isinstance(fields, dict) or set(fields) != {"title", "note"}:
        raise ValueError("Invalid note template")
    note = fields["note"]
    if (not isinstance(note, str) or len(note.encode("utf-8")) > 6000
            or any((ord(c) < 32 and c not in "\n\r\t") or ord(c) == 127 for c in note)):
        raise ValueError("Invalid note")
    return {"title": field_text(fields["title"], 512, True), "note": note}

def generator_args(fields):
    if not isinstance(fields, dict) or set(fields) != {"mode","length","numbers","uppercase","symbols"}:
        raise ValueError("Invalid generator settings")
    mode, length = fields["mode"], fields["length"]
    if type(length) != int or any(type(fields[k]) != bool for k in ("numbers","uppercase","symbols")):
        raise ValueError("Invalid generator settings")
    flag = lambda name: str(fields[name]).lower()
    if mode == "random" and 16 <= length <= 64:
        return ["password","generate","random","--length",str(length),"--numbers",flag("numbers"),
                "--uppercase",flag("uppercase"),"--symbols",flag("symbols")]
    if mode == "passphrase" and 4 <= length <= 10:
        return ["password","generate","passphrase","--count",str(length),"--separator","hyphens",
                "--capitalize",flag("uppercase"),"--numbers",flag("numbers")]
    raise ValueError("Invalid generator settings")

def generated_value(raw, fields):
    value = raw.decode("utf-8").rstrip("\r\n")
    field_text(value, 512, True)
    if fields["mode"] == "random" and len(value) != fields["length"]:
        raise ValueError("Unexpected generated password")
    if fields["mode"] == "passphrase" and len(value.split("-")) != fields["length"]:
        raise ValueError("Unexpected generated passphrase")
    return {"value": value}

def totp_value(uri, now=None):
    # RFC 6238: preserve URI-specific period, digest and digits. Never return the seed.
    if not isinstance(uri, str) or len(uri) > 8192:
        raise ValueError("Invalid TOTP URI")
    parsed = urlsplit(uri)
    if parsed.scheme.lower() != "otpauth" or parsed.netloc.lower() != "totp":
        raise ValueError("Unsupported TOTP URI")
    options = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=32)
    if any(len(values) != 1 for values in options.values()):
        raise ValueError("Ambiguous TOTP URI")
    get = lambda name, default: options.get(name, [default])[0]
    digest = {"SHA1":hashlib.sha1,"SHA256":hashlib.sha256,"SHA512":hashlib.sha512}.get(get("algorithm","SHA1").upper())
    digits, period = int(get("digits","6")), int(get("period","30"))
    encoded = get("secret","").upper().rstrip("=")
    if not digest or digits not in (6,8) or not 15 <= period <= 300 or not re.fullmatch(r"[A-Z2-7]{1,512}",encoded):
        raise ValueError("Unsupported TOTP parameters")
    try:
        key = base64.b32decode(encoded + "=" * (-len(encoded) % 8))
    except (ValueError, binascii.Error):
        raise ValueError("Invalid TOTP seed") from None
    now = time.time() if now is None else now
    counter = int(now // period)
    mac = hmac.new(key, struct.pack(">Q",counter), digest).digest()
    offset = mac[-1] & 15
    code = (int.from_bytes(mac[offset:offset+4],"big") & 0x7fffffff) % (10**digits)
    return {"code":str(code).zfill(digits), "expires_ms":(counter+1)*period*1000}

def alias_prefix(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?", value):
        raise ValueError("Invalid alias prefix")
    return value

def alias_address(value):
    if (not isinstance(value, str) or not value.isascii() or len(value) > 254
            or not re.fullmatch(r"[^\s@<>]+@[^\s@<>]+", value)
            or any(ord(c) < 33 or ord(c) == 127 for c in value)):
        raise ValueError("Invalid alias address")
    return value

def created_alias(raw):
    # CLI 2.8.2 returns {"id": "...", "alias": "..."}. Never send raw output.
    result = json.loads(raw)
    identifier(result["id"])
    return {"alias": alias_address(result["alias"])}

def operation(req):
    kind = req.get("kind")
    if kind == "vaults" and set(req) == {"kind"}:
        return ["vault", "list", "--output", "json"]
    if kind == "items" and set(req) == {"kind", "share"}:
        return ["item", "list", "--share-id", identifier(req["share"]), "--filter-state", "active", "--output", "json"]
    if kind in ("detail", "reveal", "reveal-note", "totp") and set(req) == {"kind", "share", "item"}:
        return ["item", "view", "--share-id", identifier(req["share"]), "--item-id", identifier(req["item"]), "--output", "json"]
    if kind == "create-login" and set(req) == {"kind", "share", "fields"}:
        login_template(req["fields"])
        return ["item", "create", "login", "--share-id", identifier(req["share"]), "--from-template", "-"]
    if kind == "create-alias" and set(req) == {"kind","share","fields"}:
        fields = req["fields"]
        if not isinstance(fields, dict) or set(fields) != {"prefix"}:
            raise ValueError("Invalid alias options")
        return ["item","alias","create","--share-id",identifier(req["share"]),
                "--prefix",alias_prefix(fields["prefix"]),"--output","json"]
    if kind == "create-note" and set(req) == {"kind", "share", "fields"}:
        note_template(req["fields"])
        return ["item", "create", "note", "--share-id", identifier(req["share"]), "--from-template", "-"]
    if kind == "generate" and set(req) == {"kind", "fields"}:
        return generator_args(req["fields"])
    if kind == "edit-login" and set(req) == {"kind", "share", "item", "fields"}:
        fields = edit_fields(req["fields"])
        args = ["item", "update", "--share-id", identifier(req["share"]), "--item-id", identifier(req["item"])]
        for name, value in fields.items():
            args.extend(["--field", name + "=" + value])
        return args
    if kind == "trash-login" and set(req) == {"kind", "share", "item"}:
        return ["item", "trash", "--share-id", identifier(req["share"]), "--item-id", identifier(req["item"])]
    if kind == "lock" and set(req) == {"kind"}:
        return ["session", "lock"]
    raise ValueError("Unsupported operation")

def subset(obj, keys):
    return {k: obj[k] for k in keys if k in obj}

def sanitize(kind, root):
    if kind == "vaults":
        return {"vaults": [subset(v, ("name", "share_id")) for v in root["vaults"]]}
    if kind == "items":
        return {"items": [subset(i, ("id", "share_id", "title", "item_type")) for i in root["items"]]}
    if kind in ("detail", "reveal", "reveal-note", "totp"):
        item = root["item"]
        outer = item["content"]
        content = outer.get("content", {})
        login = content.get("Login") if isinstance(content, dict) else None
        is_login = isinstance(login, dict)
        is_note = content == "Note" or (isinstance(content, dict) and "Note" in content)
        is_alias = content == "Alias" or (isinstance(content, dict) and "Alias" in content)
        result = {"item":{"id":item["id"],"share_id":item["share_id"],
                          "content":{"title":outer.get("title",""),"content":{}}}}
        safe = result["item"]["content"]
        if kind == "detail":
            safe["is_login"] = is_login
            safe["is_note"] = is_note
            safe["is_alias"] = is_alias
            if is_alias:
                try:
                    safe["alias_email"] = alias_address(item.get("alias_email"))
                except ValueError:
                    pass
            safe["has_totp"] = is_login and bool(login.get("totp_uri"))
            if is_login:
                safe["content"]["Login"] = subset(login, ("email","username","urls"))
        elif kind == "reveal" and is_login:
            safe["content"]["Login"] = subset(login, ("password",))
        elif kind == "reveal-note" and is_note:
            note = outer.get("note","")
            if not isinstance(note,str) or len(note.encode("utf-8")) > 65536:
                raise ValueError("Unsupported note")
            safe["note"] = note
        elif kind == "totp" and is_login:
            safe["totp"] = totp_value(login.get("totp_uri"))
        else:
            raise ValueError("Unsupported item operation")
        return result
    return {}

def respond(conn, value):
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(data) > MAX_RESPONSE:
        data = b'{"ok":false,"error":"Response too large."}\n'
    conn.sendall(data)

class AccessGate:
    """Memory-only access state; fail closed after restart, lock or inactivity."""
    def __init__(self, clock=time.monotonic, timeout=300):
        self.clock, self.timeout = clock, timeout
        self.deadline = None
        self.recent = []

    def allowed(self):
        if self.deadline is not None and self.clock() >= self.deadline:
            self.close()
        return self.deadline is not None

    def open(self):
        self.deadline = self.clock() + self.timeout

    def close(self):
        self.deadline = None
        self.recent.clear()

    def remember(self, share, item):
        key=(share,item)
        self.recent=[key]+[old for old in self.recent if old!=key]
        del self.recent[20:]

GATE = AccessGate()
QUICK = QuickAccess()
QUICK_OWNER_ID = None
KEYBOARD_ENABLED = False
KEYBOARD_LAST_ATTEMPT = -1000000.0
KEYBOARD_FIELDS = frozenset(("username","email","password","totp"))

LOCKED = "Passfish is locked. Use Unlock session (or sign in for a new session)."

def safe_error(output):
    low = output.lower()
    if b"session already has a lock" in low:
        return "A lock code is already configured. Select Unlock session to enter it."
    if b"session is locked" in low:
        return LOCKED
    if b"session has no lock" in low or b"session does not have a lock" in low:
        return "No lock code is configured. Set session lock first, or sign out and sign in again."
    if b"there is no session" in low or b"requires an authenticated client" in low:
        return "No authenticated session. Sign in to Proton Pass."
    return "Proton Pass operation failed. Check the session and connection; use terminal recovery if needed."

def verified_cli():
    return cli_install.verify(CLI)

def select_cli():
    global CLI
    CLI = MANAGED_CLI if cli_install.verify(MANAGED_CLI) else LEGACY_CLI
    if not cli_install.verify(CLI):
        CLI = MANAGED_CLI

def cli_call(args, payload=None):
    if not verified_cli():
        raise OSError("Verified Proton CLI unavailable")
    source = {"stdin": subprocess.DEVNULL} if payload is None else {"input": payload}
    return subprocess.run([str(CLI)] + args, env=environment(), **source,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25, check=False)

def active_login(root, req):
    try:
        item = root["item"]
        return (item["id"] == req["item"] and item["share_id"] == req["share"]
                and item["state"].lower() == "active"
                and isinstance(item["content"]["content"]["Login"], dict))
    except (AttributeError, KeyError, TypeError):
        return False

def native_marker():
    return SESSION.parent / "native-state" / NATIVE_MARKER

def native_marker_present():
    # A dangling symlink is also an unsafe marker and blocks destructive
    # authentication until the user explicitly forgets the backup.
    paths = (native_marker(), SESSION / NATIVE_MARKER)
    return any(path.exists() or path.is_symlink() for path in paths)

def remove_native_markers():
    for path in (native_marker(), SESSION / NATIVE_MARKER):
        try:
            path.unlink()
        except FileNotFoundError:
            continue
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

def auth_begin(kind):
    global KEYBOARD_ENABLED, NATIVE_KEY_READY
    if not verified_cli():
        GATE.close()
        return "Install the verified Proton Pass CLI in Settings first."
    if kind in ("login","logout"):
        QUICK.clear()
        KEYBOARD_ENABLED = False
    GATE.close()
    # Never run a login/unlock/create-lock command that could cause CLI to
    # destroy an encrypted session whose native key still needs restoring.
    if kind == "login" and native_marker_present():
        return "Native restore backup is enabled. Restore the session or forget the backup before signing in."
    if kind in ("unlock","create-lock") and native_marker_present() and not NATIVE_KEY_READY:
        return "Restore the native Proton key before unlocking the session."
    if kind == "logout":
        NATIVE_KEY_READY = False
        try:
            remove_native_markers()
        except OSError:
            return "Could not disable the old native restore marker; session unchanged."
    if kind != "unlock":
        return None
    # Proton unlock on an already-unlocked session is a successful no-op.
    # Force the server lock before allowing a code verification attempt.
    try:
        result = cli_call(["session", "lock"])
    except (OSError, subprocess.TimeoutExpired):
        return "Could not activate the Proton session lock. Passfish remains locked."
    if result.returncode:
        return safe_error(result.stderr + result.stdout)
    return None

def auth_finish(kind, status, challenged, submitted, output):
    if status != 0:
        return False, safe_error(output)
    if kind in ("login", "unlock"):
        if not challenged or (kind == "unlock" and not submitted):
            return False, "No authentication challenge was completed. Passfish remains locked; unlock or sign out and sign in again."
        GATE.open()
    return True, None

def standard(conn, req):
    secure_directory(SESSION)
    try:
        args = operation(req)
    except (ValueError, TypeError, UnicodeError):
        respond(conn, {"ok": False, "error": "Invalid or unsupported request."})
        return
    kind = req["kind"]
    if kind == "lock":
        GATE.close()
        if native_marker_present() and not NATIVE_KEY_READY:
            respond(conn, {"ok":False,"error":"Restore the saved session before issuing Proton commands."})
            return
    elif not GATE.allowed():
        respond(conn, {"ok": False, "error": LOCKED})
        return
    try:
        if kind in ("edit-login", "trash-login"):
            check = cli_call(operation({"kind": "detail", "share": req["share"], "item": req["item"]}))
            if check.returncode:
                GATE.close()
                respond(conn, {"ok": False, "error": safe_error(check.stderr + check.stdout)})
                return
            try:
                valid = len(check.stdout) <= MAX_RESPONSE and active_login(json.loads(check.stdout), req)
            except (ValueError, TypeError):
                valid = False
            if not valid:
                respond(conn, {"ok": False, "error": "Only active login entries can be changed."})
                return
            if not GATE.allowed():
                respond(conn, {"ok": False, "error": LOCKED})
                return
        if kind in ("create-login","create-note"):
            # Never put new credentials into process arguments or a temporary file.
            template = login_template if kind == "create-login" else note_template
            payload = json.dumps(template(req["fields"]), ensure_ascii=True).encode("utf-8")
            run = cli_call(args, payload)
        else:
            run = cli_call(args)
    except (OSError, subprocess.TimeoutExpired):
        GATE.close()
        message = ("Write outcome unknown. Unlock and refresh before trying again." if kind in MUTATIONS
                   else "CLI request failed or timed out. Passfish remains locked.")
        respond(conn, {"ok": False, "error": message})
        return
    if run.returncode:
        GATE.close()
        message = safe_error(run.stderr + run.stdout)
        if kind == "create-alias":
            message += " Check the vault before retrying; the alias may already exist."
        respond(conn, {"ok": False, "error": message})
        return
    if kind == "lock":
        respond(conn, {"ok": True, "data": {}})
        return
    if kind in MUTATIONS:
        # A successful write is already committed; do not retry automatically or return CLI output.
        if not GATE.allowed():
            # A write may have succeeded, but the local gate has expired.
            respond(conn, {"ok": False, "error": "Write completed or may have completed. Unlock and refresh."})
            return
        GATE.open()
        data = {}
        if kind == "create-alias":
            try:
                if len(run.stdout) <= MAX_RESPONSE:
                    data = created_alias(run.stdout)
            except (ValueError, TypeError, KeyError, AttributeError):
                pass
        respond(conn, {"ok": True, "data": data})
        return
    if len(run.stdout) > MAX_RESPONSE:
        respond(conn, {"ok": False, "error": "CLI response too large."})
        return
    try:
        data = generated_value(run.stdout, req["fields"]) if kind == "generate" else sanitize(kind, json.loads(run.stdout))
    except (TypeError, ValueError, KeyError, AttributeError):
        respond(conn, {"ok": False, "error": "Unsupported CLI response."})
        return
    if not GATE.allowed():
        respond(conn, {"ok": False, "error": LOCKED})
        return
    # A live TOTP display must not keep the app unlocked indefinitely.
    if kind != "totp":
        GATE.open()
    respond(conn, {"ok": True, "data": data})

INTERACTIVE = {
    "login": ["login"],
    "unlock": ["session", "unlock"],
    "create-lock": ["session", "create-lock", "--idle-timeout", "300"],
    "logout": ["logout"],
}

def terminal(conn, kind):
    secure_directory(SESSION)
    if kind == "logout" and native_marker_present() and verified_cli():
        # Same removal policy for terminal sign-out. Native prompts are still
        # owned by Sailfish; do not route their passphrases through the PTY.
        for action in (("restore","forget") if not NATIVE_KEY_READY else ("forget",)):
            GATE.close()
            conn.sendall(("Complete Sailfish security dialogue ("+action+").\r\n").encode("ascii"))
            ok,message=native_key_action(action)
            if not ok:
                conn.sendall(message+b"\r\n[Passfish backend: command exit 1]\r\n")
                return
    error = auth_begin(kind)
    if error:
        conn.sendall(("\r\n" + error + "\r\n[Passfish backend: command exit 1]\r\n").encode())
        return
    args = INTERACTIVE[kind]
    # A genuine PTY handles the official CLI's browser flow and hidden prompts.
    # No login output is written to the service log or disk.
    pid, master = pty.fork()
    if pid == 0:
        try:
            if not verified_cli(): os._exit(126)
            os.execve(str(CLI), [str(CLI)] + args, environment())
        except OSError:
            os._exit(127)
    status = None
    diagnostic = b""
    challenged = submitted = False
    try:
        conn.settimeout(10)
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            ready, _, _ = select.select([conn, master], [], [], 1)
            if conn in ready:
                b = conn.recv(4096)
                if not b:
                    break
                if kind == "unlock" and challenged and b.strip():
                    submitted = True
                os.write(master, b)
            if master in ready:
                try:
                    b = os.read(master, 4096)
                except OSError as e:
                    if e.errno != errno.EIO:
                        raise
                    break
                if not b:
                    break
                diagnostic = (diagnostic + b)[-16384:]
                if kind == "unlock" and b"Enter lock code:" in diagnostic:
                    challenged = True
                if kind == "login":
                    challenged = challenged or any(approved_url(m.group()) for m in URL_RE.finditer(diagnostic))
                conn.sendall(b)
        # PTY closure normally means the CLI exited. Do not wait indefinitely.
        for _ in range(10):
            found, st = os.waitpid(pid, os.WNOHANG)
            if found == pid:
                status = st
                break
            time.sleep(0.05)
        if status is not None:
            code = os.waitstatus_to_exitcode(status)
            ok, error = auth_finish(kind, code, challenged, submitted, diagnostic)
            if not ok and code == 0:
                conn.sendall(("\r\n" + error + "\r\n").encode())
                code = 1
            conn.sendall(("\r\n[Passfish backend: command exit %d]\r\n" % code).encode())
    finally:
        if quick_credential is not None:
            quick_credential[:] = b"\x00" * len(quick_credential)
        os.close(master)
        if status is None:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                os.waitpid(pid, 0)
            except ChildProcessError:
                pass

GUI_ACTIONS = {"gui-" + k: v for k, v in INTERACTIVE.items()}
PROMPTS = {
    "gui-login": [(b"Enter Pass extra password:", "extra-password")],
    "gui-unlock": [(b"Enter lock code:", "lock-code")],
    "gui-create-lock": [(b"Re-enter lock code:", "confirm-lock-code"), (b"Enter lock code:", "lock-code")],
}
URL_RE = re.compile(rb"(?m)^https://[^\r\n ]+\r?\n")

def approved_url(raw):
    try:
        value = raw.decode("ascii").strip()
        url = urlsplit(value)
        if (url.scheme == "https" and url.netloc == "account.proton.me" and
                url.path == "/desktop/login" and url.query == "app=pass" and
                url.fragment.startswith("payload=") and len(url.fragment) > 8 and
                len(value) <= 8192 and all(33 <= ord(c) <= 126 for c in value)):
            return value
    except (ValueError, UnicodeError):
        pass
    return None

def next_auth_event(buffer, kind):
    # Return only known prompt types and a strictly validated official login URL.
    # Never forward arbitrary command output to the graphical application.
    matches = []
    if kind == "gui-login":
        m = URL_RE.search(buffer)
        if m:
            matches.append((m.start(), m.end(), "url", approved_url(m.group())))
    for token, name in PROMPTS.get(kind, []):
        pos = buffer.find(token)
        if pos >= 0:
            matches.append((pos, pos + len(token), "prompt", name))
    if not matches:
        return buffer[-16384:], None
    _, end, typ, value = min(matches, key=lambda x: x[0])
    if value is None:
        return buffer[end:], None
    return buffer[end:], {"event": typ, "value": value}

def auth_input(req, awaiting):
    if not awaiting or set(req) != {"kind", "value"} or req["kind"] != "input":
        raise ValueError("Unexpected auth input")
    value = req["value"]
    if not isinstance(value, str) or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid auth input")
    data = value.encode("utf-8")
    if len(data) > 1024:
        raise ValueError("Oversize auth input")
    return data + b"\n"

def gui_terminal(conn, kind):
    global QUICK_OWNER_ID
    secure_directory(SESSION)
    action = kind[4:]
    if not verified_cli():
        native_ui_done(conn,False,"Install the verified Proton Pass CLI in Settings first.")
        return
    if not prepare_native_auth(conn,action):
        return
    error = auth_begin(action)
    if error:
        native_ui_done(conn,False,error)
        return
    args = GUI_ACTIONS[kind]
    pid, master = pty.fork()
    if pid == 0:
        try:
            if not verified_cli(): os._exit(126)
            os.execve(str(CLI), [str(CLI)] + args, environment())
        except OSError:
            os._exit(127)
    status = None
    buffer = b""
    diagnostic = b""
    challenged = submitted = False
    awaiting = None
    quick_credential = None
    try:
        # Ensure nothing typed through the graphical path is echoed by the PTY.
        attrs = termios.tcgetattr(master)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(master, termios.TCSANOW, attrs)
        conn.settimeout(10)
        deadline = time.monotonic() + 650
        while time.monotonic() < deadline:
            ready, _, _ = select.select([conn, master], [], [], 1)
            if conn in ready:
                # EOF or invalid request cancels the command.
                req = request(conn)
                data = auth_input(req, awaiting)
                if action == "unlock" and awaiting == "lock-code":
                    submitted = True
                    if QUICK.configured():
                        quick_credential = bytearray(data[:-1])
                awaiting = None
                while data:
                    count = os.write(master, data)
                    data = data[count:]
            if master in ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                diagnostic = (diagnostic + chunk)[-16384:]
                buffer += chunk
                while True:
                    old = buffer
                    buffer, event = next_auth_event(buffer, kind)
                    if event is not None:
                        if event["event"] == "prompt":
                            awaiting = event["value"]
                            if action == "unlock" and awaiting == "lock-code":
                                challenged = True
                        elif event["event"] == "url" and action == "login":
                            challenged = True
                        respond(conn, event)
                    if buffer == old:
                        break
                    # Continue if a recognized or suppressed URL/prompt was consumed.
                    if not buffer:
                        break
        for _ in range(20):
            found, st = os.waitpid(pid, os.WNOHANG)
            if found == pid:
                status = st
                break
            time.sleep(0.05)
        code = os.waitstatus_to_exitcode(status) if status is not None else -1
        ok, error = auth_finish(action, code, challenged, submitted, diagnostic)
        if action == "unlock" and QUICK.configured():
            if ok and quick_credential:
                QUICK.reactivate(bytes(quick_credential))
                QUICK_OWNER_ID = peer_identity(conn)
                if QUICK_OWNER_ID is None:
                    QUICK.clear()
            elif not ok:
                QUICK.clear()
        native_ui_done(conn,ok,error)
    except (ValueError, OSError, UnicodeError):
        pass
    finally:
        os.close(master)
        if status is None:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            try:
                os.waitpid(pid, 0)
            except ChildProcessError:
                pass

def quick_protect_new_process(peer_pid):
    # Do not inherit an unlocked UI gate across a newly launched app process.
    if QUICK.configured() and (peer_pid is None or peer_pid != QUICK_OWNER_ID):
        GATE.close()


def quick_operation(conn, req, peer_pid=None):
    """Authorized app-only PIN requests; never log input or cached credentials."""
    global QUICK_OWNER_ID
    kind = req.get("kind")
    if kind == "quick-status" and set(req) == {"kind"}:
        respond(conn, {"ok": True, "data": {"configured": QUICK.configured(), "available": QUICK.enabled()}})
        return
    if kind == "quick-protect" and set(req) == {"kind"}:
        if QUICK.configured():
            GATE.close()
        respond(conn, {"ok": True})
        return
    if kind == "quick-disable" and set(req) == {"kind"}:
        QUICK_OWNER_ID = None
        QUICK.clear()
        respond(conn, {"ok": True})
        return
    if kind == "quick-setup" and set(req) == {"kind", "pin", "code"}:
        pin, code = req.get("pin"), req.get("code")
        if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{6}", pin) or not isinstance(code, str):
            respond(conn, {"ok": False, "error": "Enter a six-digit PIN and your session lock code."})
            return
        if not code or len(code.encode("utf-8")) > 1024 or any(ord(ch) < 32 or ord(ch) == 127 for ch in code):
            respond(conn, {"ok": False, "error": "Invalid session lock code."})
            return
        ok, error = keyboard_unlock(code)
        if not ok:
            QUICK.clear()
            respond(conn, {"ok": False, "error": error or "Session unlock failed."})
            return
        QUICK.enroll(pin.encode("ascii"), code.encode("utf-8"))
        QUICK_OWNER_ID = peer_pid
        respond(conn, {"ok": True})
        return
    if kind == "quick-unlock" and set(req) == {"kind", "pin"}:
        pin = req.get("pin")
        if not isinstance(pin, str) or not re.fullmatch(r"[0-9]{6}", pin):
            respond(conn, {"ok": False, "error": "Enter a six-digit PIN."})
            return
        credential = QUICK.unlock(pin.encode("ascii"))
        if credential is None:
            respond(conn, {"ok": False, "error": "PIN incorrect or quick access expired; use the session lock code."})
            return
        try:
            ok, error = keyboard_unlock(credential.decode("utf-8"))
            if not ok and error != "Please wait before trying again.":
                QUICK.clear()
            if ok:
                QUICK_OWNER_ID = peer_pid
            respond(conn, {"ok": ok, "error": error if not ok else None})
        finally:
            credential[:] = b"\x00" * len(credential)
        return
    respond(conn, {"ok": False, "error": "Invalid quick access request."})

def keyboard_reply(conn, data=None, error=None):
    if error:
        respond(conn, {"ok":False,"error":error})
    else:
        respond(conn, {"ok":True,"data":data or {}})

def keyboard_unlock(value):
    # One code, one official PTY challenge, no command-line arguments or retries.
    global KEYBOARD_LAST_ATTEMPT
    payload = auth_input({"kind":"input","value":value},"lock-code")
    now = time.monotonic()
    if now - KEYBOARD_LAST_ATTEMPT < 3:
        return False, "Please wait before trying again."
    KEYBOARD_LAST_ATTEMPT = now
    error = auth_begin("unlock")
    if error:
        return False, error
    pid, master = pty.fork()
    if pid == 0:
        try:
            if not verified_cli(): os._exit(126)
            os.execve(str(CLI), [str(CLI),"session","unlock"], environment())
        except OSError:
            os._exit(127)
    status = None
    challenged = submitted = False
    diagnostic = b""
    deadline = time.monotonic()+25
    try:
        attrs=termios.tcgetattr(master)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(master,termios.TCSANOW,attrs)
        while time.monotonic()<deadline:
            ready,_,_=select.select([master],[],[],0.25)
            if ready:
                try:
                    chunk=os.read(master,4096)
                except OSError as exc:
                    if exc.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                diagnostic=(diagnostic+chunk)[-16384:]
                if not submitted and b"Enter lock code:" in diagnostic:
                    challenged=True
                    offset=0
                    while offset<len(payload):
                        written=os.write(master,payload[offset:])
                        if written<=0:
                            raise OSError("PTY write failed")
                        offset+=written
                    submitted=True
            found,st=os.waitpid(pid,os.WNOHANG)
            if found==pid:
                status=st
                break
        if status is None:
            for _ in range(10):
                found,st=os.waitpid(pid,os.WNOHANG)
                if found==pid:
                    status=st
                    break
                time.sleep(0.05)
        if status is None:
            return False,"Unlock timed out. Passfish remains locked."
        return auth_finish("unlock",os.waitstatus_to_exitcode(status),challenged,submitted,diagnostic)
    except OSError:
        GATE.close()
        return False,"Unlock failed. Passfish remains locked."
    finally:
        os.close(master)
        if status is None:
            try: os.killpg(pid,signal.SIGKILL)
            except ProcessLookupError:
                try: os.kill(pid,signal.SIGKILL)
                except ProcessLookupError: pass
            try: os.waitpid(pid,0)
            except ChildProcessError: pass

def web_origin(value):
    """Strict HTTP(S) scheme/host/effective port only; never return paths."""
    if not isinstance(value,str) or not value or len(value)>8192:
        return ""
    if any(ord(c)<=32 or ord(c)==127 for c in value) or "\\" in value:
        return ""
    try:
        u=urlsplit(value)
        if u.scheme not in ("https","http") or not u.hostname or u.username is not None or u.password is not None:
            return ""
        host=u.hostname.encode("idna").decode("ascii").lower()
        if ":" in host:
            import ipaddress
            host="["+str(ipaddress.IPv6Address(host))+"]"
        elif not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host) or ".." in host:
            return ""
        port=u.port
        if port==0:
            return ""
        default=443 if u.scheme=="https" else 80
        return u.scheme+"://"+host+(":"+str(port) if port is not None and port!=default else "")
    except (ValueError,UnicodeError):
        return ""

def saved_browser_origin(path=None):
    # Read just the saved active tab; private tabs can be absent and data can lag.
    # No privilege change, full URL disclosure or persistent browser history.
    path=path or Path.home()/".local/share/org.sailfishos/browser/sailfish-browser.sqlite"
    try:
        if not path.is_file() or path.is_symlink():
            return ""
        con=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=0.5)
        try:
            con.execute("PRAGMA query_only=ON")
            row=con.execute("""SELECT l.url FROM settings s
                JOIN tab t ON t.tab_id=CAST(s.value AS INTEGER)
                JOIN tab_history h ON h.id=t.tab_history_id
                JOIN link l ON l.link_id=h.link_id
                WHERE s.name='activeTabId' LIMIT 1""").fetchone()
            return web_origin(row[0]) if row else ""
        finally:
            con.close()
    except (OSError,sqlite3.Error,ValueError):
        return ""

def url_field_origins(raw):
    # Official CLI single field output; only accept bare URL values or a
    # JSON string/list of strings. Never inspect unrelated full item fields.
    if len(raw)>32768:
        return set()
    try:
        text=raw.decode("utf-8").strip()
    except UnicodeError:
        return set()
    try:
        decoded=json.loads(text)
    except ValueError:
        decoded=text.splitlines()
    if isinstance(decoded,str):
        decoded=[decoded]
    if not isinstance(decoded,list) or len(decoded)>50:
        return set()
    return {origin for value in decoded if (origin:=web_origin(value))}

def keyboard_operation(conn, req):
    global KEYBOARD_ENABLED
    kind=req.get("kind")
    if kind=="kbd-disable" and set(req)=={"kind"}:
        KEYBOARD_ENABLED=False
        GATE.recent.clear()
        keyboard_reply(conn)
        return
    if kind=="kbd-enable" and set(req)=={"kind"}:
        KEYBOARD_ENABLED=False
        if not GATE.allowed():
            keyboard_reply(conn,error=LOCKED)
            return
        # Require a configured server lock; actually activate it before opting in.
        error=auth_begin("unlock")
        if error:
            keyboard_reply(conn,error=error)
            return
        KEYBOARD_ENABLED=True
        keyboard_reply(conn)
        return
    if kind=="kbd-status" and set(req)=={"kind"}:
        keyboard_reply(conn,{"enabled":KEYBOARD_ENABLED,"unlocked":KEYBOARD_ENABLED and GATE.allowed()})
        return
    if not KEYBOARD_ENABLED:
        keyboard_reply(conn,error="Enable keyboard access in Passfish first.")
        return
    if kind=="kbd-unlock" and set(req)=={"kind","code"}:
        try:
            ok,error=keyboard_unlock(req["code"])
        except (ValueError,TypeError,UnicodeError,OSError):
            GATE.close()
            ok,error=False,"Invalid lock code or unlock failed."
        keyboard_reply(conn,{"unlocked":True} if ok else None,error if not ok else None)
        return
    if not GATE.allowed():
        keyboard_reply(conn,error=LOCKED)
        return
    if kind=="kbd-site" and set(req)=={"kind"}:
        keyboard_reply(conn,{"origin":saved_browser_origin()})
        return
    if kind=="kbd-match-site" and set(req)=={"kind","share","item","origin"}:
        try:
            share=identifier(req["share"])
            item=identifier(req["item"])
            origin=web_origin(req["origin"])
            if not origin or origin!=req["origin"] or origin!=saved_browser_origin():
                keyboard_reply(conn,error="Saved browser tab changed or is unavailable.")
                return
            # The CLI resolves only the standard URL field; never fetch all
            # login passwords or notes for website matching.
            result=cli_call(["item","view","--share-id",share,"--item-id",item,
                             "--field","url","--output","human"])
            if not GATE.allowed():
                keyboard_reply(conn,error=LOCKED)
                return
            if origin!=saved_browser_origin():
                keyboard_reply(conn,error="Saved browser tab changed or is unavailable.")
                return
            if result.returncode:
                low=(result.stderr+result.stdout).lower()
                if any(msg in low for msg in (b"session is locked",b"no session",b"authenticated client")):
                    GATE.close()
                    keyboard_reply(conn,error=LOCKED)
                    return
                keyboard_reply(conn,{"match":False,"available":False})
                return
            urls=url_field_origins(result.stdout)
            keyboard_reply(conn,{"match":origin in urls,"available":bool(urls)})
        except (ValueError,TypeError,UnicodeError,OSError,subprocess.TimeoutExpired):
            keyboard_reply(conn,error="Website check failed. Search manually.")
        return
    if kind=="kbd-recent" and set(req)=={"kind"}:
        # Return only references; no persistent history or secret material.
        keyboard_reply(conn,{"items":[{"share_id":s,"id":i} for s,i in GATE.recent]})
        return
    try:
        if kind=="kbd-vaults" and set(req)=={"kind"}:
            args=operation({"kind":"vaults"})
        elif kind=="kbd-items" and set(req)=={"kind","share"}:
            args=operation({"kind":"items","share":req["share"]})+["--filter-type","login"]
        elif kind=="kbd-field" and set(req)=={"kind","share","item","field"} and req["field"] in KEYBOARD_FIELDS:
            args=operation({"kind":"detail","share":req["share"],"item":req["item"]})
        else:
            raise ValueError("Unsupported keyboard operation")
    except (ValueError,TypeError):
        keyboard_reply(conn,error="Unsupported keyboard request.")
        return
    try:
        result=cli_call(args)
        if result.returncode:
            GATE.close()
            keyboard_reply(conn,error=safe_error(result.stderr+result.stdout))
            return
        if len(result.stdout)>MAX_RESPONSE:
            raise ValueError("Response too large")
        root=json.loads(result.stdout)
        if kind=="kbd-vaults":
            data=sanitize("vaults",root)
        elif kind=="kbd-items":
            data={"items":[subset(i,("id","share_id","title")) for i in root["items"]
                           if i["share_id"]==req["share"] and str(i["item_type"]).lower()=="login"
                           and str(i.get("state","")).lower()=="active"]}
        else:
            if not active_login(root,req):
                raise ValueError("Not active login")
            login=root["item"]["content"]["content"]["Login"]
            key=req["field"]
            if key=="totp":
                otp=totp_value(login.get("totp_uri"))
                data={"value":otp["code"],"expires_ms":otp["expires_ms"]}
            else:
                value=login.get(key)
                if not isinstance(value,str) or not value or len(value.encode("utf-8"))>8192:
                    raise ValueError("No field")
                # Never commit newlines/control characters which could submit a form.
                if any(ord(c)<32 or ord(c)==127 for c in value):
                    raise ValueError("Unsafe input")
                data={"value":value}
        if not GATE.allowed():
            keyboard_reply(conn,error=LOCKED)
            return
        GATE.open()
        if kind=="kbd-field":
            GATE.remember(req["share"],req["item"])
        keyboard_reply(conn,data)
    except (OSError,subprocess.TimeoutExpired):
        GATE.close()
        keyboard_reply(conn,error="Keyboard request failed; unlock again.")
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError):
        keyboard_reply(conn,error="Requested login field is unavailable or unsupported.")

# Diagnostics only. Never read a kernel key's payload, start Proton, or print
# arbitrary key descriptions. The known description is derived from the
# private session directory and current upstream CLI source.
def keyring_metadata(lines, session_path):
    scoped = "cli-local-key:" + hashlib.sha256(os.fsencode(session_path)).hexdigest()
    known = {"keyring-rs:" + scoped + "@ProtonPassCLI",
             "keyring-rs:cli-local-key@ProtonPassCLI",
             "keyring:ProtonPassCLI@" + scoped,
             "keyring:ProtonPassCLI@cli-local-key",
             "keyring:" + scoped + "@ProtonPassCLI",
             "keyring:cli-local-key@ProtonPassCLI"}
    result = {"scoped": 0, "legacy": 0, "other": 0}
    for line in lines:
        fields = line.split(None, 8)
        if len(fields) != 9 or fields[7] != "user":
            continue
        desc = fields[8].split(": ", 1)[0].strip()
        if desc in known:
            result["scoped" if scoped in desc else "legacy"] += 1
        elif "ProtonPassCLI" in desc and "cli-local-key" in desc:
            result["other"] += 1
    return result

PROBE_ACTIONS = frozenset(("storage-probe-write", "storage-probe-read", "storage-probe-delete"))

def service_diagnostic(conn, kind):
    # Only fixed-size status information leaves the service. No real key
    # material is accessed, transited or cached.
    if kind == "native-key-status":
        message = "Native restore marker: " + ("present" if native_marker_present() else "absent")
        message += "; kernel ready: " + ("yes" if NATIVE_KEY_READY else "no")
    elif kind == "keyring-check":
        try:
            with open("/proc/keys", encoding="utf-8", errors="replace") as stream:
                data = keyring_metadata(stream, str((SESSION / ".session").resolve()))
            message = ("Proton kernel key metadata: scoped=%d legacy=%d other=%d"
                       % (data["scoped"], data["legacy"], data["other"]))
        except (OSError, ValueError):
            message = "FAIL kernel key metadata unavailable"
    elif kind in PROBE_ACTIONS:
        action = kind.rsplit("-", 1)[1]
        try:
            output = subprocess.run([APP, "--native-service-collection-probe"],
                                    input=("custom-" + action + "\n").encode(),
                                    env=environment(), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=200, check=False)
            # Forward only the exact dummy probe fingerprint or delete result.
            line = output.stdout.strip()
            if output.returncode == 0 and (
                    re.fullmatch(rb"PASS native probe fingerprint: [0-9a-f]{64}", line)
                    or line == b"PASS native collection probe deleted"):
                message = line.decode("ascii")
            else:
                error = re.search(rb"FAIL native probe [a-z ]+ \(error ([0-9]{1,4})\)", output.stderr)
                message = ("FAIL service native probe (error " + error.group(1).decode() + ")"
                           if error else "FAIL service native probe")
        except (OSError, subprocess.TimeoutExpired):
            message = "FAIL service native probe unavailable or timed out"
    else:
        return
    conn.sendall((message + "\r\n").encode("ascii"))

NATIVE_ACTIONS = frozenset(("native-key-backup", "native-key-restore", "native-key-forget"))

def native_ui_status():
    return {"saved":native_marker_present(),
            "ready":NATIVE_KEY_READY,
            "unlocked":GATE.allowed(),
            "has_session":(SESSION / ".session" / "session.json").is_file(),
            "keyboard_enabled":KEYBOARD_ENABLED,
            "cli_available":verified_cli(),
            "quick_configured": QUICK.configured(),
            "quick_available": QUICK.enabled()}

def native_key_action(action):
    global KEYBOARD_ENABLED, NATIVE_KEY_READY
    if action not in ("backup","restore","forget"):
        return False, b"FAIL native Proton key operation"
    if action in ("backup","restore") and not verified_cli():
        return False,b"FAIL native Proton key verified CLI unavailable"
    if action == "backup" and not GATE.allowed():
        return False, b"FAIL native key backup: unlock Passfish first"
    if action == "restore":
        GATE.close()
        KEYBOARD_ENABLED = False
    if action == "forget":
        NATIVE_KEY_READY = False
    try:
        output = subprocess.run([APP, "--native-proton-key-helper"],
                                input=(action + "\n").encode("ascii"),
                                env=environment(), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=350, check=False)
        expected = {"backup": b"PASS native Proton key backed up",
                    "restore": b"PASS native Proton key restored",
                    "forget": b"PASS native Proton key backup removed"}[action]
        if output.returncode == 0 and output.stdout.strip() == expected:
            NATIVE_KEY_READY = action in ("backup", "restore")
            return True, expected
        # Only fixed helper failure statuses, never daemon or arbitrary text.
        match = re.fullmatch(rb"FAIL native Proton key [a-zA-Z0-9 ;()_-]{1,150}", output.stderr.strip())
        return False, match.group(0) if match else b"FAIL native Proton key operation"
    except (OSError, subprocess.TimeoutExpired):
        return False, b"FAIL native Proton key helper unavailable or timed out"

def native_key_operation(conn, kind):
    if kind in NATIVE_ACTIONS:
        _, message = native_key_action(kind.rsplit("-",1)[1])
        conn.sendall(message + b"\r\n")

def native_ui_prompt(conn, action):
    # Sailfish owns the custom passphrase dialog; never proxy its input
    # or its key data through the app's authentication socket.
    respond(conn, {"event":"native","value":action})
    ok,message=native_key_action(action)
    respond(conn, {"event":"native-end"})
    return ok,message

def native_ui_done(conn, ok, message=None):
    event={"event":"done","ok":ok,"status":native_ui_status()}
    if not ok and message:
        event["error"]=message.decode("ascii") if isinstance(message,bytes) else message
    respond(conn,event)

def prepare_native_auth(conn, action):
    if action not in ("unlock","logout") or not native_marker_present():
        return True
    if not NATIVE_KEY_READY:
        ok,message=native_ui_prompt(conn,"restore")
        if not ok:
            native_ui_done(conn,False,message)
            return False
    if action=="logout":
        # Delete the encrypted backup before normal official CLI logout.
        # A canceled removal leaves the gate closed and logout unperformed.
        GATE.close()
        ok,message=native_ui_prompt(conn,"forget")
        if not ok:
            native_ui_done(conn,False,message)
            return False
    return True

def native_ui_operation(conn, kind):
    action={"gui-native-backup":"backup","gui-native-forget":"forget"}.get(kind)
    if not action:
        return
    ok,message=native_ui_prompt(conn,action)
    native_ui_done(conn,ok,message)

def gui_install_cli(conn):
    global CLI
    GATE.close()
    respond(conn,{"event":"install"})
    try:
        if not verified_cli():
            cli_install.install(MANAGED_CLI)
            CLI=MANAGED_CLI
        if not verified_cli():
            raise RuntimeError("CLI verification failed")
    except (OSError,RuntimeError,ValueError,http.client.HTTPException):
        native_ui_done(conn,False,"Proton CLI installation failed. Check the internet connection and retry.")
        return
    native_ui_done(conn,True)

def development_probes_enabled():
    try:
        st=DEV_PROBE_FLAG.lstat()
        return stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022
    except OSError:
        return False

def main():
    if UID == 0:
        raise RuntimeError("Must run as normal user")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(4, 0, 0, 0, 0) != 0:  # PR_SET_DUMPABLE
        raise RuntimeError("Cannot protect backend memory")
    join_private_keyring()
    secure_directory(RUNTIME)
    secure_directory(SESSION)
    # Keep the setup UI available on first run if the CLI is absent.
    select_cli()
    # systemd owns one instance. Only remove a stale socket inside our private directory.
    if SOCKET.exists() or SOCKET.is_symlink():
        s = SOCKET.lstat()
        if not stat.S_ISSOCK(s.st_mode) or s.st_uid != UID:
            raise RuntimeError("Unsafe socket path")
        probe = socket.socket(socket.AF_UNIX)
        try:
            probe.settimeout(1)
            probe.connect(str(SOCKET))
        except ConnectionRefusedError:
            SOCKET.unlink()
        else:
            raise RuntimeError("Backend is already running")
        finally:
            probe.close()
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(SOCKET))
        os.chmod(SOCKET, 0o600)
        server.listen(4)
        server.settimeout(1)
        try:
            while True:
                QUICK.enabled()  # Wipe an expired cached credential while idle.
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(5)
                    try:
                        if not authorized(conn):
                            respond(conn, {"ok": False, "error": "Unauthorized backend client."})
                            continue
                        req = request(conn)
                        if isinstance(req.get("kind"),str) and req["kind"].startswith("quick-"):
                            identity = peer_identity(conn)
                            if identity is None:
                                QUICK.clear()
                                GATE.close()
                                respond(conn, {"ok":False,"error":"Cannot verify the app session."})
                            else:
                                quick_operation(conn,req,identity)
                        elif isinstance(req.get("kind"),str) and req["kind"].startswith("kbd-"):
                            keyboard_operation(conn,req)
                        elif set(req) == {"kind"} and req["kind"] == "gui-cli-install":
                            gui_install_cli(conn)
                        elif set(req) == {"kind"} and req["kind"] == "native-status-ui":
                            identity = peer_identity(conn)
                            quick_protect_new_process(identity)
                            respond(conn,{"ok":True,"data":native_ui_status()})
                        elif set(req) == {"kind"} and req["kind"] in ("gui-native-backup","gui-native-forget"):
                            native_ui_operation(conn,req["kind"])
                        elif set(req) == {"kind"} and req["kind"] in NATIVE_ACTIONS:
                            native_key_operation(conn, req["kind"])
                        elif set(req) == {"kind"} and (req["kind"] == "native-key-status" or (development_probes_enabled() and (req["kind"] == "keyring-check" or req["kind"] in PROBE_ACTIONS))):
                            service_diagnostic(conn, req["kind"])
                        elif req.get("kind") in GUI_ACTIONS and set(req) == {"kind"}:
                            gui_terminal(conn, req["kind"])
                        elif req.get("kind") in INTERACTIVE and set(req) == {"kind"}:
                            terminal(conn, req["kind"])
                        else:
                            standard(conn, req)
                    except (ValueError, OSError, TypeError):
                        # Never log requests, responses, credentials or URLs.
                        pass
        finally:
            SOCKET.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
