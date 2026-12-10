"""Check the documented Cloud codes used for different client actions.

These checks compare specification tables, not a Cloud implementation.
"""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
PRINTER = (ROOT / "opcp/09-cloud-printer.md").read_text(encoding="utf-8")
CLIENT = (ROOT / "opcp/10-cloud-client.md").read_text(encoding="utf-8")
CATALOGUE = (ROOT / "opcp/14-error-identifiers.md").read_text(encoding="utf-8")
CATALOG_JSON = ROOT / "catalogs/opcp_errors_en.json"
DIALOG_ROW = re.compile(r"^\|\s*`([0-9A-F]{8})`\s*\|", re.MULTILINE)
INLINE_403 = re.compile(r"`403` with `(\d+)` \(`([A-Z0-9_]+)`")


def dialog_catalogue_keys():
    """Return the codes of chapter 14's dialog tables, not mapping rows."""
    return set(DIALOG_ROW.findall(CATALOGUE))


def catalogue_json_keys():
    catalogue = json.loads(CATALOG_JSON.read_text(encoding="utf-8"))
    return {entry["key"] for entry in catalogue["dialog"]}


def inline_client_errors():
    """Return the condition-to-code pairs of inline `403` client sentences."""
    return {condition: int(code) for code, condition in INLINE_403.findall(CLIENT)}


def documented_rows(text):
    """Return numeric status/code rows and their condition-label columns."""
    rows = []
    for line in text.splitlines():
        match = re.match(r"^\| (\d{3}) \| `(\d+)` \| (.+?) \|", line)
        if match:
            rows.append((int(match[1]), int(match[2]), match[3]))
    return rows


def codes_for(rows, status, condition):
    return {code for row_status, code, labels in rows
            if row_status == status and f"`{condition}`" in labels}


class CloudActionCodeTests(unittest.TestCase):
    def test_actionable_conditions_have_documented_catalogue_codes(self):
        cases = (
            (PRINTER, 400, "PAIRING_CODE_INVALID", 0x87004014),
            (PRINTER, 400, "VALIDATION_ERROR", 0x80004004),
            (PRINTER, 403, "PRINTERS_BETA_REQUIRED", 0x87004019),
            (PRINTER, 409, "PRINTER_LIMIT_REACHED", 0x87004015),
            (CLIENT, 403, "FORBIDDEN", 0x8000400C),
            (CLIENT, 403, "PRINTERS_BETA_REQUIRED", 0x87004019),
            (CLIENT, 403, "MFA_REQUIRED", 0x87004016),
            (CLIENT, 409, "PRINTER_BUSY", 0x80004005),
            (CLIENT, 409, "CONNECTOR_OFFLINE", 0x8700400B),
            (CLIENT, 409, "AUDIT_WARNINGS", 0x84004013),
            (CLIENT, 429, "RATE_LIMITED", 0x8700400E),
            (CLIENT, 429, "PAIRING_CODE_LIMIT_REACHED", 0x87004017),
            (CLIENT, 429, "VIEWER_LIMIT", 0x86004005),
            (CLIENT, 503, "TEMPORARILY_UNAVAILABLE", 0x87004001),
            (CLIENT, 503, "PRINTER_RELAY_NOT_CONFIGURED", 0x80004009),
            (CLIENT, 503, "PRINT_JOB_UPLOAD_NOT_CONFIGURED", 0x87004018),
        )
        for document, status, condition, code in cases:
            with self.subTest(status=status, condition=condition):
                self.assertEqual(codes_for(documented_rows(document), status, condition), {code})
                self.assertIn(f"{code:08X}", dialog_catalogue_keys())
                self.assertIn(f"{code:08X}", catalogue_json_keys())

    def test_different_actions_have_distinct_codes_for_the_same_status(self):
        for document, status, conditions in (
            (PRINTER, 400, ("PAIRING_CODE_INVALID", "VALIDATION_ERROR")),
            (CLIENT, 403, ("FORBIDDEN", "PRINTERS_BETA_REQUIRED", "MFA_REQUIRED")),
            (CLIENT, 409, ("PRINTER_BUSY", "CONNECTOR_OFFLINE", "AUDIT_WARNINGS")),
            (CLIENT, 429, ("RATE_LIMITED", "PAIRING_CODE_LIMIT_REACHED", "VIEWER_LIMIT")),
            (CLIENT, 503, ("TEMPORARILY_UNAVAILABLE", "PRINTER_RELAY_NOT_CONFIGURED",
                           "PRINT_JOB_UPLOAD_NOT_CONFIGURED")),
        ):
            with self.subTest(status=status, conditions=conditions):
                rows = documented_rows(document)
                codes = [next(iter(codes_for(rows, status, condition))) for condition in conditions]
                self.assertEqual(len(codes), len(set(codes)))

    def test_beta_required_inline_client_mapping_is_consistent(self):
        self.assertEqual(inline_client_errors().get("PRINTERS_BETA_REQUIRED"), 0x87004019)
        self.assertEqual(codes_for(documented_rows(CLIENT), 403, "PRINTERS_BETA_REQUIRED"),
                         {0x87004019})
        self.assertEqual(codes_for(documented_rows(CLIENT), 403, "FORBIDDEN"), {0x8000400C})
        self.assertNotEqual(inline_client_errors().get("PRINTERS_BETA_REQUIRED"), 0x8000400C)

    def test_invalid_file_export_root_has_an_explicit_mapping(self):
        self.assertIn("| File export `invalid_root` | `80004004` |", CATALOGUE)

    def test_relay_reply_codes_match_rest_conditions(self):
        rows = documented_rows(CLIENT)
        for status, condition, code in (
            (400, "VALIDATION_ERROR", 0x80004004),
            (403, "FORBIDDEN", 0x8000400C),
            (429, "RATE_LIMITED", 0x8700400E),
            (409, "CONNECTOR_OFFLINE", 0x8700400B),
        ):
            with self.subTest(condition=condition):
                self.assertEqual(codes_for(rows, status, condition), {code})
                self.assertRegex(CLIENT, rf"\| `{condition}` \| `{code}` \|")


if __name__ == "__main__":
    unittest.main()
