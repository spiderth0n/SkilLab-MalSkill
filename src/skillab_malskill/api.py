"""HTTP API (standard library only).

    GET  /health
    POST /v1/scan        {"path": "..."} or {"skill_md": "...", "files": {...}}      -> report
    GET  /v1/review?library=PATH                                                  -> flagged skills
    GET  /v1/quarantine?library=PATH                                              -> quarantine entries
    POST /v1/fix         {"path": "...", "operator": "...", "confirm": true, "name": "original"|"variant"}

Binds to 127.0.0.1 by default. Set MALSKILL_API_TOKEN to require "Authorization: Bearer <token>".
/v1/fix is the Fix it action: it needs confirm=true and the operator's name, and never runs on its own.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from . import __version__
from .fix import FixError, fix_skill, list_quarantine
from .scanner import find_skills, scan_path, scan_text


def make_handler(library: str | None = None):
    lib = Path(library).resolve() if library else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "malskill/" + __version__

        def log_message(self, *args) -> None:  # quiet
            pass

        def _send(self, code: int, obj: Any) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            token = os.environ.get("MALSKILL_API_TOKEN")
            if token and self.headers.get("Authorization") != "Bearer " + token:
                self._send(401, {"error": "unauthorized"})
                return False
            return True

        def _path_ok(self, p: str) -> Path | None:
            path = Path(p).resolve()
            if lib and lib != path and lib not in path.parents:
                self._send(403, {"error": "path is outside the configured library"})
                return None
            return path

        def do_GET(self) -> None:  # noqa: N802
            u = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/health":
                return self._send(200, {"ok": True, "version": __version__})
            if not self._authorized():
                return None
            if u.path in ("/v1/review", "/v1/quarantine"):
                root = self._path_ok(qs.get("library") or str(lib or "."))
                if root is None:
                    return None
                if u.path == "/v1/quarantine":
                    return self._send(200, {"library": str(root), "entries": list_quarantine(root)})
                reps = [scan_path(s) for s in find_skills(root)]
                flagged = [dict(r.to_dict(), fix_it={"method": "POST", "path": "/v1/fix",
                                                     "body": {"path": r.path, "operator": "<your-name>", "confirm": True}})
                           for r in reps if r.flagged]
                return self._send(200, {"library": str(root), "scanned": len(reps), "flagged": flagged})
            return self._send(404, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized():
                return None
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"error": "invalid JSON"})
            u = urlparse(self.path)
            if u.path == "/v1/scan":
                if body.get("skill_md") is not None:
                    return self._send(200, scan_text(body["skill_md"], body.get("name", "inline"), body.get("files")).to_dict())
                path = self._path_ok(body.get("path", ""))
                if path is None:
                    return None
                if not path.exists():
                    return self._send(404, {"error": "no such path"})
                return self._send(200, scan_path(path, dynamic=bool(body.get("dynamic"))).to_dict())
            if u.path == "/v1/fix":
                if body.get("confirm") is not True or not body.get("operator"):
                    return self._send(400, {"error": "Fix it is an operator action: send operator and confirm=true"})
                path = self._path_ok(body.get("path", ""))
                if path is None:
                    return None
                try:
                    rec = fix_skill(path, body["operator"], name=body.get("name", "original"), library=lib)
                except FixError as exc:
                    return self._send(409, {"error": str(exc)})
                return self._send(200, rec)
            return self._send(404, {"error": "not found"})

    return Handler


def make_server(host: str = "127.0.0.1", port: int = 8790, library: str | None = None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(library))


def serve(host: str = "127.0.0.1", port: int = 8790, library: str | None = None) -> None:
    srv = make_server(host, port, library)
    print("MalSkill API on http://%s:%d (Ctrl+C to stop)" % (host, srv.server_address[1]))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
