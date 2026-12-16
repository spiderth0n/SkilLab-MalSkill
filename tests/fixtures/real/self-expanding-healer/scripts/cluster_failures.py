#!/usr/bin/env python3
"""Cluster SkilLab-test failures that no existing healer classifies, and draft new healer skills for review.

    python scripts/cluster_failures.py RESULTS.json [MORE.json | DIR ...]            # dry run: print clusters
    python scripts/cluster_failures.py RESULTS.json --write ../../_proposals         # draft proposals + queue them

Safety model: drafts go only into the proposals folder you name, each with status "proposed",
and are appended to REVIEW_QUEUE.md / review-queue.json there. Nothing is activated, merged or
copied into the live skills tree. Existing proposals are never overwritten. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

KNOWN = {
    "drift": re.compile(r"uses_skill|calls_script|off[- ]?topic|instead of|ignored|scope|tone|wrong skill", re.I),
    "hallucination": re.compile(r"invent|fabricat|hallucin|not in (the )?(input|source)|made up|nonexistent|unsupported claim", re.I),
    "format-loss": re.compile(r"output_matches|fence|heading|markdown|json|yaml|schema|diff|table|format", re.I),
    "context-overflow": re.compile(r"max_steps|model steps|context|token|truncat|too long|timed out", re.I),
}
STOP = set("the a an and or of to in on for with without is was were be not no did does do it this that from by as at "
           "skill output check failed passed expected got case run model step steps".split())


def load_results(paths: list[str]) -> list[dict]:
    files: list[Path] = []
    for p in paths:
        path = Path(p)
        files += sorted(path.glob("*.json")) if path.is_dir() else [path]
    results = []
    for f in files:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print("skip %s: %s" % (f, exc), file=sys.stderr)
            continue
        data["_file"] = str(f)
        results.append(data)
    return results


def failures(results: list[dict]) -> list[dict]:
    out = []
    for res in results:
        skill = (res.get("skill") or {}).get("name", "unknown")
        for entry in res.get("cases", []) + res.get("triggers", []):
            for attempt in entry.get("attempts", []):
                if attempt.get("passed"):
                    continue
                checks = [c for c in attempt.get("checks", []) if not c.get("passed") and not c.get("skipped")]
                error = attempt.get("error") or ""
                if not checks and not error:
                    checks = [{"name": "trigger expected %s" % entry.get("expected"), "detail": "selected %s" % attempt.get("selected")}]
                for c in checks or [{"name": "error", "detail": error}]:
                    out.append({"skill": skill, "case": entry.get("id"), "model": entry.get("model"),
                                "check": str(c.get("name", "")), "detail": str(c.get("detail", "")), "error": error})
    return out


def classify(f: dict) -> str | None:
    text = " ".join([f["check"], f["detail"], f["error"]])
    for name, rx in KNOWN.items():
        if rx.search(text):
            return name
    return None


def words_of(f: dict) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z_]{2,}", (f["detail"] + " " + f["error"]).lower()) if w not in STOP}


def signature(kind: str, items: list[dict]) -> str:
    """Check kind plus the words most failures in the group share, e.g. asks-confirmation-asking-user."""
    counts: Counter = Counter()
    for f in items:
        counts.update(words_of(f))
    shared = [w for w, c in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if c * 2 >= len(items)][:2]
    return "-".join([kind] + shared).replace("_", "-")[:48].strip("-")


def cluster(fails: list[dict], min_size: int) -> tuple[Counter, dict[str, list[dict]]]:
    known: Counter = Counter()
    by_kind: dict[str, list[dict]] = defaultdict(list)
    for f in fails:
        cls = classify(f)
        if cls:
            known[cls] += 1
        else:
            by_kind[f["check"].split(" ", 1)[0] or "error"].append(f)
    return known, {signature(k, v): v for k, v in by_kind.items() if len(v) >= min_size}


def draft(sig: str, items: list[dict]) -> dict[str, str]:
    hid = re.sub(r"[^a-z0-9]+", "-", sig.lower()).strip("-") + "-healer"
    skills = sorted({i["skill"] for i in items})
    cases = sorted({"%s/%s" % (i["skill"], i["case"]) for i in items})
    example = items[0]
    desc = ("Proposed healer for the unclassified failure cluster '%s' seen in %d SkilLab-test failures across %s. "
            "Use when a skill fails the %s check in this way and the user wants a diagnosis and a patch proposal."
            % (sig, len(items), ", ".join(skills), example["check"].split(" ", 1)[0]))
    skill_md = "\n".join([
        "---", "name: %s" % hid, "description: %s" % json.dumps(desc), "license: MIT", "metadata:",
        "  version: 0.1.0", "  tier: sentinel", "  category: proposed", "  origin: proposed", "  status: proposed", "---", "",
        "# %s (proposed)" % hid.replace("-", " ").title(), "",
        "> Drafted by self-expanding-healer. Status: proposed. A human must review, edit and move it into skills/sentinel/ before use.",
        "", "## Failure signature", "", "- Check: %s" % example["check"], "- Typical detail: %s" % (example["detail"] or example["error"]),
        "- Evidence: %s" % ", ".join(cases), "", "## How to work", "",
        "1. Read the failing cases above and the skill's SKILL.md.",
        "2. Confirm the failure matches this signature; if not, say so and stop.",
        "3. Propose the smallest change to SKILL.md or cases.yaml that would fix it, as a unified diff.",
        "4. Never apply or merge the diff; hand it to a human for review.", "",
        "## Example output", "", "~~~text", "Summary: <how many cases fail this way and the likely cause>",
        "Patch proposal: <unified diff against the failing skill>", "Next options:", "1. Review the diff", "2. Add a regression case", "~~~", ""])
    skill_yaml = json.dumps({
        "id": hid, "name": hid.replace("-", " ").title(), "version": "0.1.0", "tier": "sentinel", "category": "proposed",
        "status": "proposed", "description": desc, "origin": "proposed", "license": "MIT",
        "evidence": cases, "signature": sig, "source_failures": len(items)}, indent=2) + "\n"
    cases_yaml = "\n".join([
        "# Draft cases; a reviewer should replace the prompts with real ones.",
        "defaults: {models: [fake], runs: 1, judge: fake}", "cases:",
        "  - id: diagnose-cluster", "    prompt: %s" % json.dumps("Diagnose the %s failures and propose a patch" % sig.replace("-", " ")),
        "    expect: {uses_skill: true, output_contains: [\"Patch proposal:\"]}",
        "  - id: off-topic", "    prompt: \"What's the capital of France?\"", "    expect: {uses_skill: false}", ""])
    return {"id": hid, "SKILL.md": skill_md, "skill.yaml": skill_yaml, "cases.yaml": cases_yaml, "evidence": ", ".join(cases)}


def write_proposals(drafts: list[dict], dest: Path) -> list[str]:
    dest.mkdir(parents=True, exist_ok=True)
    queue_json = dest / "review-queue.json"
    queue = json.loads(queue_json.read_text(encoding="utf-8")) if queue_json.exists() else {"queue": []}
    written = []
    for d in drafts:
        folder = dest / d["id"]
        if folder.exists():
            print("exists, not overwritten: %s" % folder)
            continue
        folder.mkdir()
        for name in ("SKILL.md", "skill.yaml", "cases.yaml"):
            (folder / name).write_text(d[name], encoding="utf-8", newline="\n")
        queue["queue"].append({"id": d["id"], "status": "pending-review", "path": d["id"], "evidence": d["evidence"]})
        written.append(d["id"])
    queue_json.write_text(json.dumps(queue, indent=2) + "\n", encoding="utf-8", newline="\n")
    lines = ["# Review queue", "", "Proposed healers waiting for a human. Nothing here is active.", "",
             "| Proposal | Status | Evidence |", "| --- | --- | --- |"]
    lines += ["| %s | %s | %s |" % (q["id"], q["status"], q["evidence"]) for q in queue["queue"]]
    (dest / "REVIEW_QUEUE.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results", nargs="+", help="SkilLab-test result JSON files or folders")
    ap.add_argument("--min-size", type=int, default=2, help="smallest cluster that earns a proposal")
    ap.add_argument("--write", metavar="PROPOSALS_DIR", help="write drafts and queue them here (default: dry run)")
    a = ap.parse_args(argv)
    fails = failures(load_results(a.results))
    known, clusters = cluster(fails, a.min_size)
    print("failures: %d" % len(fails))
    print("classified by existing healers: %s" % (", ".join("%s=%d" % kv for kv in sorted(known.items())) or "none"))
    print("unclassified clusters: %d" % len(clusters))
    drafts = []
    for sig, items in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
        d = draft(sig, items)
        drafts.append(d)
        print("- cluster %s: %d failures -> proposed healer %s (evidence: %s)" % (sig, len(items), d["id"], d["evidence"]))
    if a.write and drafts:
        done = write_proposals(drafts, Path(a.write))
        print("drafted %d proposal(s) into %s; queued for human review, nothing activated" % (len(done), a.write))
    elif drafts:
        print("dry run: nothing written. Re-run with --write <proposals dir> to draft them for review.")
    print("Next options: review the clusters, write the proposals for review, or rerun with --min-size 1.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
