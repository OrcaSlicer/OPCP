#!/usr/bin/env python3
"""Write data/checklist.json, the explorer's index of the levels, and data/ports.json, its table of the endpoints.

Both are copied from the spec, so the page restates neither: the index from the level tables of the conformance
chapter, each row a name with its links and whether the level needs it, and the endpoints and each level's one-line
summary from the README's tables.

Usage: sync_index.py <spec-dir>
"""
import html
import json
import pathlib
import re
import sys

from sync_fields import Spec, inline, slug, tables

DATA = pathlib.Path(__file__).resolve().parent / "data"
README = "README.md"
CONFORMANCE = "13-conformance.md"
LEVEL = re.compile(r"^Level (\d): (.+)$")
OUTSIDE = "Outside the levels"


def table_of(chapter, title: str, *header: str) -> list:
    """The rows of the one table under a heading, whose first header cells must be the given ones."""
    found = [rows for head, rows in tables(chapter.section(title)) if tuple(head[:len(header)]) == header]
    if len(found) != 1:
        raise SystemExit(f"{chapter.file}: '{title}' has no table headed {' | '.join(header)}")
    return found[0]


def plain(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def item(level: str, name: str, note: str) -> dict:
    return {"id": f"{level}-{slug(plain(name))}", "text": f'{name} <span class="note">{note}</span>'}


def main() -> None:
    spec = Spec(pathlib.Path(sys.argv[1]))
    readme, chapter = spec[README], spec[CONFORMANCE]

    adds = {row[0]: inline(row[2], spec, readme) for row in table_of(readme, "What a printer has to implement", "Level", "Name", "What it adds")}
    levels = []

    def level(key: str, title: str, blurb: str, items: list) -> dict:
        return {"id": key, "title": title, "blurb": blurb, "anchor": f"{CONFORMANCE}#{section['anchor']}",
                "section": spec.section_label(chapter, section), "items": items}

    for section in chapter.subsections("Levels"):
        m = LEVEL.match(section["title"])
        if m:
            num, name = m.groups()
            if num not in adds:
                raise SystemExit(f"{README}: the table of levels has no level {num}")
            key = slug(name)
            items = [item(key, inline(what, spec, chapter), f"{kind}, {inline(needed, spec, chapter)}")
                     for kind, what, needed in table_of(chapter, section["title"], "Kind", "Name", "Needed")]
            levels.append(level(key, f"{num} · {name}", plain(adds[num]) + ".", items))
        elif section["title"] == OUTSIDE:
            items = []
            for command, along, gate in table_of(chapter, OUTSIDE, "Command", "What goes with it", "Gate"):
                note = f"Command, with {inline(gate, spec, chapter)}" + ("" if along == "—" else f"; goes with it: {inline(along, spec, chapter)}")
                items.append(item("outside", inline(command, spec, chapter), note))
            levels.append(level("outside", OUTSIDE, "Commands that the protocol defines and no level requires.", items))
    if len(levels) != len(adds) + 1:
        raise SystemExit(f"{CONFORMANCE}: {len(levels) - 1} levels, but the README's table has {len(adds)}")
    ids = [i["id"] for lv in levels for i in lv["items"]]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{CONFORMANCE}: two rows of a level have the same name")

    title = "Ports and endpoints at a glance"
    (head, rows), = tables(readme.section(title))
    ports = {"cols": head, "rows": [[inline(c, spec, readme) for c in row] for row in rows]}

    for name, value in (("checklist", levels), ("ports", ports)):
        (DATA / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"synced {len(ids)} entries of {len(levels) - 1} levels and outside them, {len(rows)} endpoints")


if __name__ == "__main__":
    main()
