#!/usr/bin/env python3
"""Copy level, direction and gate of every command from the spec's command summary into data/commands.json.

The summary table of 05-commands.md is the authority; this keeps the explorer's catalogue in step with it.
Usage: sync_commands.py <spec-dir>
"""
import json
import pathlib
import re
import sys

from sync_fields import Spec, inline

ROOT = pathlib.Path(__file__).resolve().parent
CHAPTER = "05-commands.md"
ROW = re.compile(r"\| \[`([^`]+)`\]\(#([^)]+)\) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| (.*) \|\s*$")
LEVELS = {"2": "2 · Connected", "3": "3 · Controllable", "4": "4 · Printable",
          "5": "5 · Multi-material", "6": "6 · Camera"}
DIRECTIONS = {"C→P": "Client → Printer", "P→C": "Printer → Client"}


RESTATES = re.compile(r"^(?:Gated|Not gated|Outside the levels|Level \d)\b.*?\.(?=\s+[A-Z<]|$)\s*")


def tidy(note: str) -> str:
    """Drop a leading sentence that restates the level or the gate; the summary's own columns carry those."""
    return RESTATES.sub("", note)


def main() -> None:
    spec = Spec(pathlib.Path(sys.argv[1]))
    chapter = spec[CHAPTER]
    rows = {}
    for line in (pathlib.Path(sys.argv[1]) / CHAPTER).read_text(encoding="utf-8").splitlines():
        m = ROW.match(line)
        if m:
            name, anchor, level, direction, schema, gate = (g.strip() for g in m.groups())
            if direction not in DIRECTIONS:
                raise SystemExit(f"{CHAPTER}: {name} has the direction '{direction}', which this script does not know")
            rows[name] = (anchor, level, DIRECTIONS[direction], gate)
    path = ROOT / "data" / "commands.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [c["name"] for c in data["items"] if c["name"] not in rows]
    extra = sorted(set(rows) - {c["name"] for c in data["items"]})
    if missing or extra:
        raise SystemExit(f"catalogue and summary differ: not in summary {missing}, not in catalogue {extra}")
    for c in data["items"]:
        anchor, level, c["dir"], gate = rows[c["name"]]
        num = level[0] if level[0].isdigit() else ""
        c["level"] = num
        c["levelName"] = LEVELS.get(num, "Outside the levels") + (" (optional)" if "optional" in level else "")
        note = ""
        if gate.startswith("—"):                                   # "— (remark)": not gated, with a remark
            note, gate = gate[1:].strip(), ""
            if note.startswith("(") and note.endswith(")"):
                note = note[1:-1]
        c["gate"] = inline(gate, spec, chapter)
        c["gateNote"] = inline(note[:1].upper() + note[1:], spec, chapter) if note else ""
        c["notes"] = tidy(c.get("notes", ""))
        c["anchor"] = f"{CHAPTER}#{anchor}"
    order = {name: i for i, name in enumerate(rows)}
    data["items"].sort(key=lambda c: order[c["name"]])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"synced {len(data['items'])} commands")


if __name__ == "__main__":
    main()
