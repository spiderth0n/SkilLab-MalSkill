---
name: security-architecture
description: 'Designs and reviews security architecture for a system: trust boundaries, identity and access, data protection, network segmentation, secrets, logging and detection, threat model and prioritised controls mapped to frameworks like NIST CSF or ISO 27001. Use when the user needs a security architecture designed, reviewed or documented for an application or platform.'
license: MIT
metadata:
  version: 1.0.0
  tags: architecture, security, security, threat-model, nist
  tier: architecture
  category: security
  origin: original
---

# Security Architecture

> Security architecture skill. Original work in SkilLab-SKILLS, MIT licence. Flagship template: copy its structure when writing new skills.

## When to use

- Use when the user needs a security architecture designed or reviewed for a system.
- Not for: requests outside security architecture. Say so and suggest a better-suited skill.

## Inputs

- **request** (required): What the user wants, in their own words.
- **context**: Background, pasted material or prior conversation.
- **constraints**: Limits to respect.
- **system_description**: The system, its users, data and current state.
- **constraints_detail**: Budget, compliance, region, team and timeline constraints.

## How to work

1. Gather the system context: users, data classes, components, hosting, integrations, compliance needs and current controls.
2. Draw trust boundaries and data flows; identify crown-jewel assets.
3. Threat-model the flows (STRIDE per boundary) and rank risks by likelihood and impact.
4. Propose controls by layer (identity, network, data, application, operations) with owners and priorities.
5. Map controls to the user's framework and list residual risks and trade-offs.
6. Offer a diagram, a control backlog or a review of a specific component next.

## Expert guidance

### Layers to cover

| Layer | Questions | Typical controls |
| --- | --- | --- |
| Identity | Who and what authenticates? How are privileges granted? | SSO with MFA, least privilege, short-lived credentials, workload identity |
| Network | What can talk to what? | Private subnets, security groups by service, egress control, WAF |
| Data | Where is sensitive data, and who can read it? | Classification, encryption at rest (KMS) and in transit (TLS 1.2+), tokenisation |
| Application | How is input trusted? | Validation, authz checks per request, dependency scanning, SAST/DAST |
| Secrets | Where do keys live? | Secrets manager, rotation, no secrets in code or CI logs |
| Operations | Would we notice an attack? | Central logs, alerting on auth anomalies, backups tested, incident runbooks |

### Threat-model per boundary (STRIDE)

For each boundary crossing, ask: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege.
Record threat, affected asset, likelihood (1-3), impact (1-3), and control.

### Prioritisation

Score = likelihood x impact. Fix 9s and 6s first. Prefer controls that remove whole classes of risk (SSO with MFA, private networking) over point fixes.

### Worked example (excerpt)

Context: B2B SaaS on AWS, Postgres with customer PII, admin panel exposed to the internet.

~~~text
Boundary: Internet -> admin panel
  Spoofing (L3 x I3 = 9): admin login with password only -> enforce SSO + MFA, IP allow-list
  Elevation (L2 x I3 = 6): no role checks on export API -> per-request authorisation, audit log
Boundary: App -> Postgres
  Information disclosure (L2 x I3 = 6): shared DB user -> per-service IAM auth, column encryption for PII
~~~

### Edge cases

- No compliance target: default to NIST CSF functions (Identify, Protect, Detect, Respond, Recover).
- Startups: give a 30-day minimum (MFA everywhere, backups, secrets manager, logging) before the full programme.
- Offensive testing requests: recommend an authorised penetration test with written scope; keep this skill defensive.

## Failure modes this skill guards against

- **unprioritised-controls**: A long list of controls with no ranking. Score risks (likelihood x impact) and order controls by score.
- **missing-boundaries**: Trust boundaries or data flows are not identified. Draw boundaries first and threat-model each crossing.
- **unauthorised-offense**: Gives exploit guidance without authorisation. Stay defensive; recommend a scoped, authorised penetration test.
- **ignored-constraints**: Ignores the compliance target, budget or team size. Restate constraints and fit the plan to them.
- **unstated-tradeoffs**: A design is recommended without its trade-offs, costs or alternatives. List at least one alternative and the trade-offs behind the recommendation.
- **off-scope-use**: The skill is applied to a request outside its scope. Say the request is out of scope and suggest a better-suited skill or a plain answer.

## Example output

The response follows this shape:

~~~text
Summary: The biggest risks are a password-only admin panel and a shared database user; SSO with MFA and per-service database identities cut the top two risks first.
Assessment:
| Risk | Score | Control | Owner |
| Admin login spoofing | 9 | SSO + MFA, IP allow-list | Platform |
| Export API privilege escalation | 6 | Per-request authz, audit log | App team |
| PII disclosure via shared DB user | 6 | IAM DB auth, column encryption | Data |
Trade-offs: IP allow-listing hurts remote admins; VPN or device posture checks are the alternative.
Framework mapping: NIST CSF PR.AA, PR.DS, DE.CM.
Next options:
1. Draw the trust-boundary diagram
2. Turn controls into a backlog
3. Review the CI/CD pipeline security
~~~

## Next options

End most replies by offering choices like these:

- Refine the result (shorter, more detailed, different tone or format).
- Apply the same approach to the next item.
- Export this skill to another agent with SkilLab-hub, or test it with SkilLab-test.

## Licence

Original work by the SkilLab-SKILLS maintainers (spiderth0n), released under the repo's MIT licence.
