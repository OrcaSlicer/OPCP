"""Check every message the specification shows against the message schema, and against the rules the schema
cannot express.

Schema: each trace message a Printer or client sends, each JSON example in opcp/*.md, and each message in the
Protocol Explorer's flows, printer lab, command reference and manifest page. A case that is invalid on purpose is
listed below and must fail; an example that is not a message is listed below and skipped.

Agreement and cross-field checks: in each status report, the tool count in device.extruder.state matches its info
entries; tool ids run 0 to n - 1; snow, star and spre name a box slot, a reported tool's external slot with slot_id 0,
or 65535, the one value a Printer sends for none; a tool with a nozzle mounted names a device.nozzle entry; vir_slot
lists each reported tool's spool holder once; and a full snapshot carries both device blocks or neither. Trace files
also replay their own manifest and status state (wholesale manifest replacement, diff merge, whole-array and slot-group
replacement) so cross-frame references are checked against the reconstructed copy, and the serialized 64 KiB bound is
enforced on replies and reports.

Run from the repository root: python3 tools/spec_lint/check_messages.py. Needs jsonschema 4.0 or later.
"""

import copy
import hashlib
import json
import pathlib
import re
import subprocess
import sys
from urllib.parse import parse_qsl, urlsplit

from jsonschema import Draft202012Validator

from lint_spec import blocks

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8"))
NONE = 0xFFFF

# Known non-canonical packed or vendor-private status representations that are not OPCP and
# must not be sent as status, even though open-object schemas tolerate unknown keys. Job mapping is
# also forbidden inside vendor extension objects.
FORBIDDEN_STATUS_TOP = ("mapping", "filament_mapping", "ams_mapping", "job", "job_state",
                        "home_flag", "cfg", "fun", "fun2", "aux", "stat", "bambu_additive")
FORBIDDEN_STATUS_DEVICE = ("bed_temp", "ctc", "holder", "airduct", "type", "ext_tool", "fila_switch")
FORBIDDEN_STATUS_NOZZLE = ("state", "src_id", "tar_id", "exist", "hc", "snow", "bind_ams", "pos", "stat", "entries")
FORBIDDEN_STATUS_NOZZLE_ENTRY = ("stat", "wear", "addr_id", "snow", "bind_ams", "exist", "hc")
FORBIDDEN_EXT_MAPPING = ("mapping", "filament_mapping", "ams_mapping")
FORBIDDEN_EXT_AMS_MASKS = ("ams_exist_bits", "tray_exist_bits", "tray_read_done_bits",
                              "tray_reading_bits", "tray_is_bbl_bits", "tray_now", "tray_tar")
FORBIDDEN_IPCAM_FIELDS = frozenset({"liveview", "file", "tutk_server", "stream_url",
                                    "agora", "brtc", "relay", "auth", "session"})
CAMERA_TRANSPORT_WORDS = frozenset({"tutk", "agora", "brtc", "relay", "session", "auth",
                                    "credential", "credentials", "password", "liveview"})
CAMERA_TRANSPORT_EXACT = frozenset(FORBIDDEN_IPCAM_FIELDS | {"streamurl", "credentials", "password"})
# Outside a camera context in print.ext.<vendor>, generic names such as file, relay, session, auth or
# password are allowed; only names that unambiguously identify vendor camera transport are rejected.
CAMERA_UNAMBIGUOUS_WORDS = frozenset({"tutk", "agora", "brtc", "liveview"})
CAMERA_UNAMBIGUOUS_EXACT = frozenset({"tutk_server", "stream_url", "streamurl", "agora", "brtc", "liveview"})
CAMERA_CONTEXT_WORDS = frozenset({"camera", "cam", "ipcam", "liveview", "stream", "streams", "video"})
CREDENTIAL_QUERY_KEYS = frozenset({
    "token", "apitoken", "accesstoken", "authtoken", "key", "apikey", "authkey",
    "accesskey", "pass", "pwd", "password", "passwd", "secret", "auth", "code",
    "accesscode", "sid", "sig", "signature", "session", "sessionid", "bearer",
    "credential", "credentials",
})
# Flags the Capability flags table marks manifest-only; they are not valid status fields.
MANIFEST_ONLY_FLAGS = frozenset({
    "support_filament_slots", "support_fms", "support_filament_mapping", "support_remote_dry",
    "support_zone_drying", "support_consistency_recovery", "support_manual_multicolor",
    "support_pa_profile_mode", "support_external_change_assist",
    "support_airflow_control", "support_cooling_filter",
    "support_remote_liveview", "support_remote_file_transfer", "support_model_download",
    "support_internal_storage_print", "support_upgrade_kit",
    "support_air_purification", "support_files_batch", "support_print_history_delete",
    "support_aux_fan", "support_chamber_fan", "support_internal_timelapse",
    "support_xcam_pileup_detector", "support_xcam_clump_detector",
    "support_xcam_airprint_detector", "support_xcam_plate_offset_switch", "support_xcam_fod_check",
    "support_xcam_model_movement_check", "support_nozzle_blob_detect", "support_air_print_detect",
    "support_idle_heating_protection",
    "support_skip_objects", "support_pa_calibration", "support_flow_ratio_calibration",
    "support_door_check", "support_tool_select",
})

