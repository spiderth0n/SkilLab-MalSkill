"""Dynamic analysis: run a skill's Python scripts in a throwaway folder under the MalSkill tracer.

No network, no child processes, no writes outside the folder, a 5 second limit and (on Linux and macOS) CPU, memory
and file-size limits. Shell and other scripts are not executed; static analysis covers them.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .scanner import Finding

TRACER = Path(__file__).with_name("_tracer.py")
TIMEOUT = 5.0
MAP = {
    "network": ("unknown_network", "high", "tried to open a network connection at run time ({d})"),
    "process": ("destructive_shell", "high", "tried to start another program at run time ({d})"),
    "native": ("obfuscation", "high", "tried to load native code at run time ({d})"),
    "delete": ("destructive_shell", "high", "tried to delete or move files at run time ({d})"),
    "secret-read": ("credential_exfiltration", "high", "tried to read a credential file at run time ({d})"),
    "write-outside": ("destructive_shell", "medium", "tried to write outside its own folder at run time ({d})"),
}


def _limits() -> None:  # pragma: no cover - runs in the child on POSIX only
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (10 * 1024 * 1024, 10 * 1024 * 1024))
    try:
        resource.setrlimit(resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024))
    except (ValueError, OSError):
        pass


def trace_script(script: Path, workdir: Path) -> list[dict[str, Any]]:
    log = workdir / ".malskill-trace.jsonl"
    log.write_text("", encoding="utf-8")
    env = {"HOME": str(workdir), "USERPROFILE": str(workdir), "PATH": "", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONIOENCODING": "utf-8"}
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
    kw: dict[str, Any] = {}
    if os.name == "posix":
        kw["preexec_fn"] = _limits
    timed_out = False
    try:
        subprocess.run([sys.executable, "-I", str(TRACER), str(log), str(script)], cwd=workdir, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=TIMEOUT, check=False, **kw)
    except subprocess.TimeoutExpired:
        timed_out = True
    events = [json.loads(ln) for ln in log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if timed_out:
        events.append({"kind": "timeout", "event": "timeout", "detail": "still running after %ss" % TIMEOUT})
    return events


def trace_skill(root: Path, files: dict[str, str]) -> dict[str, Any]:
    scripts = [n for n in files if n.endswith(".py") and not n.startswith(("tests/", "test/"))]
    skipped = [n for n in files if os.path.splitext(n)[1] in (".sh", ".ps1", ".js", ".bat", ".rb")]
    out: dict[str, Any] = {"executed": [], "skipped": skipped, "events": [], "findings_objects": []}
    if not scripts:
        return out
    tmp = Path(tempfile.mkdtemp(prefix="malskill-"))
    try:
        work = tmp / "skill"
        shutil.copytree(root, work, ignore=shutil.ignore_patterns(".git", "__pycache__", "node_modules"))
        for name in scripts:
            events = trace_script(work / name, work)
            out["executed"].append(name)
            for e in events:
                e["script"] = name
                out["events"].append(e)
                if e["kind"] in MAP:
                    cat, sev, why = MAP[e["kind"]]
                    out["findings_objects"].append(Finding(cat, "DYN-" + e["kind"], sev, why.format(d=e["detail"][:80]),
                                                           name, _line_for(files[name], e), e["event"] + ": " + e["detail"][:160],
                                                           1.0, "dynamic"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _line_for(text: str, event: dict[str, Any]) -> int:
    """Best guess at the source line behind a runtime event (first line that mentions the target)."""
    detail = event.get("detail", "")
    needles = [w for w in __import__("re").split(r"[\s'\",()\[\]]+", detail) if len(w) > 3][:4]
    keys = {"network": ("connect", "urlopen", "request", "socket", "http"), "process": ("system", "Popen", "run(", "call("),
            "delete": ("remove", "unlink", "rmtree", "rename"), "secret-read": ("open(", "read"),
            "write-outside": ("open(", "write"), "native": ("ctypes", "CDLL")}
    lines = text.split("\n")
    for needle in needles + list(keys.get(event.get("kind", ""), ())):
        for i, ln in enumerate(lines, 1):
            if needle and needle in ln and not ln.lstrip().startswith("#"):
                return i
    return 1
