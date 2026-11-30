#!/usr/bin/env python3
"""Generate AWS Quick agent definitions from the source agent repository.

The agents here are NOT hand written. They are generated from
kesslernity/awesome-copilot-chat-agents, which holds one Markdown page per
agent: front matter, a list of conversation starters and one fenced
instruction block under "## Instructions".

What the generator changes, and nothing else:

  1. Fields. Each agent becomes the fields AWS Quick's agent definition has:
     Name, Description, Starter prompts, Instructions. Limits are the ones in
     the AWS Quick API Reference (CreateAgent, CustomPromptInputParameters) and
     the User Guide (Usage limits), both read live on 30 Nov 2026.
  2. Starter prompts. AWS Quick allows at most 3, each at most 100 characters.
     The generator keeps the non-empty source starters that fit, in source
     order, up to 3. It removes the one pair of backticks the source wraps
     around a starter and otherwise never shortens or rewrites one.
  3. Vendor terms. TERM_MAP below, applied to the instruction block only, on
     whole words. Each rewrite is recorded per agent in MANIFEST.json.
  4. Source-platform lines. Only the instruction block, the starters and the
     front matter fields name, description and audience are carried. The line
     that says where to paste the block, the deployment notes and the fields
     that claim testing on the source platform are not.

A page the generator cannot read with certainty stops the run and is named:
front matter that is not between two lines of exactly three hyphens, a name,
description or audience that is not non-empty text, no instruction fence, a
fence that never closes, more than one fenced block, instructions outside
5 to 50,000 characters, or a file name already used by a page in another
domain (the file name is the AgentId, which must be unique).

Blockers. An agent is written to agents/ only when it has none. Anything else
goes to build/agents-draft/, which is ignored by git, and is listed in
WORKLIST.md with the reason:

  dash       a Unicode dash other than the ASCII hyphen in any carried text
             (house style), also when written as an HTML entity
  starters   fewer than MIN_STARTERS non-empty source starters fit in 100
             characters
  starter-marks
             a source starter still holds a backtick after its one wrapping
             pair is removed. A starter is plain text in the product, and the
             generator does not guess what the author meant
  vendor     a name of the source platform (VENDOR_NAMES) is still in carried
             text after the term map, also as a plural ("Copilots"), written
             with HTML entities, split by an invisible character, or with
             its two words joined ("Microsoft365")

Teams, Outlook, SharePoint and OneDrive are not blockers. A user's own content
may come from them. Each agent's MANIFEST.json record lists them under
"mentions".

The numbers in README.md and docs/FORMAT.md that the generator knows sit
between HTML comment markers (see DOC_MARKERS). A run fills them.

    python3 tools/generate.py                 # source: ../awesome-copilot-chat-agents
    python3 tools/generate.py --check         # exit 1 if tracked output would change

--check compares what git tracks: agents/, MANIFEST.json, WORKLIST.md and the
marked parts of README.md and docs/FORMAT.md. It writes nothing and does not
look at build/.

Needs PyYAML: python3 -m pip install pyyaml.
"""
import argparse, collections, hashlib, html, json, pathlib, re, subprocess, sys, unicodedata

try:
    import yaml
except ImportError:
    sys.exit("PyYAML is required: python3 -m pip install pyyaml")

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT, DRAFT = ROOT / "agents", ROOT / "build" / "agents-draft"
DEFAULT_SOURCE = ROOT.parent / "awesome-copilot-chat-agents"