# Trace steps that a receiver must reject: the negative traces' malformed and unsupported messages.
TRACE_STEPS_MEANT_TO_FAIL = {
    ("negative/01_malformed_sequence_id.jsonl", 1),
    ("negative/02_unsupported_command.jsonl", 1),
    ("negative/02_unsupported_command.jsonl", 2),
    ("negative/06_filament_mapping_errors.jsonl", 5),
    ("negative/08_slot_tool_reach.jsonl", 9),
    ("negative/11_batch_requests.jsonl", 2),
    ("negative/11_batch_requests.jsonl", 4),
    ("negative/11_batch_requests.jsonl", 6),
    ("negative/11_batch_requests.jsonl", 12),
    ("negative/11_batch_requests.jsonl", 14),
    ("negative/11_batch_requests.jsonl", 18),
    ("negative/11_batch_requests.jsonl", 20),
    ("negative/11_batch_requests.jsonl", 22),
    ("negative/11_batch_requests.jsonl", 24),
    ("negative/11_batch_requests.jsonl", 28),
    ("negative/11_batch_requests.jsonl", 30),
    ("negative/11_batch_requests.jsonl", 32),
    ("negative/11_batch_requests.jsonl", 34),
    ("negative/12_status_settings_and_camera.jsonl", 1),
    ("negative/12_status_settings_and_camera.jsonl", 2),
    ("negative/12_status_settings_and_camera.jsonl", 3),
    ("negative/12_status_settings_and_camera.jsonl", 4),
    ("negative/12_status_settings_and_camera.jsonl", 5),
    ("negative/12_status_settings_and_camera.jsonl", 6),
    ("negative/12_status_settings_and_camera.jsonl", 7),
    ("negative/12_status_settings_and_camera.jsonl", 8),
    ("negative/12_status_settings_and_camera.jsonl", 9),
    ("negative/12_status_settings_and_camera.jsonl", 10),
    ("negative/12_status_settings_and_camera.jsonl", 11),
    ("negative/13_xcam_capabilities.jsonl", 1),
    ("negative/13_xcam_capabilities.jsonl", 2),
    ("negative/13_xcam_capabilities.jsonl", 3),
    ("negative/13_xcam_capabilities.jsonl", 4),
    ("negative/13_xcam_capabilities.jsonl", 5),
    ("negative/13_xcam_capabilities.jsonl", 6),
    ("negative/13_xcam_capabilities.jsonl", 7),
    ("negative/13_xcam_capabilities.jsonl", 8),
    ("negative/13_xcam_capabilities.jsonl", 9),
    ("negative/14_nozzle_and_drying_fans.jsonl", 1),
    ("negative/14_nozzle_and_drying_fans.jsonl", 2),
    ("negative/14_nozzle_and_drying_fans.jsonl", 3),
    ("negative/14_nozzle_and_drying_fans.jsonl", 4),
    ("negative/14_nozzle_and_drying_fans.jsonl", 5),
    ("negative/14_nozzle_and_drying_fans.jsonl", 6),
    ("negative/14_nozzle_and_drying_fans.jsonl", 7),
    ("negative/14_nozzle_and_drying_fans.jsonl", 8),
    ("negative/14_nozzle_and_drying_fans.jsonl", 9),
    ("negative/14_nozzle_and_drying_fans.jsonl", 10),
    ("negative/15_extension_boundaries.jsonl", 1),
    ("negative/15_extension_boundaries.jsonl", 2),
    ("negative/15_extension_boundaries.jsonl", 3),
    ("negative/15_extension_boundaries.jsonl", 4),
    ("negative/15_extension_boundaries.jsonl", 5),
    ("negative/15_extension_boundaries.jsonl", 6),
    ("negative/15_extension_boundaries.jsonl", 7),
    ("negative/15_extension_boundaries.jsonl", 8),
    ("negative/15_extension_boundaries.jsonl", 9),
    ("negative/16_safety_controls.jsonl", 1),
    ("negative/16_safety_controls.jsonl", 2),
    ("negative/16_safety_controls.jsonl", 3),
    ("negative/17_drying_zones.jsonl", 1),
    ("negative/17_drying_zones.jsonl", 2),
    ("negative/17_drying_zones.jsonl", 3),
    ("negative/17_drying_zones.jsonl", 4),
    ("negative/17_drying_zones.jsonl", 5),
    ("negative/17_drying_zones.jsonl", 6),
    ("negative/17_drying_zones.jsonl", 7),
    ("negative/17_drying_zones.jsonl", 8),
    ("negative/17_drying_zones.jsonl", 9),
    ("negative/18_consistency_recovery.jsonl", 1),
    ("negative/18_consistency_recovery.jsonl", 2),
    ("negative/18_consistency_recovery.jsonl", 3),
    ("negative/18_consistency_recovery.jsonl", 4),
    ("negative/18_consistency_recovery.jsonl", 5),
    ("negative/18_consistency_recovery.jsonl", 6),
    ("negative/18_consistency_recovery.jsonl", 7),
    ("negative/18_consistency_recovery.jsonl", 8),
    ("negative/18_consistency_recovery.jsonl", 9),
    ("negative/18_consistency_recovery.jsonl", 10),
    ("negative/18_consistency_recovery.jsonl", 11),
    ("negative/19_multicolor_material_capacity.jsonl", 1),
    ("negative/19_multicolor_material_capacity.jsonl", 2),
    ("negative/19_multicolor_material_capacity.jsonl", 3),
    ("negative/19_multicolor_material_capacity.jsonl", 4),
    ("negative/19_multicolor_material_capacity.jsonl", 5),
    ("negative/19_multicolor_material_capacity.jsonl", 6),
    ("negative/19_multicolor_material_capacity.jsonl", 7),
    ("negative/19_multicolor_material_capacity.jsonl", 8),
    ("negative/19_multicolor_material_capacity.jsonl", 9),
    ("negative/19_multicolor_material_capacity.jsonl", 10),
    ("negative/19_multicolor_material_capacity.jsonl", 11),
    ("negative/19_multicolor_material_capacity.jsonl", 12),
    ("negative/19_multicolor_material_capacity.jsonl", 13),
    ("negative/19_multicolor_material_capacity.jsonl", 14),
    ("negative/19_multicolor_material_capacity.jsonl", 15),
    ("negative/20_nozzle_racks.jsonl", 1),
    ("negative/20_nozzle_racks.jsonl", 2),
    ("negative/20_nozzle_racks.jsonl", 3),
    ("negative/20_nozzle_racks.jsonl", 4),
    ("negative/20_nozzle_racks.jsonl", 5),
    ("negative/20_nozzle_racks.jsonl", 6),
    ("negative/20_nozzle_racks.jsonl", 7),
    ("negative/20_nozzle_racks.jsonl", 8),
    ("negative/20_nozzle_racks.jsonl", 9),
    ("negative/20_nozzle_racks.jsonl", 10),
    ("negative/20_nozzle_racks.jsonl", 11),
    ("negative/20_nozzle_racks.jsonl", 12),
    ("negative/20_nozzle_racks.jsonl", 13),
    ("negative/20_nozzle_racks.jsonl", 14),
    ("negative/21_airflow.jsonl", 1),
    ("negative/21_airflow.jsonl", 2),
    ("negative/21_airflow.jsonl", 3),
    ("negative/21_airflow.jsonl", 4),
    ("negative/21_airflow.jsonl", 5),
    ("negative/21_airflow.jsonl", 6),
    ("negative/21_airflow.jsonl", 7),
    ("negative/21_airflow.jsonl", 8),
    ("negative/21_airflow.jsonl", 9),
    ("negative/21_airflow.jsonl", 10),
    ("negative/22_extension_modules.jsonl", 1),
    ("negative/22_extension_modules.jsonl", 2),
    ("negative/22_extension_modules.jsonl", 3),
    ("negative/22_extension_modules.jsonl", 4),
    ("negative/22_extension_modules.jsonl", 5),
    ("negative/22_extension_modules.jsonl", 6),
    ("negative/22_extension_modules.jsonl", 7),
    ("negative/22_extension_modules.jsonl", 8),
    ("negative/22_extension_modules.jsonl", 9),
    ("negative/22_extension_modules.jsonl", 10),
    ("negative/23_camera_transport.jsonl", 1),
    ("negative/23_camera_transport.jsonl", 2),
    ("negative/23_camera_transport.jsonl", 3),
    ("negative/23_camera_transport.jsonl", 4),
    ("negative/24_telemetry_routing_power_links.jsonl", 1),
    ("negative/24_telemetry_routing_power_links.jsonl", 2),
    ("negative/24_telemetry_routing_power_links.jsonl", 3),
    ("negative/24_telemetry_routing_power_links.jsonl", 4),
    ("negative/24_telemetry_routing_power_links.jsonl", 5),
    ("negative/24_telemetry_routing_power_links.jsonl", 6),
    ("negative/24_telemetry_routing_power_links.jsonl", 7),
    ("negative/24_telemetry_routing_power_links.jsonl", 8),
    ("negative/24_telemetry_routing_power_links.jsonl", 9),
    ("negative/24_telemetry_routing_power_links.jsonl", 10),
    ("negative/24_telemetry_routing_power_links.jsonl", 11),
    ("negative/24_telemetry_routing_power_links.jsonl", 12),
    ("negative/24_telemetry_routing_power_links.jsonl", 17),
    ("negative/24_telemetry_routing_power_links.jsonl", 18),
}
# Negative trace steps whose message is schema-valid but violates a semantic rule the Printer must refuse.
TRACE_RULES_MEANT_TO_FAIL = {
    ("negative/03_stale_diff_recovery.jsonl", 1),
    ("negative/06_filament_mapping_errors.jsonl", 3),
    ("negative/06_filament_mapping_errors.jsonl", 8),
    ("negative/06_filament_mapping_errors.jsonl", 14),
    ("negative/06_filament_mapping_errors.jsonl", 31),
    ("negative/08_slot_tool_reach.jsonl", 3),
    ("negative/08_slot_tool_reach.jsonl", 5),
    ("negative/08_slot_tool_reach.jsonl", 7),
    ("negative/09_more_than_15_tools.jsonl", 3),
    ("negative/09_more_than_15_tools.jsonl", 5),
    ("negative/09_more_than_15_tools.jsonl", 7),
    ("negative/09_more_than_15_tools.jsonl", 9),
    ("negative/09_more_than_15_tools.jsonl", 13),
    ("negative/10_print_start.jsonl", 4),
    ("negative/10_print_start.jsonl", 6),
    ("negative/10_print_start.jsonl", 8),
    ("negative/11_batch_requests.jsonl", 9),
    ("negative/11_batch_requests.jsonl", 16),
    ("negative/11_batch_requests.jsonl", 26),
    ("negative/15_extension_boundaries.jsonl", 10),
    ("negative/15_extension_boundaries.jsonl", 11),
    ("negative/16_safety_controls.jsonl", 5),
    ("negative/17_drying_zones.jsonl", 12),
    ("negative/17_drying_zones.jsonl", 14),
    ("negative/17_drying_zones.jsonl", 16),
    ("negative/18_consistency_recovery.jsonl", 14),
    ("negative/18_consistency_recovery.jsonl", 16),
    ("negative/18_consistency_recovery.jsonl", 19),
    ("negative/18_consistency_recovery.jsonl", 23),
    ("negative/19_multicolor_material_capacity.jsonl", 17),
    ("negative/19_multicolor_material_capacity.jsonl", 19),
    ("negative/19_multicolor_material_capacity.jsonl", 21),
    ("negative/19_multicolor_material_capacity.jsonl", 23),
    ("negative/20_nozzle_racks.jsonl", 15),
    ("negative/21_airflow.jsonl", 12),
    ("negative/21_airflow.jsonl", 14),
    ("negative/21_airflow.jsonl", 17),
    ("negative/21_airflow.jsonl", 20),
    ("negative/22_extension_modules.jsonl", 11),
    ("negative/23_camera_transport.jsonl", 5),
    ("negative/23_camera_transport.jsonl", 6),
    ("negative/23_camera_transport.jsonl", 7),
    ("negative/23_camera_transport.jsonl", 8),
    ("negative/23_camera_transport.jsonl", 9),
    ("negative/23_camera_transport.jsonl", 10),
    ("negative/23_camera_transport.jsonl", 11),
    ("negative/23_camera_transport.jsonl", 12),
    ("negative/24_telemetry_routing_power_links.jsonl", 13),
    ("negative/24_telemetry_routing_power_links.jsonl", 14),
    ("negative/24_telemetry_routing_power_links.jsonl", 15),
}
# Semantic refusal steps whose expected diagnostic is asserted by trace lint; a replacing valid URL or
# other schema-valid but semantically acceptable message therefore fails the check.
TRACE_SEMANTIC_EXPECTATIONS = {
    ("negative/03_stale_diff_recovery.jsonl", 1): "push_status diff has no full snapshot base",
    ("negative/06_filament_mapping_errors.jsonl", 3): "topology.material_units does not list",
    ("negative/06_filament_mapping_errors.jsonl", 8): "requires support_filament_mapping true",
    ("negative/06_filament_mapping_errors.jsonl", 14): "cannot start a print while the printer is printing",
    ("negative/06_filament_mapping_errors.jsonl", 31): "previous print start outcome is unresolved",
    ("negative/08_slot_tool_reach.jsonl", 3): "cannot reach T2",
    ("negative/08_slot_tool_reach.jsonl", 5): "reaches several tools",
    ("negative/08_slot_tool_reach.jsonl", 7): "cannot reach T0",
    ("negative/09_more_than_15_tools.jsonl", 3): "filament_mapping[0] names tool 5",
    ("negative/09_more_than_15_tools.jsonl", 5): "ams_change_filament names tool 5",
    ("negative/09_more_than_15_tools.jsonl", 7): "set_nozzle_temp names tool 2",
    ("negative/09_more_than_15_tools.jsonl", 9): "refuses select_extruder",
    ("negative/09_more_than_15_tools.jsonl", 13): "cannot reach tool 0 on a Printer reporting tool 0 alone",
    ("negative/10_print_start.jsonl", 4): "is not in Cube.gcode.3mf's plates [1]",
    ("negative/10_print_start.jsonl", 6): "gcode_file cannot start a .gcode.3mf",
    ("negative/10_print_start.jsonl", 8): "auto_bed_leveling 2 is not offered by support_bed_leveling 1",
    ("negative/11_batch_requests.jsonl", 9): "delete_print_history requires support_print_history_delete true",
    ("negative/11_batch_requests.jsonl", 16): "paths too long",
    ("negative/11_batch_requests.jsonl", 26): "invalid filter",
    ("negative/15_extension_boundaries.jsonl", 10): "job mapping is forbidden in status, including print.ext.acme.mapping",
    ("negative/15_extension_boundaries.jsonl", 11): "forbidden AMS mask or slot index in status, including print.ext.acme.ams_exist_bits",
    ("negative/16_safety_controls.jsonl", 5): "requires support_idle_heating_protection true",
    ("negative/17_drying_zones.jsonl", 12): "is not dryable",
    ("negative/17_drying_zones.jsonl", 14): "outside zone range",
    ("negative/17_drying_zones.jsonl", 16): "reports unit-level dry_fan1_on; drying fans belong at unit scope",
    ("negative/18_consistency_recovery.jsonl", 14): "consistency_request is true",
    ("negative/18_consistency_recovery.jsonl", 16): "mandatory update takes precedence",
    ("negative/18_consistency_recovery.jsonl", 19): "update is in progress",
    ("negative/18_consistency_recovery.jsonl", 23): "no outstanding consistency recovery request",
    ("negative/19_multicolor_material_capacity.jsonl", 17): "above max_slot_colors",
    ("negative/19_multicolor_material_capacity.jsonl", 19): "does not match the first cols colour",
    ("negative/19_multicolor_material_capacity.jsonl", 21): "requires support_pa_profile_mode true",
    ("negative/19_multicolor_material_capacity.jsonl", 23): "requires support_external_change_assist true",
    ("negative/20_nozzle_racks.jsonl", 15): "mounted on a tool and also occupies",
    ("negative/21_airflow.jsonl", 12): "is not advertised",
    ("negative/21_airflow.jsonl", 14): "only accepted with mode cooling",
    ("negative/21_airflow.jsonl", 17): "requires support_cooling_filter true",
    ("negative/21_airflow.jsonl", 20): "requires support_airflow_control true",
    ("negative/22_extension_modules.jsonl", 11): "extension_modules repeats id",
    ("negative/23_camera_transport.jsonl", 5): "URL carries credentials",
    ("negative/23_camera_transport.jsonl", 6): "loopback or unspecified host",
    ("negative/23_camera_transport.jsonl", 7): "credential-shaped query parameter",
    ("negative/23_camera_transport.jsonl", 8): "forbidden vendor camera transport field ipcam.stream_url",
    ("negative/23_camera_transport.jsonl", 9): "print.ext.acme.tutk_server",
    ("negative/23_camera_transport.jsonl", 10): "print.ext.acme.agora_channel",
    ("negative/23_camera_transport.jsonl", 11): "rtsp_url URL carries credentials",
    ("negative/23_camera_transport.jsonl", 12): "not ordered best first",
    ("negative/24_telemetry_routing_power_links.jsonl", 13): "filament_switches repeats id",
    ("negative/24_telemetry_routing_power_links.jsonl", 14): "repeats route port",
    ("negative/24_telemetry_routing_power_links.jsonl", 15): "device.links repeats toolhead id",
}

# JSON examples in the chapters that are not messages the schema defines, found by a string the block holds.
NOT_SCHEMA_MESSAGES = [
    ("07-files-and-print-jobs.md", '"upload_id"', "an HTTP response body"),
    ("12-versioning.md", '"acme_purge_nozzle"', "a vendor command, which the schema does not define"),
]
# The explorer flow that shows malformed requests: its steps by number, and whether each must pass.
MALFORMED_FLOW = ("malformed-requests", {1: False, 2: True, 3: False, 4: False, 5: False, 6: False})

# Namespace objects in a message; semantic checks dispatch over these.
NAMESPACES = ("pushing", "info", "print", "system", "camera", "xcam", "upgrade", "files", "event")

problems = []


def validator(name=None):
    """The message schema, or one of its definitions as a schema of its own."""
    if name is None:
        return Draft202012Validator(SCHEMA)
    return Draft202012Validator({"$schema": SCHEMA["$schema"], "$defs": SCHEMA["$defs"], "$ref": f"#/$defs/{name}"})


MESSAGE, MANIFEST, TOPOLOGY = validator(), validator("CapabilityManifest"), validator("Topology")


def errors(v, value):
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message[:200]}" for e in v.iter_errors(value)]


def expect(where, errs, valid=True):
    if valid and errs:
        problems.append(f"{where}: does not match the schema: " + "; ".join(errs[:2]))
    elif not valid and not errs:
        problems.append(f"{where}: is meant to fail the schema, and passes")


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def tool_number(value):
    if isinstance(value, str) and value.startswith("T") and value[1:].isdigit():
        return int(value[1:])
    return None


def camera_key_forbidden(key, camera_context=True):
    """A vendor camera transport/credential key, matched by exact name or whole token, never substring.

    In non-camera vendor extension data only unambiguous vendor camera names are forbidden; ambiguous
    generic names such as file, relay, session, auth or password need a camera context.
    """
    if not isinstance(key, str):
        return False
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()
    segments = [seg for seg in re.split(r"[^a-z0-9]+", normalized) if seg]
    if not camera_context:
        if normalized in CAMERA_UNAMBIGUOUS_EXACT:
            return True
        return any(seg in CAMERA_UNAMBIGUOUS_WORDS for seg in segments)
    if normalized in CAMERA_TRANSPORT_EXACT:
        return True
    if any(seg in CAMERA_TRANSPORT_WORDS for seg in segments):
        return True
    return len(segments) >= 2 and "stream" in segments and "url" in segments


def camera_context_key(key):
    if not isinstance(key, str):
        return False
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()
    segments = [seg for seg in re.split(r"[^a-z0-9]+", normalized) if seg]
    return any(seg in CAMERA_CONTEXT_WORDS for seg in segments)


_RE2_BINARY = None
_RE2_CACHE = {}


