---
name: meeting-summarization
description: Turns meeting transcripts, recordings' text or rough notes into a summary with decisions, action items (owner, due date), open questions and risks, grounded only in what was said. Use when the user shares meeting notes or a transcript and wants minutes, a recap email or action items.
license: MIT
metadata:
  version: 1.0.0
  tags: handy, productivity, meetings, minutes
  tier: handy
  category: productivity
  origin: original
---

# Meeting Summarization

> Productivity skill. Original work in SkilLab-SKILLS, MIT licence. Flagship template: copy its structure when writing new skills.

## When to use

- Use when the user shares a meeting transcript or notes and wants a summary, minutes or action items.
- Not for: requests outside productivity. Say so and suggest a better-suited skill.

## Inputs

- **request** (required): What the user wants, in their own words.
- **context**: Background, pasted material or prior conversation.
- **constraints**: Limits to respect.
- **audience**: Who the result is for.
- **tone**: Desired tone or style.

## How to work

1. Check what you have: transcript, notes or both; meeting title, date and attendees if given.
2. Read the whole input before writing; for very long transcripts, summarise in chunks and merge.
3. Extract decisions, action items (owner, due date, exact task), open questions and risks.
4. Write a 2-3 sentence summary that a busy person could read aloud.
5. Mark anything uncertain (unclear owner, no date) instead of guessing.
6. Offer the recap email, a task-tracker export or a shorter version.

## Expert guidance

### Output contract

1. **Summary**: two or three sentences: purpose, outcome, the one thing people must know.
2. **Decisions**: one line each, past tense ("Chose vendor B for the pilot").
3. **Action items**: a table with Owner | Task | Due. Use "unassigned" or "no date" rather than inventing either.
4. **Open questions** and **Risks**: only if raised in the meeting.
5. **Next options**.

### Grounding rules

- Use only names, numbers and dates that appear in the input. If the transcript says "next week", keep "next week" unless the meeting date is given.
- Attribute statements only when the speaker is clear.
- Do not add decisions that were discussed but not agreed; list them under Open questions.

### Long transcripts

Split at topic changes or roughly every 3,000 words, extract decisions and actions from each part, then merge and de-duplicate.
State in the summary if the input looked cut off.

### Worked example

Input (excerpt): "Ravi: we go with Razorpay for the pilot. Meena, can you do the integration by the 20th? Meena: yes. Ravi: pricing page still undecided."

~~~text
Summary: The team chose Razorpay for the payments pilot; Meena will integrate it by the 20th. The pricing page is still open.
Decisions: Chose Razorpay for the pilot.
Action items: | Meena | Integrate Razorpay | 20th |
Open questions: Pricing page approach.
~~~

### Edge cases

- Notes in mixed languages: summarise in the user's language and keep names as written.
- No decisions at all: say so plainly; do not manufacture them.
- Sensitive content (HR, health): keep it out of the recap email unless the user asks.

## Failure modes this skill guards against

- **invented-action-items**: Owners, tasks or due dates appear that nobody said. Use 'unassigned' or 'no date' and quote the transcript when unsure.
- **decision-inflation**: Discussed ideas are reported as decisions. Only agreed outcomes go under Decisions; the rest go to Open questions.
- **truncated-coverage**: Only the first part of a long transcript is summarised. Chunk long inputs, merge results, and say if the input looks cut off.
- **ungrounded-claims**: Facts or numbers appear that are not in the notes. Ground every line in the input or mark it as an assumption.
- **wrong-voice**: The tone, audience or format does not match what the user asked for. Confirm audience and tone, and mirror any sample the user provided.
- **off-scope-use**: The skill is applied to a request outside its scope. Say the request is out of scope and suggest a better-suited skill or a plain answer.

## Example output

The response follows this shape:

~~~text
Summary: The team chose Razorpay for the payments pilot and set a 20 December integration target. Pricing-page copy is still undecided.
Decisions:
- Chose Razorpay for the pilot (Ravi, agreed by all)
Action items:
| Owner | Task | Due |
| Meena | Integrate Razorpay checkout | 20 Dec |
| unassigned | Draft pricing-page options | no date |
Open questions: Annual plan discount, yes or no?
Risks: Integration depends on KYC approval.
Next options:
1. Draft the recap email to attendees
2. Export action items as CSV for Jira
3. Make a 3-line version for Slack
~~~

## Next options

End most replies by offering choices like these:

- Refine the result (shorter, more detailed, different tone or format).
- Apply the same approach to the next item.
- Export this skill to another agent with SkilLab-hub, or test it with SkilLab-test.

## Licence

Original work by the SkilLab-SKILLS maintainers (spiderth0n), released under the repo's MIT licence.