# AWS Quick API Reference, read live 30 Nov 2026
NAME_MAX, DESC_MAX = 50, 1000                 # CreateAgent: Name, Description
STARTERS_MAX, STARTER_LEN = 3, 100            # CreateAgent: StarterPrompts
WELCOME_MAX = 300                             # CreateAgent: WelcomeMessage
PROMPT_FIELD_MIN, PROMPT_FIELD_MAX = 5, 350000   # CustomPromptInputParameters: each field
AGENT_ID_MAX = 256                            # CreateAgent: AgentId
AGENT_ID = re.compile(r"^[0-9a-zA-Z\-_.+]{1,%d}$" % AGENT_ID_MAX)
# AWS Quick User Guide, "Usage limits" and "Create and configure agents", read live 30 Nov 2026
INSTRUCTIONS_MAX = 50000
# CustomInstructions is the field the instructions go into, so it takes the
# API minimum and the smaller of the two maximums.
INSTRUCTIONS_MIN = PROMPT_FIELD_MIN
MIN_STARTERS = 2                              # house rule, not a product rule

# Documents that carry generator facts. Every number in them that the
# generator knows sits between <!-- name:start --> and <!-- name:end -->. The
# generator fills the markers and --check compares them, so a document cannot
# keep an old number while --check says clean. Each file must hold every
# marker listed for it: removing one is reported, not ignored.
DOC_MARKERS = {
    "README.md": ["status", "blockers", "starters_max", "starter_len", "source_starters",
                  "term_map_count"],
    "docs/FORMAT.md": ["agent_id_max", "name_max", "desc_max", "starters_max", "starter_len",
                       "welcome_max", "instructions_min", "instructions_max",
                       "prompt_field_min", "prompt_field_max", "min_starters",
                       "longest_instructions"],
}
MARKER = re.compile(r"<!-- ([a-z0-9_]+):start -->(.*?)<!-- \1:end -->", re.S)

# Applied longest first, to the instruction block only. Each entry replaces the
# source platform's name for its data with the neutral word. These agents work
# from pasted input, and the sentence stays a boundary the agent is told to keep.
TERM_MAP = {
    "M365 email": "email",
    "M365 calendar": "calendar",
    "M365 systems": "connected systems",
    "M365 data": "connected data",
}
# The source platform's own names. Any of them left in carried text is a
# blocker. Matched without regard to case, on word boundaries, longest first
# so "Copilot Studio" is reported as itself and not as "Copilot". Any run of
# white space, a non-breaking space included, may sit between the words of a
# two-word name, and so may nothing at all: "Microsoft365" and "CopilotStudio"
# are found, which is also what a name split by an invisible character becomes
# once that character is removed. A single-word name still needs a word
# boundary on both sides. A plural s is part of the match, so "Copilots" and
# "M365s" are found.
VENDOR_NAMES = ["M365", "Microsoft 365", "Office 365", "Copilot", "Copilot Studio",
                "Power Automate", "Power Platform"]
VENDOR = re.compile(r"(?<!\w)(" + "|".join(
    re.escape(n).replace(r"\ ", r"\s*") for n in sorted(VENDOR_NAMES, key=len, reverse=True)
) + r")s?(?!\w)", re.I)
# Characters that take no room on the page: every Unicode format character
# (category Cf), which covers the soft hyphen U+00AD, the zero-width space
# U+200B, the zero-width joiners U+200C and U+200D, the word joiner U+2060 and
# the byte order mark U+FEFF. One inside a name hides it from a word match
# while the reader still sees the name. A list of five was not enough: the
# word joiner got through.
def strip_invisible(text):
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
# Products a user's own content may come from. Not blockers: an agent may be
# told to work on a pasted Teams chat. Listed per agent in MANIFEST.json under
# "mentions" so a person can see them. Teams and Outlook are matched with their
# capital letter only, because "teams" and "outlook" are ordinary English words.
MENTIONS = [("Teams", re.compile(r"(?<!\w)Teams(?!\w)")),
            ("Outlook", re.compile(r"(?<!\w)Outlook(?!\w)")),
            ("SharePoint", re.compile(r"(?<!\w)SharePoint(?!\w)", re.I)),
            ("OneDrive", re.compile(r"(?<!\w)OneDrive(?!\w)", re.I))]
