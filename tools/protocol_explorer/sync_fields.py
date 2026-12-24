#!/usr/bin/env python3
"""Write data/fields.json, the explorer's reference of every field a Printer reports, from the spec's tables.

The field tables are the authority: the field registry and the capability flags of the status chapter, the
`print.push_status` envelope, and the status tables of the filament and camera chapters. A field that several
tables list keeps one row, from the table that specifies it; the other tables that list it are attached to
that row as "also described in". Descriptions are copied verbatim and converted to the small HTML subset the
explorer renders, with every link rewritten to work from the explorer, which sits beside the chapters, and
checked against the headings of its target.

data/bits.json, the hand-written bit decoders, is checked here too: each must name a field of the reference
and cite a section that exists.

Usage: sync_fields.py <spec-dir>
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "spec_lint"))
from lint_spec import SPLITTING_PIPE, blocks, slug  # noqa: E402

HEADING = re.compile(r"^(#{1,6}) (.+?)\s*$")
DELIMITER = re.compile(r"^\|[\s|:-]*-[\s|:-]*\|?$")

STATUS = "04-status-reporting.md"
FILAMENT = "06-filament.md"
FILES = "07-files-and-print-jobs.md"
CAMERA = "08-camera.md"
REGISTRY = "Field registry"
RESTATES = "Required fields"            # the registry's summary table restates fields specified below it
# Tables that specify fields, in the order the reference lists them: (chapter, heading, which field table
# under that heading counts from 0, path prefix). The envelope and the field registry's own subsections come
# first, in the spec's order.
SOURCES_AFTER_REGISTRY = [
    (STATUS, "Capability flags", 0, ""),
    (FILAMENT, "The `ams` object", 0, "ams."),
    (FILAMENT, "Units", 0, "ams.ams[]."),                     # the second table there is the manifest's
    (FILAMENT, "Drying zones", 1, "ams.ams[].zone_info[]."),  # first table is the topology zone entries
    (FILAMENT, "Trays (`ams.ams[].tray[]` and `vir_slot[]`)", 0, "ams.ams[].tray[]."),
    (CAMERA, "Advertising the camera in status", 0, "ipcam."),
    (CAMERA, "`streams` entries", 0, "ipcam.streams[]."),
    (CAMERA, "Camera AI modules (`xcam`)", 1, "xcam."),        # the first table there is the request's
    (CAMERA, "Additional detector names and status field shapes", 0, "xcam."),
]
# A table that names fields specified elsewhere. Its rows attach to those fields instead of adding rows.
ALSO = [
    (STATUS, RESTATES, 0, ""),
    (FILES, "Storage state in `print.push_status`", 0, ""),
    (FILES, "Job status in `print.push_status`", 0, ""),
    (CAMERA, "Camera orientation", 0, "ipcam."),
]
# The tray fields are also the fields of every external slot.
ALIAS = {"ams.ams[].tray[].": "vir_slot[]."}
# Tables that give the meaning of each value of one field: (chapter, heading, first header cell, field).
VALUES = [
    (STATUS, "Print state machine", "`gcode_state`", "gcode_state"),
    (STATUS, "Stage fields", "Id", "stg_cur"),
    (STATUS, "Filament change progress", "`sub`", "ams_status"),
    (CAMERA, "`streams` entries", "`mode`", "ipcam.streams[].mode"),
]


class Chapter:
    """One Markdown file of the spec: its title, and each heading with its anchor, its prose lines and its JSON
    blocks, each as (line number, value)."""

    def __init__(self, path: pathlib.Path):
        self.file, self.num = path.name, path.name[:2]
        fenced, prose, _, _ = blocks(path.read_text(encoding="utf-8"))
        self.sections, seen = [], {}
        for no, line in prose:
            m = HEADING.match(line)
            if m:
                base = slug(m.group(2))
                count = seen.get(base, 0)
                seen[base] = count + 1
                self.sections.append({"level": len(m.group(1)), "title": m.group(2), "line": no,
                                      "anchor": base if count == 0 else f"{base}-{count}", "lines": [], "json": []})
            elif self.sections:
                self.sections[-1]["lines"].append((no, line))
        for lang, no, body in fenced:
            owner = [s for s in self.sections if s["line"] < no]
            if lang == "json" and owner:
                owner[-1]["json"].append((no, json.loads(body)))
        self.title = next(s["title"] for s in self.sections if s["level"] == 1)
        self.anchors = {s["anchor"] for s in self.sections}

    def section(self, title: str) -> dict:
        found = [s for s in self.sections if s["title"] == title]
        if len(found) != 1:
            raise SystemExit(f"{self.file}: expected one heading '{title}', found {len(found)}")
        return found[0]

    def subsections(self, title: str) -> list:
        """The headings one level below the given one, up to the next heading at its level or above."""
        top = self.section(title)
        start = self.sections.index(top)
        out = []
        for s in self.sections[start + 1:]:
            if s["level"] <= top["level"]:
                break
            if s["level"] == top["level"] + 1:
                out.append(s)
        return out


class Spec:
    def __init__(self, root: pathlib.Path):
        self.root = root
        self.chapters = {p.name: Chapter(p) for p in sorted(root.glob("*.md"))}

    def __getitem__(self, name: str) -> Chapter:
        return self.chapters[name]

    def href(self, target: str, chapter: Chapter) -> str:
        """A link target of the given chapter, as it works from the explorer, which sits beside the chapters."""
        if re.match(r"^(?:https?|mailto):", target):
            return target
        name, _, anchor = target.partition("#")
        doc = self.chapters.get(name or chapter.file)
        if doc is None:
            raise SystemExit(f"{chapter.file}: link to {target}: no such file in the spec folder")
        if anchor and anchor not in doc.anchors:
            raise SystemExit(f"{chapter.file}: link to {target}: no such heading in {doc.file}")
        return doc.file + ("#" + anchor if anchor else "")

    def check_anchor(self, ref: str, where: str) -> None:
        name, _, anchor = ref.partition("#")
        doc = self.chapters.get(name)
        if doc is None or (anchor and anchor not in doc.anchors):
            raise SystemExit(f"{where}: {ref} does not resolve to a heading of the spec")

    def section_label(self, chapter: Chapter, section: dict) -> str:
        """The name of a section as the explorer shows it, like 'Filament system (06), Units'."""
        return f"{chapter.title} ({chapter.num}), {section['title'].replace('`', '')}"


def inline(md: str, spec: Spec, chapter: Chapter) -> str:
    """Markdown of one line to the explorer's HTML subset: code spans, strong and emphasis, and links."""
    codes, links = [], []

    def keep_code(m):
        codes.append(m.group(1))
        return f"\x01{len(codes) - 1}\x01"

    def keep_link(m):
        links.append((m.group(1), spec.href(m.group(2), chapter)))
        return f"\x02{len(links) - 1}\x02"

    def words(text: str) -> str:
        out = html.escape(text, quote=False)
        out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
        return re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])", r"<em>\1</em>", out)

    text = re.sub(r"`([^`]+)`", keep_code, md.strip())
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", keep_link, text)
    out = words(text)
    out = re.sub("\x02(\\d+)\x02", lambda m: '<a href="{1}">{0}</a>'.format(
        words(links[int(m.group(1))][0]), html.escape(links[int(m.group(1))][1])), out)
    return re.sub("\x01(\\d+)\x01", lambda m: "<code>" + html.escape(codes[int(m.group(1))], quote=False) + "</code>", out)


