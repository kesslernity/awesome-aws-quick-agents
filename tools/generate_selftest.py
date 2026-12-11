#!/usr/bin/env python3
"""Self-test of tools/generate.py.

    python3 tools/generate_selftest.py

What it does, in order:

1. Fixtures. It builds a small source repository and a small target
   repository in a temporary folder. The target holds a copy of generate.py,
   a README.md and a docs/FORMAT.md with every marker pair the generator
   fills. The real source is never read, the generate.py beside this file is
   never run, and nothing is written outside the temporary folder.
2. Cases. Each case runs the copied generator with --source and asserts on
   what it wrote or printed. One function per case, one rule per case.
   Most cases share one run over FIXTURE (one page per rule); a case about a
   run that must stop, or about --check, makes its own run. The second-run
   cases run the generator, change the source and run it again into the
   same target, so what the first run wrote and the second no longer wants
   is looked at too.
3. A registry. REGISTRY is the written list of case names. The run fails
   unless the set of cases that ran equals it, so a deleted or shadowed case
   is noticed.
4. Mutations. MUTATIONS is a list of exact text replacements in generate.py,
   each of which removes one rule. For each one the cases named beside it are
   run against the changed copy, and at least one of them must fail. A
   replacement text that is not found exactly once in generate.py is itself
   a problem: the mutation list has gone stale. Mutations built with each()
   are run once per named case, so every one of those cases must fail by
   itself.

The last line is always
    N of N registered cases ran, M of M mutations caught, P problems
and the exit code is 1 unless P is 0.

Python 3.9, standard library and PyYAML (which generate.py itself needs).
"""
import concurrent.futures, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time

GENERATOR = pathlib.Path(__file__).resolve().parent / "generate.py"

# Written here by hand, not read from generate.py: if the generator stops
# seeing one of these dashes, the case for that dash must fail. The generator
# asks Unicode for the category of a character (dash punctuation, plus the
# minus sign U+2212), so the two-em and three-em dashes U+2E3A and U+2E3B,
# which the old list of ten did not hold, are here too.
DASH_POINTS = ("2010", "2011", "2012", "2013", "2014", "2015", "2E3A", "2E3B", "2212", "FE58", "FE63", "FF0D")
# Every one of them but the minus sign is in the category "dash punctuation".
DASH_PUNCTUATION = tuple(cp for cp in DASH_POINTS if cp != "2212")
DASH_PLACES = ("description", "starter", "instructions", "name", "audience")
# The en dash and the em dash are rewritten to ASCII punctuation before the dash blocker looks
# (rewrite_dashes). Written as characters they ship; written as HTML entities they still block.
REWRITTEN = ("2013", "2014")
# Characters that take no room on the page. The generator removes every format
# character; the word joiner U+2060 is the one the old list of five let through.
INVISIBLE_POINTS = ("00AD", "200B", "200C", "200D", "2060", "FEFF")
VENDOR_PLAIN = (("m365", "M365"), ("microsoft-365", "Microsoft 365"), ("office-365", "Office 365"),
                ("copilot", "Copilot"), ("copilot-studio", "Copilot Studio"),
                ("power-automate", "Power Automate"), ("power-platform", "Power Platform"),
                ("microsoft-graph", "Microsoft Graph"))
NBSP = chr(0xA0)
# An invisible character written as an HTML entity: (name of the form, the entity as the source writes it).
INVISIBLE_ENTITIES = (("shy", "&shy;"), ("173", "&#173;"), ("xAD", "&#xAD;"), ("ZeroWidthSpace", "&ZeroWidthSpace;"),
                      ("8203", "&#8203;"), ("zwnj", "&zwnj;"), ("8204", "&#8204;"), ("zwj", "&zwj;"),
                      ("8205", "&#8205;"), ("65279", "&#65279;"), ("xFEFF", "&#xFEFF;"),
                      ("8288", "&#8288;"), ("x2060", "&#x2060;"), ("NoBreak", "&NoBreak;"))
# The last word of one carried field and the first word of the next spell a vendor name that nobody
# wrote. One page per pair of neighbours, in the order the fields are carried: name, description,
# audience, instructions, starters. (slug, the page, the name the two words would spell)
ACROSS_FIELDS = (
    ("name-description", dict(name="Solar Power", description="Automate the weekly report."), "Power Automate"),
    ("description-audience", dict(description="Books a desk at the office", audience="365 day planners"), "Office 365"),
    ("audience-instructions", dict(audience="Owners of solar power",
                                   instructions="Platform teams send notes.\nWork only from what the user pastes."),
     "Power Platform"),
    ("instructions-starter", dict(instructions="Work only from what the user pastes.\nNever name Microsoft",
                                  starters=("`365 days of notes, in one page`", "`Summarise these notes for me`",
                                            "`List the open actions`")), "Microsoft 365"),
    ("starter-starter", dict(starters=("`How do I store solar power`", "`Automate this list for me`",
                                       "`List the open actions`")), "Power Automate"))
# A dash written as a named HTML entity: (entity name, the code point it stands for).
DASH_ENTITY_NAMES = (("hyphen", "2010"), ("dash", "2010"), ("ndash", "2013"), ("mdash", "2014"),
                     ("horbar", "2015"), ("minus", "2212"))
# White space between the two words of a vendor name: (name of the form, the text, canonical name).
VENDOR_GAPS = (("two-spaces", "Read the Office  365 notes.", "Office 365"),
               ("three-spaces", "Read the Microsoft   365 notes.", "Microsoft 365"),
               ("tab", "Send the result to Power\tAutomate when done.", "Power Automate"),
               ("newline-indent", "Never leave Microsoft\n    365 open on a shared screen.", "Microsoft 365"),
               ("newline-tab", "Build nothing on Power\n\tPlatform yourself.", "Power Platform"),
               ("blank-line", "Send the result to Power\n\nAutomate when done.", "Power Automate"))

# Two or more blockers on one agent: (slug, the blocker kinds in the order they are reported).
BOTH = (("dash-vendor", ("dash", "vendor")), ("starters-vendor", ("starters", "vendor")),
        ("marks-vendor", ("starter-marks", "vendor")), ("dash-starters", ("dash", "starters")),
        ("dash-marks", ("dash", "starter-marks")), ("starters-marks", ("starters", "starter-marks")),
        ("all-four", ("dash", "starters", "starter-marks", "vendor")))

EN, EM = chr(0x2013), chr(0x2014)
# One page per pattern of rewrite_dashes: (case name, instructions line, what ships, dashes rewritten).
DASH_RULES = (
    ("range-en", f"Use pages 2{EN}3 only.", "Use pages 2-3 only.", 1),
    ("range-digits-spaced", f"Wait 30 {EM} 60 seconds.", "Wait 30-60 seconds.", 1),
    ("word-en", f"Translate EN{EN}FR text.", "Translate EN-FR text.", 1),
    ("table-cell", f"| Risk | {EM} |", "| Risk | - |", 1),
    ("line-start", f"{EM} First item", "- First item", 1),
    ("line-end", f"Use this layout {EM}", "Use this layout:", 1),
    ("clause", f"IMMEDIATE {EM} Respond now.", "IMMEDIATE: Respond now.", 1),
    ("clause-after-colon", f"Summary: [One sentence {EM} what it asks]", "Summary: [One sentence, what it asks]", 1),
    ("pair", f"The result {EM} not the steps {EM} matters.", "The result (not the steps) matters.", 2),
    ("pair-before-comma", f"Read it {EM} all of it {EM}, then act.", "Read it (all of it), then act.", 2),
    ("quote-not-paired", f'Flag {EM} "Hold" {EM} and stop.', 'Flag: "Hold", and stop.', 2),
)

REGISTRY = (
    # a clean agent
    "clean-ready", "clean-source-platform-lines-not-carried", "inner-fence-stays-inside",
    "fence-longer-than-inner-run", "pipe-escaped-in-table",
    # blockers: dash
    ) + tuple(f"dash-{cp}-{place}" for cp in DASH_POINTS for place in DASH_PLACES) + (
    "dash-entity-named", "dash-entity-numeric", "dash-entity-in-starter",
    "dash-entity-in-name", "dash-entity-in-audience", "dash-ascii-hyphen-does-not-block",
    ) + tuple(f"dash-entity-hex-{cp}" for cp in DASH_POINTS) + tuple(
        f"dash-entity-name-{n}" for n, _ in DASH_ENTITY_NAMES) + (
    # blockers: starters
    "starters-too-few", "starter-101-does-not-fit", "starter-100-fits", "starters-keep-first-3-that-fit",
    "starters-empty-not-counted", "starter-marks-inner", "starter-marks-one-end",
    "starter-marks-unkept",
    # blockers: more than one on the same agent
    ) + tuple(f"both-{slug}" for slug, _ in BOTH) + ("both-counted-under-each-kind",) + (
    # blockers: vendor
    ) + tuple(f"vendor-name-{slug}" for slug, _ in VENDOR_PLAIN) + (
    "vendor-plural", "vendor-lower-case", "vendor-upper-case", "vendor-nbsp", "vendor-entity",
    ) + tuple(f"vendor-invisible-{cp}" for cp in INVISIBLE_POINTS) + (
    "vendor-invisible-between-words", "vendor-joined", "vendor-joined-studio", "vendor-newline",
    "vendor-in-name", "vendor-in-description", "vendor-in-audience", "vendor-in-starter",
    "vendor-not-inside-a-word",
    ) + tuple(f"vendor-{slug}-in-{place}" for slug, _ in VENDOR_PLAIN for place in ("description", "starter")) + tuple(
        f"vendor-gap-{form}" for form, _, _ in VENDOR_GAPS) + (
    "vendor-gap-two-spaces-in-starter",
    ) + tuple(f"vendor-entity-invisible-{form}" for form, _ in INVISIBLE_ENTITIES) + (
    "vendor-entity-invisible-in-description", "vendor-entity-invisible-in-starter",
    "vendor-entity-invisible-between-words",
    ) + tuple(f"vendor-not-across-{slug}" for slug, _, _ in ACROSS_FIELDS) + (
    "vendor-inside-one-field-still-blocks",
    # mentions
    "mentions-listed", "mentions-lower-case",
    # term map
    "term-email", "term-calendar", "term-systems", "term-data", "term-all-recorded",
    "term-not-inside-word", "term-not-after-hyphen", "term-not-in-description", "term-not-in-starter",
    "term-twice", "term-three-times-with-articles", "term-two-terms-twice", "term-twice-and-outside-the-block",
    "article-an-lower", "article-an-title", "article-an-upper", "article-a-lower", "article-a-title",
    # instruction block parsing
    "no-closing-fence-stops", "two-blocks-stop", "no-fence-stops",
    "later-section-fence-not-read", "later-section-fence-with-info-not-read",
    "later-section-open-fence-not-read", "subheading-does-not-end-section",
    "heading-line-inside-block-stays-text",
    "fence-info-line-inside-stays-text", "fence-longer-info-line-inside-stays-text",
    "closing-fence-trailing-space-closes", "closing-fence-indented-3-closes",
    "fence-line-indented-4-inside-stays-text", "indented-4-line-before-block-is-not-a-fence",
    "opening-fence-info-string-ok",
    # limits
    "name-50-ok", "name-51-stops", "desc-1000-ok", "desc-1001-stops", "instr-5-ok", "instr-4-stops",
    "instr-50000-ok", "instr-50001-stops",
    "instr-grows-over-limit-after-term-map-stops", "instr-shrinks-to-limit-after-term-map-ok",
    "name-50-after-collapse-ok", "desc-1000-after-collapse-ok",
    # fields: white space collapsed
    "name-folded-is-one-line", "name-two-lines-is-one-line", "name-spaces-collapsed",
    "desc-two-lines-is-one-line",
    # file names and front matter
    "agent-id-space-stops", "agent-id-non-ascii-stops", "agent-id-other-mark-stops",
    "agent-id-all-allowed-characters-ok", "agent-id-final-line-break-stops",
    # source reading
    "source-readme-without-front-matter-skipped", "source-readme-shaped-like-a-page-skipped",
    "source-readme-lower-case-skipped", "source-readme-capitalised-skipped",
    "source-top-level-page-not-read", "source-deeper-page-not-read", "source-other-file-type-not-read",
    "source-with-only-a-readme-stops", "source-missing-stops",
    "duplicate-file-name-stops", "front-matter-number-stops", "front-matter-bool-stops",
    "front-matter-empty-stops", "front-matter-blank-stops",
    # document markers
    "marker-missing-stops", "marker-unknown-stops",
    "document-missing-format-stops", "document-missing-readme-stops",
    "check-document-missing-format", "check-document-missing-readme",
    # --check
    "check-clean", "check-clean-without-build", "check-drift-page-edited", "check-drift-page-deleted",
    "check-drift-page-added", "check-drift-manifest", "check-drift-worklist",
    "check-drift-readme-marker", "check-drift-format-marker", "check-marker-missing",
    "check-ignores-unmarked-text", "check-writes-nothing",
    # second runs
    "rerun-ready-then-blocked-leaves-agents", "rerun-blocked-then-ready-leaves-drafts",
    "rerun-removed-ready-page-leaves-agents", "rerun-removed-blocked-page-leaves-drafts",
    "rerun-moved-domain-leaves-old-folder", "rerun-changed-page-is-rewritten",
    "rerun-every-page-blocked-empties-agents", "rerun-then-check-clean",
    "check-drift-stale-page-now-blocked", "check-drift-stale-page-removed-from-source",
    # knowledge, the dash rewrite, front matter read as lines, overrides
    "dash-in-knowledge", "vendor-in-knowledge", "knowledge-shown", "knowledge-none-required",
    ) + tuple(f"dash-rule-{n}" for n, _, _, _ in DASH_RULES) + (
    "dash-rule-starter-and-name", "source-grouped-domain-read",
    "front-matter-yaml-recorded", "front-matter-lines-read", "front-matter-lines-indented-stops",
    "front-matter-lines-duplicate-key-stops",
    "override-starters-used", "override-starter-too-long-stops", "override-starter-backtick-stops",
    "override-fields-for-page-without-front-matter", "override-patch-applied", "override-patch-not-found-stops",
    "override-patch-twice-stops", "override-terms-applied", "override-term-unused-stops", "override-exclude-listed",
    "override-unknown-page-stops", "override-unknown-key-stops", "override-why-missing-stops",
    "override-knowledge-shown", "override-agent-id",
    # the numbers agree
    "numbers-manifest-matches-fixture", "numbers-readme-status", "numbers-readme-catalogue", "numbers-readme-blockers-table",
    "numbers-worklist", "numbers-readme-facts", "numbers-format-limits",
)


# ---------------------------------------------------------------- fixtures

GOOD_STARTERS = ("`What should I do first?`", "`Summarise these notes for me`", "`List the open actions`")
GOOD_INSTRUCTIONS = "You are a careful helper.\nWork only from what the user pastes.\nEvery output is a draft."


def page(name="Plain Helper", description="Turns pasted notes into a short summary.",
         audience="Operations teams", starters=GOOD_STARTERS, instructions=GOOD_INSTRUCTIONS,
         fence="```", front=None, section=None, notes="Publish it from Copilot Studio."):
    """One source page. front replaces the three front matter lines as raw
    text; section replaces everything under the Instructions heading; notes
    is the text of the Deployment Notes section that follows it."""
    if front is None:
        front = "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in
                          (("name", name), ("description", description), ("audience", audience)))
    if section is None:
        section = f"{fence}\n{instructions}\n{fence}"
    items = "\n".join(("- " + s).rstrip() for s in starters)
    # tested_on, the paste line and the deployment notes name the source
    # platform on purpose: the generator must not carry them.
    return (f"---\n{front}\ntested_on: \"Microsoft 365 Copilot Chat\"\n---\n\n# {name}\n\n"
            f"## Conversation Starters\n\n{items}\n\n## Instructions\n\n"
            f"Paste this block into the Copilot Chat instructions box.\n\n{section}\n\n"
            f"## Deployment Notes\n\n{notes}\n")


FIXTURE = {}      # slug -> {"domain", "text", "kinds"}: one page per rule, all read in one run


def agent(slug, kinds=(), domain="ops", **kw):
    """Add a page to the shared source. kinds is the blocker kinds it must get."""
    assert slug not in FIXTURE, slug
    FIXTURE[slug] = {"domain": domain, "text": page(**kw), "kinds": tuple(kinds)}


FENCE_INSTRUCTIONS = ("Reply in this shape:\n```\nSummary\n```\nA run of four backticks: ```` stays text.\n"
                      "## This line is inside the block\nEnd of the instructions.")
LONG_STARTER = "`" + "Tell me what to do next. " * 4 + "x`"          # 101 characters inside the pair
EXACT_STARTER = "`" + ("Tell me what to do next. " * 4).strip() + "!`"   # exactly 100 inside the pair

agent("clean-agent")
agent("fence-agent", instructions=FENCE_INSTRUCTIONS, fence="`````")
agent("pipe-agent", audience="Ops | Finance leads", domain="finance")
for _cp in DASH_POINTS:
    _d = chr(int(_cp, 16))
    _k = [] if _cp in REWRITTEN else ["dash"]
    agent(f"dash-{_cp}-description", _k, description=f"Turns notes {_d} into actions.")
    agent(f"dash-{_cp}-starter", _k, starters=GOOD_STARTERS[:2] + (f"`Compare A {_d} B for me`",))
    agent(f"dash-{_cp}-instructions", _k, instructions=f"Work step by step {_d} never guess.")
    agent(f"dash-{_cp}-name", _k, name=f"Notes {_d} Helper")
    agent(f"dash-{_cp}-audience", _k, audience=f"Ops {_d} Finance leads")
# The control: the ASCII hyphen is the one dash that may ship. One in every carried place.
agent("dash-ascii-hyphen", name="Hand-Written Helper", description="Turns hand-written notes into a to-do list.",
      audience="Front-line leads", instructions="Work step-by-step - never guess.",
      starters=GOOD_STARTERS[:2] + ("`Compare A - B for me`",))
agent("dash-entity-in-name", ["dash"], name="Notes &ndash; Helper")
agent("dash-entity-in-audience", ["dash"], audience="Ops &#8212; Finance leads")
agent("dash-entity-named", ["dash"], description="Turns notes &mdash; into actions.")
agent("dash-entity-numeric", ["dash"], instructions="Work step by step &#8211; never guess.")
agent("dash-entity-in-starter", ["dash"], starters=GOOD_STARTERS[:2] + ("`Compare A &#8212; B for me`",))
for _cp in DASH_POINTS:
    agent(f"dash-entity-hex-{_cp}", ["dash"], instructions=f"Work step by step &#x{_cp}; never guess.")
for _n, _cp in DASH_ENTITY_NAMES:
    agent(f"dash-entity-name-{_n}", ["dash"], starters=GOOD_STARTERS[:2] + (f"`Compare A &{_n}; B for me`",))
agent("starters-too-few", ["starters"], starters=(GOOD_STARTERS[0], LONG_STARTER, LONG_STARTER))
agent("starter-101", ["starters"], starters=(GOOD_STARTERS[0], LONG_STARTER))
agent("starter-100", starters=(GOOD_STARTERS[0], EXACT_STARTER))
agent("starters-five", starters=("`First`", LONG_STARTER, "`Second`", "`Third`", "`Fourth`"))
agent("starters-empty", ["starters"], starters=(GOOD_STARTERS[0], "", "``"))
agent("marks-inner", ["starter-marks"], starters=GOOD_STARTERS[:2] + ("`Run `ls` for me`",))
agent("marks-one-end", ["starter-marks"], starters=GOOD_STARTERS[:2] + ("`Half wrapped",))
agent("marks-unkept", ["starter-marks"], starters=GOOD_STARTERS + ("`Fourth with `code` inside`",))
for _slug, _name in VENDOR_PLAIN:
    agent(f"vendor-name-{_slug}", ["vendor"], instructions=f"Use {_name} here to find the file.")
agent("vendor-plural", ["vendor"], instructions="Compare the Copilots the team uses.")
agent("vendor-lower-case", ["vendor"], instructions="Open copilot studio and look.")
agent("vendor-upper-case", ["vendor"], instructions="NEVER LEAVE MICROSOFT 365 OPEN.")
agent("vendor-nbsp", ["vendor"], instructions=f"Read the Microsoft{NBSP}365 notes.")
agent("vendor-entity", ["vendor"], instructions="Read the Microsoft&nbsp;365 notes.")
for _cp in INVISIBLE_POINTS:
    agent(f"vendor-invisible-{_cp}", ["vendor"], instructions=f"Ask Copi{chr(int(_cp, 16))}lot for a draft.")
agent("vendor-invisible-between", ["vendor"], instructions=f"Read the Microsoft{chr(0x200B)}365 notes.")
agent("vendor-joined", ["vendor"], instructions="Read the Microsoft365 notes.")
agent("vendor-joined-studio", ["vendor"], instructions="Build it in CopilotStudio first.")
agent("vendor-newline", ["vendor"], instructions="Send the result to Power\nAutomate when done.")
agent("vendor-in-name", ["vendor"], name="Copilot Coach")
agent("vendor-in-description", ["vendor"], description="Helps a team adopt Power Platform.")
agent("vendor-in-audience", ["vendor"], audience="Office 365 admins")
agent("vendor-in-starter", ["vendor"], starters=GOOD_STARTERS[:2] + ("`How do I use Copilot?`",))
for _slug, _name in VENDOR_PLAIN:
    agent(f"vendor-{_slug}-in-description", ["vendor"], description=f"Helps a team that moved off {_name} last year.")
    agent(f"vendor-{_slug}-in-starter", ["vendor"], starters=GOOD_STARTERS[:2] + (f"`What replaces {_name} here?`",))