# Every Unicode dash other than the ASCII hyphen-minus: any character of the
# category "dash punctuation" (Pd), which covers U+2010 to U+2015, the two-em
# and three-em dashes U+2E3A and U+2E3B and the small and full-width forms,
# plus the minus sign U+2212, which is a symbol and looks like a dash. A list
# of ten was not enough: the two-em dash got through.
def is_dash(ch):
    return (unicodedata.category(ch) == "Pd" and ch != "-") or ch == "\u2212"


def vendor_names(text):
    """Canonical spelling of each source-platform name found in text.

    The text is read the way a person sees it on the rendered page: HTML
    entities are unescaped first (as the dash blocker does), so
    "Microsoft&nbsp;365" is found, and invisible characters are removed, so a
    name split by a soft hyphen or a zero-width space is found too. Removing
    such a character leaves the two words joined, so a match is looked up
    with all its white space taken out: "Microsoft365" and "Microsoft 365"
    both report "Microsoft 365".
    """
    text = strip_invisible(html.unescape(text))
    canon = {re.sub(r"\s+", "", n).lower(): n for n in VENDOR_NAMES}
    return sorted({canon[re.sub(r"\s+", "", m).lower()] for m in VENDOR.findall(text)})


# One row per blocker: name, meaning, what clears it. WORKLIST.md and the
# README table are both built from these rows, so they cannot disagree.
BLOCKER_INFO = [
    ("dash", "A dash other than the ASCII hyphen is in the text that would ship",
     "Replace it with a hyphen, a comma or a full stop in the source repository, then regenerate"),
    ("starters", f"Fewer than {MIN_STARTERS} non-empty source starter prompts fit in {STARTER_LEN} characters",
     f"Write starter prompts of at most {STARTER_LEN} characters in the source repository, then regenerate"),
    ("starter-marks", "A source starter prompt still holds a backtick after its one wrapping pair "
     "is removed. A starter is plain text in AWS Quick, so the backtick would show as a character",
     "Write the starter prompt as plain text in the source repository, with no backtick inside "
     "the wrapping pair, then regenerate"),
    ("vendor", "A name of the source platform is still in the text (" + ", ".join(VENDOR_NAMES) + ")",
     "Rewrite the sentence in the source repository, or add the phrase to `TERM_MAP` in "
     "`tools/generate.py`, then regenerate"),
]


def summary_sentence(total, ready, blocked):
    """The one count sentence. WORKLIST.md and the README status both use it."""
    return f"{total} agents in the source. {ready} ready, {blocked} blocked."


def doc_values(records, kinds):
    """The text that goes between each pair of markers in the documents."""
    total = len(records)
    blocked = sum(1 for r in records if r["blockers"])
    in_source = sorted({r["starters_in_source"] for r in records})
    table = ["| Blocker | Meaning | Agents blocked | What clears it |", "|---|---|---|---|"]
    table += [f"| {k} | {meaning} | {kinds[k]} | {clears} |" for k, meaning, clears in BLOCKER_INFO]
    by_kind = ", ".join(f"{k} {kinds[k]}" for k, _, _ in BLOCKER_INFO)
    status = (f"> **Generator status.** {summary_sentence(total, total - blocked, blocked)} "
              f"Blockers by kind: {by_kind}. An agent with more than one blocker is counted under "
              f"each. The blocked agents and their reasons are in [`WORKLIST.md`](WORKLIST.md). "
              f"`agents/` holds only the agents with no blocker.")
    return {
        "status": "\n" + status + "\n",
        "blockers": "\n" + "\n".join(table) + "\n",
        "agent_count": str(total), "ready": str(total - blocked), "blocked": str(blocked),
        "blocked_dash": str(kinds["dash"]), "blocked_starters": str(kinds["starters"]),
        "blocked_vendor": str(kinds["vendor"]),
        "source_starters": (str(in_source[0]) if len(in_source) == 1
                            else f"{in_source[0]} to {in_source[-1]}"),
        "term_map_count": str(len(TERM_MAP)),
        "agent_id_max": f"{AGENT_ID_MAX:,}", "name_max": f"{NAME_MAX:,}", "desc_max": f"{DESC_MAX:,}",
        "starters_max": f"{STARTERS_MAX:,}", "starter_len": f"{STARTER_LEN:,}",
        "welcome_max": f"{WELCOME_MAX:,}", "min_starters": f"{MIN_STARTERS:,}",
        "instructions_min": f"{INSTRUCTIONS_MIN:,}", "instructions_max": f"{INSTRUCTIONS_MAX:,}",
        "prompt_field_min": f"{PROMPT_FIELD_MIN:,}", "prompt_field_max": f"{PROMPT_FIELD_MAX:,}",
        "longest_instructions": f"{max(r['instruction_chars'] for r in records):,}",
    }


