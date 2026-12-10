"""Checks that full status snapshot examples carry the mandatory hms list.

Every full ``print.push_status`` snapshot (``msg`` 0) must contain the
complete ``hms`` array, including ``[]`` when no health condition is active.
Diffs and idle keep-alives (``msg`` 1) are not full snapshots and need no
``hms``. Both the golden/negative fixtures and parseable fenced ``json`` blocks
in ``opcp/*.md`` are checked.
"""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
TRACE_DIRS = (ROOT / "golden", ROOT / "negative")
OPCP_DIR = ROOT / "opcp"
EXPLORER_FLOWS = ROOT / "tools/protocol_explorer/data/flows.json"
EXPLORER_COMMANDS = ROOT / "tools/protocol_explorer/data/commands.json"
KEEP_ALIVE_KEYS = frozenset({"command", "msg", "sequence_id", "t_utc"})
JSON_FENCE = re.compile(r"```json[ \t]*\r?\n(.*?)```", re.S)


def iter_records():
    for directory in TRACE_DIRS:
        for path in sorted(directory.glob("*.jsonl")):
            text = path.read_text(encoding="utf-8")
            for line_number, line in enumerate(text.splitlines(), 1):
                if line.strip():
                    yield path, line_number, json.loads(line)


def print_status(message):
    if not isinstance(message, dict):
        return None
    print_object = message.get("print")
    if not isinstance(print_object, dict):
        return None
    if print_object.get("command") != "push_status":
        return None
    return print_object


def is_full_snapshot(status):
    """True only for a full snapshot: an integer msg 0."""
    msg = status.get("msg")
    return type(msg) is int and msg == 0


def is_keep_alive(status):
    """True for an idle keep-alive: an integer msg 1 diff with no state fields."""
    msg = status.get("msg")
    return type(msg) is int and msg == 1 and set(status) <= KEEP_ALIVE_KEYS


def full_snapshots():
    for path, line_number, record in iter_records():
        status = print_status(record.get("message"))
        if status is not None and is_full_snapshot(status):
            yield path, line_number, status


def parse_json_blocks(text):
    """Yield (line_number, parsed) for fenced json blocks that are valid JSON.

    Non-JSON and intentionally partial snippets are skipped; they are not
    treated as wire messages.
    """
    for match in JSON_FENCE.finditer(text):
        try:
            parsed = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue
        line_number = text.count("\n", 0, match.start()) + 1
        yield line_number, parsed


def documented_full_snapshots():
    for path in sorted(OPCP_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for line_number, parsed in parse_json_blocks(text):
            status = print_status(parsed)
            if status is not None and is_full_snapshot(status):
                yield path, line_number, status


def explorer_full_snapshots():
    """Yield full snapshots from structured MQTT flow payloads only.

    The explorer stores wire messages as objects under each step's ``payload``.
    Text payloads and arbitrary nested objects are not inspected.
    """
    data = json.loads(EXPLORER_FLOWS.read_text(encoding="utf-8"))
    flows = data.get("flows")
    if not isinstance(flows, dict):
        return
    for flow_name, flow in flows.items():
        if not isinstance(flow, dict):
            continue
        for step_number, step in enumerate(flow.get("steps", []), 1):
            if not isinstance(step, dict) or step.get("channel") != "MQTT":
                continue
            payload = step.get("payload")
            if not isinstance(payload, dict):
                continue
            status = print_status(payload)
            if status is not None and is_full_snapshot(status):
                yield flow_name, step_number, step.get("label", ""), status


def explorer_command_full_snapshots():
    """Yield full snapshots from Explorer command req/res message objects only."""
    data = json.loads(EXPLORER_COMMANDS.read_text(encoding="utf-8"))
    items = data.get("items")
    if not isinstance(items, list):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        for field in ("req", "res"):
            message = item.get(field)
            if not isinstance(message, dict):
                continue
            status = print_status(message)
            if status is not None and is_full_snapshot(status):
                yield item.get("name", ""), field, status


class FullSnapshotHmsTests(unittest.TestCase):
    def test_fixtures_include_full_snapshots(self):
        self.assertTrue(list(full_snapshots()))

    def test_every_fixture_full_snapshot_has_hms_list(self):
        for path, line_number, status in full_snapshots():
            with self.subTest(path=path.relative_to(ROOT).as_posix(), line=line_number):
                self.assertIn("hms", status)
                self.assertIsInstance(status["hms"], list)

    def test_fixture_full_snapshot_hms_items_have_attr_and_code(self):
        for path, line_number, status in full_snapshots():
            for item in status.get("hms", []):
                with self.subTest(path=path.relative_to(ROOT).as_posix(), line=line_number):
                    self.assertIsInstance(item, dict)
                    self.assertIn("attr", item)
                    self.assertIn("code", item)

    def test_documented_full_snapshots_have_hms_list(self):
        snapshots = list(documented_full_snapshots())
        self.assertTrue(snapshots, "no fenced json full snapshots found in opcp/*.md")
        for path, line_number, status in snapshots:
            with self.subTest(path=path.relative_to(ROOT).as_posix(), line=line_number):
                self.assertIn("hms", status)
                self.assertIsInstance(status["hms"], list)

    def test_explorer_full_snapshots_have_hms_list(self):
        snapshots = list(explorer_full_snapshots())
        self.assertTrue(snapshots, "no structured MQTT full snapshots found in flows.json")
        for flow_name, step_number, label, status in snapshots:
            with self.subTest(flow=flow_name, step=step_number, label=label):
                self.assertIn("hms", status)
                self.assertIsInstance(status["hms"], list)

    def test_explorer_command_full_snapshots_have_hms_list(self):
        snapshots = list(explorer_command_full_snapshots())
        self.assertTrue(snapshots, "no structured req/res full snapshots found in commands.json")
        for name, field, status in snapshots:
            with self.subTest(command=name, field=field):
                self.assertIn("hms", status)
                self.assertIsInstance(status["hms"], list)

    def test_documented_scan_skips_non_json_blocks(self):
        text = "\n".join((
            "```json",
            '{ "print": { "command": "push_status", "msg": 0, "hms": [] } }',
            "```",
            "```json",
            "{ intentionally partial … }",
            "```",
        ))
        blocks = list(parse_json_blocks(text))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0][1]["print"]["msg"], 0)

    def test_keep_alive_is_not_a_full_snapshot(self):
        keep_alive = {"command": "push_status", "msg": 1, "t_utc": 1763020800000}
        self.assertTrue(is_keep_alive(keep_alive))
        self.assertFalse(is_full_snapshot(keep_alive))

    def test_diff_with_state_is_not_a_full_snapshot(self):
        diff = {"command": "push_status", "msg": 1, "mc_percent": 44}
        self.assertFalse(is_keep_alive(diff))
        self.assertFalse(is_full_snapshot(diff))

    def test_missing_msg_is_not_a_full_snapshot(self):
        self.assertFalse(is_full_snapshot({"command": "push_status", "gcode_state": "IDLE"}))


if __name__ == "__main__":
    unittest.main()
