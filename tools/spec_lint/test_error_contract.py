"""Schema, catalogue and trace checks for error codes (OPCP, Error identifiers)."""

import json
import pathlib
import re
import unittest

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text())
CATALOGUE = json.loads((ROOT / "catalogs/hms_en_opcp.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)

# Bambu's module bytes, which OPCP uses unchanged.
MODULES = {0x03, 0x05, 0x07, 0x0C, 0x10, 0x12, 0x18, 0x1A, 0x29}
# Device-condition levels: Bambu's 4, 8 and C, and OPCP's notice D. HMS levels 0 to 4.
DEVICE_LEVELS = {0x4, 0x8, 0xC, 0xD}
HMS_LEVELS = {0, 1, 2, 3, 4}


def entries(kind):
    return CATALOGUE["data"][kind]["en"]


def placeholders(text):
    return set(re.findall(r"\{(\w+)\}", text))


class ErrorContractTests(unittest.TestCase):
    def assert_valid(self, message):
        errors = list(VALIDATOR.iter_errors(message))
        self.assertFalse(errors, [error.message for error in errors])

    def assert_invalid(self, message):
        self.assertFalse(VALIDATOR.is_valid(message), message)

    def test_command_outcome_and_condition_are_independent(self):
        cases = [(outcome, code) for code in (0x0300D001, 0x0300D002, 0x0300D003, 0x0701D001)
                 for outcome in (0, -19)]
        cases.extend([(-4, None), (1, None)])
        for result, code in cases:
            with self.subTest(result=result, code=code):
                reply = {"command": "set_ctt", "sequence_id": "1", "result": result}
                if code is not None:
                    reply["err_code"] = code
                self.assert_valid({"print": reply})

    def test_codes_keep_the_top_bit_clear(self):
        for value in (0, 0x0300400C, 0x07012005, 0x7FFFFFFF):
            with self.subTest(value=value):
                self.assert_valid({"print": {"command": "push_status", "msg": 1,
                                            "print_error": value,
                                            "hms": [{"attr": value, "code": value, "message": "health"}]}})
        for value in (-1, -2147467263, 0x80000000, 4294967295, "0300400C", 1.5):
            with self.subTest(invalid=value):
                self.assert_invalid({"print": {"command": "push_status", "msg": 1, "print_error": value}})
                self.assert_invalid({"print": {"command": "push_status", "msg": 1,
                                              "hms": [{"attr": value, "code": 1}]}})
                self.assert_invalid({"print": {"command": "push_status", "msg": 1,
                                              "hms": [{"attr": 1, "code": value}]}})
                self.assert_invalid({"print": {"command": "set_ctt", "sequence_id": "1",
                                              "result": 0, "err_code": value}})

    def test_cancel_and_hms_shapes(self):
        for condition in (0, 0x0300400C):
            self.assert_valid({"print": {"command": "push_status", "msg": 1,
                                        "gcode_state": "FAILED", "print_error": condition, "hms": []}})
        self.assert_invalid({"print": {"command": "push_status", "msg": 1, "hms": [{"attr": 1}]}})

    def test_camera_success_and_failure(self):
        def reply(**fields):
            return {"camera": {"command": "ipcam_get_media_info", "sequence_id": "1", **fields}}
        self.assert_valid(reply(result=0, is_enough=True, file_count=1))
        self.assert_invalid(reply(result=0))
        self.assert_valid(reply(result=-1))

    def test_command_result_names_its_command(self):
        outcome = {"namespace": "print", "command": "gcode_line", "sequence_id": "1", "result": 0, "output": ["ok"]}
        self.assert_valid({"event": {"event": "command.result", "outcome": outcome}})
        self.assert_valid({"event": {"event": "command.result", "outcome": {**outcome, "result": -4, "reason": "no"}}})
        self.assert_invalid({"event": {"event": "command.result"}})
        for field in ("namespace", "command", "sequence_id", "result"):
            with self.subTest(missing=field):
                rest = {k: v for k, v in outcome.items() if k != field}
                self.assert_invalid({"event": {"event": "command.result", "outcome": rest}})
        for field, value in (("namespace", "event"), ("sequence_id", 1), ("result", "success"), ("output", "ok")):
            with self.subTest(wrong=field):
                self.assert_invalid({"event": {"event": "command.result", "outcome": {**outcome, field: value}}})

    def test_command_result_is_not_taken_for_a_reply(self):
        outcome = {"namespace": "print", "command": "home", "sequence_id": "1", "result": -4}
        for field in ("command", "sequence_id", "result"):
            with self.subTest(beside_event=field):
                self.assert_invalid({"event": {"event": "command.result", "outcome": outcome, field: outcome[field]}})

    def test_status_and_outbound_only_reply_are_distinct(self):
        self.assert_valid({"print": {"command": "push_status", "msg": 1}})
        self.assert_valid({"print": {"command": "push_status", "sequence_id": "1", "result": -19}})
        self.assert_invalid({"print": {"command": "push_status", "msg": 1, "result": 0}})

    def test_catalogue_uses_bambus_format(self):
        self.assertEqual(CATALOGUE["result"], 0)
        self.assertIsInstance(CATALOGUE["ver"], int)
        for kind, length in (("device_error", 8), ("device_hms", 16)):
            with self.subTest(kind=kind):
                keys = [entry["ecode"] for entry in entries(kind)]
                self.assertEqual(len(keys), len(set(keys)))
                self.assertEqual(keys, sorted(keys))
                for entry in entries(kind):
                    self.assertEqual(set(entry), {"ecode", "intro"})
                    self.assertRegex(entry["ecode"], rf"^[0-9A-F]{{{length}}}$")
                    self.assertTrue(entry["intro"])

    def test_catalogue_device_conditions(self):
        keys = {entry["ecode"] for entry in entries("device_error")}
        self.assertTrue({"0300D001", "0300D002", "0300D003", "0700D001"} <= keys)
        self.assertNotIn("0300400C", keys)
        for entry in entries("device_error"):
            code = int(entry["ecode"], 16)
            with self.subTest(ecode=entry["ecode"]):
                self.assertIn(code >> 24, MODULES)
                self.assertIn((code >> 12) & 0xF, DEVICE_LEVELS)
                # A key serves every box: its unit byte is 00, and the text may name the box.
                self.assertEqual((code >> 16) & 0xFF, 0)
                self.assertLessEqual(placeholders(entry["intro"]), {"box"})

    def test_catalogue_hms_items(self):
        for entry in entries("device_hms"):
            attr, code = int(entry["ecode"][:8], 16), int(entry["ecode"][8:], 16)
            with self.subTest(ecode=entry["ecode"]):
                self.assertIn(attr >> 24, MODULES)
                self.assertIn(code >> 16, HMS_LEVELS)
                # A key serves every box and slot: number and slot bytes are 00.
                self.assertEqual((attr >> 16) & 0xFF, 0)
                self.assertEqual(attr & 0xFF, 0)
                names = placeholders(entry["intro"])
                self.assertLessEqual(names, {"box", "slot"})
                if "slot" in names:
                    self.assertIn("box", names)

    def test_trace_names_boxes_and_slots(self):
        trace = [json.loads(line) for line in (ROOT / "golden/16_error_contract.jsonl").read_text().splitlines()]
        notice = trace[3]["message"]["print"]
        self.assertEqual(notice["err_code"] & 0xFF00F000, 0x0700D000)
        self.assertEqual((notice["err_code"] >> 16) & 0xFF, 1)
        runout = trace[4]["message"]["print"]
        self.assertEqual((runout["print_error"] >> 16) & 0xFF, 1)
        item = runout["hms"][0]
        self.assertEqual((item["attr"] >> 24, (item["attr"] >> 16) & 0xFF, (item["attr"] >> 8) & 0xFF, item["attr"] & 0xFF),
                         (0x07, 1, 0x20, 5))
        lookup = f"{item['attr'] & 0xFF00FF00:08X}{item['code']:08X}"
        self.assertIn(lookup, {entry["ecode"] for entry in entries("device_hms")})
        self.assertEqual(trace[6]["message"]["print"]["print_error"], 0x0300400C)
        self.assertEqual(trace[7]["message"]["print"]["hms"], [])


if __name__ == "__main__":
    unittest.main()