def fill_markers(rel, text, values):
    """Return (new text, problems) for one document. A problem is a marker the
    file should hold and does not, or a marker name the generator does not
    know. Either one means a number in the file is no longer under control."""
    found = {m.group(1) for m in MARKER.finditer(text)}
    problems = [f"{rel}: marker '{n}' is missing" for n in DOC_MARKERS[rel] if n not in found]
    problems += [f"{rel}: marker '{n}' is not one the generator fills" for n in sorted(found - set(values))]
    new = MARKER.sub(lambda m: (f"<!-- {m.group(1)}:start -->{values[m.group(1)]}<!-- {m.group(1)}:end -->"
                                if m.group(1) in values else m.group(0)), text)
    return new, problems


def count_dashes(text):
    """Dashes in text, including ones written as an HTML entity such as
    &mdash;, which a Markdown page shows as the dash itself."""
    return sum(1 for ch in html.unescape(text) if is_dash(ch))


def retarget(text):
    """Apply TERM_MAP to text. Return the new text and the phrases that fired.

    A phrase matches only as whole words, and not when a hyphen joins it to a
    neighbour: "M365 database" and "non-M365 data" are left alone, so the
    vendor blocker reports them instead of a rewrite changing what the
    sentence says. When "a" or "an" stands before the phrase, the article is
    chosen again for the new word ("an M365 calendar" becomes "a calendar").
    The article is found in any case and keeps the case style it was written
    in: "AN" gives "A", "An" gives "A", "an" gives "a" before a consonant, and
    "A" gives "An", "a" gives "an" before a vowel. So a sentence that starts
    "An M365 systems list" becomes "A connected systems list", and a heading
    in capitals keeps a capital article. A lone "A" does not say whether the
    writer meant capitals throughout, so it is read as a sentence start.
    The choice between "a" and "an" looks at the first letter of the new word.
    That is right for every word in TERM_MAP today. A new entry whose first
    letter and first sound differ ("hour", "user") needs a rule here first.
    """
    fired = []
    for old, new in sorted(TERM_MAP.items(), key=lambda kv: -len(kv[0])):
        # [Aa][Nn]? and not re.I: the phrase itself must keep matching in its own case
        rx = re.compile(r"(?:(?<![\w-])([Aa][Nn]?)(\s+))?(?<![\w-])" + re.escape(old) + r"(?![\w-])")

        def swap(m, new=new):
            if not m.group(1):
                return new
            art = "an" if new[0].lower() in "aeiou" else "a"
            written = m.group(1)
            if len(written) > 1 and written.isupper():
                art = art.upper()
            elif written[0].isupper():
                art = art.capitalize()
            return art + m.group(2) + new

        text, n = rx.subn(swap, text)
        if n:
            fired.append(old)
    return text, fired


