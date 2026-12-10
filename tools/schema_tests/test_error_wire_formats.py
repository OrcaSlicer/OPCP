"""Check numeric error reports and the string-valued dialog command fields."""

import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)
CODE = 2281717760


class ErrorWireFormatTests(unittest.TestCase):
    def test_status_error_is_a_number(self):
        status = {"print": {"command": "push_status", "msg": 0, "hms": [], "print_error": CODE}}
        self.assertTrue(VALIDATOR.is_valid(status))
        status["print"]["print_error"] = str(CODE)
        self.assertFalse(VALIDATOR.is_valid(status))

    def test_dialog_commands_use_string_codes(self):
        bodies = (
            {"system": {"command": "uiop", "sequence_id": "1", "name": "print_error",
                        "action": "close", "err": "88004000"}},
            {"print": {"command": "ignore", "sequence_id": "2", "err": str(CODE)}},
            {"print": {"command": "idle_ignore", "sequence_id": "3", "err": str(CODE), "type": 0}},
        )
        for body in bodies:
            with self.subTest(body=body):
                self.assertTrue(VALIDATOR.is_valid(body))
                payload = next(iter(body.values()))
                payload["err"] = CODE
                self.assertFalse(VALIDATOR.is_valid(body))


if __name__ == "__main__":
    unittest.main()
