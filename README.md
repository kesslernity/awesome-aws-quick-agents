# Awesome AWS Quick Agents

> **Not published.** No agent here has been created in AWS Quick yet.

<!-- status:start -->
> **Generator status.** 82 agents in the source. 0 ready, 82 blocked. Blockers by kind: dash 82, starters 23, starter-marks 0, vendor 4. An agent with more than one blocker is counted under each. The blocked agents and their reasons are in [`WORKLIST.md`](WORKLIST.md). `agents/` holds only the agents with no blocker.
<!-- status:end -->

Agent definitions for AWS Quick: a name, a description, starter prompts and an instruction block, one folder per agent. Each agent does one job from what the user pastes or attaches, and returns a draft a person can check.

Not affiliated with, or endorsed by, Amazon Web Services.

## What an agent here is

In AWS Quick an agent is a configuration: instructions, the knowledge it may use, and the tools it may call. Each folder under `agents/<domain>/<name>/` holds two files with the same content in two shapes:

| File | For |
|---|---|
| `README.md` | A person creating the agent by hand: copy each field into the agent editor |
| `create-agent.json` | An administrator using the AWS Quick `CreateAgent` API: the request body, without the account ID |

The JSON follows the request syntax in the AWS Quick API Reference, read on 30 November 2026. It has not been sent to the API yet.

## Where these come from

Generated from [awesome-copilot-chat-agents](https://github.com/kesslernity/awesome-copilot-chat-agents?utm_source=github&utm_medium=repo&utm_campaign=aws_quick_agents) by `tools/generate.py`. One text, several repositories. The generator changes four things, and `MANIFEST.json` records each:

1. **Fields.** The source page becomes the fields AWS Quick's agent definition has.
2. **Starter prompts.** AWS Quick takes at most <!-- starters_max:start -->3<!-- starters_max:end -->, each at most <!-- starter_len:start -->100<!-- starter_len:end --> characters. A source page has <!-- source_starters:start -->4<!-- source_starters:end -->. The generator keeps the ones that fit, in order. It removes the one pair of backticks the source wraps around a starter, and never shortens or rewords one.
3. **Vendor terms.** A map of <!-- term_map_count:start -->4<!-- term_map_count:end --> phrases, applied to the instruction block only, on whole words. Each rewrite is recorded per agent in `MANIFEST.json`.
4. **Source-platform lines.** Only the instruction block, the starter prompts and three front matter fields (name, description, audience) are carried. Notes about the source platform, and claims of testing on it, are not.

## What holds an agent back

An agent with a blocker is written to `build/agents-draft/`, which git ignores, and is listed in `WORKLIST.md`. When its blockers are cleared, `python3 tools/generate.py` writes it to `agents/`.

<!-- blockers:start -->
| Blocker | Meaning | Agents blocked | What clears it |
|---|---|---|---|
| dash | A dash other than the ASCII hyphen is in the text that would ship | 82 | Replace it with a hyphen, a comma or a full stop in the source repository, then regenerate |
| starters | Fewer than 2 non-empty source starter prompts fit in 100 characters | 23 | Write starter prompts of at most 100 characters in the source repository, then regenerate |
| starter-marks | A source starter prompt still holds a backtick after its one wrapping pair is removed. A starter is plain text in AWS Quick, so the backtick would show as a character | 0 | Write the starter prompt as plain text in the source repository, with no backtick inside the wrapping pair, then regenerate |
| vendor | A name of the source platform is still in the text (M365, Microsoft 365, Office 365, Copilot, Copilot Studio, Power Automate, Power Platform) | 4 | Rewrite the sentence in the source repository, or add the phrase to `TERM_MAP` in `tools/generate.py`, then regenerate |
<!-- blockers:end -->

Teams, Outlook, SharePoint and OneDrive are not blockers: a user's own content may come from them, and an agent may be told to work on a pasted chat or mail. `MANIFEST.json` lists them per agent under `mentions` so a person can read each one in context. `mentions` is a word match, so it can list a common word (Outlook, Teams) used in its ordinary sense.

## Keeping this page honest

The status block, the blocker table and the numbers in the list above sit between a pair of HTML comments, `name:start` and `name:end`. `tools/generate.py` fills them, and `python3 tools/generate.py --check` fails if any of them, `agents/`, `MANIFEST.json` or `WORKLIST.md` would change. Do not edit the text between markers by hand.

## The safety rule

AI prepares, a qualified human decides. No agent here may be told to issue, approve or decide a safety matter: a permit to work, an isolation, a confined space entry, a job safety analysis, the classification of a safety incident, an inspection sign-off.

`tools/safety_screen.py` finds every block of text that uses safety vocabulary and fails until two separate readers have classed it. It fails on any block that hands such a decision to the assistant. The record, with what the screen cannot see, is [`docs/SAFETY.md`](docs/SAFETY.md). It was run on the drafts in `build/agents-draft/`, since no agent is ready yet.

## Before a release

```bash
python3 tools/generate.py --check
python3 tools/generate_selftest.py
python3 tools/safety_screen.py --check
python3 tools/safety_selftest.py
```

All four need PyYAML or the standard library only. PyYAML is not part of Python: install it with `python3 -m pip install pyyaml`.

## Licence

CC BY-SA 4.0.

Built by [Kesslernity](https://www.kesslernity.com/?utm_source=github&utm_medium=readme&utm_campaign=awesome-aws-quick-agents).
