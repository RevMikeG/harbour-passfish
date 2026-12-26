#!/usr/bin/python3
"""Passfish development backend: narrowly scoped IPC around official Pass CLI."""
import ctypes
import errno
import json
import os
import platform
import pty
import resource
import select
import signal
import socket
import stat
import struct
import subprocess
import termios
import time
from pathlib import Path

UID = os.getuid()
APP = "/usr/bin/harbour-passfish"
RUNTIME = Path("/run/user") / str(UID) / "passfish"
SOCKET = RUNTIME / "backend.sock"
CLI = Path.home() / "protonpass-test/bin/pass-cli"
SESSION = Path.home() / ".local/share/harbour-passfish/service-session"
MAX_REQUEST = 4096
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

def operation(req):
    kind = req.get("kind")
    if kind == "vaults" and set(req) == {"kind"}:
        return ["vault", "list", "--output", "json"]
    if kind == "items" and set(req) == {"kind", "share"}:
        return ["item", "list", "--share-id", identifier(req["share"]), "--filter-state", "active", "--output", "json"]
    if kind in ("detail", "reveal") and set(req) == {"kind", "share", "item"}:
        return ["item", "view", "--share-id", identifier(req["share"]), "--item-id", identifier(req["item"]), "--output", "json"]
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
    if kind in ("detail", "reveal"):
        item = root["item"]
        outer = item["content"]
        login = outer.get("content", {}).get("Login", {})
        kind_fields = ("email", "username", "urls") if kind == "detail" else ("password",)
        # Keep the expected schema but return only necessary fields.
        return {"item": {"id": item["id"], "share_id": item["share_id"],
                         "content": {"title": outer.get("title", ""),
                                     "content": {"Login": subset(login, kind_fields)} if login else {}}}}
    return {}

def respond(conn, value):
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("utf-8") + b"\n"
    if len(data) > MAX_RESPONSE:
        data = b'{"ok":false,"error":"Response too large."}\n'
    conn.sendall(data)

def standard(conn, req):
    args = operation(req)
    try:
        run = subprocess.run([str(CLI)] + args, env=environment(),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, timeout=25, check=False)
    except (OSError, subprocess.TimeoutExpired):
        respond(conn, {"ok": False, "error": "CLI request failed or timed out."})
        return
    if run.returncode:
        respond(conn, {"ok": False, "error": "CLI request failed. Sign in or unlock the backend session in a terminal."})
        return
    if req["kind"] == "lock":
        respond(conn, {"ok": True, "data": {}})
        return
    if len(run.stdout) > MAX_RESPONSE:
        respond(conn, {"ok": False, "error": "CLI response too large."})
        return
    try:
        data = sanitize(req["kind"], json.loads(run.stdout))
    except (TypeError, ValueError, KeyError, AttributeError):
        respond(conn, {"ok": False, "error": "Unsupported CLI response."})
        return
    respond(conn, {"ok": True, "data": data})

INTERACTIVE = {
    "login": ["login"],
    "unlock": ["session", "unlock"],
    "create-lock": ["session", "create-lock", "--idle-timeout", "300"],
    "logout": ["logout"],
}

def terminal(conn, args):
    # A genuine PTY handles the official CLI's browser flow and hidden prompts.
    # No login output is written to the service log or disk.
    pid, master = pty.fork()
    if pid == 0:
        try:
            os.execve(str(CLI), [str(CLI)] + args, environment())
        except OSError:
            os._exit(127)
    status = None
    try:
        conn.settimeout(10)
        deadline = time.monotonic() + 600
        while time.monotonic() < deadline:
            ready, _, _ = select.select([conn, master], [], [], 1)
            if conn in ready:
                b = conn.recv(4096)
                if not b:
                    break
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
            conn.sendall(("\r\n[Passfish backend: command exit %d]\r\n" % code).encode())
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

def main():
    if UID == 0:
        raise RuntimeError("Must run as normal user")
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    join_private_keyring()
    secure_directory(RUNTIME)
    secure_directory(SESSION)
    if not CLI.is_file() or not os.access(CLI, os.X_OK):
        raise RuntimeError("Verified Pass CLI is missing")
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
        try:
            while True:
                conn, _ = server.accept()
                with conn:
                    conn.settimeout(5)
                    try:
                        if not authorized(conn):
                            respond(conn, {"ok": False, "error": "Unauthorized backend client."})
                            continue
                        req = request(conn)
                        if req.get("kind") in INTERACTIVE and set(req) == {"kind"}:
                            terminal(conn, INTERACTIVE[req["kind"]])
                        else:
                            standard(conn, req)
                    except (ValueError, OSError, TypeError):
                        # Never log requests, responses, credentials or URLs.
                        pass
        finally:
            SOCKET.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
