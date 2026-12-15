"""Focused schema and catalogue checks for the error contract."""

import json
import pathlib
import unittest

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text())
CATALOGUE = json.loads((ROOT / "catalogs/opcp_errors_en.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)


class ErrorContractTests(unittest.TestCase):
    def assert_valid(self, message):
        errors = list(VALIDATOR.iter_errors(message))
        self.assertFalse(errors, [error.message for error in errors])

    def assert_invalid(self, message):
        self.assertFalse(VALIDATOR.is_valid(message), message)

    def test_command_outcome_and_condition_are_independent(self):
        cases = [(outcome, code) for code in (0x0300D001, 0x0300D002, 0x0300D003, 0x0700D001)
                 for outcome in (0, -19)]
        cases.extend([(0, -2147467263), (-4, None), (1, None)])
        for errno, code in cases:
            with self.subTest(errno=errno, code=code):
                reply = {"command": "set_ctt", "sequence_id": "1", "errno": errno}
                if code is not None:
                    reply["err_code"] = code
                self.assert_valid({"print": reply})

    def test_32_bit_status_and_hms_fields(self):
        for value in (-2147483648, -2147467263, 0, 2147500033, 4294967295):
            with self.subTest(value=value):
                self.assert_valid({"print": {"command": "push_status", "msg": 1,
                                            "print_error": value,
                                            "hms": [{"attr": value, "code": value, "message": "health"}]}})
        for value in (-2147483649, 4294967296, "80004001", 1.5):
            with self.subTest(invalid=value):
                self.assert_invalid({"print": {"command": "push_status", "msg": 1, "print_error": value}})
                self.assert_invalid({"print": {"command": "push_status", "msg": 1,
                                              "hms": [{"attr": value, "code": 1}]}})
                self.assert_invalid({"print": {"command": "push_status", "msg": 1,
                                              "hms": [{"attr": 1, "code": value}]}})
                self.assert_invalid({"print": {"command": "set_ctt", "sequence_id": "1",
                                              "errno": 0, "err_code": value}})

    def test_cancellation_and_hms_shapes(self):
        for condition in (0, 50348044, -2147467263):
            self.assert_valid({"print": {"command": "push_status", "msg": 1,
                                        "gcode_state": "FAILED", "print_error": condition, "hms": []}})
        self.assert_invalid({"print": {"command": "push_status", "msg": 1, "hms": [{"attr": 1}]}})

    def test_camera_success_and_failure(self):
        def reply(**fields):
            return {"camera": {"command": "ipcam_get_media_info", "sequence_id": "1", **fields}}
        self.assert_valid(reply(errno=0, is_enough=True, file_count=1))
        self.assert_invalid(reply(errno=0))
        self.assert_valid(reply(errno=-4))

    def test_running_ack_is_successful(self):
        self.assert_valid({"print": {"command": "pause", "sequence_id": "1", "errno": 0, "running": True}})
        self.assert_invalid({"print": {"command": "pause", "sequence_id": "1", "errno": -4, "running": True}})

    def test_status_and_outbound_only_reply_are_distinct(self):
        self.assert_valid({"print": {"command": "push_status", "msg": 1}})
        self.assert_valid({"print": {"command": "push_status", "sequence_id": "1", "errno": -19}})
        self.assert_invalid({"print": {"command": "push_status", "msg": 1, "errno": 0}})

    def test_requested_and_unsolicited_capabilities(self):
        manifest = {"command": "get_capabilities", "protocol_version": "1.1.0", "schema_version": "1.1.0"}
        self.assert_valid({"info": {**manifest, "result": 0}})
        self.assert_valid({"info": {**manifest, "sequence_id": "1", "errno": 0}})
        self.assert_valid({"info": {"command": "get_capabilities", "sequence_id": "1", "errno": -1}})
        self.assert_invalid({"info": {**manifest, "errno": 0}})

    def test_catalogue_exact_keys_and_layout(self):
        self.assertEqual(CATALOGUE["catalogue"], "OPCP")
        for group, length in (("device_conditions", 8), ("hms", 16)):
            keys = [entry["key"] for entry in CATALOGUE[group]]
            self.assertEqual(len(keys), len(set(keys)))
            for key in keys:
                self.assertRegex(key, rf"^[0-9A-F]{{{length}}}$")
        conditions = {entry["key"] for entry in CATALOGUE["device_conditions"]}
        self.assertTrue({"0300D001", "0300D002", "0300D003", "0700D001",
                         "0C004001", "80004001", "8400400C",
                         "85004004", "88004001"} <= conditions)
        self.assertNotIn("0300400C", conditions)

    def test_trace_preserves_equivalent_patterns_and_duplicate_hms(self):
        trace = [json.loads(line) for line in (ROOT / "golden/16_error_contract.jsonl").read_text().splitlines()]
        reply = trace[4]["message"]["print"]
        status = trace[5]["message"]["print"]
        self.assertEqual(reply["err_code"] & 0xFFFFFFFF, status["print_error"])
        items = status["hms"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["attr"] & 0xFFFFFFFF, 0xA51234FE)
        self.assertEqual(items[0]["code"], 0x0003ABCD)
        self.assertEqual((items[0]["attr"], items[0]["code"]), (items[1]["attr"], items[1]["code"]))
        self.assertNotEqual(items[0]["message"], items[1]["message"])
        self.assertEqual(trace[7]["message"]["print"]["hms"], [])


if __name__ == "__main__":
    unittest.main()
