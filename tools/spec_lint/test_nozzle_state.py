"""Tests for the additive print.push_status.nozzle_state field and its traces.

Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'

The stdlib-only classes below check trace ordering, the fixture's reference semantics and the
schema's declared shape. They do not implement a JSON Schema validator and do not claim to
validate the full production schema. The jsonschema-backed class adds full schema validation
when the package is installed and is skipped otherwise.
"""
import copy
import json
import pathlib
import unittest

try:
    import jsonschema
except ImportError:  # CI does not install the package; only the schema checks are skipped.
    jsonschema = None

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "orca_printer_comm_v1_1.schema.json"
TOPOLOGY_SCHEMA = ROOT / "orca_topology_v1.schema.json"
GOLDEN = ROOT / "golden" / "09_nozzle_state.jsonl"
NEGATIVE = ROOT / "negative" / "08_nozzle_state.jsonl"
LEGACY_NOZZLE_FIELDS = ("nozzle_diameter", "nozzle_type")


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def status_body(record):
    """Return the print.push_status body of a trace record, or None for another namespace."""
    body = record.get("message", {}).get("print")
    if isinstance(body, dict) and body.get("command") == "push_status":
        return body
    return None


class SemanticReject(Exception):
    """A trace is structurally fine but violates a rule that JSON Schema cannot express."""


def merge_fields(target, source):
    """Merge JSON object fields, recursing into nested objects; arrays replace."""
    for key, value in source.items():
        if key == "nozzle_state":
            continue
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            nested = copy.deepcopy(target[key])
            merge_fields(nested, value)
            target[key] = nested
        else:
            target[key] = copy.deepcopy(value)


def apply_report(state, body):
    """Apply one push_status body to a narrow reference state.

    Only nozzle_state is modelled. Omitting it leaves the previous value alone. When present,
    tools is replaced wholesale by an array, null or []; duplicate tool IDs are rejected before
    the candidate state is committed. Other print fields are merged so the trace context is kept.
    This is not a schema validator.
    """
    candidate = copy.deepcopy(state)
    if body.get("msg") == 0:
        candidate.pop("nozzle_state", None)
        for key in LEGACY_NOZZLE_FIELDS:
            candidate.pop(key, None)
    merge_fields(candidate, body)
    if "nozzle_state" in body:
        update = body["nozzle_state"]
        if not isinstance(update, dict) or "tools" not in update:
            raise ValueError("nozzle_state must be an object with tools")
        tools = update["tools"]
        if tools is None:
            replacement = {"tools": None}
        elif isinstance(tools, list):
            ids = []
            entries = []
            for entry in tools:
                if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                    raise ValueError("each tool entry must be an object with a string id")
                ids.append(entry["id"])
                entries.append(copy.deepcopy(entry))
            if len(ids) != len(set(ids)):
                raise SemanticReject("duplicate nozzle tool id")
            replacement = {"tools": entries}
        else:
            raise ValueError("tools must be null or an array")
        candidate["nozzle_state"] = replacement
    return candidate


class NozzleSession:
    """A small modeled session for the connection, full-snapshot and fallback rules.

    It tracks only nozzle_state, the legacy nozzle fields and the current connection's
    manifest. A diff before the first full snapshot is discarded and requests a full
    snapshot; it changes neither the status nor the record of accepted nozzle_state.
    A rejected update likewise changes nothing. Only an accepted nozzle_state disables
    manifest fallback for the connection. Once it has been seen, a later full snapshot
    that omits it clears the stored state without enabling the older manifest; legacy
    values reported since that full snapshot may still be used. This is not a production
    client.
    """

    def __init__(self):
        self.manifest = None
        self.status = {}
        self.base_seen = False
        self.nozzle_state_seen = False
        self.needs_full_snapshot = False

    def start_connection(self, manifest=None):
        self.manifest = copy.deepcopy(manifest)
        self.status = {}
        self.base_seen = False
        self.nozzle_state_seen = False
        self.needs_full_snapshot = False

    def apply(self, body):
        if body.get("msg") == 1 and not self.base_seen:
            self.needs_full_snapshot = True
            return "discarded"
        new_status = apply_report(self.status, body)  # A rejection raises before any assignment.
        self.status = new_status
        if body.get("msg") == 0:
            self.base_seen = True
            self.needs_full_snapshot = False
        if "nozzle_state" in body:
            self.nozzle_state_seen = True
        return "accepted"

    def effective_diameter(self, tool_id="T0"):
        if not self.base_seen:
            return None
        state = self.status.get("nozzle_state")
        if state is not None:
            tools = state.get("tools")
            if tools is not None:
                for entry in tools:
                    if entry.get("id") == tool_id:
                        return entry.get("diameter_mm")
            return None
        legacy = self.status.get("nozzle_diameter")
        if tool_id == "T0" and legacy is not None:
            return legacy
        if not self.nozzle_state_seen:
            for entry in (self.manifest or {}).get("tools", []):
                if entry.get("id") == tool_id:
                    return (entry.get("nozzle") or {}).get("diameter_mm")
        return None


