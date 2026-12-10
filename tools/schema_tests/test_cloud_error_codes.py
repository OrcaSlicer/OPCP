"""Checks for the Cloud auth-failure fixture.

The predicates here are local to this test. The repository has no runtime
schema for Cloud HTTP error envelopes, so this file does not exercise a
runtime validator; it checks the fixture values and the predicates themselves.
"""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
TRACE = ROOT / "negative/04_auth_failure.jsonl"
SPEC_07 = (ROOT / "opcp/07-files-and-print-jobs.md").read_text(encoding="utf-8")
SPEC_08 = (ROOT / "opcp/08-camera.md").read_text(encoding="utf-8")
SPEC_09 = (ROOT / "opcp/09-cloud-printer.md").read_text(encoding="utf-8")
SPEC_10 = (ROOT / "opcp/10-cloud-client.md").read_text(encoding="utf-8")
SPEC_14 = (ROOT / "opcp/14-error-identifiers.md").read_text(encoding="utf-8")
CATALOG_JSON = json.loads((ROOT / "catalogs/opcp_errors_en.json").read_text(encoding="utf-8"))
CONNECTOR_UNKNOWN = 2264940547
CONNECTOR_REVOKED = 2264940548
TRANSFER_CREDENTIAL_INVALID = 2264940562
TIMELAPSE_CONNECTING = 2264940570
TIMELAPSE_OFFLINE = 2264940555
DEFINITIVE_PAIRS = frozenset({
    (401, CONNECTOR_UNKNOWN),
    (403, CONNECTOR_REVOKED),
})
MAX_UINT32 = 4294967295
EXPORT_UPLOAD_URLS_ROUTE = re.compile(r"/file-exports/[^/]+/upload-urls$")


def is_unsigned_32_bit_integer(value):
    """True only for a plain Python int in the unsigned 32-bit wire range."""
    return type(value) is int and 0 <= value <= MAX_UINT32


def is_export_scoped_route(request):
    """True for the file-export upload-urls route, whose answers never deauth."""
    return isinstance(request, str) and bool(EXPORT_UPLOAD_URLS_ROUTE.search(request))


