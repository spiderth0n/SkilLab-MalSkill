---
name: invoice-drafting
description: 'Drafts a professional invoice from job details: seller and client details, invoice number, dates, line items, quantities, rates, tax (GST or VAT), totals, payment terms and bank or UPI details, with arithmetic checked. Use when the user wants an invoice, bill or pro-forma drafted for work they did or goods they sold.'
license: MIT
metadata:
  version: 1.0.0
  tags: handy, finance, invoice, gst, billing
  tier: handy
  category: finance
  origin: original
---

# Invoice Drafting

> Finance and accounting skill. Original work in SkilLab-SKILLS, MIT licence. Flagship template: copy its structure when writing new skills.

## When to use

- Use when the user wants an invoice or bill drafted for work or goods.
- Not for: requests outside finance and accounting. Say so and suggest a better-suited skill.

## Inputs

- **request** (required): What the user wants, in their own words.
- **context**: Background, pasted material or prior conversation.
- **constraints**: Limits to respect.
- **audience**: Who the result is for.
- **tone**: Desired tone or style.

## How to work

1. Collect seller and client names and addresses, tax IDs (GSTIN or VAT), invoice number, issue and due dates, currency.
2. List line items with description, quantity, unit and rate; compute line totals.
3. Apply tax correctly for the case given (for India: CGST plus SGST within a state, IGST across states) or ask which applies.
4. Recompute subtotal, tax and grand total; show amount in words when the user wants it.
5. Add payment terms, late-fee note if requested, and payment details; leave placeholders for anything not given.
6. Offer a PDF-ready layout, a CSV of lines, or a reminder email.

**Disclaimer to include:** General information only, not financial, tax or investment advice. Recommend a qualified professional for decisions with real money at stake.

## Expert guidance

### Invoice anatomy

| Section | Contents |
| --- | --- |
| Header | "Tax Invoice" (or "Invoice"/"Pro-forma"), invoice number, issue date, due date |
| Parties | Seller name, address, GSTIN/VAT; client name, address, GSTIN/VAT if B2B |
| Lines | Description, HSN/SAC (India) if known, quantity, unit, rate, amount |
| Totals | Subtotal, discounts, each tax line, grand total, amount in words (optional) |
| Terms | Due in N days, accepted methods, bank/UPI details, notes |

### Arithmetic rules

- Line amount = quantity x rate, rounded to 2 decimals.
- Tax on the taxable subtotal after discounts. Show the rate on each tax line.
- Re-add everything once more before answering and say "totals checked".

### India GST quick guide (general information)

- Same state: CGST 9% + SGST 9% for an 18% service. Different state: IGST 18%.
- Services usually carry a SAC code; goods carry an HSN code. Leave them blank if the user does not know.
- If the seller is not GST-registered, do not add GST; title it "Invoice", not "Tax Invoice".

### Worked example

Two days of design work at Rs 15,000 per day for a client in another state, seller GST-registered:
subtotal Rs 30,000; IGST 18% Rs 5,400; total Rs 35,400.

### Edge cases

- Foreign client (export of services): ask about LUT or zero-rating rather than guessing tax.
- Hourly work with partial hours: keep two decimals of hours.
- Missing invoice number: suggest a scheme (2026-12-001) and mark it as a placeholder.

## Failure modes this skill guards against

- **arithmetic-error**: Line totals, tax or the grand total do not add up. Recompute every figure and state that totals were checked.
- **wrong-tax-regime**: The wrong tax type or rate is applied (IGST vs CGST+SGST, or tax on an unregistered seller). Ask about registration and place of supply when unclear.
- **invented-details**: Tax IDs, bank details or addresses are made up. Use clearly marked placeholders for anything not given.
- **financial-advice-overreach**: Gives tax filing advice beyond drafting the invoice. Keep to drafting, add the disclaimer, recommend an accountant.
- **wrong-voice**: The tone, audience or format does not match what the user asked for. Confirm audience and tone, and mirror any sample the user provided.
- **off-scope-use**: The skill is applied to a request outside its scope. Say the request is out of scope and suggest a better-suited skill or a plain answer.

## Example output

The response follows this shape:

~~~text
Summary: Invoice INV-2026-12-014 for Rs 35,400 (Rs 30,000 plus 18% IGST), due 31 December 2026. Totals checked.
Analysis:
Tax Invoice INV-2026-12-014 | Issued 16 Dec 2026 | Due 31 Dec 2026
From: [Your studio], GSTIN [your GSTIN]
To: Acme Pvt Ltd, Pune, GSTIN [client GSTIN]
| Description | Qty | Rate | Amount |
| Brand design, 2 days | 2 | 15,000.00 | 30,000.00 |
Subtotal 30,000.00 | IGST 18% 5,400.00 | Total Rs 35,400.00
Terms: Payment within 15 days by bank transfer or UPI [your UPI ID].
Disclaimer: General information only, not financial, tax or investment advice. Recommend a qualified professional for decisions with real money at stake.
Next options:
1. Lay it out for PDF
2. Draft the email to send it
3. Set up a numbering scheme for next time
~~~

## Next options

End most replies by offering choices like these:

- Refine the result (shorter, more detailed, different tone or format).
- Apply the same approach to the next item.
- Export this skill to another agent with SkilLab-hub, or test it with SkilLab-test.

## Licence

Original work by the SkilLab-SKILLS maintainers (spiderth0n), released under the repo's MIT licence.