def tables(section: dict) -> list:
    """Every table in a section's own prose, as (header cells, rows of cells), cells still in Markdown."""
    runs, run, last = [], [], None
    for no, line in section["lines"]:
        if line.startswith("|") and (not run or no == last + 1):
            run.append(line)
        else:
            if run:
                runs.append(run)
            run = [line] if line.startswith("|") else []
        last = no
    if run:
        runs.append(run)
    out = []
    for lines in runs:
        if len(lines) < 2 or not DELIMITER.match(lines[1].strip()):
            continue
        cells = [[c.strip().replace("\\|", "|") for c in SPLITTING_PIPE.split(row.strip())[1:-1]] for row in lines]
        out.append((cells[0], cells[2:]))
    return out


def field_tables(section: dict) -> list:
    return [t for t in tables(section) if t[0][0] in ("Field", "Flag")]


def names_in(cell: str):
    """The field names of a table's first cell when it is a list of code spans, otherwise None."""
    spans = re.findall(r"`([^`]+)`", cell)
    return spans if spans and not re.sub(r"`[^`]+`", "", cell).replace(",", "").strip() else None


def expand(names: list, prefix: str, parents: dict) -> list:
    """Full paths. A name whose first segment is the last segment of a field earlier in the same table, such
    as `info[].temp` after `device.extruder.info`, is relative to that field."""
    out = []
    for name in names:
        head = re.match(r"[A-Za-z_0-9]+", name).group(0)
        full = prefix + name
        if not prefix and head in parents and head != name:
            full = parents[head] + name[len(head):]
        out.append(full)
        if "[" not in full:
            parents.setdefault(full.rsplit(".", 1)[-1], full)
    return out


