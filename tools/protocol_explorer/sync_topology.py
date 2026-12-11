#!/usr/bin/env python3
"""Write data/topology.json, the example printers of the explorer's Topology section, from the spec and its traces.

Every example is a printer the specification or a reference trace describes: its manifest topology and its
status are copied from the JSON blocks and trace steps named below, never written by hand. A diff is merged
into the snapshot before it the way a receiver merges it ([Full snapshots and diffs] in the status chapter),
so a state after a diff shows what a client holds. Where an example gives part of its manifest only in words,
the words are quoted and checked against the chapter, and only what they state is drawn. Each complete
topology's structure_hash is recomputed and must match. The terms of the filament chapter's slot identity table
and the rules listed below come with their links, every one checked against the headings it names.

Usage: sync_topology.py <spec-dir>
"""
import hashlib
import html
import json
import pathlib
import sys

from sync_fields import FILAMENT, STATUS, Spec, inline, tables

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent.parent
SLOT_GROUP = ("ams", "vir_slot", "structure_hash", "filament_state")
STATUS_KEYS = ("device",) + SLOT_GROUP


def md(file, heading, block, path=()):
    return {"md": (file, heading, block), "path": list(path)}


def trace(file, *steps, path=()):
    return {"trace": file, "steps": list(steps), "path": list(path)}


MANIFEST = ("info", "capabilities")
EXAMPLES = [
    {"id": "one-tool-spool", "title": "One tool, its spool loaded",
     "summary": [md(STATUS, "Example: full snapshot", 0)],
     "states": [{"manifest": md(STATUS, "Capability reporting (`info.get_capabilities`)", 1, MANIFEST),
                 "status": md(STATUS, "Example: full snapshot", 0, ("print",))}]},
    {"id": "one-tool-no-box", "title": "One tool, no box",
     "summary": [md(FILAMENT, "Example: single tool, no box", 0)],
     "states": [{"status": md(FILAMENT, "Example: single tool, no box", 0, ("print",)),
                 "stated": {"quote": "Its manifest's `material_units` is `[]`.",
                            "topology": {"material_units": []}}}]},
    {"id": "one-box", "title": "One tool, one 4-slot box",
     "summary": [md(FILAMENT, "Example: one 4-slot box", 0)],
     "states": [{"status": md(FILAMENT, "Example: one 4-slot box", 0, ("print",)),
                 "stated": {"quote": "One tool fed by box 0, which its manifest entry describes with `lane_count` 4 and `feeds` `[\"T0\"]`.",
                            "topology": {"tools": [{"id": "T0"}], "material_units": [{"ams_id": 0, "lane_count": 4, "feeds": ["T0"]}]}}}]},
    {"id": "two-tools", "title": "Two tools, a box on each",
     "summary": [md(FILAMENT, "Example: two tools, a box on each", 0), md(FILAMENT, "Example: two tools, a box on each", 1)],
     "states": [{"manifest": md(FILAMENT, "Example: two tools, a box on each", 0),
                 "status": md(FILAMENT, "Example: two tools, a box on each", 1, ("print",))}]},
    {"id": "toolchanger-lanes", "title": "Four tools, lanes to different tools",
     "summary": [md(FILAMENT, "Units", 0)],
     "states": [{"manifest": md(FILAMENT, "Units", 0, ("topology",)),
                 "stated": {"quote": "Its status lists the trays of each unit present under the same ids, nine for unit 1, and `vir_slot` one external slot per tool, `\"255\"` to `\"252\"`."}}]},
    {"id": "idex-unit", "title": "IDEX, a 6-lane unit on T0",
     "summary": [trace("golden/06_filament_slots.jsonl", 2), trace("golden/06_filament_slots.jsonl", 7)],
     "states": [{"manifest": trace("golden/06_filament_slots.jsonl", 2, path=MANIFEST),
                 "status": trace("golden/06_filament_slots.jsonl", 7, path=("print",))}]},
    {"id": "unit-unplugged", "title": "A unit unplugged",
     "summary": [],
     "states": [
         {"label": "Unit plugged in", "summary": [trace("golden/09_slot_group.jsonl", 1)],
          "status": trace("golden/09_slot_group.jsonl", 1, path=("print",)),
          "held": trace("golden/09_slot_group.jsonl", 4, path=("internal", "manifest_hash"))},
         {"label": "Unplugged, old manifest", "summary": [trace("golden/09_slot_group.jsonl", 2), trace("golden/09_slot_group.jsonl", 4)],
          "status": trace("golden/09_slot_group.jsonl", 1, 2, path=("print",)),
          "held": trace("golden/09_slot_group.jsonl", 4, path=("internal", "manifest_hash"))},
         {"label": "New manifest", "summary": [trace("golden/09_slot_group.jsonl", 6), trace("golden/09_slot_group.jsonl", 7)],
          "manifest": trace("golden/09_slot_group.jsonl", 6, path=MANIFEST),
          "status": trace("golden/09_slot_group.jsonl", 1, 2, path=("print",))}]},
    {"id": "switched-unit", "title": "Four tools, a unit behind a switch",
     "summary": ["A four-tool toolchanger whose unit 1 sits behind a switch that routes it to T1 or T3. The trace "
                 "refuses a mapping whose slot cannot reach the tool it names (step 2), a mapping that names no tool "
                 "for a slot that reaches several (step 4) and a load into a tool the slot cannot reach (step 6), and "
                 "accepts the load of unit 1 into T3 (step 10). It gives no status."],
     "states": [{"manifest": trace("negative/08_slot_tool_reach.jsonl", 1, path=MANIFEST)}]},
    {"id": "sixteen-tools", "title": "16 tools: tool 0 alone",
     "summary": ["A toolchanger with 16 tools reports as a single-tool Printer: status carries tool 0 alone, one "
                 "vir_slot entry and only units 0 and 2, whose lanes reach T0; unit 1 feeds T5 alone and is left "
                 "out. Its manifest still lists every tool and unit, with support_tool_select false."],
     "states": [
         {"label": "Unit 2 routed to T0", "manifest": trace("negative/09_more_than_15_tools.jsonl", 1, path=MANIFEST),
          "status": trace("negative/09_more_than_15_tools.jsonl", 2, path=("print",))},
         {"label": "Unit 2 routed to T15", "summary": [trace("negative/09_more_than_15_tools.jsonl", 16, path=("internal", "note"))],
          "manifest": trace("negative/09_more_than_15_tools.jsonl", 1, path=MANIFEST),
          "status": trace("negative/09_more_than_15_tools.jsonl", 2, 15, path=("print",))}]},
]

