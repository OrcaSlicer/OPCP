"""Tests for check_json.py. Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_json  # noqa: E402


class DuplicateJsonKeys(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_valid_files_have_no_problems(self):
        self.write("a.schema.json", '{"a": 1, "b": {"c": [1, 2]}}')
        self.write("traces/t.jsonl", '{"a": 1}\n{"a": 2, "b": 3}\n')
        self.write("doc.md", '```json\n{"a": 1}\n```\n')
        self.assertEqual(check_json.check_tree(self.root), [])

    def test_duplicate_key_in_object_is_reported(self):
        self.write("a.schema.json", '{"a": 1, "a": 2}')
        errors = check_json.check_tree(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("duplicate object key 'a'", errors[0])

    def test_duplicate_key_nested_in_jsonl_line_is_reported(self):
        self.write("traces/t.jsonl", '{"a": {"x": 1, "x": 2}}\n')
        errors = check_json.check_tree(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("traces/t.jsonl:1", errors[0])
        self.assertIn("duplicate object key 'x'", errors[0])

    def test_duplicate_key_in_markdown_json_example_is_reported(self):
        self.write("doc.md", 'Text\n\n```json\n{"a": 1, "a": 2}\n```\n')
        errors = check_json.check_tree(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("doc.md:3", errors[0])
        self.assertIn("duplicate object key 'a'", errors[0])

    def test_invalid_json_is_reported(self):
        self.write("traces/t.jsonl", '{"a": }\n')
        errors = check_json.check_tree(self.root)
        self.assertEqual(len(errors), 1)
        self.assertIn("traces/t.jsonl:1", errors[0])


if __name__ == "__main__":
    unittest.main()
