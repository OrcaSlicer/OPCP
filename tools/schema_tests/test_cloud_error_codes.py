"""Checks for the Cloud auth-failure fixture.

The predicates here are local to this test. The repository has no runtime
schema for Cloud HTTP error envelopes, so this file does not exercise a
runtime validator; it checks the fixture values and the predicates themselves.
"""

import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / "negative/04_auth_failure.jsonl"
CONNECTOR_UNKNOWN = 2264940547
CONNECTOR_REVOKED = 2264940548
DEFINITIVE_PAIRS = frozenset({
    (401, CONNECTOR_UNKNOWN),
    (403, CONNECTOR_REVOKED),
})
MAX_UINT32 = 4294967295


def is_unsigned_32_bit_integer(value):
    """True only for a plain Python int in the unsigned 32-bit wire range."""
    return type(value) is int and 0 <= value <= MAX_UINT32


def is_definitive_pairing_rejection(status, code):
    """True only for the two exact status-and-code pairs."""
    return (
        is_unsigned_32_bit_integer(status)
        and is_unsigned_32_bit_integer(code)
        and (status, code) in DEFINITIVE_PAIRS
    )


def records():
    return [json.loads(line) for line in TRACE.read_text(encoding="utf-8").splitlines() if line.strip()]


def by_step():
    return {record["step"]: record for record in records()}


class UnsignedCodeTests(unittest.TestCase):
    def test_predicate_accepts_only_plain_unsigned_32_bit_integers(self):
        for value in (0, 1, CONNECTOR_UNKNOWN, CONNECTOR_REVOKED, MAX_UINT32):
            with self.subTest(value=value):
                self.assertTrue(is_unsigned_32_bit_integer(value))
        for value in (True, False, "2264940547", "", -1, MAX_UINT32 + 1, None, 1.0):
            with self.subTest(value=value):
                self.assertFalse(is_unsigned_32_bit_integer(value))

    def test_definitive_pairs_are_401_unknown_and_403_revoked(self):
        for status, code in DEFINITIVE_PAIRS:
            with self.subTest(status=status, code=code):
                self.assertTrue(is_definitive_pairing_rejection(status, code))

    def test_wrong_or_mismatched_status_and_code_pairs_are_not_definitive(self):
        for status, code in (
            ("401", CONNECTOR_UNKNOWN),
            (403, CONNECTOR_UNKNOWN),
            (401, CONNECTOR_REVOKED),
            (401, 2264940546),
            (403, 2264940544),
            (410, 2264940544),
            (500, CONNECTOR_REVOKED),
        ):
            with self.subTest(status=status, code=code):
                self.assertFalse(is_definitive_pairing_rejection(status, code))

    def test_string_and_non_integer_codes_are_not_definitive(self):
        for status in (401, 403):
            for code in ("2264940547", "2264940548", "CONNECTOR_UNKNOWN", "CONNECTOR_REVOKED", None, True, False, 1.0):
                with self.subTest(status=status, code=code):
                    self.assertFalse(is_definitive_pairing_rejection(status, code))


class CloudAuthFailureTraceTests(unittest.TestCase):
    def test_every_error_code_is_an_unsigned_32_bit_integer(self):
        for record in records():
            http = record["message"].get("http")
            if not http or "error_code" not in http:
                continue
            with self.subTest(step=record["step"]):
                self.assertTrue(is_unsigned_32_bit_integer(http["error_code"]))

    def test_401_unknown_is_a_definitive_pairing_rejection(self):
        http = by_step()[1]["message"]["http"]
        self.assertEqual((http["status"], http["error_code"]), (401, CONNECTOR_UNKNOWN))
        self.assertTrue(is_definitive_pairing_rejection(http["status"], http["error_code"]))

    def test_403_revoked_is_a_definitive_pairing_rejection(self):
        record = by_step()[9]
        http = record["message"]["http"]
        self.assertEqual((http["status"], http["error_code"]), (403, CONNECTOR_REVOKED))
        self.assertEqual(record["expected_result"], "auth_failure_definitive")
        self.assertTrue(is_definitive_pairing_rejection(http["status"], http["error_code"]))

    def test_verification_uses_the_same_definitive_pairing_rule(self):
        record = by_step()[10]
        http = record["message"]["http"]
        self.assertEqual((http["status"], http["error_code"]), (403, CONNECTOR_REVOKED))
        self.assertEqual(record["expected_result"], "verify_gone")
        self.assertTrue(is_definitive_pairing_rejection(http["status"], http["error_code"]))

    def test_mismatched_status_and_code_are_never_definitive(self):
        records_by_step = by_step()
        for step in (6, 7, 8):
            with self.subTest(step=step):
                http = records_by_step[step]["message"]["http"]
                self.assertFalse(is_definitive_pairing_rejection(http["status"], http["error_code"]))
        self.assertEqual(records_by_step[6]["expected_result"], "transient")
        self.assertEqual(records_by_step[7]["expected_result"], "auth_failure_ambiguous")
        self.assertEqual(records_by_step[8]["expected_result"], "verify_inconclusive")


if __name__ == "__main__":
    unittest.main()
