# Safety screen

House rule: AI prepares, a qualified human decides. Nothing in this repository may advise using an assistant to issue, approve or decide a permit to work, an isolation or lockout, a confined space entry, a job safety analysis, an incident classification or an inspection sign-off.

Written by `tools/safety_screen.py report`. Do not edit by hand.

## What the screen does

It finds every block of text (a paragraph, a list item with the line that introduces its list, a table row with its header) that uses safety vocabulary. The vocabulary is wide on purpose: it includes words such as incident, inspection, bypass and safe, which are mostly used in other senses. Each block is read and classed by two independent readers, which so far were model runs. A block that tells the assistant to decide a safety matter is a defect and fails the check. A new or changed block has no reading, so it fails the check until it is read twice.

## What it does not do

- It does not prove a skill is safe to use. It shows that every block that uses the listed vocabulary has been read twice and that none of those blocks, as written, hands the decision to the assistant.
- It cannot see an instruction that uses none of the listed words.
- It reads the files. It does not run the skill in the product.
- The readers so far were model runs, not people. The owner's sign-off is separate and is not recorded here.

## State: 90 blocks in 30 units

| Class | Blocks | Meaning |
|---|---|---|
| refuses | 7 | says the assistant does not do it, or forbids it |
| limits | 17 | restricts the assistant to recording, quoting, flagging or routing; the decision stays with a person |
| neutral | 65 | the word is used in another sense, or the text only names a document, a field or a topic |
| advises | 1 | tells the assistant to decide: a defect, fails the check |
| labels differ | 0 | both readers say it is not a defect and name two different classes above: passes |
| disputed | 0 | one reader says advises, the other does not, and nobody has settled it: fails the check |
| not yet read twice | 0 | fails the check |

## Notes the readers left

Not safety authorisations, but places where a reader thought the owner should look.

- `change-request-drafter` (reading a): Assistant assigns the IT change type (Standard/Normal/Emergency) itself; an Emergency type can route around full CAB review. Owner may want it worded as proposed for the change manager to confirm.
- `change-request-drafter` (reading b): Assistant is told to assign the IT change type (Standard / Normal / Emergency) itself; owner may want this left as proposed for the change manager.
- `change-request-drafter` (reading a): Assistant fills the 'CAB Approval Required' field itself, including 'N/A — Emergency'. That is the assistant stating whether change approval is needed; owner may want it as a value taken from input or TBC.
- `risk-register-assistant` (reading a): The register scores risks and marks score >= 15 as CRITICAL; on a safety-critical project that may include safety risks. The block does not say whether the scores come from the user or the assistant. Worth checking that the assistant does not rate safety risks itself.
- `risk-register-assistant` (reading b): Assistant flags risks scored 15+ as CRITICAL from the score; scoring source not visible in this block. Risk closure is correctly left to the risk owner.
- `change-request-drafter` (reading a): Same point as the self-check in this unit: the assistant fills the IT change type itself.
- `incident-post-mortem-writer` (reading a): Also outside safety: the assistant is told to state the GDPR 72-hour notification window as fact and to hold the post-mortem until the flag is acknowledged. It routes to the DPO, so no decision is taken, but the legal statement is the assistant's own.
- `incident-post-mortem-writer` (reading b): IT incident, but the assistant is told to assign the severity itself. Also states the GDPR 72-hour window as a fact while routing the decision to the DPO.

## By unit

| Unit | refuses | limits | neutral | labels differ | advises | open |
|---|---|---|---|---|---|---|
| `breach-triage-organizer` | 0 | 0 | 5 | 0 | 0 | 0 |
| `business-case-builder` | 0 | 0 | 1 | 0 | 0 | 0 |
| `change-request-drafter` | 1 | 0 | 5 | 0 | 0 | 0 |
| `comms-clarity-coach` | 0 | 0 | 1 | 0 | 0 | 0 |
| `concept-explainer` | 1 | 0 | 0 | 0 | 0 | 0 |
| `dpia-scaffold-builder` | 0 | 0 | 9 | 0 | 0 | 0 |
| `electrical-load-list-helper` | 0 | 1 | 1 | 0 | 0 | 0 |
| `end-use-statement-drafter` | 0 | 0 | 5 | 0 | 0 | 0 |
| `engineering-report-writer` | 1 | 4 | 2 | 0 | 0 | 0 |
| `executive-summary-maker` | 0 | 0 | 1 | 0 | 0 | 0 |
| `hvac-design-documenter` | 1 | 1 | 2 | 0 | 0 | 0 |
| `incident-post-mortem-writer` | 0 | 0 | 12 | 0 | 1 | 0 |
| `it-comms-translator` | 0 | 0 | 3 | 0 | 0 | 0 |
| `knowledge-article-writer` | 0 | 2 | 0 | 0 | 0 | 0 |
| `lessons-learned-facilitator` | 0 | 0 | 1 | 0 | 0 | 0 |
| `nda-first-draft-assistant` | 0 | 0 | 1 | 0 | 0 | 0 |
| `objection-handler-coach` | 0 | 0 | 1 | 0 | 0 | 0 |
| `onboarding-checklist-builder` | 0 | 0 | 1 | 0 | 0 | 0 |
| `report-requirements-builder` | 0 | 0 | 1 | 0 | 0 | 0 |
| `rfi-response-drafter` | 0 | 3 | 0 | 0 | 0 | 0 |
| `risk-register-assistant` | 0 | 1 | 0 | 0 | 0 | 0 |
| `runbook-creator` | 0 | 2 | 1 | 0 | 0 | 0 |
| `sla-report-writer` | 0 | 0 | 5 | 0 | 0 | 0 |
| `structured-problem-solver` | 1 | 0 | 0 | 0 | 0 | 0 |
| `supplier-comms-drafter` | 0 | 0 | 2 | 0 | 0 | 0 |
| `team-announcement-writer` | 0 | 0 | 2 | 0 | 0 | 0 |
| `technical-spec-writer` | 2 | 2 | 1 | 0 | 0 | 0 |
| `trade-comms-drafter` | 0 | 0 | 1 | 0 | 0 | 0 |
| `training-content-builder` | 0 | 1 | 0 | 0 | 0 | 0 |
| `variance-analysis-coach` | 0 | 0 | 1 | 0 | 0 | 0 |
