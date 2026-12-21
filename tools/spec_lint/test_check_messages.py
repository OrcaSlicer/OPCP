"""Tests for check_messages.py. Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_messages  # noqa: E402


class CheckMessagesTests(unittest.TestCase):
    def setUp(self):
        self._problems = check_messages.problems
        check_messages.problems = []
        self.addCleanup(setattr, check_messages, "problems", self._problems)

    def test_custom_reply_field_types_follow_reply_fields(self):
        valid = {"print": {"command": "my_custom_command", "sequence_id": "1", "result": 0,
                           "reason": "done", "err_code": 3}}
        check_messages.message("valid", valid)
        self.assertEqual(check_messages.problems, [])
        for field, value in (("reason", False), ("err_code", -1), ("err_code", "3")):
            with self.subTest(field=field, value=value):
                check_messages.problems.clear()
                invalid = {"print": {"command": "my_custom_command", "sequence_id": "1", "result": 0,
                                     field: value}}
                check_messages.message("invalid", invalid)
                self.assertTrue(any("does not match the schema" in p for p in check_messages.problems),
                                check_messages.problems)

    def test_misspelled_canonical_command_is_reported(self):
        typo = {"print": {"command": "set_fna", "sequence_id": "1", "fan_index": 1, "speed": 50}}
        check_messages.message("golden/10_motion_controls.jsonl:1", typo)
        self.assertTrue(any("unknown command name 'set_fna'" in p for p in check_messages.problems),
                        check_messages.problems)

    def test_empty_command_is_not_reported_as_unknown(self):
        malformed = {"print": {"command": "", "sequence_id": "1"}}
        check_messages.message("empty command", malformed, valid=False)
        self.assertFalse(any("unknown command name" in p for p in check_messages.problems),
                         check_messages.problems)

    def test_custom_print_request_with_weird_fields_does_not_crash(self):
        weird = {"print": {"command": "my_custom_command", "sequence_id": "1",
                           "ams": {"ams": [{"id": "not-an-int"}]},
                           "vir_slot": "not-a-list",
                           "device": {"extruder": {"state": "weird", "info": "none"}}}}
        check_messages.message("weird", weird)
        self.assertEqual(check_messages.problems, [])

    def test_custom_flags_are_accepted(self):
        reply = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                          "protocol_version": "1.1.0", "schema_version": "1.1.0",
                          "capabilities": {"flags": {
                              "support_send_to_sd": True,
                              "support_custom_purge_nozzle": True,
                              "support_custom_level": 2,
                              "support_custom_config": {"mode": "fast"},
                              "support_custom_unknown": None}}}}
        check_messages.message("custom flags", reply)
        self.assertEqual(check_messages.problems, [])


if __name__ == "__main__":
    unittest.main()
