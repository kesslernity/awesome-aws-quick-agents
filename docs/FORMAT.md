# The AWS Quick agent definition, and where each limit comes from

Everything `tools/generate.py` enforces is on this page with its source. Nothing here comes from creating an agent in the product yet.

Every number the generator holds as a constant sits between a pair of HTML comments, `name:start` and `name:end`. The generator fills them and `python3 tools/generate.py --check` fails if one is out of date. The other numbers on this page are copied from the sources by hand and are not checked.

Sources:

| Short name | What it is | Read |
|---|---|---|
| **API: CreateAgent** | AWS Quick API Reference, `CreateAgent` | live, 30 Nov 2026 |
| **API: prompt** | AWS Quick API Reference, `CustomPromptInputParameters` | live, 30 Nov 2026 |
| **Guide: agents** | AWS Quick User Guide, "Create and configure agents" | live, 30 Nov 2026 |
| **Guide: limits** | AWS Quick User Guide, "Usage limits" | live, 30 Nov 2026 |
| **Guide: share** | AWS Quick User Guide, "Share and manage agents" | live, 30 Nov 2026 |

## Fields and limits

| Field | Limit | Source |
|---|---|---|
| `AgentId` | 1 to <!-- agent_id_max:start -->256<!-- agent_id_max:end --> characters: letters, digits, `-`, `_`, `.`, `+`. Required. "A unique identifier for the agent" | API: CreateAgent |
| `Name` | 1 to <!-- name_max:start -->50<!-- name_max:end --> characters. Required | API: CreateAgent |
| `Description` | up to <!-- desc_max:start -->1,000<!-- desc_max:end --> characters | API: CreateAgent |
| `StarterPrompts` | at most <!-- starters_max:start -->3<!-- starters_max:end --> items, each up to <!-- starter_len:start -->100<!-- starter_len:end --> characters | API: CreateAgent |
| `WelcomeMessage` | up to <!-- welcome_max:start -->300<!-- welcome_max:end --> characters | API: CreateAgent |
| `Spaces` | at most 10 | API: CreateAgent |
| `ActionConnectors` | at most 10 | API: CreateAgent |
| `AgentLifecycle` | `PREVIEW` or `PUBLISHED` | API: CreateAgent |
| Instructions, in the agent editor | up to <!-- instructions_max:start -->50,000<!-- instructions_max:end --> characters | Guide: agents, Guide: limits |
| `CustomPromptInput.NewPrompt`: `Identity`, `CustomInstructions`, `OutputStyle`, `ResponseLength`, `Tone` | each <!-- prompt_field_min:start -->5<!-- prompt_field_min:end --> to <!-- prompt_field_max:start -->350,000<!-- prompt_field_max:end --> characters, none required | API: prompt |
| Reference documents | up to 10 files, 50 MB in total, 100,000 characters of extracted text | Guide: agents |
| Maximum number of custom agents (installed and draft) | 100 | Guide: limits |

Two numbers describe the instruction text: <!-- instructions_max:start -->50,000<!-- instructions_max:end --> characters in the user guide and <!-- prompt_field_max:start -->350,000<!-- prompt_field_max:end --> per field in the API reference. This repository holds every agent to the smaller one, and to the API minimum: `CustomInstructions` must be <!-- instructions_min:start -->5<!-- instructions_min:end --> to <!-- instructions_max:start -->50,000<!-- instructions_max:end --> characters, or the run stops. The longest instruction block the generator carries today is <!-- longest_instructions:start -->8,261<!-- longest_instructions:end --> characters.

## Rules this repository adds

These are not product limits. The generator applies them, and they are listed here so nobody reads them as AWS Quick's.

| Rule | Effect |
|---|---|
| `AgentId` is the source page's file name without `.md`, unless its override gives `agent_id`, and must be unique across all domains | Two pages with the same file name stop the run, and both are named |
| At least <!-- min_starters:start -->2<!-- min_starters:end --> non-empty source starter prompts must fit in <!-- starter_len:start -->100<!-- starter_len:end --> characters | Otherwise the agent is blocked (`starters`) |
| No backtick in a source starter prompt once its one wrapping pair of backticks is removed. A starter is plain text in AWS Quick, and the generator does not guess what the author meant | Otherwise the agent is blocked (`starter-marks`) |
| Every en dash and em dash in carried text is rewritten to a hyphen, colon, comma or bracket by fixed rules (`rewrite_dashes`) | The count per agent is in `MANIFEST.json` under `dash_rewrites` |
| No other dash, and no dash written as an HTML entity, in carried text | Otherwise the agent is blocked (`dash`) |
| No name of the source platform in carried text. The text is read as the page shows it: HTML entities are unescaped, invisible characters (soft hyphen, zero-width space) are removed, a two-word name counts with its words joined (`Microsoft365`), and a plural s counts | Otherwise the agent is blocked (`vendor`) |
| `name`, `description` and `audience` in the source front matter are non-empty text | Otherwise the run stops and the page is named |
| Front matter YAML cannot read (a value with a colon and a space) is read again as plain `key: value` lines | An indented line or a key written twice stops the run. `MANIFEST.json` records how each page was read under `front_matter` |
| `knowledge_sources` in the front matter, or `knowledge` in the override, is carried and shown on the page | "None required" is shown as no knowledge |
| An override in `overrides/` must name a source page, say why, and still match the source | Otherwise the run stops and the file is named. See `overrides/README.md` |

Teams, Outlook, SharePoint and OneDrive do not block an agent. `MANIFEST.json` lists them per agent under `mentions`. `mentions` is a word match, not a reading of the sentence, so it can list a common word used in its ordinary sense: Outlook in a heading about a forecast, Teams at the start of a sentence about groups of people.

## How an agent is created

| Route | Source |
|---|---|
| From chat: describe the agent, review the draft, publish | Guide: agents |
| From file: **Customize**, **Agents**, **Create**, **From file**, select the agent definition file | Guide: agents |
| Through the API: `CreateAgent` | API: CreateAgent |

The user guide says an agent can be exported as a JSON file (Guide: share) and created from "an agent definition file" (Guide: agents). It does not publish that file's layout. `create-agent.json` here follows the API request, which is published. Whether the editor's **From file** accepts the same layout is not known, and is the first thing to test.

## What the editor holds that the API request does not show

The agent editor has an Instructions tab (name, description, instructions, welcome message and starter prompts) and a Capabilities tab (web search, skills, spaces, connectors, reference documents). The `CreateAgent` request has spaces and action connectors, and no field for skills or web search. So an agent created through the API may need its capabilities set in the editor afterwards. Untested.

## A boundary that is an instruction, not a lock

The user guide says the spaces and connectors you add to an agent are its primary sources, and that the agent can also use other spaces and connectors the user has access to. Adding them focuses the agent; it does not fence it. Every agent here is told to work only from what the user gives it. That sentence is a behaviour the agent is asked to keep, and should be described that way.
