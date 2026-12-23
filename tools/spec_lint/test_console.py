"""Schema checks for status `console`: the entries a Printer reports, and the reports that carry them (OPCP,
Status reporting: Console output)."""

import json
import pathlib
import unittest

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
MESSAGE = Draft202012Validator(json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8")))

ENTRY = {"t": 1763020804120, "txt": "Must home axis first"}
FULL, DIFF = 0, 1


def valid(msg, console, **fields):
    """Whether a status report with this console, and these fields beside it, matches the schema."""
    return MESSAGE.is_valid({"print": {"command": "push_status", "sequence_id": "31000", "msg": msg,
                                       "console": console, **fields}})


class ConsoleTests(unittest.TestCase):
    def test_an_entry_needs_a_time_and_a_text(self):
        self.assertTrue(valid(DIFF, [ENTRY]))
        self.assertTrue(valid(DIFF, [{**ENTRY, "txt": ""}]))
        for entry in ({"t": 1}, {"txt": "x"}, {**ENTRY, "t": "1763020804120"}, {**ENTRY, "t": 1.5}, {**ENTRY, "txt": None},
                      "Must home axis first"):
            with self.subTest(entry=entry):
                self.assertFalse(valid(DIFF, [entry]))

    def test_line_breaks_stand_between_the_lines_of_an_entry(self):
        for txt in ("two\nlines", "a\n\nb", "\nafter an empty line"):
            with self.subTest(txt=txt):
                self.assertTrue(valid(DIFF, [{**ENTRY, "txt": txt}]))
        for txt in ("one line\n", "two\nlines\n", "a\n\n", "\n", "two\r\nlines", "one line\r"):
            with self.subTest(txt=txt):
                self.assertFalse(valid(DIFF, [{**ENTRY, "txt": txt}]))

    def test_level(self):
        for lvl in ("error", "warning", "info"):
            with self.subTest(lvl=lvl):
                self.assertTrue(valid(DIFF, [{**ENTRY, "lvl": lvl}]))
        for lvl in ("fatal", 1, None):
            with self.subTest(lvl=lvl):
                self.assertFalse(valid(DIFF, [{**ENTRY, "lvl": lvl}]))

    def test_source_is_the_firmware_the_service_or_a_client(self):
        for src in ("firmware", "service", "client"):
            with self.subTest(src=src):
                self.assertTrue(valid(DIFF, [{**ENTRY, "src": src}]))
        for src in ("", "Firmware", "klipper", 1, None):
            with self.subTest(src=src):
                self.assertFalse(valid(DIFF, [{**ENTRY, "src": src}]))

    def test_a_diff_carries_console_alone_or_beside_the_state(self):
        for fields in ({}, {"nozzle_temper": 210.3}, {"gcode_state": "RUNNING", "extensions": {"acme": {}}}):
            with self.subTest(fields=fields):
                self.assertTrue(valid(DIFF, [ENTRY], **fields))

    def test_a_full_snapshot_carries_console_beside_the_state(self):
        for console in ([ENTRY], [ENTRY] * 100):
            with self.subTest(entries=len(console)):
                self.assertTrue(valid(FULL, console, gcode_state="IDLE", nozzle_temper=210.3))

    def test_console_is_a_list_with_an_entry_in_it(self):
        for console in ([], "text", None, ENTRY):
            with self.subTest(console=console):
                self.assertFalse(valid(FULL, console))


if __name__ == "__main__":
    unittest.main()
