# Overrides

One JSON file per agent, named after the source page's file name: `overrides/<file name>.json`. It holds what a person decided for that one agent, so the decision survives every run of `tools/generate.py`. Change the source repository instead when the fix is right for every product.

Each file is one JSON object. `why` is required. Every other key is optional.

| Key | What it does |
|---|---|
| `why` | Why the override exists, in a sentence or two. Shown to the next person who reads the file |
| `exclude` | Leave the page out. The text is the reason, listed in `WORKLIST.md` and `MANIFEST.json` |
| `agent_id` | Another AgentId and folder name than the file name |
| `fields` | `name`, `description` or `audience`, for a page whose front matter lacks them or has none |
| `knowledge` | What the agent needs to know, shown on its page. Use it when the source names a product the agent will not have in AWS Quick |
| `starters` | 2 or 3 starter prompts, plain text, at most 100 characters each, no backtick. They replace the source's |
| `patches` | A list of `{"field", "old", "new"}`. `field` is one of `name`, `description`, `audience`, `knowledge`, `instructions`. `old` must be in that field exactly once |
| `terms` | Phrases to replace in this agent only, on whole words, longest first. Each must be found at least once |

The order in a run: `fields`, then `patches`, then `starters`, then `terms`, then the shared term map and the dash rewrite. The blockers look at the result.

## Why a run stops

An override that does nothing, or no longer does what its author meant, is worse than none. So the run stops, and names the file, when:

- the file names no source page, or holds a key the generator does not know, or has no `why`;
- a starter breaks a product limit, or holds a backtick;
- a patch's `old` text is found zero times or more than once, because the source changed under it;
- a term is not found anywhere in the agent's carried text.

When a source page is fixed, delete its override, run the generator, and read the diff.

## What is here today

- 49 files hold hand-written starter prompts, where the source's were over 100 characters. Each keeps the task and the placeholders of the one it replaces.
- 4 give the fields of a page with no front matter.
- 7 replace Microsoft 365 or Copilot wording with AWS Quick wording in one agent.
- 2 leave a page out: one has no fenced instruction block in the source, one hands work to other agents, which AWS Quick has no equivalent for yet.

Run `ls overrides` for the list, and read `why` in each file for the reason.