for _form, _text, _name in VENDOR_GAPS:
    agent(f"vendor-gap-{_form}", ["vendor"], instructions=_text)
agent("vendor-gap-two-spaces-in-starter", ["vendor"], starters=GOOD_STARTERS[:2] + ("`What replaces Power  Platform?`",))
for _form, _entity in INVISIBLE_ENTITIES:
    agent(f"vendor-entity-invisible-{_form}", ["vendor"], instructions=f"Ask Copi{_entity}lot for a draft.")
agent("vendor-entity-invisible-in-description", ["vendor"], description="Helps a team that moved off Micro&shy;soft 365.")
agent("vendor-entity-invisible-in-starter", ["vendor"], starters=GOOD_STARTERS[:2] + ("`What replaces Co&#8203;pilot?`",))
agent("vendor-entity-invisible-between", ["vendor"], instructions="Read the Office&#8203;365 notes.")
for _slug, _kw, _name in ACROSS_FIELDS:
    agent(f"across-{_slug}", **_kw)
# The control for 'across-name-description': the same pair with the name inside one field.
agent("inside-one-field", ["vendor"], name="Solar Power", description="Power Automate the weekly report.")
agent("near-vendor", instructions="The copiloted flight, the XM365 code and M365x stay as they are.")
agent("mentions-agent", instructions="Work on a pasted Teams chat, an Outlook thread, a SharePoint page "
                                     "or a OneDrive file.")
agent("mentions-lower", instructions="Two teams share an outlook on sharepoint and onedrive.")
agent("term-email", instructions="Read the M365 email thread first.")
agent("term-calendar", instructions="Read the M365 calendar entry first.")
agent("term-systems", instructions="Never write to M365 systems yourself.")
agent("term-data", instructions="Never invent M365 data yourself.")
agent("term-all", instructions="Use M365 data, M365 email, M365 systems and M365 calendar as given.")
agent("term-inside-word", ["vendor"], instructions="Query the M365 database for the row.")
agent("term-after-hyphen", ["vendor"], instructions="Leave non-M365 data alone.")
agent("term-in-description", ["vendor"], description="Works on M365 data a user pastes.")
agent("term-in-starter", ["vendor"], starters=GOOD_STARTERS[:2] + ("`Sort this M365 email for me`",))
agent("term-twice", instructions="Read the M365 email thread first. Reply to the M365 email last.")
agent("term-three-articles", instructions="Open an M365 calendar, then a M365 calendar copy, then the M365 calendar itself.")
agent("term-two-twice", instructions="M365 data in, M365 systems out, M365 data again, M365 systems again.")
agent("term-everywhere", ["vendor"], description="Sorts the M365 email a user pastes.",
      starters=GOOD_STARTERS[:2] + ("`Sort this M365 email for me`",),
      instructions="Read the M365 email first.\nNever forward the M365 email.\nAn M365 email is a draft.")
agent("article-an-lower", instructions="Check an M365 systems list before you answer.")
agent("article-an-title", instructions="An M365 systems list is given to you.")
agent("article-an-upper", instructions="AN M365 systems LIST IS GIVEN.")
agent("article-a-lower", instructions="Open a M365 email before you answer.")
agent("article-a-title", instructions="A M365 email arrives with each request.")
agent("name-50", name="N" * 50)
agent("desc-1000", description="d" * 1000)
agent("instr-5", instructions="Help.")
agent("instr-50000", instructions="x" * 50000)
# Knowledge is carried text, and it is shown on the page.
_KN = 'name: "Plain Helper"\ndescription: "Turns pasted notes into a short summary."\naudience: "Ops"\nknowledge_sources: '
agent("dash-in-knowledge", ["dash"], front=_KN + json.dumps(f"Policy pages {chr(0x2015)} shared drive", ensure_ascii=False))
agent("vendor-in-knowledge", ["vendor"], front=_KN + '"The team site in Microsoft 365"')
agent("knowledge-shown", front=_KN + '"Policy pages on the shared drive."')
agent("knowledge-none-required", front=_KN + '"None required"')
# Two or more blockers on one agent. Each part alone gives exactly one blocker of its kind.
_EM = chr(0x2015)   # a dash the generator does not rewrite
BOTH_PARTS = {"dash": {"description": f"Turns notes {_EM} into actions."},
              "vendor": {"instructions": "Use Copilot here to find the file."},
              "starters": {"starters": (GOOD_STARTERS[0], LONG_STARTER)},
              "starter-marks": {"starters": GOOD_STARTERS[:2] + ("`Half wrapped",)}}
BOTH_TEXT = {"dash": "dash: 1 dashes other than the ASCII hyphen in carried text",
             "vendor": "vendor: Copilot still in carried text after the term map"}
for _slug, _kinds in BOTH:
    _kw = {}
    for _k in _kinds:
        _kw.update(BOTH_PARTS[_k])
    if "starters" in _kinds and "starter-marks" in _kinds:
        _kw["starters"] = (LONG_STARTER, "`Half wrapped")       # one fits, and it holds a backtick
    agent(f"both-{_slug}", _kinds, **_kw)
# White space in a name or a description: YAML hands over line breaks and runs of spaces.
_REST = 'description: "A description here."\naudience: "Ops"'
agent("name-folded", front="name: >\n  Folded\n  Name Helper\n" + _REST)
agent("name-two-lines", front="name: |\n  Line One\n  Line Two\n" + _REST)
agent("name-spaces", name="  Two   Spaces Helper ")
agent("desc-two-lines", front='name: "Plain Helper"\ndescription: |\n  First line.\n  Second   line.\naudience: "Ops"')

README_DOC = """# Fixture

<!-- catalogue:start -->
?
<!-- catalogue:end -->

<!-- status:start -->
?
<!-- status:end -->

At most <!-- starters_max:start -->?<!-- starters_max:end --> starters of
<!-- starter_len:start -->?<!-- starter_len:end --> characters; the source has
<!-- source_starters:start -->?<!-- source_starters:end --> per agent. The map
holds <!-- term_map_count:start -->?<!-- term_map_count:end --> phrases.

<!-- blockers:start -->
?
<!-- blockers:end -->

This line is outside every marker.
"""
FORMAT_NAMES = ("agent_id_max", "name_max", "desc_max", "starters_max", "starter_len", "welcome_max",
                "instructions_min", "instructions_max", "prompt_field_min", "prompt_field_max",
                "min_starters", "longest_instructions")
# starter_len is written twice on purpose: both places must get the same number
FORMAT_DOC = "# Format\n\n" + "".join(f"- {n}: <!-- {n}:start -->?<!-- {n}:end -->\n" for n in FORMAT_NAMES) \
    + "- again: <!-- starter_len:start -->?<!-- starter_len:end -->\n"


# ---------------------------------------------------------------- harness

class Fail(Exception):
    """A case found the generator doing something other than the rule."""


def need(ok, message):
    if not ok:
        raise Fail(message)


class Ctx:
    """One generator text under test and one folder to work in."""

    def __init__(self, generator_text, tmp):
        self.generator_text, self.tmp, self.count, self._shared = generator_text, pathlib.Path(tmp), 0, None

    def folder(self, label):
        self.count += 1
        d = self.tmp / f"{self.count:03d}-{label}"
        d.mkdir(parents=True)
        return d

    def target(self, base, readme=README_DOC, fmt=FORMAT_DOC):
        t = base / "target"
        (t / "tools").mkdir(parents=True)
        (t / "docs").mkdir()
        (t / "tools" / "generate.py").write_text(self.generator_text, encoding="utf-8")
        (t / "README.md").write_text(readme, encoding="utf-8")
        (t / "docs" / "FORMAT.md").write_text(fmt, encoding="utf-8")
        return t

    def source(self, base, pages):
        """pages: 'domain/file.md' -> text."""
        s = base / "source"
        for rel, text in pages.items():
            f = s / "agents" / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
        return s

    def run(self, target, source, *args):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        p = subprocess.run([sys.executable, str(target / "tools" / "generate.py"), "--source", str(source)]
                           + list(args), capture_output=True, text=True, timeout=90, cwd=str(target), env=env)
        return p.returncode, p.stdout, p.stderr

    def shared(self):
        """The one run over FIXTURE, made the first time a case asks for it."""
        if self._shared is None:
            base = self.folder("shared")
            src = self.source(base, {f"{a['domain']}/{slug}.md": a["text"] for slug, a in FIXTURE.items()})
            tgt = self.target(base)
            rc, out, err = self.run(tgt, src)
            if rc != 0:
                self._shared = Fail(f"the run over the shared fixture stopped: {(err or out).strip()[-300:]}")
            else:
                manifest = json.loads((tgt / "MANIFEST.json").read_text(encoding="utf-8"))
                self._shared = {"target": tgt, "source": src, "manifest": manifest, "stdout": out,
                                "records": {r["slug"]: r for r in manifest["agents"]}}
        if isinstance(self._shared, Fail):
            raise self._shared
        return self._shared


CASES = {}
DUPLICATE_CASES = []


def case(name):
    def register(fn):
        if name in CASES:
            DUPLICATE_CASES.append(name)
        CASES[name] = fn
        return fn
    return register


def paths(sh, slug):
    rel = pathlib.Path(FIXTURE[slug]["domain"]) / slug
    return sh["target"] / "agents" / rel, sh["target"] / "build" / "agents-draft" / rel


def request(sh, slug):
    """The create-agent.json of an agent, from wherever the generator put it."""
    for d in paths(sh, slug):
        if (d / "create-agent.json").is_file():
            return json.loads((d / "create-agent.json").read_text(encoding="utf-8"))
    raise Fail(f"{slug}: no create-agent.json under agents/ or build/agents-draft/")


def instructions_of(sh, slug):
    return request(sh, slug)["CustomPromptInput"]["NewPrompt"]["CustomInstructions"]


def expect_ready(ctx, slug):
    """No blocker, both files under agents/, nothing in the drafts, not in the worklist."""
    sh = ctx.shared()
    rec = sh["records"][slug]
    need(rec["blockers"] == [], f"{slug}: expected no blocker, found {rec['blockers']}")
    out, draft = paths(sh, slug)
    for name in ("README.md", "create-agent.json"):
        need((out / name).is_file(), f"{slug}: agents/ has no {name}")
    need(not draft.exists(), f"{slug}: a ready agent is also in build/agents-draft/")
    need(f"| `{slug}` |" not in (sh["target"] / "WORKLIST.md").read_text(encoding="utf-8"),
         f"{slug}: a ready agent is listed in WORKLIST.md")
    return sh, rec


def expect_blocked(ctx, slug, blocker):
    """Exactly this one blocker, both files in the drafts, nothing under agents/, listed in the worklist."""
    sh = ctx.shared()
    rec = sh["records"][slug]
    need(rec["blockers"] == [blocker], f"{slug}: expected [{blocker!r}], found {rec['blockers']}")
    out, draft = paths(sh, slug)
    for name in ("README.md", "create-agent.json"):
        need((draft / name).is_file(), f"{slug}: build/agents-draft/ has no {name}")
    need(not out.exists(), f"{slug}: a blocked agent is under agents/")
    row = f"| `{slug}` | {FIXTURE[slug]['domain']} | {blocker} |"
    need(row in (sh["target"] / "WORKLIST.md").read_text(encoding="utf-8"),
         f"{slug}: WORKLIST.md has no row {row!r}")
    return sh, rec


DASH = "dash: 1 dashes other than the ASCII hyphen in carried text"
MARKS = ("starter-marks: 1 of {0} non-empty source starters still hold a backtick after the wrapping "
         "pair is removed. Write each one as plain text in the source")


def vendor(*names):
    return f"vendor: {', '.join(names)} still in carried text after the term map"


def few(kept, total, over):
    return f"starters: {kept} of {total} non-empty source starters fit in 100 characters (over-length: {over})"


# ---------------------------------------------------------------- cases: a clean agent

@case("clean-ready")
def _(ctx):
    # A page with no blocker is written under agents/ with the four fields as the source has them.
    sh, rec = expect_ready(ctx, "clean-agent")
    req = request(sh, "clean-agent")
    need(req["AgentId"] == "clean-agent" and req["Name"] == "Plain Helper", f"wrong id or name: {req}")
    need(req["Description"] == "Turns pasted notes into a short summary.", "description changed")
    need(req["StarterPrompts"] == [s.strip("`") for s in GOOD_STARTERS],
         f"starters are not the source ones without their wrapping pair: {req['StarterPrompts']}")
    need(instructions_of(sh, "clean-agent") == GOOD_INSTRUCTIONS, "instructions changed")
    text = (paths(sh, "clean-agent")[0] / "README.md").read_text(encoding="utf-8")
    need(f"```\n{GOOD_INSTRUCTIONS}\n```" in text, "the page does not hold the instructions in a fence")
    need(rec["starters_kept"] == 3 and rec["starters_in_source"] == 3, "starter counts are wrong")
    need(rec["instruction_chars"] == len(GOOD_INSTRUCTIONS), "instruction_chars is wrong")
    need(rec["sha256"] == hashlib.sha256(text.encode()).hexdigest()[:16], "sha256 is not the page's")


@case("clean-source-platform-lines-not-carried")
def _(ctx):
    # tested_on, the paste line and the deployment notes stay behind: they name the source platform.
    sh, _rec = expect_ready(ctx, "clean-agent")
    for name in ("README.md", "create-agent.json"):
        text = (paths(sh, "clean-agent")[0] / name).read_text(encoding="utf-8")
        for word in ("Copilot Chat", "Copilot Studio", "Microsoft 365", "Deployment Notes"):
            need(word not in text, f"{name} carries {word!r} from outside the three carried parts")


@case("inner-fence-stays-inside")
def _(ctx):
    # A fence shorter than the one that opened the block does not close it, and '## ' inside is text.
    sh, _rec = expect_ready(ctx, "fence-agent")
    need(instructions_of(sh, "fence-agent") == FENCE_INSTRUCTIONS,
         f"the block was cut: {instructions_of(sh, 'fence-agent')!r}")


@case("fence-longer-than-inner-run")
def _(ctx):
    # The page wraps the instructions in a fence one longer than the longest backtick run inside.
    sh, _rec = expect_ready(ctx, "fence-agent")
    text = (paths(sh, "fence-agent")[0] / "README.md").read_text(encoding="utf-8")
    need(f"\n`````\n{FENCE_INSTRUCTIONS}\n`````\n" in text,
         "the instructions (longest run inside: 4) are not inside a fence of exactly 5 backticks")


@case("pipe-escaped-in-table")
def _(ctx):
    # A pipe in a front matter value is escaped in the page's table, and kept as written elsewhere.
    sh, _rec = expect_ready(ctx, "pipe-agent")
    text = (paths(sh, "pipe-agent")[0] / "README.md").read_text(encoding="utf-8")
    need("| Who it is for | Ops \\| Finance leads |" in text, "the pipe in audience is not escaped in the table")


# ---------------------------------------------------------------- cases: blockers

def dash_case(cp, place):
    @case(f"dash-{cp}-{place}")
    def _(ctx):
        slug = f"dash-{cp}-{place}"
        if cp not in REWRITTEN:
            # One Unicode dash in one carried place blocks the agent.
            expect_blocked(ctx, slug, DASH)
            return
        # An en dash or an em dash is rewritten to ASCII punctuation: the agent ships with none.
        sh, rec = expect_ready(ctx, slug)
        need(rec["dash_rewrites"] == 1, f"{slug}: dash_rewrites is {rec['dash_rewrites']}, expected 1")
        for name in ("README.md", "create-agent.json"):
            text = (paths(sh, slug)[0] / name).read_text(encoding="utf-8")
            need(chr(int(cp, 16)) not in text and f"\\u{cp.lower()}" not in text,
                 f"{slug}: {name} still holds U+{cp}")


for _cp in DASH_POINTS:
    for _place in DASH_PLACES:
        dash_case(_cp, _place)


@case("dash-entity-named")
def _(ctx):
    # A dash written as a named HTML entity is a dash on the rendered page.
    expect_blocked(ctx, "dash-entity-named", DASH)


@case("dash-entity-numeric")
def _(ctx):
    # A dash written as a numeric HTML entity is a dash on the rendered page.
    expect_blocked(ctx, "dash-entity-numeric", DASH)


@case("dash-entity-in-starter")
def _(ctx):
    # A dash written as an entity in a starter is a dash on the rendered page too.
    expect_blocked(ctx, "dash-entity-in-starter", DASH)


def dash_entity_case(name):
    @case(name)
    def _(ctx):
        # This dash, written as this entity, blocks the agent.
        expect_blocked(ctx, name, DASH)


for _cp in DASH_POINTS:
    dash_entity_case(f"dash-entity-hex-{_cp}")
for _n, _cp in DASH_ENTITY_NAMES:
    dash_entity_case(f"dash-entity-name-{_n}")
# The name and the audience are carried text too: a dash written as an entity there blocks as well.
dash_entity_case("dash-entity-in-name")
dash_entity_case("dash-entity-in-audience")


@case("dash-ascii-hyphen-does-not-block")
def _(ctx):
    # The control of the dash rule: an ASCII hyphen in every carried place is not a blocker.
    sh, _rec = expect_ready(ctx, "dash-ascii-hyphen")
    req = request(sh, "dash-ascii-hyphen")
    need(req["Name"] == "Hand-Written Helper", f"the name shipped as {req['Name']!r}")
    need("step-by-step - never" in instructions_of(sh, "dash-ascii-hyphen"), "the hyphens in the instructions did not ship")


@case("starters-too-few")
def _(ctx):
    # One starter that fits is fewer than the two the house rule asks for.
    expect_blocked(ctx, "starters-too-few", few(1, 3, [101, 101]))


@case("starter-101-does-not-fit")
def _(ctx):
    # A starter of 101 characters is not kept.
    sh, _rec = expect_blocked(ctx, "starter-101", few(1, 2, [101]))
    need(request(sh, "starter-101")["StarterPrompts"] == [GOOD_STARTERS[0].strip("`")], "the long starter shipped")


@case("starter-100-fits")
def _(ctx):
    # A starter of exactly 100 characters is kept, and two kept starters are enough.
    sh, rec = expect_ready(ctx, "starter-100")
    kept = request(sh, "starter-100")["StarterPrompts"]
    need(len(kept) == 2 and len(kept[1]) == 100, f"expected a 100 character starter to be kept: {kept}")


@case("starters-keep-first-3-that-fit")
def _(ctx):
    # At most 3 starters ship: the first three that fit, in source order, none shortened.
    sh, rec = expect_ready(ctx, "starters-five")
    need(request(sh, "starters-five")["StarterPrompts"] == ["First", "Second", "Third"],
         f"kept {request(sh, 'starters-five')['StarterPrompts']}")
    need(rec["starters_kept"] == 3 and rec["starters_in_source"] == 5, "starter counts are wrong")
    text = (paths(sh, "starters-five")[0] / "README.md").read_text(encoding="utf-8")
    need("1. `First`\n2. `Second`\n3. `Third`\n\n" in text, "the page does not list exactly the three starters")


@case("starters-empty-not-counted")
def _(ctx):
    # An empty list item and an empty code span are not starters.
    expect_blocked(ctx, "starters-empty", few(1, 1, []))


@case("starter-marks-inner")
def _(ctx):
    # A backtick inside the wrapping pair is left in, so the agent is blocked.
    expect_blocked(ctx, "marks-inner", MARKS.format(3))


@case("starter-marks-one-end")
def _(ctx):
    # A backtick at one end only is not a wrapping pair.
    expect_blocked(ctx, "marks-one-end", MARKS.format(3))


@case("starter-marks-unkept")
def _(ctx):
    # A marked starter blocks even when it is the fourth and would not ship.
    expect_blocked(ctx, "marks-unkept", MARKS.format(4))


def vendor_case(name, slug, canonical):
    @case(name)
    def _(ctx):
        # This spelling of a source platform name is found and reported under its canonical name.
        expect_blocked(ctx, slug, vendor(canonical))


for _slug, _name in VENDOR_PLAIN:
    vendor_case(f"vendor-name-{_slug}", f"vendor-name-{_slug}", _name)
vendor_case("vendor-plural", "vendor-plural", "Copilot")
vendor_case("vendor-lower-case", "vendor-lower-case", "Copilot Studio")
vendor_case("vendor-upper-case", "vendor-upper-case", "Microsoft 365")
vendor_case("vendor-nbsp", "vendor-nbsp", "Microsoft 365")
vendor_case("vendor-entity", "vendor-entity", "Microsoft 365")
for _cp in INVISIBLE_POINTS:
    vendor_case(f"vendor-invisible-{_cp}", f"vendor-invisible-{_cp}", "Copilot")
vendor_case("vendor-invisible-between-words", "vendor-invisible-between", "Microsoft 365")
vendor_case("vendor-joined", "vendor-joined", "Microsoft 365")
vendor_case("vendor-joined-studio", "vendor-joined-studio", "Copilot Studio")
vendor_case("vendor-newline", "vendor-newline", "Power Automate")
vendor_case("vendor-in-name", "vendor-in-name", "Copilot")
vendor_case("vendor-in-description", "vendor-in-description", "Power Platform")
vendor_case("vendor-in-audience", "vendor-in-audience", "Office 365")
vendor_case("vendor-in-starter", "vendor-in-starter", "Copilot")


