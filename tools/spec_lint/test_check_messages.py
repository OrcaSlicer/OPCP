"""Tests for check_messages.py. Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'"""

import json
import pathlib
import sys
import unittest

from jsonschema import Draft202012Validator

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_messages  # noqa: E402


class CheckMessagesTests(unittest.TestCase):
    def setUp(self):
        self._problems = check_messages.problems
        check_messages.problems = []
        self.addCleanup(setattr, check_messages, "problems", self._problems)

    def test_reply_field_types_follow_reply_fields(self):
        valid = {"print": {"command": "set_fan", "sequence_id": "1", "result": 0,
                           "reason": "done", "err_code": 3}}
        check_messages.message("valid", valid)
        self.assertEqual(check_messages.problems, [])
        for field, value in (("reason", False), ("err_code", -1), ("err_code", "3")):
            with self.subTest(field=field, value=value):
                check_messages.problems.clear()
                invalid = {"print": {"command": "set_fan", "sequence_id": "1", "result": 0,
                                     field: value}}
                check_messages.message("invalid", invalid)
                self.assertTrue(any("does not match the schema" in p for p in check_messages.problems),
                                check_messages.problems)

    def test_unknown_command_names_fail_schema(self):
        for command, extra in (("set_fna", {"fan_index": 1, "speed": 50}), ("", {})):
            with self.subTest(command=command):
                check_messages.problems.clear()
                bad = {"print": {"command": command, "sequence_id": "1", **extra}}
                check_messages.message("unknown command", bad)
                self.assertTrue(any("does not match the schema" in p for p in check_messages.problems),
                                check_messages.problems)

    def test_vendor_extension_with_weird_fields_does_not_crash(self):
        weird = {"print": {"command": "push_status", "msg": 1,
                           "ext": {"acme": {
                               "ams": {"ams": [{"id": "not-an-int"}]},
                               "vir_slot": "not-a-list",
                               "device": {"extruder": {"state": "weird", "info": "none"}}}}}}
        check_messages.message("weird", weird)
        self.assertEqual(check_messages.problems, [])

    def test_vendor_flags_are_accepted(self):
        reply = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                          "protocol_version": "1.1.0", "schema_version": "1.1.0",
                          "capabilities": {"flags": {
                              "support_send_to_sd": True,
                              "support_acme_purge_nozzle": True,
                              "support_acme_level": 2,
                              "support_acme_config": {"mode": "fast"},
                              "support_acme_unknown": None}}}}
        check_messages.message("vendor flags", reply)
        self.assertEqual(check_messages.problems, [])

    def test_storage_free_must_not_exceed_matching_total(self):
        pairs = (("tl_free_kb", "tl_total_kb"),)
        for free_key, total_key in pairs:
            with self.subTest(free=free_key, total=total_key):
                check_messages.problems.clear()
                bad = {"print": {"command": "push_status", "msg": 1,
                                 "device": {"cam": {free_key: 5, total_key: 4}}}}
                check_messages.message("storage", bad)
                self.assertTrue(any(f"{free_key} 5 exceeds {total_key} 4" in p
                                    for p in check_messages.problems),
                                check_messages.problems)
                check_messages.problems.clear()
                good = {"print": {"command": "push_status", "msg": 1,
                                  "device": {"cam": {free_key: 4, total_key: 4}}}}
                check_messages.message("storage", good)
                self.assertEqual(check_messages.problems, [])

    def test_optional_named_fields_accept_absent_but_reject_null(self):
        absent = {"print": {"command": "push_status", "msg": 1, "gcode_state": "IDLE"}}
        check_messages.message("absent", absent)
        self.assertEqual(check_messages.problems, [])
        for fields in ({"stg_cd": None},
                       {"device": {"settings": {"door_open_check": None}}},
                       {"ipcam": {"recording": None}},
                       {"device": {"cam": {"tl_free_kb": None}}}):
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                message = {"print": {"command": "push_status", "msg": 1, **fields}}
                check_messages.message("null", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_filam_bak_is_empty_only(self):
        status = {"print": {"command": "push_status", "msg": 1, "device": {
            "extruder": {"state": 1, "info": [{
                "id": 0, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                "spre": 65535, "hnow": 0, "filam_bak": []}]}}}}
        check_messages.message("empty filam_bak", status)
        self.assertEqual(check_messages.problems, [])
        status["print"]["device"]["extruder"]["info"][0]["filam_bak"] = [1]
        check_messages.problems.clear()
        check_messages.message("non-empty filam_bak", status)
        self.assertTrue(any("does not match the schema" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_unknown_open_object_and_vendor_extension_keys_are_accepted(self):
        message = {"print": {
            "command": "push_status", "msg": 1,
            "device": {
                "settings": {"door_open_check": 2, "vendor_setting": {"mode": "fast"}},
                "cam": {"tl_free_kb": 1, "tl_total_kb": 2, "vendor_cam": "x"},
            },
            "ipcam": {"recording": True, "vendor_cam_field": {"x": 1}},
            "ext": {"acme": {"anything": [1, 2], "nested": {"ok": True}}},
            "support_acme_status": True,
        }}
        check_messages.message("extensions", message)
        self.assertEqual(check_messages.problems, [])

    def test_flat_job_fields_are_canonical_and_nested_job_is_removed(self):
        flat = {"print": {
            "command": "push_status", "msg": 1,
            "gcode_state": "RUNNING", "subtask_name": "Cube.gcode",
            "gcode_file": "Cube.gcode", "print_percent": 40,
            "print_remain_time": 20, "layer_num": 12, "total_layer_num": 48,
            "plate_idx": "1", "print_type": "local",
        }}
        check_messages.problems.clear()
        check_messages.message("flat job fields", flat)
        self.assertEqual(check_messages.problems, [])

        for nested in ({"job": {"job_state": 4, "job_name": "Cube.gcode"}},
                       {"job": {"job_name": "Cube.gcode"}},
                       {"job_state": 4}):
            with self.subTest(nested=nested):
                check_messages.problems.clear()
                check_messages.message("nested job status", {"print": {
                    "command": "push_status", "msg": 1, **nested}})
                self.assertTrue(any("does not match the schema" in p or
                                    any(f"print.{key}" in p for key in ("job", "job_state"))
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_old_status_and_manifest_remain_valid(self):
        status = {"print": {"command": "push_status", "msg": 1, "gcode_state": "IDLE",
                            "print_percent": 0, "print_remain_time": 0,
                            "support_send_to_sd": True, "support_timelapse": False,
                            "xcam": {"printing_monitor": True, "spaghetti_detector": False}}}
        check_messages.message("old status", status)
        manifest = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                             "protocol_version": "1.1.0", "schema_version": "1.1.0",
                             "capabilities": {"flags": {"support_send_to_sd": True}}}}
        check_messages.message("old manifest", manifest)
        self.assertEqual(check_messages.problems, [])

    def test_xcam_capability_flags_accept_true_false_null_and_vendor(self):
        flags = {
            "support_internal_timelapse": True,
            "support_idle_heating_protection": False,
            "support_xcam_pileup_detector": False,
            "support_xcam_clump_detector": None,
            "support_xcam_airprint_detector": True,
            "support_xcam_plate_offset_switch": False,
            "support_xcam_fod_check": None,
            "support_xcam_model_movement_check": True,
            "support_acme_vendor_detector": True,
        }
        manifest = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                             "protocol_version": "1.1.0", "schema_version": "1.1.0",
                             "capabilities": {"flags": flags}}}
        check_messages.message("xcam flags", manifest)
        self.assertEqual(check_messages.problems, [])
        for field, value in (("support_xcam_pileup_detector", "yes"),
                             ("support_internal_timelapse", 1)):
            with self.subTest(field=field, value=value):
                check_messages.problems.clear()
                bad = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                                "protocol_version": "1.1.0", "schema_version": "1.1.0",
                                "capabilities": {"flags": {field: value}}}}
                check_messages.message("bad flag", bad)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_xcam_detector_states_and_sensitivity_null_omission(self):
        status = {"print": {
            "command": "push_status", "msg": 1,
            "xcam": {
                "printing_monitor": True,
                "spaghetti_detector": False,
                "pileup_detector": True,
                "pileup_detector_sensitivity": None,
                "clump_detector": False,
                "clump_detector_sensitivity": "low",
                "airprint_detector": True,
                "airprint_detector_sensitivity": None,
                "plate_offset_switch": True,
                "fod_check": False,
                "model_movement_check": True,
                "buildplate_marker_detector": True,
            },
        }}
        check_messages.message("detectors", status)
        self.assertEqual(check_messages.problems, [])
        # A sensitivity omitted from a diff is valid and retains its stored value by merge rules;
        # null is the explicit clearing value.
        for xcam in ({"pileup_detector_sensitivity": None}, {"printing_monitor": True}):
            with self.subTest(xcam=xcam):
                check_messages.problems.clear()
                check_messages.message("sensitivity", {"print": {
                    "command": "push_status", "msg": 1, "xcam": xcam}})
                self.assertEqual(check_messages.problems, [])
        for xcam, fragment in (({"pileup_detector_sensitivity": "extreme"}, "does not match the schema"),
                               ({"clump_detector": 1}, "does not match the schema"),
                               ({"pileup_detector": "on"}, "does not match the schema")):
            with self.subTest(xcam=xcam):
                check_messages.problems.clear()
                check_messages.message("bad detector", {"print": {
                    "command": "push_status", "msg": 1, "xcam": xcam}})
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

    def test_nozzle_reader_and_per_nozzle_telemetry(self):
        status = {"print": {
            "command": "push_status", "msg": 1,
            "device": {"nozzle": {
                "reader_state": "refreshing", "reading_count": 4, "reading_index": 1,
                "info": [{
                    "id": 0, "diameter": 0.4, "type": "HS01",
                    "p_t": 123456, "c_t": 42,
                }],
            }},
        }}
        check_messages.message("nozzle telemetry", status)
        self.assertEqual(check_messages.problems, [])
        # The old nozzle block without the named telemetry fields remains valid.
        check_messages.message("old nozzle", {"print": {
            "command": "push_status", "msg": 1,
            "device": {"nozzle": {"info": [{"id": 0, "diameter": 0.4, "type": "HS01"}]}},
        }})
        self.assertEqual(check_messages.problems, [])
        invalid = (
            {"reader_state": "scanning", "reading_count": 4, "reading_index": 1, "info": []},
            {"reader_state": "idle", "reading_count": 16, "reading_index": 0, "info": []},
            {"reader_state": "refreshing", "reading_count": 1, "reading_index": -1, "info": []},
            {"reader_state": "refreshing", "reading_count": 1, "reading_index": 0},
            {"info": [{"id": 0, "diameter": 0.4, "type": "HS01", "p_t": -1}]},
            {"info": [{"id": 0, "diameter": 0.4, "type": "HS01", "c_t": 2147483648}]},
        )
        for nozzle in invalid:
            with self.subTest(nozzle=nozzle):
                check_messages.problems.clear()
                check_messages.message("bad nozzle", {"print": {
                    "command": "push_status", "msg": 1, "device": {"nozzle": nozzle}}})
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_duplicate_nozzle_ids_are_reported(self):
        status = {"print": {
            "command": "push_status", "msg": 1,
            "device": {"nozzle": {"info": [
                {"id": 0, "diameter": 0.4, "type": "HS01"},
                {"id": 0, "diameter": 0.6, "type": "brass"},
            ]}},
        }}
        check_messages.message("duplicate nozzle ids", status)
        self.assertTrue(any("device.nozzle repeats an id" in p
                            for p in check_messages.problems),
                        check_messages.problems)

    def test_drying_fans_accept_booleans_and_omission_but_reject_null(self):
        for unit in ({"id": "0", "tray": [], "dry_fan1_on": True},
                     {"id": "0", "tray": [], "dry_fan1_on": False, "dry_fan2_on": False},
                     {"id": "0", "tray": []}):
            with self.subTest(unit=unit):
                check_messages.problems.clear()
                check_messages.message("drying fans", {"print": {
                    "command": "push_status", "msg": 1,
                    "ams": {"ams": [unit]}, "vir_slot": [{"id": "255"}],
                }})
                self.assertEqual(check_messages.problems, [])
        invalid = (
            {"ams": {"ams": [{"id": "0", "tray": [], "dry_fan2_on": None}]}, "vir_slot": []},
            {"ams": {"ams": [{"id": "0", "tray": [], "dry_fan1_on": 1}]}, "vir_slot": []},
            {"ams": {"ams": [], "ams_exist_bits": "1"}, "vir_slot": []},
            {"ams": {"ams": [{"id": "0", "tray": [], "info": "0100"}]}, "vir_slot": []},
        )
        for fields in invalid:
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                check_messages.message("bad drying telemetry", {"print": {
                    "command": "push_status", "msg": 1, **fields}})
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_vendor_extensions_vendor_flags_and_vendor_command_schema(self):
        manifest = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "ext": {"acme": {"vendor_site": "lab-a"}},
            "capabilities": {"flags": {"support_send_to_sd": True,
                                       "support_acme_enclosure": True}},
        }}
        check_messages.message("vendor manifest", manifest)
        self.assertEqual(check_messages.problems, [])
        manifest_with_status_names = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {"flags": {"support_send_to_sd": True}},
            "ext": {"acme": {
                "mapping": {"0": 1}, "ams_exist_bits": "1",
                "ams": {"ams": [{"id": "0", "info": "0100"}]},
            }},
        }}
        check_messages.message("manifest extension status-like names", manifest_with_status_names)
        self.assertEqual(check_messages.problems, [])
        for extension, fragment in (
            ({"tutk_server": "relay.example"}, "info.ext.acme.tutk_server"),
            ({"camera": {"relay_session": "abc"}}, "info.ext.acme.camera.relay_session"),
        ):
            with self.subTest(extension=extension):
                bad_manifest = {"info": {
                    "command": "get_capabilities", "sequence_id": "1", "result": 0,
                    "protocol_version": "1.1.0", "schema_version": "1.1.0",
                    "capabilities": {"flags": {"support_send_to_sd": True}},
                    "ext": {"acme": extension},
                }}
                check_messages.problems.clear()
                check_messages.message("manifest vendor camera transport", bad_manifest)
                self.assertTrue(any("vendor camera transport or credential field is forbidden in manifest extensions" in p
                                    and fragment in p for p in check_messages.problems),
                                check_messages.problems)
        check_messages.problems.clear()
        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "31000",
            "print_options": {"sound_enable": False},
            "ext": {"acme": {"vendor_enclosure": {"door": "closed"}}},
        }}
        check_messages.message("vendor status", status)
        self.assertEqual(check_messages.problems, [])
        for name, bad in (
            ("vendor command outside schema", {"print": {
                "command": "acme_purge_nozzle", "sequence_id": "20001", "length_mm": 40}}),
            ("bad flag name", {"info": {"command": "get_capabilities", "sequence_id": "1",
                                        "result": 0, "protocol_version": "1.1.0",
                                        "schema_version": "1.1.0",
                                        "capabilities": {"flags": {"vendor_flag": True}}}}),
        ):
            with self.subTest(name=name):
                check_messages.problems.clear()
                check_messages.message(name, bad)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_forbidden_status_mapping_and_non_canonical_representations(self):
        for fields in ({"mapping": [65535]},
                       {"filament_mapping": [{"filament_index": 0, "ams_id": 0, "slot_id": 0}]},
                       {"ams_mapping": [0]}):
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                check_messages.message("mapping status", {"print": {
                    "command": "push_status", "msg": 1, **fields}})
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)
        for extension in ({"mapping": {"0": 1}},
                          {"filament_mapping": []},
                          {"ams_mapping": [0]},
                          {"vendor": {"filament_mapping": []}},
                          {"vendor": [{"deep": {"ams_mapping": [0]}}]}):
            with self.subTest(extension=extension):
                check_messages.problems.clear()
                check_messages.message("vendor extension mapping", {"print": {
                    "command": "push_status", "msg": 1, "ext": {"acme": extension}}})
                self.assertTrue(any("job mapping is forbidden in status" in p
                                    for p in check_messages.problems),
                                check_messages.problems)
        for extension in ({"ams_exist_bits": "1"},
                          {"vendor": {"tray_now": 1}},
                          {"vendor": {"ams": {"ams": [{"id": "0", "info": "0100"}]}}}):
            with self.subTest(extension=extension):
                check_messages.problems.clear()
                check_messages.message("vendor extension AMS mask", {"print": {
                    "command": "push_status", "msg": 1, "ext": {"acme": extension}}})
                self.assertTrue(any("forbidden AMS mask" in p or "forbidden packed unit info" in p
                                    for p in check_messages.problems),
                                check_messages.problems)
        for flag in ("support_internal_timelapse", "support_xcam_pileup_detector",
                     "support_filament_slots", "support_aux_fan"):
            with self.subTest(flag=flag):
                check_messages.problems.clear()
                check_messages.message("manifest-only status flag", {"print": {
                    "command": "push_status", "msg": 1, flag: True}})
                self.assertTrue(any(f"manifest-only flag {flag}" in p
                                    for p in check_messages.problems),
                                check_messages.problems)
        # flag3 is SHOULD-omit rather than MUST-NOT, so the semantic checker allows it.
        check_messages.problems.clear()
        check_messages.message("non-canonical flag3", {"print": {
            "command": "push_status", "msg": 1, "flag3": 1}})
        self.assertEqual(check_messages.problems, [])
        # Unrelated nested vendor extension data remains allowed.
        check_messages.problems.clear()
        check_messages.message("unrelated vendor extension", {"print": {
            "command": "push_status", "msg": 1,
            "ext": {"acme": {"vendor": {"note": "mapping notes", "info": {"ok": True}}}}}})
        self.assertEqual(check_messages.problems, [])
        non_canonical_top = {key: 1 for key in check_messages.FORBIDDEN_STATUS_TOP if key != "flag3"}
        check_messages.problems.clear()
        check_messages.message("non-canonical top-level status", {"print": {
            "command": "push_status", "msg": 1, **non_canonical_top}})
        for key in non_canonical_top:
            self.assertTrue(any(f"print.{key}" in p for p in check_messages.problems),
                            check_messages.problems)
        non_canonical_device = {key: 1 for key in check_messages.FORBIDDEN_STATUS_DEVICE}
        non_canonical_device["nozzle"] = {"info": [], **{key: 1 for key in check_messages.FORBIDDEN_STATUS_NOZZLE}}
        check_messages.problems.clear()
        check_messages.message("non-canonical device status", {"print": {
            "command": "push_status", "msg": 1, "device": non_canonical_device}})
        for key in check_messages.FORBIDDEN_STATUS_DEVICE:
            self.assertTrue(any(f"device.{key}" in p for p in check_messages.problems),
                            check_messages.problems)
        for key in check_messages.FORBIDDEN_STATUS_NOZZLE:
            self.assertTrue(any(f"device.nozzle.{key}" in p for p in check_messages.problems),
                            check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("non-canonical nozzle entry", {"print": {
            "command": "push_status", "msg": 1, "device": {"nozzle": {"info": [{
                "id": 0, "diameter": 0.4, "type": "HS01",
                **{key: 1 for key in check_messages.FORBIDDEN_STATUS_NOZZLE_ENTRY}}]}}}})
        for key in check_messages.FORBIDDEN_STATUS_NOZZLE_ENTRY:
            self.assertTrue(any(f"device.nozzle.info[].{key}" in p
                                for p in check_messages.problems),
                            check_messages.problems)
        # Canonical fields and vendor extension data still pass together.
        check_messages.problems.clear()
        check_messages.message("canonical plus vendor extension", {"print": {
            "command": "push_status", "msg": 1,
            "device": {
                "extruder": {"state": 1, "info": [{
                    "id": 0, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                    "spre": 65535, "hnow": 0}]},
                "nozzle": {"reader_state": "idle", "info": [{
                    "id": 0, "diameter": 0.4, "type": "HS01", "p_t": 1, "c_t": 1}]},
            },
            "ext": {"acme": {"vendor_sensor": {"ok": True}}},
        }})
        self.assertEqual(check_messages.problems, [])

    def test_safety_control_options_accept_documented_modes_and_reject_invalid(self):
        for fields in ({"idle_heating_protection": 0}, {"idle_heating_protection": 1}):
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                check_messages.message("valid safety option", {"print": {
                    "command": "print_option", "sequence_id": "1", **fields}})
                self.assertEqual(check_messages.problems, [])
        for fields in ({"idle_heating_protection": 2},
                       {"idle_heating_protection": True}, {"idle_heating_protection": "on"}):
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                check_messages.message("invalid safety option", {"print": {
                    "command": "print_option", "sequence_id": "1", **fields}})
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

    def test_drying_zone_topology_and_status_checks(self):
        manifest = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {"flags": {"support_zone_drying": True}, "topology": {
                "tools": [{"id": "T0"}],
                "material_units": [{
                    "ams_id": 0, "model": "Dryer Box 4", "lane_count": 4, "feeds": ["T0"],
                    "dryer": True, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": False,
                    "zones": [
                        {"zone_id": 0, "zone_slots": [0, 1, 2], "dryer": True},
                        {"zone_id": 1, "zone_slots": [3], "dryer": True,
                         "dry_temp_min": 50, "dry_temp_max": 65},
                        {"zone_id": 2, "zone_slots": [0, 1, 2, 3], "dryer": False,
                         "humidity_sensor": True},
                    ],
                }],
            }},
        }}
        check_messages.message("valid zones topology", manifest)
        self.assertEqual(check_messages.problems, [])
        for mutate, fragment in (
            (lambda z: z[0].update(zone_id=1), "repeats zone_id"),
            (lambda z: z[0].update(zone_slots=[0, 1, 4]), "outside lane_count"),
            (lambda z: z[0].update(zone_slots=[0, 1, 3]), "dryable zones 0 and 1 overlap slot 3"),
            (lambda z: z[0].update(dry_temp_min=70), "dry_temp_min 70 exceeds dry_temp_max 65"),
            (lambda z: z[1].update(dry_temp_min=70, dry_temp_max=60), "dry_temp_min 70 exceeds"),
            (lambda z: z[2].update(dryer=True, dry_temp_min=45, dry_temp_max=65),
             "dryable zones 0 and 2 overlap slot 0"),
        ):
            import copy
            bad = copy.deepcopy(manifest)
            zones = bad["info"]["capabilities"]["topology"]["material_units"][0]["zones"]
            mutate(zones)
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad zones topology", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)
        # Dryable zone in a non-dryer parent unit.
        bad = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {"topology": {"tools": [{"id": "T0"}], "material_units": [{
                "ams_id": 0, "model": "Box 4", "lane_count": 4, "feeds": ["T0"],
                "dryer": False, "rfid": False,
                "zones": [{"zone_id": 0, "zone_slots": [0], "dryer": True}]}]}},
        }}
        check_messages.problems.clear()
        check_messages.message("dryable zone in non-dryer unit", bad)
        self.assertTrue(any("without dryer true" in p for p in check_messages.problems),
                        check_messages.problems)
        # Status zone_info uniqueness and drying-field consistency.
        status = {"print": {
            "command": "push_status", "msg": 1,
            "ams": {"ams": [{
                "id": "0", "tray": [],
                "temp": "57.0", "dry_status": 2, "dry_setting": {"dry_filament": "PLA"},
                "zone_info": [
                    {"zone_id": 0, "dry_status": 3, "temp": "52.5"},
                    {"zone_id": 1, "dry_status": 2, "temp": "57.0",
                     "dry_setting": {"dry_filament": "PLA"}},
                ],
            }]},
            "vir_slot": [{"id": "255"}],
        }}
        check_messages.problems.clear()
        check_messages.message("valid zone status", status)
        self.assertEqual(check_messages.problems, [])
        for mutate, fragment in (
            (lambda u: u["zone_info"].append({"zone_id": 1}), "zone_info repeats zone_id"),
            (lambda u: u["zone_info"][1].update(dry_status=3, dry_sub_status=1),
             "reports dry_sub_status without dry_status 2"),
            (lambda u: u["zone_info"][0].update(dry_status=0, dry_setting={"dry_filament": "PLA"}),
             "reports dry_setting while dry_status is 0"),
            (lambda u: u["zone_info"][0].update(dry_fan1_on=True),
             "reports unit-level dry_fan1_on; drying fans belong at unit scope"),
            (lambda u: u["zone_info"][1].update(dry_fan2_on=False),
             "reports unit-level dry_fan2_on; drying fans belong at unit scope"),
        ):
            import copy
            bad_status = copy.deepcopy(status)
            mutate(bad_status["print"]["ams"]["ams"][0])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad zone status", bad_status)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        # Humidity level must follow humidity_raw: below 20 % is 5, below 40 % is 4, below 60 % is 3.
        humidity = copy.deepcopy(status)
        hzones = humidity["print"]["ams"]["ams"][0]["zone_info"]
        hzones[0].update(humidity_raw="18", humidity="5")
        hzones[1].update(humidity_raw="42", humidity="3")
        check_messages.problems.clear()
        check_messages.message("valid humidity conversion", humidity)
        self.assertEqual(check_messages.problems, [])
        hzones[0]["humidity"] = "4"
        check_messages.problems.clear()
        check_messages.message("bad humidity conversion", humidity)
        self.assertTrue(any("humidity '4' does not match humidity_raw 18" in p
                            for p in check_messages.problems), check_messages.problems)

        for fields in ({"ams_id": 0, "zone_id": 1, "mode": 0},
                       {"ams_id": 0, "zone_id": 1, "mode": 1, "filament": "PLA",
                        "temp": 55, "duration": 8}):
            check_messages.problems.clear()
            check_messages.message("valid zone command", {"print": {
                "command": "ams_zone_drying", "sequence_id": "1", **fields}})
            self.assertEqual(check_messages.problems, [])
        for fields in ({"ams_id": 0, "mode": 0},
                       {"ams_id": 0, "zone_id": 1, "mode": 1, "filament": "PLA",
                        "temp": 55, "duration": 25}):
            check_messages.problems.clear()
            check_messages.message("invalid zone command", {"print": {
                "command": "ams_zone_drying", "sequence_id": "1", **fields}})
            self.assertTrue(any("does not match the schema" in p
                                for p in check_messages.problems),
                            check_messages.problems)

    def test_consistency_recovery_and_module_profiles_contract(self):
        for value in (True, False, None):
            with self.subTest(flag=value):
                check_messages.problems.clear()
                manifest = {"info": {
                    "command": "get_capabilities", "sequence_id": "1", "result": 0,
                    "protocol_version": "1.1.0", "schema_version": "1.1.0",
                    "capabilities": {"flags": {"support_consistency_recovery": value}},
                }}
                check_messages.message("consistency flag", manifest)
                self.assertEqual(check_messages.problems, [])

        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "32900",
            "upgrade_state": {
                "status": "IDLE", "consistency_request": True,
                "module_profiles": [
                    {"module": "ota",
                     "profiles": [{"id": "stock", "name": "Stock", "version": "1.0.0"},
                                  {"id": "beta", "name": "Beta", "version": "1.1.0"}],
                     "selected_id": "beta", "running_id": "stock", "state": "switching"},
                    {"module": "mcu",
                     "profiles": [{"id": "mcu-1", "name": "MCU", "version": "1.0.0"}],
                     "selected_id": None, "running_id": None, "state": "idle"},
                ],
            },
        }}
        check_messages.problems.clear()
        check_messages.message("valid consistency status", status)
        self.assertEqual(check_messages.problems, [])

        for message in (
            {"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
            {"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "result": 0}},
        ):
            check_messages.problems.clear()
            check_messages.message("valid consistency command", message)
            self.assertEqual(check_messages.problems, [])

        invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_consistency_recovery": "yes"}}}},
            {"print": {"command": "push_status", "msg": 1,
                       "upgrade_state": {"consistency_request": "yes"}}},
            {"print": {"command": "push_status", "msg": 1, "upgrade_state": {
                "module_profiles": [{"module": "ota", "profiles": [], "selected_id": None,
                                     "running_id": None}]}}},
            {"print": {"command": "push_status", "msg": 1, "upgrade_state": {
                "module_profiles": [{"module": "ota", "profiles": [], "selected_id": None,
                                     "running_id": None, "state": "flashing"}]}}},
            {"print": {"command": "push_status", "msg": 1, "upgrade_state": {
                "module_profiles": [{"module": "ota", "profiles": [{"name": "Stock", "version": "1.0.0"}],
                                     "selected_id": None, "running_id": None, "state": "idle"}]}}},
            {"print": {"command": "push_status", "msg": 1, "upgrade_state": {
                "module_profiles": [{"module": "ota", "profiles": [{"id": "stock", "name": "Stock", "version": "1.0.0"}],
                                     "selected_id": 5, "running_id": "stock", "state": "idle"}]}}},
            {"print": {"command": "push_status", "msg": 1, "upgrade_state": {
                "module_profiles": [{"module": "ota", "profiles": [{"id": "stock", "name": "Stock", "version": "1.0.0"}],
                                     "selected_id": "stock", "running_id": False, "state": "idle"}]}}},
            {"upgrade": {"command": "consistency_confirm", "sequence_id": "1"}},
            {"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 0}},
            {"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": "1"}},
            {"print": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
        )
        for message in invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid consistency message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

        for mutate, fragment in (
            (lambda u: u["module_profiles"].append(dict(u["module_profiles"][0])),
             "repeats module 'ota'"),
            (lambda u: u["module_profiles"][0]["profiles"].append(
                {"id": "stock", "name": "Duplicate", "version": "1.0.0"}),
             "repeats profile id 'stock'"),
            (lambda u: u["module_profiles"][0].update(selected_id="missing"),
             "selected_id 'missing' names no profile"),
            (lambda u: u["module_profiles"][0].update(running_id="missing"),
             "running_id 'missing' names no profile"),
        ):
            import copy
            bad = copy.deepcopy(status)
            mutate(bad["print"]["upgrade_state"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad consistency references", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("manifest-only consistency flag in status", {"print": {
            "command": "push_status", "msg": 1, "support_consistency_recovery": True}})
        self.assertTrue(any("manifest-only flag support_consistency_recovery" in p
                            for p in check_messages.problems),
                        check_messages.problems)

    def test_manual_multicolor_material_capacity_and_backup_groups(self):
        manifest = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {
                "flags": {"support_filament_slots": True, "support_manual_multicolor": True,
                          "support_pa_profile_mode": True, "support_external_change_assist": True},
                "limits": {"max_job_filaments": 32, "max_slot_colors": 4},
                "calibration": {"pa_auto_method": "standard"},
            },
        }}
        check_messages.problems.clear()
        check_messages.message("valid capacity manifest", manifest)
        self.assertEqual(check_messages.problems, [])

        for message in (
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "F72323FF",
                       "cols": ["F72323FF", "FFFFFFFF"], "ctype": 0,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "F72323FF",
                       "cols": ["F72323FF"], "ctype": 2,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "F72323FF",
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "project_file", "sequence_id": "1",
                       "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf",
                       "pa_profile_mode": "per_nozzle", "external_change_assist": True}},
            {"print": {"command": "gcode_file", "sequence_id": "1", "param": "Cube.gcode",
                       "pa_profile_mode": "shared", "external_change_assist": False}},
        ):
            check_messages.problems.clear()
            check_messages.message("valid multicolor/job option", message)
            self.assertEqual(check_messages.problems, [])

        invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"limits": {"max_job_filaments": 0}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"limits": {"max_slot_colors": 0}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_manual_multicolor": "yes"}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"calibration": {"pa_auto_method": 5}}}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
                       "cols": ["FF0000FF", "00FF00FF"], "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF", "ctype": 0,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
                       "cols": ["FF0000FF"], "ctype": 0,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
                       "cols": ["FF0000FF", "00FF00FF"], "ctype": 2,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "ams_filament_setting", "sequence_id": "1",
                       "ams_id": 0, "slot_id": 0, "tray_type": "PLA",
                       "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
                       "cols": ["FF0000FF", "GGGGGGGG"], "ctype": 0,
                       "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            {"print": {"command": "project_file", "sequence_id": "1",
                       "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf",
                       "pa_profile_mode": "global"}},
            {"print": {"command": "gcode_file", "sequence_id": "1",
                       "param": "Cube.gcode", "external_change_assist": "yes"}},
            {"print": {"command": "push_status", "msg": 1, "ams": {
                "ams": [{"id": "0", "tray": []}],
                "backup_groups": [{"tool_id": "T0", "slots": [{"ams_id": 255, "slot_id": 0}]}]},
                "vir_slot": [{"id": "255"}]}},
            {"print": {"command": "push_status", "msg": 1, "ams": {
                "ams": [{"id": "0", "tray": []}],
                "backup_groups": [{"tool_id": "T0", "slots": [
                    {"ams_id": 255, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}]},
                "vir_slot": [{"id": "255"}]}},
            {"print": {"command": "push_status", "msg": 1, "ams": {
                "ams": [{"id": "0", "tray": []}],
                "backup_groups": [{"tool_id": "T0", "slots": [
                    {"ams_id": 255, "slot_id": 1}, {"ams_id": 0, "slot_id": 0}]}]},
                "vir_slot": [{"id": "255"}]}},
        )
        for message in invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid multicolor message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

        mismatch = {"print": {
            "command": "ams_filament_setting", "sequence_id": "1",
            "ams_id": 0, "slot_id": 0, "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8",
            "tray_color": "00FF00FF", "cols": ["FF0000FF", "0000FFFF"], "ctype": 1,
            "nozzle_temp_min": 190, "nozzle_temp_max": 230,
        }}
        check_messages.problems.clear()
        check_messages.message("tray color mismatch", mismatch)
        self.assertTrue(any("does not match the first cols colour" in p
                            for p in check_messages.problems), check_messages.problems)

        status = {"print": {
            "command": "push_status", "msg": 1,
            "ams": {
                "ams": [{"id": "0", "tray": [
                    {"id": "0", "cols": ["FF0000FF"], "ctype": 1},
                    {"id": "1"},
                ]}],
                "backup_groups": [{"tool_id": "T0", "slots": [
                    {"ams_id": 0, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}],
            },
            "vir_slot": [{"id": "255"}],
        }}
        check_messages.problems.clear()
        check_messages.message("valid backup groups and historical tray ctype", status)
        self.assertEqual(check_messages.problems, [])

        for mutate, fragment in (
            (lambda u: u["ams"]["backup_groups"].append(dict(u["ams"]["backup_groups"][0])),
             "repeats tool_id 'T0'"),
            (lambda u: u["ams"]["backup_groups"][0]["slots"].__setitem__(
                1, {"ams_id": 0, "slot_id": 0, "extra": True}),
             "repeats slot (0, 0)"),
            (lambda u: u["ams"]["backup_groups"][0]["slots"].__setitem__(
                1, {"ams_id": 0, "slot_id": 2}),
             "slot (0, 2), which is not present and configured"),
            (lambda u: u["ams"]["backup_groups"][0]["slots"].__setitem__(
                1, {"ams_id": 1, "slot_id": 0}),
             "unit 1, which ams does not list"),
            (lambda u: u["ams"]["backup_groups"][0].update(tool_id="T1"),
             "external slot (255, 0) reaches T0, not T1"),
            (lambda u: u["ams"]["backup_groups"][0]["slots"].__setitem__(
                1, {"ams_id": 254, "slot_id": 0}),
             "external slot 254, which vir_slot does not list"),
            (lambda u: u["ams"]["ams"][0].setdefault("backup_groups", []),
             "belongs at ams.backup_groups"),
        ):
            import copy
            bad = copy.deepcopy(status)
            mutate(bad["print"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad backup groups", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("empty backup groups clear", {"print": {
            "command": "push_status", "msg": 1,
            "ams": {"ams": [], "backup_groups": []}, "vir_slot": []}})
        self.assertEqual(check_messages.problems, [])

        # The slot group replaces whole: a diff without backup_groups drops the stored candidates,
        # and an explicit empty array clears them.
        stored = {"ams": {"ams": [{"id": "0", "tray": []}],
                          "backup_groups": [{"tool_id": "T0", "slots": [
                              {"ams_id": 0, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}]},
                  "vir_slot": [{"id": "255"}]}
        omitted = check_messages.merge_status(
            stored, {"ams": {"ams": [{"id": "0", "tray": []}]}, "vir_slot": [{"id": "255"}]})
        self.assertNotIn("backup_groups", omitted["ams"])
        cleared = check_messages.merge_status(
            stored, {"ams": {"ams": [{"id": "0", "tray": []}], "backup_groups": []},
                     "vir_slot": [{"id": "255"}]})
        self.assertEqual(cleared["ams"]["backup_groups"], [])

        check_messages.problems.clear()
        check_messages.message("manifest-only multicolor flag in status", {"print": {
            "command": "push_status", "msg": 1, "support_manual_multicolor": True}})
        self.assertTrue(any("manifest-only flag support_manual_multicolor" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_nozzle_racks_topology_status_and_exchange(self):
        topology = {"tools": [{"id": "T0"}, {"id": "T1"}],
                    "material_units": [{"ams_id": 0, "model": "Box 4", "lane_count": 4,
                                        "feeds": ["T0"], "dryer": False, "rfid": False}],
                    "nozzle_racks": [{"id": "rack-a", "kind": "shared", "positions": [
                        {"id": 0, "tools": ["T0", "T1"]},
                        {"id": 1, "tools": ["T1"]},
                    ]}]}
        manifest = {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                             "protocol_version": "1.1.0", "schema_version": "1.1.0",
                             "capabilities": {"topology": topology}}}
        check_messages.problems.clear()
        check_messages.message("valid nozzle rack topology", manifest)
        self.assertEqual(check_messages.problems, [])

        import copy
        for mutate, fragment in (
            (lambda t: t["nozzle_racks"].append(copy.deepcopy(t["nozzle_racks"][0])),
             "repeats id 'rack-a'"),
            (lambda t: t["nozzle_racks"][0]["positions"].append(
                {"id": 0, "tools": ["T0"]}), "repeats position id 0"),
            (lambda t: t["nozzle_racks"][0]["positions"][0].update(tools=["T0", "T2"]),
             "names tool 'T2', which topology.tools does not list"),
        ):
            bad_manifest = copy.deepcopy(manifest)
            mutate(bad_manifest["info"]["capabilities"]["topology"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad nozzle rack topology", bad_manifest)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "1",
            "device": {
                "extruder": {"state": 2, "info": [
                    {"id": 0, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 0},
                    {"id": 1, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 1},
                ]},
                "nozzle": {
                    "racks": [{"id": "rack-a", "position": "a_top", "state": "idle",
                               "calibrated": True, "positions": [
                                   {"id": 0, "occupied": False, "connected": True},
                                   {"id": 1, "occupied": True, "nozzle_id": 2, "connected": False},
                               ]}],
                    "exchange": {"tool_id": "T1", "source_nozzle_id": 1, "target_nozzle_id": 2},
                    "info": [
                        {"id": 0, "diameter": 0.4, "type": "HS01",
                         "home_position": {"rack_id": "rack-a", "position_id": 0},
                         "metadata_reliable": True, "condition": "normal", "thermal_state": "idle",
                         "wear_percent": 12.5},
                        {"id": 1, "diameter": 0.4, "type": "HS01",
                         "home_position": {"rack_id": "rack-a", "position_id": 1},
                         "metadata_reliable": True, "condition": "normal", "thermal_state": "holding",
                         "wear_percent": 0},
                        {"id": 2, "diameter": 0.6, "type": "HS00",
                         "home_position": {"rack_id": "rack-a", "position_id": 1},
                         "metadata_reliable": False, "condition": "unknown", "thermal_state": "idle",
                         "wear_percent": 3},
                    ],
                },
            },
            "ams": {"ams": [{"id": "0", "tray": [{"id": "0"}]}]},
            "vir_slot": [{"id": "255"}, {"id": "254"}],
        }}
        check_messages.problems.clear()
        check_messages.message("valid nozzle rack status", status)
        self.assertEqual(check_messages.problems, [])

        # Bit 3 of tool info is authoritative: a stale hnow with bit 3 clear is not mounted.
        stale = copy.deepcopy(status)
        stale["print"]["device"]["extruder"]["info"][0]["info"] = 0
        stale["print"]["device"]["nozzle"]["racks"][0]["positions"][1]["nozzle_id"] = 0
        stale["print"]["device"]["nozzle"]["exchange"] = {"tool_id": "T0"}
        check_messages.problems.clear()
        check_messages.message("stale hnow and omitted unresolved exchange refs", stale)
        self.assertEqual(check_messages.problems, [])

        # Occupied unidentified and connected-but-empty docks remain valid.
        unidentified = copy.deepcopy(status)
        unidentified["print"]["device"]["nozzle"]["racks"][0]["positions"][1] = {
            "id": 1, "occupied": True, "connected": False}
        check_messages.problems.clear()
        check_messages.message("unidentified occupied dock", unidentified)
        self.assertEqual(check_messages.problems, [])

        schema_invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"topology": {"tools": [{"id": "T0"}], "nozzle_racks": [
                          {"id": "rack-a", "kind": "shared", "positions": [{"id": 0, "tools": []}]}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "racks": [{"id": "rack-a", "position": "center", "state": "moving", "positions": []}],
                "info": [{"id": 0, "diameter": 0.4, "type": "HS01"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "info": [{"id": 0, "diameter": 0.4, "type": "HS01",
                          "home_position": {"rack_id": "rack-a"}}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "info": [{"id": 0, "diameter": 0.4, "type": "HS01", "condition": "broken"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "info": [{"id": 0, "diameter": 0.4, "type": "HS01", "thermal_state": "warm"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "info": [{"id": 0, "diameter": 0.4, "type": "HS01", "wear_percent": 101}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "exchange": {"source_nozzle_id": 0}, "info": [{"id": 0, "diameter": 0.4, "type": "HS01"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"nozzle": {
                "racks": [{"id": "rack-a", "position": "center", "state": "idle",
                           "positions": [{"id": 0, "occupied": False}]}], "exchange": None}}}},
        )
        for message in schema_invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid nozzle rack message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems),
                                check_messages.problems)

        for mutate, fragment in (
            (lambda u: u["nozzle"]["racks"].append(copy.deepcopy(u["nozzle"]["racks"][0])),
             "racks repeats id 'rack-a'"),
            (lambda u: u["nozzle"]["racks"][0]["positions"].append(
                {"id": 1, "occupied": False}), "repeats position id 1"),
            (lambda u: u["nozzle"]["racks"][0]["positions"][0].update(
                occupied=False, nozzle_id=1), "names nozzle 1 while unoccupied"),
            (lambda u: u["nozzle"]["racks"][0]["positions"][1].update(nozzle_id=9),
             "names nozzle 9, which complete device.nozzle.info does not list"),
            (lambda u: u["nozzle"]["racks"][0]["positions"][1].update(nozzle_id=0),
             "nozzle 0 is mounted on a tool and also occupies rack 'rack-a' position 1"),
            (lambda u: u["nozzle"]["racks"][0]["positions"][0].update(
                occupied=True, nozzle_id=2), "nozzle 2 occupies more than one rack position"),
            (lambda u: u["nozzle"]["exchange"].update(source_nozzle_id=9),
             "source_nozzle_id 9 names no device.nozzle.info entry"),
            (lambda u: u["nozzle"]["exchange"].update(tool_id="T2"),
             "tool_id 'T2' names a tool not reported"),
            (lambda u: u["extruder"]["info"][1].update(hnow=0),
             "nozzle 0 is reported mounted on more than one tool"),
            (lambda u: u["nozzle"]["info"][0].update(
                home_position={"rack_id": "missing", "position_id": 0}),
             "home_position rack_id 'missing' names no reported rack"),
            (lambda u: u["nozzle"]["info"][0].update(
                home_position={"rack_id": "rack-a", "position_id": 9}),
             "home_position position_id 9 names no reported position"),
        ):
            bad = copy.deepcopy(status)
            mutate(bad["print"]["device"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad nozzle rack status", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        for fields in ({"device": {"holder": {"pos": 1}}},
                       {"device": {"nozzle": {"pos": 1, "entries": []}}},
                       {"device": {"nozzle": {"info": [{"id": 0, "diameter": 0.4, "type": "HS01", "wear": 12}]}}}):
            with self.subTest(fields=fields):
                check_messages.problems.clear()
                check_messages.message("raw nozzle fields", {"print": {
                    "command": "push_status", "msg": 1, **fields}})
                self.assertTrue(any("forbidden non-canonical status field" in p
                                    for p in check_messages.problems), check_messages.problems)

    def test_airflow_status_command_and_capabilities(self):
        for value in (True, False, None):
            check_messages.problems.clear()
            manifest = {"info": {
                "command": "get_capabilities", "sequence_id": "1", "result": 0,
                "protocol_version": "1.1.0", "schema_version": "1.1.0",
                "capabilities": {"flags": {"support_airflow_control": value,
                                             "support_cooling_filter": value}},
            }}
            check_messages.message("airflow flags", manifest)
            self.assertEqual(check_messages.problems, [])

        airflow = {
            "mode": "cooling", "cooling_filter_enabled": False,
            "modes": [
                {"mode": "cooling", "manual_parts": ["recirc-fan", "filter-unit", "exhaust-damper"],
                 "off_parts": ["recirc-damper"]},
                {"mode": "heating", "manual_parts": ["recirc-damper", "filter-unit"],
                 "off_parts": ["recirc-fan", "exhaust-damper"]},
            ],
            "parts": [
                {"id": "recirc-fan", "kind": "fan", "function": "recirculation",
                 "tool_id": "T0", "state_percent": 100, "min_percent": 0, "max_percent": 100},
                {"id": "filter-unit", "kind": "fan", "function": "filter",
                 "state_percent": 70, "min_percent": 10, "max_percent": 90},
                {"id": "exhaust-damper", "kind": "damper", "function": "chamber_damper",
                 "state_percent": 60, "min_percent": 40, "max_percent": 100},
                {"id": "recirc-damper", "kind": "damper", "function": "recirculation_damper",
                 "state_percent": 0, "min_percent": 30, "max_percent": 100},
            ],
        }
        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "1",
            "device": {"extruder": {"state": 1, "info": [
                          {"id": 0, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                           "spre": 65535, "hnow": 0}]},
                       "airflow": airflow},
        }}
        check_messages.problems.clear()
        check_messages.message("valid airflow status", status)
        self.assertEqual(check_messages.problems, [])

        for message in (
            {"print": {"command": "set_airflow", "sequence_id": "1",
                       "mode": "cooling", "cooling_filter_enabled": True}},
            {"print": {"command": "set_airflow", "sequence_id": "1",
                       "mode": "heating"}},
            {"print": {"command": "set_airflow", "sequence_id": "1", "result": 0}},
        ):
            check_messages.problems.clear()
            check_messages.message("valid airflow command", message)
            self.assertEqual(check_messages.problems, [])

        check_messages.problems.clear()
        check_messages.message("filter with non-cooling mode", {"print": {
            "command": "set_airflow", "sequence_id": "1",
            "mode": "heating", "cooling_filter_enabled": True}})
        self.assertTrue(any("cooling_filter_enabled is only accepted with mode cooling" in p
                            for p in check_messages.problems), check_messages.problems)

        invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_airflow_control": "yes"}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_cooling_filter": 1}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"airflow": {"mode": "turbo"}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"airflow": {
                "parts": [{"id": "p", "kind": "pump", "function": "other"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"airflow": {
                "parts": [{"id": "p", "kind": "fan", "function": "vent"}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"airflow": {
                "parts": [{"id": "p", "kind": "fan", "function": "other", "state_percent": 101}]}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"airflow": {
                "parts": [{"id": "p", "kind": "fan", "function": "other", "min_percent": -1}]}}}},
            {"print": {"command": "set_airflow", "sequence_id": "1"}},
            {"print": {"command": "set_airflow", "sequence_id": "1", "mode": "unknown"}},
            {"print": {"command": "set_airflow", "sequence_id": "1", "mode": "cooling",
                       "cooling_filter_enabled": "yes"}},
        )
        for message in invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid airflow message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems), check_messages.problems)

        import copy
        for mutate, fragment in (
            (lambda a: a["parts"].append(copy.deepcopy(a["parts"][0])),
             "parts repeats id 'recirc-fan'"),
            (lambda a: a["parts"][0].update(min_percent=90, max_percent=80),
             "min_percent 90 exceeds max_percent 80"),
            (lambda a: a["parts"][0].update(tool_id="T1"),
             "names tool 'T1', which is not reported"),
            (lambda a: a["modes"].append(copy.deepcopy(a["modes"][0])),
             "modes repeats mode 'cooling'"),
            (lambda a: a["modes"][0]["off_parts"].append("recirc-fan"),
             "manual_parts and off_parts overlap ['recirc-fan']"),
            (lambda a: a["modes"][0]["manual_parts"].append("missing-part"),
             "references unknown part 'missing-part'"),
            (lambda a: a.update(mode="exhaust"),
             "mode 'exhaust' is not in advertised modes"),
            (lambda a: a["parts"][0].update(max_percent=80),
             "exceeds max_percent 80"),
        ):
            bad = copy.deepcopy(status)
            mutate(bad["print"]["device"]["airflow"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad airflow status", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("manifest-only airflow flag in status", {"print": {
            "command": "push_status", "msg": 1, "support_airflow_control": True}})
        self.assertTrue(any("manifest-only flag support_airflow_control" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_device_modes_and_extension_modules(self):
        manifest = {"info": {
            "command": "get_capabilities", "sequence_id": "1", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {"device_modes": ["fdm", "laser", "cutting"],
                             "extension_types": ["cutter", "laser", "fan", "other"]},
        }}
        check_messages.problems.clear()
        check_messages.message("valid device modes manifest", manifest)
        self.assertEqual(check_messages.problems, [])

        for status in (
            {"print": {"command": "push_status", "msg": 1, "device": {"mode": "fdm"}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"mode": "laser",
                "extension_modules": [
                    {"id": "cutter-0", "kind": "cutter", "model": "Cutter",
                     "mount_state": "mounted", "calibration_state": "mount"},
                    {"id": "laser-0", "kind": "laser", "mount_state": "missing_module",
                     "calibration_state": "initial"},
                ]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "mode": "cutting", "extension_modules": []}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"mode": "unknown",
                "extension_modules": [{"id": "fan-0", "kind": "fan", "mount_state": "missing_cable",
                                       "calibration_state": "none"}]}}},
        ):
            check_messages.problems.clear()
            check_messages.message("valid device mode status", status)
            self.assertEqual(check_messages.problems, [])

        invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"device_modes": ["fdm", "resin"]}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"device_modes": ["fdm", "fdm"]}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"extension_types": ["fan", "blade"]}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"extension_types": ["fan", "fan"]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"mode": "resin"}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "extension_modules": [{"kind": "fan"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "extension_modules": [{"id": "m0", "kind": "blade"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "extension_modules": [{"id": "m0", "kind": "fan", "mount_state": "loose"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "extension_modules": [{"id": "m0", "kind": "fan", "calibration_state": "done"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "extension_modules": [{"id": "", "kind": "fan"}]}}},
        )
        for message in invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid device mode message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems), check_messages.problems)

        duplicate = {"print": {"command": "push_status", "msg": 1, "device": {
            "extension_modules": [{"id": "m0", "kind": "fan"}, {"id": "m0", "kind": "cutter"}]}}}
        check_messages.problems.clear()
        check_messages.message("duplicate extension ids", duplicate)
        self.assertTrue(any("extension_modules repeats id 'm0'" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_camera_and_file_transport_capabilities_and_stream_security(self):
        for value in (True, False, None):
            check_messages.problems.clear()
            manifest = {"info": {
                "command": "get_capabilities", "sequence_id": "1", "result": 0,
                "protocol_version": "1.1.0", "schema_version": "1.1.0",
                "capabilities": {"flags": {
                    "support_remote_liveview": value, "support_remote_file_transfer": value,
                    "support_model_download": value}},
            }}
            check_messages.message("transport availability flags", manifest)
            self.assertEqual(check_messages.problems, [])

        valid = {"print": {"command": "push_status", "msg": 1, "ipcam": {
            "rtsp_url": "rtsp://192.0.2.10:8554/display",
            "streams": [
                {"mode": "rtsp", "url": "rtsp://192.0.2.10:8554/live"},
                {"mode": "http", "url": "http://192.0.2.10/webcam/?action=stream"},
                {"mode": "http_snapshot", "url": "https://192.0.2.10/snapshot.jpg"},
            ],
        }}}
        check_messages.problems.clear()
        check_messages.message("valid LAN streams", valid)
        self.assertEqual(check_messages.problems, [])

        for message in (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_remote_liveview": "yes"}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_remote_file_transfer": 1}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_model_download": []}}}},
            {"print": {"command": "push_status", "msg": 1, "ipcam": {
                "streams": [{"mode": "rtmp", "url": "rtmp://192.0.2.10/live"}]}}},
            {"print": {"command": "push_status", "msg": 1, "ipcam": {
                "streams": [{"mode": "http", "url": 123}]}}},
        ):
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid transport message", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems), check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("unrelated vendor extension keys with author are accepted", {"print": {
            "command": "push_status", "msg": 1,
            "ext": {"acme": {"author": "someone", "authentication_mode": "local", "profile": "x",
                             "diagnostics": {"file": "boot.log"}, "heater_relay": True,
                             "relay_session": "generic"}}}})
        self.assertEqual(check_messages.problems, [])

        for ipcam, fragment in (
            ({"streams": [{"mode": "http", "url": "http://user:pass@192.0.2.10/stream"}]}, "carries credentials"),
            ({"streams": [{"mode": "http", "url": "http://127.0.0.1/stream"}]}, "loopback or unspecified host"),
            ({"streams": [{"mode": "http", "url": "http://192.0.2.10/live?token=secret"}]}, "credential-shaped query parameter"),
            ({"streams": [{"mode": "http", "url": "/relative/stream"}]}, "relative or hostless"),
            ({"streams": [{"mode": "rtsp", "url": "http://192.0.2.10/live"}]}, "does not match scheme"),
            ({"streams": [{"mode": "http", "url": "http://192.0.2.10/live?%ZZ"}]}, "malformed percent escape"),
            ({"streams": [{"mode": "http", "url": "http://192.0.2.10/live?action"}]}, "query string that cannot be parsed"),
            ({"stream_url": "opaque-session"}, "forbidden vendor camera transport field"),
            ({"tutk_server": "relay.example"}, "forbidden vendor camera transport field"),
            ({"vendor": {"tutk_server": "relay.example"}}, "forbidden vendor camera transport field ipcam.vendor.tutk_server"),
            ({"rtsp_url": "rtsp://user:pass@192.0.2.10/live"}, "rtsp_url URL carries credentials"),
            ({"streams": [{"mode": "http_snapshot", "url": "http://192.0.2.10/snapshot"}, {"mode": "http", "url": "http://192.0.2.10/stream"}]}, "not ordered best first"),
        ):
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad camera transport", {"print": {
                    "command": "push_status", "msg": 1, "ipcam": ipcam}})
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        for extension in ({"tutk_server": "relay.example"}, {"agora_channel": "session-7"},
                          {"vendor": {"brtc_token": "x"}},
                          {"camera": {"relay_session": "abc"}},
                          {"vendor": {"camera": {"file": "capture.jpg"}}},
                          {"camera": {"tutkServer": "relay.example"}}):
            with self.subTest(extension=extension):
                check_messages.problems.clear()
                check_messages.message("bad vendor camera transport", {"print": {
                    "command": "push_status", "msg": 1, "ext": {"acme": extension}}})
                self.assertTrue(any("vendor camera transport or credential field is forbidden" in p
                                    for p in check_messages.problems), check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("manifest-only camera transport flag in status", {"print": {
            "command": "push_status", "msg": 1, "support_remote_liveview": True}})
        self.assertTrue(any("manifest-only flag support_remote_liveview" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_remaining_device_telemetry_routing_power_and_links(self):
        for value in (True, False, None):
            check_messages.problems.clear()
            manifest = {"info": {
                "command": "get_capabilities", "sequence_id": "1", "result": 0,
                "protocol_version": "1.1.0", "schema_version": "1.1.0",
                "capabilities": {"flags": {
                    "support_internal_storage_print": value, "support_upgrade_kit": value},
                    "topology": {"tools": [{"id": "T0", "material_support": {"PLA": True, "PETG": False}}],
                                 "material_units": []}},
            }}
            check_messages.message("device telemetry flags", manifest)
            self.assertEqual(check_messages.problems, [])

        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "1",
            "device": {
                "extruder": {"state": 1, "info": [
                    {"id": 0, "temp": 25, "info": 0, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 0}]},
                "storage": {"print_medium": "internal"},
                "upgrade_kit_installed": True,
                "power": {"input_voltage_v": 230},
                "filament_switches": [{"id": "sw0", "installed": True, "calibration": "idle",
                    "routes": [
                        {"port": "in0", "filament_present": True},
                        {"port": "in1"},
                    ]}],
                "links": [{"kind": "toolhead", "id": "T0", "state": "online"},
                          {"kind": "material_unit", "id": "0", "state": "fault"}],
                "firmware": {"build_channel": "production"},
            },
            "ams": {"ams": [{"id": "0", "tray": [{"id": "0"}]}]},
            "vir_slot": [{"id": "255"}],
        }}
        check_messages.problems.clear()
        check_messages.message("valid device telemetry", status)
        self.assertEqual(check_messages.problems, [])

        invalid = (
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_internal_storage_print": "yes"}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"flags": {"support_upgrade_kit": 1}}}},
            {"info": {"command": "get_capabilities", "sequence_id": "1", "result": 0,
                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                      "capabilities": {"topology": {"tools": [{"id": "T0", "material_support": {"PLA": "yes"}}],
                                                     "material_units": []}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"storage": {"print_medium": "cloud"}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"upgrade_kit_installed": "yes"}}},
            {"print": {"command": "push_status", "msg": 1, "device": {"power": {"input_voltage_v": "230"}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "power": {"input_voltage_v": 0}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "filament_switches": [{"id": "sw0", "installed": True, "calibration": "idle"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "links": [{"kind": "camera", "id": "cam0", "state": "online"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "links": [{"kind": "toolhead", "id": "T0", "state": "busy"}]}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "firmware": {"build_channel": "beta"}}}},
            {"print": {"command": "push_status", "msg": 1, "device": {
                "firmware": {"build_channel": "nightly"}}}},
        )
        for message in invalid:
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("invalid device telemetry", message)
                self.assertTrue(any("does not match the schema" in p
                                    for p in check_messages.problems), check_messages.problems)

        import copy
        for mutate, fragment in (
            (lambda d: d["filament_switches"].append(
                {"id": "sw0", "installed": False, "calibration": "unknown", "routes": []}),
             "filament_switches repeats id 'sw0'"),
            (lambda d: d["filament_switches"][0]["routes"].append({"port": "in0"}),
             "repeats route port 'in0'"),
            (lambda d: d["links"].append({"kind": "toolhead", "id": "T0", "state": "offline"}),
             "device.links repeats toolhead id 'T0'"),
        ):
            bad = copy.deepcopy(status)
            mutate(bad["print"]["device"])
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("bad device telemetry refs", bad)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("empty switch/link arrays clear", {"print": {
            "command": "push_status", "msg": 1, "device": {
                "filament_switches": [], "links": []}}})
        self.assertEqual(check_messages.problems, [])

        check_messages.problems.clear()
        check_messages.message("manifest-only storage flag in status", {"print": {
            "command": "push_status", "msg": 1, "support_internal_storage_print": True}})
        self.assertTrue(any("manifest-only flag support_internal_storage_print" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_removable_storage_and_xcam_halt_contract(self):
        for state in ("absent", "ready", "error", "read_only", "unknown"):
            for sdcard in (True, False):
                with self.subTest(state=state, sdcard=sdcard):
                    check_messages.problems.clear()
                    check_messages.message("removable state", {"print": {
                        "command": "push_status", "msg": 1, "sdcard": sdcard,
                        "device": {"storage": {"print_medium": "removable",
                                               "removable_state": state}}}})
                    self.assertEqual(check_messages.problems, [])

        for bad in ("mounted", True, None):
            with self.subTest(bad=bad):
                check_messages.problems.clear()
                check_messages.message("bad removable state", {"print": {
                    "command": "push_status", "msg": 1,
                    "device": {"storage": {"removable_state": bad}}}})
                self.assertTrue(any("does not match the schema" in p for p in check_messages.problems),
                                check_messages.problems)

        for sensitivity in ("low", "medium", "high"):
            with self.subTest(sensitivity=sensitivity):
                check_messages.problems.clear()
                check_messages.message("halt request", {"xcam": {
                    "command": "xcam_control_set", "sequence_id": "1",
                    "module_name": "printing_monitor", "control": True, "enable": True,
                    "print_halt": True, "halt_print_sensitivity": sensitivity}})
                self.assertEqual(check_messages.problems, [])
                check_messages.message("halt status", {"print": {
                    "command": "push_status", "msg": 1,
                    "xcam": {"printing_monitor": True,
                             "halt_print_sensitivity": sensitivity,
                             "buildplate_marker_detector": True}}})
                self.assertEqual(check_messages.problems, [])

        for bad_message in (
            {"xcam": {"command": "xcam_control_set", "sequence_id": "1",
                      "module_name": "printing_monitor", "halt_print_sensitivity": "never_halt"}},
            {"print": {"command": "push_status", "msg": 1,
                       "xcam": {"halt_print_sensitivity": "never_halt"}}},
        ):
            with self.subTest(bad_message=bad_message):
                check_messages.problems.clear()
                check_messages.message("bad xcam halt", bad_message)
                self.assertTrue(any("does not match the schema" in p for p in check_messages.problems),
                                check_messages.problems)

    def test_trace_replay_manifest_replacement_status_merge_and_slot_group(self):
        state = {"manifest": None, "status": None}

        def manifest(flag):
            return {"info": {
                "command": "get_capabilities", "result": 0,
                "protocol_version": "1.1.0", "schema_version": "1.1.0",
                "capabilities": {"flags": {"support_airflow_control": flag},
                                 "topology": {"tools": [{"id": "T0"}], "material_units": []}},
            }}

        check_messages.update_replay_state(state, "trace:1", 1,
                                           {"direction": "printer_to_client", "message": manifest(True)})
        self.assertTrue(state["manifest"]["capabilities"]["flags"]["support_airflow_control"])
        full = {"print": {
            "command": "push_status", "msg": 0, "sequence_id": "1",
            "device": {
                "extruder": {"state": 1, "info": [
                    {"id": 0, "temp": 25, "info": 0, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 0}]},
                "nozzle": {"info": []},
            },
            "ams": {"ams": [{"id": "0", "tray": [{"id": "0"}]}], "cfs": [2, 3]},
            "vir_slot": [{"id": "255"}],
        }}
        check_messages.update_replay_state(state, "trace:2", 2,
                                           {"direction": "printer_to_client", "message": full})
        self.assertIn("cfs", state["status"]["ams"])
        slot_diff = {"print": {"command": "push_status", "msg": 1,
                               "ams": {"ams": []}, "vir_slot": [{"id": "255"}]}}
        check_messages.update_replay_state(state, "trace:3", 3,
                                           {"direction": "printer_to_client", "message": slot_diff})
        self.assertEqual(check_messages.problems, [])
        self.assertEqual(state["status"]["ams"], {"ams": []})
        self.assertEqual(state["status"]["vir_slot"], [{"id": "255"}])
        # A pushed manifest is a wholesale replacement, never merged with the earlier one.
        replacement = manifest(False); replacement["info"]["capabilities"]["flags"]["support_new"] = True
        check_messages.update_replay_state(state, "trace:4", 4,
                                           {"direction": "printer_to_client", "message": replacement})
        self.assertFalse(state["manifest"]["capabilities"]["flags"]["support_airflow_control"])
        self.assertTrue(state["manifest"]["capabilities"]["flags"]["support_new"])
        # A diff fills one storage child against the reconstructed total from the base.
        cam_total = {"print": {"command": "push_status", "msg": 1,
                               "device": {"cam": {"tl_free_kb": 10, "tl_total_kb": 20}}}}
        check_messages.update_replay_state(state, "trace:5", 5,
                                           {"direction": "printer_to_client", "message": cam_total})
        self.assertEqual(check_messages.problems, [])
        cam_bad = {"print": {"command": "push_status", "msg": 1,
                             "device": {"cam": {"tl_free_kb": 30}}}}
        check_messages.update_replay_state(state, "trace:6", 6,
                                           {"direction": "printer_to_client", "message": cam_bad})
        self.assertTrue(any("tl_free_kb 30 exceeds tl_total_kb 20" in p
                            for p in check_messages.problems), check_messages.problems)

        check_messages.problems.clear()
        no_base = {"manifest": None, "status": None, "files": {}}
        check_messages.update_replay_state(no_base, "trace:7", 7,
                                           {"direction": "printer_to_client", "message": {"print": {
                                               "command": "push_status", "msg": 1,
                                               "print_percent": 44}}})
        self.assertIsNone(no_base["status"])

        # A version-only manifest reply replaces the earlier manifest and drops all earlier permissions.
        version_only = {"info": {"command": "get_capabilities", "result": 0,
                                 "protocol_version": "1.1.0", "schema_version": "1.1.0"}}
        check_messages.update_replay_state(state, "trace:8", 8,
                                           {"direction": "printer_to_client", "message": version_only})
        self.assertNotIn("capabilities", state["manifest"])
        self.assertEqual(check_messages.manifest_capabilities(state["manifest"]), {})

        # A diff carrying one power child merges with the stored child; a nozzle diff merges key by key.
        state["status"] = {"device": {"power": {"input_voltage_v": 230},
                                      "nozzle": {"reader_state": "idle",
                                                 "info": [{"id": 0}, {"id": 1}]}}}
        check_messages.update_replay_state(state, "trace:9", 9, {"direction": "printer_to_client", "message": {
            "print": {"command": "push_status", "msg": 1,
                      "device": {"power": {"input_voltage_v": 121},
                                 "nozzle": {"info": [{"id": 1}]}}}}})
        self.assertEqual(check_messages.problems, [])
        self.assertEqual(state["status"]["device"]["power"],
                         {"input_voltage_v": 121})
        self.assertEqual(state["status"]["device"]["nozzle"],
                         {"reader_state": "idle", "info": [{"id": 1}]})

    def test_cross_domain_manifest_and_status_references(self):
        manifest = {"info": {
            "command": "get_capabilities", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {"topology": {
                "tools": [{"id": "T0"}, {"id": "T1"}],
                "material_units": [{
                    "ams_id": 0, "model": "Box 2", "lane_count": 2, "feeds": ["T0"],
                    "dryer": True, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": False,
                    "zones": [{"zone_id": 0, "zone_slots": [0], "dryer": True,
                               "dry_temp_min": 45, "dry_temp_max": 65}],
                }],
                "nozzle_racks": [{"id": "rack-a", "kind": "shared", "positions": [
                    {"id": 0, "tools": ["T0"]}]}],
            }},
        }}
        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "1",
            "device": {
                "extruder": {"state": 2, "info": [
                    {"id": 0, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 0},
                    {"id": 1, "temp": 25, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 1},
                ]},
                "nozzle": {
                    "info": [
                        {"id": 0, "diameter": 0.4, "type": "HS01"},
                        {"id": 1, "diameter": 0.4, "type": "HS01"},
                        {"id": 2, "diameter": 0.4, "type": "HS01",
                         "home_position": {"rack_id": "rack-b", "position_id": 0}},
                    ],
                    "racks": [{"id": "rack-a", "position": "center", "state": "idle",
                               "positions": [{"id": 0, "occupied": False},
                                             {"id": 1, "occupied": True, "nozzle_id": 2}]}],
                    "exchange": None,
                },
                "airflow": {
                    "mode": "heating", "cooling_filter_enabled": True,
                    "parts": [{"id": "p", "kind": "fan", "function": "other",
                               "state_percent": 50, "min_percent": 60, "max_percent": 70}],
                    "modes": [{"mode": "cooling", "manual_parts": ["p", "missing"],
                               "off_parts": ["p"]}],
                },
            },
            "ams": {
                "ams": [
                    {"id": "0", "tray": [{"id": "0"}, {"id": "2"}],
                     "zone_info": [{"zone_id": 5}]},
                    {"id": "1", "tray": []},
                ],
                "backup_groups": [{"tool_id": "T1", "slots": [
                    {"ams_id": 0, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}],
            },
            "vir_slot": [{"id": "255"}, {"id": "254"}],
        }}
        check_messages.message("cross-domain status", status, manifest=manifest)
        fragments = (
            "zone_info zone_id 5 names no topology zone",
            "tray 2 is outside lane_count 2",
            "status unit 1 has no topology material_units entry",
            "device.nozzle rack 'rack-a' position 1 names no topology position",
            "home_position rack_id 'rack-b' names no topology rack",
            "state_percent 50 is below min_percent 60",
            "manual_parts and off_parts overlap",
            "references unknown part 'missing'",
            "cooling_filter_enabled is true outside cooling mode",
            "reaches no tool 'T1'",
            "reaches T0, not T1",
        )
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

    def test_topology_feed_routing_and_slot_limits(self):
        topology = {
            "tools": [{"id": "T0"}, {"id": "T0"}],
            "material_units": [
                {"ams_id": 0, "model": "Box", "lane_count": 64, "feeds": ["T9"],
                 "lane_feeds": ["T0"], "dryer": False, "rfid": False},
                {"ams_id": 0, "model": "Box", "lane_count": 1, "feeds": ["T0"],
                 "dryer": False, "rfid": False},
            ],
        }
        check_messages.check_topology("topology", topology)
        for fragment in ("repeats a tool id", "do not run T0 to T1",
                         "repeats ams_id 0", "feed tool 'T9' is not in topology.tools",
                         "lane_feeds has 1 entries for lane_count 64",
                         "more than 64"):
            with self.subTest(fragment=fragment):
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)

    def test_command_context_capacity_options_airflow_and_zone_drying(self):
        manifest = {"info": {
            "command": "get_capabilities", "result": 0,
            "protocol_version": "1.1.0", "schema_version": "1.1.0",
            "capabilities": {
                "flags": {
                    "support_filament_slots": True, "support_manual_multicolor": False,
                    "support_pa_profile_mode": False, "support_external_change_assist": False,
                    "support_bed_leveling": 1, "support_airflow_control": True,
                    "support_cooling_filter": False, "support_zone_drying": True,
                    "support_remote_dry": True,
                },
                "limits": {"max_slot_colors": 2},
                "topology": {
                    "tools": [{"id": "T0"}],
                    "material_units": [{
                        "ams_id": 0, "model": "Dryer", "lane_count": 2, "feeds": ["T0"],
                        "dryer": True, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": False,
                        "zones": [
                            {"zone_id": 0, "zone_slots": [0], "dryer": True},
                            {"zone_id": 1, "zone_slots": [1], "dryer": False},
                        ],
                    }],
                },
            },
        }}
        status = {"device": {"airflow": {"modes": [{"mode": "cooling"}, {"mode": "heating"}]}}}
        commands = (
            ({"print": {"command": "ams_filament_setting", "sequence_id": "1",
                        "ams_id": 0, "slot_id": 0, "tray_color": "FF0000FF",
                        "cols": ["FF0000FF", "00FF00FF", "0000FFFF"], "ctype": 0,
                        "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
             ("requires support_manual_multicolor true", "above max_slot_colors 2")),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf",
                        "pa_profile_mode": "per_nozzle", "auto_bed_leveling": 2,
                        "filament_mapping": [{"filament_index": 0, "ams_id": 0,
                                              "slot_id": 0, "extruder_id": 0}]}},
             ("requires support_pa_profile_mode true", "is not offered by support_bed_leveling 1",
              "requires support_filament_mapping true")),
            ({"print": {"command": "set_airflow", "sequence_id": "1",
                        "mode": "exhaust"}}, ("is not advertised",)),
            ({"print": {"command": "set_airflow", "sequence_id": "1",
                        "mode": "cooling", "cooling_filter_enabled": True}},
             ("requires support_cooling_filter true",)),
            ({"print": {"command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0,
                        "zone_id": 1, "mode": 1, "filament": "PLA", "temp": 50, "duration": 1}},
             ("is not dryable",)),
            ({"print": {"command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0,
                        "zone_id": 0, "mode": 1, "filament": "PLA", "temp": 70, "duration": 1}},
             ("outside zone range",)),
            ({"print": {"command": "ams_filament_drying", "sequence_id": "1", "ams_id": 0,
                        "mode": 1, "filament": "PLA", "temp": 70, "duration": 1}},
             ("outside unit range",)),
        )
        for command, fragments in commands:
            with self.subTest(command=command):
                check_messages.problems.clear()
                check_messages.message("context command", command, manifest=manifest, status=status)
                for fragment in fragments:
                    self.assertTrue(any(fragment in p for p in check_messages.problems),
                                    (fragment, check_messages.problems))
        check_messages.problems.clear()
        check_messages.message("airflow empty mode list", {"print": {
            "command": "set_airflow", "sequence_id": "1", "mode": "cooling"}},
            manifest=manifest, status={"device": {"airflow": {"modes": []}}})
        self.assertTrue(any("is not advertised" in p for p in check_messages.problems),
                        check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("zone start blocked by state and reason", {"print": {
            "command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0, "zone_id": 0,
            "mode": 1, "filament": "PLA", "temp": 50, "duration": 1}},
            manifest=manifest, status={"ams": {"ams": [{"id": "0", "tray": [],
                "zone_info": [{"zone_id": 0, "dry_status": 2, "dry_sf_reason": [1]}]}]}})
        self.assertTrue(any("cannot start" in p for p in check_messages.problems),
                        check_messages.problems)
        self.assertTrue(any("blocked by dry_sf_reason [1]" in p for p in check_messages.problems),
                        check_messages.problems)

    def test_schema_versions_command_registration_flags_and_closed_objects(self):
        schema = check_messages.SCHEMA
        self.assertIn("v1_1", schema["$id"])
        for path in sorted((check_messages.ROOT / "golden").glob("*.jsonl")):
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                rec = json.loads(line)
                msg = rec.get("message")
                if not isinstance(msg, dict):
                    continue
                info = msg.get("info")
                if isinstance(info, dict) and info.get("command") == "get_capabilities" and isinstance(info.get("capabilities"), dict):
                    self.assertEqual(info.get("protocol_version"), "1.1.0", f"{path.name}:{n}")
                    self.assertEqual(info.get("schema_version"), "1.1.0", f"{path.name}:{n}")

        def walk(node, found):
            if isinstance(node, dict):
                command = (node.get("properties") or {}).get("command") if isinstance(node.get("properties"), dict) else None
                if isinstance(command, dict):
                    if isinstance(command.get("const"), str):
                        found.add(command["const"])
                    if isinstance(command.get("enum"), list):
                        found.update(value for value in command["enum"] if isinstance(value, str))
                for value in node.values():
                    walk(value, found)
            elif isinstance(node, list):
                for value in node:
                    walk(value, found)
        found = set(); walk(schema["$defs"], found)
        refs = {item["$ref"].rsplit("/", 1)[-1] for item in schema["oneOf"]}
        for name, definition in schema["$defs"].items():
            if not isinstance(definition, dict):
                continue
            own = set(); walk(definition, own)
            if own:
                self.assertIn(name, refs)
        flags = schema["$defs"]["CapabilityManifest"]["properties"]["capabilities"]["properties"]["flags"]["properties"]
        for flag in ("support_airflow_control", "support_cooling_filter",
                     "support_remote_liveview", "support_remote_file_transfer",
                     "support_model_download", "support_internal_storage_print",
                     "support_upgrade_kit",
                     "support_idle_heating_protection",
                     "support_zone_drying", "support_consistency_recovery",
                     "support_manual_multicolor", "support_pa_profile_mode",
                     "support_external_change_assist"):
            with self.subTest(flag=flag):
                self.assertEqual(flags[flag]["type"], ["boolean", "null"])
        for removed in ("support_local_liveview", "support_local_file_transfer",
                        "support_filament_switch_match", "support_filament_setting_while_printing",
                        "support_filament_change_abort", "support_smart_nozzle_blob_detection",
                        "support_nozzle_rack", "support_xcam_spaghetti_detector"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, flags)
        self.assertEqual(schema["$defs"]["DeviceStorage"]["properties"]["removable_state"]["enum"],
                         ["absent", "ready", "error", "read_only", "unknown"])
        self.assertEqual(schema["$defs"]["XcamControlSet"]["properties"]["xcam"]["properties"]
                         ["halt_print_sensitivity"]["enum"], ["low", "medium", "high"])
        print_props = schema["$defs"]["PrintPushStatus"]["properties"]["print"]["properties"]
        self.assertNotIn("job", print_props)
        self.assertNotIn("job_state", print_props)
        xcam_props = schema["$defs"]["PrintPushStatus"]["properties"]["print"]["properties"]["xcam"]["properties"]
        self.assertNotIn("print_halt", xcam_props)
        self.assertEqual(xcam_props["halt_print_sensitivity"]["enum"], ["low", "medium", "high"])
        self.assertNotIn("spaghetti_detection", xcam_props)
        self.assertNotIn("spaghetti_detector_sensitivity", xcam_props)
        self.assertEqual(schema["$defs"]["XcamControlSet"]["properties"]["xcam"]["properties"]
                         ["print_halt"]["type"], "boolean")
        self.assertIs(schema["$defs"]["ToolStatus"]["properties"]["info"]["items"]["additionalProperties"], False)
        self.assertIs(schema["$defs"]["FilamentMapping"]["items"]["additionalProperties"], False)
        self.assertNotIn("CustomFields", schema["$defs"])
        self.assertNotIn("CustomCommand", schema["$defs"])

    def test_serialized_trace_message_size_limit(self):
        big = {"print": {"command": "push_status", "msg": 1, "pad": "a" * (64 * 1024)}}
        check_messages.check_size("big", big, "printer_to_client")
        self.assertTrue(any("64 KiB or more" in p for p in check_messages.problems),
                        check_messages.problems)
        check_messages.problems.clear()
        check_messages.check_size("small", {"print": {"command": "push_status", "msg": 1}},
                                  "printer_to_client")
        self.assertEqual(check_messages.problems, [])

    def test_command_context_safety_recovery_gates_and_transitions(self):
        check_messages.problems.clear()
        check_messages.message("missing safety flag", {"print": {
            "command": "print_option", "sequence_id": "1", "idle_heating_protection": 1}},
            manifest={"info": {"command": "get_capabilities", "result": 0,
                               "protocol_version": "1.1.0", "schema_version": "1.1.0",
                               "capabilities": {"flags": {}}}})
        self.assertTrue(any("requires support_idle_heating_protection true" in p
                            for p in check_messages.problems), check_messages.problems)

        safety_manifest = {"info": {"command": "get_capabilities", "result": 0,
                                    "protocol_version": "1.1.0", "schema_version": "1.1.0",
                                    "capabilities": {"flags": {
                                        "support_idle_heating_protection": True}}}}
        check_messages.problems.clear()
        check_messages.message("supported safety write", {"print": {
            "command": "print_option", "sequence_id": "1", "idle_heating_protection": 1}},
            manifest=safety_manifest)
        self.assertEqual(check_messages.problems, [])

        recovery_manifest = {"info": {"command": "get_capabilities", "result": 0,
                                      "protocol_version": "1.1.0", "schema_version": "1.1.0",
                                      "capabilities": {"flags": {
                                          "support_consistency_recovery": True,
                                          "support_send_to_sd": True}}}}
        cases = (
            ({"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
             {"upgrade_state": {"consistency_request": True, "force_upgrade": True}},
             "mandatory update takes precedence"),
            ({"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
             {"upgrade_state": {"consistency_request": True, "status": "DOWNLOADING"}},
             "update is in progress"),
            ({"upgrade": {"command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
             {"upgrade_state": {"consistency_request": False}},
             "no outstanding consistency recovery request"),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf"}},
             {"upgrade_state": {"consistency_request": True}},
             "consistency_request is true"),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf"}},
             {"upgrade_state": {"force_upgrade": True}},
             "force_upgrade is true"),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf"}},
             {"upgrade_state": {"dis_state": 2}},
             "update is in progress"),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf"}},
             {"upgrade_state": {"status": "DOWNLOADING"}},
             "update is in progress"),
            ({"print": {"command": "project_file", "sequence_id": "1",
                        "param": "Metadata/plate_1.gcode", "file": "Cube.gcode.3mf"}},
             {"upgrade_state": {"consistency_request": False}, "gcode_state": "RUNNING"},
             "cannot start a print while the printer is printing"),
        )
        for request, status, fragment in cases:
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("recovery gate", request,
                                       manifest=recovery_manifest, status=status)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("missing recovery flag", {"upgrade": {
            "command": "consistency_confirm", "sequence_id": "1", "src_id": 1}},
            manifest={"info": {"command": "get_capabilities", "result": 0,
                               "protocol_version": "1.1.0", "schema_version": "1.1.0",
                               "capabilities": {"flags": {}}}})
        self.assertTrue(any("requires support_consistency_recovery true" in p
                            for p in check_messages.problems), check_messages.problems)

        check_messages.problems.clear()
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "FLASHING"}},
            {"upgrade_state": {"consistency_request": True, "status": "UPGRADE_FAIL", "err_code": 32}})
        self.assertEqual(check_messages.problems, [])
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "UPGRADE_FAIL"}},
            {"upgrade_state": {"consistency_request": False, "status": "UPGRADE_FAIL"}})
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)
        check_messages.problems.clear()
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "UPGRADE_SUCCESS"}},
            {"upgrade_state": {"consistency_request": False, "status": "IDLE"}})
        self.assertEqual(check_messages.problems, [])
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "DOWNLOADING"}},
            {"upgrade_state": {"consistency_request": False, "status": "IDLE"}})
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)
        check_messages.problems.clear()
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "FLASHING"}},
            {"upgrade_state": {"consistency_request": False, "status": "UPGRADE_SUCCESS"}})
        self.assertEqual(check_messages.problems, [])
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "UPGRADE_SUCCESS"}},
            {"upgrade_state": {"consistency_request": False, "status": "UPGRADE_SUCCESS", "dis_state": 2}})
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)
        check_messages.problems.clear()
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "IDLE"}},
            {"upgrade_state": {"consistency_request": False, "status": "IDLE"}},
            recovery_success=True)
        self.assertEqual(check_messages.problems, [])
        check_messages.check_upgrade_transition(
            "transition", {"upgrade_state": {"consistency_request": True, "status": "IDLE"}},
            {"upgrade_state": {"consistency_request": False, "status": "IDLE"}})
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

        check_messages.problems.clear()
        check_messages.message("manifest-only gate ignores status flag", {"print": {
            "command": "ams_filament_setting", "sequence_id": "1", "ams_id": 0, "slot_id": 0,
            "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
            "nozzle_temp_min": 190, "nozzle_temp_max": 230}},
            manifest={"info": {"command": "get_capabilities", "result": 0,
                               "protocol_version": "1.1.0", "schema_version": "1.1.0",
                               "capabilities": {"flags": {}}}},
            status={"support_filament_slots": True})
        self.assertTrue(any("requires support_filament_slots true" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_recovery_success_persists_across_intervening_reports(self):
        def push(step, msg, upgrade):
            return {"direction": "printer_to_client", "message": {"print": {
                "command": "push_status", "msg": msg, "sequence_id": str(step),
                "upgrade_state": upgrade}}}

        state = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(state, "trace", 1, push(
            1, 0, {"status": "FLASHING", "consistency_request": True}))
        check_messages.update_replay_state(state, "trace", 2, push(
            2, 1, {"status": "UPGRADE_SUCCESS"}))
        check_messages.update_replay_state(state, "trace", 3, push(
            3, 1, {"status": "IDLE"}))
        check_messages.update_replay_state(state, "trace", 4, push(
            4, 1, {"status": "IDLE", "consistency_request": False}))
        self.assertEqual(check_messages.problems, [])

        premature = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(premature, "trace", 1, push(
            1, 0, {"status": "FLASHING", "consistency_request": True}))
        check_messages.update_replay_state(premature, "trace", 2, push(
            2, 1, {"status": "IDLE"}))
        check_messages.update_replay_state(premature, "trace", 3, push(
            3, 1, {"status": "IDLE", "consistency_request": False}))
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

        failed = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(failed, "trace", 1, push(
            1, 0, {"status": "FLASHING", "consistency_request": True}))
        check_messages.update_replay_state(failed, "trace", 2, push(
            2, 1, {"status": "UPGRADE_SUCCESS"}))
        check_messages.update_replay_state(failed, "trace", 3, push(
            3, 1, {"status": "UPGRADE_FAIL", "err_code": 32}))
        check_messages.update_replay_state(failed, "trace", 4, push(
            4, 1, {"status": "IDLE", "consistency_request": False}))
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

        # Success from a previous, already-cleared request must not carry into a newly raised one.
        stale = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(stale, "trace", 1, push(
            1, 0, {"status": "UPGRADE_SUCCESS", "consistency_request": False}))
        check_messages.update_replay_state(stale, "trace", 2, push(
            2, 1, {"status": "IDLE", "consistency_request": True}))
        check_messages.update_replay_state(stale, "trace", 3, push(
            3, 1, {"status": "IDLE", "consistency_request": False}))
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

        # Even if the old UPGRADE_SUCCESS status is retained while the new request starts, it is stale.
        retained = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(retained, "trace", 1, push(
            1, 0, {"status": "UPGRADE_SUCCESS", "consistency_request": False}))
        check_messages.update_replay_state(retained, "trace", 2, push(
            2, 1, {"consistency_request": True}))
        check_messages.update_replay_state(retained, "trace", 3, push(
            3, 1, {"status": "IDLE"}))
        check_messages.update_replay_state(retained, "trace", 4, push(
            4, 1, {"status": "IDLE", "consistency_request": False}))
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

        # Exact stale merged-status repro: UPGRADE_SUCCESS/false -> consistency_request true -> false.
        merged_stale = {"manifest": None, "status": None, "files": {}}
        check_messages.problems.clear()
        check_messages.update_replay_state(merged_stale, "trace", 1, push(
            1, 0, {"status": "UPGRADE_SUCCESS", "consistency_request": False}))
        check_messages.update_replay_state(merged_stale, "trace", 2, push(
            2, 1, {"consistency_request": True}))
        check_messages.update_replay_state(merged_stale, "trace", 3, push(
            3, 1, {"consistency_request": False}))
        self.assertTrue(any("clears only after successful verification" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_semantic_negative_expectations_cover_and_fail_when_removed(self):
        self.assertEqual(set(check_messages.TRACE_RULES_MEANT_TO_FAIL),
                         set(check_messages.TRACE_SEMANTIC_EXPECTATIONS))
        valid = {"print": {"command": "push_status", "msg": 1, "ipcam": {
            "streams": [{"mode": "http", "url": "http://192.0.2.10/live"}]}}}
        check_messages.problems.clear()
        check_messages.check_semantic_expectation("replaced", {"message": valid},
                                                  "URL carries credentials")
        self.assertTrue(any("expected semantic diagnostic 'URL carries credentials'" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_slot_reach_checks_for_filament_switches_and_nozzles(self):
        manifest = {"info": {"command": "get_capabilities", "result": 0,
                             "protocol_version": "1.1.0", "schema_version": "1.1.0",
                             "capabilities": {"flags": {"support_send_to_sd": True},
                                              "topology": {
                                                  "tools": [{"id": "T0"}, {"id": "T1"}],
                                                  "material_units": [{
                                                      "ams_id": 0, "model": "Box 2",
                                                      "lane_count": 2, "feeds": ["T0"],
                                                      "dryer": False, "rfid": False}]}}}}
        status = {"print": {
            "command": "push_status", "msg": 1, "sequence_id": "1",
            "device": {
                "extruder": {"state": 2, "info": [
                    {"id": 0, "temp": 24, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 0},
                    {"id": 1, "temp": 24, "info": 8, "snow": 65535, "star": 65535,
                     "spre": 65535, "hnow": 1}]},
                "nozzle": {"info": [
                    {"id": 0, "diameter": 0.4, "type": "HS01"},
                    {"id": 1, "diameter": 0.4, "type": "HS01"}]},
                "filament_switches": [{"id": "sw0", "installed": True, "calibration": "idle",
                    "routes": [{"port": "p0", "filament_present": True}]}],
            },
            "ams": {"ams": [{"id": "0", "tray": [{"id": "0"}, {"id": "1"}]}]},
            "vir_slot": [{"id": "255"}, {"id": "254"}],
        }}
        check_messages.problems.clear()
        check_messages.message("valid nozzle and switch status", status, manifest=manifest)
        self.assertEqual(check_messages.problems, [])

        wide = {"info": {"command": "get_capabilities", "result": 0,
                         "protocol_version": "1.1.0", "schema_version": "1.1.0",
                         "capabilities": {"flags": {"support_filament_slots": True,
                                                    "support_fms": True,
                                                    "support_filament_mapping": True},
                                          "topology": {
                                              "tools": [{"id": "T0"}, {"id": "T1"},
                                                        {"id": "T2"}, {"id": "T3"}],
                                              "material_units": [
                                                  {"ams_id": 0, "model": "Box 4", "lane_count": 4,
                                                   "feeds": ["T0"], "dryer": False, "rfid": False},
                                                  {"ams_id": 1, "model": "Box 4", "lane_count": 4,
                                                   "feeds": ["T1", "T3"], "dryer": False, "rfid": False}]}}}}
        check_messages.problems.clear()
        check_messages.message("mapping beyond lane and invalid external slot", {"print": {
            "command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
            "filament_mapping": [
                {"filament_index": 0, "ams_id": 0, "slot_id": 4, "extruder_id": 0},
                {"filament_index": 1, "ams_id": 255, "slot_id": 1, "extruder_id": 0}]}},
            manifest=wide)
        self.assertTrue(any("slot (0, 4) is outside lane_count 4" in p
                            for p in check_messages.problems), check_messages.problems)
        self.assertTrue(any("external slot (255, 1) must use slot_id 0" in p
                            for p in check_messages.problems), check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("load beyond lane", {"print": {
            "command": "ams_change_filament", "sequence_id": "1", "ams_id": 0,
            "slot_id": 4, "extruder_id": 0, "curr_temp": -1, "tar_temp": 220}},
            manifest=wide)
        self.assertTrue(any("slot (0, 4) is outside lane_count 4" in p
                            for p in check_messages.problems), check_messages.problems)
        self.assertTrue(any("cannot reach T0" in p for p in check_messages.problems),
                        check_messages.problems)
        self.assertEqual(check_messages.slot_tools(None, 0, 0), None)
        self.assertEqual(check_messages.slot_tools(wide["info"]["capabilities"]["topology"], 0, 4), set())

        # External slot numbering is intrinsic and enforced without manifest topology.
        for request, fragment in (
            ({"print": {"command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
                        "filament_mapping": [{"filament_index": 0, "ams_id": 255,
                                              "slot_id": 1, "extruder_id": 0}]}},
             "external slot (255, 1) must use slot_id 0"),
            ({"print": {"command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
                        "filament_mapping": [{"filament_index": 0, "ams_id": 255,
                                              "slot_id": 0, "extruder_id": 1}]}},
             "external slot (255, 0) reaches T0, not T1"),
            ({"print": {"command": "ams_change_filament", "sequence_id": "1", "ams_id": 254,
                        "slot_id": 1, "extruder_id": 1, "curr_temp": -1, "tar_temp": 220}},
             "external slot (254, 1) must use slot_id 0"),
            ({"print": {"command": "ams_change_filament", "sequence_id": "1", "ams_id": 254,
                        "slot_id": 0, "extruder_id": 0, "curr_temp": -1, "tar_temp": 220}},
             "external slot (254, 0) reaches T1, not T0"),
        ):
            with self.subTest(fragment=fragment):
                check_messages.problems.clear()
                check_messages.message("topology-free external slot", request)
                self.assertTrue(any(fragment in p for p in check_messages.problems),
                                check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("topology-free valid mapping", {"print": {
            "command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
            "filament_mapping": [
                {"filament_index": 0, "ams_id": 1, "slot_id": 0, "extruder_id": 1},
                {"filament_index": 2, "ams_id": 255, "slot_id": 0, "extruder_id": 0}]}})
        self.assertEqual(check_messages.problems, [])

        # With >15 tools, even an external slot must reach tool 0.
        sixteen = {"info": {"command": "get_capabilities", "result": 0,
                            "protocol_version": "1.1.0", "schema_version": "1.1.0",
                            "capabilities": {
                                "flags": {"support_filament_mapping": True, "support_send_to_sd": True},
                                "topology": {"tools": [{"id": f"T{i}"} for i in range(16)],
                                             "material_units": []}}}}
        check_messages.problems.clear()
        check_messages.message("external mapping tool 0 on 16-tool printer", {"print": {
            "command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
            "filament_mapping": [{"filament_index": 0, "ams_id": 255,
                                  "slot_id": 0, "extruder_id": 0}]}},
            manifest=sixteen)
        self.assertEqual(check_messages.problems, [])
        check_messages.problems.clear()
        check_messages.message("external mapping tool 5 on 16-tool printer", {"print": {
            "command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
            "filament_mapping": [{"filament_index": 0, "ams_id": 250,
                                  "slot_id": 0, "extruder_id": 5}]}},
            manifest=sixteen)
        self.assertTrue(any("names tool 5" in p for p in check_messages.problems),
                        check_messages.problems)
        self.assertTrue(any("cannot reach tool 0 on a Printer reporting tool 0 alone" in p
                            for p in check_messages.problems), check_messages.problems)
        check_messages.problems.clear()
        check_messages.message("external mapping without tool on 16-tool printer", {"print": {
            "command": "gcode_file", "sequence_id": "1", "param": "plate_1.gcode",
            "filament_mapping": [{"filament_index": 0, "ams_id": 250, "slot_id": 0}]}},
            manifest=sixteen)
        self.assertTrue(any("cannot reach tool 0 on a Printer reporting tool 0 alone" in p
                            for p in check_messages.problems), check_messages.problems)

    def test_batch_utf8_bytes_and_re2_filter_syntax(self):
        manifest = {"info": {"command": "get_capabilities", "result": 0,
                             "protocol_version": "1.1.0", "schema_version": "1.1.0",
                             "capabilities": {"flags": {"support_files_batch": True}}}}
        paths = ["测" * 400 + f"{i}.gcode" for i in range(50)]
        request = {"files": {"command": "delete", "sequence_id": "1",
                             "root": "gcodes", "paths": paths}}
        self.assertLess(sum(len(json.dumps(path, ensure_ascii=False)) for path in paths), 48 * 1024)
        self.assertGreater(sum(len(json.dumps(path, ensure_ascii=False).encode("utf-8"))
                               for path in paths), 48 * 1024)
        check_messages.problems.clear()
        check_messages.message("CJK batch path bytes", request, manifest=manifest)
        self.assertTrue(any("paths too long" in p for p in check_messages.problems),
                        check_messages.problems)

        for message in (
            {"info": {"command": "get_print_history", "sequence_id": "1", "filter": "\\p{L}+"}},
            {"info": {"command": "get_print_history", "sequence_id": "1", "filter": "\\pL+"}},
            {"info": {"command": "get_print_history", "sequence_id": "1", "filter": "[\\p{Han}]+"}},
            {"info": {"command": "get_print_history", "sequence_id": "1", "filter": "[\\pL]"}},
            {"files": {"command": "list", "sequence_id": "1", "root": "gcodes", "path": "",
                       "filter": "\\p{Greek}+"}},
            {"files": {"command": "list", "sequence_id": "1", "root": "gcodes", "path": "",
                       "filter": "(?i)benchy"}},
        ):
            with self.subTest(message=message):
                check_messages.problems.clear()
                check_messages.message("valid RE2 filter", message)
                self.assertEqual(check_messages.problems, [])

        for filt in ("(", "(?=a)", "(?<=a)", "\\p{}", "\\p{NotAProperty}", "[z-a]",
                     "(a)\\1", "(?P<name>a)(?P=name)", "\\k<name>"):
            with self.subTest(filter=filt):
                check_messages.problems.clear()
                check_messages.message("invalid RE2 filter", {"info": {
                    "command": "get_print_history", "sequence_id": "1", "filter": filt}})
                self.assertTrue(any("invalid filter" in p for p in check_messages.problems),
                                check_messages.problems)

    def test_protocol_explorer_registers_device_mode_parts_and_guards_primitives(self):
        explorer = check_messages.ROOT / "tools" / "protocol_explorer"
        manifest = json.loads((explorer / "data" / "manifest.json").read_text(encoding="utf-8"))
        keys = {key for part in manifest["parts"] for key in part["keys"]}
        self.assertIn("capabilities.device_modes", keys)
        self.assertIn("capabilities.extension_types", keys)
        app = (explorer / "src" / "app.js").read_text(encoding="utf-8")
        self.assertIn("obj === null || typeof obj !== 'object' || Array.isArray(obj)", app)
        self.assertIn("g.plain !== undefined", app)

    def test_negative_trace_registration_separates_schema_and_semantic_failures(self):
        for path in sorted((check_messages.ROOT / "negative").glob("*.jsonl")):
            name = path.relative_to(check_messages.ROOT).as_posix()
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("direction") == "client_internal" or not isinstance(rec.get("message"), dict):
                    continue
                key = (name, rec.get("step"))
                errs = list(check_messages.MESSAGE.iter_errors(rec["message"]))
                with self.subTest(trace=name, step=rec.get("step")):
                    if errs:
                        self.assertIn(key, check_messages.TRACE_STEPS_MEANT_TO_FAIL)
                        self.assertNotIn(key, check_messages.TRACE_RULES_MEANT_TO_FAIL)
                    else:
                        self.assertNotIn(key, check_messages.TRACE_STEPS_MEANT_TO_FAIL)
                        if key in check_messages.TRACE_RULES_MEANT_TO_FAIL:
                            self.assertEqual(errs, [])

    def test_new_golden_messages_validate_against_old_schema(self):
        # Pinned copy of main's 0529774 schema so this regression runs offline and in shallow CI checkouts.
        fixtures = pathlib.Path(__file__).resolve().parent / "fixtures"
        golden_names = ("19_status_settings_and_camera.jsonl", "20_xcam_capabilities.jsonl",
                        "21_nozzle_and_drying_fans.jsonl", "22_extension_boundaries.jsonl",
                        "23_safety_controls.jsonl", "24_drying_zones.jsonl",
                        "25_consistency_recovery.jsonl", "26_multicolor_material_capacity.jsonl",
                        "27_nozzle_racks.jsonl", "28_airflow.jsonl",
                        "29_extension_modules.jsonl", "30_camera_transport.jsonl",
                        "31_telemetry_routing_power_links.jsonl")
        # Commands added after 0529774 are outside the older schema's command list.
        expected_old_schema_rejections = {
            ("24_drying_zones.jsonl", 4), ("24_drying_zones.jsonl", 5),
            ("24_drying_zones.jsonl", 7), ("24_drying_zones.jsonl", 8),
            ("25_consistency_recovery.jsonl", 9), ("25_consistency_recovery.jsonl", 10),
            ("25_consistency_recovery.jsonl", 13), ("25_consistency_recovery.jsonl", 14),
            ("28_airflow.jsonl", 4), ("28_airflow.jsonl", 5),
            ("28_airflow.jsonl", 7), ("28_airflow.jsonl", 8),
        }
        old_schema = json.loads((fixtures / "orca_printer_comm_v1_1_0529774.schema.json").read_text(encoding="utf-8"))
        old_validator = Draft202012Validator(old_schema)
        for name in golden_names:
            path = check_messages.ROOT / "golden" / name
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("direction") == "client_internal":
                    continue
                with self.subTest(file=name, step=n):
                    errs = list(old_validator.iter_errors(rec["message"]))
                    if (name, n) in expected_old_schema_rejections:
                        self.assertTrue(errs, f"{name}:{n} should be rejected by the older schema")
                    else:
                        self.assertFalse(errs, f"0529774 {name}:{n}: {[e.message for e in errs[:2]]}")


if __name__ == "__main__":
    unittest.main()
