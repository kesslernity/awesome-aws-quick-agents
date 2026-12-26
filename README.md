# Awesome AWS Quick Agents

<!-- ready:start -->101<!-- ready:end --> ready-to-paste agents for AWS Quick. Each does one job and returns a draft a person checks.

> **Rolling AWS Quick out at work?** [The AWS Quick Deployment Kit, $97](https://store.kesslernity.com/l/aws-quick-deployment-kit?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=first_screen_paid): a 90-day plan, the governance checklist and the cost math, paid once.
>
> **Free AI tips for work, every Tuesday:** the [AI at Work](https://newsletter.kesslernity.com/?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=hero) newsletter, a four minute read.
>
> **All four free AWS Quick libraries:** [Skills](https://github.com/kesslernity/awesome-aws-quick-skills) · **Agents** (this page) · [Prompts](https://github.com/kesslernity/awesome-aws-quick-prompts) · [Flows](https://github.com/kesslernity/awesome-aws-quick-flows)

## Make one in AWS Quick

1. Pick an agent below and open its folder.
2. In AWS Quick, create an agent and copy in the name, description, starter prompts and instructions from the folder's `README.md`.
3. If the table names knowledge, add it to a space and attach the space to the agent. Otherwise leave web search and connectors off.

An administrator can use `create-agent.json` in the same folder instead: it is the body of a `CreateAgent` request, without the account ID.

**Before you share an agent backed by a space:** test with harmless documents and two test accounts, one with access to the original resource and one without. AWS says linked Quick resources retain their own access permissions, but files uploaded directly to a space are available to everyone who can access that space. Check both accounts can see only what you intend them to see before attaching real work data. This is a proposed check, not a live test of these agents. [AWS Quick spaces documentation](https://docs.aws.amazon.com/quick/latest/userguide/working-with-spaces.html).

## Videos

**[Watch the AWS Quick playlist on YouTube](https://www.youtube.com/playlist?list=PLXC7umP7uZ9M)**

Short videos on AWS Quick, under four minutes each. Start with [AWS Quick, explained](https://youtu.be/66Pr2JJ4qv4): what it is, who it's for and what it costs. New videos join the playlist as they come out.

## Use it from your AI tool

This library and the other ten free Kesslernity libraries (1,298 Copilot and AWS Quick prompts, agents, skills and flows) can be searched from your AI tool through a free MCP server at `https://mcp.kesslernity.dev/mcp`. No account, no key, and it only reads.

- **Claude Code:** `claude mcp add --transport http kesslernity https://mcp.kesslernity.dev/mcp`
- **Claude:** Customize > Connectors > Add custom connector, then paste the address.
- **AWS Quick (Enterprise):** Customize > Connectors > Create > Cloud connector > Model Context Protocol (MCP). Paste the address as the MCP server endpoint. It needs no authentication.

Then ask for a job in your own words, like "an AWS Quick skill to triage my inbox". Questions about rolling AWS Quick out, governance or cost also bring up The AWS Quick Deployment Kit ($97), a paid product.

## The AWS Quick set

Four free libraries for AWS Quick, from the same author:

- [Skills](https://github.com/kesslernity/awesome-aws-quick-skills): add one once, then ask for the job in your own words.
- **Agents** (this page): paste one in; each does one job and returns a draft.
- [Prompts](https://github.com/kesslernity/awesome-aws-quick-prompts): copy one into Chat, Research, Spaces, Quick Sight or Flows.
- [Flows](https://github.com/kesslernity/awesome-aws-quick-flows): a job Quick does the same way every time.

**Newsletter:** [AI at Work](https://newsletter.kesslernity.com/?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=aws_quick_set) is free and comes out every Tuesday. The [18 December issue](https://newsletter.kesslernity.com/p/free-for-aws-quick-136-skills-101-agents-30-prompts-15-flows-and-a-short-video-series?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=aws_quick_set) covers all four libraries.

**Rolling AWS Quick out at work?** [The AWS Quick Deployment Kit, $97](https://store.kesslernity.com/l/aws-quick-deployment-kit?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=aws_quick_set) gives you a 90-day plan, the governance checklist and the cost math, paid once. Training others or reselling? [The Trainer & Reseller Licence, $997](https://store.kesslernity.com/l/aws-quick-deployment-kit-trainer?utm_source=github&utm_medium=readme&utm_campaign=awsq_agents&utm_content=aws_quick_set_trainer). Both are paid products with their own terms.

## The agents

<!-- catalogue:start -->
- **EPC and energy (4):** [EPC Document Reviewer](agents/industry/epc-energy/epc-document-reviewer/), [EPC Prompt Coach](agents/industry/epc-energy/epc-prompt-coach/), [EPC Risk Register](agents/industry/epc-energy/epc-risk-register/), [EPC Status Reporter](agents/industry/epc-energy/epc-status-reporter/)
- **Investment banking (5):** [CIM & Teaser Digester](agents/industry/investment-banking/cim-teaser-digester/), [Data Room Extraction Sweep](agents/industry/investment-banking/data-room-extraction-sweep/), [Deal Precedent Finder](agents/industry/investment-banking/deal-precedent-finder/), [Deal Requirements Navigator](agents/industry/investment-banking/structuring-requirements-navigator/), [Term Sheet Consistency Check](agents/industry/investment-banking/term-sheet-consistency-checker/)
- **Commercial and legal (11):** [Back-Charge Drafter](agents/commercial-legal/back-charge-drafter/), [Change Order Assistant](agents/commercial-legal/change-order-assistant/), [Claims Register Manager](agents/commercial-legal/claims-register-manager/), [Compliance Checklist Builder](agents/commercial-legal/compliance-checklist-builder/), [Contract Language Simplifier](agents/commercial-legal/contract-language-simplifier/), [Document Validation Agent](agents/commercial-legal/document-validation-agent/), [Incident Communication Drafter](agents/commercial-legal/incident-communication-drafter/), [NDA & Agreement Summariser](agents/commercial-legal/nda-agreement-summariser/), [Policy Summariser](agents/commercial-legal/policy-summariser/), [Procurement / Vendor Assessment Agent](agents/commercial-legal/procurement-vendor-assessment-agent/), [Tender Response Writer](agents/commercial-legal/tender-response-writer/)
- **Connected to mail, meetings and documents (3):** [Email Triage Assistant](agents/advanced/email-triage-assistant/), [Meeting Intelligence Agent](agents/advanced/meeting-intelligence-agent/), [SharePoint Knowledge Agent](agents/advanced/sharepoint-knowledge-agent/)
- **Customer success (2):** [Customer Response Writer](agents/customer-success/customer-response-writer/), [Escalation Handler](agents/customer-success/escalation-handler/)
- **Data analytics (4):** [Data Dictionary Builder](agents/data-analytics/data-dictionary-builder/), [Data Storyteller](agents/data-analytics/data-storyteller/), [KPI Definition Writer](agents/data-analytics/kpi-definition-writer/), [Report Requirements Builder](agents/data-analytics/report-requirements-builder/)
- **Data privacy (4):** [Breach Triage Organizer](agents/data-privacy/breach-triage-organizer/), [DPIA Scaffold Builder](agents/data-privacy/dpia-scaffold-builder/), [DSAR Intake Assistant](agents/data-privacy/dsar-intake-assistant/), [ROPA Entry Drafter](agents/data-privacy/ropa-entry-drafter/)
- **ESG (4):** [Carbon Narrative Writer](agents/esg/carbon-footprint-narrative-writer/), [ESG Commitment Tracker](agents/esg/esg-commitment-tracker/), [ESG Report Section Writer](agents/esg/esg-report-section-writer/), [Materiality Assessment Writer](agents/esg/materiality-assessment-writer/)
- **Finance (5):** [Board Paper Writer](agents/finance/board-paper-writer/), [Budget Justification Writer](agents/finance/budget-justification-writer/), [Budget Variance Analyst](agents/finance/budget-variance-analyst/), [Financial Report Writer](agents/finance/financial-report-writer/), [KPI Commentary Writer](agents/finance/kpi-commentary-writer/)
- **HR and people (8):** [Employee Onboarding Guide](agents/hr-people/employee-onboarding-guide/), [Exit Interview Analyser](agents/hr-people/exit-interview-analyser/), [Interview Question Builder](agents/hr-people/interview-question-builder/), [Job Description Writer](agents/hr-people/job-description-writer/), [Org Announcement Writer](agents/hr-people/org-announcement-writer/), [Performance Coach](agents/hr-people/performance-coach/), [Probation Review Assistant](agents/hr-people/probation-review-assistant/), [Redundancy Letter Writer](agents/hr-people/redundancy-communication-writer/)
- **IT operations (8):** [Change Request Writer](agents/it-ops/change-request-writer/), [Change-Incident Correlator](agents/it-ops/change-incident-correlator/), [Incident Report Writer](agents/it-ops/incident-report-writer/), [IT Request Scoper](agents/it-ops/it-request-scoper/), [IT Self-Service Agent](agents/it-ops/it-self-service-agent/), [Problem Pattern Detector](agents/it-ops/problem-pattern-detector/), [Runbook Writer](agents/it-ops/runbook-writer/), [Security Risk Communicator](agents/it-ops/security-risk-communicator/)
- **Learning and development (4):** [Assessment Question Writer](agents/learning-development/assessment-question-writer/), [Course Outline Builder](agents/learning-development/course-outline-builder/), [Learning Objective Writer](agents/learning-development/learning-objective-writer/), [Training Needs Analyser](agents/learning-development/training-needs-analyser/)
- **Procurement (4):** [Negotiation Prep Brief](agents/procurement/negotiation-prep-brief/), [RFP Requirements Builder](agents/procurement/rfp-requirements-builder/), [Supplier Response Comparator](agents/procurement/supplier-response-comparator/), [Vendor Scorecard Builder](agents/procurement/vendor-scorecard-builder/)
- **Productivity (1):** [AWS Quick Prompt Coach](agents/productivity/quick-prompt-coach/)
- **Project management (11):** [Action Register Tracker](agents/project-management/action-register-tracker/), [Document Reviewer](agents/project-management/document-reviewer/), [Lessons Learned Manager](agents/project-management/lessons-learned-manager/), [Meeting Pre-Brief Builder](agents/project-management/meeting-pre-brief-builder/), [Presentation Builder](agents/project-management/presentation-builder/), [Project Charter Writer](agents/project-management/project-charter-writer/), [Project Closure Report Writer](agents/project-management/project-closure-report-writer/), [Project Status Reporter](agents/project-management/project-status-reporter/), [RAID Log Manager](agents/project-management/raid-log-manager/), [Risk Register Manager](agents/project-management/risk-register-manager/), [Scope of Work Drafter](agents/project-management/scope-of-work-drafter/)
- **Sales (8):** [Account Plan Writer](agents/sales/account-plan-writer/), [Competitive Intelligence Brief](agents/sales/competitive-intelligence-brief/), [Customer Case Study Writer](agents/sales/customer-case-study-writer/), [Partnership Proposal Writer](agents/sales/partnership-proposal-writer/), [Pipeline Review Preparer](agents/sales/pipeline-review-preparer/), [RFP Response Writer](agents/sales/rfp-response-writer/), [Sales Email Writer](agents/sales/sales-email-writer/), [Win/Loss Analyser](agents/sales/win-loss-analyser/)
- **Strategy and executive (4):** [Board Report Writer](agents/strategy-executive/board-report-writer/), [Executive Decision Brief](agents/strategy-executive/executive-decision-brief/), [OKR Writer](agents/strategy-executive/okr-writer/), [Strategic Plan Structurer](agents/strategy-executive/strategic-plan-structurer/)
- **Trade compliance (4):** [End-Use Statement Drafter](agents/trade-compliance/end-use-statement-drafter/), [Export Classification Prep](agents/trade-compliance/export-classification-prep/), [Export Red Flag Checker](agents/trade-compliance/export-red-flag-checker/), [Restricted Party Screening Prep](agents/trade-compliance/restricted-party-screening-prep/)
- **Writing and communication (7):** [AI Text Humanizer](agents/writing-communication/ai-text-humanizer/), [Brand Voice Enforcer](agents/writing-communication/brand-voice-enforcer/), [Enterprise Writer](agents/writing-communication/enterprise-writer/), [Executive Briefing Builder](agents/writing-communication/executive-briefing-builder/), [Meeting Scribe](agents/writing-communication/meeting-scribe/), [Professional Translator EN↔FR](agents/writing-communication/professional-translator-en-fr/), [Tone Calibrator](agents/writing-communication/tone-calibrator/)
<!-- catalogue:end -->

Not affiliated with, or endorsed by, Amazon Web Services.

## What has been checked, and what has not

- Every field fits the AWS Quick limits in the API Reference (CreateAgent), read on 30 November 2026. The generator stops if one does not.
- None of these agents has been created in a live AWS Quick account yet, and `create-agent.json` has not been sent to the API. If you try one, an issue saying what happened helps the next person.
- The three agents under "Connected to mail, meetings and documents" expect an AWS Quick connector to your mail, meetings or document library. Check what your account's connectors can read before you rely on them.

## Where these come from

Generated from [awesome-copilot-studio-agents](https://github.com/kesslernity/awesome-copilot-studio-agents?utm_source=github&utm_medium=repo&utm_campaign=aws_quick_agents) by `tools/generate.py`. One text, several products. The generator changes these things, and `MANIFEST.json` records each one per agent:

1. **Fields.** The source page becomes the fields an AWS Quick agent has.
2. **Starter prompts.** AWS Quick takes at most <!-- starters_max:start -->3<!-- starters_max:end -->, each at most <!-- starter_len:start -->100<!-- starter_len:end --> characters. A source page has <!-- source_starters:start -->3 to 4<!-- source_starters:end -->. The generator keeps the ones that fit, in order, and removes the backticks the source wraps around each. Where the source's starters were too long, a person wrote new ones in `overrides/`.
3. **Vendor terms.** A map of <!-- term_map_count:start -->4<!-- term_map_count:end --> phrases, applied to the instruction block on whole words, plus the few changes per agent in `overrides/`. Each is recorded.
4. **Dashes.** Every en dash and em dash becomes a hyphen, colon, comma or bracket by fixed rules (`rewrite_dashes` in `tools/generate.py`). The count per agent is in `MANIFEST.json`.
5. **Overrides.** What a person decided for one agent: starters, a missing field, an exact patch, its knowledge, or leaving it out. See [`overrides/README.md`](overrides/README.md).
6. **Source-platform lines.** Only the instructions, the starters, and the name, description, audience and knowledge fields are carried. Notes about the source platform, and claims of testing on it, are not.

## What holds an agent back

<!-- status:start -->
> **Generator status.** 101 agents in the source, plus 2 left out on purpose. 101 ready, 0 blocked. Blockers by kind: dash 0, starters 0, starter-marks 0, vendor 0. An agent with more than one blocker is counted under each. The blocked agents and their reasons are in [`WORKLIST.md`](WORKLIST.md). `agents/` holds only the agents with no blocker.
<!-- status:end -->

An agent with a blocker is written to `build/agents-draft/`, which git ignores, and is listed in `WORKLIST.md`. When its blockers are cleared, `python3 tools/generate.py` writes it to `agents/`.

<!-- blockers:start -->
| Blocker | Meaning | Agents blocked | What clears it |
|---|---|---|---|
| dash | A dash other than the ASCII hyphen is in the text that would ship | 0 | Replace it with a hyphen, a comma or a full stop in the source repository, or with a patch in `overrides/`, then regenerate |
| starters | Fewer than 2 non-empty source starter prompts fit in 100 characters | 0 | Write starter prompts of at most 100 characters in the source repository, or in `overrides/`, then regenerate |
| starter-marks | A source starter prompt still holds a backtick after its one wrapping pair is removed. A starter is plain text in AWS Quick, so the backtick would show as a character | 0 | Write the starter prompt as plain text in the source repository, with no backtick inside the wrapping pair, or write the starters in `overrides/`, then regenerate |
| vendor | A name of the source platform is still in the text (M365, Microsoft 365, Office 365, Copilot, Copilot Studio, Power Automate, Power Platform, Microsoft Graph) | 0 | Rewrite the sentence in the source repository, add the phrase to `TERM_MAP` in `tools/generate.py`, or write a patch or a term in `overrides/`, then regenerate |
<!-- blockers:end -->

Teams, Outlook, SharePoint and OneDrive are not blockers: a user's own content may come from them, and AWS Quick has connectors for them. `MANIFEST.json` lists them per agent under `mentions`, so a person can read each one in context. `mentions` is a word match, so it can list a common word (Outlook, Teams) used in its ordinary sense.

## Keeping this page honest

The agent list, the status block, the blocker table and the numbers above sit between a pair of HTML comments, `name:start` and `name:end`. `tools/generate.py` fills them, and `python3 tools/generate.py --check` fails if any of them, `agents/`, `MANIFEST.json` or `WORKLIST.md` would change. Do not edit the text between markers by hand.

## The safety rule

AI prepares, a qualified human decides. No agent here may be told to issue, approve or decide a safety matter: a permit to work, an isolation, a confined space entry, a job safety analysis, the classification of a safety incident, an inspection sign-off.

`tools/safety_screen.py` finds every block of text that uses safety vocabulary and fails until two separate readers have classed it. It fails on any block that hands such a decision to the assistant. The record, with what the screen cannot see, is [`docs/SAFETY.md`](docs/SAFETY.md).

## Before a release

```bash
python3 tools/generate.py --check
python3 tools/generate_selftest.py
python3 tools/safety_screen.py --check
python3 tools/safety_selftest.py
```

A person also reads a sample of the dash rewrites (`git diff` on a few agents) before a release, since the rules read punctuation, not meaning.

All four need the standard library, and PyYAML for the generator: `python3 -m pip install pyyaml`. The generator reads the source from `../awesome-copilot-studio-agents` unless you pass `--source`.

## Licence

CC BY-SA 4.0.

Built by [Kesslernity](https://www.kesslernity.com/?utm_source=github&utm_medium=readme&utm_campaign=awesome-aws-quick-agents).