# Each vendor name in each other place a blocker can sit. The instructions are 'vendor-name-*' above.
for _slug, _name in VENDOR_PLAIN:
    vendor_case(f"vendor-{_slug}-in-description", f"vendor-{_slug}-in-description", _name)
    vendor_case(f"vendor-{_slug}-in-starter", f"vendor-{_slug}-in-starter", _name)
# Each kind of white space between the two words of a name: more than one space, a tab, a line
# break and an indent. The reader of the page sees the name in every one of them.
for _form, _text, _name in VENDOR_GAPS:
    vendor_case(f"vendor-gap-{_form}", f"vendor-gap-{_form}", _name)
vendor_case("vendor-gap-two-spaces-in-starter", "vendor-gap-two-spaces-in-starter", "Power Platform")
# An invisible character written as an HTML entity is that character on the rendered page, so the
# name it splits is still found. One case per way of writing each character.
for _form, _entity in INVISIBLE_ENTITIES:
    vendor_case(f"vendor-entity-invisible-{_form}", f"vendor-entity-invisible-{_form}", "Copilot")
vendor_case("vendor-entity-invisible-in-description", "vendor-entity-invisible-in-description", "Microsoft 365")
vendor_case("vendor-entity-invisible-in-starter", "vendor-entity-invisible-in-starter", "Copilot")
vendor_case("vendor-entity-invisible-between-words", "vendor-entity-invisible-between", "Office 365")


def across_case(slug, spelled):
    @case(f"vendor-not-across-{slug}")
    def _(ctx):
        # Vendor names are looked for field by field: two fields that sit side by side do not
        # make a name that neither of them holds.
        _sh, rec = expect_ready(ctx, f"across-{slug}")
        need(rec["blockers"] == [], f"{spelled!r} was read across two fields: {rec['blockers']}")


for _slug, _kw, _name in ACROSS_FIELDS:
    across_case(_slug, _name)


@case("vendor-inside-one-field-still-blocks")
def _(ctx):
    # The control: the same name and nearly the same description, with the vendor name inside one field.
    expect_blocked(ctx, "inside-one-field", vendor("Power Automate"))


@case("vendor-not-inside-a-word")
def _(ctx):
    # A vendor name inside a longer word is not a vendor name.
    expect_ready(ctx, "near-vendor")


# ---------------------------------------------------------------- cases: mentions

@case("mentions-listed")
def _(ctx):
    # Teams, Outlook, SharePoint and OneDrive are listed under mentions and do not block.
    _sh, rec = expect_ready(ctx, "mentions-agent")
    need(rec["mentions"] == ["Teams", "Outlook", "SharePoint", "OneDrive"], f"mentions: {rec['mentions']}")
    _sh, clean = expect_ready(ctx, "clean-agent")
    need(clean["mentions"] == [], f"an agent that names none has mentions {clean['mentions']}")


@case("mentions-lower-case")
def _(ctx):
    # 'teams' and 'outlook' are English words; 'sharepoint' and 'onedrive' are the products in any case.
    _sh, rec = expect_ready(ctx, "mentions-lower")
    need(rec["mentions"] == ["SharePoint", "OneDrive"], f"mentions: {rec['mentions']}")


# ---------------------------------------------------------------- cases: term map

def term_case(name, slug, expected, fired):
    @case(name)
    def _(ctx):
        # The phrase is rewritten in the instructions and the rewrite is recorded for the agent.
        sh, rec = expect_ready(ctx, slug)
        need(instructions_of(sh, slug) == expected, f"instructions: {instructions_of(sh, slug)!r}")
        need(rec["terms_rewritten"] == fired, f"terms_rewritten: {rec['terms_rewritten']}")
        need(rec["instruction_chars"] == len(expected),
             f"instruction_chars is {rec['instruction_chars']}, the text that ships is {len(expected)} characters")
        text = (paths(sh, slug)[0] / "README.md").read_text(encoding="utf-8")
        need(f"```\n{expected}\n```" in text, "the page does not hold the rewritten instructions")


term_case("term-email", "term-email", "Read the email thread first.", ["M365 email"])
term_case("term-calendar", "term-calendar", "Read the calendar entry first.", ["M365 calendar"])
term_case("term-systems", "term-systems", "Never write to connected systems yourself.", ["M365 systems"])
term_case("term-data", "term-data", "Never invent connected data yourself.", ["M365 data"])
term_case("term-all-recorded", "term-all",
          "Use connected data, email, connected systems and calendar as given.",
          ["M365 calendar", "M365 systems", "M365 email", "M365 data"])
term_case("article-an-lower", "article-an-lower", "Check a connected systems list before you answer.",
          ["M365 systems"])
term_case("article-an-title", "article-an-title", "A connected systems list is given to you.", ["M365 systems"])
term_case("article-an-upper", "article-an-upper", "A connected systems LIST IS GIVEN.", ["M365 systems"])
term_case("article-a-lower", "article-a-lower", "Open an email before you answer.", ["M365 email"])
term_case("article-a-title", "article-a-title", "An email arrives with each request.", ["M365 email"])


@case("term-not-inside-word")
def _(ctx):
    # 'M365 database' is not 'M365 data': it is left alone and the vendor blocker reports it.
    sh, rec = expect_blocked(ctx, "term-inside-word", vendor("M365"))
    need(instructions_of(sh, "term-inside-word") == "Query the M365 database for the row.", "text was rewritten")
    need(rec["terms_rewritten"] == [], f"terms_rewritten: {rec['terms_rewritten']}")


@case("term-not-after-hyphen")
def _(ctx):
    # 'non-M365 data' means the opposite: it is left alone and the vendor blocker reports it.
    sh, rec = expect_blocked(ctx, "term-after-hyphen", vendor("M365"))
    need(instructions_of(sh, "term-after-hyphen") == "Leave non-M365 data alone.", "text was rewritten")
    need(rec["terms_rewritten"] == [], f"terms_rewritten: {rec['terms_rewritten']}")


@case("term-not-in-description")
def _(ctx):
    # The term map is for the instruction block only: the same phrase in a description blocks.
    sh, rec = expect_blocked(ctx, "term-in-description", vendor("M365"))
    need(request(sh, "term-in-description")["Description"] == "Works on M365 data a user pastes.",
         "the description was rewritten")
    need(rec["terms_rewritten"] == [], f"terms_rewritten: {rec['terms_rewritten']}")


@case("term-not-in-starter")
def _(ctx):
    # The term map is for the instruction block only: the same phrase in a starter blocks and ships as written.
    sh, rec = expect_blocked(ctx, "term-in-starter", vendor("M365"))
    need(request(sh, "term-in-starter")["StarterPrompts"][2] == "Sort this M365 email for me",
         f"the starter was rewritten: {request(sh, 'term-in-starter')['StarterPrompts']}")
    need(rec["terms_rewritten"] == [], f"terms_rewritten: {rec['terms_rewritten']}")


def every_occurrence(sh, slug, expected, old_phrases):
    """The instructions that ship are 'expected', and no occurrence of a phrase is left in them."""
    got = instructions_of(sh, slug)
    for old in old_phrases:
        need(got.count(old) == 0, f"{slug}: {got.count(old)} occurrences of {old!r} are left: {got!r}")
    need(got == expected, f"{slug}: instructions: {got!r}")


@case("term-twice")
def _(ctx):
    # A phrase that occurs twice in one block is rewritten both times, and is recorded once by name.
    sh, rec = expect_ready(ctx, "term-twice")
    every_occurrence(sh, "term-twice", "Read the email thread first. Reply to the email last.", ["M365 email"])
    need(rec["terms_rewritten"] == ["M365 email"], f"terms_rewritten: {rec['terms_rewritten']}")
    need(rec["instruction_chars"] == len("Read the email thread first. Reply to the email last."),
         f"instruction_chars is {rec['instruction_chars']}: it does not count both rewrites")


@case("term-three-times-with-articles")
def _(ctx):
    # Three occurrences, two of them after an article: each is rewritten and each article is chosen again.
    sh, rec = expect_ready(ctx, "term-three-articles")
    every_occurrence(sh, "term-three-articles", "Open a calendar, then a calendar copy, then the calendar itself.",
                     ["M365 calendar"])
    need(rec["terms_rewritten"] == ["M365 calendar"], f"terms_rewritten: {rec['terms_rewritten']}")


@case("term-two-terms-twice")
def _(ctx):
    # Two phrases, each twice, in turn: all four are rewritten and both phrases are recorded.
    sh, rec = expect_ready(ctx, "term-two-twice")
    every_occurrence(sh, "term-two-twice",
                     "connected data in, connected systems out, connected data again, connected systems again.",
                     ["M365 data", "M365 systems"])
    need(rec["terms_rewritten"] == ["M365 systems", "M365 data"], f"terms_rewritten: {rec['terms_rewritten']}")


@case("term-twice-and-outside-the-block")
def _(ctx):
    # The same phrase three times in the block, once in the description and once in a starter: the
    # block is rewritten three times, the other two places ship as written and block the agent.
    sh, rec = expect_blocked(ctx, "term-everywhere", vendor("M365"))
    every_occurrence(sh, "term-everywhere", "Read the email first.\nNever forward the email.\nAn email is a draft.",
                     ["M365 email"])
    req = request(sh, "term-everywhere")
    need(req["Description"] == "Sorts the M365 email a user pastes.", f"the description was rewritten: {req['Description']!r}")
    need(req["StarterPrompts"][2] == "Sort this M365 email for me", f"the starter was rewritten: {req['StarterPrompts']}")
    need(rec["terms_rewritten"] == ["M365 email"], f"terms_rewritten: {rec['terms_rewritten']}")


# ---------------------------------------------------------------- cases: runs that must stop

def stops(ctx, label, pages, needles, readme=README_DOC, fmt=FORMAT_DOC):
    """Run over a good page plus the given ones. The run must exit non-zero,
    say each needle on stderr, and write none of its output."""
    base = ctx.folder(label)
    all_pages = {"ops/good-page.md": page()}
    all_pages.update(pages)
    src, tgt = ctx.source(base, all_pages), ctx.target(base, readme, fmt)
    rc, out, err = ctx.run(tgt, src)
    need(rc != 0, f"the run did not stop (exit 0): {out.strip()[-200:]}")
    need("Traceback" not in err, f"the run crashed instead of stopping with a message: {err.strip()[-300:]}")
    for needle in needles:
        need(needle in err, f"the message does not say {needle!r}: {err.strip()[-300:]}")
    for name in ("agents", "build", "MANIFEST.json", "WORKLIST.md"):
        need(not (tgt / name).exists(), f"a stopped run wrote {name}")
    need((tgt / "README.md").read_text(encoding="utf-8") == readme, "a stopped run changed README.md")
    return err


def stop_case(name, pages, needles):
    @case(name)
    def _(ctx):
        stops(ctx, name, pages, needles)


# A fence that never closes stops the run and the message names the file.
stop_case("no-closing-fence-stops",
          {"ops/open-fence.md": page(section="```\nYou are a helper.\nNo end here.")},
          ["open-fence.md", "is never closed"])
# Two top-level fenced blocks under Instructions stop the run: which one is meant is a guess.
stop_case("two-blocks-stop",
          {"ops/two-blocks.md": page(section="```\nFirst block here.\n```\n\nAnd also:\n\n```\nSecond block.\n```")},
          ["two-blocks.md", "expected one fenced instruction block", "found 2"])
# No fence at all under Instructions stops the run.
stop_case("no-fence-stops", {"ops/no-fence.md": page(section="You are a helper, written as plain text.")},
          ["no-fence.md", "no opening fence"])
# The limits: one over each stops the run and names the file.
stop_case("name-51-stops", {"ops/long-name.md": page(name="N" * 51)},
          ["long-name.md", "name is 51 characters, the maximum is 50"])
stop_case("desc-1001-stops", {"ops/long-desc.md": page(description="d" * 1001)},
          ["long-desc.md", "description is 1001 characters, the maximum is 1000"])
stop_case("instr-4-stops", {"ops/short-instr.md": page(instructions="Help")},
          ["short-instr.md", "instructions are 4 characters", "must be 5 to 50000"])
stop_case("instr-50001-stops", {"ops/long-instr.md": page(instructions="x" * 50001)},
          ["long-instr.md", "instructions are 50001 characters", "must be 5 to 50000"])
# The limit is on the text that ships. "M365 systems" (12 characters) becomes "connected systems" (17):
# a block of 49,999 characters in the source is 50,004 after the term map and does not fit.
GROWS = "M365 systems " + "x" * 49986
assert len(GROWS) == 49999 and len(GROWS.replace("M365 systems", "connected systems")) == 50004
stop_case("instr-grows-over-limit-after-term-map-stops", {"ops/grows.md": page(instructions=GROWS)},
          ["grows.md", "instructions are 50004 characters", "must be 5 to 50000"])
# A front matter value that is not text stops the run: a number, a YAML boolean, nothing, only spaces.
stop_case("front-matter-number-stops",
          {"ops/number.md": page(front='name: 12\ndescription: "A description."\naudience: "Ops"')},
          ["number.md", "front matter 'name' must be non-empty text, found 12"])
stop_case("front-matter-bool-stops",
          {"ops/boolean.md": page(front='name: "A name"\ndescription: yes\naudience: "Ops"')},
          ["boolean.md", "front matter 'description' must be non-empty text, found True"])
stop_case("front-matter-empty-stops",
          {"ops/empty.md": page(front='name: "A name"\ndescription: "A description."\naudience:')},
          ["empty.md", "front matter 'audience' must be non-empty text, found None"])
stop_case("front-matter-blank-stops",
          {"ops/blank.md": page(front='name: "   "\ndescription: "A description."\naudience: "Ops"')},
          ["blank.md", "front matter 'name' must be non-empty text"])


@case("duplicate-file-name-stops")
def _(ctx):
    # The file name is the AgentId: the same name in two domains stops the run and names both pages.
    err = stops(ctx, "duplicate", {"finance/same-name.md": page(), "hr/same-name.md": page()},
                ["duplicate AgentId 'same-name'"])
    for rel in ("agents/finance/same-name.md", "agents/hr/same-name.md"):
        need(rel in err, f"the message does not name {rel}: {err.strip()[-300:]}")


@case("marker-missing-stops")
def _(ctx):
    # A document that lost a marker stops the run before anything is written.
    readme = README_DOC.replace("<!-- term_map_count:start -->?<!-- term_map_count:end -->", "4")
    need(readme != README_DOC, "the fixture README has no term_map_count marker to remove")
    base = ctx.folder("marker-missing")
    src, tgt = ctx.source(base, {"ops/good-page.md": page()}), ctx.target(base, readme=readme)
    rc, out, err = ctx.run(tgt, src)
    need(rc != 0 and "README.md: marker 'term_map_count' is missing" in err, f"exit {rc}: {(err or out).strip()[-300:]}")
    need(not (tgt / "agents").exists() and not (tgt / "MANIFEST.json").exists(), "the stopped run wrote output")


@case("marker-unknown-stops")
def _(ctx):
    # A marker name the generator does not fill stops the run: the number in it is under no control.
    fmt = FORMAT_DOC + "- <!-- made_up:start -->7<!-- made_up:end -->\n"
    base = ctx.folder("marker-unknown")
    src, tgt = ctx.source(base, {"ops/good-page.md": page()}), ctx.target(base, fmt=fmt)
    rc, out, err = ctx.run(tgt, src)
    need(rc != 0 and "docs/FORMAT.md: marker 'made_up' is not one the generator fills" in err,
         f"exit {rc}: {(err or out).strip()[-300:]}")
    need(not (tgt / "agents").exists() and not (tgt / "MANIFEST.json").exists(), "the stopped run wrote output")


# ---------------------------------------------------------------- cases: limits that are met

def limit_ok_case(name, slug, check):
    @case(name)
    def _(ctx):
        # A value exactly at the limit is accepted.
        sh, rec = expect_ready(ctx, slug)
        need(check(request(sh, slug)), f"{slug}: the value at the limit did not ship as written")


limit_ok_case("name-50-ok", "name-50", lambda r: r["Name"] == "N" * 50)
limit_ok_case("desc-1000-ok", "desc-1000", lambda r: r["Description"] == "d" * 1000)
limit_ok_case("instr-5-ok", "instr-5",
              lambda r: r["CustomPromptInput"]["NewPrompt"]["CustomInstructions"] == "Help.")
limit_ok_case("instr-50000-ok", "instr-50000",
              lambda r: r["CustomPromptInput"]["NewPrompt"]["CustomInstructions"] == "x" * 50000)


@case("instr-shrinks-to-limit-after-term-map-ok")
def _(ctx):
    # The other side of the same rule. "M365 email" (10 characters) becomes "email" (5): a block of
    # 50,005 characters in the source ships as exactly 50,000 and is accepted.
    src_text = "M365 email " + "x" * 49994
    shipped = "email " + "x" * 49994
    need(len(src_text) == 50005 and len(shipped) == 50000, "fixture: the block is not 50,005 then 50,000 characters")
    base = ctx.folder("instr-shrinks")
    src, tgt = ctx.source(base, {"ops/shrinks.md": page(instructions=src_text)}), ctx.target(base)
    rc, out, err = ctx.run(tgt, src)
    need(rc == 0, f"a block that ships at 50,000 characters stopped the run: {(err or out).strip()[-300:]}")
    req = json.loads((tgt / "agents" / "ops" / "shrinks" / "create-agent.json").read_text(encoding="utf-8"))
    need(req["CustomPromptInput"]["NewPrompt"]["CustomInstructions"] == shipped, "the block did not ship rewritten")
    rec = json.loads((tgt / "MANIFEST.json").read_text(encoding="utf-8"))["agents"][0]
    need(rec["instruction_chars"] == 50000, f"instruction_chars is {rec['instruction_chars']}, the shipped text is 50000")


# ---------------------------------------------------------------- cases: --check

def tree(root):
    """Every file under root with its content hash."""
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def checked(ctx, label, change=None):
    """Copy the target of the shared run, apply one change, run --check there."""
    sh = ctx.shared()
    tgt = ctx.folder(label) / "target"
    shutil.copytree(str(sh["target"]), str(tgt))
    if change:
        change(tgt)
    before = tree(tgt)
    rc, out, err = ctx.run(tgt, sh["source"], "--check")
    need("Traceback" not in err, f"--check crashed: {err.strip()[-300:]}")
    return rc, out, tgt, before


def expect_clean(ctx, label, change=None):
    rc, out, _tgt, _before = checked(ctx, label, change)
    need(rc == 0 and out.strip() == "CHECK: clean", f"expected 'CHECK: clean' and exit 0, got exit {rc}: {out.strip()}")


def expect_drift(ctx, label, change, named):
    rc, out, _tgt, _before = checked(ctx, label, change)
    need(rc == 1 and out.startswith("CHECK: DRIFT"), f"expected 'CHECK: DRIFT' and exit 1, got exit {rc}: {out.strip()}")
    need("(1 differ: " + named + ")" in out, f"expected the one drifted item to be {named!r}: {out.strip()}")


def edit(rel, old, new):
    def change(tgt):
        text = (tgt / rel).read_text(encoding="utf-8")
        need(old in text, f"fixture: {rel} does not hold {old!r}, so the case would change nothing")
        (tgt / rel).write_text(text.replace(old, new, 1), encoding="utf-8")
    return change


CLEAN_PAGE = "agents/ops/clean-agent/README.md"


@case("check-clean")
def _(ctx):
    # Straight after a run, nothing has drifted.
    expect_clean(ctx, "check-clean")


@case("check-clean-without-build")
def _(ctx):
    # build/ is not tracked: a clone without it is still clean.
    def change(tgt):
        need((tgt / "build" / "agents-draft").is_dir(), "fixture: the run wrote no build/agents-draft/ to delete")
        shutil.rmtree(str(tgt / "build"))
    expect_clean(ctx, "check-no-build", change)


@case("check-drift-page-edited")
def _(ctx):
    # A page under agents/ edited by hand is drift.
    expect_drift(ctx, "check-page-edited", edit(CLEAN_PAGE, "Plain Helper", "Edited Helper"), CLEAN_PAGE)


@case("check-drift-page-deleted")
def _(ctx):
    # A page under agents/ that is gone is drift.
    expect_drift(ctx, "check-page-deleted", lambda tgt: (tgt / CLEAN_PAGE).unlink(), CLEAN_PAGE)


@case("check-drift-page-added")
def _(ctx):
    # A file under agents/ that the generator would not write is drift.
    def change(tgt):
        (tgt / "agents" / "ops" / "by-hand").mkdir()
        (tgt / "agents" / "ops" / "by-hand" / "README.md").write_text("# By hand\n", encoding="utf-8")
    expect_drift(ctx, "check-page-added", change, "agents/ops/by-hand/README.md")


@case("check-drift-manifest")
def _(ctx):
    # MANIFEST.json edited by hand is drift.
    expect_drift(ctx, "check-manifest", edit("MANIFEST.json", '"slug": "clean-agent"', '"slug": "clean-agent2"'),
                 "MANIFEST.json")


