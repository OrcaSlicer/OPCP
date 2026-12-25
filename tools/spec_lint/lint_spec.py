#!/usr/bin/env python3
"""Mechanical checks for the OPCP specification's Markdown files.

  lint_spec.py DIR [--also FILE ...] [--mermaid]

DIR is the specification folder. Its Markdown files are checked for heading structure, JSON examples,
links and anchors, banned wording, leftover secrets, and names of implementations, which belong in
their own repositories.

The roles of the protocol are Client and Printer. `Slicer` as the name of a role is reported wherever it
stands in the Markdown files and the web pages (*.html) of DIR, examples and diagrams included. Lower-case
`slicer`, one kind of program that can be a Client, and `OrcaSlicer` are other words to this check.

The folder stands alone, and the lint is not a Markdown parser. It therefore allows a small set of forms
that it reads exactly as a renderer of CommonMark or of GitHub Flavored Markdown does, and reports
everything else that could carry a link or hide one.

Links. A chapter may use an inline link or image, written on one line as `[text](target)` or
`[text](target "title")`, and an autolink to a web or mail address. The target is a web address (http,
https, mailto), or the name of a file directly in the folder, an anchor, or both. Reported: any other
scheme, a path, an escape or entity in a target, a backtick or a parenthesis in a target or a title, a link
that does not end on the line of its `](`, a reference-style definition or a footnote (`]:`), a click
directive in a `mermaid` diagram, and any `../` outside code and outside an address of another host. A bare
ftp:// or xmpp: address is reported too, because GitHub links it; that holds inside the text or title of a
link as well, which the lint cannot tell from text that only looks like one. A mail autolink can only name
an example.com address, because any other address is reported as leftover private data.

Code. Only a fenced block and a code span are code. A fenced block opens and closes on a line of its own,
indented by at most three spaces, outside block quotes and not on the line of a list marker; the closing
fence and every line between have the opening fence's indentation. Words may follow the opening fence, the
first of them the language, without a backtick after a backtick fence. A code span opens and closes on one
line. A backtick that is not part of a code span is reported: one that is escaped, or that follows a bare
web address without a space between them. In a table a code span may not hold an unescaped `|`, because the
table splits the cell there.

Raw HTML. Running text may use <details>, <summary>, <code> and <br>, without attributes; a line break is
spelled `<br>`, `<br/>` or `<br />`, the spellings that a renderer reads as a tag. A line may start with a
tag only in a collapsible block, written at the left margin and outside lists and quotes: a line
`<details>`, a line `<summary>text</summary>`, a blank line, the content, a blank line, and a line
`</details>`. The text of a summary may use <code> and <br>. From a tag line to the next blank line nothing
else may stand, because a renderer reads those lines as HTML, where neither a backtick nor a fence makes
code and no Markdown is read; such a line gets that one report, and the wording and secret checks.

Characters. Tabs, other control characters, invisible format characters, a byte order mark among them, and
spaces other than the plain space are reported, because renderers split lines, measure indentation and read
such characters differently. A file may end its lines with a line feed or with a carriage return and a line
feed.

Each --also FILE is a Markdown file outside DIR that links into it: the folder index, the testing document,
the conformance checklist, the requirements file. It gets the same checks, with two exceptions: the names of
implementations and of roles are not checked, and its links may point anywhere. The target must exist on
disk, and an anchor must exist whenever the target is a Markdown file. The rules for the form of links,
code, raw HTML and characters are the same.

--mermaid also writes out/mermaid.html beside this script, a page that parses every Mermaid block with
the real parser; open it in a browser and read the result list.
"""
import json
import pathlib
import re
import sys
import unicodedata

BANNED = [r"\bTODO\b", r"\bTBD\b", r"\bFIXME\b", r"\bcurrently\b", r"\bplanned\b", r"\bin a future\b", r"\bPR #?\d+", r"\bcommit [0-9a-f]{7,}\b",
          r"/Users/", r"/private/tmp", r"\.go:\d+", r"\.cpp:\d+", r"durable object", r"\bD1\b", r"supabase", r"cloudflare", r"\bshard\b"]
# The address pattern must not start inside a longer dotted number: "01.10.00.00" is a firmware version.
SECRET = [r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}", r"sb_publishable_[A-Za-z0-9_-]{10,}", r"oconn_[0-9a-f]{64}",
          r"(?<![\d.])(?:10|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b", r"[A-Za-z0-9._%+-]+@(?!example\.)[A-Za-z0-9.-]+\.[a-z]{2,}"]