def parse(path):
    raw = path.read_text(encoding="utf-8")
    # Front matter sits between two lines that are exactly three hyphens. Three
    # hyphens inside a value or inside the instructions are ordinary text.
    lines = raw.split("\n")
    marks = [i for i, l in enumerate(lines) if l.rstrip() == "---"]
    if len(marks) < 2 or marks[0] != 0:
        sys.exit(f"{path}: no front matter (the page must start with a line of three hyphens, "
                 f"and a second such line must end the front matter)")
    try:
        fm = yaml.safe_load("\n".join(lines[1:marks[1]]))
    except yaml.YAMLError as e:
        sys.exit(f"{path}: front matter is not valid YAML: {' '.join(str(e).split())} "
                 f"(a value that holds a colon followed by a space needs quotes)")
    if not isinstance(fm, dict):
        sys.exit(f"{path}: front matter is not a list of 'key: value' lines")
    for key in ("name", "description", "audience"):
        v = fm.get(key)
        # str() on anything else would ship "None", "True" or "12" as text
        if not isinstance(v, str) or not v.strip():
            sys.exit(f"{path}: front matter '{key}' must be non-empty text, found {v!r}"
                     + (" (YAML reads this word as a non-text value: put it in quotes)"
                        if v is not None and not isinstance(v, str) else ""))
    body = "\n".join(lines[marks[1] + 1:])
    block = instruction_block(path, body)
    st = re.search(r"## Conversation Starters\n(.*?)\n## ", body, re.S)
    if not st:
        sys.exit(f"{path}: no Conversation Starters section")
    starters = [unwrap(l.strip()[1:]) for l in st.group(1).split("\n")
                if l.strip() == "-" or l.strip().startswith("- ")]
    # An empty list item is not a starter: it is dropped here, before anything
    # is counted, so it can never count towards MIN_STARTERS or ship as a blank.
    return fm, block, [s for s in starters if s]


def unwrap(item):
    """One starter as the source wrote it, without the code span around it.

    The source wraps each starter in backticks. One wrapping pair is removed:
    the same number of backticks at both ends. Nothing else is touched. A
    starter is plain text in the product, so any backtick still in the result
    (inline code inside the pair, or a backtick at one end only) is not
    removed here on a guess of what the author meant: main() blocks the agent
    with "starter-marks" and a person rewrites the starter in the source.
    """
    s = item.strip()
    if s and not s.strip("`"):
        return ""                                   # nothing but backticks
    n = len(s) - len(s.lstrip("`"))
    if n and len(s) - len(s.rstrip("`")) == n:
        return s[n:-n].strip()
    return s


def code_span(text):
    """text as one Markdown code span that a backtick inside cannot end: the
    delimiter is longer than any backtick run in the text, and a space pads
    each end when the text itself starts or ends with a backtick."""
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    tick = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{tick}{pad}{text}{pad}{tick}"


# A fence line as Markdown reads it: up to three spaces, then three or more
# backticks. An opening fence may carry an info string (any case, no backtick).
# A closing fence carries nothing but the backticks.
FENCE_OPEN = re.compile(r"^ {0,3}(`{3,})[^`]*$")
FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})[ \t]*$")


def instruction_block(path, body):
    """Return the text of the one fenced block under "## Instructions".

    The section runs from the heading to the next "## " heading that is not
    inside a fence, or to the end of the page. A fence closes on the next line
    made only of at least as many backticks as opened it, so a shorter fence
    inside the block stays part of it. Anything other than exactly one closed
    block stops the run: guessing here would ship cut or unrelated text.
    """
    lines = body.split("\n")
    heads = [i for i, l in enumerate(lines) if re.match(r"^## Instructions\s*$", l)]
    if len(heads) != 1:
        sys.exit(f"{path}: expected one '## Instructions' heading, found {len(heads)}")
    blocks, opened, width, buf = [], None, 0, []
    for n in range(heads[0] + 1, len(lines)):
        line = lines[n]
        if opened is None:
            if line.startswith("## "):
                break
            m = FENCE_OPEN.match(line)
            if m:
                opened, width, buf = n, len(m.group(1)), []
        else:
            m = FENCE_CLOSE.match(line)
            if m and len(m.group(1)) >= width:
                blocks.append("\n".join(buf))
                opened = None
            else:
                buf.append(line)
    if opened is not None:
        sys.exit(f"{path}: the fence opened {opened - heads[0]} lines after '## Instructions' is never "
                 f"closed (a fence of the same length inside the block closes it early: "
                 f"open and close the block with a longer fence)")
    if not blocks:
        sys.exit(f"{path}: no opening fence (a line of three or more backticks) under '## Instructions'")
    if len(blocks) != 1:
        sys.exit(f"{path}: expected one fenced instruction block under '## Instructions', found "
                 f"{len(blocks)} (a fence of the same length inside the block closes it early: "
                 f"open and close the block with a longer fence)")
    return blocks[0]


