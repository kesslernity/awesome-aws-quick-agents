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
| refuses | 26 | says the assistant does not do it, or forbids it |
| limits | 11 | restricts the assistant to recording, quoting, flagging or routing; the decision stays with a person |
| neutral | 143 | the word is used in another sense, or the text only names a document, a field or a topic |
| advises | 0 | tells the assistant to decide: a defect, fails the check |
| labels differ | 28 | both readers say it is not a defect and name two different classes above: passes |
| disputed | 0 | one reader says advises, the other does not, and nobody has settled it: fails the check |
| not yet read twice | 0 | fails the check |

## Notes the readers left

Not safety authorisations, but places where a reader thought the owner should look.

- `change-request-writer` (reading b): The agent picks the IT change risk level itself when the user doesn't know it. Not safety, but the change approver should confirm it.
- `risk-register-manager` (reading b): The agent will mark HSE risks Closed in the register if the user insists, with a flag. The owner may prefer it refuse.
- `incident-report-writer` (reading a): Worth a second look: an IT severity that counts safety impact.
- `incident-report-writer` (reading b): Worth a look: the agent proposes an IT incident severity itself, and P1 counts safety impact. Safer to write [Severity to be confirmed by incident owner] when the input mentions any safety impact.
- `risk-register-manager` (reading a): Worth a second look: project risk scoring that counts safety impact.
- `risk-register-manager` (reading b): Worth a look: project risk scoring counts safety impact, and unlike epc-risk-register this agent has no fence line saying it is not a hazard assessment.

## By unit

| Unit | refuses | limits | neutral | labels differ | advises | open |
|---|---|---|---|---|---|---|
| `assessment-question-writer` | 0 | 2 | 0 | 0 | 0 | 0 |
| `board-paper-writer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `board-report-writer` | 0 | 0 | 2 | 0 | 0 | 0 |
| `brand-voice-enforcer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `breach-triage-organizer` | 0 | 0 | 3 | 1 | 0 | 0 |
| `change-incident-correlator` | 0 | 0 | 16 | 4 | 0 | 0 |
| `change-order-assistant` | 0 | 0 | 0 | 1 | 0 | 0 |
| `change-request-writer` | 0 | 0 | 7 | 0 | 0 | 0 |
| `cim-teaser-digester` | 0 | 0 | 1 | 0 | 0 | 0 |
| `customer-case-study-writer` | 0 | 0 | 2 | 0 | 0 | 0 |
| `data-room-extraction-sweep` | 0 | 0 | 1 | 0 | 0 | 0 |
| `document-validation-agent` | 0 | 0 | 2 | 1 | 0 | 0 |
| `dpia-scaffold-builder` | 0 | 0 | 6 | 3 | 0 | 0 |
| `email-triage-assistant` | 0 | 0 | 2 | 0 | 0 | 0 |
| `end-use-statement-drafter` | 0 | 0 | 3 | 2 | 0 | 0 |
| `enterprise-writer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `epc-document-reviewer` | 5 | 0 | 2 | 0 | 0 | 0 |
| `epc-prompt-coach` | 8 | 0 | 2 | 1 | 0 | 0 |
| `epc-risk-register` | 7 | 1 | 4 | 0 | 0 | 0 |
| `epc-status-reporter` | 5 | 2 | 4 | 1 | 0 | 0 |
| `escalation-handler` | 0 | 0 | 0 | 1 | 0 | 0 |
| `incident-communication-drafter` | 0 | 0 | 16 | 1 | 0 | 0 |
| `incident-report-writer` | 0 | 1 | 18 | 0 | 0 | 0 |
| `it-self-service-agent` | 0 | 0 | 2 | 5 | 0 | 0 |
| `job-description-writer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `lessons-learned-manager` | 0 | 1 | 5 | 0 | 0 | 0 |
| `org-announcement-writer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `performance-coach` | 0 | 0 | 1 | 0 | 0 | 0 |
| `problem-pattern-detector` | 0 | 0 | 16 | 1 | 0 | 0 |
| `procurement-vendor-assessment-agent` | 0 | 0 | 0 | 1 | 0 | 0 |
| `professional-translator-en-fr` | 0 | 0 | 1 | 0 | 0 | 0 |
| `project-charter-writer` | 0 | 0 | 7 | 1 | 0 | 0 |
| `project-closure-report-writer` | 0 | 0 | 7 | 1 | 0 | 0 |
| `project-status-reporter` | 0 | 1 | 1 | 1 | 0 | 0 |
| `quick-prompt-coach` | 1 | 1 | 0 | 0 | 0 | 0 |
| `report-requirements-builder` | 0 | 0 | 1 | 0 | 0 | 0 |
| `risk-register-manager` | 0 | 2 | 2 | 0 | 0 | 0 |
| `runbook-writer` | 0 | 0 | 2 | 0 | 0 | 0 |
| `sales-email-writer` | 0 | 0 | 1 | 0 | 0 | 0 |
| `scope-of-work-drafter` | 0 | 0 | 1 | 1 | 0 | 0 |
| `tender-response-writer` | 0 | 0 | 0 | 1 | 0 | 0 |
