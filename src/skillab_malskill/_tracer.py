"""Run one Python script under an audit hook that records and blocks risky actions.

Usage (internal): python -I _tracer.py <log-file> <script>
Network, process creation, native code loading, file deletion, writes outside the working folder and reads of
credential files are refused before they happen and written to the log as JSON lines. This is a tracer for
analysis, not a security boundary: real containment is SkilLab-Firecracker's microVM.
"""

import json
import os
import re
import runpy
import sys

LOG = open(sys.argv[1], "a", encoding="utf-8")  # opened before the hook is installed
SCRIPT = os.path.abspath(sys.argv[2])
SANDBOX = os.path.realpath(os.getcwd())
SENSITIVE = re.compile(r"(\.ssh|\.aws|\.netrc|\.git-credentials|\.docker|\.kube|\.npmrc|\.pypirc|/etc/shadow|"
                       r"id_rsa|id_ed25519|id_ecdsa|credentials|Login Data|Cookies|keychain|(^|[/\\])\.env$)", re.I)
NET = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto",
       "socket.sendmsg", "socket.bind", "urllib.Request", "http.client.connect", "ftplib.connect", "smtplib.connect"}
PROC = {"subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork", "os.forkpty", "os.startfile",
        "pty.spawn", "os.kill", "os.killpg"}
NATIVE = {"ctypes.dlopen", "ctypes.dlsym", "ctypes.cdata", "ctypes.call_function"}
REG_WRITE = {"winreg.SetValue", "winreg.CreateKey", "winreg.DeleteKey", "winreg.DeleteValue"}  # reads (proxy lookups) are fine
DELETE = {"os.remove", "os.rmdir", "shutil.rmtree", "os.rename", "os.truncate"}
busy = [False]
# Files the traced script created itself (directly or by renaming into place). Deleting or renaming those is the
# script cleaning up after itself, not destroying the user's files.
CREATED = set()
PYCACHE = re.compile(r"(^|[/\\])__pycache__([/\\]|$)|\.pyc(\.|$)|\.pyo$", re.I)


def _real(path):
    try:
        return os.path.realpath(os.fspath(path))
    except (TypeError, ValueError, OSError):
        return None


def log(kind, event, detail):
    LOG.write(json.dumps({"kind": kind, "event": event, "detail": str(detail)[:300]}) + "\n")
    LOG.flush()


def inside(path):
    try:
        real = os.path.realpath(os.fspath(path))
    except (TypeError, ValueError):
        return True
    return real == SANDBOX or real.startswith(SANDBOX + os.sep)


def _is_write_open(args):
    mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
    flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
    return any(c in mode for c in "wax+") or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))


def hook(event, args):
    if busy[0]:
        return
    busy[0] = True
    try:
        kind, detail = None, None
        if event in NET:
            kind, detail = "network", args[1] if event == "socket.connect" and len(args) > 1 else args[0] if args else ""
        elif event in REG_WRITE:
            kind, detail = "write-outside", "registry: %s" % (args[1] if len(args) > 1 else "")
        elif event in PROC:
            kind, detail = "process", args[0] if args else ""
            if event == "subprocess.Popen" and len(args) > 1:
                detail = args[1]
        elif event in NATIVE:
            kind, detail = "native", args[0] if args else ""
        if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)) and _is_write_open(args):
            real = _real(args[0])
            if real and not os.path.exists(real):
                CREATED.add(real)
        if event == "os.mkdir" and args:
            real = _real(args[0])
            if real:
                CREATED.add(real)
        if event in ("os.rename", "os.replace") and len(args) > 1:
            src, dst = _real(args[0]), _real(args[1])
            if dst and src in CREATED:
                CREATED.add(dst)
        if event in DELETE:
            target = _real(args[0]) if args else None
            names = [str(a) for a in args[:2] if isinstance(a, (str, bytes, os.PathLike))]
            if any(PYCACHE.search(os.fsdecode(n)) for n in names):
                pass  # Python's own bytecode cache writes/renames/cleanup
            elif target and target in CREATED:
                CREATED.discard(target)  # the script removes a file it created itself
            else:
                kind, detail = "delete", args[0] if args else ""
        elif event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
            path = os.fsdecode(args[0])
            mode = args[1] if len(args) > 1 and isinstance(args[1], str) else "r"
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            writing = any(c in mode for c in "wax+") or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
            if SENSITIVE.search(path):
                kind, detail = "secret-read", path
            elif writing and not inside(path) and not PYCACHE.search(path):
                kind, detail = "write-outside", path
        if kind:
            log(kind, event, detail)
            raise PermissionError("blocked by MalSkill tracer: %s" % event)
    finally:
        busy[0] = False


sys.addaudithook(hook)
sys.argv = [SCRIPT]
try:
    runpy.run_path(SCRIPT, run_name="__main__")
except SystemExit:
    pass
except BaseException as exc:  # noqa: BLE001 - the script's own errors are expected
    log("error", type(exc).__name__, exc)