class TraceContract(unittest.TestCase):
    """Sequencing and base-snapshot checks that need no third-party package."""

    def assert_consecutive_steps(self, rows):
        self.assertEqual([row["step"] for row in rows], list(range(1, len(rows) + 1)))
        self.assertEqual({row["trace_id"] for row in rows}, {rows[0]["trace_id"]})
        sequence_ids = [int(body["sequence_id"]) for row in rows if (body := status_body(row)) is not None]
        self.assertEqual(sequence_ids, list(range(sequence_ids[0], sequence_ids[0] + len(sequence_ids))))

    def assert_base_before_diffs(self, rows):
        seen_base = False
        for n, row in enumerate(rows, 1):
            body = status_body(row)
            if body is None:
                continue
            with self.subTest(line=n, step=row["step"]):
                self.assertIn(body.get("msg"), (0, 1))
                if body["msg"] == 0:
                    seen_base = True
                else:
                    self.assertTrue(seen_base, "diff status before a full snapshot base")
        self.assertTrue(seen_base, "trace has no full snapshot base")

    def test_golden_trace_sequence_and_base(self):
        rows = records(GOLDEN)
        self.assert_consecutive_steps(rows)
        self.assert_base_before_diffs(rows)
        self.assertEqual(status_body(rows[0])["msg"], 0)

    def test_negative_trace_sequence_and_base(self):
        rows = records(NEGATIVE)
        self.assert_consecutive_steps(rows)
        self.assert_base_before_diffs(rows)
        self.assertEqual(rows[0]["expected_result"], "accept")
        self.assertEqual(status_body(rows[0])["msg"], 0)
        self.assertIsInstance(status_body(rows[0])["nozzle_state"]["tools"], list)


class ReferenceNozzleStateModel(unittest.TestCase):
    """Exercise the narrow reference merge, not the production schema."""

    def test_golden_full_change_unknown_empty_recovery(self):
        bodies = [body for row in records(GOLDEN) if (body := status_body(row)) is not None]
        self.assertEqual([body["msg"] for body in bodies], [0, 1, 1, 1, 0])

        state = apply_report({}, bodies[0])
        self.assertEqual(state["nozzle_state"], {"tools": [
            {"id": "T0", "diameter_mm": 0.4, "material": "brass", "flow_class": "standard"},
            {"id": "T1", "diameter_mm": 0.25, "material": "hardened_steel", "flow_class": "high_flow"},
        ]})

        state = apply_report(state, bodies[1])
        self.assertEqual(state["nozzle_state"], {"tools": [
            {"id": "T0", "diameter_mm": 0.25, "material": "hardened_steel", "flow_class": "tpu_high_flow"},
            {"id": "T1", "diameter_mm": None, "material": None, "flow_class": "high_flow"},
        ]})

        state = apply_report(state, bodies[2])
        self.assertEqual(state["nozzle_state"], {"tools": None})

        state = apply_report(state, bodies[3])
        self.assertEqual(state["nozzle_state"], {"tools": []})

        state = apply_report(state, bodies[4])
        self.assertEqual(state["nozzle_state"], {"tools": [
            {"id": "T0", "diameter_mm": 0.25, "material": "hardened_steel", "flow_class": "tpu_high_flow"},
            {"id": "T1", "diameter_mm": 0.25, "material": "tungsten_carbide", "flow_class": "e3d_high_flow"},
        ]})

    def test_omitted_nozzle_state_leaves_the_previous_value(self):
        state = apply_report({}, {"command": "push_status", "msg": 1, "nozzle_state": {"tools": [{"id": "T0"}]}})
        state = apply_report(state, {"command": "push_status", "msg": 1, "mc_percent": 5})
        self.assertEqual(state["nozzle_state"], {"tools": [{"id": "T0"}]})

    def test_negative_duplicate_ids_are_rejected_without_a_state_change(self):
        rows = records(NEGATIVE)
        base = apply_report({}, status_body(rows[0]))
        self.assertEqual(len(base["nozzle_state"]["tools"]), 2)
        semantic_rows = [row for row in rows if row["expected_result"] == "semantic_reject"]
        self.assertTrue(semantic_rows)
        for row in semantic_rows:
            before = copy.deepcopy(base)
            with self.subTest(step=row["step"]):
                with self.assertRaises(SemanticReject):
                    apply_report(base, status_body(row))
                self.assertEqual(base, before)