# The specification holds only the protocol: how one implementation behaves belongs in that implementation's
# repository, so its name may appear in the specification folder only where a file allows it below. Case-sensitive, so wire values that
# carry the name in lower case, such as the `orcasonar` module, are not reported.
IMPLEMENTATIONS = [r"\bOrcaSonar\b", r"\bOrcaSlicer\b", r"\bOrcaCloud\b", r"\bReference implementation\b"]
# The client role is called Client, because a slicer is only one of the programs that can have it: a rule on "the
# Slicer" would leave out a web page, a relay or a test tool. Case-sensitive, so the kind of program can be named.
ROLE_NAME = re.compile(r"\bSlicers?\b")
# Text that the wording, secret, implementation and role checks accept in one named file, each with the reason.
ALLOW = {
    "01-discovery.md": {
        "OrcaSlicer": "OrcaSlicer's printer profiles are the registry of model_id values both sides share",
    },
    "06-filament.md": {
        "OrcaSlicer": "OrcaSlicer's filament presets are the registry of filament ids both sides share",
    },
    "glossary.md": {
        "OrcaSlicer filament preset": "OrcaSlicer's filament presets are the registry of filament ids both sides share",
    },
}


def slug(title: str) -> str:
    s = re.sub(r"`", "", title.strip().lower())
    s = re.sub(r"[^\w\- ]", "", s, flags=re.UNICODE)
    return s.replace(" ", "-")


def reviewed(name: str, text: str) -> str:
    """The text of the named file without the stretches that ALLOW accepts there."""
    for allowed in ALLOW.get(name, {}):
        text = text.replace(allowed, "")
    return text


def role_names(name: str, text: str) -> list:
    """A problem for every place where a file of the specification folder uses Slicer as the name of a role. Each
    quotes the words around it, because a built page holds its data on lines of many thousand characters."""
    return [f"{name}:{no}: names a role that the protocol does not have; the roles are Client and Printer: "
            f"{line[max(0, hit.start() - 50):hit.end() + 50].strip()}"
            for no, line in enumerate((reviewed(name, row) for row in text.split("\n")), 1)
            for hit in ROLE_NAME.finditer(line)]


def secrets(text: str) -> list:
    """Every substring of text that looks like a real token, private address or email."""
    return [hit.group(0) for pat in SECRET for hit in re.finditer(pat, text)]


# The lint is not a Markdown parser. It allows forms that it reads exactly as a renderer does and rejects
# every other construct that could carry a link or hide one, so that no destination escapes the checks.
# The patterns name the plain space and ASCII letters themselves: other spaces are reported as characters,
# and a letter that only resembles an ASCII one is not that letter to a renderer.

# A fenced block opens on a line of its own, indented by at most three spaces. Words may follow the fence, the
# first of them the language; after a backtick fence they hold no backtick. Its closing fence and every line
# between have the same indentation, so that a fence inside a list item cannot end where the lint does not
# see it.
FENCE = re.compile(r"^( {0,3})(?:(```+)([^`]*)|(~~~+)(.*))$")
# What may precede a block inside a block quote or a list item.
MARKERS = r"(?:[ \t]*(?:>|[-*+]|[0-9]{1,9}[.)])(?:[ \t]+\[[ xX]\])?)*[ \t]*"
# A line that a renderer may read as a fence although it is not in the form above.
FENCE_LIKE = re.compile("^" + MARKERS + "(?:```|~~~)")
# A line that a renderer may read as the start of an HTML block.
HTML_LINE = re.compile("^" + MARKERS + r"<(?:[!?]|/?[A-Za-z][A-Za-z0-9-]*(?:[ \t/>]|$))")
# The only lines an HTML block may hold. It runs from the first of them to the next blank line.
HTML_BLOCK_LINE = re.compile(r"^(?:</?details>|<summary>(?:[^<>`]|</?code>|<br ?/?>)*</summary>) *$", re.I | re.A)
# The delimiter row of a table, or a line that looks like one.
TABLE_DELIMITER = re.compile("^" + MARKERS + r"[|: -]*-[|: -]*$")
# A pipe that splits a table cell: one that an odd number of backslashes does not escape.
SPLITTING_PIPE = re.compile(r"(?<!\\)(?:\\\\)*\|")