def is_definitive_pairing_rejection(status, code, request=""):
    """True only for the two exact pairs on a route that may report pairing loss."""
    return (
        is_unsigned_32_bit_integer(status)
        and is_unsigned_32_bit_integer(code)
        and (status, code) in DEFINITIVE_PAIRS
        and not is_export_scoped_route(request)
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
        request = "/api/v1/printer-connectors/{connector_id}/mqtt"
        for status, code in DEFINITIVE_PAIRS:
            with self.subTest(status=status, code=code):
                self.assertTrue(is_definitive_pairing_rejection(status, code, request))

    def test_wrong_or_mismatched_status_and_code_pairs_are_not_definitive(self):
        request = "/api/v1/printer-connectors/{connector_id}/mqtt"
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
                self.assertFalse(is_definitive_pairing_rejection(status, code, request))

    def test_string_and_non_integer_codes_are_not_definitive(self):
        request = "/api/v1/printer-connectors/{connector_id}/mqtt"
        for status in (401, 403):
            for code in ("2264940547", "2264940548", "CONNECTOR_UNKNOWN", "CONNECTOR_REVOKED", None, True, False, 1.0):
                with self.subTest(status=status, code=code):
                    self.assertFalse(is_definitive_pairing_rejection(status, code, request))

    def test_both_exact_pairs_are_not_definitive_on_upload_urls(self):
        request = ("/api/v1/printer-connectors/{connector_id}"
                   "/file-exports/{export_id}/upload-urls")
        for status, code in DEFINITIVE_PAIRS:
            with self.subTest(status=status, code=code):
                self.assertTrue(is_export_scoped_route(request))
                self.assertFalse(is_definitive_pairing_rejection(status, code, request))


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
        self.assertTrue(is_definitive_pairing_rejection(
            http["status"], http["error_code"], http["request"]))

    def test_403_revoked_is_a_definitive_pairing_rejection(self):
        record = by_step()[12]
        http = record["message"]["http"]
        self.assertEqual((http["status"], http["error_code"]), (403, CONNECTOR_REVOKED))
        self.assertEqual(record["expected_result"], "auth_failure_definitive")
        self.assertTrue(is_definitive_pairing_rejection(
            http["status"], http["error_code"], http["request"]))

    def test_verification_uses_the_same_definitive_pairing_rule(self):
        record = by_step()[13]
        http = record["message"]["http"]
        self.assertEqual((http["status"], http["error_code"]), (403, CONNECTOR_REVOKED))
        self.assertEqual(record["expected_result"], "verify_gone")
        self.assertTrue(is_definitive_pairing_rejection(
            http["status"], http["error_code"], http["request"]))

    def test_upload_urls_trace_pairs_are_export_scoped_and_keep_the_pairing(self):
        steps = by_step()
        export_ids = []
        for step in (9, 10):
            http = steps[step]["message"]["http"]
            with self.subTest(step=step):
                self.assertTrue(is_export_scoped_route(http["request"]))
                self.assertFalse(is_definitive_pairing_rejection(
                    http["status"], http["error_code"], http["request"]))
                self.assertEqual(steps[step]["expected_result"], "export_scoped_no_deauth")
                match = re.search(r"/file-exports/([^/]+)/upload-urls$", http["request"])
                self.assertIsNotNone(match)
                export_ids.append(match.group(1))
        self.assertEqual(len(set(export_ids)), 2)
        self.assertEqual(steps[11]["message"]["cloud_pairing"], "kept")
        self.assertEqual(steps[11]["expected_result"], "export_scoped_pairing_kept")

    def test_trace_is_ordered_and_keeps_the_pairing_until_definitive_failure(self):
        steps = by_step()
        self.assertEqual(sorted(steps), list(range(1, max(steps) + 1)))
        self.assertLess(9, 11)
        self.assertLess(10, 11)
        self.assertEqual(steps[11]["message"]["cloud_pairing"], "kept")
        self.assertEqual(steps[12]["expected_result"], "auth_failure_definitive")
        self.assertEqual(steps[13]["expected_result"], "verify_gone")
        self.assertEqual(steps[14]["expected_result"], "pairing_cleared")
        self.assertLess(11, 12)
        self.assertLess(12, 14)

    def test_mismatched_status_and_code_are_never_definitive(self):
        records_by_step = by_step()
        for step in (6, 7, 8):
            with self.subTest(step=step):
                http = records_by_step[step]["message"]["http"]
                self.assertFalse(is_definitive_pairing_rejection(http["status"], http["error_code"]))
        self.assertEqual(records_by_step[6]["expected_result"], "transient")
        self.assertEqual(records_by_step[7]["expected_result"], "auth_failure_ambiguous")
        self.assertEqual(records_by_step[8]["expected_result"], "verify_inconclusive")


class CloudDocumentationTests(unittest.TestCase):
    def test_print_job_download_uses_numeric_classification_not_message_text(self):
        self.assertNotIn("missing print job token", SPEC_07.lower())
        self.assertIn("2264940562", SPEC_07)
        self.assertIn("87004012", SPEC_07)
        self.assertIn("2214608897", SPEC_07)
        self.assertIn("84004001", SPEC_07)
        self.assertIn("never by message text", SPEC_07)
        self.assertIn("MUST NOT infer a condition from `message` text", SPEC_10)
        self.assertIn("never from message text", SPEC_14)

    def test_file_export_upload_urls_are_scoped_to_the_export(self):
        self.assertIn("never affect the pairing", SPEC_07)
        self.assertIn("never count toward self-deauthentication", SPEC_07)
        self.assertIn("route-scoped", SPEC_09)
        self.assertIn("upload-urls", SPEC_09)
        self.assertIn("87004012", SPEC_09)
        self.assertIn("87004004", SPEC_09)
        self.assertIn("route-scoped", SPEC_14)
        self.assertIn("87004012", SPEC_14)
        self.assertIn("87004004", SPEC_14)

    def test_timelapse_connecting_and_offline_use_distinct_codes(self):
        for document in (SPEC_08, SPEC_10):
            self.assertIn("8700401A", document)
            self.assertIn("8700400B", document)
        self.assertIn(str(TIMELAPSE_CONNECTING), SPEC_10)
        self.assertIn(str(TIMELAPSE_OFFLINE), SPEC_10)
        self.assertRegex(SPEC_10, r"`reason` is\s+optional")
        self.assertIn("bound its retries", SPEC_10)
        self.assertIn("fresh offer", SPEC_10)
        self.assertIn("trickle ICE candidates", SPEC_10)
        self.assertIn("including before the answer", SPEC_10)
        self.assertIn("does not buffer or replay", SPEC_10)
        self.assertIn("Retry only on code `2264940570`", SPEC_10)
        self.assertIn("stop on code `2264940555`", SPEC_10)
        self.assertIn("Do not decide from `reason`", SPEC_10)
        self.assertIn("at most once per 3 s per printer", SPEC_10)
        self.assertRegex(SPEC_10, r"A\s+suppressed wake still answers")
        self.assertRegex(SPEC_10, r"If wakes continue\s+to be refused or unsupported throughout the retries")
        self.assertIn("forwards the offer even when the", SPEC_10)
        self.assertRegex(SPEC_10, r"neither a\s+`/timelapse` socket")
        self.assertIn("forwards the Printer's numeric `code`", SPEC_10)
        self.assertIn("omits `viewer_id`", SPEC_10)
        self.assertIn("does not dial", SPEC_08)
        self.assertIn("A capable Printer dials", SPEC_08)

    def test_print_job_download_failure_example_uses_the_401_code(self):
        self.assertIn('"errno":2264940562', SPEC_07)
        self.assertNotIn('"errno":2264940549,"reason":"download gcode', SPEC_07)

    def test_export_cancellation_and_file_start_failure_are_mapped(self):
        self.assertIn("84004014", SPEC_07)
        self.assertIn("2214608916", SPEC_10)
        self.assertIn("2264940549", SPEC_10)
        for code, decimal in (("84004014", 2214608916), ("87004005", 2264940549)):
            with self.subTest(code=code):
                self.assertEqual(int(code, 16), decimal)
                self.assertIn(code, SPEC_14)
                self.assertIn(code, {entry["key"] for entry in CATALOG_JSON["dialog"]})

    def test_timelapse_and_live_view_codes_are_in_the_dialog_catalogue(self):
        keys = {entry["key"] for entry in CATALOG_JSON["dialog"]}
        for code in ("87004010", "8700401A", "8700401B"):
            with self.subTest(code=code):
                self.assertIn(code, keys)
                self.assertIn(code, SPEC_14)

    def test_transfer_credential_code_is_distinct_from_connector_revoked(self):
        self.assertNotEqual(TRANSFER_CREDENTIAL_INVALID, CONNECTOR_REVOKED)
        self.assertEqual(int("87004012", 16), TRANSFER_CREDENTIAL_INVALID)
        self.assertEqual(int("87004004", 16), CONNECTOR_REVOKED)


if __name__ == "__main__":
    unittest.main()