# The rules a reader needs to read a drawing, each with the sections that state it.
RULES = [
    ("Every slot is addressed as <code>(ams_id, slot_id)</code>. A box has an <code>ams_id</code> from 0 to 239, "
     "unique on the Printer and kept for the unit, and its slots are <code>slot_id</code> 0 to <code>lane_count</code> − 1, at most 63.",
     ["06-filament.md#slot-identity"]),
    ("Tool <em>n</em>'s external slot, its spool holder, is <code>(255 − n, 0)</code>: 255 for tool 0 down to 241 for tool 14; "
     "<code>ams_id</code> 240 stays unused. In status it is the <code>vir_slot</code> entry whose <code>id</code> is the string "
     "<code>\"255\"</code>, <code>\"254\"</code>, …, one entry per tool.",
     ["06-filament.md#slot-identity", "06-filament.md#external-slots-vir_slot"]),
    ("A Printer reports at most 15 tools, numbered 0 to <em>n</em> − 1, and at most 64 box slots in all; a unit has 1 to 64 lanes.",
     ["04-status-reporting.md#tool-status", "06-filament.md#slot-identity"]),
    ("Each tool's <code>snow</code> (loaded now), <code>star</code> (being loaded) and <code>spre</code> (loaded before) pack a slot as "
     "<code>(ams_id &lt;&lt; 8) | slot_id</code>. None, or unknown, is <code>((255 − n) &lt;&lt; 8) | 0xFF</code>: 65535 for tool 0, 65279 for tool 1.",
     ["06-filament.md#active-slot", "04-status-reporting.md#tool-status"]),
    ("A box slot reaches the tool of its lane's <code>lane_feeds</code> entry or, when the unit has no <code>lane_feeds</code>, every tool "
     "in <code>feeds</code>. An external slot reaches its own tool only. A unit behind a switch reports the tool it is routed to now as <code>tool_now</code>.",
     ["06-filament.md#units"]),
    ("A unit or tray listed in status is present now; no bit mask lists units or slots. Every unit in <code>ams.ams[]</code> has a "
     "manifest entry with the same <code>ams_id</code>, and a unit the manifest lists and status does not is absent now, or, on a "
     "Printer with more than 15 tools, not reported because none of its lanes reaches tool 0.",
     ["06-filament.md#slot-identity", "06-filament.md#units"]),
    ("The slot group, <code>ams</code>, <code>vir_slot</code>, <code>structure_hash</code> and <code>filament_state</code>, travels whole, "
     "and a receiver replaces each of its keys whole: a unit, tray or spool holder a report leaves out is gone.",
     ["06-filament.md#the-slot-group"]),
    ("Status carries the topology's <code>structure_hash</code>. When it differs from the manifest's, a client requests the manifest "
     "again and, until a matching one arrives, shows the slots but offers no load, unload, RFID read, calibration or mapping.",
     ["06-filament.md#structure_hash", "04-status-reporting.md#manifest-lifetime"]),
    ("A Printer with more than 15 tools reports as a single-tool Printer: tool 0 alone in <code>device.extruder</code> and "
     "<code>device.nozzle</code>, one <code>vir_slot</code> entry, <code>\"255\"</code>, and only the units with a lane that reaches tool 0. "
     "Its manifest still lists every tool and unit, and a client offers only the lanes that reach T0.",
     ["04-status-reporting.md#tool-status", "06-filament.md#slot-identity"]),
]


def dig(obj, path):
    for key in path:
        obj = obj[key]
    return obj


