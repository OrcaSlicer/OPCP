#!/usr/bin/env python3
"""Copy level, sender and gate of every command from the spec's command summary into data/commands.json.

The summary table of 05-commands.md is the authority; this keeps the explorer's catalogue in step with it.
Usage: sync_commands.py <spec-dir>
"""
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
ROW = re.compile(r"\| \[`([^`]+)`\]\(#([^)]+)\) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| (.*) \|\s*$")
LEVELS = {"2": "2 · Connected", "3": "3 · Controllable", "4": "4 · Printable",
          "5": "5 · Multi-material", "6": "6 · Camera", "7": "7 · Cloud"}
SENDS = {"Yes": "yes", "Gated": "gated", "Other": "other", "No": "no", "consumes": "receives"}


def to_html(cell: str) -> str:
    """Summary-cell markdown to the small HTML subset the explorer renders."""
    cell = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cell)          # links: keep the text
    out = html.escape(cell.strip(), quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", out)
    return out


RESTATES = re.compile(r"^(?:Gated|Not gated|Outside the levels|Level \d)\b.*?\.(?=\s+[A-Z<]|$)\s*")


def tidy(note: str) -> str:
    """Drop a leading sentence that restates the level or the gate; the summary's own columns carry those."""
    return RESTATES.sub("", note)


def main() -> None:
    spec = pathlib.Path(sys.argv[1])
    rows = {}
    for line in (spec / "05-commands.md").read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m:
            name, anchor, level, direction, slicer, schema, gate = (g.strip() for g in m.groups())
            rows[name] = (anchor, level, slicer, gate)
    path = ROOT / "data" / "commands.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [c["name"] for c in data["items"] if c["name"] not in rows]
    extra = sorted(set(rows) - {c["name"] for c in data["items"]})
    if missing or extra:
        raise SystemExit(f"catalogue and summary differ: not in summary {missing}, not in catalogue {extra}")
    for c in data["items"]:
        anchor, level, slicer, gate = rows[c["name"]]
        num = level[0] if level[0].isdigit() else ""
        c["level"] = num
        c["levelName"] = LEVELS.get(num, "Outside the levels") + (" (optional)" if "optional" in level else "")
        c["sends"] = SENDS[slicer]
        note = ""
        if gate.startswith("—"):                                   # "— (remark)": not gated, with a remark
            note, gate = gate[1:].strip(), ""
            if note.startswith("(") and note.endswith(")"):
                note = note[1:-1]
        c["gate"] = to_html(gate.replace(": — (", ": not gated ("))
        c["gateNote"] = to_html(note[:1].upper() + note[1:]) if note else ""
        c["notes"] = tidy(c.get("notes", ""))
        c["anchor"] = "05-commands.md#" + anchor
        c.pop("slicer", None)
    order = {name: i for i, name in enumerate(rows)}
    data["items"].sort(key=lambda c: order[c["name"]])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"synced {len(data['items'])} commands")


if __name__ == "__main__":
    main()
