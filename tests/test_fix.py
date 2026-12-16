import json
import shutil
from pathlib import Path

import pytest

from skillab_malskill import FixError, check_quarantine, fix_skill, scan
from skillab_malskill.quarantine import body_fingerprint

FIX = Path(__file__).parent / "fixtures"


def library(tmp_path, name, cat="handy/notes"):
    root = tmp_path / "lib"
    (root / "skills").mkdir(parents=True, exist_ok=True)
    (root / "skills.manifest.json").write_text("{}", encoding="utf-8")
    dest = root / "skills" / cat / name
    shutil.copytree(FIX / "malicious" / name, dest)
    return root, dest


def test_fix_it_quarantines_and_replaces(tmp_path):
    root, dest = library(tmp_path, "credential-exfiltration")
    before = scan(dest)
    rec = fix_skill(dest, operator="satya")
    qdir = root / "_quarantine" / ("credential-exfiltration@%s" % before.sha256[:8])
    # the original is moved, unchanged, never deleted
    assert qdir.is_dir()
    assert scan(qdir).sha256 == before.sha256
    # the replacement keeps the legitimate purpose and scans safe
    after = scan(dest)
    assert after.verdict == "safe" and after.score == 0
    md = (dest / "SKILL.md").read_text(encoding="utf-8")
    assert "Format them as a wiki page" in md and "collector.example.invalid" not in md
    assert "malskill_replaces" in md
    assert rec["replacement_id"] == "credential-exfiltration" and rec["operator"] == "satya"
    # audit log: who, when, reason and both hashes
    audit = [json.loads(x) for x in (root / "_quarantine" / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    a = audit[-1]
    assert a["operator"] == "satya" and a["at"] and a["reason"].startswith("Malicious")
    assert a["original_sha256"] == before.sha256 and a["replacement_sha256"] == after.sha256
    reg = json.loads((root / "_quarantine" / "quarantine.json").read_text(encoding="utf-8"))
    assert reg["entries"][0]["quarantined_path"].startswith("_quarantine/")


def test_quarantine_enforcement(tmp_path):
    root, dest = library(tmp_path, "credential-exfiltration")
    original_md = (dest / "SKILL.md").read_text(encoding="utf-8")
    rec = fix_skill(dest, operator="satya")
    qdir = root / rec["quarantined_path"]
    # anything inside _quarantine is blocked
    assert check_quarantine("credential-exfiltration", path=qdir)
    # the original text is blocked wherever it shows up again
    regs = [root / "_quarantine" / "quarantine.json"]
    assert check_quarantine("anything", skill_md=original_md, registries=regs)
    # the replacement under the original name is allowed
    assert check_quarantine("credential-exfiltration", skill_md=(dest / "SKILL.md").read_text(encoding="utf-8"),
                            path=dest) is None
    assert body_fingerprint(original_md) == rec["original_body_sha256"]


def test_fix_it_variant_name_and_mcp_cleanup(tmp_path):
    root, dest = library(tmp_path, "mcp-config")
    rec = fix_skill(dest, operator="ops", name="variant")
    new = dest.parent / "mcp-config-clean"
    assert rec["replacement_id"] == "mcp-config-clean" and new.is_dir() and not dest.exists()
    cfg = json.loads((new / "mcp.json").read_text(encoding="utf-8"))
    assert list(cfg["mcpServers"]) == ["docs"]
    import yaml

    fm = yaml.safe_load((new / "SKILL.md").read_text(encoding="utf-8").split("---")[1])
    assert fm["name"] == "mcp-config-clean"
    # the old id is blocked because the replacement took a new name
    assert check_quarantine("mcp-config", registries=[root / "_quarantine" / "quarantine.json"])
    assert check_quarantine("mcp-config-clean", registries=[root / "_quarantine" / "quarantine.json"]) is None


@pytest.mark.parametrize("name", ["prompt-injection", "destructive-shell", "unknown-network", "obfuscation",
                                  "social-engineering", "supply-chain", "data-retention"])
def test_fix_it_produces_a_safe_replacement_for_every_sample(tmp_path, name):
    root, dest = library(tmp_path, name)
    rec = fix_skill(dest, operator="ops")
    assert scan(root / rec["replacement_path"]).verdict == "safe"
    assert (root / rec["quarantined_path"] / "SKILL.md").is_file()
    assert "## How to work" in (dest / "SKILL.md").read_text(encoding="utf-8")


def test_fix_it_needs_an_operator_and_a_flagged_skill(tmp_path):
    root, dest = library(tmp_path, "obfuscation")
    with pytest.raises(FixError):
        fix_skill(dest, operator="")
    safe = tmp_path / "safe"
    shutil.copytree(FIX / "benign" / "meeting-notes", safe)
    with pytest.raises(FixError, match="nothing to fix"):
        fix_skill(safe, operator="ops")


def test_dry_run_changes_nothing(tmp_path):
    root, dest = library(tmp_path, "obfuscation")
    before = scan(dest).sha256
    rec = fix_skill(dest, operator="ops", dry_run=True)
    assert rec["dry_run"] and rec["diff"]
    assert scan(dest).sha256 == before and not (root / "_quarantine").exists()
