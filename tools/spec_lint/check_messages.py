"""Check every message the specification shows against the message schema, and against the rules the schema
cannot express.

Schema: each trace message a Printer or a Client sends, each JSON example in opcp/*.md, and each message in the
Protocol Explorer's flows, printer lab, command reference and manifest page. A case that is invalid on purpose is
listed below and must fail; an example that is not a message is listed below and skipped.

Agreement, whether the fields of one message fit together, which testing.md ("Limits of the artifacts") names as beyond
the schema: in each status report, the tool count in device.extruder.state matches its info entries; tool ids run 0 to
n - 1; snow, star and spre name a unit's slot, a reported tool's external slot with slot_id 0, or 65535, the one value a
Printer sends for none; a tool with a nozzle mounted names a device.nozzle entry; vir_slot lists each reported tool's
external slot once; and a full snapshot carries both device blocks or neither.

Run from the repository root: python3 tools/spec_lint/check_messages.py. Needs jsonschema 4.0 or later.
"""

import json
import pathlib
import sys

from jsonschema import Draft202012Validator

from lint_spec import blocks

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "orca_printer_comm_v1_1.schema.json").read_text(encoding="utf-8"))
NONE = 0xFFFF

# Trace steps that a receiver must reject: the negative traces' malformed and unsupported messages.
TRACE_STEPS_MEANT_TO_FAIL = {
    ("negative/01_malformed_sequence_id.jsonl", 1),
    ("negative/02_unsupported_command.jsonl", 1),
    ("negative/02_unsupported_command.jsonl", 2),
    ("negative/06_filament_mapping_errors.jsonl", 3),
    ("negative/08_slot_tool_reach.jsonl", 9),
    ("negative/11_batch_requests.jsonl", 1),
    ("negative/11_batch_requests.jsonl", 3),
    ("negative/11_batch_requests.jsonl", 5),
    ("negative/11_batch_requests.jsonl", 9),
    ("negative/11_batch_requests.jsonl", 11),
    ("negative/11_batch_requests.jsonl", 15),
    ("negative/11_batch_requests.jsonl", 17),
    ("negative/11_batch_requests.jsonl", 19),
    ("negative/11_batch_requests.jsonl", 21),
    ("negative/11_batch_requests.jsonl", 25),
    ("negative/11_batch_requests.jsonl", 27),
    ("negative/11_batch_requests.jsonl", 29),
    ("negative/11_batch_requests.jsonl", 31),
    ("negative/12_status_settings_and_camera.jsonl", 1),
    ("negative/12_status_settings_and_camera.jsonl", 2),
    ("negative/12_status_settings_and_camera.jsonl", 3),
    ("negative/12_status_settings_and_camera.jsonl", 4),
    ("negative/12_status_settings_and_camera.jsonl", 5),
    ("negative/12_status_settings_and_camera.jsonl", 6),
    ("negative/12_status_settings_and_camera.jsonl", 7),
    ("negative/13_xcam_capabilities.jsonl", 1),
    ("negative/13_xcam_capabilities.jsonl", 2),
    ("negative/13_xcam_capabilities.jsonl", 3),
    ("negative/13_xcam_capabilities.jsonl", 4),
    ("negative/13_xcam_capabilities.jsonl", 5),
    ("negative/13_xcam_capabilities.jsonl", 6),
    ("negative/13_xcam_capabilities.jsonl", 7),
    ("negative/13_xcam_capabilities.jsonl", 8),
    ("negative/14_nozzle_and_drying_fans.jsonl", 1),
    ("negative/14_nozzle_and_drying_fans.jsonl", 2),
    ("negative/14_nozzle_and_drying_fans.jsonl", 3),
    ("negative/14_nozzle_and_drying_fans.jsonl", 4),
    ("negative/14_nozzle_and_drying_fans.jsonl", 5),
    ("negative/14_nozzle_and_drying_fans.jsonl", 6),
    ("negative/14_nozzle_and_drying_fans.jsonl", 7),
    ("negative/14_nozzle_and_drying_fans.jsonl", 8),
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
    ("negative/24_telemetry_routing_power_links.jsonl", 13),
    ("negative/24_telemetry_routing_power_links.jsonl", 14),
    ("negative/25_filament_box_heaters.jsonl", 1),
    ("negative/25_filament_box_heaters.jsonl", 2),
    ("negative/25_filament_box_heaters.jsonl", 3),
    ("negative/25_filament_box_heaters.jsonl", 4),
    ("negative/25_filament_box_heaters.jsonl", 5),
    ("negative/25_filament_box_heaters.jsonl", 6),
    ("negative/25_filament_box_heaters.jsonl", 7),
}
# JSON examples in the chapters that are not messages the schema defines: (chapter file, a string the block holds,
# what it is). An HTTP exchange is not listed: the chapters show it in an http block, body included.
NOT_SCHEMA_MESSAGES = []
# The explorer flow that shows malformed requests: its steps by number, and whether each must pass.
MALFORMED_FLOW = ("malformed-requests", {1: False, 2: True, 3: False, 4: False, 5: False, 6: False})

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