def column(header: list, *names: str):
    for i, h in enumerate(header):
        if h.lower() in names:
            return i
    return None


def requirement(cell: str) -> str:
    """The Required column reduced to a filter key: yes, print, should, cond or no; '' when the table has none."""
    word = cell.replace("*", "").strip().lower()
    for key, starts in (("yes", "yes"), ("print", "print"), ("should", "should"), ("cond", "required"), ("no", "no"), ("no", "optional")):
        if word.startswith(starts):
            return key
    return "cond" if word else ""


def rows_of(spec: Spec, chapter: Chapter, section: dict, index: int, prefix: str):
    """Each row of the index-th field table of a section, as a dict with full names and HTML cells."""
    found = field_tables(section)
    if len(found) <= index:
        raise SystemExit(f"{chapter.file}: '{section['title']}' has no field table {index}")
    header, rows = found[index]
    c_type = column(header, "type")
    c_req = column(header, "required")
    c_desc = column(header, "description", "what it says about the printer", "meaning")
    c_default = column(header, "default")
    parents = {}
    for cells in rows:
        names = names_in(cells[0])
        full = expand(names, prefix, parents) if names else [cells[0].replace("`", "")]
        desc = inline(cells[c_desc], spec, chapter) if c_desc is not None else ""
        if c_default is not None:
            desc = f"Default {inline(cells[c_default], spec, chapter)}. {desc}"
        yield {
            "names": full,
            "label": None if names else inline(cells[0], spec, chapter),
            "type": inline(cells[c_type], spec, chapter) if c_type is not None else "",
            "req": requirement(cells[c_req]) if c_req is not None else "",
            "reqHtml": inline(cells[c_req], spec, chapter) if c_req is not None else "",
            "html": desc,
        }


def opening(section: dict, index: int = 0) -> list:
    """The paragraphs that lead into the index-th field table of a section, those after the table or list before
    it, each joined into one line."""
    paras, para, seen = [], [], 0
    for _, line in section["lines"]:
        if line.startswith(("| Field", "| Flag")):
            if seen == index:
                break
            seen += 1
        if line.startswith(("|", "- ", "<")) or re.match(r"^\d+\. ", line):
            paras, para = [], []
        elif line.strip():
            para.append(line.strip())
        elif para:
            paras.append(" ".join(para))
            para = []
    return paras + ([" ".join(para)] if para else [])


def group_of(spec: Spec, chapter: Chapter, section: dict, index: int = 0) -> dict:
    """A group is named by its heading, without code marks and without a closing parenthesis such as
    "(`xcam`)", which the section link keeps. Its intro is the text that leads into its table."""
    name = re.sub(r" \([^()]*\)$", "", section["title"].replace("`", ""))
    return {"name": name, "chapter": chapter.num,
            "section": spec.section_label(chapter, section), "anchor": f"{chapter.file}#{section['anchor']}",
            "intro": [inline(p, spec, chapter) for p in opening(section, index)], "line": section["line"]}


def value_table(spec: Spec, chapter: Chapter, section: dict, first: str) -> dict:
    found = [t for t in tables(section) if t[0][0] == first]
    if len(found) != 1:
        raise SystemExit(f"{chapter.file}: '{section['title']}' has no table headed '{first}'")
    header, rows = found[0]
    if header.count(header[0]) > 1:                                       # a wide table of id, label pairs
        width = header.index(header[0], 1)
        rows = sorted((r[i:i + width] for r in rows for i in range(0, len(r), width) if r[i]), key=lambda r: int(r[0]))
        header = header[:width]
    return {"section": spec.section_label(chapter, section), "anchor": f"{chapter.file}#{section['anchor']}",
            "head": [inline(c, spec, chapter) for c in header],
            "rows": [[inline(c, spec, chapter) for c in r] for r in rows]}


