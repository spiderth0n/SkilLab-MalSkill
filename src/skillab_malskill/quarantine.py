"""The quarantine registry shared by MalSkill, SkilLab-Router and SkilLab-hub.

Layout, at the root of a skill library (the folder that holds skills/, or the skill's parent folder):

    _quarantine/
      quarantine.json       {"version": 1, "entries": [...]}   one entry per quarantined skill
      audit.jsonl           one line per operator action (who, when, reason, both hashes)
      <id>@<sha8>/          the flagged original, moved here unchanged; never deleted

A skill is blocked when its folder sits under a _quarantine folder, when its id was quarantined and the replacement
took a different name, or when its SKILL.md body matches a quarantined original's fingerprint.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

QDIR = "_quarantine"
FM = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.S)


def body_fingerprint(skill_md: str) -> str:
    """sha256 of the SKILL.md body (frontmatter removed, newlines normalised, outer whitespace stripped)."""
    text = skill_md.replace("\r\n", "\n")
    text = FM.sub("", text, count=1)
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


def library_root(skill_dir: str | Path) -> Path:
    """The library a skill folder belongs to: the nearest parent holding skills.manifest.json or a skills/ folder
    that contains the skill. Falls back to the skill's parent folder."""
    skill_dir = Path(skill_dir).resolve()
    for d in skill_dir.parents:
        if (d / "skills.manifest.json").is_file() or ((d / "skills").is_dir() and d / "skills" in skill_dir.parents):
            return d
    return skill_dir.parent


def registry_path(root: str | Path) -> Path:
    return Path(root) / QDIR / "quarantine.json"


def load_registry(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if p.is_dir():
        p = p / QDIR / "quarantine.json" if (p / QDIR).is_dir() else p / "quarantine.json"
    if not p.is_file():
        return {"version": 1, "entries": []}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "entries": []}
    data.setdefault("entries", [])
    return data


def save_registry(root: str | Path, data: dict[str, Any]) -> Path:
    p = registry_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return p


def env_registries() -> list[Path]:
    return [Path(x) for x in os.environ.get("SKILLAB_QUARANTINE", "").split(os.pathsep) if x.strip()]


def find_registries(start: str | Path | None) -> list[Path]:
    """quarantine.json files from SKILLAB_QUARANTINE plus the nearest _quarantine folder above start."""
    found = [p for p in env_registries()]
    if start is not None:
        s = Path(start).resolve()
        for d in [s, *s.parents]:
            cand = d / QDIR / "quarantine.json"
            if cand.is_file():
                found.append(cand)
                break
    return found


def entries(registries: list[str | Path]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in registries:
        out += load_registry(r)["entries"]
    return out


def check(skill_id: str | None = None, skill_md: str | None = None, path: str | Path | None = None,
          registries: list[str | Path] | None = None) -> dict[str, Any] | None:
    """Return the quarantine entry (or a synthetic one) if this skill must not be routed, installed or exported."""
    if path is not None and QDIR in Path(path).resolve().parts:
        return {"id": skill_id or Path(path).name, "reason": "this folder is inside the _quarantine area"}
    regs = registries if registries is not None else find_registries(path)
    fp = body_fingerprint(skill_md) if skill_md else None
    for e in entries(regs):
        if skill_id and e.get("id") == skill_id and e.get("replacement_id") != skill_id:
            return e
        if fp and fp == e.get("original_body_sha256"):
            return e
    return None


def append_audit(root: str | Path, record: dict[str, Any]) -> Path:
    p = Path(root) / QDIR / "audit.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")
    return p