def agree(where, p, sent=True):
    """The rules between the parts of one status report. p is the print object; sent is false for a Client's copy,
    which has no msg."""
    if not isinstance(p, dict):
        return
    device = p.get("device") if isinstance(p.get("device"), dict) else {}
    ext, noz = device.get("extruder"), device.get("nozzle")
    if sent and p.get("command") == "push_status" and p.get("msg") == 0 and (ext is None) != (noz is None):
        problems.append(f"{where}: a full snapshot carries one device block without the other")
    ams = p.get("ams")
    units = None
    if isinstance(ams, dict) and isinstance(ams.get("ams"), list):
        units = {int(u["id"]): u for u in ams["ams"] if isinstance(u, dict) and "id" in u}
    holders = [x.get("id") for x in p["vir_slot"]] if isinstance(p.get("vir_slot"), list) else None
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
                        problems.append(f"{where}: tool {n} {key} is {v}; a Printer sends slot_id 0 for an external slot")
                    elif 255 - ams_id not in ids:
                        problems.append(f"{where}: tool {n} {key} names external slot {ams_id}, whose tool is not reported")
                    elif holders is not None and str(ams_id) not in holders:
                        problems.append(f"{where}: tool {n} {key} names external slot {ams_id}, which vir_slot does not list")
                elif ams_id <= 239 and slot_id <= 63:
                    if units is not None and ams_id not in units:
                        problems.append(f"{where}: tool {n} {key} names unit {ams_id}, which ams.ams does not list")
                    elif units is not None and str(slot_id) not in [t.get("id") for t in units[ams_id].get("tray", [])]:
                        problems.append(f"{where}: tool {n} {key} names slot {slot_id} of unit {ams_id}, which it does not list")
                else:
                    problems.append(f"{where}: tool {n} {key} is {v}, neither a slot nor none")
            if isinstance(e.get("info"), int) and e["info"] & 8 and nozzle_ids is not None and e.get("hnow") not in nozzle_ids:
                problems.append(f"{where}: tool {n} has a nozzle mounted, and its hnow {e.get('hnow')} names no device.nozzle entry")
        if holders is not None and len(info) <= 15 and sorted(holders) != sorted(str(255 - i) for i in ids if isinstance(i, int)):
            problems.append(f"{where}: vir_slot lists {holders}, not one external slot for each of tools {ids}")
    if isinstance(noz, dict):
        ids = [z.get("id") for z in noz.get("info", [])]
        if len(ids) != len(set(ids)):
            problems.append(f"{where}: device.nozzle repeats an id: {ids}")


def message(where, m, valid=True):
    expect(where, errors(MESSAGE, m), valid)
    if valid and isinstance(m, dict):
        agree(where, m.get("print"))


def traces():
    count = 0
    for path in sorted(list(ROOT.glob("golden/*.jsonl")) + list(ROOT.glob("negative/*.jsonl"))):
        name = path.relative_to(ROOT).as_posix()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("direction") == "client_internal" or not isinstance(rec.get("message"), dict):
                continue
            message(f"{name}:{n}", rec["message"], (name, rec.get("step")) not in TRACE_STEPS_MEANT_TO_FAIL)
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
            elif "material_units" in j:
                expect(where, errors(TOPOLOGY, {"material_units": j["material_units"]}))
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
    # The printer lab's printers before a change are a Client's copy, not messages: only the agreement checks apply.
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
    for item in load("extensions.json")["messages"]:
        message(f"extensions.json {item['title']}", item["payload"])
        count += 1
    # The printer lab's starting states are a Client's copy, not messages: only the agreement checks apply.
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
