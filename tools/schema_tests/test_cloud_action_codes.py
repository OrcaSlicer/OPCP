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


def documented_action_rows(text):
    """Return status/code rows with their condition labels and client action."""
    rows = []
    for line in text.splitlines():
        match = re.match(r"^\| (\d{3}) \| `(\d+)` \| (.+?) \| (.+?) \|$", line)
        if match:
            rows.append((int(match[1]), int(match[2]), match[3], match[4]))
    return rows


def codes_for(rows, status, condition):
    return {code for row_status, code, labels in rows
            if row_status == status and f"`{condition}`" in labels}


def action_for(rows, status, code):
    return next(action for row_status, row_code, _, action in rows
                if row_status == status and row_code == code)


def cloud_condition_mappings():
    """Return Cloud condition labels mapped to the one code for that row."""
    mapping = {}
    for line in CATALOGUE.splitlines():
        match = re.match(r"^\| (.+?) \| (.+?) \|$", line)
        if not match:
            continue
        conditions = re.findall(r"`([A-Z][A-Z0-9_]+)`", match[1])
        codes = re.findall(r"`([0-9A-F]{8})`", match[2])
        if not conditions:
            continue
        if len(codes) == 1:
            for condition in conditions:
                mapping[condition] = int(codes[0], 16)
        elif len(codes) == len(conditions):
            for condition, code in zip(conditions, codes):
                mapping[condition] = int(code, 16)
    return mapping