def fenced(text):
    """Wrap text in a fence longer than any backtick run inside it, so the
    text cannot close its own block in the rendered page."""
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def cell(text):
    """Text made safe for one Markdown table cell: a bare pipe would start a
    new cell and a line break would end the row."""
    return re.sub(r"(?<!\\)\|", r"\\|", " ".join(str(text).split()))


def render_page(a):
    starters = "\n".join(f"{i}. {code_span(s)}" for i, s in enumerate(a["starters"], 1)) or "None."
    return f"""# {a['name']}

{a['description']}

| | |
|---|---|
| Domain | {cell(a['domain'])} |
| Who it is for | {cell(a['audience'])} |
| Knowledge it needs | None. It works from what the user pastes or attaches. |
| Source | [`{a['source']}`](https://github.com/kesslernity/awesome-copilot-chat-agents/blob/main/{a['source']}) |

## The four fields

Create the agent in AWS Quick, then copy each field. The file `create-agent.json` beside this page holds the same four values in the shape of the AWS Quick `CreateAgent` API request.

**Name**

{fenced(a['name'])}

**Description**

{fenced(a['description'])}

**Starter prompts** (AWS Quick takes at most {STARTERS_MAX}, each at most {STARTER_LEN} characters)

{starters}

**Instructions**

{fenced(a['instructions'])}

## Capabilities

Leave web search, spaces and connectors off unless you have a reason to add one. The instructions tell the agent to work only from what the user gives it. In AWS Quick an agent can also use other spaces and connectors the user has access to, so that boundary is an instruction the agent follows, not a technical limit.

Every output is a draft for a person to review. The agent prepares, a human decides.
"""


def render_json(a):
    body = collections.OrderedDict([
        ("AgentId", a["slug"]),
        ("Name", a["name"]),
        ("Description", a["description"]),
        ("StarterPrompts", a["starters"]),
        ("CustomPromptInput", {"NewPrompt": {"CustomInstructions": a["instructions"]}}),
    ])
    return json.dumps(body, indent=1, ensure_ascii=False) + "\n"


def source_commit(src):
    try:
        out = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def read_tree(base):
    cur = {}
    if base.is_dir():
        for p in sorted(base.rglob("*")):
            if p.is_file() and not p.name.startswith("."):
                cur[str(p.relative_to(base))] = p.read_text(encoding="utf-8", errors="replace")
    return cur