@case("check-drift-worklist")
def _(ctx):
    # WORKLIST.md edited by hand is drift.
    expect_drift(ctx, "check-worklist", edit("WORKLIST.md", "# Worklist", "# Work list"), "WORKLIST.md")


@case("check-drift-readme-marker")
def _(ctx):
    # A number between markers in README.md changed by hand is drift.
    expect_drift(ctx, "check-readme", edit("README.md", "<!-- term_map_count:start -->4<",
                                           "<!-- term_map_count:start -->9<"), "README.md")


@case("check-drift-format-marker")
def _(ctx):
    # A number between markers in docs/FORMAT.md changed by hand is drift.
    expect_drift(ctx, "check-format", edit("docs/FORMAT.md", "<!-- name_max:start -->50<",
                                           "<!-- name_max:start -->60<"), "docs/FORMAT.md")


@case("check-marker-missing")
def _(ctx):
    # A marker removed from a document is drift: the number it held is no longer checked.
    expect_drift(ctx, "check-marker-missing",
                 edit("README.md", "<!-- term_map_count:start -->4<!-- term_map_count:end -->", "4"),
                 "README.md: marker 'term_map_count' is missing")


@case("check-ignores-unmarked-text")
def _(ctx):
    # Only the marked parts of a document belong to the generator: other text may change.
    expect_clean(ctx, "check-unmarked", edit("README.md", "This line is outside every marker.",
                                             "A person rewrote this line."))


@case("check-writes-nothing")
def _(ctx):
    # --check reports drift and leaves every file as it found it.
    rc, out, tgt, before = checked(ctx, "check-writes-nothing", edit(CLEAN_PAGE, "Plain Helper", "Edited Helper"))
    need(rc == 1, f"fixture: expected drift, got exit {rc}: {out.strip()}")
    need(tree(tgt) == before, "--check changed, added or removed a file")


# ---------------------------------------------------------------- cases: second runs
# Every case above generates once into an empty target. These run the generator, change the source,
# and run it again into the same target: what the first run wrote and the second no longer wants
# must be gone.

STAYS = page()
MOVES = page(name="Moving Helper")
MOVES_BLOCKED = page(name="Moving Helper", description=f"Turns notes {chr(0x2015)} into actions.")
BOTH_FILES = ("README.md", "create-agent.json")


def first_run(ctx, label, pages):
    """A fresh source and target, and one run that must succeed. Return (source, target)."""
    base = ctx.folder(label)
    src, tgt = ctx.source(base, pages), ctx.target(base)
    rc, out, err = ctx.run(tgt, src)
    need(rc == 0, f"fixture: the first run stopped: {(err or out).strip()[-300:]}")
    return src, tgt


def new_source(ctx, src, pages):
    """Replace every page of the source with these."""
    shutil.rmtree(str(src / "agents"))
    ctx.source(src.parent, pages)


def second_run(ctx, src, tgt, *args):
    rc, out, err = ctx.run(tgt, src, *args)
    need("Traceback" not in err, f"the second run crashed: {err.strip()[-300:]}")
    return rc, out, err


def holds(tgt, top, rel, why):
    """Both files of an agent are in this folder (top is 'agents' or 'build/agents-draft')."""
    for name in BOTH_FILES:
        need((tgt / top / rel / name).is_file(), f"{why}: {top}/{rel}/{name} is not there")


def gone(tgt, top, rel, why):
    """Neither file of an agent is left in this folder, and the folder itself is gone."""
    for name in BOTH_FILES:
        need(not (tgt / top / rel / name).exists(), f"{why}: {top}/{rel}/{name} is still there")
    need(not (tgt / top / rel).exists(), f"{why}: the empty folder {top}/{rel} is still there")


def records_of(tgt):
    return {r["slug"]: r for r in json.loads((tgt / "MANIFEST.json").read_text(encoding="utf-8"))["agents"]}


@case("rerun-ready-then-blocked-leaves-agents")
def _(ctx):
    # A page that was ready on the first run and is blocked on the second leaves agents/ and is in
    # the drafts, the manifest and the worklist say so, and the page that did not change is untouched.
    src, tgt = first_run(ctx, "rerun-ready-blocked", {"ops/stays.md": STAYS, "ops/moves.md": MOVES})
    holds(tgt, "agents", "ops/moves", "fixture: after the first run")
    need(not (tgt / "build").exists(), "fixture: the first run wrote a draft")
    kept = tree(tgt / "agents" / "ops" / "stays")
    new_source(ctx, src, {"ops/stays.md": STAYS, "ops/moves.md": MOVES_BLOCKED})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    gone(tgt, "agents", "ops/moves", "a page that is blocked now")
    holds(tgt, "build/agents-draft", "ops/moves", "a page that is blocked now")
    need(tree(tgt / "agents") == {f"ops/stays/{n}": h for n, h in kept.items()},
         f"agents/ does not hold exactly the one ready agent, unchanged: {sorted(tree(tgt / 'agents'))}")
    recs = records_of(tgt)
    need(recs["moves"]["blockers"] == [DASH] and recs["stays"]["blockers"] == [],
         f"MANIFEST.json was not brought up to date: {recs['moves']['blockers']}, {recs['stays']['blockers']}")
    worklist = (tgt / "WORKLIST.md").read_text(encoding="utf-8")
    need(f"| `moves` | ops | {DASH} |" in worklist and "2 agents in the source. 1 ready, 1 blocked." in worklist,
         "WORKLIST.md was not brought up to date")
    need("2 agents in the source. 1 ready, 1 blocked." in (tgt / "README.md").read_text(encoding="utf-8"),
         "the README status was not brought up to date")


@case("rerun-blocked-then-ready-leaves-drafts")
def _(ctx):
    # The other way round: a page that was blocked and is ready now leaves the drafts and is under agents/.
    src, tgt = first_run(ctx, "rerun-blocked-ready", {"ops/stays.md": STAYS, "ops/moves.md": MOVES_BLOCKED})
    holds(tgt, "build/agents-draft", "ops/moves", "fixture: after the first run")
    new_source(ctx, src, {"ops/stays.md": STAYS, "ops/moves.md": MOVES})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    gone(tgt, "build/agents-draft", "ops/moves", "a page that is ready now")
    holds(tgt, "agents", "ops/moves", "a page that is ready now")
    need(tree(tgt / "build") == {}, f"build/ still holds files: {sorted(tree(tgt / 'build'))}")
    need(records_of(tgt)["moves"]["blockers"] == [], "MANIFEST.json still lists the blocker")
    need("| `moves` |" not in (tgt / "WORKLIST.md").read_text(encoding="utf-8"), "WORKLIST.md still lists the agent")


@case("rerun-removed-ready-page-leaves-agents")
def _(ctx):
    # A ready page that is removed from the source leaves agents/ and the manifest.
    src, tgt = first_run(ctx, "rerun-removed-ready", {"ops/stays.md": STAYS, "ops/moves.md": MOVES})
    holds(tgt, "agents", "ops/moves", "fixture: after the first run")
    new_source(ctx, src, {"ops/stays.md": STAYS})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    gone(tgt, "agents", "ops/moves", "a page removed from the source")
    holds(tgt, "agents", "ops/stays", "the page that is still in the source")
    need(sorted(records_of(tgt)) == ["stays"], f"MANIFEST.json still holds {sorted(records_of(tgt))}")


@case("rerun-removed-blocked-page-leaves-drafts")
def _(ctx):
    # A blocked page that is removed from the source leaves build/agents-draft/, the manifest and the worklist.
    src, tgt = first_run(ctx, "rerun-removed-blocked", {"ops/stays.md": STAYS, "ops/moves.md": MOVES_BLOCKED})
    holds(tgt, "build/agents-draft", "ops/moves", "fixture: after the first run")
    new_source(ctx, src, {"ops/stays.md": STAYS})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    gone(tgt, "build/agents-draft", "ops/moves", "a blocked page removed from the source")
    need(tree(tgt / "build") == {}, f"build/ still holds files: {sorted(tree(tgt / 'build'))}")
    need(sorted(records_of(tgt)) == ["stays"], f"MANIFEST.json still holds {sorted(records_of(tgt))}")
    need("| `moves` |" not in (tgt / "WORKLIST.md").read_text(encoding="utf-8"), "WORKLIST.md still lists the agent")


@case("rerun-moved-domain-leaves-old-folder")
def _(ctx):
    # A page moved to another domain is written under the new one and leaves the old one, folder and all.
    src, tgt = first_run(ctx, "rerun-moved-domain", {"ops/stays.md": STAYS, "hr/moves.md": MOVES})
    holds(tgt, "agents", "hr/moves", "fixture: after the first run")
    new_source(ctx, src, {"ops/stays.md": STAYS, "finance/moves.md": MOVES})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    gone(tgt, "agents", "hr/moves", "a page moved to another domain")
    need(not (tgt / "agents" / "hr").exists(), "the domain folder agents/hr holds nothing and is still there")
    holds(tgt, "agents", "finance/moves", "a page moved to another domain")
    need(records_of(tgt)["moves"]["domain"] == "finance", "MANIFEST.json still gives the old domain")


@case("rerun-changed-page-is-rewritten")
def _(ctx):
    # A ready page whose source changed and is still ready is written again with the new text.
    src, tgt = first_run(ctx, "rerun-changed", {"ops/stays.md": STAYS, "ops/moves.md": MOVES})
    new_source(ctx, src, {"ops/stays.md": STAYS, "ops/moves.md": page(name="Moving Helper", description="A new description.")})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    req = json.loads((tgt / "agents" / "ops" / "moves" / "create-agent.json").read_text(encoding="utf-8"))
    need(req["Description"] == "A new description.", f"create-agent.json still says {req['Description']!r}")
    text = (tgt / "agents" / "ops" / "moves" / "README.md").read_text(encoding="utf-8")
    need("A new description." in text and "Turns pasted notes" not in text, "the page still holds the old description")
    need(records_of(tgt)["moves"]["sha256"] == hashlib.sha256(text.encode()).hexdigest()[:16],
         "MANIFEST.json does not hold the hash of the page as it is now")


@case("rerun-every-page-blocked-empties-agents")
def _(ctx):
    # When the last ready page becomes blocked, no file is left under agents/.
    src, tgt = first_run(ctx, "rerun-all-blocked", {"ops/moves.md": MOVES})
    holds(tgt, "agents", "ops/moves", "fixture: after the first run")
    new_source(ctx, src, {"ops/moves.md": MOVES_BLOCKED})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    need(not (tgt / "agents").exists() or tree(tgt / "agents") == {},
         f"agents/ still holds {sorted(tree(tgt / 'agents'))}")
    holds(tgt, "build/agents-draft", "ops/moves", "a page that is blocked now")
    need("1 agents in the source. 0 ready, 1 blocked." in (tgt / "WORKLIST.md").read_text(encoding="utf-8"),
         "WORKLIST.md was not brought up to date")


@case("rerun-then-check-clean")
def _(ctx):
    # After a second run that blocked one page and dropped another, --check finds nothing to change.
    src, tgt = first_run(ctx, "rerun-check-clean", {"ops/stays.md": STAYS, "ops/moves.md": MOVES, "hr/leaves.md": MOVES})
    new_source(ctx, src, {"ops/stays.md": STAYS, "ops/moves.md": MOVES_BLOCKED})
    rc, out, err = second_run(ctx, src, tgt)
    need(rc == 0, f"the second run stopped: {(err or out).strip()[-300:]}")
    rc, out, err = second_run(ctx, src, tgt, "--check")
    need(rc == 0 and out.strip() == "CHECK: clean",
         f"--check straight after the second run: exit {rc}: {out.strip()}")


def stale_drift(ctx, label, second_pages, stale):
    """Run, change the source, run --check only. The pages the first run left under agents/ that
    the source no longer gives are named as drift, and --check removes nothing."""
    src, tgt = first_run(ctx, label, {"ops/stays.md": STAYS, "ops/moves.md": MOVES})
    new_source(ctx, src, second_pages)
    before = tree(tgt)
    rc, out, err = second_run(ctx, src, tgt, "--check")
    need(rc == 1 and out.startswith("CHECK: DRIFT"), f"expected 'CHECK: DRIFT' and exit 1, got exit {rc}: {out.strip()}")
    for rel in stale:
        need(rel in out, f"the stale file {rel} is not named as drift: {out.strip()}")
    need(tree(tgt) == before, "--check changed, added or removed a file")
    return out


@case("check-drift-stale-page-now-blocked")
def _(ctx):
    # A page under agents/ whose source is blocked now is drift: both of its files are named.
    out = stale_drift(ctx, "check-stale-blocked", {"ops/stays.md": STAYS, "ops/moves.md": MOVES_BLOCKED},
                      [f"agents/ops/moves/{n}" for n in BOTH_FILES])
    need("(5 differ: MANIFEST.json, README.md, WORKLIST.md, agents/ops/moves/README.md, "
         "agents/ops/moves/create-agent.json)" in out, f"expected exactly five drifted items: {out.strip()}")


@case("check-drift-stale-page-removed-from-source")
def _(ctx):
    # A page under agents/ whose source page is gone is drift: both of its files are named.
    out = stale_drift(ctx, "check-stale-removed", {"ops/stays.md": STAYS},
                      [f"agents/ops/moves/{n}" for n in BOTH_FILES])
    # WORKLIST.md is drift too: its count sentence goes from 2 agents to 1.
    need("(5 differ: MANIFEST.json, README.md, WORKLIST.md, agents/ops/moves/README.md, "
         "agents/ops/moves/create-agent.json)" in out, f"expected exactly five drifted items: {out.strip()}")


# ---------------------------------------------------------------- cases: the numbers agree

MARKER = re.compile(r"<!-- ([a-z0-9_]+):start -->(.*?)<!-- \1:end -->", re.S)
KINDS = ("dash", "starters", "starter-marks", "vendor")


def marked(sh, rel):
    """name -> the one text between that marker pair. Two pairs of one name must agree."""
    found = {}
    for m in MARKER.finditer((sh["target"] / rel).read_text(encoding="utf-8")):
        found.setdefault(m.group(1), set()).add(m.group(2))
    for name, values in found.items():
        need(len(values) == 1, f"{rel}: marker {name!r} holds different texts: {sorted(values)}")
    return {name: values.pop() for name, values in found.items()}


def fixture_counts():
    """What the fixture pages were written to produce, counted here and not by the generator."""
    blocked = [a for a in FIXTURE.values() if a["kinds"]]
    return len(FIXTURE), len(blocked), {k: sum(1 for a in blocked if k in a["kinds"]) for k in KINDS}


@case("numbers-manifest-matches-fixture")
def _(ctx):
    # MANIFEST.json counts what the fixture was written to produce, and so do the two folders.
    sh = ctx.shared()
    total, blocked, kinds = fixture_counts()
    m = sh["manifest"]
    need((m["agent_count"], m["ready"], m["blocked"]) == (total, total - blocked, blocked),
         f"manifest says {m['agent_count']} agents, {m['ready']} ready, {m['blocked']} blocked; "
         f"the fixture holds {total}, {total - blocked}, {blocked}")
    need(m["blocked_by_kind"] == kinds, f"blocked_by_kind {m['blocked_by_kind']}, the fixture holds {kinds}")
    need(len(m["agents"]) == total, "the manifest does not hold one record per page")
    need(len(tree(sh["target"] / "agents")) == 2 * (total - blocked), "agents/ does not hold two files per ready agent")
    need(len(tree(sh["target"] / "build" / "agents-draft")) == 2 * blocked,
         "build/agents-draft/ does not hold two files per blocked agent")
    need(f"{total} agents read from" in sh["stdout"] and f"ready           {total - blocked} " in sh["stdout"],
         "the printed summary does not give the same counts")


@case("numbers-readme-status")
def _(ctx):
    # The README status line gives the manifest's counts.
    sh = ctx.shared()
    m, status = sh["manifest"], marked(sh, "README.md")["status"]
    need(f"{m['agent_count']} agents in the source. {m['ready']} ready, {m['blocked']} blocked." in status,
         f"README status disagrees with MANIFEST.json: {status.strip()[:160]}")
    by_kind = ", ".join(f"{k} {m['blocked_by_kind'][k]}" for k in KINDS)
    need(f"Blockers by kind: {by_kind}." in status, f"README status does not say 'Blockers by kind: {by_kind}.'")


@case("numbers-readme-catalogue")
def _(ctx):
    # The README lists every ready agent once, linked to its folder, and no blocked one.
    sh = ctx.shared()
    text = marked(sh, "README.md")["catalogue"]
    for r in sh["manifest"]["agents"]:
        link = f"](agents/{r['domain']}/{r['slug']}/)"
        want = 0 if r["blockers"] else 1
        need(text.count(link) == want, f"README lists {r['slug']} {text.count(link)} times, expected {want}")
    need("- **Finance (1):** [Plain Helper](agents/finance/pipe-agent/)" in text,
         f"the finance line is not as expected: {text[:200]!r}")


@case("numbers-readme-blockers-table")
def _(ctx):
    # The README blockers table gives the manifest's count for each kind.
    sh = ctx.shared()
    table = marked(sh, "README.md")["blockers"]
    for k in KINDS:
        rows = [r.split("|") for r in table.split("\n") if r.startswith(f"| {k} |")]
        need(len(rows) == 1, f"README blockers table has {len(rows)} rows for {k}")
        need(rows[0][3].strip() == str(sh["manifest"]["blocked_by_kind"][k]),
             f"README blockers table says {rows[0][3].strip()} for {k}, MANIFEST.json says "
             f"{sh['manifest']['blocked_by_kind'][k]}")


@case("numbers-worklist")
def _(ctx):
    # WORKLIST.md gives the manifest's counts and one row per blocked agent.
    sh = ctx.shared()
    m, text = sh["manifest"], (sh["target"] / "WORKLIST.md").read_text(encoding="utf-8")
    need(f"{m['agent_count']} agents in the source. {m['ready']} ready, {m['blocked']} blocked." in text,
         "WORKLIST.md count sentence disagrees with MANIFEST.json")
    for k in KINDS:
        need(f"| {k} | {m['blocked_by_kind'][k]} |" in text, f"WORKLIST.md count for {k} disagrees with MANIFEST.json")
    rows = [l for l in text.split("\n") if l.startswith("| `")]
    need(len(rows) == m["blocked"], f"WORKLIST.md lists {len(rows)} agents, MANIFEST.json says {m['blocked']} blocked")


@case("numbers-readme-facts")
def _(ctx):
    # The other README numbers are the manifest's limits, term map size and source starter range.
    sh = ctx.shared()
    m, got = sh["manifest"], marked(sh, "README.md")
    in_source = sorted({r["starters_in_source"] for r in m["agents"]})
    want = {"starters_max": str(m["limits"]["starter_prompts"]), "starter_len": str(m["limits"]["starter_prompt_chars"]),
            "term_map_count": str(len(m["term_map"])), "source_starters": f"{in_source[0]} to {in_source[-1]}"}
    for name, value in want.items():
        need(got.get(name) == value, f"README.md {name} is {got.get(name)!r}, MANIFEST.json gives {value!r}")


@case("numbers-format-limits")
def _(ctx):
    # Every number in docs/FORMAT.md is filled, and the ones the manifest holds are the same.
    sh = ctx.shared()
    m, got = sh["manifest"], marked(sh, "docs/FORMAT.md")
    lim = m["limits"]
    want = {"agent_id_max": lim["agent_id"], "name_max": lim["name"], "desc_max": lim["description"],
            "starters_max": lim["starter_prompts"], "starter_len": lim["starter_prompt_chars"],
            "min_starters": lim["min_starter_prompts"], "instructions_min": lim["instructions_min"],
            "instructions_max": lim["instructions"], "prompt_field_min": lim["instructions_min"],
            "longest_instructions": max(r["instruction_chars"] for r in m["agents"])}
    for name, value in want.items():
        need(got.get(name) == f"{value:,}", f"docs/FORMAT.md {name} is {got.get(name)!r}, MANIFEST.json gives {value:,}")
    for name in FORMAT_NAMES:
        need(re.match(r"^[0-9][0-9,]*$", got.get(name, "")), f"docs/FORMAT.md {name} was not filled: {got.get(name)!r}")
    need(got["longest_instructions"] == "50,000", "the longest fixture instructions are 50,000 characters")


# ---------------------------------------------------------------- cases: more than one blocker

def both_expected(kinds):
    """The blocker texts of a 'both-*' fixture page, in the order the generator reports them."""
    two = "starters" in kinds and "starter-marks" in kinds
    text = dict(BOTH_TEXT, **{"starters": few(1, 2, [101]), "starter-marks": MARKS.format(2 if two else 3)})
    return [text[k] for k in KINDS if k in kinds]


def both_case(slug, kinds):
    @case(f"both-{slug}")
    def _(ctx):
        # Each blocker is reported on its own: the record and the worklist row list every one of them.
        sh = ctx.shared()
        name, want = f"both-{slug}", both_expected(kinds)
        rec = sh["records"][name]
        need(rec["blockers"] == want, f"{name}: expected {want}, found {rec['blockers']}")
        row = f"| `{name}` | ops | {'; '.join(want)} |"
        need(row in (sh["target"] / "WORKLIST.md").read_text(encoding="utf-8"), f"{name}: WORKLIST.md has no row {row!r}")
        out, draft = paths(sh, name)
        need(not out.exists() and (draft / "README.md").is_file(), f"{name}: not in build/agents-draft/ only")


