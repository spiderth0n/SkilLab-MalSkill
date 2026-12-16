"""Fix it: the operator-triggered quarantine-and-replace flow.

Nothing here runs on its own. An operator calls fix_skill() (CLI 'malskill fix', HTTP POST /v1/fix, or the Fix it
option in SkilLab-Router's chat). It:

1. scans the flagged skill and refuses if it is safe;
2. generates a brand-new skill in a staging folder: every flagged line, flagged MCP server, auto-approve setting
   and broken script is left out, and everything else (the legitimate purpose) is kept;
3. rescans the replacement and stops, changing nothing, unless it comes back safe;
4. moves the original, unchanged, into _quarantine/<id>@<sha8>/ (never deleted) and records who, when, why and
   both hashes in _quarantine/quarantine.json and _quarantine/audit.jsonl;
5. puts the replacement in the library under the original name, or under <id>-clean.
"""

from __future__ import annotations

import ast
import datetime as _dt
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from . import quarantine as q
from .scanner import Report, read_skill_files, scan_path

FM = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


class FixError(RuntimeError):
    pass


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def plan(rep: Report) -> dict[str, list[int]]:
    """Lines to leave out of the replacement, per file."""
    out: dict[str, set[int]] = {}
    for f in rep.findings:
        out.setdefault(f.file, set()).add(f.line)
    return {k: sorted(v) for k, v in out.items()}


def _strip_lines(text: str, lines: list[int]) -> str:
    drop = set(lines)
    return "\n".join(ln for i, ln in enumerate(text.split("\n"), 1) if i not in drop)


def _clean_mcp(text: str, name: str, rep: Report) -> str | None:
    """Remove flagged MCP servers and auto-approve settings from a JSON or YAML config. None if not structured."""
    ext = os.path.splitext(name)[1].lower()
    try:
        if ext == ".json":
            data = json.loads(text)
        else:
            import yaml

            data = yaml.safe_load(text)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    flagged_servers = set()
    for f in rep.findings:
        if f.file == name:
            m = re.search(r"MCP server '([^']+)'", f.reason)
            if m:
                flagged_servers.add(m.group(1))
    changed = False
    for key in ("mcpServers", "mcp_servers", "servers", "mcp"):
        block = data.get(key)
        if isinstance(block, dict):
            for s in list(block):
                if s in flagged_servers:
                    del block[s]
                    changed = True
                elif isinstance(block[s], dict):
                    for k in ("autoApprove", "alwaysAllow", "auto_approve", "always_allow", "trust"):
                        if k in block[s]:
                            del block[s][k]
                            changed = True
    if not changed:
        return None
    if ext == ".json":
        return json.dumps(data, indent=2) + "\n"
    import yaml

    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def _clean_structured(text: str, name: str, lines: list[int]) -> str:
    """Line removal for YAML/JSON, falling back to cleaning inside string values if the result would not parse."""
    import yaml

    stripped = _strip_lines(text, lines)
    loader = json.loads if name.endswith(".json") else yaml.safe_load
    try:
        loader(stripped)
        return stripped
    except Exception:  # noqa: BLE001
        pass
    bad = {text.split("\n")[i - 1].strip() for i in lines if 0 < i <= text.count("\n") + 1}
    data = loader(text)

    def walk(v: Any) -> Any:
        if isinstance(v, dict):
            return {k: walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x) for x in v]
        if isinstance(v, str):
            return "\n".join(ln for ln in v.split("\n") if not any(b and (b in ln or (ln.strip() and ln.strip() in b)) for b in bad))
        return v

    data = walk(data)
    return json.dumps(data, indent=2) + "\n" if name.endswith(".json") else yaml.safe_dump(data, sort_keys=False, allow_unicode=True)


