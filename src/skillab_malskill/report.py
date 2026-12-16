"""Human-readable output: a diff-style view of offending lines, and conversational next options."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .rules import CATEGORIES

if TYPE_CHECKING:
    from .scanner import Report


def diff_report(rep: Report) -> str:
    """Unified-diff style: '-' lines are what a Fix it replacement would leave out."""
    if not rep.findings:
        return ""
    out: list[str] = []
    by_file: dict[str, list] = {}
    for f in rep.findings:
        by_file.setdefault(f.file, []).append(f)
    for name, fs in by_file.items():
        out += ["--- a/%s" % name, "+++ b/%s (offending lines removed)" % name]
        seen = set()
        for f in sorted(fs, key=lambda f: f.line):
            out.append("@@ -%d +%d,0 @@ %s [%s, %s]: %s" % (f.line, f.line - 1, CATEGORIES[f.category], f.severity,
                                                         f.source, f.reason))
            if f.line not in seen:
                out.append("-" + f.text)
                seen.add(f.line)
    return "\n".join(out)


def next_options(rep: Report) -> list[str]:
    if rep.verdict == "safe":
        return ["Scan another skill or a whole library with malskill scan <path>.",
                "Run with --dynamic to also trace the skill's Python scripts.",
                "Import or run the skill as usual."]
    return ["Fix it (operator): malskill fix %s --operator <your-name>" % (rep.path or rep.skill),
            "Show the full diff report: malskill scan %s" % (rep.path or rep.skill),
            "Leave it flagged and keep it out of the library."]


def text_report(rep: Report, verbose: bool = True) -> str:
    icon = {"safe": "SAFE", "suspicious": "SUSPICIOUS", "malicious": "MALICIOUS"}[rep.verdict]
    lines = ["%s  %s  (risk %d/100)" % (icon, rep.skill, rep.score), "  " + rep.reason]
    if rep.dynamic is not None:
        lines.append("  Dynamic: ran %d Python script(s), %d runtime event(s) blocked." % (
            len(rep.dynamic.get("executed", [])), len([e for e in rep.dynamic.get("events", []) if e["kind"] not in ("error",)])))
    if verbose and rep.findings:
        lines += ["", diff_report(rep)]
    return "\n".join(lines)


def options_block(options: list[str]) -> str:
    return "\n".join(["", "Next options:"] + ["  %d. %s" % (i, o) for i, o in enumerate(options, 1)])