@case("both-counted-under-each-kind")
def _(ctx):
    # An agent with two blockers is one blocked agent and is counted under each of its kinds.
    sh = ctx.shared()
    total, blocked, kinds = fixture_counts()
    need(sum(kinds.values()) > blocked, "fixture: no page has more than one blocker")
    m = sh["manifest"]
    need(m["blocked"] == blocked, f"manifest says {m['blocked']} blocked, the fixture holds {blocked}")
    need(m["blocked_by_kind"] == kinds, f"blocked_by_kind {m['blocked_by_kind']}, the fixture holds {kinds}")
    by_slug = {slug: sorted(b.split(":")[0] for b in r["blockers"]) for slug, r in sh["records"].items()}
    for slug, a in FIXTURE.items():
        need(by_slug[slug] == sorted(a["kinds"]), f"{slug}: blocker kinds {by_slug[slug]}, the page was written for {sorted(a['kinds'])}")


for _slug, _kinds in BOTH:
    both_case(_slug, _kinds)


# ---------------------------------------------------------------- cases: fields with white space

def one_line_case(name, slug, field, want):
    @case(name)
    def _(ctx):
        # A value YAML hands over with line breaks or runs of spaces ships as one line, single spaces.
        sh, rec = expect_ready(ctx, slug)
        got = request(sh, slug)[field]
        need(got == want, f"{slug}: {field} shipped as {got!r}, expected {want!r}")
        text = (paths(sh, slug)[0] / "README.md").read_text(encoding="utf-8")
        need(f"**{field}**\n\n```\n{want}\n```\n" in text, f"{slug}: the page does not hold {field} as {want!r} in its fence")
        if field == "Name":
            need(text.startswith(f"# {want}\n\n"), f"{slug}: the page heading is not '# {want}': {text[:60]!r}")
            need(rec["name"] == want, f"{slug}: MANIFEST.json name is {rec['name']!r}")
        else:
            need(f"\n\n{want}\n\n| | |\n" in text, f"{slug}: the page does not open with the description on one line")


one_line_case("name-folded-is-one-line", "name-folded", "Name", "Folded Name Helper")
one_line_case("name-two-lines-is-one-line", "name-two-lines", "Name", "Line One Line Two")
one_line_case("name-spaces-collapsed", "name-spaces", "Name", "Two Spaces Helper")
one_line_case("desc-two-lines-is-one-line", "desc-two-lines", "Description", "First line. Second line.")


# ---------------------------------------------------------------- cases: pages read alone

def ships(ctx, label, pages, slug="lone-page", domain="ops"):
    """Run over the given source files alone. The run must end well and write the agent slug under
    agents/. Return (target, its create-agent.json, MANIFEST.json)."""
    base = ctx.folder(label)
    src, tgt = ctx.source(base, pages), ctx.target(base)
    rc, out, err = ctx.run(tgt, src)
    need(rc == 0, f"a valid source stopped the run: {(err or out).strip()[-300:]}")
    f = tgt / "agents" / domain / slug / "create-agent.json"
    need(f.is_file(), f"the run wrote no agents/{domain}/{slug}/create-agent.json")
    return tgt, json.loads(f.read_text(encoding="utf-8")), json.loads((tgt / "MANIFEST.json").read_text(encoding="utf-8"))


def block_case(name, want, **kw):
    @case(name)
    def _(ctx):
        # This page holds one instruction block, and it ships whole and uncut.
        _tgt, req, _m = ships(ctx, name, {"ops/lone-page.md": page(**kw)})
        got = req["CustomPromptInput"]["NewPrompt"]["CustomInstructions"]
        need(got == want, f"the instructions shipped as {got!r}, expected {want!r}")


# The Instructions section ends at the next '## ' heading. A fence in a later section is not a
# second instruction block: closed, with an info string, or never closed.
block_case("later-section-fence-not-read", GOOD_INSTRUCTIONS,
           notes="Publish it.\n\n```\nA sample in the notes.\n```")
block_case("later-section-fence-with-info-not-read", GOOD_INSTRUCTIONS,
           notes="Publish it.\n\n```json\n{\"a\": 1}\n```\n\nThen test it.")
block_case("later-section-open-fence-not-read", GOOD_INSTRUCTIONS,
           notes="Publish it.\n\n```\nA sample in the notes that nobody closed.")
# Only a '## ' heading ends the section: the block may sit under a '### ' heading.
block_case("subheading-does-not-end-section", GOOD_INSTRUCTIONS,
           section=f"### The block\n\n# A note with one hash\n\n```\n{GOOD_INSTRUCTIONS}\n```")
# A '## ' line inside the block is text of the block, not the end of the section.
HEADING_INSIDE = "Use this layout:\n## Summary\nThen the detail."
block_case("heading-line-inside-block-stays-text", HEADING_INSIDE, instructions=HEADING_INSIDE)
# A closing fence carries nothing but backticks: a fence line with an info string inside the block
# is text, of the same length or longer.
INFO_INSIDE = "Start the reply with this line:\n```json\nThen give the data."
block_case("fence-info-line-inside-stays-text", INFO_INSIDE, instructions=INFO_INSIDE)
LONGER_INFO_INSIDE = "Start the reply with this line:\n````text\nThen give the data."
block_case("fence-longer-info-line-inside-stays-text", LONGER_INFO_INSIDE, instructions=LONGER_INFO_INSIDE)
# Spaces and tabs after the closing backticks do not stop it from closing, nor do up to three spaces before.
block_case("closing-fence-trailing-space-closes", GOOD_INSTRUCTIONS, section=f"```\n{GOOD_INSTRUCTIONS}\n``` \t")
block_case("closing-fence-indented-3-closes", GOOD_INSTRUCTIONS, section=f"```\n{GOOD_INSTRUCTIONS}\n   ```")
# Four spaces before the backticks make an indented line, not a fence: inside the block and before it.
INDENTED_INSIDE = "Show code like this:\n    ```\nand go on."
block_case("fence-line-indented-4-inside-stays-text", INDENTED_INSIDE, instructions=INDENTED_INSIDE)
block_case("indented-4-line-before-block-is-not-a-fence", GOOD_INSTRUCTIONS,
           section=f"An indented sample, not the block:\n\n    ```\n\n```\n{GOOD_INSTRUCTIONS}\n```")
# An opening fence may carry an info string.
block_case("opening-fence-info-string-ok", GOOD_INSTRUCTIONS, section=f"```text\n{GOOD_INSTRUCTIONS}\n```")


@case("name-50-after-collapse-ok")
def _(ctx):
    # The 50 character limit is measured on the name that ships: 53 characters as written, 50 once
    # the runs of spaces are collapsed.
    written = " " + "N" * 24 + "  " + "N" * 25 + " "
    want = "N" * 24 + " " + "N" * 25
    need(len(written) == 53 and len(want) == 50, "fixture: the name is not 53 then 50 characters")
    _tgt, req, _m = ships(ctx, "name-50-collapse", {"ops/lone-page.md": page(name=written)})
    need(req["Name"] == want, f"the name shipped as {req['Name']!r}")


@case("desc-1000-after-collapse-ok")
def _(ctx):
    # The 1,000 character limit is measured on the description that ships.
    written = "d" * 500 + "   " + "d" * 499 + "  "
    want = "d" * 500 + " " + "d" * 499
    need(len(written) == 1004 and len(want) == 1000, "fixture: the description is not 1,004 then 1,000 characters")
    _tgt, req, _m = ships(ctx, "desc-1000-collapse", {"ops/lone-page.md": page(description=written)})
    need(req["Description"] == want, f"the description shipped as {len(req['Description'])} characters")


# ---------------------------------------------------------------- cases: the file name is the AgentId

E_ACUTE = chr(0xE9)
# A file name outside the product pattern stops the run and is named: a space, a letter outside
# ASCII, another punctuation mark.
stop_case("agent-id-space-stops", {"ops/my agent.md": page()},
          ["my agent.md", "the file name 'my agent' is not a valid AgentId"])
stop_case("agent-id-non-ascii-stops", {f"ops/caf{E_ACUTE}.md": page()},
          [f"the file name 'caf{E_ACUTE}' is not a valid AgentId"])
stop_case("agent-id-other-mark-stops", {"ops/a,b@c.md": page()},
          ["a,b@c.md", "the file name 'a,b@c' is not a valid AgentId"])


@case("agent-id-final-line-break-stops")
def _(ctx):
    # A file stem that ends in a line break is not an AgentId. "$" alone also matches just before a
    # final line break, so the generator must match the whole stem. This file system (APFS, and
    # the Linux ones) lets a file name hold a line break, so the case is a real file and a real
    # run. On a file system that refuses the name the case fails: it has proved nothing there.
    try:
        err = stops(ctx, "agent-id-line-break", {"ops/line-break\n.md": page()}, ["is not a valid AgentId"])
    except OSError as e:
        raise Fail(f"this file system does not take a line break in a file name, the rule is not tested: {e}")
    need("the file name 'line-break\n'" in err, f"the message does not name the stem with its line break: {err.strip()[-300:]}")


@case("agent-id-all-allowed-characters-ok")
def _(ctx):
    # Every kind of character the pattern allows is accepted: capitals, digits, - _ . and +.
    slug = "Aa0-b_c.d+e"
    _tgt, req, m = ships(ctx, "agent-id-allowed", {f"ops/{slug}.md": page()}, slug=slug)
    need(req["AgentId"] == slug, f"AgentId shipped as {req['AgentId']!r}")
    need(m["agents"][0]["slug"] == slug, f"MANIFEST.json slug is {m['agents'][0]['slug']!r}")


# ---------------------------------------------------------------- cases: which source files are pages

def only_lone_page(ctx, label, extra):
    """A source with one real page and the given other files ships that one agent and nothing else."""
    pages = {"ops/lone-page.md": page()}
    pages.update(extra)
    tgt, _req, m = ships(ctx, label, pages)
    slugs = [r["slug"] for r in m["agents"]]
    need(slugs == ["lone-page"], f"the run read {slugs} as agents, the source holds one page: lone-page")
    files = sorted(tree(tgt / "agents"))
    need(files == ["ops/lone-page/README.md", "ops/lone-page/create-agent.json"], f"the run wrote {files} under agents/")
    need(not (tgt / "build").exists(), "the run wrote a draft, and the one page has no blocker")


@case("source-readme-without-front-matter-skipped")
def _(ctx):
    # A README.md in a domain folder is a note about the folder, not an agent page.
    only_lone_page(ctx, "source-readme-plain", {"ops/README.md": "# Operations agents\n\nOne page per agent.\n"})


@case("source-readme-shaped-like-a-page-skipped")
def _(ctx):
    # Skipped by its name, not because it cannot be read: a README.md that parses is still not an agent.
    only_lone_page(ctx, "source-readme-page", {"ops/README.md": page(name="Folder Notes")})


@case("source-readme-lower-case-skipped")
def _(ctx):
    # A domain's README is skipped whatever its capital letters: readme.md, shaped like a page.
    only_lone_page(ctx, "source-readme-lower", {"ops/readme.md": page(name="Folder Notes")})


@case("source-readme-capitalised-skipped")
def _(ctx):
    # The same for Readme.md. (Its own case: a file system that ignores case holds one of the two.)
    only_lone_page(ctx, "source-readme-capitalised", {"ops/Readme.md": page(name="Folder Notes")})


@case("source-top-level-page-not-read")
def _(ctx):
    # A page sits in a domain folder. A .md file straight under agents/ is not one.
    only_lone_page(ctx, "source-top-level", {"stray-page.md": page(name="Stray Helper")})


@case("source-deeper-page-not-read")
def _(ctx):
    # A page sits in a domain folder, or in a domain folder inside a group folder
    # (agents/industry/epc-energy/). A .md file one folder below that is not a page.
    only_lone_page(ctx, "source-deeper", {"ops/archive/old/old-page.md": page(name="Old Helper")})


@case("source-grouped-domain-read")
def _(ctx):
    # A domain folder inside a group folder is read, and its domain is the path below agents/.
    _tgt, req, m = ships(ctx, "source-grouped", {"industry/epc-energy/lone-page.md": page()},
                         domain="industry/epc-energy")
    need([r["domain"] for r in m["agents"]] == ["industry/epc-energy"], f"domains: {[r['domain'] for r in m['agents']]}")


@case("source-other-file-type-not-read")
def _(ctx):
    # Only .md files are pages.
    only_lone_page(ctx, "source-other-type", {"ops/notes.txt": page(name="Text Helper")})


@case("source-with-only-a-readme-stops")
def _(ctx):
    # A source whose only .md file is a domain README has no agent page: the run says so and stops.
    base = ctx.folder("source-only-readme")
    src, tgt = ctx.source(base, {"ops/README.md": page(name="Folder Notes")}), ctx.target(base)
    rc, out, err = ctx.run(tgt, src)
    need(rc != 0 and "no agent pages under" in err and "Traceback" not in err, f"exit {rc}: {(err or out).strip()[-300:]}")
    need(not (tgt / "agents").exists() and not (tgt / "MANIFEST.json").exists(), "the stopped run wrote output")


@case("source-missing-stops")
def _(ctx):
    # A source folder that is not there is reported as such, not as a source without pages.
    base = ctx.folder("source-missing")
    tgt = ctx.target(base)
    rc, out, err = ctx.run(tgt, base / "no-such-source")
    need(rc != 0 and "cannot read" in err and "no-such-source" in err and "Traceback" not in err,
         f"exit {rc}: {(err or out).strip()[-300:]}")
    need(not (tgt / "agents").exists() and not (tgt / "MANIFEST.json").exists(), "the stopped run wrote output")


# ---------------------------------------------------------------- cases: a document that is missing

def document_missing_stop_case(name, rel):
    @case(name)
    def _(ctx):
        # A run without one of its two documents stops before it writes anything, and names the file.
        base = ctx.folder(name)
        src, tgt = ctx.source(base, {"ops/good-page.md": page()}), ctx.target(base)
        (tgt / rel).unlink()
        before = tree(tgt)
        rc, out, err = ctx.run(tgt, src)
        need(rc != 0, f"the run did not stop (exit 0) with {rel} missing: {out.strip()[-200:]}")
        need("Traceback" not in err, f"the run crashed instead of stopping with a message: {err.strip()[-300:]}")
        need(f"{rel}: file is missing" in err, f"the message does not say '{rel}: file is missing': {err.strip()[-300:]}")
        need(tree(tgt) == before, f"the stopped run changed the target: {sorted(set(tree(tgt)) ^ set(before))}")


document_missing_stop_case("document-missing-format-stops", "docs/FORMAT.md")
document_missing_stop_case("document-missing-readme-stops", "README.md")


@case("check-document-missing-format")
def _(ctx):
    # --check with docs/FORMAT.md gone is drift, and the one item named is the missing file.
    expect_drift(ctx, "check-format-missing", lambda tgt: (tgt / "docs" / "FORMAT.md").unlink(),
                 "docs/FORMAT.md: file is missing")


@case("check-document-missing-readme")
def _(ctx):
    # --check with README.md gone is drift too.
    expect_drift(ctx, "check-readme-missing", lambda tgt: (tgt / "README.md").unlink(), "README.md: file is missing")


# ---------------------------------------------------------------- cases: knowledge

@case("dash-in-knowledge")
def _(ctx):
    # The knowledge line is carried text: a dash the generator does not rewrite blocks there too.
    expect_blocked(ctx, "dash-in-knowledge", DASH)


@case("vendor-in-knowledge")
def _(ctx):
    # A source platform name in the knowledge line blocks the agent.
    expect_blocked(ctx, "vendor-in-knowledge", vendor("Microsoft 365"))


@case("knowledge-shown")
def _(ctx):
    # The page says what knowledge the agent needs, and where it goes in AWS Quick.
    sh, _rec = expect_ready(ctx, "knowledge-shown")
    text = (paths(sh, "knowledge-shown")[0] / "README.md").read_text(encoding="utf-8")
    need("| Knowledge it needs | Policy pages on the shared drive. In AWS Quick, add it to a space and "
         "attach the space to this agent. |" in text, "the knowledge row is not as the source and the rule give it")


@case("knowledge-none-required")
def _(ctx):
    # "None required" in the source means no knowledge: the page says the agent works from what it is given.
    sh, _rec = expect_ready(ctx, "knowledge-none-required")
    text = (paths(sh, "knowledge-none-required")[0] / "README.md").read_text(encoding="utf-8")
    need("| Knowledge it needs | None. It works from what the user pastes or attaches. |" in text,
         "a page whose source says 'None required' does not say it needs no knowledge")


# ---------------------------------------------------------------- cases: dash rewriting

def dash_rule_case(name, line, want, count):
    @case(f"dash-rule-{name}")
    def _(ctx):
        # One en dash or em dash pattern, rewritten to ASCII punctuation the one way the rule says.
        _tgt, req, m = ships(ctx, f"dash-rule-{name}", {"ops/lone-page.md": page(instructions=line)})
        got = req["CustomPromptInput"]["NewPrompt"]["CustomInstructions"]
        need(got == want, f"{line!r} shipped as {got!r}, expected {want!r}")
        need(m["agents"][0]["dash_rewrites"] == count and m["dash_rewrites"] == count,
             f"dash_rewrites is {m['agents'][0]['dash_rewrites']} (total {m['dash_rewrites']}), expected {count}")


for _name, _line, _want, _count in DASH_RULES:
    dash_rule_case(_name, _line, _want, _count)


@case("dash-rule-starter-and-name")
def _(ctx):
    # The rule runs on every carried field, not only the instructions.
    _tgt, req, m = ships(ctx, "dash-rule-fields", {"ops/lone-page.md": page(
        name=f"Notes {EN} Helper", starters=GOOD_STARTERS[:2] + (f"`Compare A {EM} B for me`",))})
    need(req["Name"] == "Notes: Helper", f"name shipped as {req['Name']!r}")
    need(req["StarterPrompts"][2] == "Compare A: B for me", f"starter shipped as {req['StarterPrompts'][2]!r}")
    need(m["agents"][0]["dash_rewrites"] == 2, f"dash_rewrites is {m['agents'][0]['dash_rewrites']}, expected 2")


# ---------------------------------------------------------------- cases: front matter YAML cannot read

LINES_FRONT = 'name: Plain Helper\ndescription: Reads notes: then sums them up.\naudience: Ops'


@case("front-matter-yaml-recorded")
def _(ctx):
    # Front matter that YAML reads is recorded as read by YAML.
    _sh, rec = expect_ready(ctx, "clean-agent")
    need(rec["front_matter"] == "yaml", f"front_matter is {rec['front_matter']!r}")


@case("front-matter-lines-read")
def _(ctx):
    # A value with a colon and a space is not YAML, but the lines are plain 'key: value': each is read whole.
    _tgt, req, m = ships(ctx, "fm-lines", {"ops/lone-page.md": page(front=LINES_FRONT)})
    need(req["Name"] == "Plain Helper" and req["Description"] == "Reads notes: then sums them up.",
         f"read as {req['Name']!r} / {req['Description']!r}")
    need(m["agents"][0]["front_matter"] == "lines", f"front_matter is {m['agents'][0]['front_matter']!r}")


stop_case("front-matter-lines-indented-stops",
          {"ops/indented.md": page(front=LINES_FRONT + "\n  and a second line")},
          ["indented.md", "front matter is not valid YAML", "not plain 'key: value' lines either"])
stop_case("front-matter-lines-duplicate-key-stops",
          {"ops/twice.md": page(front="name: Other: Helper\n" + LINES_FRONT)},
          ["twice.md", "front matter is not valid YAML", "not plain 'key: value' lines either"])


# ---------------------------------------------------------------- cases: overrides

def run_overrides(ctx, label, pages, overrides):
    """A fresh source and target with the given overrides/<stem>.json files. Return (rc, out, err, target)."""
    base = ctx.folder(label)
    src, tgt = ctx.source(base, pages), ctx.target(base)
    (tgt / "overrides").mkdir()
    for stem, o in overrides.items():
        (tgt / "overrides" / f"{stem}.json").write_text(json.dumps(o), encoding="utf-8")
    rc, out, err = ctx.run(tgt, src)
    return rc, out, err, tgt


def override_ships(ctx, label, overrides, pages=None, slug="lone-page"):
    pages = pages or {"ops/lone-page.md": page()}
    rc, out, err, tgt = run_overrides(ctx, label, pages, overrides)
    need(rc == 0, f"the run stopped: {(err or out).strip()[-300:]}")
    f = tgt / "agents" / "ops" / slug / "create-agent.json"
    need(f.is_file(), f"the run wrote no agents/ops/{slug}/create-agent.json")
    return tgt, json.loads(f.read_text(encoding="utf-8")), json.loads((tgt / "MANIFEST.json").read_text(encoding="utf-8"))


def override_stops(ctx, label, overrides, needles, pages=None):
    pages = pages or {"ops/lone-page.md": page()}
    rc, out, err, tgt = run_overrides(ctx, label, pages, overrides)
    need(rc != 0, f"the run did not stop (exit 0): {out.strip()[-200:]}")
    need("Traceback" not in err, f"the run crashed instead of stopping with a message: {err.strip()[-300:]}")
    for needle in needles:
        need(needle in err, f"the message does not say {needle!r}: {err.strip()[-300:]}")
    for name in ("agents", "build", "MANIFEST.json", "WORKLIST.md"):
        need(not (tgt / name).exists(), f"a stopped run wrote {name}")