# What follows the `](` of an inline link or image: the destination, bare or in angle brackets, an optional
# title, and the closing parenthesis, all on one line. A renderer reads this stretch as it stands, so a
# backtick in it would not open a code span; none is allowed there.
LINK_TAIL = re.compile(r""" *(<[^<>`]*>|[^ ()<>`]*)(?: +(?:"[^"`]*"|'[^'`]*'|\([^()`]*\)))? *\)""")
# A web address written without brackets. GitHub links it and reads it up to the next space or `<`, so a
# backtick directly after it would not open a code span either. GitHub links none that follows a letter
# directly, and no `www.` that follows a digit.
BARE_ADDRESS = re.compile(r"(?<![A-Za-z])(?:https?://|ftp://)[^ <]*|(?<![A-Za-z0-9])www\.[^ <]*", re.I | re.A)
# Raw HTML. Running text may use the tags below, without attributes, and no other raw HTML.
HTML_TOKEN = re.compile(r"<[A-Za-z/!?][^>]*>?")
HTML_ALLOWED = re.compile(r"^<(?:/?(?:details|summary|code)|br ?/?)>$", re.I | re.A)
# An address or style attribute on a line of its own, where its tag was opened on an earlier line.
HTML_ATTRIBUTE = re.compile(r"\b(?:href|src|srcset|data|action|poster|cite|background|formaction|content|style)=", re.I | re.A)
# An autolink, as CommonMark defines it: <scheme:...> or <mail address>.
URI = r"[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\x00-\x20\x7f<>]*"
MAIL = (r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*")
AUTOLINK = re.compile("<(?:(" + URI + ")|" + MAIL + ")>")
WEB = re.compile(r"^(?:https?://|mailto:)", re.I | re.A)
# An address of another host, in which `../` is not a path of the repository.
WEB_ADDRESS = re.compile(r"(?:https?://|ftp://|mailto:|xmpp:|www\.)[^ )>\"']+", re.I | re.A)
# A bare address that GitHub links although its scheme is not one a link may use. It links one that follows
# a digit or a sign directly, but not one that follows a letter.
OTHER_BARE_ADDRESS = re.compile(r"(?<![A-Za-z])ftp://|(?<![A-Za-z0-9])xmpp:", re.I | re.A)
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# What a chapter may link to: a file name of its folder, an anchor, or both. No path, escape or entity.
LOCAL_TARGET = re.compile(r"^(?:[A-Za-z0-9._-]+)?(?:#[^\s#]+)?$")
PLAIN_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")
PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


def odd_characters(line: str) -> list:
    """The characters of a line that change how a renderer splits lines, measures indentation or tells a
    blank line: controls, invisible format characters, and every space other than the plain one."""
    return sorted({f"U+{ord(ch):04X}" for ch in line if ch != " " and unicodedata.category(ch) in ("Cc", "Cf", "Zs", "Zl", "Zp")})


def code_spans(line: str) -> list:
    """The (start, end) of every code span of one line, read as a renderer reads it: outside a span a
    backslash escapes the next character, an autolink or a bare web address is taken whole, and a run of
    backticks opens a span that the next run of the same length closes. A run that nothing closes is not a
    span."""
    spans, i, n = [], 0, len(line)
    while i < n:
        ch = line[i]
        if ch == "\\" and i + 1 < n and line[i + 1] in PUNCTUATION:
            i += 2
        elif ch == "<":
            m = AUTOLINK.match(line, i)
            i = m.end() if m else i + 1
        elif ch in "hHfFwW" and BARE_ADDRESS.match(line, i):
            i = BARE_ADDRESS.match(line, i).end()
        elif ch == "`":
            runs = [m.span() for m in re.finditer("`+", line[i:])]
            length = runs[0][1]
            close = next((start for start, end in runs[1:] if end - start == length), None)
            if close is None:
                i += length
            else:
                spans.append((i, i + close + length))
                i += close + length
        else:
            i += 1
    return spans


def without(line: str, spans) -> str:
    """The line with the given stretches cut out."""
    out, at = [], 0
    for start, end in spans:
        out.append(line[at:start])
        at = end
    return "".join(out) + line[at:]


def link_destinations(line: str, spans):
    """Return (destinations, problems) for one line of prose. A link written inside a code span is not a link."""
    found, problems = [], []
    for m in re.finditer(r"\]\(", line):
        if any(start <= m.start() < end for start, end in spans):
            continue
        tail = LINK_TAIL.match(line, m.end())
        if tail and tail.group(1):
            found.append(tail.group(1).strip("<>"))
        elif tail:
            problems.append("link destination is empty")
        elif line[m.end():].strip(" "):
            problems.append("link destination not allowed (write the link on one line, as [text](target) or [text](target \"title\"), "
                            "without a backtick or a parenthesis in the target or the title)")
        else:
            problems.append("link destination must start on the line of its `](`")
    found += [m.group(1) for m in AUTOLINK.finditer(without(line, spans)) if m.group(1)]
    return found, problems


def blocks(text: str):
    """Split a file into its fenced blocks, as (lang, first_line_no, body), and its other lines, the prose, as
    (line_no, text). Also return the numbers of the prose lines inside an HTML block, where a renderer reads
    no Markdown, and the problems found in the block structure as (line_no, message)."""
    lines = text.split("\n")
    prose, out, html, problems, in_html, i = [], [], set(), [], False, 0
    while i < len(lines):
        line, no = lines[i], i + 1
        blank = not line.strip(" ")
        if blank:
            in_html = False
        m = None if in_html else FENCE.match(line)
        if m:
            indent, fence, words = m.group(1), m.group(2) or m.group(4), (m.group(3) or m.group(5) or "").split()
            lang = words[0] if words else ""
            run = re.escape(fence[0]) + "{%d,}" % len(fence)
            closing, like_closing = re.compile("^" + indent + run + " *$"), re.compile(r"^[ \t]*" + run + r"[ \t]*$")
            body, i = [], i + 1
            while i < len(lines) and not closing.match(lines[i]):
                if like_closing.match(lines[i]):
                    problems.append((i + 1, "closing fence is not indented like its opening fence"))
                elif lines[i].strip(" ") and not lines[i].startswith(indent):
                    problems.append((i + 1, "line of an indented fenced block is indented less than its fence"))
                body.append(lines[i])
                i += 1
            if i == len(lines):
                problems.append((no, "fenced block is not closed"))
            out.append((lang.lower(), no + 1, "\n".join(body)))
            i += 1
            continue
        if in_html and not blank:
            html.add(no)
            if HTML_BLOCK_LINE.match(line):
                pass
            elif FENCE_LIKE.match(line):
                problems.append((no, "fenced block inside an HTML block (leave a blank line before it)"))
            else:
                problems.append((no, "inside an HTML block, which runs to the next blank line, only the tag lines of a "
                                     "collapsible block are allowed (leave a blank line before Markdown text)"))
        elif FENCE_LIKE.match(line):
            problems.append((no, "a fenced block must open on a line of its own, outside quotes and not on the line of a list "
                                 "marker, indented by at most three spaces, with no backtick after a backtick fence"))
        elif HTML_LINE.match(line):
            if HTML_BLOCK_LINE.match(line):
                in_html = True
                html.add(no)
            else:
                problems.append((no, "a line may start with a tag only as <details>, </details> or <summary>text</summary>, "
                                     "on a line of its own at the left margin, outside lists and quotes"))
        prose.append((no, line))
        i += 1
    return out, prose, html, problems


def table_lines(prose) -> set:
    """The numbers of the prose lines that may be rows of a table: every line of a run of non-blank lines
    that holds a delimiter row."""
    found, run, delimiter, last = set(), [], False, None
    for no, line in list(prose) + [(None, "")]:
        if not line.strip(" ") or (last is not None and no != last + 1):
            if delimiter:
                found.update(run)
            run, delimiter = [], False
        if line.strip(" "):
            run.append(no)
            delimiter = delimiter or bool(TABLE_DELIMITER.match(line))
        last = no
    return found


def markdown(prose, html) -> list:
    """The prose lines that a renderer reads as Markdown: those outside an HTML block."""
    return [(no, line) for no, line in prose if no not in html]


def headings(prose):
    """Return (anchors, problems) for the headings among the given lines of one file."""
    seen, ids, problems, h1, last = {}, set(), [], 0, 0
    for no, line in prose:
        m = re.match(r"^(#{1,6}) (.+?)\s*$", line)
        if not m:
            continue
        level, base = len(m.group(1)), slug(m.group(2))
        h1 += level == 1
        if last and level > last + 1:
            problems.append(f"{no}: heading level jumps from {last} to {level}")
        last = level
        n = seen.get(base, 0)
        seen[base] = n + 1
        ids.add(base if n == 0 else f"{base}-{n}")
    if h1 != 1:
        problems.append(f" {h1} H1 headings (want exactly 1)")
    return ids, problems


def check(root, also=()):
    """Lint the files of root and the files in also. Return (problems, fenced block count, mermaid blocks)."""
    root = pathlib.Path(root).resolve()
    chapters = sorted(root.glob("*.md"))
    linted = chapters + [pathlib.Path(p).resolve() for p in also]
    problems, mermaid, parsed, anchors = [], [], {}, {}

    for path in linted:
        text = path.read_text(encoding="utf-8")
        fenced, prose, html_lines, structure = blocks(text)
        parsed[path] = (fenced, prose, html_lines)
        anchors[path], found = headings(markdown(prose, html_lines))
        problems += [f"{path.name}:{p}" for p in found]
        lines = text.split("\n")
        problems += [f"{path.name}:{no}: {message}: {lines[no - 1].strip()[:80]}" for no, message in structure]
        for no, line in enumerate(lines, 1):
            if odd_characters(line):
                problems.append(f"{path.name}:{no}: control or unusual space character {', '.join(odd_characters(line))} "
                                "(use plain spaces and plain line ends)")

    for path in chapters + sorted(root.glob("*.html")):
        problems += role_names(path.name, path.read_text(encoding="utf-8"))

    def anchors_of(path):
        if path not in anchors:
            _, prose, html_lines, _ = blocks(path.read_text(encoding="utf-8"))
            anchors[path] = headings(markdown(prose, html_lines))[0]
        return anchors[path]

    for path in linted:
        name, in_folder = path.name, path.parent == root
        fenced, prose, html_lines = parsed[path]
        tables = table_lines(markdown(prose, html_lines))

        for lang, no, body in fenced:
            if lang == "json":
                try:
                    json.loads(body)
                except json.JSONDecodeError as exc:
                    # several JSON values in one block, one per line, are fine
                    try:
                        for row in filter(None, (r.strip() for r in body.splitlines())):
                            json.loads(row)
                    except json.JSONDecodeError:
                        problems.append(f"{name}:{no}: JSON example does not parse: {exc.msg} (line {exc.lineno})")
            elif lang == "mermaid":
                mermaid.append({"file": name, "line": no, "code": body})
                for offset, row in enumerate(body.splitlines()):
                    if re.match(r"\s*click\b", row):
                        problems.append(f"{name}:{no + offset}: click directive in a diagram (a diagram may not link): {row.strip()[:80]}")
            for hit in secrets(reviewed(name, body)):
                problems.append(f"{name}:{no}: looks like a real secret, address or email in an example: {hit[:24]}…")
        for no, line in prose:
            for pat in BANNED:
                if re.search(pat, reviewed(name, line), re.I):
                    problems.append(f"{name}:{no}: wording to review ({pat}): {line.strip()[:110]}")
            # Only the specification folder is held to the protocol; an implementation's own files that link
            # into it (its requirements, its checklist) name it by design. A web address names a repository or
            # host, not an implementation's behaviour.
            without_urls = re.sub(r"https?://\S+", "", reviewed(name, line)) if in_folder else ""
            for pat in IMPLEMENTATIONS:
                if re.search(pat, without_urls):
                    problems.append(f"{name}:{no}: names an implementation; the specification holds only the protocol: {line.strip()[:110]}")
            for hit in secrets(reviewed(name, line)):
                problems.append(f"{name}:{no}: looks like a real secret, address or email: {hit[:24]}…")
            if no in html_lines:
                continue  # a renderer reads no Markdown inside an HTML block
            spans = code_spans(line)
            clean = without(line, spans)
            if "`" in clean:
                problems.append(f"{name}:{no}: code span is not closed on its line, or a backtick is escaped or follows a web "
                                f"address without a space: {line.strip()[:80]}")
            if no in tables and any(SPLITTING_PIPE.search(line[start:end]) for start, end in spans):
                problems.append(f"{name}:{no}: code span in a table holds an unescaped | (the table splits the cell there; write \\|): {line.strip()[:80]}")
            for token in HTML_TOKEN.findall(clean):
                if not (HTML_ALLOWED.match(token) or AUTOLINK.fullmatch(token)):
                    problems.append(f"{name}:{no}: raw HTML is not allowed (only <details>, <summary>, <code> and <br>, without attributes): {token[:60]}")
            if HTML_ATTRIBUTE.search(clean):
                problems.append(f"{name}:{no}: raw HTML is not allowed (an attribute): {line.strip()[:80]}")
            if "]:" in line:
                problems.append(f"{name}:{no}: reference-style definition or footnote (use an inline link): {line.strip()[:80]}")
            destinations, found = link_destinations(line, spans)
            problems += [f"{name}:{no}: {problem}: {line.strip()[:80]}" for problem in found]
            left = False
            schemes = [target for target in destinations if not WEB.match(target) and SCHEME.match(target)]
            problems += [f"{name}:{no}: link scheme not allowed: {target[:60]}" for target in schemes]
            if not schemes and OTHER_BARE_ADDRESS.search(clean):
                problems.append(f"{name}:{no}: link scheme not allowed (GitHub links a bare ftp:// or xmpp: address; write it as code): {line.strip()[:80]}")
            for target in destinations:
                if WEB.match(target) or SCHEME.match(target):
                    continue
                file, _, frag = target.partition("#")
                if in_folder and not LOCAL_TARGET.match(target):
                    if file.startswith(("../", "/")) or file == ".." or ("/" in file and not file.startswith("./") and PLAIN_PATH.match(file)):
                        problems.append(f"{name}:{no}: link leaves the folder: {file}")
                        left = True
                    else:
                        problems.append(f"{name}:{no}: link destination not allowed (use a file name of this folder and an optional #anchor): {target[:60]}")
                    continue
                if not file:
                    dest = path
                elif in_folder and file == ".":
                    problems.append(f"{name}:{no}: link destination not allowed (use a file name of this folder and an optional #anchor): {target[:60]}")
                    continue
                else:
                    dest = (path.parent / file).resolve()
                    if not dest.exists():
                        problems.append(f"{name}:{no}: link to missing file {file}")
                        continue
                    # A chapter's target must be a file directly in the folder: not the parent, not a symlink out of it.
                    if in_folder and (not dest.is_file() or dest.parent != root):
                        problems.append(f"{name}:{no}: link leaves the folder: {file}")
                        left = True
                        continue
                if frag and dest.is_file() and dest.suffix == ".md" and frag not in anchors_of(dest):
                    problems.append(f"{name}:{no}: link to missing anchor {file or name}#{frag}")
            if in_folder and not left and "../" in WEB_ADDRESS.sub("", clean):
                problems.append(f"{name}:{no}: path leaves the folder: {line.strip()[:80]}")
            if re.search(r"\b(?:see|in) the [A-Za-z -]{3,40} chapter\b", line) and "](" not in line:
                problems.append(f"{name}:{no}: chapter reference without a link: {line.strip()[:110]}")

    return problems, sum(len(v[0]) for v in parsed.values()), mermaid


def write_mermaid_page(mermaid) -> pathlib.Path:
    out = pathlib.Path(__file__).resolve().parent / "out"
    out.mkdir(exist_ok=True)
    page = ("<!doctype html><meta charset='utf-8'><title>mermaid lint</title><pre id='out'>running</pre>"
            "<script src='https://cdnjs.cloudflare.com/ajax/libs/mermaid/10.9.1/mermaid.min.js'></script><script>\n"
            "const blocks = " + json.dumps(mermaid).replace("</", "<\\/") + ";\n"
            "(async () => { mermaid.initialize({startOnLoad: false}); const bad = [];\n"
            "for (const b of blocks) { try { await mermaid.parse(b.code); } catch (e) { bad.push(b.file + ':' + b.line + ': ' + String(e.message || e).split('\\n').slice(0, 4).join(' | ')); } }\n"
            "document.getElementById('out').textContent = 'MERMAID ' + blocks.length + ' blocks, ' + bad.length + ' errors\\n' + bad.join('\\n'); document.title = 'done'; })();\n"
            "</script>")
    (out / "mermaid.html").write_text(page, encoding="utf-8")
    return out / "mermaid.html"


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    want_mermaid = "--mermaid" in args
    args = [a for a in args if a != "--mermaid"]
    also = []
    if "--also" in args:
        at = args.index("--also")
        args, also = args[:at], args[at + 1:]
    if len(args) != 1:
        print(__doc__)
        return 2

    problems, fenced, mermaid = check(args[0], also)
    for p in problems:
        print(p)
    files = len(list(pathlib.Path(args[0]).glob("*.md"))) + len(also)
    print(f"-- {files} files, {fenced} fenced blocks, {len(mermaid)} mermaid, {len(problems)} problems")
    if want_mermaid:
        print(f"wrote {write_mermaid_page(mermaid)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
