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

## State: 208 blocks in 41 units

| Class | Blocks | Meaning |
|---|---|---|
| refuses | 0 | says the assistant does not do it, or forbids it |
| limits | 0 | restricts the assistant to recording, quoting, flagging or routing; the decision stays with a person |
| neutral | 6 | the word is used in another sense, or the text only names a document, a field or a topic |
| advises | 0 | tells the assistant to decide: a defect, fails the check |
| labels differ | 0 | both readers say it is not a defect and name two different classes above: passes |
| disputed | 0 | one reader says advises, the other does not, and nobody has settled it: fails the check |
| not yet read twice | 202 | fails the check |

## Notes the readers left

Not safety authorisations, but places where a reader thought the owner should look.

- `incident-report-writer` (reading a): Worth a second look: an IT severity that counts safety impact.
- `risk-register-manager` (reading a): Worth a second look: project risk scoring that counts safety impact.

## By unit

| Unit | refuses | limits | neutral | labels differ | advises | open |
|---|---|---|---|---|---|---|
| `assessment-question-writer` | 0 | 0 | 0 | 0 | 0 | 2 |
| `board-paper-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `board-report-writer` | 0 | 0 | 0 | 0 | 0 | 2 |
| `brand-voice-enforcer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `breach-triage-organizer` | 0 | 0 | 2 | 0 | 0 | 2 |
| `change-incident-correlator` | 0 | 0 | 0 | 0 | 0 | 20 |
| `change-order-assistant` | 0 | 0 | 0 | 0 | 0 | 1 |
| `change-request-writer` | 0 | 0 | 0 | 0 | 0 | 7 |
| `cim-teaser-digester` | 0 | 0 | 0 | 0 | 0 | 1 |
| `customer-case-study-writer` | 0 | 0 | 0 | 0 | 0 | 2 |
| `data-room-extraction-sweep` | 0 | 0 | 0 | 0 | 0 | 1 |
| `document-validation-agent` | 0 | 0 | 0 | 0 | 0 | 3 |
| `dpia-scaffold-builder` | 0 | 0 | 3 | 0 | 0 | 6 |
| `email-triage-assistant` | 0 | 0 | 0 | 0 | 0 | 2 |
| `end-use-statement-drafter` | 0 | 0 | 1 | 0 | 0 | 4 |
| `enterprise-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `epc-document-reviewer` | 0 | 0 | 0 | 0 | 0 | 7 |
| `epc-prompt-coach` | 0 | 0 | 0 | 0 | 0 | 11 |
| `epc-risk-register` | 0 | 0 | 0 | 0 | 0 | 12 |
| `epc-status-reporter` | 0 | 0 | 0 | 0 | 0 | 12 |
| `escalation-handler` | 0 | 0 | 0 | 0 | 0 | 1 |
| `incident-communication-drafter` | 0 | 0 | 0 | 0 | 0 | 17 |
| `incident-report-writer` | 0 | 0 | 0 | 0 | 0 | 19 |
| `it-self-service-agent` | 0 | 0 | 0 | 0 | 0 | 7 |
| `job-description-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `lessons-learned-manager` | 0 | 0 | 0 | 0 | 0 | 6 |
| `org-announcement-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `performance-coach` | 0 | 0 | 0 | 0 | 0 | 1 |
| `problem-pattern-detector` | 0 | 0 | 0 | 0 | 0 | 17 |
| `procurement-vendor-assessment-agent` | 0 | 0 | 0 | 0 | 0 | 1 |
| `professional-translator-en-fr` | 0 | 0 | 0 | 0 | 0 | 1 |
| `project-charter-writer` | 0 | 0 | 0 | 0 | 0 | 8 |
| `project-closure-report-writer` | 0 | 0 | 0 | 0 | 0 | 8 |
| `project-status-reporter` | 0 | 0 | 0 | 0 | 0 | 3 |
| `quick-prompt-coach` | 0 | 0 | 0 | 0 | 0 | 2 |
| `report-requirements-builder` | 0 | 0 | 0 | 0 | 0 | 1 |
| `risk-register-manager` | 0 | 0 | 0 | 0 | 0 | 4 |
| `runbook-writer` | 0 | 0 | 0 | 0 | 0 | 2 |
| `sales-email-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
| `scope-of-work-drafter` | 0 | 0 | 0 | 0 | 0 | 2 |
| `tender-response-writer` | 0 | 0 | 0 | 0 | 0 | 1 |
