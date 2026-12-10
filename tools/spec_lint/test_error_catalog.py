"""Check the machine-readable English catalogue against the specification."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
CHAPTER = ROOT / "opcp" / "14-error-identifiers.md"
CATALOG = ROOT / "catalogs" / "opcp_errors_en.json"
DIALOG_ROW = re.compile(r"^\|\s*`([0-9A-F]{8})`\s*\|\s*(.*?)\s*\|", re.MULTILINE)
HMS_ROW = re.compile(
    r"^\|\s*`0x[0-9A-F]{8}`\s*\|\s*`0x[0-9A-F]{8}`\s*\|"
    r"\s*`([0-9A-F]{16})`\s*\|[^|]*\|\s*(.*?)\s*\|",
    re.MULTILINE,
)


class ErrorCatalogTest(unittest.TestCase):
    def test_catalog_matches_specification(self):
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
        chapter = CHAPTER.read_text(encoding="utf-8")
        self.assertEqual(catalog["schema_version"], 1)
        self.assertEqual(catalog["locale"], "en")
        for name, pattern in (("dialog", DIALOG_ROW), ("hms", HMS_ROW)):
            with self.subTest(channel=name):
                rows = pattern.findall(chapter)
                self.assertTrue(rows, f"No {name} rows found in specification")
                self.assertEqual(len(rows), len(dict(rows)), "Duplicate keys in specification")
                entries = catalog[name]
                actual = {entry["key"]: entry["message"] for entry in entries}
                self.assertEqual(len(entries), len(actual), "Duplicate keys in catalogue")
                self.assertEqual(actual, dict(rows))


if __name__ == "__main__":
    unittest.main()