def _re2_helper():
    """Build and return a small Go helper that uses the standard RE2 parser."""
    global _RE2_BINARY
    source = pathlib.Path(__file__).resolve().parent / "re2check" / "main.go"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    binary = pathlib.Path(__file__).resolve().parent / "out" / f"re2check-{digest}"
    if _RE2_BINARY is not None and _RE2_BINARY == binary and binary.exists():
        return binary
    if not binary.exists():
        binary.parent.mkdir(parents=True, exist_ok=True)
        try:
            result = subprocess.run(
                ["go", "build", "-o", str(binary), "./tools/spec_lint/re2check"],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except FileNotFoundError as exc:
            raise RuntimeError("the Go toolchain is required to validate RE2 filters") from exc
        if result.returncode != 0:
            raise RuntimeError(
                "building the RE2 helper failed: " + result.stderr.decode("utf-8", "replace").strip())
    _RE2_BINARY = binary
    return binary


def re2_filter_error(pattern):
    """Return the Go regexp (RE2) parse error for pattern, or None when it is valid."""
    if not isinstance(pattern, str):
        return None
    if pattern in _RE2_CACHE:
        return _RE2_CACHE[pattern]
    helper = _re2_helper()
    payload = json.dumps([pattern], ensure_ascii=False).encode("utf-8")
    result = subprocess.run([str(helper)], input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise RuntimeError(
            "RE2 helper failed: " + result.stderr.decode("utf-8", "replace").strip())
    errors = json.loads(result.stdout.decode("utf-8"))
    error = errors[0] if errors and isinstance(errors[0], str) else None
    _RE2_CACHE[pattern] = error
    return error

def slot_tools(topology, ams_id, slot_id):
    """Tools a SlotRef address can reach according to topology.

    Returns None when the topology is absent or insufficient to decide, and an empty set when the
    address is known to be invalid or to reach no tool: invalid externals, unknown units, out-of-lane
    slots, or a unit with no matching lane feed.
    """
    if not is_int(ams_id) or not is_int(slot_id):
        return None
    if 241 <= ams_id <= 255:
        return {f"T{255 - ams_id}"} if slot_id == 0 else set()
    if not 0 <= ams_id <= 239:
        return set()
    if not isinstance(topology, dict):
        return None
    units = topology.get("material_units")
    if not isinstance(units, list):
        return None
    unit = next((u for u in units if isinstance(u, dict) and u.get("ams_id") == ams_id), None)
    if unit is None:
        return set()
    lane_count = unit.get("lane_count")
    if is_int(lane_count) and not 0 <= slot_id < lane_count:
        return set()
    lane_feeds = unit.get("lane_feeds") if isinstance(unit.get("lane_feeds"), list) else None
    if lane_feeds is not None:
        if 0 <= slot_id < len(lane_feeds) and isinstance(lane_feeds[slot_id], str):
            return {lane_feeds[slot_id]}
        return set()
    feeds = unit.get("feeds") if isinstance(unit.get("feeds"), list) else []
    return {tool for tool in feeds if isinstance(tool, str)}


def manifest_capabilities(manifest):
    if not isinstance(manifest, dict):
        return None
    if isinstance(manifest.get("info"), dict):
        manifest = manifest["info"]
    if isinstance(manifest.get("capabilities"), dict):
        return manifest["capabilities"]
    if "flags" in manifest or "topology" in manifest or "limits" in manifest:
        return manifest
    if "protocol_version" in manifest or "schema_version" in manifest:
        return {}
    return None


def manifest_topology(manifest):
    caps = manifest_capabilities(manifest)
    if isinstance(caps, dict) and isinstance(caps.get("topology"), dict):
        return caps["topology"]
    return None


def check_size(where, message, direction):
    """Trace-local check of the 64 KiB report/reply bound (and the tighter files.list bound)."""
    if direction != "printer_to_client" or not isinstance(message, dict):
        return
    size = len(json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    if size >= 64 * 1024:
        problems.append(f"{where}: serialized message is {size} bytes, 64 KiB or more")
    body = message.get("files")
    if isinstance(body, dict) and body.get("command") == "list" and "result" in body and size > 56 * 1024:
        problems.append(f"{where}: files.list reply is {size} bytes, above 56 KiB")
    info = message.get("info")
    if isinstance(info, dict) and info.get("command") == "get_print_history" and "result" in info:
        inner = len(json.dumps(info, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        # The info object carries the namespace wrapper fields too; the bound applies to the info object.
        if inner > 48 * 1024:
            problems.append(f"{where}: info.get_print_history info object is {inner} bytes, above 48 KiB")


def deep_merge(base, diff):
    """The spec's object merge: objects key by key, scalars and arrays replaced whole."""
    if isinstance(base, dict) and isinstance(diff, dict):
        out = {k: copy.deepcopy(v) for k, v in base.items()}
        for key, value in diff.items():
            if isinstance(out.get(key), dict) and isinstance(value, dict):
                out[key] = deep_merge(out[key], value)
            else:
                out[key] = copy.deepcopy(value)
        return out
    return copy.deepcopy(diff)


def merge_status(base, diff):
    """Apply a status diff to a merged print body, replacing the slot group and device blocks whole."""
    out = copy.deepcopy(base) if isinstance(base, dict) else {}
    for key, value in diff.items():
        if key in ("command", "msg", "sequence_id"):
            continue
        if key in ("ams", "vir_slot"):
            out[key] = copy.deepcopy(value)
        elif key == "device" and isinstance(value, dict):
            device = out.get("device") if isinstance(out.get("device"), dict) else {}
            for subkey, subvalue in value.items():
                if isinstance(device.get(subkey), dict) and isinstance(subvalue, dict):
                    device[subkey] = deep_merge(device[subkey], subvalue)
                else:
                    device[subkey] = copy.deepcopy(subvalue)
            out["device"] = device
        elif isinstance(out.get(key), dict) and isinstance(value, dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    if "print_error" in diff and "message" not in diff:
        out.pop("message", None)
    return out


def full_status(p):
    return {k: copy.deepcopy(v) for k, v in p.items() if k not in ("command", "msg", "sequence_id")}


def scan_vendor_extension(where, value, path="print.ext", camera_context=False, status=True):
    """Targeted prohibition checks on vendor extension data, leaving unrelated vendor data alone.

    Status extensions enforce status-only mapping and AMS prohibitions as well as camera prohibitions.
    Manifest extensions enforce only the camera and credential prohibition; job-mapping and AMS names
    have no status-only meaning there.
    """
    if isinstance(value, dict):
        for key, child in value.items():
            here = f"{path}.{key}"
            in_camera = camera_context or camera_context_key(key)
            if status:
                if key in FORBIDDEN_EXT_MAPPING:
                    problems.append(f"{where}: job mapping is forbidden in status, including {here}")
                if key in FORBIDDEN_EXT_AMS_MASKS:
                    problems.append(f"{where}: forbidden AMS mask or slot index in status, including {here}")
            if camera_key_forbidden(key, camera_context=in_camera):
                scope = "status" if status else "manifest extensions"
                problems.append(f"{where}: vendor camera transport or credential field is forbidden in {scope}, including {here}")
            if status and key == "ams" and isinstance(child, dict) and isinstance(child.get("ams"), list):
                for i, unit in enumerate(child["ams"]):
                    if isinstance(unit, dict) and "info" in unit:
                        problems.append(f"{where}: forbidden packed unit info in status, including {here}.ams[{i}].info")
            scan_vendor_extension(where, child, here, in_camera, status=status)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            scan_vendor_extension(where, child, f"{path}[{i}]", camera_context, status=status)


def check_humidity_conversion(where, label, item):
    """humidity is a level derived from humidity_raw: 5 below 20 %, 4 below 40 %, 3 below 60 %, 2 below 80 %, else 1."""
    if not isinstance(item, dict):
        return
    raw, level = item.get("humidity_raw"), item.get("humidity")
    if not isinstance(raw, str) or not isinstance(level, str):
        return
    try:
        value = float(raw)
    except ValueError:
        return
    expected = "5" if value < 20 else "4" if value < 40 else "3" if value < 60 else "2" if value < 80 else "1"
    if level != expected:
        problems.append(f"{where}: {label} humidity {level!r} does not match humidity_raw {raw} (expected {expected!r})")


UPGRADE_IN_PROGRESS_STATUS = frozenset({
    "DOWNLOADING", "FLASHING", "UPGRADE_REQUEST", "PRE_FLASH_START", "PRE_FLASH_SUCCESS",
})
UPGRADE_FAILED_STATUS = frozenset({
    "UPGRADE_FAIL", "DOWNLOAD_FAIL", "FLASH_FAIL", "PRE_FLASH_FAIL",
})


def upgrade_in_progress(state):
    """Whether status upgrade_state reports an update in progress (dis_state 2 or an in-progress status)."""
    if not isinstance(state, dict):
        return False
    return state.get("dis_state") == 2 or state.get("status") in UPGRADE_IN_PROGRESS_STATUS


def check_upgrade_transition(where, old_status, new_status, recovery_success=False, fresh_success=None):
    """A consistency request stays true through failure or an update in progress, clearing only on successful verification.

    recovery_success is a trace-local flag retained across intervening reports after an UPGRADE_SUCCESS
    report, so a later report may verify completion and clear the request. fresh_success is whether this
    report itself freshly carried UPGRADE_SUCCESS; replay passes it explicitly so merged stale status
    cannot satisfy verification.
    """
    old_state = old_status.get("upgrade_state") if isinstance(old_status, dict) and isinstance(old_status.get("upgrade_state"), dict) else {}
    new_state = new_status.get("upgrade_state") if isinstance(new_status, dict) and isinstance(new_status.get("upgrade_state"), dict) else {}
    if old_state.get("consistency_request") is not True:
        return
    if new_state.get("consistency_request") is True:
        return
    in_progress = upgrade_in_progress(new_state)
    failed = new_state.get("status") in UPGRADE_FAILED_STATUS
    if in_progress or failed or new_state.get("force_upgrade") is True:
        problems.append(
            f"{where}: upgrade_state.consistency_request clears only after successful verification, "
            f"not during in-progress or failed update (status {new_state.get('status')!r}, "
            f"dis_state {new_state.get('dis_state')!r}, force_upgrade {new_state.get('force_upgrade')!r})")
        return
    # Clearing is allowed in the report that records successful verification (UPGRADE_SUCCESS) or
    # later, after an UPGRADE_SUCCESS report has already recorded the operation's success.
    if fresh_success is None:
        fresh_success = (old_state.get("status") == "UPGRADE_SUCCESS"
                         or new_state.get("status") == "UPGRADE_SUCCESS")
    saw_success = recovery_success or fresh_success
    if not saw_success:
        problems.append(
            f"{where}: upgrade_state.consistency_request clears only after successful verification "
            f"(no UPGRADE_SUCCESS report before or with the clearing report; old {old_state.get('status')!r}, "
            f"new {new_state.get('status')!r})")


def recovery_success_after(old_status, new_status, previously=False, initial=False, fresh_status=None):
    """Carry successful-verification evidence for one outstanding request.

    Evidence must originate from a fresh UPGRADE_SUCCESS report during the current outstanding request
    (or on the initial observation of one already successful). A newly raised request clears success
    evidence retained in merged status unless this report freshly reports UPGRADE_SUCCESS.
    """
    old_state = old_status.get("upgrade_state") if isinstance(old_status, dict) and isinstance(old_status.get("upgrade_state"), dict) else {}
    new_state = new_status.get("upgrade_state") if isinstance(new_status, dict) and isinstance(new_status.get("upgrade_state"), dict) else {}
    if new_state.get("consistency_request") is not True:
        return False
    in_progress = upgrade_in_progress(new_state)
    failed = new_state.get("status") in UPGRADE_FAILED_STATUS
    if initial:
        return not in_progress and not failed and fresh_status == "UPGRADE_SUCCESS"
    # A newly raised consistency request (false/absent -> true) starts with no prior success evidence.
    if old_state.get("consistency_request") is not True:
        return (not in_progress and not failed and fresh_status == "UPGRADE_SUCCESS")
    if in_progress or failed:
        return False
    if fresh_status == "UPGRADE_SUCCESS":
        return True
    return bool(previously)


def check_topology(where, topology):
    """Rules of the topology's tools, units, feed routing and drying zones that JSON Schema cannot express."""
    if not isinstance(topology, dict):
        return
    tools = topology.get("tools")
    tool_ids = None
    if isinstance(tools, list):
        ids = []
        for tool in tools:
            if isinstance(tool, dict) and isinstance(tool.get("id"), str):
                ids.append(tool["id"])
        tool_ids = set(ids)
        if len(ids) != len(tool_ids):
            problems.append(f"{where}: topology.tools repeats a tool id: {ids}")
        expected = [f"T{i}" for i in range(len(ids))]
        if ids != expected:
            problems.append(f"{where}: topology.tools ids {ids} do not run T0 to T{max(len(ids) - 1, 0)}")
    units = topology.get("material_units")
    if not isinstance(units, list):
        check_nozzle_rack_topology(where, topology)
        return
    seen_units = set()
    total_lanes = 0
    for unit in units:
        if not isinstance(unit, dict):
            continue
        ams_id = unit.get("ams_id")
        if is_int(ams_id):
            if ams_id in seen_units:
                problems.append(f"{where}: topology.material_units repeats ams_id {ams_id}")
            seen_units.add(ams_id)
        lane_count = unit.get("lane_count")
        if is_int(lane_count):
            total_lanes += lane_count
        feeds = unit.get("feeds") if isinstance(unit.get("feeds"), list) else []
        lane_feeds = unit.get("lane_feeds") if isinstance(unit.get("lane_feeds"), list) else None
        if tool_ids is not None:
            for tool in feeds:
                if isinstance(tool, str) and tool not in tool_ids:
                    problems.append(f"{where}: unit {ams_id} feed tool {tool!r} is not in topology.tools")
        if lane_feeds is not None:
            if is_int(lane_count) and len(lane_feeds) != lane_count:
                problems.append(f"{where}: unit {ams_id} lane_feeds has {len(lane_feeds)} entries for lane_count {lane_count}")
            if tool_ids is not None:
                for tool in lane_feeds:
                    if isinstance(tool, str) and tool not in tool_ids:
                        problems.append(f"{where}: unit {ams_id} lane_feed tool {tool!r} is not in topology.tools")
        zones = unit.get("zones")
        if not isinstance(zones, list):
            continue
        seen_ids, dryable_slots = set(), {}
        for zone in zones:
            if not isinstance(zone, dict):
                continue
            zid = zone.get("zone_id")
            if is_int(zid):
                if zid in seen_ids:
                    problems.append(f"{where}: unit {ams_id} repeats zone_id {zid}")
                seen_ids.add(zid)
            slots = zone.get("zone_slots")
            if isinstance(slots, list):
                seen_slots = set()
                for slot in slots:
                    if not is_int(slot):
                        continue
                    if slot in seen_slots:
                        problems.append(f"{where}: unit {ams_id} zone {zid} repeats slot {slot}")
                    seen_slots.add(slot)
                    if is_int(lane_count) and not 0 <= slot < lane_count:
                        problems.append(f"{where}: unit {ams_id} zone {zid} slot {slot} is outside lane_count {lane_count}")
                if zone.get("dryer") is True:
                    if unit.get("dryer") is not True:
                        problems.append(f"{where}: unit {ams_id} has dryable zone {zid} without dryer true")
                    for slot in sorted(seen_slots):
                        if slot in dryable_slots:
                            problems.append(f"{where}: unit {ams_id} dryable zones {dryable_slots[slot]} and {zid} overlap slot {slot}")
                        else:
                            dryable_slots[slot] = zid
            if zone.get("dryer") is True:
                lo = zone.get("dry_temp_min", unit.get("dry_temp_min"))
                hi = zone.get("dry_temp_max", unit.get("dry_temp_max"))
                if is_int(lo) and is_int(hi) and lo > hi:
                    problems.append(f"{where}: unit {ams_id} zone {zid} dry_temp_min {lo} exceeds dry_temp_max {hi}")
    if total_lanes > 64:
        problems.append(f"{where}: topology reports {total_lanes} box slots, more than 64")
    check_nozzle_rack_topology(where, topology)

def check_nozzle_rack_topology(where, topology):
    """Cross-reference and uniqueness rules of topology.nozzle_racks."""
    racks = topology.get("nozzle_racks")
    if not isinstance(racks, list):
        return
    tools = topology.get("tools")
    tool_ids = ({t.get("id") for t in tools if isinstance(t, dict) and isinstance(t.get("id"), str)}
                if isinstance(tools, list) else None)
    seen_racks = set()
    for rack in racks:
        if not isinstance(rack, dict):
            continue
        rid = rack.get("id")
        if isinstance(rid, str):
            if rid in seen_racks:
                problems.append(f"{where}: topology.nozzle_racks repeats id {rid!r}")
            seen_racks.add(rid)
        positions = rack.get("positions")
        if not isinstance(positions, list):
            continue
        seen_positions = set()
        for pos in positions:
            if not isinstance(pos, dict):
                continue
            pid = pos.get("id")
            if isinstance(pid, int) and not isinstance(pid, bool):
                if pid in seen_positions:
                    problems.append(f"{where}: topology nozzle rack {rid!r} repeats position id {pid}")
                seen_positions.add(pid)
            pos_tools = pos.get("tools") if isinstance(pos.get("tools"), list) else []
            if tool_ids is not None:
                for tool in pos_tools:
                    if isinstance(tool, str) and tool not in tool_ids:
                        problems.append(f"{where}: topology nozzle rack {rid!r} position {pid} names tool {tool!r}, which topology.tools does not list")


def check_upgrade_state(where, state):
    """References and uniqueness rules of upgrade_state.module_profiles that JSON Schema cannot express."""
    if not isinstance(state, dict):
        return
    entries = state.get("module_profiles")
    if not isinstance(entries, list):
        return
    seen_modules = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        module = entry.get("module")
        if isinstance(module, str):
            if module in seen_modules:
                problems.append(f"{where}: upgrade_state.module_profiles repeats module {module!r}")
            seen_modules.add(module)
        profile_ids = set()
        profiles = entry.get("profiles")
        if isinstance(profiles, list):
            for profile in profiles:
                if not isinstance(profile, dict):
                    continue
                pid = profile.get("id")
                if isinstance(pid, str):
                    if pid in profile_ids:
                        problems.append(f"{where}: upgrade_state.module_profiles module {module!r} repeats profile id {pid!r}")
                    profile_ids.add(pid)
        for key in ("selected_id", "running_id"):
            ref = entry.get(key)
            if isinstance(ref, str) and ref not in profile_ids:
                problems.append(f"{where}: upgrade_state.module_profiles module {module!r} {key} {ref!r} names no profile")


def check_slot_setting(where, body):
    """Rules of print.ams_filament_setting that JSON Schema cannot express."""
    if not isinstance(body, dict):
        return
    cols = body.get("cols")
    tray_color = body.get("tray_color")
    if isinstance(cols, list) and cols:
        if not isinstance(tray_color, str):
            problems.append(f"{where}: a write with cols requires tray_color matching the first colour")
        elif isinstance(cols[0], str) and cols[0].lower() != tray_color.lower():
            problems.append(f"{where}: tray_color {tray_color!r} does not match the first cols colour {cols[0]!r}")


def check_backup_groups(where, ams, units, holders, tool_count, topology=None):
    """Cross-reference, reachability and uniqueness rules of ams.backup_groups."""
    groups = ams.get("backup_groups")
    if not isinstance(groups, list):
        return
    unit_by_id = units if units is not None else {}
    topology_units = {}
    if isinstance(topology, dict) and isinstance(topology.get("material_units"), list):
        for unit in topology["material_units"]:
            if isinstance(unit, dict) and is_int(unit.get("ams_id")):
                topology_units[unit["ams_id"]] = unit
    holder_ids = set()
    if holders is not None:
        holder_ids = {str(x.get("id")) for x in holders if isinstance(x, dict)}
    seen_tools = set()
    for group in groups:
        if not isinstance(group, dict):
            continue
        tool = group.get("tool_id")
        if isinstance(tool, str):
            if tool in seen_tools:
                problems.append(f"{where}: ams.backup_groups repeats tool_id {tool!r}")
            seen_tools.add(tool)
            if tool.startswith("T") and tool[1:].isdigit() and tool_count is not None:
                if int(tool[1:]) >= tool_count:
                    problems.append(f"{where}: ams.backup_groups tool_id {tool!r} names a tool not reported")
        slots = group.get("slots")
        if not isinstance(slots, list):
            continue
        seen_slots = set()
        for slot in slots:
            if not isinstance(slot, dict):
                continue
            ams_id, slot_id = slot.get("ams_id"), slot.get("slot_id")
            if (not isinstance(ams_id, int) or isinstance(ams_id, bool) or
                    not isinstance(slot_id, int) or isinstance(slot_id, bool)):
                continue
            pair = (ams_id, slot_id)
            if pair in seen_slots:
                problems.append(f"{where}: ams.backup_groups group {tool!r} repeats slot ({ams_id}, {slot_id})")
            seen_slots.add(pair)
            if 241 <= ams_id <= 255:
                if slot_id != 0:
                    problems.append(f"{where}: ams.backup_groups external slot ({ams_id}, {slot_id}) must use slot_id 0")
                expected = f"T{255 - ams_id}"
                if isinstance(tool, str) and tool != expected:
                    problems.append(f"{where}: ams.backup_groups external slot ({ams_id}, 0) reaches {expected}, not {tool}")
                if holders is not None and str(ams_id) not in holder_ids:
                    problems.append(f"{where}: ams.backup_groups names external slot {ams_id}, which vir_slot does not list")
            elif 0 <= ams_id <= 239:
                unit = unit_by_id.get(ams_id)
                if units is not None and unit is None:
                    problems.append(f"{where}: ams.backup_groups names unit {ams_id}, which ams does not list")
                elif isinstance(unit, dict):
                    trays = unit.get("tray") if isinstance(unit.get("tray"), list) else []
                    tray_ids = {t.get("id") for t in trays if isinstance(t, dict)}
                    if str(slot_id) not in tray_ids:
                        problems.append(f"{where}: ams.backup_groups names slot ({ams_id}, {slot_id}), which is not present and configured")
                top_unit = topology_units.get(ams_id)
                if isinstance(top_unit, dict):
                    lane_count = top_unit.get("lane_count")
                    if is_int(lane_count) and slot_id >= lane_count:
                        problems.append(f"{where}: ams.backup_groups slot ({ams_id}, {slot_id}) is outside lane_count {lane_count}")
                if topology is not None:
                    reaches = slot_tools(topology, ams_id, slot_id)
                    if isinstance(tool, str) and isinstance(reaches, set) and tool not in reaches:
                        problems.append(f"{where}: ams.backup_groups slot ({ams_id}, {slot_id}) reaches no tool {tool!r}")
            else:
                problems.append(f"{where}: ams.backup_groups names invalid slot ({ams_id}, {slot_id})")


def check_airflow(where, airflow, tool_count):
    """Cross-reference, uniqueness and range rules of device.airflow."""
    if not isinstance(airflow, dict):
        return
    parts = airflow.get("parts")
    parts_present = isinstance(parts, list)
    parts_by_id = {}
    if parts_present:
        for part in parts:
            if not isinstance(part, dict):
                continue
            pid = part.get("id")
            if isinstance(pid, str):
                if pid in parts_by_id:
                    problems.append(f"{where}: device.airflow.parts repeats id {pid!r}")
                parts_by_id[pid] = part
            lo, hi = part.get("min_percent"), part.get("max_percent")
            if is_int(lo) and is_int(hi) and lo > hi:
                problems.append(f"{where}: device.airflow part {pid!r} min_percent {lo} exceeds max_percent {hi}")
            state, minimum = part.get("state_percent"), lo
            maximum = hi
            if is_int(state) and is_int(minimum) and state != 0 and state < minimum:
                problems.append(f"{where}: device.airflow part {pid!r} state_percent {state} is below min_percent {minimum} without being off at 0")
            if is_int(state) and is_int(maximum) and state > maximum:
                problems.append(f"{where}: device.airflow part {pid!r} state_percent {state} exceeds max_percent {maximum}")
            tool = part.get("tool_id")
            if (isinstance(tool, str) and tool.startswith("T") and tool[1:].isdigit()
                    and tool_count is not None and int(tool[1:]) >= tool_count):
                problems.append(f"{where}: device.airflow part {pid!r} names tool {tool!r}, which is not reported")
    modes = airflow.get("modes")
    advertised = set()
    if isinstance(modes, list):
        for mode in modes:
            if not isinstance(mode, dict):
                continue
            mid = mode.get("mode")
            if isinstance(mid, str):
                if mid in advertised:
                    problems.append(f"{where}: device.airflow.modes repeats mode {mid!r}")
                advertised.add(mid)
            manual = mode.get("manual_parts") if isinstance(mode.get("manual_parts"), list) else []
            off = mode.get("off_parts") if isinstance(mode.get("off_parts"), list) else []
            manual_ids = {x for x in manual if isinstance(x, str)}
            off_ids = {x for x in off if isinstance(x, str)}
            overlap = sorted(manual_ids & off_ids)
            if overlap:
                problems.append(f"{where}: device.airflow mode {mid!r} manual_parts and off_parts overlap {overlap}")
            for pid in sorted(manual_ids | off_ids):
                if parts_present and pid not in parts_by_id:
                    problems.append(f"{where}: device.airflow mode {mid!r} references unknown part {pid!r}")
    current = airflow.get("mode")
    if isinstance(current, str) and current != "unknown" and advertised and current not in advertised:
        problems.append(f"{where}: device.airflow mode {current!r} is not in advertised modes")
    if airflow.get("cooling_filter_enabled") is True and isinstance(current, str) and current not in ("cooling", "unknown"):
        problems.append(f"{where}: device.airflow.cooling_filter_enabled is true outside cooling mode")


def camera_url_parts(where, label, url, mode=None):
    """Validate one camera URL and its query; return urlsplit parts or None when unusable."""
    if not isinstance(url, str):
        return None
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        problems.append(f"{where}: {label} URL contains whitespace or a control character")
    try:
        parts = urlsplit(url)
    except ValueError:
        problems.append(f"{where}: {label} is not a valid absolute URL")
        return None
    if not parts.scheme or not parts.hostname:
        problems.append(f"{where}: {label} URL is relative or hostless")
        return None
    if mode is not None:
        expected = {"rtsp": {"rtsp", "rtsps"}, "http": {"http", "https"},
                    "http_snapshot": {"http", "https"}}.get(mode)
        if expected is not None and parts.scheme.lower() not in expected:
            problems.append(f"{where}: {label} mode {mode!r} does not match scheme {parts.scheme!r}")
    elif parts.scheme.lower() not in {"rtsp", "rtsps"}:
        problems.append(f"{where}: {label} must be an RTSP URL")
    if parts.username is not None or parts.password is not None:
        problems.append(f"{where}: {label} URL carries credentials")
    host = (parts.hostname or "").lower()
    if host in ("localhost", "::1", "0.0.0.0", "::") or host.startswith("127."):
        problems.append(f"{where}: {label} URL points at a loopback or unspecified host")
    query = parts.query
    if query:
        if re.search(r"%(?![0-9A-Fa-f]{2})", query):
            problems.append(f"{where}: {label} URL has a malformed percent escape in its query string")
        try:
            pairs = parse_qsl(query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            problems.append(f"{where}: {label} URL has a query string that cannot be parsed")
            pairs = []
        for key, _ in pairs:
            segments = [seg for seg in re.split(r"[^a-z0-9]+", key.lower()) if seg]
            if any(seg in CREDENTIAL_QUERY_KEYS for seg in segments):
                problems.append(f"{where}: {label} URL has credential-shaped query parameter {key!r}")
                break
    return parts


def check_camera_transport(where, ipcam):
    """Security and vendor-transport rules for ipcam.streams and ipcam.rtsp_url, including nested keys."""
    if not isinstance(ipcam, dict):
        return

    def scan_keys(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                here = f"{path}.{key}"
                if camera_key_forbidden(key):
                    problems.append(f"{where}: forbidden vendor camera transport field {here}")
                scan_keys(child, here)
        elif isinstance(value, list):
            for i, child in enumerate(value):
                scan_keys(child, f"{path}[{i}]")

    scan_keys(ipcam, "ipcam")
    streams = ipcam.get("streams")
    if isinstance(streams, list):
        preference = {"rtsp": 1, "http": 2, "http_snapshot": 3}
        last_rank = 0
        for i, entry in enumerate(streams):
            if not isinstance(entry, dict):
                continue
            mode, url = entry.get("mode"), entry.get("url")
            if not isinstance(url, str):
                continue
            label = f"ipcam.streams[{i}]"
            parts = camera_url_parts(where, label, url, mode)
            if parts is None:
                continue
            if isinstance(mode, str) and mode in preference:
                rank = preference[mode]
                if rank < last_rank:
                    problems.append(f"{where}: ipcam.streams is not ordered best first at entry {i} ({mode!r})")
                last_rank = max(last_rank, rank)
    rtsp = ipcam.get("rtsp_url")
    if isinstance(rtsp, str):
        camera_url_parts(where, "ipcam.rtsp_url", rtsp)

def check_filament_switches(where, switches):
    """Uniqueness rules of device.filament_switches and its route ports."""
    if not isinstance(switches, list):
        return
    seen_switches = set()
    for switch in switches:
        if not isinstance(switch, dict):
            continue
        sid = switch.get("id")
        if isinstance(sid, str):
            if sid in seen_switches:
                problems.append(f"{where}: device.filament_switches repeats id {sid!r}")
            seen_switches.add(sid)
        routes = switch.get("routes")
        if not isinstance(routes, list):
            continue
        seen_ports = set()
        for route in routes:
            if not isinstance(route, dict):
                continue
            port = route.get("port")
            if isinstance(port, str):
                if port in seen_ports:
                    problems.append(f"{where}: filament switch {sid!r} repeats route port {port!r}")
                seen_ports.add(port)


def check_links(where, links):
    """Uniqueness of device.links kind and id pairs."""
    if not isinstance(links, list):
        return
    seen = set()
    for link in links:
        if not isinstance(link, dict):
            continue
        key = (link.get("kind"), link.get("id"))
        if isinstance(key[0], str) and isinstance(key[1], str):
            if key in seen:
                problems.append(f"{where}: device.links repeats {key[0]} id {key[1]!r}")
            seen.add(key)


def check_extension_modules(where, modules):
    """Unique ids of device.extension_modules."""
    if not isinstance(modules, list):
        return
    seen = set()
    for module in modules:
        if not isinstance(module, dict):
            continue
        mid = module.get("id")
        if isinstance(mid, str):
            if mid in seen:
                problems.append(f"{where}: device.extension_modules repeats id {mid!r}")
            seen.add(mid)


def check_airflow_command(where, body):
    """Request rule of print.set_airflow that JSON Schema cannot express."""
    if not isinstance(body, dict) or "result" in body:
        return
    if "cooling_filter_enabled" in body and body.get("mode") != "cooling":
        problems.append(f"{where}: cooling_filter_enabled is only accepted with mode cooling")


def check_nozzle_racks_status(where, noz, mounted, nozzle_ids, tool_count, topology=None):
    """Cross-reference and exclusivity rules of device.nozzle racks, exchange and home positions."""
    racks = noz.get("racks")
    rack_ids = set()
    positions_by_rack = {}
    occupied_nozzle_places = {}
    topology_racks = None
    topology_rack_positions = None
    if isinstance(topology, dict) and isinstance(topology.get("nozzle_racks"), list):
        topology_rack_positions = {}
        for top_rack in topology["nozzle_racks"]:
            if not isinstance(top_rack, dict):
                continue
            trid = top_rack.get("id")
            if isinstance(trid, str):
                tr_positions = {
                    pos.get("id") for pos in top_rack.get("positions", [])
                    if isinstance(pos, dict) and is_int(pos.get("id"))
                } if isinstance(top_rack.get("positions"), list) else set()
                topology_rack_positions[trid] = tr_positions
        topology_racks = set(topology_rack_positions)
    if isinstance(racks, list) and racks and isinstance(topology, dict) and topology_racks is None:
        problems.append(f"{where}: device.nozzle.racks is reported while topology.nozzle_racks is absent")
    if isinstance(racks, list):
        for rack in racks:
            if not isinstance(rack, dict):
                continue
            rid = rack.get("id")
            if isinstance(rid, str):
                if rid in rack_ids:
                    problems.append(f"{where}: device.nozzle.racks repeats id {rid!r}")
                rack_ids.add(rid)
                if topology_racks is not None and rid not in topology_racks:
                    problems.append(f"{where}: device.nozzle rack {rid!r} names no topology nozzle_racks entry")
            positions = rack.get("positions") if isinstance(rack.get("positions"), list) else []
            pos_ids = set()
            for pos in positions:
                if not isinstance(pos, dict):
                    continue
                pid = pos.get("id")
                if is_int(pid):
                    if pid in pos_ids:
                        problems.append(f"{where}: device.nozzle rack {rid!r} repeats position id {pid}")
                    pos_ids.add(pid)
                    if isinstance(rid, str) and topology_rack_positions is not None:
                        if rid in topology_rack_positions and pid not in topology_rack_positions[rid]:
                            problems.append(f"{where}: device.nozzle rack {rid!r} position {pid} names no topology position")
                occupied = pos.get("occupied")
                nid = pos.get("nozzle_id")
                if is_int(nid):
                    if occupied is False:
                        problems.append(f"{where}: device.nozzle rack {rid!r} position {pid} names nozzle {nid} while unoccupied")
                    if nozzle_ids is not None and nid not in nozzle_ids:
                        problems.append(f"{where}: device.nozzle rack {rid!r} position {pid} names nozzle {nid}, which complete device.nozzle.info does not list")
                    if nid in mounted:
                        problems.append(f"{where}: nozzle {nid} is mounted on a tool and also occupies rack {rid!r} position {pid}")
                    place = (rid, pid)
                    if nid in occupied_nozzle_places:
                        problems.append(f"{where}: nozzle {nid} occupies more than one rack position ({occupied_nozzle_places[nid]} and {place})")
                    else:
                        occupied_nozzle_places[nid] = place
            if isinstance(rid, str):
                positions_by_rack[rid] = pos_ids
    elif topology_racks is not None and topology_racks:
        # A manifest that describes racks may still leave the live list out while no rack is present.
        pass

    exchange = noz.get("exchange")
    if isinstance(exchange, dict):
        tool = exchange.get("tool_id")
        if isinstance(tool, str) and tool.startswith("T") and tool[1:].isdigit() and tool_count is not None:
            if int(tool[1:]) >= tool_count:
                problems.append(f"{where}: device.nozzle.exchange tool_id {tool!r} names a tool not reported")
        for key in ("source_nozzle_id", "target_nozzle_id"):
            nid = exchange.get(key)
            if is_int(nid) and nozzle_ids is not None and nid not in nozzle_ids:
                problems.append(f"{where}: device.nozzle.exchange {key} {nid} names no device.nozzle.info entry")

    entries = noz.get("info") if isinstance(noz.get("info"), list) else []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        nid = entry.get("id")
        home = entry.get("home_position")
        if isinstance(home, dict):
            rid, pid = home.get("rack_id"), home.get("position_id")
            if isinstance(rid, str) and isinstance(racks, list) and rid not in rack_ids:
                problems.append(f"{where}: nozzle {nid} home_position rack_id {rid!r} names no reported rack")
            if isinstance(rid, str) and topology_rack_positions is not None and rid not in topology_rack_positions:
                problems.append(f"{where}: nozzle {nid} home_position rack_id {rid!r} names no topology rack")
            if isinstance(rid, str):
                if isinstance(racks, list) and rid in positions_by_rack and is_int(pid) and pid not in positions_by_rack[rid]:
                    problems.append(f"{where}: nozzle {nid} home_position position_id {pid} names no reported position in rack {rid!r}")
                if topology_rack_positions is not None and rid in topology_rack_positions and is_int(pid) and pid not in topology_rack_positions[rid]:
                    problems.append(f"{where}: nozzle {nid} home_position position_id {pid} names no topology position in rack {rid!r}")


def check_status_topology(where, p, topology):
    """Status unit, tray and drying-zone references checked against the latest manifest topology."""
    if not isinstance(topology, dict):
        return
    top_units_list = topology.get("material_units")
    top_units = {}
    if isinstance(top_units_list, list):
        for unit in top_units_list:
            if isinstance(unit, dict) and is_int(unit.get("ams_id")):
                top_units[unit["ams_id"]] = unit
    ams = p.get("ams")
    if not isinstance(ams, dict) or not isinstance(ams.get("ams"), list):
        return
    seen_units = set()
    for unit in ams["ams"]:
        if not isinstance(unit, dict):
            continue
        raw_id = unit.get("id")
        if not (isinstance(raw_id, str) and raw_id.isdigit()):
            continue
        uid = int(raw_id)
        if uid in seen_units:
            problems.append(f"{where}: ams.ams repeats unit id {uid}")
        seen_units.add(uid)
        top_unit = top_units.get(uid)
        if isinstance(top_units_list, list) and top_unit is None:
            problems.append(f"{where}: status unit {uid} has no topology material_units entry")
        trays = unit.get("tray") if isinstance(unit.get("tray"), list) else []
        seen_trays = set()
        lane_count = top_unit.get("lane_count") if isinstance(top_unit, dict) else None
        for tray in trays:
            if not isinstance(tray, dict):
                continue
            tid = tray.get("id")
            if isinstance(tid, str):
                if tid in seen_trays:
                    problems.append(f"{where}: unit {uid} repeats tray id {tid!r}")
                seen_trays.add(tid)
                if tid.isdigit() and is_int(lane_count) and int(tid) >= lane_count:
                    problems.append(f"{where}: unit {uid} tray {tid} is outside lane_count {lane_count}")
        if not isinstance(top_unit, dict):
            continue
        top_zones = top_unit.get("zones") if isinstance(top_unit.get("zones"), list) else []
        top_zone_ids = {z.get("zone_id") for z in top_zones if isinstance(z, dict) and is_int(z.get("zone_id"))}
        zinfo = unit.get("zone_info")
        if isinstance(zinfo, list):
            for z in zinfo:
                if isinstance(z, dict) and is_int(z.get("zone_id")):
                    if z["zone_id"] not in top_zone_ids:
                        problems.append(f"{where}: unit {uid} zone_info zone_id {z['zone_id']} names no topology zone")


def agree(where, p, sent=True, manifest=None):
    """The rules between the parts of one status report. p is the print object; sent is false for a client's copy,
    which has no msg. manifest is the latest manifest info body, when replaying a trace."""
    if not isinstance(p, dict):
        return
    topology = manifest_topology(manifest)
    if ("ams" in p) != ("vir_slot" in p):
        problems.append(f"{where}: status report carries only one key of the slot group")
    for key in FORBIDDEN_STATUS_TOP:
        if key in p:
            problems.append(f"{where}: forbidden non-canonical status field print.{key}")
    for key in sorted(MANIFEST_ONLY_FLAGS):
        if key in p:
            problems.append(f"{where}: manifest-only flag {key} is not reported in status")
    check_upgrade_state(where, p.get("upgrade_state"))
    ext = p.get("ext")
    if isinstance(ext, dict):
        scan_vendor_extension(where, ext)
    check_camera_transport(where, p.get("ipcam"))
    device = p.get("device") if isinstance(p.get("device"), dict) else {}
    for key in FORBIDDEN_STATUS_DEVICE:
        if key in device:
            problems.append(f"{where}: forbidden non-canonical status field device.{key}")
    ext, noz = device.get("extruder"), device.get("nozzle")
    if sent and p.get("command") == "push_status" and p.get("msg") == 0 and (ext is None) != (noz is None):
        problems.append(f"{where}: a full snapshot carries one device block without the other")
    cam = device.get("cam") if isinstance(device.get("cam"), dict) else {}
    for free_key, total_key in (("tl_free_kb", "tl_total_kb"),):
        free, total = cam.get(free_key), cam.get(total_key)
        if (isinstance(free, int) and not isinstance(free, bool) and
                isinstance(total, int) and not isinstance(total, bool) and free > total):
            problems.append(f"{where}: device.cam.{free_key} {free} exceeds {total_key} {total}")
    ams = p.get("ams")
    units = None
    if isinstance(ams, dict) and isinstance(ams.get("ams"), list):
        units = {int(u["id"]): u for u in ams["ams"] if isinstance(u, dict) and "id" in u}
        for uid, unit in units.items():
            if "backup_groups" in unit:
                problems.append(f"{where}: backup_groups belongs at ams.backup_groups, not inside ams.ams[] unit {uid}")
            check_humidity_conversion(where, f"unit {uid}", unit)
            zinfo = unit.get("zone_info")
            zseen = {}
            if isinstance(zinfo, list):
                for i, z in enumerate(zinfo):
                    if not isinstance(z, dict):
                        continue
                    zid = z.get("zone_id")
                    check_humidity_conversion(where, f"unit {uid} zone {zid}", z)
                    if isinstance(zid, int) and not isinstance(zid, bool):
                        if zid in zseen:
                            problems.append(f"{where}: unit {uid} zone_info repeats zone_id {zid}")
                        zseen[zid] = z
                    if z.get("dry_sub_status") not in (None, 0) and z.get("dry_status") != 2:
                        problems.append(f"{where}: unit {uid} zone {zid} reports dry_sub_status without dry_status 2")
                    if "dry_setting" in z and z.get("dry_status") == 0:
                        problems.append(f"{where}: unit {uid} zone {zid} reports dry_setting while dry_status is 0")
                    for fan_key in ("dry_fan1_on", "dry_fan2_on"):
                        if fan_key in z:
                            problems.append(f"{where}: unit {uid} zone {zid} reports unit-level {fan_key}; drying fans belong at unit scope")
    holders = [x.get("id") for x in p["vir_slot"]] if isinstance(p.get("vir_slot"), list) else None
    ext_state = ext.get("state") if isinstance(ext, dict) else None
    tool_count = (ext_state & 0xF) if isinstance(ext_state, int) and not isinstance(ext_state, bool) else None
    check_status_topology(where, p, topology)
    check_airflow(where, device.get("airflow"), tool_count)
    check_extension_modules(where, device.get("extension_modules"))
    vir_slots = p.get("vir_slot") if isinstance(p.get("vir_slot"), list) else None
    if isinstance(ams, dict) and "backup_groups" in ams:
        check_backup_groups(where, ams, units, vir_slots, tool_count, topology=topology)
    check_filament_switches(where, device.get("filament_switches"))
    check_links(where, device.get("links"))
    if isinstance(ext, dict):
        info = ext.get("info") if isinstance(ext.get("info"), list) else []
        state = ext.get("state")
        if isinstance(state, int):
            count, current = state & 0xF, (state >> 4) & 0xF
            if count != len(info):
                problems.append(f"{where}: state counts {count} tools, info has {len(info)}")
            if count and current >= count:
                problems.append(f"{where}: the current tool {current} is not reported")
            if state & (1 << 19) and (state >> 15) & 0xF >= max(count, 1):
                problems.append(f"{where}: a filament change runs on tool {(state >> 15) & 0xF}, which is not reported")
        ids = [e.get("id") for e in info if isinstance(e, dict)]
        if sorted(ids) != list(range(len(ids))):
            problems.append(f"{where}: tool ids {ids} do not run 0 to n - 1")
        nozzle_ids = [z.get("id") for z in noz.get("info", [])] if isinstance(noz, dict) else None
        mounted_nozzles = set()
        for e in info:
            if not isinstance(e, dict):
                continue
            n = e.get("id")
            for key in ("snow", "star", "spre"):
                v = e.get(key)
                if not isinstance(v, int):
                    continue
                ams_id, slot_id = v >> 8, v & 0xFF
                if slot_id == 0xFF:
                    if v != NONE:
                        problems.append(f"{where}: tool {n} {key} is {v}; a Printer sends 65535 for none")
                elif ams_id >= 241:
                    if slot_id != 0:
                        problems.append(f"{where}: tool {n} {key} is {v}; a Printer sends slot_id 0 for a spool holder")
                    elif 255 - ams_id not in ids:
                        problems.append(f"{where}: tool {n} {key} names spool holder {ams_id}, whose tool is not reported")
                    elif holders is not None and str(ams_id) not in holders:
                        problems.append(f"{where}: tool {n} {key} names spool holder {ams_id}, which vir_slot does not list")
                elif ams_id <= 239 and slot_id <= 63:
                    if units is not None and ams_id not in units:
                        problems.append(f"{where}: tool {n} {key} names unit {ams_id}, which ams.ams does not list")
                    elif units is not None and str(slot_id) not in [t.get("id") for t in units[ams_id].get("tray", [])]:
                        problems.append(f"{where}: tool {n} {key} names slot {slot_id} of unit {ams_id}, which it does not list")
                else:
                    problems.append(f"{where}: tool {n} {key} is {v}, neither a slot nor none")
            if isinstance(e.get("info"), int) and e["info"] & 8:
                hnow = e.get("hnow")
                if nozzle_ids is not None and hnow not in nozzle_ids:
                    problems.append(f"{where}: tool {n} has a nozzle mounted, and its hnow {hnow} names no device.nozzle entry")
                if isinstance(hnow, int) and not isinstance(hnow, bool):
                    if hnow in mounted_nozzles:
                        problems.append(f"{where}: nozzle {hnow} is reported mounted on more than one tool")
                    mounted_nozzles.add(hnow)
        if holders is not None and len(info) <= 15 and sorted(holders) != sorted(str(255 - i) for i in ids if isinstance(i, int)):
            problems.append(f"{where}: vir_slot lists {holders}, not one spool holder for each of tools {ids}")
    if isinstance(noz, dict):
        for key in FORBIDDEN_STATUS_NOZZLE:
            if key in noz:
                problems.append(f"{where}: forbidden non-canonical status field device.nozzle.{key}")
        entries = noz.get("info", []) if isinstance(noz.get("info"), list) else []
        for z in entries:
            if isinstance(z, dict):
                for key in FORBIDDEN_STATUS_NOZZLE_ENTRY:
                    if key in z:
                        problems.append(f"{where}: forbidden non-canonical status field device.nozzle.info[].{key}")
        ids = [z.get("id") for z in entries if isinstance(z, dict)]
        if len(ids) != len(set(ids)):
            problems.append(f"{where}: device.nozzle repeats an id: {ids}")
        mounted = locals().get("mounted_nozzles", set())
        check_nozzle_racks_status(where, noz, mounted, set(ids), tool_count, topology=topology)


def status_unit_map(status):
    if isinstance(status, dict) and isinstance(status.get("ams"), dict) and isinstance(status["ams"].get("ams"), list):
        out = {}
        for unit in status["ams"]["ams"]:
            if isinstance(unit, dict) and isinstance(unit.get("id"), str) and unit["id"].isdigit():
                out[int(unit["id"])] = unit
        return out
    return None


def multi_tool_omission(topology):
    return isinstance(topology, dict) and isinstance(topology.get("tools"), list) and len(topology["tools"]) > 15


def check_command_context(where, body, manifest, status, namespace=None, replay=None):
    """Request checks that need the manifest or reconstructed status of the same trace."""
    if not isinstance(body, dict) or "result" in body:
        return
    caps = manifest_capabilities(manifest)
    has_manifest = caps is not None
    flags = caps.get("flags") if isinstance(caps, dict) and isinstance(caps.get("flags"), dict) else {}
    limits = caps.get("limits") if isinstance(caps, dict) and isinstance(caps.get("limits"), dict) else None
    topology = manifest_topology(manifest)
    multi_tool = multi_tool_omission(topology)
    status = status if isinstance(status, dict) else None
    state = status.get("upgrade_state") if isinstance(status, dict) and isinstance(status.get("upgrade_state"), dict) else {}
    command = body.get("command")

    if command == "push_status" and body.get("msg") == 1 and status is None and isinstance(replay, dict) and replay.get("require_diff_base"):
        problems.append(f"{where}: push_status diff has no full snapshot base")

    def gate(flag, manifest_only=False):
        if not has_manifest:
            return True
        if flags.get(flag) is True:
            return True
        return not manifest_only and isinstance(status, dict) and status.get(flag) is True

    if command == "print_option":
        option_gates = (
            ("auto_recovery", "support_auto_recovery_step_loss", False),
            ("sound_enable", "support_prompt_sound", False),
            ("filament_tangle_detect", "support_filament_tangle_detect", False),
            ("auto_switch_filament", "support_filament_backup", False),
            ("nozzle_blob_detect", "support_nozzle_blob_detect", True),
            ("air_print_detect", "support_air_print_detect", True),
            ("idle_heating_protection", "support_idle_heating_protection", True),
        )
        for field, flag, manifest_only in option_gates:
            if field in body and not gate(flag, manifest_only):
                problems.append(f"{where}: print_option {field} requires {flag} true")
        if "air_purification" in body and has_manifest:
            supported = flags.get("support_air_purification")
            needed = body.get("air_purification")
            if not is_int(supported) or supported < 1 or (needed == 2 and supported < 2):
                problems.append(f"{where}: print_option air_purification {needed!r} is not offered by support_air_purification {supported!r}")
    elif command == "ams_filament_setting":
        if has_manifest and not gate("support_filament_slots", manifest_only=True):
            problems.append(f"{where}: slot write requires support_filament_slots true")
        if "cols" in body or "ctype" in body:
            if has_manifest and not gate("support_manual_multicolor", manifest_only=True):
                problems.append(f"{where}: multicolour write requires support_manual_multicolor true")
            cols = body.get("cols")
            max_colors = limits.get("max_slot_colors") if limits is not None else None
            if isinstance(cols, list) and is_int(max_colors) and len(cols) > max_colors:
                problems.append(f"{where}: cols has {len(cols)} colours, above max_slot_colors {max_colors}")
    elif command in ("project_file", "gcode_file"):
        if has_manifest:
            option_checks = (
                ("timelapse", "support_timelapse", None),
                ("auto_bed_leveling", "support_bed_leveling", "level"),
                ("extrude_cali_flag", "support_pa_calibration", "level"),
                ("nozzle_offset_cali", "support_nozzle_offset_calibration", "level"),
                ("pa_profile_mode", "support_pa_profile_mode", None),
                ("external_change_assist", "support_external_change_assist", None),
            )
            for field, flag, kind in option_checks:
                if field not in body:
                    continue
                value = flags.get(flag)
                if kind == "level":
                    needed = 2 if body[field] == 2 else 1
                    if not is_int(value) or value < needed:
                        problems.append(f"{where}: job option {field} {body[field]!r} is not offered by {flag} {value!r}")
                elif value is not True:
                    problems.append(f"{where}: job option {field} requires {flag} true")
        if state.get("consistency_request") is True:
            problems.append(f"{where}: print start is refused while upgrade_state.consistency_request is true")
        if state.get("force_upgrade") is True:
            problems.append(f"{where}: print start is refused while upgrade_state.force_upgrade is true")
        if upgrade_in_progress(state):
            problems.append(f"{where}: print start is refused while an update is in progress")
        if isinstance(status, dict) and status.get("gcode_state") in ("PREPARE", "SLICING", "RUNNING", "PAUSE"):
            problems.append(f"{where}: cannot start a print while the printer is printing ({status.get('gcode_state')})")
        if isinstance(replay, dict) and replay.get("unresolved_start"):
            problems.append(f"{where}: previous print start outcome is unresolved; retry after reconciliation")
        if command == "gcode_file":
            param = body.get("param")
            if isinstance(param, str) and param.lower().endswith(".gcode.3mf"):
                problems.append(f"{where}: print.gcode_file cannot start a .gcode.3mf; use print.project_file")
        if command == "project_file" and isinstance(replay, dict) and isinstance(replay.get("files"), dict):
            filename, param = body.get("file"), body.get("param")
            match = re.match(r"^Metadata/plate_(\d+)\.gcode$", param) if isinstance(param, str) else None
            known = replay["files"].get(filename) if isinstance(filename, str) else None
            if match and isinstance(known, dict) and isinstance(known.get("plates"), list):
                plate = int(match.group(1))
                if plate not in known["plates"]:
                    problems.append(f"{where}: project_file plate {plate} is not in {filename}'s plates {known['plates']}")
        mapping = body.get("filament_mapping")
        if has_manifest and isinstance(mapping, list) and mapping and not gate("support_filament_mapping", manifest_only=True):
            problems.append(f"{where}: filament_mapping requires support_filament_mapping true")
        if isinstance(mapping, list) and mapping:
            topology_known = isinstance(topology, dict)
            top_tools = {t.get("id") for t in topology.get("tools", []) if isinstance(t, dict) and isinstance(t.get("id"), str)} if topology_known and isinstance(topology.get("tools"), list) else set()
            top_units = {}
            if topology_known and isinstance(topology.get("material_units"), list):
                for unit in topology["material_units"]:
                    if isinstance(unit, dict) and is_int(unit.get("ams_id")):
                        top_units[unit["ams_id"]] = unit
            status_units = status_unit_map(status)
            for index, entry in enumerate(mapping):
                if not isinstance(entry, dict):
                    continue
                aid, sid, ext = entry.get("ams_id"), entry.get("slot_id"), entry.get("extruder_id")
                if not is_int(aid) or not is_int(sid):
                    continue
                # The >15-tool restriction applies to external slots as well as internal ones.
                if multi_tool and is_int(ext) and ext != 0:
                    problems.append(f"{where}: this Printer reports tool 0 alone: filament_mapping[{index}] names tool {ext}")
                # External slot numbering is intrinsic and checked without a manifest topology.
                if 241 <= aid <= 255:
                    tool = 255 - aid
                    if sid != 0:
                        problems.append(f"{where}: filament_mapping[{index}] external slot ({aid}, {sid}) must use slot_id 0")
                    if is_int(ext) and ext != tool:
                        problems.append(f"{where}: filament_mapping[{index}] external slot ({aid}, 0) reaches T{tool}, not T{ext}")
                    if multi_tool and tool != 0:
                        problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) cannot reach tool 0 on a Printer reporting tool 0 alone")
                    if topology_known and top_tools and f"T{tool}" not in top_tools:
                        problems.append(f"{where}: filament_mapping[{index}] external slot ({aid}, 0) names no topology tool")
                    continue
                if not 0 <= aid <= 239:
                    problems.append(f"{where}: filament_mapping[{index}] names invalid ams_id {aid}")
                    continue
                if not topology_known:
                    continue
                if is_int(ext) and top_tools and f"T{ext}" not in top_tools:
                    problems.append(f"{where}: filament_mapping[{index}] extruder_id {ext} names no topology tool")
                reaches = slot_tools(topology, aid, sid)
                unit = top_units.get(aid)
                if unit is None:
                    problems.append(f"{where}: filament_mapping[{index}] names unit {aid}, which topology.material_units does not list")
                    continue
                lane_count = unit.get("lane_count")
                if is_int(lane_count) and not 0 <= sid < lane_count:
                    problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) is outside lane_count {lane_count}")
                if multi_tool and isinstance(reaches, set) and "T0" not in reaches:
                    problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) cannot reach tool 0 on a Printer reporting tool 0 alone")
                if is_int(ext):
                    if isinstance(reaches, set) and f"T{ext}" not in reaches:
                        problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) cannot reach T{ext}")
                elif isinstance(reaches, set):
                    if not reaches:
                        problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) cannot reach any tool")
                    elif len(reaches) > 1:
                        problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) reaches several tools and names no extruder_id")
                if isinstance(status_units, dict):
                    status_unit = status_units.get(aid)
                    if status_unit is None:
                        if not multi_tool:
                            problems.append(f"{where}: filament_mapping[{index}] names unit {aid}, which status ams does not list")
                    else:
                        trays = status_unit.get("tray") if isinstance(status_unit.get("tray"), list) else []
                        if str(sid) not in {t.get("id") for t in trays if isinstance(t, dict)}:
                            problems.append(f"{where}: filament_mapping[{index}] slot ({aid}, {sid}) is not present and configured")
    elif command == "ams_control":
        if has_manifest and not gate("support_fms", manifest_only=True):
            problems.append(f"{where}: ams_control requires support_fms true")
    elif command == "ams_change_filament":
        if has_manifest and not gate("support_fms", manifest_only=True):
            problems.append(f"{where}: ams_change_filament requires support_fms true")
        aid, sid, ext = body.get("ams_id"), body.get("slot_id"), body.get("extruder_id")
        if multi_tool and is_int(ext) and ext != 0:
            problems.append(f"{where}: this Printer reports tool 0 alone: ams_change_filament names tool {ext}")
        if is_int(aid) and is_int(sid) and sid != 255:
            if 241 <= aid <= 255:
                tool = 255 - aid
                if sid != 0:
                    problems.append(f"{where}: ams_change_filament external slot ({aid}, {sid}) must use slot_id 0")
                if is_int(ext) and ext != tool:
                    problems.append(f"{where}: ams_change_filament external slot ({aid}, 0) reaches T{tool}, not T{ext}")
            elif 0 <= aid <= 239 and isinstance(topology, dict):
                units = topology.get("material_units")
                unit = next((u for u in units if isinstance(u, dict) and u.get("ams_id") == aid), None) if isinstance(units, list) else None
                if isinstance(unit, dict):
                    lane_count = unit.get("lane_count")
                    if is_int(lane_count) and not 0 <= sid < lane_count:
                        problems.append(f"{where}: ams_change_filament slot ({aid}, {sid}) is outside lane_count {lane_count}")
            if topology is not None and is_int(ext) and not 241 <= aid <= 255:
                reaches = slot_tools(topology, aid, sid)
                if isinstance(reaches, set) and f"T{ext}" not in reaches:
                    problems.append(f"{where}: ams_change_filament slot ({aid}, {sid}) cannot reach T{ext}")
    elif command == "set_nozzle_temp":
        idx = body.get("extruder_index")
        if multi_tool and is_int(idx) and idx != 0:
            problems.append(f"{where}: this Printer reports tool 0 alone: set_nozzle_temp names tool {idx}")
    elif command == "select_extruder":
        if multi_tool:
            problems.append(f"{where}: a Printer with more than 15 tools refuses select_extruder for every extruder_index")
        elif has_manifest and flags.get("support_tool_select") is not True:
            problems.append(f"{where}: select_extruder requires support_tool_select true")
    elif command == "delete_print_history":
        if has_manifest and flags.get("support_print_history_delete") is not True:
            problems.append(f"{where}: delete_print_history requires support_print_history_delete true")
    elif command == "get_print_history":
        filt = body.get("filter")
        if isinstance(filt, str):
            if len(filt) > 256:
                problems.append(f"{where}: invalid filter (over 256 characters)")
            else:
                error = re2_filter_error(filt)
                if error:
                    problems.append(f"{where}: invalid filter (not valid RE2 syntax: {error})")
    elif namespace == "files" and command == "list":
        filt = body.get("filter")
        if isinstance(filt, str):
            if len(filt) > 256:
                problems.append(f"{where}: invalid filter (over 256 characters)")
            else:
                error = re2_filter_error(filt)
                if error:
                    problems.append(f"{where}: invalid filter (not valid RE2 syntax: {error})")
    elif namespace == "files" and command in ("delete", "metadata"):
        paths = body.get("paths")
        if isinstance(paths, list) and "paths" in body:
            if has_manifest and flags.get("support_files_batch") is not True:
                problems.append(f"{where}: files.{command} paths requires support_files_batch true")
            total = sum(len(json.dumps(entry, ensure_ascii=False).encode("utf-8"))
                        for entry in paths if isinstance(entry, str))
            if total > 48 * 1024:
                problems.append(f"{where}: files.{command} paths too long ({total} bytes as JSON strings, over 48 KiB)")
    elif command == "set_airflow":
        if has_manifest and not gate("support_airflow_control", manifest_only=True):
            problems.append(f"{where}: set_airflow requires support_airflow_control true")
        if "cooling_filter_enabled" in body and has_manifest and not gate("support_cooling_filter", manifest_only=True):
            problems.append(f"{where}: cooling_filter_enabled requires support_cooling_filter true")
        if isinstance(status, dict):
            device = status.get("device") if isinstance(status.get("device"), dict) else {}
            airflow = device.get("airflow") if isinstance(device.get("airflow"), dict) else {}
            modes = airflow.get("modes")
            advertised = {m.get("mode") for m in modes if isinstance(m, dict) and isinstance(m.get("mode"), str)} if isinstance(modes, list) else set()
            if body.get("mode") not in advertised:
                problems.append(f"{where}: set_airflow mode {body.get('mode')!r} is not advertised in device.airflow.modes")
    elif command == "ams_zone_drying":
        if has_manifest and not gate("support_zone_drying", manifest_only=True):
            problems.append(f"{where}: ams_zone_drying requires support_zone_drying true")
        if isinstance(topology, dict):
            units = topology.get("material_units")
            unit = next((u for u in units if isinstance(u, dict) and u.get("ams_id") == body.get("ams_id")), None) if isinstance(units, list) else None
            if unit is None:
                problems.append(f"{where}: ams_zone_drying names unit {body.get('ams_id')}, which topology.material_units does not list")
            else:
                zones = unit.get("zones") if isinstance(unit.get("zones"), list) else []
                zone = next((z for z in zones if isinstance(z, dict) and z.get("zone_id") == body.get("zone_id")), None)
                if zone is None:
                    problems.append(f"{where}: ams_zone_drying names zone {body.get('zone_id')}, which unit {body.get('ams_id')} topology does not list")
                elif body.get("mode") == 1:
                    if zone.get("dryer") is not True:
                        problems.append(f"{where}: ams_zone_drying zone {body.get('zone_id')} is not dryable")
                    temp = body.get("temp")
                    lo = zone.get("dry_temp_min", unit.get("dry_temp_min"))
                    hi = zone.get("dry_temp_max", unit.get("dry_temp_max"))
                    if is_int(temp) and is_int(lo) and is_int(hi) and not lo <= temp <= hi:
                        problems.append(f"{where}: ams_zone_drying temp {temp} is outside zone range {lo} to {hi}")
        if body.get("mode") == 1 and isinstance(status, dict):
            status_units = status_unit_map(status) or {}
            status_unit = status_units.get(body.get("ams_id"))
            zone_state = None
            if isinstance(status_unit, dict) and isinstance(status_unit.get("zone_info"), list):
                zone_state = next((z for z in status_unit["zone_info"] if isinstance(z, dict) and z.get("zone_id") == body.get("zone_id")), None)
            if not isinstance(zone_state, dict):
                problems.append(f"{where}: ams_zone_drying zone {body.get('zone_id')} has no reported zone state readiness")
            else:
                if "dry_status" not in zone_state:
                    problems.append(f"{where}: ams_zone_drying zone {body.get('zone_id')} has no reported dry_status readiness")
                elif zone_state.get("dry_status") not in (0, 3):
                    problems.append(f"{where}: ams_zone_drying zone {body.get('zone_id')} dry_status {zone_state.get('dry_status')} cannot start")
                reasons = zone_state.get("dry_sf_reason")
                if isinstance(reasons, list):
                    blockers = [reason for reason in reasons if reason != 6]
                    if blockers:
                        problems.append(f"{where}: ams_zone_drying zone {body.get('zone_id')} blocked by dry_sf_reason {blockers}")
    elif command == "ams_filament_drying":
        if has_manifest and not gate("support_remote_dry", manifest_only=True):
            problems.append(f"{where}: ams_filament_drying requires support_remote_dry true")
        if isinstance(topology, dict):
            units = topology.get("material_units")
            unit = next((u for u in units if isinstance(u, dict) and u.get("ams_id") == body.get("ams_id")), None) if isinstance(units, list) else None
            if unit is None:
                problems.append(f"{where}: ams_filament_drying names unit {body.get('ams_id')}, which topology.material_units does not list")
            elif body.get("mode") == 1:
                if unit.get("dryer") is not True:
                    problems.append(f"{where}: ams_filament_drying names unit {body.get('ams_id')} without dryer true")
                temp = body.get("temp")
                lo, hi = unit.get("dry_temp_min"), unit.get("dry_temp_max")
                if is_int(temp) and is_int(lo) and is_int(hi) and not lo <= temp <= hi:
                    problems.append(f"{where}: ams_filament_drying temp {temp} is outside unit range {lo} to {hi}")
        if body.get("mode") == 1 and isinstance(status, dict):
            status_units = status_unit_map(status) or {}
            status_unit = status_units.get(body.get("ams_id"))
            if isinstance(status_unit, dict):
                if "dry_status" in status_unit and status_unit.get("dry_status") not in (0, 3):
                    problems.append(f"{where}: ams_filament_drying unit {body.get('ams_id')} dry_status {status_unit.get('dry_status')} cannot start")
                reasons = status_unit.get("dry_sf_reason")
                if isinstance(reasons, list):
                    blockers = [reason for reason in reasons if reason != 6]
                    if blockers:
                        problems.append(f"{where}: ams_filament_drying unit {body.get('ams_id')} blocked by dry_sf_reason {blockers}")
    elif command == "consistency_confirm":
        if has_manifest and not gate("support_consistency_recovery", manifest_only=True):
            problems.append(f"{where}: consistency_confirm requires support_consistency_recovery true")
        if isinstance(status, dict):
            if state.get("consistency_request") is not True:
                problems.append(f"{where}: consistency_confirm has no outstanding consistency recovery request")
            if state.get("force_upgrade") is True:
                problems.append(f"{where}: consistency_confirm is refused while a mandatory update takes precedence")
            in_progress = {"DOWNLOADING", "FLASHING", "UPGRADE_REQUEST", "PRE_FLASH_START", "PRE_FLASH_SUCCESS"}
            if state.get("dis_state") == 2 or state.get("status") in in_progress:
                problems.append(f"{where}: consistency_confirm is refused while an update is in progress")

def message(where, m, valid=True, rules=True, manifest=None, status=None, replay=None):
    expect(where, errors(MESSAGE, m), valid)
    if isinstance(m, dict):
        info = m.get("info")
        if valid and rules and isinstance(info, dict):
            if isinstance(info.get("ext"), dict):
                scan_vendor_extension(where, info["ext"], path="info.ext", status=False)
            caps = info.get("capabilities")
            if isinstance(caps, dict):
                if isinstance(caps.get("topology"), dict):
                    check_topology(where, caps["topology"])
        if valid and rules:
            for namespace in NAMESPACES:
                body = m.get(namespace)
                if not isinstance(body, dict):
                    continue
                if namespace == "print":
                    if body.get("command") == "push_status" and "msg" in body:
                        agree(where, body, manifest=manifest)
                    elif body.get("command") == "ams_filament_setting":
                        check_slot_setting(where, body)
                    elif body.get("command") == "set_airflow":
                        check_airflow_command(where, body)
                check_command_context(where, body, manifest, status, namespace=namespace, replay=replay)


def update_replay_state(state, name, n, rec):
    """Update trace-local manifest/status copies; validate a diff against the reconstructed state."""
    info = rec["message"].get("info")
    if (isinstance(info, dict) and info.get("command") == "get_capabilities"
            and info.get("result") == 0):
        # Every usable manifest reply/push replaces the old manifest whole, even when it carries
        # only protocol_version and schema_version and therefore drops all old permissions.
        state["manifest"] = copy.deepcopy(info)
    files = rec["message"].get("files")
    if (rec.get("direction") == "printer_to_client" and isinstance(files, dict)
            and files.get("command") == "metadata" and files.get("result") == 0):
        known = state.setdefault("files", {})
        if isinstance(files.get("path"), str) and isinstance(files.get("plates"), list):
            known[files["path"]] = {"plates": copy.deepcopy(files["plates"])}
        if isinstance(files.get("results"), list):
            for item in files["results"]:
                if (isinstance(item, dict) and item.get("result") == 0
                        and isinstance(item.get("path"), str) and isinstance(item.get("plates"), list)):
                    known[item["path"]] = {"plates": copy.deepcopy(item["plates"])}
    p = rec["message"].get("print")
    if (rec.get("direction") == "printer_to_client" and isinstance(p, dict)
            and p.get("command") == "push_status" and "msg" in p):
        old_status = state["status"]
        if p.get("msg") == 0:
            state["status"] = full_status(p)
        elif p.get("msg") == 1 and state["status"] is not None:
            state["status"] = merge_status(state["status"], p)
        seen_success = state.get("recovery_success", False)
        raw_upgrade = p.get("upgrade_state") if isinstance(p.get("upgrade_state"), dict) else {}
        raw_status = raw_upgrade.get("status") if isinstance(raw_upgrade.get("status"), str) else None
        fresh_success = raw_status == "UPGRADE_SUCCESS"
        if old_status is not None and state["status"] is not None:
            check_upgrade_transition(f"{name}:{n} merged state", old_status, state["status"],
                                     recovery_success=seen_success, fresh_success=fresh_success)
        if state["status"] is not None:
            state["recovery_success"] = recovery_success_after(
                old_status or {}, state["status"], seen_success, initial=old_status is None,
                fresh_status=raw_status)
        if state["status"] is not None and p.get("msg") == 1:
            agree(f"{name}:{n} merged state", state["status"], sent=False,
                  manifest=state["manifest"])


def check_semantic_expectation(where, rec, expected_diag, manifest=None, status=None, replay=None):
    """Run a semantic-negative step and require its expected refusal diagnostic to be present."""
    before = len(problems)
    strict = dict(replay or {})
    strict["require_diff_base"] = True
    message(where, rec["message"], True, True, manifest=manifest, status=status, replay=strict)
    diagnostics = problems[before:]
    del problems[before:]
    if not any(expected_diag in item for item in diagnostics):
        problems.append(f"{where}: expected semantic diagnostic {expected_diag!r}, got {diagnostics!r}")
    return diagnostics


def traces():
    count = 0
    for path in sorted(list(ROOT.glob("golden/*.jsonl")) + list(ROOT.glob("negative/*.jsonl"))):
        name = path.relative_to(ROOT).as_posix()
        state = {"manifest": None, "status": None, "files": {}}
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            where = f"{name}:{n}"
            if "t_utc" in rec:
                problems.append(f"{where}: t_utc belongs inside message beside print, not on the trace record")
            check_size(where, rec.get("message"), rec.get("direction"))
            if rec.get("direction") == "client_internal":
                payload = rec.get("message") if isinstance(rec.get("message"), dict) else {}
                internal = payload.get("internal") if isinstance(payload.get("internal"), dict) else {}
                held = internal.get("manifest")
                if isinstance(held, dict) and isinstance(held.get("capabilities"), dict):
                    state["manifest"] = copy.deepcopy(held)
                if "unresolved_start" in internal:
                    state["unresolved_start"] = bool(internal["unresolved_start"])
                continue
            if not isinstance(rec.get("message"), dict):
                continue
            step = rec.get("step")
            schema_fail = (name, step) in TRACE_STEPS_MEANT_TO_FAIL
            rules_fail = (name, step) in TRACE_RULES_MEANT_TO_FAIL
            expected_diag = TRACE_SEMANTIC_EXPECTATIONS.get((name, step))
            if rules_fail and expected_diag:
                check_semantic_expectation(where, rec, expected_diag, manifest=state["manifest"],
                                           status=state["status"], replay=state)
            else:
                message(where, rec["message"], not schema_fail, not rules_fail,
                        manifest=state["manifest"], status=state["status"], replay=state)
            if rec.get("direction") == "printer_to_client":
                for namespace in ("info", "print", "system", "camera", "xcam", "upgrade", "files", "pushing"):
                    body = rec["message"].get(namespace)
                    if not isinstance(body, dict) or "command" not in body:
                        continue
                    status = namespace == "print" and body["command"] == "push_status" and "msg" in body
                    if not status and "result" not in body:
                        problems.append(f"{name}:{n}: reply lacks result")
            p = rec["message"].get("print", {})
            if rec.get("direction") == "printer_to_client" and isinstance(p, dict) and p.get("command") == "push_status":
                if p.get("msg") == 0:
                    for field in ("print_error", "hms"):
                        if field not in p:
                            problems.append(f"{name}:{n}: full snapshot lacks {field}")
                if p.get("msg") == 1 and "message" in p and "print_error" not in p:
                    problems.append(f"{name}:{n}: status text lacks its print_error")
            if not schema_fail and not rules_fail:
                update_replay_state(state, name, n, rec)
            count += 1
    return count

def examples():
    count, matched = 0, set()
    for path in sorted(ROOT.glob("opcp/*.md")):
        fenced, _, _, _ = blocks(path.read_text(encoding="utf-8"))
        for lang, line, body in fenced:
            if lang != "json":
                continue
            where = f"opcp/{path.name}:{line}"
            skip = [i for i, (file, mark, _) in enumerate(NOT_SCHEMA_MESSAGES) if file == path.name and mark in body]
            if skip:
                matched.update(skip)
                continue
            try:
                j = json.loads(body)
            except ValueError as e:
                problems.append(f"{where}: not JSON: {e}")
                continue
            count += 1
            if isinstance(j.get("info"), dict) and j["info"].get("command") == "get_capabilities" and "result" in j["info"]:
                message(where, j)
            elif "protocol_version" in j and "capabilities" in j:
                expect(where, errors(MANIFEST, j))
            elif "topology" in j:
                expect(where, errors(TOPOLOGY, j["topology"]))
                check_topology(where, j["topology"])
            elif "material_units" in j:
                expect(where, errors(TOPOLOGY, {"material_units": j["material_units"]}))
                check_topology(where, {"material_units": j["material_units"]})
            else:
                message(where, j)
    for i, (file, mark, what) in enumerate(NOT_SCHEMA_MESSAGES):
        if i not in matched:
            problems.append(f"opcp/{file}: no JSON example holds {mark} ({what}); update the list in this script")
    return count


def explorer():
    data = ROOT / "tools/protocol_explorer/data"
    load = lambda name: json.loads((data / name).read_text(encoding="utf-8"))
    count = 0
    flows = load("flows.json")["flows"]
    flow_id, expected = MALFORMED_FLOW
    for fid, flow in flows.items():
        for n, step in enumerate(flow.get("steps", []), 1):
            payload = step.get("payload")
            if fid == flow_id and n in expected:
                # Malformed on purpose, an unknown namespace among them: each listed step is checked whatever its shape.
                if not isinstance(payload, dict):
                    problems.append(f"flows.json {fid} step {n}: no message to check")
                    continue
            elif not isinstance(payload, dict):
                continue  # HTTP bodies and WebSocket frames, written as text, and steps without a message
            message(f"flows.json {fid} step {n}", payload, expected.get(n, True) if fid == flow_id else True)
            count += 1
    for n in expected:
        if n > len(flows.get(flow_id, {}).get("steps", [])):
            problems.append(f"flows.json {flow_id}: has no step {n}; update the list in this script")
    changes = load("changes.json")
    # The printer lab's printers before a change are a client's copy, not messages: only the agreement checks apply.
    for pid, printer in changes["printers"].items():
        if isinstance(printer.get("state"), dict):
            agree(f"changes.json printer {pid} state", printer["state"], sent=False)
    for s, scenario in enumerate(changes["scenarios"]):
        for n, step in enumerate(scenario.get("steps", []), 1):
            if isinstance(step.get("payload"), dict):
                message(f"changes.json scenario {s} step {n}", step["payload"])
                count += 1
    for item in load("commands.json")["items"]:
        for key in ("req", "res"):
            if isinstance(item.get(key), dict):
                message(f"commands.json {item.get('name')} {key}", item[key])
                count += 1
    manifest = load("manifest.json")
    for n, step in enumerate(manifest.get("life", {}).get("steps", []), 1):
        if isinstance(step.get("payload"), dict):
            message(f"manifest.json life step {n}", step["payload"])
            count += 1
    if isinstance(manifest.get("example"), dict):
        message("manifest.json example", manifest["example"])
        count += 1
    # The printer lab's starting states are a client's copy, not messages: only the agreement checks apply.
    for e, ex in enumerate(load("topology.json")["examples"]):
        for n, st in enumerate(ex.get("states", []), 1):
            if isinstance(st.get("status"), dict):
                agree(f"topology.json example {e} state {n}", st["status"].get("print"), sent=False)
    return count


def main():
    counts = traces(), examples(), explorer()
    for p in problems:
        print(p)
    print(f"-- {counts[0]} trace messages, {counts[1]} spec examples, {counts[2]} explorer messages, {len(problems)} problems")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