WHY = "Written for the test."


@case("override-starters-used")
def _(ctx):
    # Starters written in an override replace the source's, and the manifest says so.
    _tgt, req, m = override_ships(ctx, "ov-starters", {"lone-page": {"why": WHY, "starters": ["Plain one", "Plain two"]}})
    need(req["StarterPrompts"] == ["Plain one", "Plain two"], f"starters shipped as {req['StarterPrompts']}")
    need(m["agents"][0]["override"] == {"starters": 2}, f"override recorded as {m['agents'][0]['override']}")


@case("override-starter-too-long-stops")
def _(ctx):
    # An override starter over 100 characters breaks the product limit: the run stops.
    override_stops(ctx, "ov-long", {"lone-page": {"why": WHY, "starters": ["x" * 101, "Plain two"]}},
                   ["overrides/lone-page.json", "must be plain text of 1 to 100 characters"])


@case("override-starter-backtick-stops")
def _(ctx):
    # An override starter is plain text: a backtick stops the run.
    override_stops(ctx, "ov-tick", {"lone-page": {"why": WHY, "starters": ["Run `ls` for me", "Plain two"]}},
                   ["overrides/lone-page.json", "with no backtick"])


@case("override-fields-for-page-without-front-matter")
def _(ctx):
    # A page with no front matter ships when its override gives the three fields.
    text = page().split("---\n", 2)[2]
    fields = {"name": "Given Helper", "description": "Given by the override.", "audience": "Ops"}
    _tgt, req, m = override_ships(ctx, "ov-fields", {"lone-page": {"why": WHY, "fields": fields}},
                                  pages={"ops/lone-page.md": text})
    need(req["Name"] == "Given Helper" and req["Description"] == "Given by the override.", f"shipped {req['Name']!r}")
    need(m["agents"][0]["front_matter"] == "override", f"front_matter is {m['agents'][0]['front_matter']!r}")


@case("override-patch-applied")
def _(ctx):
    # A patch replaces its old text, found exactly once, with the new.
    ov = {"why": WHY, "patches": [{"field": "instructions", "old": "careful helper", "new": "precise helper"}]}
    _tgt, req, _m = override_ships(ctx, "ov-patch", {"lone-page": ov})
    got = req["CustomPromptInput"]["NewPrompt"]["CustomInstructions"]
    need(got == GOOD_INSTRUCTIONS.replace("careful helper", "precise helper"), f"instructions shipped as {got!r}")


@case("override-patch-not-found-stops")
def _(ctx):
    # A patch whose old text is gone from the source stops the run: a person must look again.
    ov = {"why": WHY, "patches": [{"field": "instructions", "old": "not in the page", "new": "x"}]}
    override_stops(ctx, "ov-patch-gone", {"lone-page": ov}, ["overrides/lone-page.json", "is found 0 times"])


@case("override-patch-twice-stops")
def _(ctx):
    # A patch whose old text is found twice stops the run: which one is meant is a guess.
    ov = {"why": WHY, "patches": [{"field": "instructions", "old": "Read it", "new": "Open it"}]}
    override_stops(ctx, "ov-patch-twice", {"lone-page": ov}, ["overrides/lone-page.json", "is found 2 times"],
                   pages={"ops/lone-page.md": page(instructions="Read it. Read it again.")})


@case("override-terms-applied")
def _(ctx):
    # An agent's own term map rewrites a phrase as a whole word only, and the agent ships.
    ov = {"why": WHY, "terms": {"Copilot": "AWS Quick"}}
    _tgt, req, _m = override_ships(ctx, "ov-terms", {"lone-page": ov}, pages={"ops/lone-page.md": page(
        instructions="Ask Copilot first. The Copiloted flight stays.")})
    got = req["CustomPromptInput"]["NewPrompt"]["CustomInstructions"]
    need(got == "Ask AWS Quick first. The Copiloted flight stays.", f"instructions shipped as {got!r}")


@case("override-term-unused-stops")
def _(ctx):
    # A term that is not in the carried text stops the run: the override does nothing.
    override_stops(ctx, "ov-term-unused", {"lone-page": {"why": WHY, "terms": {"Gemini": "AWS Quick"}}},
                   ["overrides/lone-page.json", "is not in the carried text"])


@case("override-exclude-listed")
def _(ctx):
    # An excluded page ships nowhere and is listed, with its reason, in WORKLIST.md and the manifest.
    pages = {"ops/lone-page.md": page(), "ops/gone-page.md": page(name="Gone Helper")}
    tgt, _req, m = override_ships(ctx, "ov-exclude", {"gone-page": {"why": WHY, "exclude": "Hands work to another agent."}},
                                  pages=pages)
    need([r["slug"] for r in m["agents"]] == ["lone-page"], f"agents: {[r['slug'] for r in m['agents']]}")
    need([x["slug"] for x in m["excluded"]] == ["gone-page"], f"excluded: {m['excluded']}")
    need(not (tgt / "build").exists(), "an excluded page was written as a draft")
    work = (tgt / "WORKLIST.md").read_text(encoding="utf-8")
    need("| `gone-page` | ops | Hands work to another agent. |" in work, "WORKLIST.md does not list the excluded page")
    need("plus 1 left out on purpose" in work, "WORKLIST.md's count does not say one was left out")


@case("override-unknown-page-stops")
def _(ctx):
    # An override that names no source page stops the run.
    override_stops(ctx, "ov-nobody", {"nobody": {"why": WHY, "starters": ["Plain one", "Plain two"]}},
                   ["overrides/nobody.json", "no source page is named nobody.md"])


@case("override-unknown-key-stops")
def _(ctx):
    # A key the generator does not know stops the run: it would do nothing.
    override_stops(ctx, "ov-key", {"lone-page": {"why": WHY, "colour": "red"}}, ["overrides/lone-page.json", "unknown key colour"])


@case("override-why-missing-stops")
def _(ctx):
    # Every override says why it is there.
    override_stops(ctx, "ov-why", {"lone-page": {"starters": ["Plain one", "Plain two"]}},
                   ["overrides/lone-page.json", "'why' is missing"])


@case("override-knowledge-shown")
def _(ctx):
    # Knowledge written in an override is shown on the page.
    tgt, _req, _m = override_ships(ctx, "ov-knowledge", {"lone-page": {"why": WHY, "knowledge": "The policy library."}})
    text = (tgt / "agents" / "ops" / "lone-page" / "README.md").read_text(encoding="utf-8")
    need("| Knowledge it needs | The policy library. In AWS Quick, add it to a space" in text, "the knowledge is not shown")


@case("override-agent-id")
def _(ctx):
    # agent_id gives the agent another AgentId and folder than its file name.
    _tgt, req, m = override_ships(ctx, "ov-id", {"lone-page": {"why": WHY, "agent_id": "new-id"}}, slug="new-id")
    need(req["AgentId"] == "new-id" and m["agents"][0]["slug"] == "new-id", f"AgentId is {req['AgentId']!r}")


# ---------------------------------------------------------------- mutations
# (name, exact text in generate.py, replacement, cases of which at least one must fail)

# The two functions that replaced the two lists, as generate.py writes them. A character is
# written as its escape here and in every replacement, so neither file holds the character.
IS_DASH = 'return (unicodedata.category(ch) == "Pd" and ch != "-") or ch == "\\u2212"'
STRIP_INVISIBLE = 'return "".join(ch for ch in text if unicodedata.category(ch) != "Cf")'
COUNT_DASHES = "return sum(1 for ch in html.unescape(text) if is_dash(ch))"
# The lists the generator held before, for the mutations that put them back.
OLD_DASH_LIST = ('return ch in "".join(chr(c) for c in list(range(0x2010, 0x2016)) '
                 '+ [0x2212, 0xFE58, 0xFE63, 0xFF0D])')
OLD_INVISIBLE_LIST = 'return re.sub("[\\u00ad\\u200b\\u200c\\u200d\\ufeff]", "", text)'
VENDOR_LIST = ('VENDOR_NAMES = ["M365", "Microsoft 365", "Office 365", "Copilot", "Copilot Studio",\n'
               '                "Power Automate", "Power Platform", "Microsoft Graph"]')


def without_invisible(what, cp):
    """The generator removes every format character but this one."""
    return (f"{what} U+{cp} not removed", STRIP_INVISIBLE,
            f'return "".join(ch for ch in text if unicodedata.category(ch) != "Cf" or ch == "\\u{cp.lower()}")',
            [f"vendor-invisible-{cp}"])


def without_dash(cp):
    """The generator sees every dash but this one. There is no list to drop it from any more, so
    the character is excepted by name. The minus sign has a clause of its own: that is dropped."""
    new = ('return (unicodedata.category(ch) == "Pd" and ch != "-")' if cp == "2212" else
           f'return ch != "\\u{cp.lower()}" and ((unicodedata.category(ch) == "Pd" and ch != "-") or ch == "\\u2212")')
    catchers = ([f"dash-entity-hex-{cp}"] if cp in REWRITTEN else [f"dash-{cp}-{place}" for place in DASH_PLACES])
    return (f"dash U+{cp} is not a dash", IS_DASH, new, catchers)


def without_vendor(slug, name):
    names = [n for _, n in VENDOR_PLAIN if n != name]
    return (f"vendor name {name} dropped from the list", VENDOR_LIST,
            "VENDOR_NAMES = [" + ", ".join(json.dumps(n) for n in names) + "]", [f"vendor-name-{slug}"])


def each(name, old, new, catchers):
    """One mutation per catcher. A mutation is caught when one of its cases fails, so several
    cases written beside one mutation would hide a case that never fails. This gives every case
    its own run against the changed generator: each of them must fail by itself."""
    return [(f"{name} [{c}]", old, new, [c]) for c in catchers]


SUBN = "        text, n = rx.subn(swap, text)\n"
LENGTH_CHECK = "if not INSTRUCTIONS_MIN <= len(instructions) <= INSTRUCTIONS_MAX:"
VENDOR_GAP_RX = r're.escape(n).replace(r"\ ", r"\s*")'
READ_AS_SEEN = "text = strip_invisible(html.unescape(text))"
UNLINK = "        for rel in removed:\n            (base / rel).unlink()\n"
SYNC_OUT = "a1 = sync(OUT, ready, write=not args.check)"
SYNC_DRAFT = "    sync(DRAFT, draft, write=True)\n"
DRIFTED = 'drifted = [f"agents/{rel}" for part in a1 for rel in part] + top_changed + problems'
STALE_CHECKS = ["check-drift-stale-page-now-blocked", "check-drift-stale-page-removed-from-source"]
N_DASH = "        n_dash = count_dashes(carried)\n"
CARRIED = 'carried = " ".join([a["name"], a["description"], a["audience"], a["knowledge"], instructions] + fit)'
SECTION_END = '            if line.startswith("## "):\n                break\n'
FENCE_CLOSE_RX = 'FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})[ \\t]*$")'
FENCE_OPEN_RX = 'FENCE_OPEN = re.compile(r"^ {0,3}(`{3,})[^`]*$")'
AGENT_ID_RX = 'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-_.+]{1,%d}$" % AGENT_ID_MAX)'
BAD_IDS = ["agent-id-space-stops", "agent-id-non-ascii-stops", "agent-id-other-mark-stops"]
ALLOWED_ID = ["agent-id-all-allowed-characters-ok"]
# The name, description, audience and knowledge are collapsed to one line in one loop.
ONE_LINE = 'one_line[k], n = rewrite_dashes(" ".join(f[k].split()))'
PAGES_GLOB = 'pages = sorted(p for p in found if p.name.lower() != "readme.md")'
FOUND = 'found = list((src / "agents").glob("*/*.md")) + list((src / "agents").glob("*/*/*.md"))'
# Vendor names are looked for in each of these, one at a time. (The line above it in generate.py
# joins the same fields for the dash count and the mentions: that one ends with one bracket.)
VENDOR_FIELDS = '[a["name"], a["description"], a["audience"], a["knowledge"], instructions] + fit)))'
VENDOR_LEFT = ('        left = sorted(set().union(*(vendor_names(x) for x in\n'
               '                                    ' + VENDOR_FIELDS + '\n')
ACROSS = [f"vendor-not-across-{slug}" for slug, _, _ in ACROSS_FIELDS]
MISSING_DOC = ["document-missing-format-stops", "document-missing-readme-stops",
               "check-document-missing-format", "check-document-missing-readme"]

