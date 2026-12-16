"""malskill command line. Every command prints a result and next options; --json gives machine output."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .fix import FixError, fix_skill, list_quarantine
from .report import options_block, text_report
from .scanner import find_skills, scan_path

RANK = {"safe": 0, "suspicious": 1, "malicious": 2, "never": 3}


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_scan(a) -> int:
    reports = []
    for target in a.paths:
        p = Path(target)
        skills = [p] if p.is_file() else find_skills(p)
        if not skills:
            print("No skills found under %s (looked for SKILL.md)." % target, file=sys.stderr)
        for s in skills:
            reports.append(scan_path(s, dynamic=a.dynamic, allow_domains=set(a.allow_domain or [])))
    worst = max((RANK[r.verdict] for r in reports), default=0)
    if a.json:
        _print({"reports": [r.to_dict() for r in reports], "summary": _summary(reports)})
    else:
        show = reports if len(reports) == 1 else [r for r in reports if r.flagged]
        for r in show:
            print(text_report(r, verbose=not a.quiet))
            print()
        s = _summary(reports)
        print("Scanned %d skill(s): %d safe, %d suspicious, %d malicious." % (s["total"], s["safe"], s["suspicious"], s["malicious"]))
        if len(reports) == 1:
            print(options_block(reports[0].to_dict()["next_options"]))
        else:
            print(options_block(["Review the flagged skills: malskill review <library>",
                                 "Fix one (operator): malskill fix <skill-folder> --operator <your-name>",
                                 "Get machine output with --json"]))
    return 1 if worst >= RANK[a.fail_on] else 0


def _summary(reports) -> dict:
    s = {"total": len(reports), "safe": 0, "suspicious": 0, "malicious": 0}
    for r in reports:
        s[r.verdict] += 1
    return s


def cmd_review(a) -> int:
    reports = [scan_path(s) for s in find_skills(a.library)]
    flagged = [r for r in reports if r.flagged]
    flagged.sort(key=lambda r: -r.score)
    if a.json:
        _print({"library": a.library, "scanned": len(reports), "flagged": [
            {"skill": r.skill, "path": r.path, "verdict": r.verdict, "score": r.score, "reason": r.reason,
             "categories": r.categories(), "fix_it": "malskill fix %s --operator <your-name>" % r.path} for r in flagged]})
        return 0
    print("MalSkill review of %s: %d skill(s) scanned, %d flagged. Nothing is changed until you choose Fix it." % (
        a.library, len(reports), len(flagged)))
    for r in flagged:
        print("\n[%s %d/100] %s\n  %s\n  Fix it: malskill fix %s --operator <your-name>" % (
            r.verdict.upper(), r.score, r.skill, r.reason, r.path))
    print(options_block(["Fix one of them: malskill fix <skill-folder> --operator <your-name>",
                         "See one skill's offending lines: malskill scan <skill-folder>",
                         "List what is already quarantined: malskill quarantine %s" % a.library]))
    return 0


def cmd_fix(a) -> int:
    operator = a.operator or os.environ.get("SKILLAB_OPERATOR")
    if not operator:
        print("Fix it is an operator action: pass --operator <your-name> (or set SKILLAB_OPERATOR).", file=sys.stderr)
        return 2
    try:
        preview = fix_skill(a.skill, operator, name=a.name, library=a.library, dynamic=a.dynamic, dry_run=True)
    except FixError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if a.dry_run:
        _print(preview) if a.json else print(_describe(preview, dry=True))
        return 0
    if not a.yes:
        if not sys.stdin.isatty():
            print("Refusing to change the library without confirmation: rerun with --yes.", file=sys.stderr)
            return 2
        print(_describe(preview, dry=True))
        if input("\nType 'fix it' to quarantine the original and keep the clean replacement: ").strip().lower() != "fix it":
            print("Cancelled. Nothing was changed.")
            return 1
    try:
        rec = fix_skill(a.skill, operator, name=a.name, library=a.library, dynamic=a.dynamic)
    except FixError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    _print(rec) if a.json else print(_describe(rec))
    return 0


def _describe(rec: dict, dry: bool = False) -> str:
    head = "Fix it preview (nothing changed yet)" if dry else "Fixed"
    lines = ["%s: %s" % (head, rec["id"]),
             "  Flagged: %s (risk %d/100). %s" % (rec["verdict"], rec["score"], rec["reason"]),
             "  Replacement: %s at %s (rescanned: risk %d/100, safe)" % (rec["replacement_id"], rec["replacement_path"], rec["replacement_score"]),
             "  Original: %s %s, unchanged" % ("would move to" if dry else "moved to", rec["quarantined_path"]),
             "  Left out: %s" % (", ".join(rec["removed"]) or "nothing")]
    if dry and rec.get("diff"):
        lines += ["", rec["diff"]]
    opts = (["Apply it: rerun with --yes", "Keep the variant name instead: add --name variant", "Cancel and leave the skill flagged"]
            if dry else ["Rebuild the catalog so routers see the replacement (SkilLab-SKILLS: python tools/build_manifest.py)",
                         "Review the quarantined original: malskill quarantine <library>",
                         "Scan the replacement again: malskill scan %s" % rec["replacement_path"]])
    return "\n".join(lines) + options_block(opts)


def cmd_quarantine(a) -> int:
    items = list_quarantine(a.library)
    if a.json:
        _print({"library": a.library, "entries": items})
        return 0
    print("%d quarantined skill(s) in %s." % (len(items), a.library))
    for e in items:
        print("- %s -> %s by %s at %s (%s, risk %s)\n  %s\n  kept at %s" % (
            e["id"], e["replacement_id"], e["operator"], e["at"], e["verdict"], e["score"], e["reason"], e["quarantined_path"]))
    print(options_block(["Review flagged skills: malskill review %s" % a.library, "Scan a skill: malskill scan <path>"]))
    return 0


def cmd_serve(a) -> int:
    from .api import serve

    serve(a.host, a.port, a.library)
    return 0


def cmd_mcp(a) -> int:
    from .mcp_server import main as mcp_main

    return mcp_main()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="malskill", description="Scan agent skills for malicious intent; quarantine and replace "
                                "flagged skills when an operator chooses Fix it.")
    p.add_argument("--version", action="version", version="malskill " + __version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="scan skill folders, files or whole libraries")
    s.add_argument("paths", nargs="+")
    s.add_argument("--json", action="store_true")
    s.add_argument("--dynamic", action="store_true", help="also run Python scripts under the tracer (no network)")
    s.add_argument("--fail-on", choices=["suspicious", "malicious", "never"], default="malicious")
    s.add_argument("--allow-domain", action="append", help="extra domain to treat as known (repeatable)")
    s.add_argument("-q", "--quiet", action="store_true", help="verdicts only, no diff")
    s.set_defaults(func=cmd_scan)
    r = sub.add_parser("review", help="list flagged skills in a library for the operator")
    r.add_argument("library")
    r.add_argument("--json", action="store_true")
    r.set_defaults(func=cmd_review)
    f = sub.add_parser("fix", help="Fix it (operator): quarantine a flagged skill and keep a clean replacement")
    f.add_argument("skill")
    f.add_argument("--operator", help="who is taking this action (recorded in the audit log)")
    f.add_argument("--name", default="original", help="'original' (default), 'variant' (<id>-clean) or an explicit new id")
    f.add_argument("--library", help="library root (default: found from the skill folder)")
    f.add_argument("--dynamic", action="store_true")
    f.add_argument("--dry-run", action="store_true", help="show what would happen and change nothing")
    f.add_argument("--yes", action="store_true", help="confirm without the interactive prompt")
    f.add_argument("--json", action="store_true")
    f.set_defaults(func=cmd_fix)
    qp = sub.add_parser("quarantine", help="list quarantined skills and their audit records")
    qp.add_argument("library", nargs="?", default=".")
    qp.add_argument("--json", action="store_true")
    qp.set_defaults(func=cmd_quarantine)
    sv = sub.add_parser("serve", help="HTTP API (scan, review, quarantine, Fix it)")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8790)
    sv.add_argument("--library", help="only allow paths inside this library")
    sv.set_defaults(func=cmd_serve)
    m = sub.add_parser("mcp", help="MCP server over stdio")
    m.set_defaults(func=cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