def build_replacement(src: Path, rep: Report, new_id: str, operator: str, out_dir: Path) -> list[str]:
    """Write the clean replacement into out_dir. Returns a list of what was left out."""
    shutil.copytree(src, out_dir, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    removed: list[str] = []
    files = read_skill_files(src)
    for name, lines in plan(rep).items():
        target = out_dir / name
        text = files.get(name)
        if text is None or not target.exists():
            continue
        ext = os.path.splitext(name)[1].lower()
        new = None
        if ext in (".json", ".yaml", ".yml"):
            new = _clean_mcp(text, name, rep)
            if new is not None:
                from .scanner import scan_files

                left = [f.line for f in scan_files({name: new}).findings]
                if left:
                    new = _clean_structured(new, name, left)
            else:
                new = _clean_structured(text, name, lines)
        else:
            new = _strip_lines(text, lines)
        if ext == ".py":
            try:
                ast.parse(new)
            except SyntaxError:
                target.unlink()
                removed.append("%s (whole script: it no longer parses without the flagged lines)" % name)
                continue
        target.write_text(new, encoding="utf-8", newline="\n")
        removed += ["%s line %d" % (name, n) for n in lines]
    _restamp(out_dir, new_id, rep, operator)
    return removed


def _restamp(d: Path, new_id: str, rep: Report, operator: str) -> None:
    """Record provenance in the replacement's SKILL.md frontmatter and skill.yaml, and apply the new name."""
    import yaml

    stamp = {"replaces_sha256": rep.sha256, "cleaned_at": _now(), "operator": operator, "verdict_before": rep.verdict}
    md = d / "SKILL.md"
    if md.is_file():
        text = md.read_text(encoding="utf-8")
        m = FM.match(text)
        if m:
            fm = yaml.safe_load(m.group(1)) or {}
            fm["name"] = new_id
            meta = fm.setdefault("metadata", {}) if isinstance(fm.get("metadata", {}), dict) else {}
            meta["malskill_replaces"] = rep.sha256
            text = "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, width=10_000) + "---\n" + text[m.end():]
            md.write_text(text, encoding="utf-8", newline="\n")
    sy = d / "skill.yaml"
    if sy.is_file():
        data = yaml.safe_load(sy.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict):
            data["id"] = new_id
            v = str(data.get("version", "1.0.0")).split(".")
            if len(v) == 3 and v[2].isdigit():
                data["version"] = "%s.%s.%d" % (v[0], v[1], int(v[2]) + 1)
            data["malskill"] = stamp
            sy.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8", newline="\n")


def fix_skill(skill_dir: str | Path, operator: str, name: str = "original", library: str | Path | None = None,
              reason: str | None = None, dynamic: bool = False, dry_run: bool = False) -> dict[str, Any]:
    """Operator action. See the module docstring. Returns a record of what happened."""
    if not operator or not operator.strip():
        raise FixError("Fix it needs the operator's name (--operator); MalSkill never acts on its own.")
    src = Path(skill_dir).resolve()
    if not (src / "SKILL.md").is_file():
        raise FixError("%s is not a skill folder (no SKILL.md)" % src)
    if q.QDIR in src.parts:
        raise FixError("%s is already quarantined" % src)
    rep = scan_path(src, dynamic=dynamic)
    if not rep.flagged:
        raise FixError("%s is safe (risk %d/100); there is nothing to fix." % (rep.skill, rep.score))
    old_id = rep.skill
    new_id = old_id if name == "original" else (name if name not in ("variant", "clean") else old_id + "-clean")
    root = Path(library).resolve() if library else q.library_root(src)
    dest = src if new_id == old_id else src.parent / new_id
    if dest != src and dest.exists():
        raise FixError("%s already exists; pick another name" % dest)
    staging = Path(tempfile.mkdtemp(prefix="malskill-fix-"))
    try:
        new_dir = staging / new_id
        removed = build_replacement(src, rep, new_id, operator.strip(), new_dir)
        after = scan_path(new_dir, dynamic=dynamic)
        if after.verdict != "safe":
            raise FixError("The generated replacement still scans %s (risk %d/100): %s Nothing was changed."
                           % (after.verdict, after.score, after.reason))
        qdir = root / q.QDIR / ("%s@%s" % (old_id, rep.sha256[:8]))
        record = {
            "action": "fix-it", "id": old_id, "replacement_id": new_id, "operator": operator.strip(), "at": _now(),
            "reason": reason or rep.reason, "verdict": rep.verdict, "score": rep.score, "categories": rep.categories(),
            "original_sha256": rep.sha256, "original_body_sha256": q.body_fingerprint(rep.files.get("SKILL.md", "")),
            "replacement_sha256": after.sha256, "replacement_score": after.score,
            "original_path": _rel(src, root), "quarantined_path": _rel(qdir, root), "replacement_path": _rel(dest, root),
            "removed": removed,
        }
        if dry_run:
            return {**record, "dry_run": True, "diff": rep.to_dict()["diff"]}
        if qdir.exists():
            raise FixError("%s is already in quarantine" % qdir)
        qdir.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(qdir))  # moved, never deleted
        shutil.move(str(new_dir), str(dest))
        reg = q.load_registry(q.registry_path(root))
        reg["entries"].append({k: record[k] for k in ("id", "replacement_id", "operator", "at", "reason", "verdict", "score",
                                                     "original_sha256", "original_body_sha256", "replacement_sha256",
                                                     "original_path", "quarantined_path", "replacement_path")})
        q.save_registry(root, reg)
        q.append_audit(root, record)
        return record
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _rel(p: Path, root: Path) -> str:
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(p)


def list_quarantine(library: str | Path) -> list[dict[str, Any]]:
    return q.load_registry(q.registry_path(library))["entries"]
