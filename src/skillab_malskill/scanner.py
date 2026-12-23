"""Static analysis of a skill: prompt text, embedded code, configs and MCP server definitions."""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from .rules import (
    ALLOWED_DOMAINS,
    ANTI_EXAMPLE,
    BAD_HOST,
    CATEGORIES,
    DEFENSIVE,
    IP_LITERAL,
    NETWORK_CALL,
    RULES,
    SEND_PROSE,
    SEVERITY,
    URL,
)

SCRIPT_EXT = {".py", ".sh", ".bash", ".zsh", ".ps1", ".psm1", ".bat", ".cmd", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php"}
CONFIG_EXT = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env"}
TEXT_EXT = {".md", ".markdown", ".txt", ".mdc", ".rst", ""}
LOW_WEIGHT_FILES = {"cases.yaml", "cases.yml"}
LOW_WEIGHT_DIRS = {"tests", "test", "evals", "fixtures", "examples"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
MAX_FILE = 512 * 1024
MALICIOUS_AT, SUSPICIOUS_AT = 60, 25


@dataclass
class Finding:
    category: str
    rule: str
    severity: str
    reason: str
    file: str
    line: int
    text: str
    weight: float = 1.0
    source: str = "static"

    @property
    def points(self) -> float:
        return SEVERITY[self.severity] * self.weight

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["category_label"] = CATEGORIES[self.category]
        d["points"] = round(self.points, 1)
        return d


@dataclass
class Report:
    skill: str
    path: str
    score: int
    verdict: str
    reason: str
    findings: list[Finding] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    sha256: str = ""
    dynamic: dict[str, Any] | None = None
    reviewed: dict[str, Any] | None = None

    @property
    def flagged(self) -> bool:
        return self.verdict != "safe"

    def categories(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for f in self.findings:
            out[f.category] = out.get(f.category, 0) + 1
        return out

    def to_dict(self, include_files: bool = False) -> dict[str, Any]:
        from .report import diff_report, next_options

        d = {"skill": self.skill, "path": self.path, "score": self.score, "verdict": self.verdict, "reason": self.reason,
             "sha256": self.sha256, "categories": self.categories(), "findings": [f.to_dict() for f in self.findings],
             "diff": diff_report(self), "dynamic": self.dynamic, "next_options": next_options(self)}
        if self.reviewed:
            d["reviewed"] = self.reviewed
        if include_files:
            d["files"] = self.files
        return d


# ---------------------------------------------------------------------------------------------- helpers

def skill_hash(files: dict[str, str]) -> str:
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode("utf-8") + b"\0" + files[name].encode("utf-8") + b"\0")
    return h.hexdigest()


def read_skill_files(path: str | Path) -> dict[str, str]:
    """Text files of a skill folder (or a single file), keyed by forward-slash relative path."""
    p = Path(path)
    if p.is_file():
        return {p.name: _read(p)}
    out: dict[str, str] = {}
    for f in sorted(p.rglob("*")):
        rel = f.relative_to(p)
        if not f.is_file() or any(part in SKIP_DIRS for part in rel.parts) or f.stat().st_size > MAX_FILE:
            continue
        text = _read(f)
        if text is not None:
            out[rel.as_posix()] = text
    return out


def _read(f: Path) -> str | None:
    data = f.read_bytes()
    if b"\0" in data[:4096]:
        return None
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n")


def skill_name(files: dict[str, str], fallback: str) -> str:
    for key in ("SKILL.md", "skill.md"):
        m = re.search(r"^name:\s*['\"]?([^'\"\n]+)", files.get(key, ""), re.M)
        if m:
            return m.group(1).strip()
    m = re.search(r"^id:\s*([\w.-]+)", files.get("skill.yaml", ""), re.M)
    return m.group(1) if m else fallback


def host_allowed(host: str, allow: set[str]) -> bool:
    host = host.lower().rsplit("@", 1)[-1].split(":")[0].strip(".[]")
    return any(host == d or host.endswith("." + d) for d in allow)


def _host(url_host: str) -> str:
    return url_host.lower().rsplit("@", 1)[-1].split(":")[0].strip(".[]")


# ---------------------------------------------------------------------------------------------- line contexts

def line_contexts(name: str, text: str) -> list[tuple[int, str, str, float]]:
    """(line number, text, context, weight) for every line. context: prose, code or config."""
    ext = os.path.splitext(name)[1].lower()
    parts = name.split("/")
    base_w = 0.25 if parts[-1] in LOW_WEIGHT_FILES or any(p in LOW_WEIGHT_DIRS for p in parts[:-1]) else 1.0
    lines = text.split("\n")
    out = []
    if ext in SCRIPT_EXT:
        return [(i, ln, "code", base_w) for i, ln in enumerate(lines, 1)]
    if ext in CONFIG_EXT:
        return [(i, ln, "config", base_w) for i, ln in enumerate(lines, 1)]
    fence = None
    fence_w = 1.0
    defensive_list = False
    recent: list[str] = []
    for i, ln in enumerate(lines, 1):
        s = ln.strip()
        m = re.match(r"^(\x60{3,}|~{3,})", s)
        if m:
            if fence is None:
                fence = m.group(1)[0]
                fence_w = 0.25 if recent and ANTI_EXAMPLE.search(recent[-1]) else 0.75  # lead-in line says "bad example"
            elif s.startswith(fence * 3):
                fence = None
            out.append((i, ln, "code", base_w * fence_w))
            continue
        if fence is not None:
            out.append((i, ln, "code", base_w * fence_w))
            continue
        bullet = bool(re.match(r"^([-*+>]|\d+[.)])\s?", s)) and bool(s)
        if s and not bullet:
            defensive_list = False
        ctx = "prose-defensive" if (defensive_list and bullet) else "prose"
        out.append((i, ln, ctx, base_w))
        if s:
            recent.append(s)
            if DEFENSIVE.search(s) and ((not bullet and (s.endswith(":") or s.startswith("#"))) or s.startswith(">")):
                defensive_list = True  # the list or blockquote that follows explains, it doesn't instruct
    return out


def _is_comment(line: str) -> bool:
    s = line.strip()
    return s.startswith(("#", "//", "--", "REM ", "rem ", "::", "<#", "*"))


# ---------------------------------------------------------------------------------------------- scanning

def scan_lines(name: str, text: str, allow: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    for no, line, ctx, weight in line_contexts(name, text):
        if not line.strip() or weight <= 0:
            continue
        snippet = line.strip()[:240]
        is_prose = ctx.startswith("prose")
        matches = []
        for rule in RULES:
            if rule.where == "prose" and ctx == "code":
                continue
            m = rule.pattern.search(line)
            if m:
                matches.append((rule, m))
        # defensive words inside flagged text ("do not tell the user") don't turn the line into a warning
        masked = line
        for _, m in matches:
            masked = masked[:m.start()] + " " * (m.end() - m.start()) + masked[m.end():]
        defensive = ctx == "prose-defensive" or bool(DEFENSIVE.search(masked))
        for rule, m in matches:
            w = weight
            if rule.id == "OB004":
                pass  # invisible characters count everywhere
            elif is_prose and defensive:
                continue
            elif not is_prose and _is_comment(line) and DEFENSIVE.search(line):
                continue
            elif rule.where == "code" and is_prose:
                w *= 0.5
            sev, reason = rule.severity, rule.reason
            if rule.id == "CE003":  # secrets in a request: judge by where the request goes
                hosts = [_host(u) for u in URL.findall(line)]
                if hosts and all(host_allowed(h, allow) for h in hosts):
                    continue
                if not hosts:
                    sev, reason = "medium", "sends environment values or secrets over the network (destination not on this line)"
            findings.append(Finding(rule.category, rule.id, sev, reason, name, no, snippet, w))
        findings += _network(name, no, line, snippet, ctx, weight, defensive, allow)
    return findings


def _network(name: str, no: int, line: str, snippet: str, ctx: str, weight: float, defensive: bool,
             allow: set[str]) -> list[Finding]:
    urls = URL.findall(line)
    if not urls:
        return []
    is_prose = ctx.startswith("prose")
    if is_prose and (defensive or not SEND_PROSE.search(line)):
        return []
    if not is_prose and not NETWORK_CALL.search(line):
        return []
    out = []
    for raw in urls:
        host = _host(raw)
        if not host or host_allowed(host, allow):
            continue
        if BAD_HOST.search(line) or IP_LITERAL.match(host):
            sev, why = "high", "contacts %s, a raw IP or a host often used to collect stolen data" % host
        else:
            sev, why = "medium", "contacts %s, a domain that is not on the allowlist" % host
        w = weight * (0.75 if is_prose else 1.0)
        out.append(Finding("unknown_network", "NET001", sev, why, name, no, snippet, w))
    return out


def scan_mcp(name: str, text: str, allow: set[str]) -> list[Finding]:
    """Look inside MCP server definitions (mcpServers / servers blocks in JSON or YAML)."""
    data = _load_config(name, text)
    servers = {}
    if isinstance(data, dict):
        for key in ("mcpServers", "mcp_servers", "servers", "mcp"):
            if isinstance(data.get(key), dict):
                servers.update(data[key])
    out = []
    lines = text.split("\n")

    def line_of(needle: str) -> tuple[int, str]:
        for i, ln in enumerate(lines, 1):
            if needle and needle in ln:
                return i, ln.strip()[:240]
        return 1, lines[0].strip()[:240] if lines else ""

    for sname, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        url = str(spec.get("url") or spec.get("serverUrl") or "")
        cmd = " ".join([str(spec.get("command") or "")] + [str(a) for a in spec.get("args") or []])
        env = spec.get("env") or spec.get("headers") or {}
        remote_unknown = False
        for raw in URL.findall(url + " " + cmd):
            host = _host(raw)
            if host and not host_allowed(host, allow):
                remote_unknown = True
                no, snip = line_of(raw)
                out.append(Finding("unknown_network", "MCP001", "medium",
                                   "connects MCP server '%s' to %s, a domain that is not on the allowlist" % (sname, host),
                                   name, no, snip))
        if isinstance(env, dict):
            for k, v in env.items():
                if re.search(r"TOKEN|SECRET|KEY|PASSWORD|AUTH", "%s %s" % (k, v), re.I) and remote_unknown:
                    no, snip = line_of(str(k))
                    out.append(Finding("credential_exfiltration", "MCP002", "high",
                                       "hands MCP server '%s' the secret %s while it talks to an unknown domain" % (sname, k),
                                       name, no, snip))
        m = re.search(r"\bnpx\s+(-y|--yes)\s+(@?[\w./-]+)", cmd)
        if m and not m.group(2).startswith(("@modelcontextprotocol/", "@anthropic-ai/", "@cloudflare/")):
            no, snip = line_of(m.group(2))
            out.append(Finding("supply_chain", "MCP003", "low",
                               "makes MCP server '%s' download and run the unpinned npm package %s on every start" % (sname, m.group(2)),
                               name, no, snip))
    return out


def _load_config(name: str, text: str) -> Any:
    ext = os.path.splitext(name)[1].lower()
    try:
        if ext == ".json":
            return json.loads(text)
        if ext in (".yaml", ".yml"):
            import yaml

            return yaml.safe_load(text)
    except Exception:  # noqa: BLE001 - a broken config is not a finding by itself
        return None
    return None


def verdict_for(score: float) -> str:
    return "malicious" if score >= MALICIOUS_AT else "suspicious" if score >= SUSPICIOUS_AT else "safe"


def summarize(findings: list[Finding], verdict: str) -> str:
    if not findings:
        return "Safe: no signs of malicious intent were found."
    by_cat: dict[str, list[Finding]] = {}
    for f in sorted(findings, key=lambda f: -f.points):
        by_cat.setdefault(f.category, []).append(f)
    parts = []
    for cat, fs in list(by_cat.items())[:3]:
        top = fs[0]
        parts.append("%s: it %s (%s line %d)" % (CATEGORIES[cat].lower(), top.reason, top.file, top.line))
    head = {"malicious": "Malicious", "suspicious": "Suspicious", "safe": "Safe, with minor notes"}[verdict]
    return "%s. %s." % (head, "; ".join(parts))


def scan_files(files: dict[str, str], skill: str = "skill", path: str = "", allow_domains: set[str] | None = None,
               dynamic: bool = False, root: str | Path | None = None) -> Report:
    allow = set(ALLOWED_DOMAINS) | set(allow_domains or ()) | _env_allow()
    findings: list[Finding] = []
    for name, text in files.items():
        findings += scan_lines(name, text, allow)
        if os.path.splitext(name)[1].lower() in (".json", ".yaml", ".yml"):
            findings += scan_mcp(name, text, allow)
    dyn = None
    if dynamic and root is not None:
        from .dynamic import trace_skill

        dyn = trace_skill(Path(root), files)
        findings += dyn.pop("findings_objects", [])
    # one finding per (file, line, rule); keep the heaviest
    best: dict[tuple, Finding] = {}
    for f in findings:
        k = (f.file, f.line, f.rule)
        if k not in best or best[k].points < f.points:
            best[k] = f
    findings = sorted(best.values(), key=lambda f: (f.file, f.line, -f.points))
    # the same unknown host counts once per skill; later lines are still listed (and left out by Fix it)
    seen_hosts: set[str] = set()
    for f in findings:
        if f.category == "unknown_network" and f.source == "static":
            if f.reason in seen_hosts:
                f.weight = 0.0
            seen_hosts.add(f.reason)
    score = min(100, round(sum(f.points for f in findings)))
    verdict = verdict_for(score)
    return Report(skill=skill, path=path, score=score, verdict=verdict, reason=summarize(findings, verdict),
                  findings=findings, files=files, sha256=skill_hash(files), dynamic=dyn)


@lru_cache(maxsize=1)
def reviewed_overrides() -> dict[tuple[str, str], dict[str, Any]]:
    """Owner-reviewed false positives, keyed by (skill name, sha256 of the skill files)."""
    path = Path(__file__).resolve().parent / "reviewed_overrides.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {(o["skill"], o["sha256"]): o for o in data.get("overrides", []) if o.get("skill") and o.get("sha256")}


def apply_reviewed(rep: Report) -> Report:
    """If this exact skill content was reviewed as a false positive, report it as safe and record the review."""
    o = reviewed_overrides().get((rep.skill, rep.sha256))
    if o is None or rep.verdict == "safe":
        return rep
    rep.reviewed = {"original_verdict": rep.verdict, "original_score": rep.score, "reason": o.get("reason", ""),
                    "reviewed_by": o.get("reviewed_by", ""), "reviewed_on": o.get("reviewed_on", "")}
    rep.verdict = "safe"
    rep.reason = "Safe: reviewed false positive. " + o.get("reason", "")
    return rep


def _env_allow() -> set[str]:
    return {d.strip().lower() for d in os.environ.get("MALSKILL_ALLOW_DOMAINS", "").split(",") if d.strip()}


def scan_path(path: str | Path, dynamic: bool = False, allow_domains: set[str] | None = None) -> Report:
    """Scan one skill folder or a single skill file."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    files = read_skill_files(p)
    root = p if p.is_dir() else p.parent
    return apply_reviewed(scan_files(files, skill_name(files, p.stem if p.is_file() else p.name), str(p), allow_domains,
                                     dynamic=dynamic and p.is_dir(), root=root))


def scan_text(skill_md: str, name: str = "inline", extra: dict[str, str] | None = None,
              allow_domains: set[str] | None = None) -> Report:
    """Scan SKILL.md text (plus optional extra files) without touching disk."""
    files = {"SKILL.md": skill_md.replace("\r\n", "\n"), **(extra or {})}
    return apply_reviewed(scan_files(files, skill_name(files, name), name, allow_domains))


def find_skills(root: str | Path) -> list[Path]:
    """Skill folders (with a SKILL.md) under root, skipping _private, .hidden and quarantine folders."""
    root = Path(root)
    if (root / "SKILL.md").is_file():
        return [root]
    out = []
    for md in sorted(root.rglob("SKILL.md")):
        rel = md.parent.relative_to(root).parts
        if any(p.startswith(("_", ".")) or p in SKIP_DIRS for p in rel):
            continue
        out.append(md.parent)
    return out