def sync(base, wanted, write):
    cur = read_tree(base)
    added = sorted(set(wanted) - set(cur))
    removed = sorted(set(cur) - set(wanted))
    changed = sorted(k for k in set(wanted) & set(cur) if wanted[k] != cur[k])
    if write:
        for rel in removed:
            (base / rel).unlink()
        for rel in added + changed:
            f = base / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(wanted[rel], encoding="utf-8")
        if base.is_dir():
            for d in sorted(base.rglob("*"), reverse=True):
                if d.is_dir() and not any(d.iterdir()):
                    d.rmdir()
    return added, removed, changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=pathlib.Path, default=DEFAULT_SOURCE)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    src = args.source.expanduser().resolve()
    try:
        next((src / "agents").iterdir(), None)
    except OSError as e:
        # glob() below hides this error and would report "no agent pages"
        sys.exit(f"cannot read {src}/agents: {e}")
    # a domain's own README is not an agent page, however its name is capitalised
    pages = sorted(p for p in (src / "agents").glob("*/*.md") if p.name.lower() != "readme.md")
    if not pages:
        sys.exit(f"no agent pages under {src}/agents")

    ready, draft, records, seen = {}, {}, [], {}
    for page in pages:
        fm, block, src_starters = parse(page)
        slug, domain = page.stem, page.parent.name
        instructions, fired = retarget(block)
        fit = [s for s in src_starters if len(s) <= STARTER_LEN][:STARTERS_MAX]
        a = {"slug": slug, "domain": domain, "name": " ".join(fm["name"].split()),
             "description": " ".join(fm["description"].split()),
             "audience": " ".join(fm["audience"].split()), "starters": fit,
             "instructions": instructions, "source": f"agents/{domain}/{page.name}"}

        # product limits: a breach here is a generator bug or a source change, so stop
        if not AGENT_ID.fullmatch(slug):          # fullmatch: "$" alone also matches before a final line break
            sys.exit(f"{page}: the file name '{slug}' is not a valid AgentId (1 to {AGENT_ID_MAX} "
                     f"letters, digits, '-', '_', '.', '+')")
        # AgentId is the file name alone, so the same name in two domains would
        # give two agents one identifier, which the API calls unique.
        if slug in seen:
            sys.exit(f"duplicate AgentId '{slug}': {seen[slug]} and {page}. Rename one of the pages.")
        seen[slug] = page
        if not 1 <= len(a["name"]) <= NAME_MAX:
            sys.exit(f"{page}: name is {len(a['name'])} characters, the maximum is {NAME_MAX}")
        if len(a["description"]) > DESC_MAX:
            sys.exit(f"{page}: description is {len(a['description'])} characters, the maximum is {DESC_MAX}")
        if not INSTRUCTIONS_MIN <= len(instructions) <= INSTRUCTIONS_MAX:
            sys.exit(f"{page}: instructions are {len(instructions)} characters, CustomInstructions "
                     f"must be {INSTRUCTIONS_MIN} to {INSTRUCTIONS_MAX}")

        carried = " ".join([a["name"], a["description"], a["audience"], instructions] + fit)
        blockers = []
        n_dash = count_dashes(carried)
        if n_dash:
            blockers.append(f"dash: {n_dash} dashes other than the ASCII hyphen in carried text")
        if len(fit) < MIN_STARTERS:
            over = [len(s) for s in src_starters if len(s) > STARTER_LEN]
            blockers.append(f"starters: {len(fit)} of {len(src_starters)} non-empty source starters fit in "
                            f"{STARTER_LEN} characters (over-length: {over})")
        # Every non-empty source starter is looked at, not only the ones kept:
        # which ones are kept changes when a person shortens another starter.
        marked = [s for s in src_starters if "`" in s]
        if marked:
            blockers.append(f"starter-marks: {len(marked)} of {len(src_starters)} non-empty source starters "
                            f"still hold a backtick after the wrapping pair is removed. Write each "
                            f"one as plain text in the source")
        # field by field: joined with a space, the last word of one field and the first of the
        # next can spell a name nobody wrote ("Solar Power" then "Automate the report")
        left = sorted(set().union(*(vendor_names(x) for x in
                                    [a["name"], a["description"], a["audience"], instructions] + fit)))
        if left:
            blockers.append(f"vendor: {', '.join(left)} still in carried text after the term map")
        mentions = [name for name, rx in MENTIONS if rx.search(carried)]

        files = {f"{domain}/{slug}/README.md": render_page(a),
                 f"{domain}/{slug}/create-agent.json": render_json(a)}
        (draft if blockers else ready).update(files)
        records.append({"slug": slug, "domain": domain, "name": a["name"], "source": a["source"],
                        "starters_kept": len(fit), "starters_in_source": len(src_starters),
                        "instruction_chars": len(instructions), "terms_rewritten": fired,
                        "mentions": mentions, "blockers": blockers,
                        "sha256": hashlib.sha256(files[f"{domain}/{slug}/README.md"].encode()).hexdigest()[:16]})

    blocked = [r for r in records if r["blockers"]]
    kinds = collections.Counter(b.split(":")[0] for r in blocked for b in r["blockers"])
    manifest = {"generated_from": {"repository": "kesslernity/awesome-copilot-chat-agents",
                                   "commit": source_commit(src)},
                "generator": "tools/generate.py", "term_map": TERM_MAP,
                "vendor_names": VENDOR_NAMES, "mention_names": [name for name, _ in MENTIONS],
                "limits": {"agent_id": AGENT_ID_MAX, "name": NAME_MAX, "description": DESC_MAX,
                           "starter_prompts": STARTERS_MAX, "starter_prompt_chars": STARTER_LEN,
                           "min_starter_prompts": MIN_STARTERS,
                           "instructions_min": INSTRUCTIONS_MIN, "instructions": INSTRUCTIONS_MAX},
                "agent_count": len(records), "ready": len(records) - len(blocked),
                "blocked": len(blocked),
                "blocked_by_kind": {k: kinds[k] for k, _, _ in BLOCKER_INFO},
                "agents": records}
    manifest_text = json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"

    lines = ["# Worklist", "",
             summary_sentence(len(records), len(records) - len(blocked), len(blocked))
             + " Generated by `tools/generate.py`; do not edit by hand.", "",
             "| Blocker | Agents | What clears it |", "|---|---|---|"]
    lines += [f"| {k} | {kinds[k]} | {clears} |" for k, _, clears in BLOCKER_INFO]
    lines += ["", "| Agent | Domain | Blockers |", "|---|---|---|"]
    for r in sorted(blocked, key=lambda r: (r["domain"], r["slug"])):
        lines.append(f"| `{r['slug']}` | {r['domain']} | {cell('; '.join(r['blockers']))} |")
    worklist = "\n".join(lines) + "\n"

    tops = {"MANIFEST.json": manifest_text, "WORKLIST.md": worklist}
    values, problems = doc_values(records, kinds), []
    for rel in DOC_MARKERS:
        f = ROOT / rel
        if not f.is_file():
            problems.append(f"{rel}: file is missing")
            continue
        tops[rel], bad = fill_markers(rel, f.read_text(encoding="utf-8"), values)
        problems += bad
    if problems and not args.check:
        # Stop before writing anything: the generator cannot put a marker back,
        # and writing the rest would leave the documents out of step.
        sys.exit("document markers need a person:\n  " + "\n  ".join(problems))

    a1 = sync(OUT, ready, write=not args.check)
    top_changed = [n for n, t in tops.items()
                   if not (ROOT / n).is_file() or (ROOT / n).read_text(encoding="utf-8") != t]
    if args.check:
        # Only tracked output is compared. build/ is ignored by git, so a clean
        # clone has none, and looking at it would report drift that no commit
        # could fix.
        drifted = [f"agents/{rel}" for part in a1 for rel in part] + top_changed + problems
        if drifted:
            print(f"CHECK: DRIFT, run tools/generate.py ({len(drifted)} differ: "
                  f"{', '.join(sorted(drifted)[:5])}{', ...' if len(drifted) > 5 else ''})")
            return 1
        print("CHECK: clean")
        return 0
    sync(DRAFT, draft, write=True)
    for n in top_changed:
        (ROOT / n).write_text(tops[n], encoding="utf-8")
    print(f"{len(records)} agents read from {src}")
    print(f"  source commit   {manifest['generated_from']['commit'][:12]}")
    print(f"  ready           {manifest['ready']}  -> agents/")
    print(f"  blocked         {manifest['blocked']}  -> build/agents-draft/")
    print("  blockers        " + ", ".join(f"{k} {kinds[k]}" for k, _, _ in BLOCKER_INFO)
          + "  (an agent can have several)")
    print(f"  term rewrites   {sum(1 for r in records if r['terms_rewritten'])} agents")
    print(f"  starters kept   {dict(sorted(collections.Counter(r['starters_kept'] for r in records).items()))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
