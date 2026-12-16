"""MCP server over stdio (JSON-RPC 2.0, newline-delimited). Standard library only.

Tools: scan_skill, review_library, list_quarantine. Fix it is deliberately not an MCP tool: it is an operator
action, so the server returns the exact command or HTTP call for the operator instead of running it.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .fix import list_quarantine
from .scanner import find_skills, scan_path, scan_text

TOOLS = [
    {"name": "scan_skill", "description": "Scan a skill (folder path or SKILL.md text) for malicious intent. Returns risk score, "
     "verdict (safe/suspicious/malicious), plain-language reason, diff-style report and next options.",
     "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}, "skill_md": {"type": "string"},
                                                       "dynamic": {"type": "boolean"}}}},
    {"name": "review_library", "description": "List the flagged skills in a library for the operator, with the Fix it command for each.",
     "inputSchema": {"type": "object", "properties": {"library": {"type": "string"}}, "required": ["library"]}},
    {"name": "list_quarantine", "description": "List quarantined skills with operator, time, reason and hashes.",
     "inputSchema": {"type": "object", "properties": {"library": {"type": "string"}}, "required": ["library"]}},
]


def call(name: str, args: dict[str, Any]) -> Any:
    if name == "scan_skill":
        if args.get("skill_md"):
            return scan_text(args["skill_md"]).to_dict()
        return scan_path(args["path"], dynamic=bool(args.get("dynamic"))).to_dict()
    if name == "review_library":
        reps = [scan_path(s) for s in find_skills(args["library"])]
        return {"scanned": len(reps), "flagged": [
            {"skill": r.skill, "path": r.path, "verdict": r.verdict, "score": r.score, "reason": r.reason,
             "fix_it_for_operator": "malskill fix %s --operator <your-name>" % r.path} for r in reps if r.flagged],
            "next_options": ["Show one skill's diff with scan_skill", "Ask the operator to run Fix it on a flagged skill"]}
    if name == "list_quarantine":
        return {"entries": list_quarantine(Path(args["library"]))}
    raise ValueError("unknown tool: %s" % name)


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    mid, method = msg.get("id"), msg.get("method")
    if method == "initialize":
        result: Any = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                       "serverInfo": {"name": "skillab-malskill", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        p = msg.get("params") or {}
        try:
            out = call(p.get("name", ""), p.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}], "isError": False}
        except Exception as exc:  # noqa: BLE001
            result = {"content": [{"type": "text", "text": "error: %s" % exc}], "isError": True}
    elif method == "ping":
        result = {}
    elif mid is None:
        return None  # notification
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        out = handle(msg)
        if out is not None:
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
