"""Checks for the direction-aware OPCP reply schema.

Requires the jsonschema package, version 4 or later.
"""

import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text())
REQUEST_VALIDATOR = Draft202012Validator(SCHEMA)
REPLY_VALIDATOR = Draft202012Validator({
    "$schema": SCHEMA["$schema"],
    "$defs": SCHEMA["$defs"],
    "$ref": "#/$defs/Reply",
})


def message(**fields):
    return {"print": {"command": "pause", "sequence_id": "20007", **fields}}


class ReplySchemaTests(unittest.TestCase):
    def test_request_and_reply_with_missing_fields_have_same_shape(self):
        body = message()
        self.assertTrue(REQUEST_VALIDATOR.is_valid(body))
        self.assertFalse(REPLY_VALIDATOR.is_valid(body))

    def test_valid_replies(self):
        for fields in (
            {"result": "success", "errno": 0},
            {"result": "success", "errno": 0, "running": True},
            {"result": "fail", "errno": 2147500034},
            {"result": "fail", "errno": 2264940555, "relay_code": "CONNECTOR_OFFLINE"},
            {"result": "fail", "errno": 4294967295},
        ):
            with self.subTest(fields=fields):
                self.assertTrue(REPLY_VALIDATOR.is_valid(message(**fields)))

    def test_invalid_replies(self):
        for fields in (
            {"result": "success"},
            {"errno": 0},
            {"result": "SUCCESS", "errno": 0},
            {"result": "FAIL", "errno": 1},
            {"result": "failed", "errno": 1},
            {"result": "success", "errno": 1},
            {"result": "fail", "errno": 0},
            {"result": "fail", "errno": -1},
            {"result": "fail", "errno": 2264940555, "relay_code": 1},
            {"result": "fail", "errno": 4294967296},
            {"result": "success", "errno": 0, "running": "yes"},
            {"result": "fail", "errno": 1, "running": True},
        ):
            with self.subTest(fields=fields):
                self.assertFalse(REPLY_VALIDATOR.is_valid(message(**fields)))

    def test_partial_reply_fields_fail_in_shared_root(self):
        self.assertFalse(REQUEST_VALIDATOR.is_valid(message(result="success")))
        self.assertFalse(REQUEST_VALIDATOR.is_valid(message(errno=0)))

    def test_reply_requires_command_and_string_sequence(self):
        body = message(result="success", errno=0)
        del body["print"]["command"]
        self.assertFalse(REPLY_VALIDATOR.is_valid(body))
        body = message(result="success", errno=0)
        body["print"]["sequence_id"] = 20007
        self.assertFalse(REPLY_VALIDATOR.is_valid(body))

    def test_reply_does_not_require_request_parameters(self):
        body = message(result="success", errno=0)
        body["print"]["command"] = "gcode_file"
        self.assertTrue(REPLY_VALIDATOR.is_valid(body))

    def test_all_namespaces_and_malformed_sequence_echoes(self):
        for namespace in (
            "pushing", "info", "print", "system", "camera",
            "xcam", "upgrade", "files", "timelapse", "event",
        ):
            for sequence in ("20007", "", "null"):
                with self.subTest(namespace=namespace, sequence=sequence):
                    body = {namespace: {
                        "command": "unknown_command",
                        "sequence_id": sequence,
                        "result": "fail",
                        "errno": 2147500034,
                    }}
                    self.assertTrue(REPLY_VALIDATOR.is_valid(body))

    def test_multiple_namespaces_and_empty_command_are_invalid(self):
        body = message(result="success", errno=0)
        body["files"] = dict(body["print"])
        self.assertFalse(REPLY_VALIDATOR.is_valid(body))
        body = message(result="success", errno=0)
        body["print"]["command"] = ""
        self.assertFalse(REPLY_VALIDATOR.is_valid(body))


if __name__ == "__main__":
    unittest.main()
