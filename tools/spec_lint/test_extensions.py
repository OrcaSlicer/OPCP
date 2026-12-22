"""Schema checks for extensions: the object that holds one named entry per extension, and system.ext_cmd, the
command for one of them (OPCP, Versioning and extensions: Extensions)."""

import json
import pathlib
import unittest

from jsonschema import Draft202012Validator

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8"))
MESSAGE = Draft202012Validator(SCHEMA)
MANIFEST = Draft202012Validator({"$schema": SCHEMA["$schema"], "$defs": SCHEMA["$defs"],
                                 "$ref": "#/$defs/CapabilityManifest"})

A = {"format": "acme.v1", "custom_capabilities": {"support_xxx_feature": True}, "result": "own", "list": [1, None]}
B = {"running_hours": 11}
BOTH = {"my_ext_a": A, "my_ext_b": B}


def status(extensions):
    return {"print": {"command": "push_status", "sequence_id": "31000", "msg": 1, "extensions": extensions}}


def manifest(extensions):
    return {"protocol_version": "1.1.0", "schema_version": "1.1.0", "capabilities": {"flags": {}},
            "extensions": extensions}


def manifest_reply(extensions):
    return {"info": {"command": "get_capabilities", "sequence_id": "20004", "result": 0, **manifest(extensions)}}


def command(extension=None, **fields):
    """A system.ext_cmd, a request without result and a reply with it."""
    own = {} if extension is None else {"extension": extension}
    return {"system": {"command": "ext_cmd", "sequence_id": "20031", **fields, **own}}


class ExtensionsTests(unittest.TestCase):
    def assert_everywhere(self, extensions, valid):
        """In status and in the manifest, which is also checked on its own."""
        self.assertEqual(MESSAGE.is_valid(status(extensions)), valid)
        self.assertEqual(MESSAGE.is_valid(manifest_reply(extensions)), valid)
        self.assertEqual(MANIFEST.is_valid(manifest(extensions)), valid)

    def test_any_number_of_named_extensions_with_any_content(self):
        for extensions in ({}, {"my_ext_a": {}}, {"my_ext_a": A}, BOTH):
            with self.subTest(extensions=extensions):
                self.assert_everywhere(extensions, True)

    def test_extensions_is_an_object_of_objects(self):
        for extensions in ("text", 1, None, [BOTH], [{"id": "my_ext_a"}],
                           {"my_ext_a": "text"}, {"my_ext_a": None}, {"my_ext_a": [B]}, {**BOTH, "my_ext_c": 1}):
            with self.subTest(extensions=extensions):
                self.assert_everywhere(extensions, False)

    def test_names(self):
        for name in ("acme", "my_ext_a", "my-ext-a", "orcasonar.timelapse", "3dlabs"):
            with self.subTest(name=name):
                self.assert_everywhere({name: B}, True)
                self.assertTrue(MESSAGE.is_valid(command({"name": name, "action": "run"})))
                self.assertTrue(MESSAGE.is_valid(command({"name": "acme", "action": name})))
        for name in ("", " ", "My_Ext", "my ext", "_ext", "ext/a", "ext\nb"):
            with self.subTest(name=name):
                self.assert_everywhere({name: B}, False)
                self.assertFalse(MESSAGE.is_valid(command({"name": name, "action": "run"})))
                self.assertFalse(MESSAGE.is_valid(command({"name": "acme", "action": name})))

    def test_a_command_and_its_reply_name_the_extension_and_the_action(self):
        full = {"name": "acme", "action": "purge_nozzle", "length_mm": 40, "result": "own", "list": [1, None]}
        for fields in ({}, {"result": 0}, {"result": -19, "reason": "unknown action"}):
            with self.subTest(fields=fields):
                self.assertTrue(MESSAGE.is_valid(command(full, **fields)))
                for extension in ({}, {"name": "acme"}, {"action": "purge_nozzle"}, {"name": 1, "action": "run"},
                                  {"name": "acme", "action": None}, "acme", [full]):
                    with self.subTest(extension=extension):
                        self.assertFalse(MESSAGE.is_valid(command(extension, **fields)))

    def test_only_an_error_reply_may_lack_the_extension(self):
        self.assertFalse(MESSAGE.is_valid(command()))
        self.assertFalse(MESSAGE.is_valid(command(result=0)))
        self.assertTrue(MESSAGE.is_valid(command(result=-19, reason="invalid action")))

    def test_names_outside_the_protocol_are_rejected(self):
        for namespace, name in (("print", "purge_nozzle"), ("print", "PAUSE"), ("print", "set_fna"), ("camera", "move"),
                                ("print", "ext_cmd"), ("system", "ext_acme_purge_nozzle"), ("system", "extension")):
            with self.subTest(namespace=namespace, name=name):
                self.assertFalse(MESSAGE.is_valid({namespace: {"command": name, "sequence_id": "1",
                                                               "extension": {"name": "acme", "action": "run"}}}))


if __name__ == "__main__":
    unittest.main()