def main() -> None:
    spec = Spec(pathlib.Path(sys.argv[1]))
    status = spec[STATUS]
    sources = [(STATUS, "`print.push_status`", 0, "")]
    sources += [(STATUS, s["title"], 0, "") for s in status.subsections(REGISTRY) if s["title"] != RESTATES]
    sources += SOURCES_AFTER_REGISTRY

    items, by_name, groups, warnings = [], {}, [], []
    for file, title, index, prefix in sources:
        chapter = spec[file]
        section = chapter.section(title)
        group = group_of(spec, chapter, section, index)
        groups.append(group)
        for row in rows_of(spec, chapter, section, index, prefix):
            known = [by_name[n] for n in row["names"] if n in by_name]
            if known:
                if len(known) != len(row["names"]) or any(k is not known[0] for k in known):
                    raise SystemExit(f"{file}: row {row['names']} only partly matches fields listed before it")
                known[0]["also"].append({"group": group["name"], **{k: group[k] for k in ("section", "anchor")},
                                         **{k: row[k] for k in ("type", "reqHtml", "html")}})
                continue
            item = {"name": row["names"][0], "names": row["names"], "label": row["label"],
                    "alias": [ALIAS[prefix] + n[len(prefix):] for n in row["names"]] if prefix in ALIAS else [],
                    "type": row["type"], "req": row["req"], "reqHtml": row["reqHtml"], "html": row["html"],
                    "group": group["name"], "section": group["section"], "anchor": group["anchor"], "also": []}
            for n in row["names"]:
                by_name[n] = item
            items.append(item)

    for file, title, index, prefix in ALSO:
        chapter = spec[file]
        section = chapter.section(title)
        group = group_of(spec, chapter, section, index)
        groups.append(group)
        for row in rows_of(spec, chapter, section, index, prefix):
            for n in row["names"]:
                # A name for a whole object, such as `device.extruder`, stands for the fields directly in it.
                exact = n in by_name
                targets = [by_name[n]] if exact else [
                    i for i in items if any(re.fullmatch(re.escape(n) + r"\.[^.]+", m) for m in i["names"])]
                if not targets:
                    raise SystemExit(f"{file}: '{title}' names {n}, which no field table specifies")
                for item in targets:
                    if any(a["anchor"] == group["anchor"] for a in item["also"]):
                        continue
                    item["also"].append({"group": group["name"], **{k: group[k] for k in ("section", "anchor")},
                                         **{k: row[k] for k in ("type", "reqHtml", "html")}})
                    if not exact:
                        continue
                    if row["req"] and item["req"] and row["req"] != item["req"]:
                        warnings.append(f"{n}: Required is '{row['req']}' in {group['section']} but '{item['req']}' in {item['section']}")
                    if row["type"] and row["type"] != item["type"]:
                        warnings.append(f"{n}: type is '{row['type']}' in {group['section']} but '{item['type']}' in {item['section']}")

    for file, title, first, name in VALUES:
        chapter = spec[file]
        if name not in by_name:
            raise SystemExit(f"value table for {name}: no such field")
        by_name[name]["values"] = value_table(spec, chapter, chapter.section(title), first)

    for item in items:
        item["groups"] = [item["group"]] + [a["group"] for a in item["also"] if a["group"] != item["group"]]
    used = {g for item in items for g in item["groups"]}
    groups = sorted((g for g in groups if g["name"] in used), key=lambda g: (g["chapter"], g.pop("line")))

    bits_path = ROOT / "data" / "bits.json"
    bits = json.loads(bits_path.read_text(encoding="utf-8")) if bits_path.exists() else {}
    for field, decoders in bits.items():
        if field not in by_name or by_name[field]["name"] != field:
            raise SystemExit(f"bits.json: {field} is not the name of a field row")
        for d in decoders:
            spec.check_anchor(d["anchor"], f"bits.json {field}")

    chapters = [{"num": spec[f].num, "title": spec[f].title, "file": f} for f in (STATUS, FILAMENT, FILES, CAMERA)]
    registry = status.section(REGISTRY)
    legend = [inline(line[2:], spec, status) for _, line in registry["lines"] if line.startswith("- **")]
    paras = [line.strip() for _, line in registry["lines"] if line.strip() and not line.startswith("- ")]
    out = {"chapters": chapters, "registry": {"intro": [inline(p, spec, status) for p in paras],
                                              "required": legend, "anchor": f"{STATUS}#{registry['anchor']}"},
           "groups": groups, "items": items}
    path = ROOT / "data" / "fields.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for w in warnings:
        print("note: " + w, file=sys.stderr)
    counts = {}
    for item in items:
        counts[item["group"]] = counts.get(item["group"], 0) + 1
    print(f"synced {len(items)} fields in {len(counts)} groups: " + ", ".join(f"{g} {n}" for g, n in counts.items()))


if __name__ == "__main__":
    main()
