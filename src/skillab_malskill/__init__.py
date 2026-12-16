"""SkilLab-MalSkill: static and dynamic analysis that flags malicious agent skills, plus an operator-driven
quarantine-and-replace flow (Fix it).

    from skillab_malskill import scan, scan_text, fix_skill, check_quarantine
    report = scan("skills/handy/writing/email-drafting")
    report.verdict, report.score, report.reason
"""

__version__ = "0.1.0"

from .fix import FixError, fix_skill, list_quarantine  # noqa: E402
from .quarantine import body_fingerprint  # noqa: E402
from .quarantine import check as check_quarantine
from .scanner import Finding, Report, find_skills, scan_files, scan_path, scan_text  # noqa: E402

scan = scan_path

__all__ = ["Finding", "FixError", "Report", "body_fingerprint", "check_quarantine", "find_skills", "fix_skill",
           "list_quarantine", "scan", "scan_files", "scan_path", "scan_text", "__version__"]
