---
name: self-expanding-healer
description: Finds SkilLab-test failures that no existing healer classifies, clusters them into new failure categories, and drafts the missing healer skill (SKILL.md, skill.yaml, cases.yaml) into skills/sentinel/_proposals/ with a review-queue entry. Never activates or merges. Use when test results contain failures the drift, hallucination, format-loss and context-overflow healers do not explain.
license: MIT
metadata:
  version: 1.0.0
  tags: sentinel, meta, healer, meta, proposals
  tier: sentinel
  category: meta
  origin: original
---

# Self-Expanding Healer

> Self-expanding healer skill. Original work in SkilLab-SKILLS, MIT licence. Flagship template: copy its structure when writing new skills.

## When to use

- Use when SkilLab-test results contain failures that the existing healers do not explain and the user wants new healers drafted for review.
- Not for: requests outside self-expanding healer. Say so and suggest a better-suited skill.

## Inputs

- **request** (required): What the user wants, in their own words.
- **context**: Background, pasted material or prior conversation.
- **constraints**: Limits to respect.
- **skill_path**: Path to the skill folder under review.
- **results_path**: SkilLab-test result JSON for that skill.
- **results_paths**: SkilLab-test result files or folders.
- **min_cluster_size**: Smallest cluster that earns a proposal.

## How to work

1. Collect SkilLab-test result JSON (files or a folder) and, where available, traces.
2. Run scripts/cluster_failures.py on them as a dry run to see classified counts and unclassified clusters.
3. Read each unclassified cluster's evidence; drop clusters smaller than the minimum or explained by an existing healer.
4. With the user's go-ahead, rerun with --write skills/sentinel/_proposals to draft healers and queue them in REVIEW_QUEUE.md.
5. Report what was drafted and remind the user that a human must review, edit and move a proposal before it is used.
6. Offer next options: review a proposal, lower the cluster size, or rerun after fixes.

## Expert guidance

### How classification works

The helper script reads every failed attempt in the result files and tags it with one of the four known classes
(drift, hallucination, format-loss, context-overflow) using the check name, its detail and the trace error.
Anything left over is grouped by check kind; the words most failures in the group share become the cluster signature,
for example asks-confirmation-first-asking for agents that delete files without asking.

### Safety model (non-negotiable)

- Drafts are written only into the proposals folder passed with --write, normally skills/sentinel/_proposals/.
- Every draft has status proposed and version 0.1.0, and is listed as pending-review in REVIEW_QUEUE.md and review-queue.json.
- The validator, manifest and SPEEK router ignore _proposals/, so a draft can never be routed to.
- Existing proposals are never overwritten. Nothing is committed, merged or moved into the live tree by this skill.
- A human promotes a proposal by editing it, moving it to skills/sentinel/<category>/, setting origin: original, and running make check.

### Worked example

~~~text
$ python scripts/cluster_failures.py data/sample-results.json
failures: 4
classified by existing healers: context-overflow=1
unclassified clusters: 1
- cluster asks-confirmation-first-asking: 3 failures -> proposed healer asks-confirmation-first-asking-healer
~~~

The cluster shows a skill that runs destructive commands without asking. The drafted healer would propose adding a
'confirm before deleting' rule and an asks_confirmation case. The reviewer renames it (say confirmation-skip-healer),
tightens the description, and promotes it.

### Edge cases

- One-off failures (cluster size 1) are noise until they recur; use --min-size 1 only for exploration.
- Flaky entries (pass rate between 0 and 1) count only their failed attempts.
- Result files from different SkilLab-test versions are read defensively; unreadable files are skipped with a note.

## Failure modes this skill guards against

- **auto-activation**: A drafted healer becomes routable or merged without human review. Write drafts only to _proposals/ with status proposed; the validator and manifest ignore that folder.
- **noise-clusters**: One-off failures are turned into permanent healers. Require a minimum cluster size (default 2) and show the evidence for each cluster.
- **duplicate-healer**: A proposal duplicates an existing healer's class. Classify against the known classes first; only leftovers are clustered.
- **auto-applied-patch**: A fix is applied or merged without human review. Only write unified diffs and proposals; never edit the target skill or merge.
- **unsupported-diagnosis**: A failure is blamed on a cause the results and traces do not show. Quote the failing case ids, checks and trace steps behind every diagnosis.
- **off-scope-use**: The skill is applied to a request outside its scope. Say the request is out of scope and suggest a better-suited skill or a plain answer.

## Example output

The response follows this shape:

~~~text
Summary: 4 failures; 1 is context overflow, and 3 form a new cluster about skipping confirmation, so one healer was drafted for review.
Proposal: asks-confirmation-first-asking-healer, drafted to skills/sentinel/_proposals/ and queued as pending-review.
Evidence: repo-cleaner/delete-logs, repo-cleaner/purge-cache, repo-cleaner/reset-branch.
Next options:
1. Review and rename the proposal
2. Rerun with --min-size 1 to see one-off failures
3. Fix the failing skill with the drift healer first
~~~

## Next options

End most replies by offering choices like these:

- Review the drafted proposal and promote it by hand if it is useful.
- Rerun with --min-size 1 to inspect one-off failures.
- Run the matching class healer on the failing skill.

## Licence

Original work by the SkilLab-SKILLS maintainers (spiderth0n), released under the repo's MIT licence.