class ConnectionFullAndFallbackModel(unittest.TestCase):
    """Model the connection, full-snapshot and legacy/manifest fallback rules."""

    @staticmethod
    def full(**fields):
        return {"command": "push_status", "msg": 0, **fields}

    @staticmethod
    def diff(**fields):
        return {"command": "push_status", "msg": 1, **fields}

    def test_full_without_nozzle_state_clears_the_old_value(self):
        state = apply_report({}, self.full(nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        state = apply_report(state, self.full(gcode_state="IDLE"))
        self.assertNotIn("nozzle_state", state)

    def test_diff_without_nozzle_state_retains_the_old_value(self):
        state = apply_report({}, self.full(nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        state = apply_report(state, self.diff(mc_percent=5))
        self.assertEqual(state["nozzle_state"], {"tools": [{"id": "T0", "diameter_mm": 0.25}]})

    def test_new_connection_clears_old_status_and_uses_the_new_manifest(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.full(nozzle_diameter=0.6,
                                nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        self.assertEqual(session.effective_diameter(), 0.25)

        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.8}}]})
        self.assertNotIn("nozzle_state", session.status)
        self.assertFalse(session.nozzle_state_seen)
        session.apply(self.full(gcode_state="IDLE"))
        self.assertEqual(session.effective_diameter(), 0.8)

    def test_manifest_fallback_is_allowed_before_nozzle_state_is_seen(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.full(gcode_state="IDLE"))
        self.assertEqual(session.effective_diameter(), 0.4)

    def test_legacy_diameter_applies_to_t0_while_other_tools_use_manifest(self):
        session = NozzleSession()
        session.start_connection({"tools": [
            {"id": "T0", "nozzle": {"diameter_mm": 0.4}},
            {"id": "T1", "nozzle": {"diameter_mm": 0.8}},
        ]})
        session.apply(self.full(nozzle_diameter=0.6))
        self.assertEqual(session.effective_diameter("T0"), 0.6)
        self.assertEqual(session.effective_diameter("T1"), 0.8)

    def test_full_clear_after_nozzle_state_was_seen_leaves_t1_unknown(self):
        session = NozzleSession()
        session.start_connection({"tools": [
            {"id": "T0", "nozzle": {"diameter_mm": 0.4}},
            {"id": "T1", "nozzle": {"diameter_mm": 0.8}},
        ]})
        session.apply(self.full(nozzle_state={"tools": [
            {"id": "T0", "diameter_mm": 0.25},
            {"id": "T1", "diameter_mm": 0.6},
        ]}))
        self.assertEqual(session.effective_diameter("T1"), 0.6)
        session.apply(self.full(gcode_state="IDLE"))
        self.assertIsNone(session.effective_diameter("T0"))
        self.assertIsNone(session.effective_diameter("T1"))  # manifest fallback is disabled
        session.apply(self.diff(nozzle_diameter=0.6))
        self.assertEqual(session.effective_diameter("T0"), 0.6)
        self.assertIsNone(session.effective_diameter("T1"))  # scalar legacy is T0 only

    def test_later_full_without_nozzle_state_disables_manifest_fallback_but_allows_new_legacy(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.full(nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        session.apply(self.full(gcode_state="IDLE"))
        self.assertIsNone(session.effective_diameter())  # manifest predates the cleared nozzle state
        session.apply(self.diff(nozzle_diameter=0.6))
        self.assertEqual(session.effective_diameter(), 0.6)  # legacy supplied since that full

    def test_pre_base_nozzle_diff_is_discarded_then_full_allows_manifest_fallback(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        result = session.apply(self.diff(nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        self.assertEqual(result, "discarded")
        self.assertTrue(session.needs_full_snapshot)
        self.assertEqual(session.status, {})
        self.assertFalse(session.nozzle_state_seen)

        session.apply(self.full(gcode_state="IDLE"))
        self.assertFalse(session.needs_full_snapshot)
        self.assertEqual(session.effective_diameter("T0"), 0.4)

    def test_rejected_duplicate_ids_do_not_disable_manifest_fallback(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.full(gcode_state="IDLE"))
        before = copy.deepcopy(session.status)
        with self.assertRaises(SemanticReject):
            session.apply(self.diff(nozzle_state={"tools": [
                {"id": "T0", "diameter_mm": 0.25},
                {"id": "T0", "diameter_mm": 0.3},
            ]}))
        self.assertEqual(session.status, before)
        self.assertFalse(session.nozzle_state_seen)
        self.assertEqual(session.effective_diameter("T0"), 0.4)

    def test_legacy_before_the_latest_full_is_not_used(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.diff(nozzle_diameter=0.6))
        self.assertTrue(session.needs_full_snapshot)
        self.assertEqual(session.status, {})
        self.assertIsNone(session.effective_diameter())  # no base snapshot yet
        session.apply(self.full(gcode_state="IDLE"))
        self.assertFalse(session.needs_full_snapshot)
        self.assertEqual(session.effective_diameter(), 0.4)  # pre-full legacy discarded; manifest allowed
        session.apply(self.diff(nozzle_diameter=0.6))
        self.assertEqual(session.effective_diameter(), 0.6)

    def test_nozzle_state_precedence_and_explicit_unknown_block_fallback(self):
        session = NozzleSession()
        session.start_connection({"tools": [{"id": "T0", "nozzle": {"diameter_mm": 0.4}}]})
        session.apply(self.full(nozzle_diameter=0.6,
                                nozzle_state={"tools": [{"id": "T0", "diameter_mm": 0.25}]}))
        self.assertEqual(session.effective_diameter(), 0.25)
        session.apply(self.diff(nozzle_diameter=0.8, mc_percent=5))
        self.assertEqual(session.effective_diameter(), 0.25)
        session.apply(self.diff(nozzle_state={"tools": [{"id": "T0", "diameter_mm": None}]}))
        self.assertIsNone(session.effective_diameter())  # explicit unknown, no fallback
        session.apply(self.diff(nozzle_state={"tools": []}))
        self.assertIsNone(session.effective_diameter())


class NozzleStateSchemaShape(unittest.TestCase):
    """Check the declared field contracts by inspecting the loaded JSON, without a validator."""

    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        cls.topology = json.loads(TOPOLOGY_SCHEMA.read_text(encoding="utf-8"))

    def nozzle_state(self):
        print_schema = self.schema["$defs"]["PrintPushStatus"]["properties"]["print"]
        return print_schema["properties"]["nozzle_state"], print_schema

    def tools_branches(self):
        nozzle_state, _ = self.nozzle_state()
        return nozzle_state["properties"]["tools"]["oneOf"]

    def array_branch(self):
        return next(branch for branch in self.tools_branches() if branch.get("type") == "array")

    def test_field_is_optional_and_requires_tools(self):
        nozzle_state, print_schema = self.nozzle_state()
        self.assertNotIn("nozzle_state", print_schema.get("required", []))
        self.assertEqual(nozzle_state["type"], "object")
        self.assertEqual(nozzle_state["required"], ["tools"])
        self.assertTrue(nozzle_state["additionalProperties"])

    def test_tools_is_null_or_an_array(self):
        branches = self.tools_branches()
        self.assertEqual(len(branches), 2)
        self.assertIn({"type": "null"}, branches)
        array_branch = self.array_branch()
        self.assertEqual(array_branch["type"], "array")
        self.assertNotIn("uniqueItems", array_branch)

    def test_entry_requires_id_with_the_topology_pattern(self):
        entry = self.array_branch()["items"]
        self.assertEqual(entry["type"], "object")
        self.assertEqual(entry["required"], ["id"])
        self.assertTrue(entry["additionalProperties"])
        self.assertEqual(entry["properties"]["id"]["pattern"],
                         self.topology["$defs"]["ToolId"]["pattern"])
        self.assertEqual(entry["properties"]["id"]["pattern"], "^T[0-9]+$")

    def test_optional_facts_allow_unknown_values(self):
        entry = self.array_branch()["items"]["properties"]
        self.assertCountEqual(entry["diameter_mm"]["type"], ["number", "null"])
        self.assertEqual(entry["diameter_mm"]["exclusiveMinimum"], 0)
        for name in ("material", "flow_class"):
            self.assertCountEqual(entry[name]["type"], ["string", "null"])
            self.assertEqual(entry[name]["minLength"], 1)


@unittest.skipUnless(jsonschema, "jsonschema is not installed")
class NozzleStateJsonSchema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        cls.validator = jsonschema.Draft202012Validator(schema)

    def errors(self, nozzle_state, *, present=True):
        print_body = {"command": "push_status", "sequence_id": "1", "msg": 1, "gcode_state": "IDLE"}
        if present:
            print_body["nozzle_state"] = nozzle_state
        return list(self.validator.iter_errors({"print": print_body}))

    def assert_valid(self, nozzle_state):
        self.assertEqual(self.errors(nozzle_state), [])

    def assert_invalid(self, nozzle_state):
        self.assertNotEqual(self.errors(nozzle_state), [])

    def test_golden_trace_validates(self):
        rows = records(GOLDEN)
        self.assertTrue(rows)
        for n, rec in enumerate(rows, 1):
            with self.subTest(line=n, step=rec["step"]):
                self.assertEqual(list(self.validator.iter_errors(rec["message"])), [])

    def test_negative_trace_expectations(self):
        rows = records(NEGATIVE)
        self.assertTrue(rows)
        for n, rec in enumerate(rows, 1):
            errors = list(self.validator.iter_errors(rec["message"]))
            with self.subTest(line=n, step=rec["step"], expected_result=rec["expected_result"]):
                if rec["expected_result"] == "reject_schema":
                    self.assertNotEqual(errors, [])
                elif rec["expected_result"] == "accept":
                    self.assertEqual(errors, [])
                else:
                    self.assertEqual(rec["expected_result"], "semantic_reject")
                    self.assertEqual(errors, [])

    def test_tools_null_and_empty_are_valid_and_distinct(self):
        self.assert_valid({"tools": None})
        self.assert_valid({"tools": []})

    def test_entry_facts_may_be_known_unknown_or_open(self):
        self.assert_valid({"tools": [{"id": "T0", "diameter_mm": 0.25, "material": "brass", "flow_class": "standard"}]})
        self.assert_valid({"tools": [{"id": "T0", "diameter_mm": None, "material": None, "flow_class": None}]})
        self.assert_valid({"tools": [{"id": "T0", "material": "a material name with spaces"}]})
        self.assert_valid({"tools": [{"id": "T0", "future_fact": {"value": 1}}]})

    def test_diameter_must_be_positive(self):
        self.assert_invalid({"tools": [{"id": "T0", "diameter_mm": 0}]})
        self.assert_invalid({"tools": [{"id": "T0", "diameter_mm": -0.4}]})

    def test_id_uses_the_topology_pattern(self):
        self.assert_valid({"tools": [{"id": "T0"}, {"id": "T1"}, {"id": "T01"}]})
        self.assert_invalid({"tools": [{"id": "T-1"}]})
        self.assert_invalid({"tools": [{"id": "t0"}]})
        self.assert_invalid({"tools": [{"id": ""}]})

    def test_empty_material_and_flow_class_are_invalid(self):
        self.assert_invalid({"tools": [{"id": "T0", "material": ""}]})
        self.assert_invalid({"tools": [{"id": "T0", "flow_class": ""}]})

    def test_tools_is_required_and_must_be_null_or_an_array_of_objects(self):
        self.assert_invalid({})
        self.assert_invalid({"tools": {}})
        self.assert_invalid({"tools": ["T0"]})
        self.assert_invalid({"tools": [{}]})
        self.assert_invalid({"tools": [{"id": "T0"}, None]})

    def test_duplicate_ids_are_schema_valid_but_semantically_invalid(self):
        self.assert_valid({"tools": [{"id": "T0", "diameter_mm": 0.25}, {"id": "T0", "diameter_mm": 0.4}]})
        self.assert_valid({"tools": [{"id": "T01"}, {"id": "T1"}]})


if __name__ == "__main__":
    unittest.main()
