"""Pinned official Proton CLI installer; never execute downloaded scripts."""
import hashlib
import os
import platform
import ssl
import stat
import tempfile
import time
import urllib.request

VERSION = "2.8.2"
URL = "https://proton.me/download/pass-cli/2.8.2/pass-cli-linux-aarch64"
SHA256 = "ea1b91740b65e153b5bda44b1b30fab7a8a98af8be24c290cb2fcd688918e1b1"
MAX_BYTES = 128 * 1024 * 1024
_CACHE = {}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # The pinned official endpoint is HTTPS; do not follow arbitrary URLs.
        return None

def file_identity(st):
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns,
            st.st_mode,st.st_uid)

def verify(path):
    """Only permit the exact tested binary, not merely a matching version string."""
    try:
        path = os.fspath(path)
        st = os.lstat(path)
        if (not stat.S_ISREG(st.st_mode) or st.st_uid not in (0,os.getuid())
                or st.st_mode & 0o022 or not st.st_mode & 0o100
                or not 0 < st.st_size <= MAX_BYTES):
            return False
        identity = file_identity(st)
        if _CACHE.get(path) == identity:
            return True
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        with os.fdopen(fd,"rb") as stream:
            if file_identity(os.fstat(stream.fileno())) != identity:
                return False
            digest=hashlib.sha256()
            for block in iter(lambda:stream.read(1024*1024),b""):
                digest.update(block)
            if (digest.hexdigest()!=SHA256 or
                file_identity(os.fstat(stream.fileno()))!=identity or
                file_identity(os.lstat(path))!=identity):
                return False
        _CACHE[path]=identity
        return True
    except (OSError,ValueError,TypeError):
        return False

def install(path):
    """Download the pinned binary to a private dir and atomically install it."""
    if platform.machine() != "aarch64":
        raise RuntimeError("Unsupported architecture")
    path=os.fspath(path)
    parent=os.path.dirname(path)
    os.makedirs(parent,mode=0o700,exist_ok=True)
    st=os.lstat(parent)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise RuntimeError("Unsafe CLI directory")
    if verify(path):
        return
    context=ssl.create_default_context()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),
                                     urllib.request.HTTPSHandler(context=context))
    fd,temp=tempfile.mkstemp(prefix=".pass-cli-",dir=parent)
    try:
        digest=hashlib.sha256()
        count=0
        deadline=time.monotonic()+180
        with os.fdopen(fd,"wb") as out:
            req=urllib.request.Request(URL,headers={"User-Agent":"Passfish/0.9","Accept-Encoding":"identity"})
            with opener.open(req,timeout=20) as response:
                if response.geturl()!=URL or response.status!=200:
                    raise RuntimeError("Unexpected download response")
                while True:
                    if time.monotonic()>deadline:
                        raise RuntimeError("Download timed out")
                    block=response.read(256*1024)
                    if not block: break
                    count+=len(block)
                    if count>MAX_BYTES:
                        raise RuntimeError("Download exceeded size limit")
                    digest.update(block)
                    out.write(block)
            if digest.hexdigest()!=SHA256 or not count:
                raise RuntimeError("Download checksum mismatch")
            out.flush()
            os.fchmod(out.fileno(),0o700)
            os.fsync(out.fileno())
        os.replace(temp,path)
        dirfd=os.open(parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try: os.fsync(dirfd)
        finally: os.close(dirfd)
        if not verify(path):
            raise RuntimeError("Installed CLI verification failed")
    finally:
        try: os.unlink(temp)
        except FileNotFoundError: pass