MUTATIONS = [without_dash(cp) for cp in DASH_POINTS] + [
    ("dash blocker off", "        if n_dash:\n", "        if False:\n", ["dash-2015-instructions"]),
    ("dash entities not unescaped", COUNT_DASHES,
     "return sum(1 for ch in text if is_dash(ch))", ["dash-entity-named", "dash-entity-numeric"]),
    ("description not in carried text", CARRIED,
     'carried = " ".join([a["name"], a["audience"], a["knowledge"], instructions] + fit)', ["dash-2015-description"]),
    ("starters not in carried text", CARRIED,
     'carried = " ".join([a["name"], a["description"], a["audience"], a["knowledge"], instructions])', ["dash-2015-starter"]),
    ("instructions not in carried text", CARRIED,
     'carried = " ".join([a["name"], a["description"], a["audience"], a["knowledge"]] + fit)', ["dash-2015-instructions"]),
    ("knowledge not in carried text", CARRIED,
     'carried = " ".join([a["name"], a["description"], a["audience"], instructions] + fit)', ["dash-in-knowledge"]),
    ("name not looked at for vendor names", VENDOR_FIELDS,
     '[a["description"], a["audience"], a["knowledge"], instructions] + fit)))', ["vendor-in-name"]),
    ("audience not looked at for vendor names", VENDOR_FIELDS,
     '[a["name"], a["description"], a["knowledge"], instructions] + fit)))', ["vendor-in-audience"]),
    ("knowledge not looked at for vendor names", VENDOR_FIELDS,
     '[a["name"], a["description"], a["audience"], instructions] + fit)))', ["vendor-in-knowledge"]),

    ("starters blocker off", "        if len(fit) < MIN_STARTERS:\n", "        if False:\n", ["starters-too-few"]),
    ("one starter is enough", "MIN_STARTERS = 2 ", "MIN_STARTERS = 1 ", ["starters-too-few"]),
    ("three starters needed", "MIN_STARTERS = 2 ", "MIN_STARTERS = 3 ", ["starter-100-fits"]),
    ("no cap on the number of starters", "if len(s) <= STARTER_LEN][:STARTERS_MAX]", "if len(s) <= STARTER_LEN]",
     ["starters-keep-first-3-that-fit"]),
    ("a 100 character starter does not fit", "if len(s) <= STARTER_LEN][:STARTERS_MAX]",
     "if len(s) < STARTER_LEN][:STARTERS_MAX]", ["starter-100-fits"]),
    ("a 101 character starter fits", "if len(s) <= STARTER_LEN][:STARTERS_MAX]",
     "if len(s) <= STARTER_LEN + 1][:STARTERS_MAX]", ["starter-101-does-not-fit"]),
    ("empty starters are counted", "return fm, block, [s for s in starters if s]", "return fm, block, starters",
     ["starters-empty-not-counted"]),
    ("starter-marks blocker off", "        if marked:\n", "        if False:\n",
     ["starter-marks-inner", "starter-marks-one-end"]),
    ("starter-marks looks at kept starters only", 'marked = [s for s in src_starters if "`" in s]',
     'marked = [s for s in fit if "`" in s]', ["starter-marks-unkept"]),
    ("wrapping pair not removed", "        return s[n:-n].strip()\n", "        return s\n", ["clean-ready"]),

    ] + [without_vendor(slug, name) for slug, name in VENDOR_PLAIN] + [
    ("vendor blocker off", "        if left:\n", "        if False:\n", ["vendor-name-copilot"]),
    ("vendor plural not matched", r'+ r")s?(?!\w)", re.I)', r'+ r")(?!\w)", re.I)', ["vendor-plural"]),
    ("vendor match is case sensitive", r'+ r")s?(?!\w)", re.I)', r'+ r")s?(?!\w)")',
     ["vendor-lower-case", "vendor-upper-case"]),
    ("vendor words must be apart", r're.escape(n).replace(r"\ ", r"\s*")', r're.escape(n).replace(r"\ ", r"\s+")',
     ["vendor-joined", "vendor-joined-studio"]),
    ("vendor words split by a plain space only", r're.escape(n).replace(r"\ ", r"\s*")',
     r're.escape(n).replace(r"\ ", r" *")', ["vendor-nbsp"]),
    ("vendor words on one line only", r're.escape(n).replace(r"\ ", r"\s*")',
     r're.escape(n).replace(r"\ ", r"[ \xa0]*")', ["vendor-newline"]),
    ("vendor names not longest first", "for n in sorted(VENDOR_NAMES, key=len, reverse=True)", "for n in VENDOR_NAMES",
     ["vendor-lower-case", "vendor-name-copilot-studio"]),
    ("vendor entities not unescaped", READ_AS_SEEN, "text = strip_invisible(text)", ["vendor-entity"]),
    ("invisible characters not removed", READ_AS_SEEN, "text = html.unescape(text)",
     ["vendor-invisible-200B", "vendor-invisible-between-words"]),
    without_invisible("soft hyphen", "00AD"),
    without_invisible("zero-width space", "200B"),
    without_invisible("zero-width non-joiner", "200C"),
    without_invisible("zero-width joiner", "200D"),
    without_invisible("byte order mark", "FEFF"),
    without_invisible("word joiner", "2060"),
    ("vendor name matched inside a word", r'VENDOR = re.compile(r"(?<!\w)(" + "|".join(', 'VENDOR = re.compile(r"(" + "|".join(',
     ["vendor-not-inside-a-word"]),

    ("Teams not a mention", 'MENTIONS = [("Teams", re.compile(r"(?<!\\w)Teams(?!\\w)")),\n            (', "MENTIONS = [(",
     ["mentions-listed"]),
    ("Outlook not a mention", '("Outlook", re.compile(r"(?<!\\w)Outlook(?!\\w)")),\n            ', "", ["mentions-listed"]),
    ("SharePoint not a mention", '("SharePoint", re.compile(r"(?<!\\w)SharePoint(?!\\w)", re.I)),\n            ', "",
     ["mentions-listed"]),
    ("OneDrive not a mention", ',\n            ("OneDrive", re.compile(r"(?<!\\w)OneDrive(?!\\w)", re.I))]', "]",
     ["mentions-listed"]),
    ("teams in lower case is a mention", '("Teams", re.compile(r"(?<!\\w)Teams(?!\\w)"))',
     '("Teams", re.compile(r"(?<!\\w)Teams(?!\\w)", re.I))', ["mentions-lower-case"]),
    ("SharePoint needs its capitals", '("SharePoint", re.compile(r"(?<!\\w)SharePoint(?!\\w)", re.I))',
     '("SharePoint", re.compile(r"(?<!\\w)SharePoint(?!\\w)"))', ["mentions-lower-case"]),
    ("a mention blocks", "        mentions = [name for name, rx in MENTIONS if rx.search(carried)]\n",
     "        mentions = [name for name, rx in MENTIONS if rx.search(carried)]\n"
     "        blockers += [f\"vendor: {n}\" for n in mentions]\n", ["mentions-listed"]),

    ("term 'M365 email' dropped", '    "M365 email": "email",\n', "", ["term-email"]),
    ("term 'M365 calendar' dropped", '    "M365 calendar": "calendar",\n', "", ["term-calendar"]),
    ("term 'M365 systems' dropped", '    "M365 systems": "connected systems",\n', "", ["term-systems"]),
    ("term 'M365 data' dropped", '    "M365 data": "connected data",\n', "", ["term-data"]),
    ("term matches the start of a longer word", r'(\s+))?(?<![\w-])" + re.escape(old) + r"(?![\w-])")',
     r'(\s+))?(?<![\w-])" + re.escape(old))',
     ["term-not-inside-word"]),
    ("term matches after a hyphen", r'(\s+))?(?<![\w-])" + re.escape(old)', r'(\s+))?" + re.escape(old)',
     ["term-not-after-hyphen"]),
    ("article not fixed", "            if not m.group(1):\n                return new\n",
     "            if not m.group(1):\n                return new\n            return m.group(1) + m.group(2) + new\n",
     ["article-an-lower", "article-an-title", "article-an-upper", "article-a-lower", "article-a-title"]),
    ("article in capitals not kept", "                art = art.upper()\n", "                pass\n", ["article-an-upper"]),
    ("article capital not kept", "                art = art.capitalize()\n", "                pass\n",
     ["article-an-title", "article-a-title"]),
    ("article in capitals found in lower case only", "([Aa][Nn]?)", "([Aa]n?)", ["article-an-upper"]),
    ("article never 'an'", 'art = "an" if new[0].lower() in "aeiou" else "a"', 'art = "a"',
     ["article-a-lower", "article-a-title"]),
    ("term rewrite not recorded", "            fired.append(old)\n", "            pass\n", ["term-email", "term-all-recorded"]),
    ("term map applied to the description too", ONE_LINE,
     'one_line[k], n = rewrite_dashes(retarget(" ".join(f[k].split()))[0])', ["term-not-in-description"]),

    ("a shorter inner fence closes the block", "if m and len(m.group(1)) >= width:", "if m:", ["inner-fence-stays-inside"]),
    ("a fence that never closes is accepted", "    if opened is not None:\n        sys.exit(", "    if False:\n        sys.exit(",
     ["no-closing-fence-stops"]),
    ("two blocks are accepted", "    if len(blocks) != 1:\n", "    if False:\n", ["two-blocks-stop"]),
    ("no block is not said plainly", "    if not blocks:\n", "    if False:\n", ["no-fence-stops"]),
    ("output fence always three backticks", 'fence = "`" * max(3, longest + 1)', 'fence = "`" * 3',
     ["fence-longer-than-inner-run"]),
    ("pipe not escaped in a table cell", r'return re.sub(r"(?<!\\)\|", r"\\|", " ".join(str(text).split()))',
     'return " ".join(str(text).split())', ["pipe-escaped-in-table"]),
    ("blocked agents written to agents/", "(draft if blockers else ready).update(files)", "ready.update(files)",
     ["dash-2015-description", "starters-too-few", "vendor-name-m365"]),
    ("drafts not written", "    sync(DRAFT, draft, write=True)\n", "", ["starter-marks-inner"]),

    ("name limit off", '        if not 1 <= len(a["name"]) <= NAME_MAX:\n', "        if False:\n", ["name-51-stops"]),
    ("name limit is 49", "NAME_MAX, DESC_MAX = 50, 1000 ", "NAME_MAX, DESC_MAX = 49, 1000 ", ["name-50-ok"]),
    ("description limit off", '        if len(a["description"]) > DESC_MAX:\n', "        if False:\n", ["desc-1001-stops"]),
    ("description limit is 999", "NAME_MAX, DESC_MAX = 50, 1000 ", "NAME_MAX, DESC_MAX = 50, 999 ", ["desc-1000-ok"]),
    ("instructions minimum off", "if not INSTRUCTIONS_MIN <= len(instructions) <= INSTRUCTIONS_MAX:",
     "if not len(instructions) <= INSTRUCTIONS_MAX:", ["instr-4-stops"]),
    ("instructions maximum off", "if not INSTRUCTIONS_MIN <= len(instructions) <= INSTRUCTIONS_MAX:",
     "if not INSTRUCTIONS_MIN <= len(instructions):", ["instr-50001-stops"]),
    ("instructions minimum is 6", "PROMPT_FIELD_MIN, PROMPT_FIELD_MAX = 5, 350000", "PROMPT_FIELD_MIN, PROMPT_FIELD_MAX = 6, 350000",
     ["instr-5-ok"]),
    ("instructions maximum is 49999", "INSTRUCTIONS_MAX = 50000\n", "INSTRUCTIONS_MAX = 49999\n", ["instr-50000-ok"]),
    ("a file name may be used twice", "        if slug in seen:\n", "        if False:\n", ["duplicate-file-name-stops"]),
    ("a front matter value need not be text", "if not isinstance(v, str) or not v.strip():", "if v is None:",
     ["front-matter-number-stops", "front-matter-bool-stops"]),
    ("a front matter value may be missing", "if not isinstance(v, str) or not v.strip():",
     "if v is not None and (not isinstance(v, str) or not v.strip()):", ["front-matter-empty-stops"]),
    ("a front matter value may be blank", "if not isinstance(v, str) or not v.strip():", "if not isinstance(v, str):",
     ["front-matter-blank-stops"]),

    ("a missing marker is not reported", 'problems = [f"{rel}: marker \'{n}\' is missing" for n in DOC_MARKERS[rel] if n not in found]',
     "problems = []", ["marker-missing-stops", "check-marker-missing"]),
    ("an unknown marker is not reported",
     '    problems += [f"{rel}: marker \'{n}\' is not one the generator fills" for n in sorted(found - set(values))]\n', "",
     ["marker-unknown-stops"]),
    ("a marker problem does not stop a run", "    if problems and not args.check:\n", "    if False:\n",
     ["marker-missing-stops", "marker-unknown-stops"]),
    ("--check ignores marker problems", "for part in a1 for rel in part] + top_changed + problems",
     "for part in a1 for rel in part] + top_changed", ["check-marker-missing"]),
    ("--check ignores agents/", 'drifted = [f"agents/{rel}" for part in a1 for rel in part] + top_changed + problems',
     "drifted = top_changed + problems", ["check-drift-page-edited", "check-drift-page-deleted", "check-drift-page-added"]),
    ("--check ignores a page that is gone", "    added = sorted(set(wanted) - set(cur))\n", "    added = []\n",
     ["check-drift-page-deleted"]),
    ("--check ignores a page added by hand", "    removed = sorted(set(cur) - set(wanted))\n", "    removed = []\n",
     ["check-drift-page-added"]),
    ("--check ignores an edited page", "    changed = sorted(k for k in set(wanted) & set(cur) if wanted[k] != cur[k])\n",
     "    changed = []\n", ["check-drift-page-edited"]),
    ("--check ignores the top-level files", 'drifted = [f"agents/{rel}" for part in a1 for rel in part] + top_changed + problems',
     'drifted = [f"agents/{rel}" for part in a1 for rel in part] + problems',
     ["check-drift-manifest", "check-drift-worklist", "check-drift-readme-marker", "check-drift-format-marker"]),
    ("--check ignores MANIFEST.json", "    if args.check:\n        # Only tracked",
     '    top_changed = [n for n in top_changed if n != "MANIFEST.json"]\n    if args.check:\n        # Only tracked',
     ["check-drift-manifest"]),
    ("--check ignores WORKLIST.md", "    if args.check:\n        # Only tracked",
     '    top_changed = [n for n in top_changed if n != "WORKLIST.md"]\n    if args.check:\n        # Only tracked',
     ["check-drift-worklist"]),
    ("--check ignores README.md", "    if args.check:\n        # Only tracked",
     '    top_changed = [n for n in top_changed if not (args.check and n == "README.md")]\n'
     "    if args.check:\n        # Only tracked", ["check-drift-readme-marker"]),
    ("--check ignores docs/FORMAT.md", "    if args.check:\n        # Only tracked",
     '    top_changed = [n for n in top_changed if not (args.check and n == "docs/FORMAT.md")]\n'
     "    if args.check:\n        # Only tracked", ["check-drift-format-marker"]),
    ("--check looks at build/", "    if args.check:\n        # Only tracked",
     "    if args.check:\n        a1 = a1 + sync(DRAFT, draft, write=False)\n        # Only tracked",
     ["check-clean-without-build"]),
    ("--check writes", "a1 = sync(OUT, ready, write=not args.check)", "a1 = sync(OUT, ready, write=True)",
     ["check-writes-nothing"]),
    ("--check always clean", '            return 1\n        print("CHECK: clean")', '            pass\n        print("CHECK: clean")',
     ["check-drift-manifest"]),
    ("markers not filled", 'if m.group(1) in values else m.group(0)), text)', 'if False else m.group(0)), text)',
     ["numbers-readme-status", "numbers-format-limits"]),

    ("manifest blocked count off by one", '"blocked": len(blocked),', '"blocked": len(blocked) + 1,',
     ["numbers-manifest-matches-fixture"]),
    ("README status ready count wrong", "{summary_sentence(total, total - blocked, blocked, left_out)} ",
     "{summary_sentence(total, total, blocked, left_out)} ", ["numbers-readme-status"]),
    ("README blockers table off by one", 'table += [f"| {k} | {meaning} | {kinds[k]} | {clears} |"',
     'table += [f"| {k} | {meaning} | {kinds[k] + 1} | {clears} |"', ["numbers-readme-blockers-table"]),
    ("WORKLIST count sentence wrong", "summary_sentence(len(records), len(records) - len(blocked), len(blocked), len(excluded))",
     "summary_sentence(len(records), len(records), len(blocked), len(excluded))", ["numbers-worklist"]),
    ("WORKLIST table off by one", 'lines += [f"| {k} | {kinds[k]} | {clears} |"', 'lines += [f"| {k} | {kinds[k] + 1} | {clears} |"',
     ["numbers-worklist"]),
    ("WORKLIST drops its last agent row", "    for r in sorted(blocked, key=lambda r: (r[\"domain\"], r[\"slug\"])):",
     "    for r in sorted(blocked, key=lambda r: (r[\"domain\"], r[\"slug\"]))[:-1]:", ["numbers-worklist"]),
    ("README term map count off by one", '"term_map_count": str(len(TERM_MAP)),', '"term_map_count": str(len(TERM_MAP) + 1),',
     ["numbers-readme-facts"]),
    ("README source starter range wrong", 'else f"{in_source[0]} to {in_source[-1]}"),', 'else f"{in_source[0]} to {in_source[0]}"),',
     ["numbers-readme-facts"]),
    ("FORMAT longest instructions wrong", "f\"{max(r['instruction_chars'] for r in records):,}\"",
     "f\"{min(r['instruction_chars'] for r in records):,}\"", ["numbers-format-limits"]),
    ("FORMAT name limit not the real one", '"name_max": f"{NAME_MAX:,}",', '"name_max": f"{NAME_MAX + 1:,}",',
     ["numbers-format-limits"]),

    # ---- round 5: a term that occurs more than once
    ] + each("only the first occurrence of a term is rewritten", SUBN, "        text, n = rx.subn(swap, text, count=1)\n",
             ["term-twice", "term-three-times-with-articles", "term-two-terms-twice",
              "term-twice-and-outside-the-block"]) + [
    ("only the last occurrence of a term is rewritten", SUBN,
     "        hits = list(rx.finditer(text))\n"
     "        text, n = (text[:hits[-1].start()] + rx.sub(swap, text[hits[-1].start():]), 1) if hits else (text, 0)\n",
     ["term-twice"]),
    ("term map applied to the starters too", '            src_starters[i], n = rewrite_dashes(s)\n',
     '            src_starters[i], n = rewrite_dashes(retarget(s)[0])\n',
     ["term-not-in-starter"]),
    ("term map applied to the starters too (twice in the block)", '            src_starters[i], n = rewrite_dashes(s)\n',
     '            src_starters[i], n = rewrite_dashes(retarget(s)[0])\n',
     ["term-twice-and-outside-the-block"]),
    ("instruction_chars counts the source text", '"instruction_chars": len(instructions), "terms_rewritten": fired,',
     '"instruction_chars": len(block), "terms_rewritten": fired,', ["term-email"]),
    ("instruction_chars counts the source text (term twice)", '"instruction_chars": len(instructions), "terms_rewritten": fired,',
     '"instruction_chars": len(block), "terms_rewritten": fired,', ["term-twice"]),

    # ---- round 5: the length limit is on the text that ships
    ] + each("instruction length measured before the term map", LENGTH_CHECK,
             "if not INSTRUCTIONS_MIN <= len(block) <= INSTRUCTIONS_MAX:",
             ["instr-grows-over-limit-after-term-map-stops", "instr-shrinks-to-limit-after-term-map-ok"]) + [
    ("instruction maximum measured before the term map", LENGTH_CHECK,
     "if not (INSTRUCTIONS_MIN <= len(instructions) and len(block) <= INSTRUCTIONS_MAX):",
     ["instr-grows-over-limit-after-term-map-stops"]),
    ("instruction length is the longer of source and shipped text", LENGTH_CHECK,
     "if not INSTRUCTIONS_MIN <= max(len(block), len(instructions)) <= INSTRUCTIONS_MAX:",
     ["instr-shrinks-to-limit-after-term-map-ok"]),

    # ---- round 5: white space between the words of a vendor name
    ] + each("vendor words at most one white space apart", VENDOR_GAP_RX, r're.escape(n).replace(r"\ ", r"\s?")',
             ["vendor-gap-two-spaces", "vendor-gap-three-spaces", "vendor-gap-newline-indent", "vendor-gap-newline-tab",
              "vendor-gap-blank-line", "vendor-gap-two-spaces-in-starter"]) + [
    ("vendor words split by spaces and line breaks only", VENDOR_GAP_RX, r're.escape(n).replace(r"\ ", r"[ \xa0\n]*")',
     ["vendor-gap-tab"]),
    ("vendor words split by spaces and tabs only", VENDOR_GAP_RX, r're.escape(n).replace(r"\ ", r"[ \t\xa0]*")',
     ["vendor-gap-newline-indent"]),
    ("vendor words split by one line break at most", VENDOR_GAP_RX, r're.escape(n).replace(r"\ ", r"[ \t\xa0]*\n?[ \t\xa0]*")',
     ["vendor-gap-blank-line"]),

    # ---- round 5: an invisible character written as an HTML entity
    ] + each("invisible characters removed before entities are read", READ_AS_SEEN,
             "text = html.unescape(strip_invisible(text))",
             [f"vendor-entity-invisible-{form}" for form, _ in INVISIBLE_ENTITIES]
             + ["vendor-entity-invisible-in-description", "vendor-entity-invisible-in-starter",
                "vendor-entity-invisible-between-words"]) + [

    # ---- round 5: each vendor name in each place, each dash as each entity
    ] + each("description not looked at for vendor names", VENDOR_FIELDS,
             '[a["name"], a["audience"], a["knowledge"], instructions] + fit)))',
             [f"vendor-{slug}-in-description" for slug, _ in VENDOR_PLAIN]) + each(
        "starters not looked at for vendor names", VENDOR_FIELDS,
        '[a["name"], a["description"], a["audience"], a["knowledge"], instructions])))',
        [f"vendor-{slug}-in-starter" for slug, _ in VENDOR_PLAIN]) + each(
        "dash entities not unescaped (each entity)", COUNT_DASHES,
        "return sum(1 for ch in text if is_dash(ch))",
        ["dash-entity-in-starter"] + [f"dash-entity-hex-{cp}" for cp in DASH_POINTS]
        + [f"dash-entity-name-{n}" for n, _ in DASH_ENTITY_NAMES]) + [

    # ---- round 5: second runs
    ] + each("stale files are not deleted", UNLINK, "        for rel in removed:\n            pass\n",
             ["rerun-ready-then-blocked-leaves-agents", "rerun-blocked-then-ready-leaves-drafts",
              "rerun-removed-ready-page-leaves-agents", "rerun-removed-blocked-page-leaves-drafts",
              "rerun-moved-domain-leaves-old-folder", "rerun-every-page-blocked-empties-agents",
              "rerun-then-check-clean"]) + each(
        "stale pages stay under agents/", SYNC_OUT,
        "a1 = sync(OUT, ready if args.check else dict(read_tree(OUT), **ready), write=not args.check)",
        ["rerun-ready-then-blocked-leaves-agents", "rerun-removed-ready-page-leaves-agents",
         "rerun-moved-domain-leaves-old-folder", "rerun-every-page-blocked-empties-agents",
         "rerun-then-check-clean"]) + each(
        "stale drafts stay under build/agents-draft/", SYNC_DRAFT,
        "    sync(DRAFT, dict(read_tree(DRAFT), **draft), write=True)\n",
        ["rerun-blocked-then-ready-leaves-drafts", "rerun-removed-blocked-page-leaves-drafts"]) + each(
        "an emptied folder is left behind", "                if d.is_dir() and not any(d.iterdir()):\n",
        "                if False:\n",
        ["rerun-ready-then-blocked-leaves-agents", "rerun-removed-ready-page-leaves-agents",
         "rerun-moved-domain-leaves-old-folder", "rerun-blocked-then-ready-leaves-drafts"]) + [
    ("a second run does not bring MANIFEST.json and WORKLIST.md up to date", "    for n in top_changed:\n",
     "    for n in [n for n in top_changed if n in DOC_MARKERS or not (ROOT / n).is_file()]:\n",
     ["rerun-ready-then-blocked-leaves-agents"]),
    ("a second run does not bring the documents up to date", "    for n in top_changed:\n",
     "    for n in [n for n in top_changed if n not in DOC_MARKERS or '?' in (ROOT / n).read_text(encoding='utf-8')]:\n",
     ["rerun-ready-then-blocked-leaves-agents"]),
    ("a changed page is not written again", "        for rel in added + changed:\n", "        for rel in added:\n",
     ["rerun-changed-page-is-rewritten"]),
    ] + each("--check does not see a stale page", "    removed = sorted(set(cur) - set(wanted))\n",
             "    removed = sorted(set(cur) - set(wanted)) if write else []\n", STALE_CHECKS) + each(
        "--check ignores agents/ (stale pages)", DRIFTED, "drifted = top_changed + problems", STALE_CHECKS) + each(
        "--check deletes the stale pages it finds", SYNC_OUT, "a1 = sync(OUT, ready, write=True)", STALE_CHECKS) + [

    # ---- round 6: a dash in the name or the audience
    ] + each("a dash in the name or the audience does not block", N_DASH,
             '        n_dash = count_dashes(carried) - count_dashes(a["name"]) - count_dashes(a["audience"])\n',
             [f"dash-{cp}-{place}" for cp in DASH_POINTS if cp not in REWRITTEN for place in ("name", "audience")]
             + ["dash-entity-in-name", "dash-entity-in-audience"]) + each(
        "a dash in the name does not block", N_DASH,
        '        n_dash = count_dashes(carried) - count_dashes(a["name"])\n',
        ["dash-2015-name", "dash-2212-name", "dash-entity-in-name"]) + each(
        "a dash in the audience does not block", N_DASH,
        '        n_dash = count_dashes(carried) - count_dashes(a["audience"])\n',
        ["dash-2011-audience", "dash-FF0D-audience", "dash-entity-in-audience"]) + each(
        "dashes counted in description, instructions and starters only", N_DASH,
        '        n_dash = count_dashes(" ".join([a["description"], instructions] + fit))\n',
        ["dash-2010-name", "dash-2015-audience"]) + [
    ("name not in carried text (dash)", CARRIED, 'carried = " ".join([a["description"], a["audience"], a["knowledge"], instructions] + fit)',
     ["dash-2011-name"]),
    ("audience not in carried text (dash)", CARRIED, 'carried = " ".join([a["name"], a["description"], a["knowledge"], instructions] + fit)',
     ["dash-2012-audience"]),

    # ---- round 6: where the Instructions section ends
    ] + each("a later section is read for instruction blocks", SECTION_END, "            if False:\n                break\n",
             ["later-section-fence-not-read", "later-section-fence-with-info-not-read",
              "later-section-open-fence-not-read"]) + each(
        "any heading ends the Instructions section", SECTION_END,
        '            if line.startswith("#"):\n                break\n', ["subheading-does-not-end-section"]) + each(
        "a heading line inside the block ends the section",
        "        if opened is None:\n" + SECTION_END,
        '        if line.startswith("## "):\n            break\n        if opened is None:\n',
        ["heading-line-inside-block-stays-text"]) + [

    # ---- round 6: what a fence line is
    ] + each("a fence line with an info string closes the block", FENCE_CLOSE_RX,
             'FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})[^`]*$")',
             ["fence-info-line-inside-stays-text", "fence-longer-info-line-inside-stays-text"]) + each(
        "a closing fence may be followed by a word", FENCE_CLOSE_RX, 'FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})\\w*[ \\t]*$")',
        ["fence-info-line-inside-stays-text", "fence-longer-info-line-inside-stays-text"]) + [
    ("white space after a closing fence stops it from closing", FENCE_CLOSE_RX,
     'FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,})$")', ["closing-fence-trailing-space-closes"]),
    ("an indented closing fence does not close", FENCE_CLOSE_RX, 'FENCE_CLOSE = re.compile(r"^(`{3,})[ \\t]*$")',
     ["closing-fence-indented-3-closes"]),
    ("a closing fence may be indented by any number of spaces", FENCE_CLOSE_RX,
     'FENCE_CLOSE = re.compile(r"^ *(`{3,})[ \\t]*$")', ["fence-line-indented-4-inside-stays-text"]),
    ("an opening fence may be indented by any number of spaces", FENCE_OPEN_RX,
     'FENCE_OPEN = re.compile(r"^ *(`{3,})[^`]*$")', ["indented-4-line-before-block-is-not-a-fence"]),
    ("an opening fence may not carry an info string", FENCE_OPEN_RX,
     'FENCE_OPEN = re.compile(r"^ {0,3}(`{3,})[ \\t]*$")', ["opening-fence-info-string-ok"]),

    # ---- round 6: the file name must match the AgentId pattern
    ] + each("the AgentId pattern is not checked", "        if not AGENT_ID.fullmatch(slug):", "        if False:",
             BAD_IDS + ["agent-id-final-line-break-stops"]) + each(
        "the AgentId pattern takes any character", AGENT_ID_RX,
        'AGENT_ID = re.compile(r"^.{1,%d}$" % AGENT_ID_MAX)', BAD_IDS) + [
    ("the AgentId pattern takes a space", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-_.+ ]{1,%d}$" % AGENT_ID_MAX)',
     ["agent-id-space-stops"]),
    ("the AgentId pattern takes any letter", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[\\w\\-.+]{1,%d}$" % AGENT_ID_MAX)',
     ["agent-id-non-ascii-stops"]),
    ("the AgentId pattern takes a comma and an at sign", AGENT_ID_RX,
     'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-_.+,@]{1,%d}$" % AGENT_ID_MAX)', ["agent-id-other-mark-stops"]),
    ("the AgentId pattern refuses a plus", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-_.]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),
    ("the AgentId pattern refuses a dot", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-_+]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),
    ("the AgentId pattern refuses an underscore", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-zA-Z\\-.+]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),
    ("the AgentId pattern refuses a hyphen", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-zA-Z_.+]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),
    ("the AgentId pattern refuses a capital", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[0-9a-z\\-_.+]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),
    ("the AgentId pattern refuses a digit", AGENT_ID_RX, 'AGENT_ID = re.compile(r"^[a-zA-Z\\-_.+]{1,%d}$" % AGENT_ID_MAX)', ALLOWED_ID),

    # ---- round 6: white space in the name and the description
    ] + each("the name ships as YAML hands it over", ONE_LINE,
             'one_line[k], n = rewrite_dashes(f[k] if k == "name" else " ".join(f[k].split()))',
             ["name-folded-is-one-line", "name-two-lines-is-one-line", "name-spaces-collapsed",
              "name-50-after-collapse-ok"]) + each(
        "the name is trimmed at its ends only", ONE_LINE,
        'one_line[k], n = rewrite_dashes(f[k].strip() if k == "name" else " ".join(f[k].split()))',
        ["name-two-lines-is-one-line", "name-spaces-collapsed", "name-50-after-collapse-ok"]) + each(
        "the description ships as YAML hands it over", ONE_LINE,
        'one_line[k], n = rewrite_dashes(f[k] if k == "description" else " ".join(f[k].split()))',
        ["desc-two-lines-is-one-line", "desc-1000-after-collapse-ok"]) + [
    ("the name limit is measured on the name as written", '        if not 1 <= len(a["name"]) <= NAME_MAX:\n',
     '        if not 1 <= len(fm["name"]) <= NAME_MAX:\n', ["name-50-after-collapse-ok"]),
    ("the description limit is measured on the description as written", '        if len(a["description"]) > DESC_MAX:\n',
     '        if len(fm["description"]) > DESC_MAX:\n', ["desc-1000-after-collapse-ok"]),

    # ---- round 6: each blocker is reported on its own
    ] + each("the vendor blocker is silent after another blocker", VENDOR_FIELDS + "\n",
             VENDOR_FIELDS + " if not blockers else []\n",
             ["both-dash-vendor", "both-starters-vendor", "both-marks-vendor", "both-all-four",
              "both-counted-under-each-kind"]) + each(
        "the starters blocker is silent after another blocker", "        if len(fit) < MIN_STARTERS:\n",
        "        if len(fit) < MIN_STARTERS and not blockers:\n",
        ["both-dash-starters", "both-all-four", "both-counted-under-each-kind"]) + each(
        "the starter-marks blocker is silent after another blocker", "        if marked:\n",
        "        if marked and not blockers:\n",
        ["both-dash-marks", "both-starters-marks", "both-all-four", "both-counted-under-each-kind"]) + each(
        "only the first blocker of an agent is kept", "        mentions = [name for name, rx in MENTIONS if rx.search(carried)]\n",
        "        mentions = [name for name, rx in MENTIONS if rx.search(carried)]\n        blockers = blockers[:1]\n",
        [f"both-{slug}" for slug, _ in BOTH] + ["both-counted-under-each-kind"]) + [
    ("an agent is counted under its first blocker kind only",
     'kinds = collections.Counter(b.split(":")[0] for r in blocked for b in r["blockers"])',
     'kinds = collections.Counter(r["blockers"][0].split(":")[0] for r in blocked)',
     ["both-counted-under-each-kind"]),
    ("WORKLIST.md lists the first blocker of an agent only", "{cell('; '.join(r['blockers']))} |",
     "{cell(r['blockers'][0])} |", ["both-dash-vendor"]),

    # ---- round 6: which source files are pages
    ] + each("a README.md in a domain folder is read as a page", PAGES_GLOB, 'pages = sorted(found)',
             ["source-readme-without-front-matter-skipped", "source-readme-shaped-like-a-page-skipped",
              "source-with-only-a-readme-stops", "source-readme-lower-case-skipped",
              "source-readme-capitalised-skipped"]) + [
    ("every .md file under agents/ is a page", FOUND, 'found = list((src / "agents").rglob("*.md"))',
     ["source-top-level-page-not-read"]),
    ("every .md file under agents/ is a page (deeper folder)", FOUND, 'found = list((src / "agents").rglob("*.md"))',
     ["source-deeper-page-not-read"]),
    ("a page may sit three folders deep", FOUND, FOUND + ' + list((src / "agents").glob("*/*/*/*.md"))',
     ["source-deeper-page-not-read"]),
    ("a page in a group folder is not read", FOUND, 'found = list((src / "agents").glob("*/*.md"))',
     ["source-grouped-domain-read"]),
    ("every file in a domain folder is a page", FOUND,
     'found = list((src / "agents").glob("*/*")) + list((src / "agents").glob("*/*/*.md"))',
     ["source-other-file-type-not-read"]),
    ("a source without pages is not reported", "    if not pages:\n", "    if False:\n", ["source-with-only-a-readme-stops"]),
    ("a missing source is reported as a source without pages", '        sys.exit(f"cannot read {src}/agents: {e}")\n',
     "        pass\n", ["source-missing-stops"]),

    # ---- round 6: a document that is missing
    ] + each("a missing document is not a problem", '            problems.append(f"{rel}: file is missing")\n', "            pass\n",
             MISSING_DOC) + each(
        "a missing document is not looked for", "        if not f.is_file():\n", "        if False:\n", MISSING_DOC) + each(
        "a marker problem does not stop a run (missing document)", "    if problems and not args.check:\n", "    if False:\n",
        MISSING_DOC[:2]) + each(
        "--check ignores marker problems (missing document)", "for part in a1 for rel in part] + top_changed + problems",
        "for part in a1 for rel in part] + top_changed", MISSING_DOC[2:]) + [
    ("only a missing README.md is a problem", '            problems.append(f"{rel}: file is missing")\n',
     '            problems.extend([f"{rel}: file is missing"] if rel == "README.md" else [])\n',
     ["document-missing-format-stops"]),
    ("only a missing docs/FORMAT.md is a problem", '            problems.append(f"{rel}: file is missing")\n',
     '            problems.extend([f"{rel}: file is missing"] if rel != "README.md" else [])\n',
     ["document-missing-readme-stops"]),

    # ---- round 7: invisible characters are a Unicode category, not a list of five
    ] + each("invisible characters: the list of five is back", STRIP_INVISIBLE, OLD_INVISIBLE_LIST,
             ["vendor-invisible-2060", "vendor-entity-invisible-8288", "vendor-entity-invisible-x2060",
              "vendor-entity-invisible-NoBreak"]) + each(
        "strip_invisible returns its text unchanged", STRIP_INVISIBLE, "return text",
        [f"vendor-invisible-{cp}" for cp in INVISIBLE_POINTS]
        + ["vendor-invisible-between-words", "vendor-entity-invisible-8288", "vendor-entity-invisible-shy"]) + each(
        "strip_invisible removes another category (control characters)", STRIP_INVISIBLE,
        'return "".join(ch for ch in text if unicodedata.category(ch) != "Cc")',
        [f"vendor-invisible-{cp}" for cp in INVISIBLE_POINTS] + ["vendor-entity-invisible-8288"]) + each(

        # ---- round 7: dashes are a Unicode category plus the minus sign, not a list of ten
        "dashes: the list of ten is back", IS_DASH, OLD_DASH_LIST,
        [f"dash-{cp}-{place}" for cp in ("2E3A", "2E3B") for place in DASH_PLACES]
        + ["dash-entity-hex-2E3A", "dash-entity-hex-2E3B"]) + each(
        "the minus sign is not a dash", IS_DASH, 'return (unicodedata.category(ch) == "Pd" and ch != "-")',
        [f"dash-2212-{place}" for place in DASH_PLACES] + ["dash-entity-hex-2212", "dash-entity-name-minus"]) + each(
        "dashes are looked for in another category (other punctuation)", IS_DASH,
        'return (unicodedata.category(ch) == "Po" and ch != "-") or ch == "\\u2212"',
        [f"dash-{cp}-description" for cp in DASH_PUNCTUATION]) + [
    ("the ASCII hyphen is a dash", IS_DASH, 'return unicodedata.category(ch) == "Pd" or ch == "\\u2212"',
     ["dash-ascii-hyphen-does-not-block"]),
    ("only the minus sign is a dash", IS_DASH, 'return ch == "\\u2212"', ["dash-2015-description"]),

    # ---- round 7: vendor names are looked for field by field
    ] + each("vendor names are looked for in the joined fields", VENDOR_LEFT, "        left = vendor_names(carried)\n",
             ACROSS) + each(
        "vendor names are looked for in the fields joined with a line break", VENDOR_LEFT,
        '        left = vendor_names("\\n".join([a["name"], a["description"], a["audience"], a["knowledge"], instructions] + fit))\n',
        ACROSS) + [
    ("vendor names are looked for in the starters joined together", VENDOR_FIELDS,
     '[a["name"], a["description"], a["audience"], a["knowledge"], instructions, " ".join(fit)])))',
     ["vendor-not-across-starter-starter"]),
    ("vendor names are looked for in the front matter fields joined together", VENDOR_FIELDS,
     '[" ".join([a["name"], a["description"], a["audience"]]), a["knowledge"], instructions] + fit)))',
     ["vendor-not-across-name-description"]),
    ("vendor names are looked for in the front matter fields joined together (description, audience)", VENDOR_FIELDS,
     '[" ".join([a["name"], a["description"], a["audience"]]), a["knowledge"], instructions] + fit)))',
     ["vendor-not-across-description-audience"]),
    ("instructions not looked at for vendor names", VENDOR_FIELDS,
     '[a["name"], a["description"], a["audience"], a["knowledge"]] + fit)))', ["vendor-name-copilot"]),
    ("a vendor name inside one field no longer blocks", VENDOR_FIELDS,
     '[x for x in [a["name"], a["description"], a["audience"], a["knowledge"], instructions] + fit if " " not in x])))',
     ["vendor-inside-one-field-still-blocks"]),

    # ---- round 7: the whole file stem must match the AgentId pattern
    ("the AgentId pattern is matched from the start only", "AGENT_ID.fullmatch(slug)", "AGENT_ID.match(slug)",
     ["agent-id-final-line-break-stops"]),

    # ---- round 7: a domain's README is skipped whatever its capital letters
    ] + each("only README.md in capitals is skipped", PAGES_GLOB, 'pages = sorted(p for p in found if p.name != "README.md")',
             ["source-readme-lower-case-skipped", "source-readme-capitalised-skipped"]) + [
    ("only readme.md in lower case is skipped", PAGES_GLOB, 'pages = sorted(p for p in found if p.name != "readme.md")',
     ["source-readme-capitalised-skipped"]),
]