def merge(base, diff):
    """A diff merged into a copy the way a receiver merges it: objects key by key, the slot group whole."""
    out = dict(base)
    for key, value in diff.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict) and key not in SLOT_GROUP:
            out[key] = merge(out[key], value)
        else:
            out[key] = value
    return out


def structure_hash(topology: dict) -> str:
    block = {k: v for k, v in topology.items() if k != "structure_hash"}
    text = json.dumps(block, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


class Sources:
    def __init__(self, spec: Spec):
        self.spec = spec
        self.traces = {}

    def steps(self, file):
        if file not in self.traces:
            lines = (REPO / file).read_text(encoding="utf-8").splitlines()
            self.traces[file] = {o["step"]: o for o in (json.loads(l) for l in lines if l.strip())}
        return self.traces[file]

    def load(self, src):
        """The value a source names, and where it comes from as {text, href}."""
        if "md" in src:
            file, heading, block = src["md"]
            chapter = self.spec[file]
            section = chapter.section(heading)
            no, value = section["json"][block]
            where = {"text": self.spec.section_label(chapter, section), "href": f"{file}#{section['anchor']}"}
            return dig(value, src["path"]), where
        steps = self.steps(src["trace"])
        value = None
        for step in src["steps"]:
            message = dig(steps[step]["message"], src["path"])
            value = message if value is None else merge(value, message)
        label = " and ".join(str(s) for s in src["steps"])
        return value, {"text": f"{src['trace']}, step{'s' if len(src['steps']) > 1 else ''} {label}",
                       "href": "../" + src["trace"]}

    def prose(self, src):
        """Summary text for an example: the paragraph that leads into a JSON block, or a trace step's expectation."""
        if isinstance(src, str):
            return src
        if "md" in src:
            file, heading, block = src["md"]
            chapter = self.spec[file]
            section = chapter.section(heading)
            no = section["json"][block][0]
            para, last = [], []
            for line_no, line in section["lines"]:
                if line_no > no:
                    break
                if line.strip():
                    para.append(line.strip())
                elif para:
                    last, para = para, []
            return inline(" ".join(para or last), self.spec, chapter)
        number = src["steps"][0]
        step = self.steps(src["trace"])[number]
        text = dig(step["message"], src["path"]) if src["path"] else step.get("expectation") or step.get("expected_result")
        return f"Step {number}: " + html.escape(text, quote=False)


def main() -> None:
    spec = Spec(pathlib.Path(sys.argv[1]))
    src = Sources(spec)
    examples = []
    for ex in EXAMPLES:
        states = []
        for st in ex["states"]:
            state = {"label": st.get("label", ""), "summary": [src.prose(p) for p in st.get("summary", [])]}
            if "manifest" in st:
                caps, where = src.load(st["manifest"])
                topology = caps.get("topology", caps) if st["manifest"]["path"] else caps
                if "topology_schema" in topology and structure_hash(topology) != topology["structure_hash"]:
                    raise SystemExit(f"{ex['id']}: the manifest's structure_hash is not the hash of its topology")
                state["manifest"] = {"topology": topology, "flags": caps.get("flags") if "topology" in caps else None,
                                     "from": where, "complete": "topology_schema" in topology}
            if "status" in st:
                status, where = src.load(st["status"])
                state["status"] = {"print": {k: status[k] for k in STATUS_KEYS if k in status}, "from": where}
            if "stated" in st:
                file, heading, _ = (st.get("status") or st.get("manifest"))["md"]
                chapter = spec[file]
                text = " ".join(line.strip() for _, line in chapter.section(heading)["lines"])
                if st["stated"]["quote"] not in text:
                    raise SystemExit(f"{ex['id']}: the quoted text is not in {file}, {heading}")
                state["stated"] = {"html": inline(st["stated"]["quote"], spec, chapter),
                                   "topology": st["stated"].get("topology")}
            if "held" in st:
                state["held"], where = src.load(st["held"])
            states.append(state)
        examples.append({"id": ex["id"], "title": ex["title"],
                         "summary": [src.prose(p) for p in ex["summary"]], "states": states})

    for text, anchors in RULES:
        for ref in anchors:
            spec.check_anchor(ref, "rule")
    rules = [{"html": text, "links": [{"href": ref, "text": spec.section_label(spec[ref.split("#")[0]], next(
        s for s in spec[ref.split("#")[0]].sections if s["anchor"] == ref.split("#")[1]))} for ref in anchors]}
        for text, anchors in RULES]

    identity = spec[FILAMENT].section("Slot identity")
    header, rows = tables(identity)[0]
    terms = {row[0]: inline(row[1], spec, spec[FILAMENT]) for row in rows}
    out = {"terms": terms, "termsAnchor": f"{FILAMENT}#{identity['anchor']}",
           "termsSection": spec.section_label(spec[FILAMENT], identity), "rules": rules, "examples": examples}
    path = ROOT / "data" / "topology.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"synced {len(examples)} topology examples, {sum(len(e['states']) for e in examples)} states, {len(rules)} rules")


if __name__ == "__main__":
    main()
