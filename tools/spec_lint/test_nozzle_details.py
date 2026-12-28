"""Tests for the optional device.nozzle.info[] fields `material` and `flow_class`.

Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'

jsonschema is optional, as it is for check_messages.py: the whole-message value checks are skipped when it
is absent, while the declared-shape and golden-trace checks still run.
"""
import json
import pathlib
import unittest

try:
    import jsonschema
except ImportError:  # CI's unittest step does not install the package; check_messages.py later does.
    jsonschema = None

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8"))
GOLDEN = ROOT / "golden" / "32_nozzle_details.jsonl"
ENTRY = SCHEMA["$defs"]["NozzleStatus"]["properties"]["info"]["items"]
FIELDS = ("material", "flow_class")


def nozzle_entries(record):
    nozzle = record.get("message", {}).get("print", {}).get("device", {}).get("nozzle")
    return nozzle.get("info", []) if isinstance(nozzle, dict) else []


class DeclaredFields(unittest.TestCase):
    def test_each_field_is_optional_and_an_open_non_empty_string_or_null(self):
        for field in FIELDS:
            with self.subTest(field=field):
                prop = ENTRY["properties"][field]
                self.assertNotIn(field, ENTRY.get("required", []))
                self.assertEqual(set(prop["type"]), {"string", "null"})
                self.assertGreaterEqual(prop.get("minLength", 0), 1)
                self.assertNotIn("enum", prop)
                self.assertNotIn("const", prop)


@unittest.skipUnless(jsonschema, "jsonschema is not installed")
class FieldValues(unittest.TestCase):
    """A whole push_status carries the entries; the schema decides what each optional field takes."""

    @classmethod
    def setUpClass(cls):
        cls.validator = jsonschema.Draft202012Validator(SCHEMA)

    def entry(self, **fields):
        # N/A keeps arbitrary material and flow strings from implying a contradicting type code.
        entry = {"id": 0, "diameter": 0.4, "type": "N/A"}
        entry.update(fields)
        return entry

    def valid(self, entries):
        report = {"print": {"command": "push_status", "msg": 0, "device": {"nozzle": {"info": entries}}},
                  "t_utc": 1760822700000}
        return not list(self.validator.iter_errors(report))

    def test_non_empty_strings_from_known_and_extended_vocabularies_are_accepted(self):
        for field, values in (
            ("material", ("brass", "hardened_steel", "tungsten_carbide", "acme_ceramic")),
            ("flow_class", ("standard", "high_flow", "tpu_high_flow", "e3d_high_flow", "ultra_high")),
        ):
            for value in values:
                with self.subTest(field=field, value=value):
                    self.assertTrue(self.valid([self.entry(**{field: value})]))

    def test_null_and_omitted_fields_are_accepted(self):
        self.assertTrue(self.valid([self.entry()]))
        for field in FIELDS:
            with self.subTest(field=field):
                self.assertTrue(self.valid([self.entry(**{field: None})]))

    def test_empty_strings_and_wrong_types_are_refused(self):
        for field in FIELDS:
            for value in ("", 0, 0.4, True, [], {}, ["brass"]):
                with self.subTest(field=field, value=value):
                    self.assertFalse(self.valid([self.entry(**{field: value})]))


class GoldenTrace(unittest.TestCase):
    """The trace shows canonical, extended, unknown and omitted details, and sends the array whole."""

    @classmethod
    def setUpClass(cls):
        cls.records = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_known_extended_unknown_and_omitted_details_appear(self):
        entries = [entry for record in self.records for entry in nozzle_entries(record)]
        for type_code, flow_class in (("HS01", "standard"), ("HH01", "high_flow"),
                                      ("HH01", "tpu_high_flow"), ("hardened_steel", "ultra_high")):
            with self.subTest(type=type_code, flow_class=flow_class):
                self.assertTrue(any(e.get("type") == type_code and e.get("flow_class") == flow_class for e in entries))
        self.assertTrue(any("material" in e and "flow_class" in e and e["material"] is None and e["flow_class"] is None
                            for e in entries))
        self.assertTrue(any("material" not in e and "flow_class" not in e for e in entries))

    def test_spares_and_a_whole_nozzle_array_are_reported(self):
        snapshot = next(record for record in self.records
                        if record["message"].get("print", {}).get("msg") == 0)["message"]["print"]
        nozzles = snapshot["device"]["nozzle"]["info"]
        mounted = {tool["hnow"] for tool in snapshot["device"]["extruder"]["info"] if tool.get("info", 0) & 8}
        self.assertTrue(any(e["id"] not in mounted and e.get("type") == "HH01" and e.get("flow_class") == "tpu_high_flow"
                            for e in nozzles))
        self.assertTrue(any(e["id"] not in mounted and "material" in e and "flow_class" in e
                            and e["material"] is None and e["flow_class"] is None for e in nozzles))
        last = self.records[-1]["message"]["print"]
        self.assertEqual(set(last["device"]), {"nozzle"})
        self.assertEqual([e["id"] for e in last["device"]["nozzle"]["info"]], [e["id"] for e in nozzles])

    @unittest.skipUnless(jsonschema, "jsonschema is not installed")
    def test_every_wire_message_matches_the_schema(self):
        validator = jsonschema.Draft202012Validator(SCHEMA)
        for record in self.records:
            if record["direction"] != "client_internal":
                with self.subTest(step=record["step"]):
                    self.assertFalse(list(validator.iter_errors(record["message"])))


if __name__ == "__main__":
    unittest.main()