NEW_CLOUD_CONDITION_CODES = {
    "FILE_DOWNLOAD_BUSY": 0x8400400F,
    "FILE_CHANGED": 0x8400400B,
    "FILE_DOWNLOAD_PRINTING": 0x84004010,
    "FILE_DOWNLOAD_UNSUPPORTED": 0x84004011,
    "FILE_NOT_FOUND": 0x84004001,
    "FILE_TOO_LARGE": 0x8400400A,
    "FILE_DOWNLOAD_DISABLED": 0x80004009,
    "FILE_DOWNLOAD_NOT_CONFIGURED": 0x80004009,
    "FILE_EXPORT_DISABLED": 0x80004009,
    "FILE_EXPORT_NOT_CONFIGURED": 0x80004009,
    "FILE_DOWNLOAD_TOKEN_INVALID": 0x87004012,
    "FILE_DOWNLOAD_EXPIRED": 0x87004012,
    "FILE_EXPORT_TICKET_INVALID": 0x87004012,
    "FILE_EXPORT_CANCELLED": 0x84004014,
    "FILES_OP_FAILED": 0x87004005,
    "UNAUTHORIZED": 0x87004002,
    "USER_NOT_FOUND": 0x8700401B,
    "TEAM_GRANTED": 0x87004022,
}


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
            (CLIENT, 403, "FILE_DOWNLOAD_TOKEN_INVALID", 0x87004012),
            (CLIENT, 403, "FILE_EXPORT_TICKET_INVALID", 0x87004012),
            (CLIENT, 404, "NOT_FOUND", 0x8000400D),
            (CLIENT, 404, "USER_NOT_FOUND", 0x8700401B),
            (CLIENT, 404, "FILE_NOT_FOUND", 0x84004001),
            (CLIENT, 409, "PRINTER_BUSY", 0x80004005),
            (CLIENT, 409, "CONNECTOR_OFFLINE", 0x8700400B),
            (CLIENT, 409, "TEAM_GRANTED", 0x87004022),
            (CLIENT, 409, "AUDIT_WARNINGS", 0x84004013),
            (CLIENT, 409, "FILE_DOWNLOAD_BUSY", 0x8400400F),
            (CLIENT, 409, "FILE_CHANGED", 0x8400400B),
            (CLIENT, 409, "FILE_DOWNLOAD_PRINTING", 0x84004010),
            (CLIENT, 409, "FILE_DOWNLOAD_UNSUPPORTED", 0x84004011),
            (CLIENT, 410, "FILE_DOWNLOAD_EXPIRED", 0x87004012),
            (CLIENT, 410, "FILE_EXPORT_CANCELLED", 0x84004014),
            (CLIENT, 413, "FILE_TOO_LARGE", 0x8400400A),
            (CLIENT, 502, "FILES_OP_FAILED", 0x87004005),
            (CLIENT, 429, "RATE_LIMITED", 0x8700400E),
            (CLIENT, 429, "PAIRING_CODE_LIMIT_REACHED", 0x87004017),
            (CLIENT, 429, "VIEWER_LIMIT", 0x86004005),
            (CLIENT, 503, "TEMPORARILY_UNAVAILABLE", 0x87004001),
            (CLIENT, 503, "PRINTER_RELAY_NOT_CONFIGURED", 0x80004009),
            (CLIENT, 503, "FILE_DOWNLOAD_DISABLED", 0x80004009),
            (CLIENT, 503, "FILE_DOWNLOAD_NOT_CONFIGURED", 0x80004009),
            (CLIENT, 503, "PRINT_JOB_UPLOAD_NOT_CONFIGURED", 0x87004018),
            (PRINTER, 503, "PRINTER_RELAY_NOT_CONFIGURED", 0x80004009),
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
            (CLIENT, 404, ("NOT_FOUND", "USER_NOT_FOUND", "FILE_NOT_FOUND")),
            (CLIENT, 409, ("PRINTER_BUSY", "CONNECTOR_OFFLINE", "TEAM_GRANTED",
                           "AUDIT_WARNINGS", "FILE_DOWNLOAD_BUSY", "FILE_CHANGED",
                           "FILE_DOWNLOAD_PRINTING", "FILE_DOWNLOAD_UNSUPPORTED")),
            (CLIENT, 410, ("FILE_DOWNLOAD_EXPIRED", "FILE_EXPORT_CANCELLED")),
            (CLIENT, 429, ("RATE_LIMITED", "PAIRING_CODE_LIMIT_REACHED", "VIEWER_LIMIT")),
            (CLIENT, 502, ("RELAY_ERROR", "FILES_OP_FAILED")),
            (CLIENT, 503, ("TEMPORARILY_UNAVAILABLE", "PRINTER_RELAY_NOT_CONFIGURED",
                           "PRINT_JOB_UPLOAD_NOT_CONFIGURED")),
        ):
            with self.subTest(status=status, conditions=conditions):
                rows = documented_rows(document)
                codes = [next(iter(codes_for(rows, status, condition))) for condition in conditions]
                self.assertEqual(len(codes), len(set(codes)))

    def test_new_cloud_conditions_map_to_catalogued_codes(self):
        mappings = cloud_condition_mappings()
        for condition, code in NEW_CLOUD_CONDITION_CODES.items():
            with self.subTest(condition=condition):
                self.assertEqual(mappings.get(condition), code)
                self.assertIn(f"{code:08X}", dialog_catalogue_keys())
                self.assertIn(f"{code:08X}", catalogue_json_keys())

    def test_timelapse_and_live_view_codes_are_catalogued(self):
        for code, decimal in (("8700401A", 2264940570), ("8700400B", 2264940555),
                              ("87004010", 2264940560)):
            with self.subTest(code=code):
                self.assertIn(code, dialog_catalogue_keys())
                self.assertIn(code, catalogue_json_keys())
                self.assertIn(str(decimal), CLIENT + CATALOGUE)

    def test_decimal_forms_match_the_documented_hex_codes(self):
        for hexcode, decimal in (
            ("80004009", 2147500041),
            ("84004001", 2214608897),
            ("8400400A", 2214608906),
            ("8400400B", 2214608907),
            ("8400400F", 2214608911),
            ("84004010", 2214608912),
            ("84004011", 2214608913),
            ("84004014", 2214608916),
            ("87004005", 2264940549),
            ("87004010", 2264940560),
            ("87004012", 2264940562),
            ("8700401A", 2264940570),
            ("8700401B", 2264940571),
        ):
            with self.subTest(hexcode=hexcode):
                self.assertEqual(int(hexcode, 16), decimal)
                self.assertIn(str(decimal), CLIENT)

    def test_credential_401_actions_are_distinct(self):
        rows = documented_action_rows(CLIENT)
        account = action_for(rows, 401, 0x87004002)
        view = action_for(rows, 401, 0x87004010)
        transfer = action_for(rows, 401, 0x87004012)
        self.assertIn("refresh", account.lower())
        self.assertIn("remint", view.lower())
        self.assertIn("stop", transfer.lower())
        self.assertIn("restart", transfer.lower())
        self.assertEqual(len({account, view, transfer}), 3)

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
        for status, condition, rest_code, relay_code in (
            (400, "VALIDATION_ERROR", 0x80004004, 0x87004021),
            (403, "FORBIDDEN", 0x8000400C, 0x8000400C),
            (429, "RATE_LIMITED", 0x8700400E, 0x8700400E),
            (409, "CONNECTOR_OFFLINE", 0x8700400B, 0x8700400B),
        ):
            with self.subTest(condition=condition):
                self.assertEqual(codes_for(rows, status, condition), {rest_code})
                self.assertRegex(CLIENT, rf"\| `{condition}` \| `{relay_code}` \|")
                self.assertRegex(CATALOGUE, rf"(?m)^\| `{relay_code:08X}` \|")

    def test_relay_validation_code_differs_from_a_printer_refusal(self):
        self.assertIn("| Cloud relay reply `VALIDATION_ERROR` | `87004021` |", CATALOGUE)
        self.assertNotRegex(CLIENT, r"\| `VALIDATION_ERROR` \| `2147500036` \|")


if __name__ == "__main__":
    unittest.main()
