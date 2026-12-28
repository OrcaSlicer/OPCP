"""Field-shape and schema tests for the added status, manifest, topology and command fields.

Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'
"""

import json
import pathlib
import sys
import unittest

from jsonschema import Draft202012Validator

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import check_messages  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def status(**fields):
    return {"print": {"command": "push_status", "msg": 1, "sequence_id": "31000", **fields}}


def manifest(flags=None, **caps):
    capabilities = {"flags": flags or {}, "topology": {"tools": [{"id": "T0"}], "material_units": []}}
    capabilities.update(caps)
    return {"info": {"command": "get_capabilities", "sequence_id": "20000", "result": 0,
                     "protocol_version": "1.1.0", "schema_version": "1.1.0",
                     "capabilities": capabilities}}


def command(namespace, body):
    return {namespace: body}


class FieldShapeTests(unittest.TestCase):
    def assertValid(self, message):
        self.assertFalse(list(VALIDATOR.iter_errors(message)))

    def assertInvalid(self, message):
        self.assertTrue(list(VALIDATOR.iter_errors(message)))

    def test_stage_fields_shape(self):
        self.assertValid(status(stg_cd=0, gcode_line_number=2147483647))
        for value in (-1, 2147483648, "1", True):
            with self.subTest(value=value):
                self.assertInvalid(status(stg_cd=value))
                self.assertInvalid(status(gcode_line_number=value))

    def test_nozzle_port_and_telemetry_shapes(self):
        good = [{"id": 0, "diameter": 0.4, "type": "HS01", "material": "hardened_steel",
                 "flow_class": "standard", "p_t": 0, "c_t": 2147483647,
                 "metadata_reliable": True, "condition": "normal",
                 "thermal_state": "holding", "wear_percent": 12.5,
                 "home_position": {"rack_id": "rack-a", "position_id": 0}},
                {"id": 1, "diameter": 0.4, "type": "N/A", "material": None, "flow_class": None}]
        self.assertValid(status(device={"nozzle": {"info": good}}))
        for value in ("", 1, True, []):
            with self.subTest(value=value):
                self.assertInvalid(status(device={"nozzle": {"info": [
                    {"id": 0, "diameter": 0.4, "type": "N/A", "material": value}]}}))
        for entry in ({"id": 0, "diameter": 0.4, "type": "N/A", "p_t": -1},
                      {"id": 0, "diameter": 0.4, "type": "N/A", "c_t": 2147483648},
                      {"id": 0, "diameter": 0.4, "type": "N/A", "condition": "broken"},
                      {"id": 0, "diameter": 0.4, "type": "N/A", "thermal_state": "warm"},
                      {"id": 0, "diameter": 0.4, "type": "N/A", "wear_percent": 101},
                      {"id": 0, "diameter": 0.4, "type": "N/A", "home_position": {"rack_id": "rack-a"}}):
            with self.subTest(entry=entry):
                self.assertInvalid(status(device={"nozzle": {"info": [entry]}}))

    def test_nozzle_reader_racks_and_exchange_shapes(self):
        nozzle = {"reader_state": "refreshing", "reading_count": 4, "reading_index": 1,
                  "racks": [{"id": "rack-a", "position": "center", "state": "idle",
                             "calibrated": True,
                             "positions": [{"id": 0, "occupied": True, "nozzle_id": 0, "connected": True}]}],
                  "exchange": {"tool_id": "T0", "source_nozzle_id": 0, "target_nozzle_id": 1},
                  "info": [{"id": 0, "diameter": 0.4, "type": "HS01"}]}
        self.assertValid(status(device={"nozzle": nozzle}))
        self.assertValid(status(device={"nozzle": {**nozzle, "exchange": None}}))
        for bad in ({"reader_state": "scanning"}, {"reading_count": 16}, {"reading_index": -1},
                    {"racks": [{"id": "rack-a", "position": "center", "positions": []}]},
                    {"exchange": {"source_nozzle_id": 0}}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(device={"nozzle": {"info": [
                    {"id": 0, "diameter": 0.4, "type": "HS01"}], **bad}}))

    def test_drying_fans_zones_and_backup_groups_shapes(self):
        unit = {"id": "0", "tray": [], "dry_fan1_on": True, "dry_fan2_on": False,
                "zone_info": [{"zone_id": 0, "temp": "52.5", "humidity": "3",
                               "dry_status": 2, "dry_sub_status": 1,
                               "dry_setting": {"dry_filament": "PLA", "dry_temperature": 55,
                                               "dry_duration": 8}, "dry_sf_reason": []}]}
        self.assertValid(status(ams={"ams": [unit], "backup_groups": [
            {"tool_id": "T0", "slots": [{"ams_id": 0, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}]},
            vir_slot=[]))
        for bad in ({"dry_fan1_on": 1}, {"zone_info": [{"dry_status": 9}]}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(ams={"ams": [{"id": "0", "tray": [], **bad}]}, vir_slot=[]))
        self.assertInvalid(status(ams={"ams": [], "backup_groups": [
            {"tool_id": "T0", "slots": [{"ams_id": 255, "slot_id": 0}]}]}, vir_slot=[]))
        self.assertValid(status(ams={"ams": [], "backup_groups": [
            {"tool_id": "T0", "slots": [{"ams_id": 255, "slot_id": 0}, {"ams_id": 255, "slot_id": 0}]}]}, vir_slot=[]))

    def test_device_settings_hardware_power_and_links_shapes(self):
        device = {"settings": {"door_open_check": 2, "lamp_close_recheck": False},
                  "storage": {"print_medium": "internal", "removable_state": "ready"},
                  "upgrade_kit_installed": True,
                  "power": {"input_voltage_v": 24.0},
                  "filament_switches": [{"id": "sw0", "installed": True, "calibration": "idle",
                                         "routes": [{"port": "p0", "filament_present": True}]}],
                  "links": [{"kind": "toolhead", "id": "T0", "state": "online"}],
                  "firmware": {"build_channel": "production"},
                  "mode": "fdm",
                  "extension_modules": [{"id": "m0", "kind": "fan", "model": "Fan",
                                         "mount_state": "mounted", "calibration_state": "none"}]}
        self.assertValid(status(device=device))
        for bad in ({"settings": {"door_open_check": 3}}, {"storage": {"removable_state": "mounted"}},
                    {"power": {"input_voltage_v": 0}}, {"mode": "resin"},
                    {"extension_modules": [{"id": "m0", "kind": "blade"}]},
                    {"firmware": {"build_channel": "nightly"}}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(device={"settings": {}, "storage": {}, "links": []} | bad))

    def test_airflow_fields_shape(self):
        airflow = {"mode": "cooling", "cooling_filter_enabled": True,
                   "modes": [{"mode": "cooling", "manual_parts": ["recirc-fan", "recirc-fan"], "off_parts": []}],
                   "parts": [{"id": "recirc-fan", "kind": "fan", "function": "recirculation",
                              "tool_id": "T0", "state_percent": 50, "min_percent": 0, "max_percent": 100}]}
        self.assertValid(status(device={"airflow": airflow}))
        for bad in ({"mode": "turbo"},
                    {"parts": [{"id": "recirc-fan", "kind": "fan", "function": "filter", "state_percent": 101}]},
                    {"parts": [{"id": "recirc-fan", "kind": "fan", "function": "filter", "min_percent": -1}]},
                    {"parts": [{"id": "pump-a", "kind": "pump", "function": "recirculation"}]},
                    {"parts": [{"id": "part-fan", "kind": "fan", "function": "part_cooling"}]},
                    {"parts": [{"id": "vent-a", "kind": "fan", "function": "vent"}]}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(device={"airflow": bad}))

    def test_firmware_consistency_and_module_profiles_shape(self):
        upgrade = {"consistency_request": True,
                   "module_profiles": [{"module": "ota", "profiles": [
                       {"id": "stock", "name": "Stock", "version": "1.0.0"}],
                       "selected_id": "stock", "running_id": None, "state": "idle"}]}
        self.assertValid(status(upgrade_state=upgrade))
        for bad in ({"consistency_request": "yes"},
                    {"module_profiles": [{"module": "ota", "profiles": [], "selected_id": "stock",
                                          "running_id": "stock", "state": "flashing"}]},
                    {"module_profiles": [{"module": "ota", "profiles": [{"name": "Stock", "version": "1"}],
                                          "selected_id": "stock", "running_id": "stock", "state": "idle"}]}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(upgrade_state=bad))

    def test_camera_fields_and_xcam_detector_shapes(self):
        self.assertValid(status(ipcam={"recording": True, "virtual_camera": "enabled"},
                                device={"cam": {"has_timelapse_kit": True}},
                                xcam={"pileup_detector": True, "pileup_detector_sensitivity": "low",
                                      "clump_detector": False, "clump_detector_sensitivity": None,
                                      "airprint_detector": True, "airprint_detector_sensitivity": "high",
                                      "plate_offset_switch": True, "fod_check": False,
                                      "model_movement_check": True}))
        for bad in ({"ipcam": {"recording": "true"}}, {"device": {"cam": {"has_timelapse_kit": 1}}},
                    {"xcam": {"pileup_detector_sensitivity": "extreme"}},
                    {"xcam": {"clump_detector_sensitivity": 2}},
                    {"xcam": {"fod_check": 0}}):
            with self.subTest(bad=bad):
                self.assertInvalid(status(**bad) if "device" in bad else status(**bad))

    def test_topology_fields_shape(self):
        topology = {"tools": [{"id": "T0", "material_support": {"PLA": True, "PETG": False}}],
                    "nozzle_racks": [{"id": "rack-a", "kind": "shared",
                                      "positions": [{"id": 0, "tools": ["T0"]}]}],
                    "material_units": [{"ams_id": 0, "model": "Box 4", "lane_count": 4,
                                        "feeds": ["T0"], "dryer": True, "dry_temp_min": 45,
                                        "dry_temp_max": 65, "rfid": False,
                                        "zones": [{"zone_id": 0, "zone_slots": [0, 1],
                                                   "dryer": True, "humidity_sensor": True}]}]}
        topo_validator = Draft202012Validator(
            {"$schema": SCHEMA["$schema"], "$defs": SCHEMA["$defs"], "$ref": "#/$defs/Topology"})
        self.assertFalse(list(topo_validator.iter_errors(topology)))
        for bad in ({"tools": [{"id": "T0", "material_support": {"PLA": "yes"}}]},
                    {"tools": [], "nozzle_racks": [{"id": "", "kind": "shared", "positions": []}]},
                    {"tools": [], "nozzle_racks": [{"id": "rack-a", "kind": "dual", "positions": []}]},
                    {"tools": [{"id": "T0"}], "material_units": [{"ams_id": 0, "model": "Box 4", "lane_count": 4,
                                                      "feeds": ["T0"], "dryer": True, "dry_temp_min": 45,
                                                      "dry_temp_max": 65, "rfid": False,
                                                      "zones": [{"zone_id": -1, "zone_slots": [0], "dryer": False}]}]}):
            with self.subTest(bad=bad):
                self.assertTrue(list(topo_validator.iter_errors(bad)))
        self.assertFalse(list(topo_validator.iter_errors({"tools": [{"id": "T0"}],
            "material_units": [{"ams_id": 0, "model": "Box 4", "lane_count": 4, "feeds": ["T0"],
                                "dryer": True, "dry_temp_min": 45, "dry_temp_max": 65, "rfid": False,
                                "zones": [{"zone_id": 0, "zone_slots": [0, 0], "dryer": False}]}]})))
        self.assertFalse(list(topo_validator.iter_errors({"tools": [{"id": "T0"}],
            "nozzle_racks": [{"id": "rack-a", "kind": "shared",
                              "positions": [{"id": 0, "tools": ["T0", "T0"]}]}]})))

    def test_manifest_field_capabilities_shape(self):
        flags = {"support_manual_multicolor": True, "support_pa_profile_mode": False,
                 "support_external_change_assist": None, "support_idle_heating_protection": True,
                 "support_filament_setting_while_printing": True,
                 "support_filament_change_abort": False,
                 "support_filament_32_colors": None,
                 "support_airflow_control": True, "support_cooling_filter": False,
                 "support_zone_drying": True, "support_consistency_recovery": None,
                 "support_internal_timelapse": True, "support_remote_liveview": False,
                 "support_remote_file_transfer": None, "support_model_download": True,
                 "support_internal_storage_print": True, "support_upgrade_kit": True,
                 "support_xcam_pileup_detector": True, "support_xcam_clump_detector": False,
                 "support_xcam_airprint_detector": None, "support_xcam_plate_offset_switch": True,
                 "support_xcam_fod_check": False, "support_xcam_model_movement_check": None}
        self.assertValid(manifest(flags=flags,
                                  calibration={"pa_auto_method": "slot_aware"},
                                  device_modes=["fdm", "laser", "cutting"],
                                  extension_types=["cutter", "laser", "fan", "other"]))
        self.assertValid(manifest(device_modes=["fdm", "fdm"], extension_types=["fan", "fan"]))
        for bad in (manifest(flags={"support_manual_multicolor": "yes"}),
                    manifest(flags={"support_filament_setting_while_printing": "yes"}),
                    manifest(flags={"support_filament_change_abort": 1}),
                    manifest(flags={"support_filament_32_colors": "no"}),
                    manifest(calibration={"pa_auto_method": 5}),
                    manifest(device_modes=["fdm", "resin"]),
                    manifest(extension_types=["fan", "blade"])):
            with self.subTest(bad=bad):
                self.assertInvalid(bad)

    def test_existing_command_field_additions_shape(self):
        self.assertValid(command("print", {"command": "print_option", "sequence_id": "1",
                                           "idle_heating_protection": 1}))
        self.assertInvalid(command("print", {"command": "print_option", "sequence_id": "1",
                                             "idle_heating_protection": 2}))
        for argv in ({"command": "project_file", "sequence_id": "1", "param": "Metadata/plate_1.gcode",
                      "file": "Cube.gcode.3mf"},
                     {"command": "gcode_file", "sequence_id": "1", "param": "Cube.gcode"}):
            base = dict(argv, pa_profile_mode="shared", external_change_assist=True)
            self.assertValid(command("print", base))
            for bad_field in ({"pa_profile_mode": "global"}, {"external_change_assist": "yes"}):
                with self.subTest(command=argv["command"], bad=bad_field):
                    self.assertInvalid(command("print", {**argv, **bad_field}))
        good = {"command": "ams_filament_setting", "sequence_id": "1", "ams_id": 0, "slot_id": 0,
                "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8", "tray_color": "FF0000FF",
                "cols": ["FF0000FF", "0000FFFF"], "ctype": 0,
                "nozzle_temp_min": 190, "nozzle_temp_max": 230}
        self.assertValid(command("print", good))
        self.assertValid(command("print", {"command": "ams_filament_setting", "sequence_id": "1",
                                           "ams_id": 0, "slot_id": 0, "cols": ["FF0000FF"]}))
        self.assertValid(command("print", {"command": "ams_filament_setting", "sequence_id": "1",
                                           "ams_id": 0, "slot_id": 0, "ctype": 2}))
        self.assertValid(command("print", {"command": "ams_filament_setting", "sequence_id": "1",
                                           "result": 0, "ams_id": 0, "slot_id": 0,
                                           "tray_type": "PLA", "tray_info_idx": "OFDSrzZ8",
                                           "tray_color": "FFFFFF00", "ctype": 3,
                                           "nozzle_temp_min": 0, "nozzle_temp_max": 0}))
        for bad in ({"cols": ["FF0000FF", "GGGGGGGG"]}, {"ctype": 3}, {"cols": "FF0000FF"}):
            with self.subTest(bad=bad):
                self.assertInvalid(command("print", {**good, **bad}))


class BaselineFieldRegressionTests(unittest.TestCase):
    def test_existing_upgrade_state_children_and_open_objects_stay_permissive(self):
        validator = VALIDATOR
        for progress in (10, "10"):
            message = status(upgrade_state={"progress": progress})
            self.assertFalse(list(validator.iter_errors(message)), progress)
        message = status(ams={"ams": [{"id": "0", "tray": [],
                                      "zone_info": [{"zone_id": 0, "info": "0100"}]}],
                              "backup_groups": [{"tool_id": "T0", "slots": [
                                  {"ams_id": 255, "slot_id": 1},
                                  {"ams_id": 0, "slot_id": 0}]}]}, vir_slot=[])
        self.assertFalse(list(validator.iter_errors(message)))


class RestoredShapeTests(unittest.TestCase):
    def assertValid(self, message):
        self.assertFalse(list(VALIDATOR.iter_errors(message)))

    def assertInvalid(self, message):
        self.assertTrue(list(VALIDATOR.iter_errors(message)))

    def test_set_airflow_shape(self):
        self.assertValid(command("print", {"command": "set_airflow", "sequence_id": "1",
                                           "mode": "cooling", "cooling_filter_enabled": True}))
        self.assertValid(command("print", {"command": "set_airflow", "sequence_id": "1",
                                           "result": 0}))
        for bad in ({"command": "set_airflow", "sequence_id": "1"},
                    {"command": "set_airflow", "sequence_id": "1", "mode": "turbo"},
                    {"command": "set_airflow", "sequence_id": "1", "mode": "cooling",
                     "cooling_filter_enabled": "yes"}):
            with self.subTest(bad=bad):
                self.assertInvalid(command("print", bad))

    def test_ams_zone_drying_shape(self):
        self.assertValid(command("print", {"command": "ams_zone_drying", "sequence_id": "1",
                                           "ams_id": 0, "zone_id": 1, "mode": 1,
                                           "filament": "PLA", "temp": 55, "duration": 8}))
        self.assertValid(command("print", {"command": "ams_zone_drying", "sequence_id": "1",
                                           "ams_id": 0, "zone_id": 1, "mode": 0}))
        self.assertValid(command("print", {"command": "ams_zone_drying", "sequence_id": "1",
                                           "result": 0}))
        for bad in ({"command": "ams_zone_drying", "sequence_id": "1", "zone_id": 1, "mode": 0},
                    {"command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0,
                     "zone_id": 1, "mode": 1},
                    {"command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0,
                     "zone_id": 1, "mode": 1, "filament": "PLA", "temp": 55, "duration": 25},
                    {"command": "ams_zone_drying", "sequence_id": "1", "ams_id": 0,
                     "zone_id": 1, "mode": 2}):
            with self.subTest(bad=bad):
                self.assertInvalid(command("print", bad))

    def test_consistency_confirm_shape(self):
        self.assertValid(command("upgrade", {"command": "consistency_confirm",
                                             "sequence_id": "1", "src_id": 1}))
        self.assertValid(command("upgrade", {"command": "consistency_confirm",
                                             "sequence_id": "1", "result": 0}))
        for bad in ({"command": "consistency_confirm", "sequence_id": "1"},
                    {"command": "consistency_confirm", "sequence_id": "1", "src_id": 0}):
            with self.subTest(bad=bad):
                self.assertInvalid(command("upgrade", bad))

    def test_saved_remote_setting_and_xcam_sensitivity_shapes(self):
        self.assertValid(status(device={"settings": {"save_remote_print_file_to_storage": True}}))
        self.assertInvalid(status(device={"settings": {"save_remote_print_file_to_storage": "yes"}}))
        self.assertValid(status(xcam={"halt_print_sensitivity": "medium"}))
        self.assertInvalid(status(xcam={"halt_print_sensitivity": "never_halt"}))


class FixtureRegistrationTests(unittest.TestCase):
    def test_golden_messages_validate_and_negative_schema_rejects_are_registered(self):
        negative = []
        for path in sorted((ROOT / "golden").glob("*.jsonl")) + sorted((ROOT / "negative").glob("*.jsonl")):
            rel = path.relative_to(ROOT).as_posix()
            for line in path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("direction") == "client_internal":
                    continue
                errors = list(VALIDATOR.iter_errors(rec["message"]))
                if rel.startswith("golden/"):
                    self.assertFalse(errors, (rel, rec.get("step"), errors[:1]))
                elif rec.get("expected_result") == "reject_schema":
                    self.assertTrue(errors, (rel, rec.get("step")))
                    negative.append((rel, rec["step"]))
        registered = check_messages.TRACE_STEPS_MEANT_TO_FAIL
        stale = [(rel, step) for rel, step in registered if not (ROOT / rel).exists()]
        self.assertEqual([], stale)
        for item in negative:
            self.assertIn(item, registered)


if __name__ == "__main__":
    unittest.main()