# ---- round 8: the dash rewrite, knowledge, front matter read as lines, overrides
MUTATIONS += [
    ("an en dash between words is not a hyphen", r'            line = re.sub(r"(?<=\w)\u2013(?=\w)", "-", line)' + "\n",
     "", ["dash-rule-word-en"]),
    ("a dash between digits is not a hyphen", r'            line = re.sub(r"(?<=\d)[ \t]*[\u2013\u2014][ \t]*(?=\d)", "-", line)' + "\n",
     "", ["dash-rule-range-digits-spaced"]),
    ("a dash alone in a table cell is not a hyphen",
     r'            line = re.sub(r"(?<=\|)([ \t]*)[\u2013\u2014]([ \t]*)(?=\||$)", r"\1-\2", line)' + "\n", "",
     ["dash-rule-table-cell"]),
    ("a dash that opens a line is not a list marker", r'            line = re.sub(r"^([ \t]*)[\u2013\u2014][ \t]+", r"\1- ", line)' + "\n",
     "", ["dash-rule-line-start"]),
    ("a dash that ends a line is not a colon", r'            line = re.sub(r"[ \t]*[\u2013\u2014][ \t]*$", ":", line)' + "\n",
     "", ["dash-rule-line-end"]),
    ("two dashes are never a pair", "            if (inner.strip() and left.strip()",
     "            if (False and inner.strip() and left.strip()", ["dash-rule-pair"]),
    ("a quote may sit inside a pair", r'and not re.search(r"[.!?:;()\[\]\"]", inner)):',
     r'and not re.search(r"[.!?:;()\[\]]", inner)):', ["dash-rule-quote-not-paired"]),
    ("a pair before a comma keeps a space", 'tail = ")" if rest[0] in ",.;:!?)]" else ") "', 'tail = ") "',
     ["dash-rule-pair-before-comma"]),
    ("a clause dash after a colon is a second colon", r'sep = ", " if re.search("[:\u2013\u2014]", left) else ": "',
     'sep = ": "', ["dash-rule-clause-after-colon"]),
    ("a clause dash is a comma", r'sep = ", " if re.search("[:\u2013\u2014]", left) else ": "', 'sep = ", "',
     ["dash-rule-clause"]),
    ("dash rewrites are not counted", "            total += before - sum(line.count(d) for d in REWRITTEN_DASHES)\n",
     "            pass\n", ["dash-rule-clause"]),
    ("the instructions are not rewritten", "        instructions, n_rewritten = rewrite_dashes(instructions)\n",
     "        n_rewritten = 0\n", ["dash-2014-instructions"]),
    ("the one-line fields are not rewritten", ONE_LINE, 'one_line[k], n = " ".join(f[k].split()), 0',
     ["dash-2013-name"]),
    ("the starters are not rewritten", "            src_starters[i], n = rewrite_dashes(s)\n",
     "            n = 0\n", ["dash-2014-starter"]),
    ("the en dash is not rewritten", r'REWRITTEN_DASHES = "\u2013\u2014"', r'REWRITTEN_DASHES = "\u2014"',
     ["dash-2013-instructions"]),
    ("knowledge read from the source is dropped", 'knowledge = o.get("knowledge") or fm.get("knowledge_sources")',
     'knowledge = o.get("knowledge")', ["knowledge-shown"]),
    ("knowledge in an override is dropped", 'knowledge = o.get("knowledge") or fm.get("knowledge_sources")',
     'knowledge = fm.get("knowledge_sources")', ["override-knowledge-shown"]),
    ("'None required' is shown as knowledge",
     'if one_line["knowledge"].lower().rstrip(".") in ("", "none required", "none"):',
     'if not one_line["knowledge"]:', ["knowledge-none-required"]),
    ("the page does not say where knowledge goes in AWS Quick", 'if a["knowledge"] and "AWS Quick" not in knowledge:',
     'if False:', ["knowledge-shown"]),
    ("front matter YAML cannot read stops the run", 'fm, how = front_matter_lines(text), "lines"',
     'fm, how = None, "lines"', ["front-matter-lines-read"]),
    ("front matter read by YAML is recorded as lines", 'fm, how = yaml.safe_load(text), "yaml"',
     'fm, how = yaml.safe_load(text), "lines"', ["front-matter-yaml-recorded"]),
    ("front matter lines skip a line they cannot read", "        if not m or m.group(1) in out:\n            return None\n",
     "        if not m:\n            continue\n", ["front-matter-lines-indented-stops"]),
    ("front matter lines take a key twice", "        if not m or m.group(1) in out:\n",
     "        if not m:\n", ["front-matter-lines-duplicate-key-stops"]),
    ("override starters are not used", '        if "starters" in o:\n            src_starters = list(o["starters"])\n',
     '        if False:\n            src_starters = list(o["starters"])\n', ["override-starters-used"]),
    ("an override starter may be over 100 characters", "len(x) > STARTER_LEN or ", "",
     ["override-starter-too-long-stops"]),
    ("an override starter may hold a backtick", ' or "`" in x:', ":", ["override-starter-backtick-stops"]),
    ("override fields are not used for a page without front matter", "    elif fields:\n", "    elif False:\n",
     ["override-fields-for-page-without-front-matter"]),
    ("a patch is not applied", '        fields[x["field"]] = fields[x["field"]].replace(x["old"], x["new"])\n',
     "        pass\n", ["override-patch-applied"]),
    ("a patch whose text is gone is skipped", "        if n != 1:\n", "        if n > 1:\n",
     ["override-patch-not-found-stops"]),
    ("a patch whose text is found twice is applied twice", "        if n != 1:\n", "        if n < 1:\n",
     ["override-patch-twice-stops"]),
    ("override terms are not applied", "            texts[i], n = rx.subn(new, x)\n",
     "            n = len(rx.findall(x))\n", ["override-terms-applied"]),
    ("an override term matches inside a word", r'        rx = re.compile(r"(?<![\w-])" + re.escape(old) + r"(?![\w-])")',
     r'        rx = re.compile(r"(?<![\w-])" + re.escape(old))', ["override-terms-applied"]),
    ("an unused override term is accepted", "        if not hits:\n", "        if False:\n",
     ["override-term-unused-stops"]),
    ("an excluded page is shipped", '        if "exclude" in o:\n', '        if False:\n', ["override-exclude-listed"]),
    ("excluded pages are not listed in WORKLIST.md", "    if excluded:\n", "    if False:\n", ["override-exclude-listed"]),
    ("an override for no page is accepted", "        if f.stem not in slugs:\n", "        if False:\n",
     ["override-unknown-page-stops"]),
    ("an unknown override key is accepted", "        if unknown:\n", "        if False:\n", ["override-unknown-key-stops"]),
    ("an override without a reason is accepted", '        if "why" not in o:\n', "        if False:\n",
     ["override-why-missing-stops"]),
    ("the README lists blocked agents too", "        if not r[\"blockers\"]:\n            by_domain[r[\"domain\"]].append(r)\n",
     "        by_domain[r[\"domain\"]].append(r)\n", ["numbers-readme-catalogue"]),
    ("the README list is not filled", '"catalogue": catalogue(records),', '"catalogue": "?",', ["numbers-readme-catalogue"]),
    ("agent_id in an override is not used", '        slug = o.get("agent_id", slug)\n', "", ["override-agent-id"]),
]


# ---------------------------------------------------------------- runner

def run_cases(generator_text, tmp, only=None):
    """Run the cases (all, or the named ones). Return (names that ran, name -> failure)."""
    ctx, ran, failed = Ctx(generator_text, tmp), [], {}
    for name, fn in CASES.items():
        if only is not None and name not in only:
            continue
        try:
            fn(ctx)
        except Fail as e:
            failed[name] = str(e)
        except Exception as e:                      # a case that cannot run has proved nothing
            failed[name] = f"{type(e).__name__}: {e}"
        ran.append(name)
    return ran, failed


def registry_problems(ran):
    problems = []
    for name in sorted(set(n for n in REGISTRY if REGISTRY.count(n) > 1)):
        problems.append(f"registry: {name!r} is written twice in REGISTRY")
    for name in sorted(set(DUPLICATE_CASES)):
        problems.append(f"registry: two cases are defined with the name {name!r}; the first never runs")
    for name in sorted(set(REGISTRY) - set(CASES)):
        problems.append(f"registry: {name!r} is in REGISTRY but no such case is defined")
    for name in sorted(set(CASES) - set(REGISTRY)):
        problems.append(f"registry: case {name!r} is defined but not written in REGISTRY")
    for name in sorted(set(REGISTRY) - set(ran)):
        if name in CASES:
            problems.append(f"registry: {name!r} did not run")
    return problems


def run_mutation(original, tmp, index, mutation):
    """Return (caught, line to print, problem or None) for one mutation."""
    name, old, new, catchers = mutation
    unknown = [c for c in catchers if c not in CASES]
    if unknown or not catchers:
        return False, f"  BROKEN      {name}", f"mutation {name!r}: names cases that do not exist: {unknown}"
    found = original.count(old)
    if found != 1 or old == new:
        return False, f"  STALE       {name}", (f"mutation {name!r}: its text is found {found} times in generate.py, "
                                                 f"it must be found exactly once (and must differ from its replacement)")
    _ran, failed = run_cases(original.replace(old, new), pathlib.Path(tmp) / f"mutation-{index:03d}", only=set(catchers))
    if failed:
        return True, f"  caught      {name}  (by {', '.join(sorted(failed))})", None
    return False, f"  NOT CAUGHT  {name}", (f"mutation {name!r}: generate.py without this rule still passes "
                                            f"{', '.join(catchers)}")


def main():
    started = time.time()
    original = GENERATOR.read_text(encoding="utf-8")
    problems, caught, ran = [], 0, []
    with tempfile.TemporaryDirectory(prefix="generate-selftest-") as tmp:
        tmp = pathlib.Path(tmp).resolve()
        ran, failed = run_cases(original, tmp / "cases")
        for name, message in failed.items():
            problems.append(f"case {name}: {message}")
        problems += registry_problems(ran)
        for name in sorted(set(n for m in MUTATIONS for n in [m[0]] if [x[0] for x in MUTATIONS].count(n) > 1)):
            problems.append(f"mutation {name!r} is written twice in MUTATIONS")
        print("Mutations:")
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
            results = list(pool.map(lambda im: run_mutation(original, tmp, im[0], im[1]), enumerate(MUTATIONS)))
        for ok, line, problem in results:
            print(line)
            caught += 1 if ok else 0
            if problem:
                problems.append(problem)
    if problems:
        print("Problems:")
        for p in problems:
            print("  " + p)
    ran_registered = len(set(ran) & set(REGISTRY))
    print(f"{time.time() - started:.1f} seconds")
    print(f"{ran_registered} of {len(set(REGISTRY))} registered cases ran, {caught} of {len(MUTATIONS)} mutations caught, "
          f"{len(problems)} problems")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
