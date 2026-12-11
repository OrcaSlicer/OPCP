# Conformance and testing

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part defines what a Printer has to do to claim OPCP conformance and the smallest set of behaviours with which a Slicer connects to a Printer and shows its live status. It says where the published artifacts are (schemas, traces, the conformance checklist) and how to test an implementation with them, step by step. Use it to plan an implementation and to check it before release.

## In brief

- Pick the levels you implement. The [Implementation guide](implementation-guide.md) lists everything each level needs; [Profiles and levels](#profiles-and-levels) maps the levels onto the manifest.
- In the capability manifest, declare `profile` by how the Printer is built and `conformance_level` `Core` once the manifest meets that profile's Core minimum ([The manifest's `profile` and `conformance_level`](#the-manifests-profile-and-conformance_level)).
- Meet every row of the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table first: it is what a Slicer needs to connect and show live status.
- Fetch the schemas, golden and negative traces and conformance checklist from this specification's repository ([Conformance artifacts](#conformance-artifacts)).
- Test in the order of [Validating an implementation](#validating-an-implementation): the schemas, your captured traffic, the `/mqtt` probe script, and finally the conformance checklist.
- The [Implementation checklist](#implementation-checklist) also holds the checklist items of [Security](11-security.md) and [Versioning and extensions](12-versioning.md).

## Profiles and levels

This specification has one level vocabulary: the seven implementation levels of the [overview](README.md#what-a-printer-has-to-implement) (1 Visible, 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera, 7 Cloud). The [Implementation guide](implementation-guide.md) lists, level by level, what a Printer listens on, answers, reports and declares, and the Level column of the [command summary](05-commands.md#summary) agrees with it. This section maps the levels onto the capability manifest's `profile` and `conformance_level`.

A Printer that claims a level implements that level and the levels below it. Levels 1 and 2 are the smallest useful implementation, and a Printer that implements 1 to 4 is a complete single-tool printer; [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) shows its three answers.

### The manifest's `profile` and `conformance_level`

The capability manifest carries two further values, defined by the manifest schema. No client changes its behaviour on either; the Cloud returns `conformance_level` with the printer's information (`GET /info`).

| Field | Values | Meaning |
|---|---|---|
| `profile` | `vendor_backend` | The printer firmware, or software on the printer's own controller, implements OPCP itself |
| | `bridge_adapter` | A separate service translates OPCP to a firmware that speaks another protocol, for example a service that runs beside Klipper |
| `conformance_level` | `Core` | The manifest meets the Core minimum of its profile (below), which the schema checks |
| | `Extended`, `Optional` | Declarations without machine-checked content: the schema checks nothing for them, not even the Core minimum |

The Core minimum maps onto the levels like this (the manifest schema checks each column):

| Profile at `Core` | Schema requires in `supported_commands` | Schema requires in `required_status_fields` | Schema also requires |
|---|---|---|---|
| `vendor_backend` | `pushing.pushall`, `info.get_version`, `print.push_status`, `print.pause`, `print.resume`, `print.stop`, `print.gcode_line`, `print.gcode_file`, `print.set_bed_temp`, `print.set_nozzle_temp`, `system.get_access_code` | `command`, `msg`, `gcode_state`, `mc_percent`, `print_error`, `nozzle_temper`, `bed_temper` | — |
| `bridge_adapter` | `pushing.pushall`, `print.push_status`, `print.pause`, `print.resume`, `print.stop`, `print.gcode_line` | — | `bridge_requirements` with `native_transport_ingest`, `normalization`, `capability_mapping`, `canonical_emit`, `status_cache` and `thread_safe_callbacks` all `true` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) explains each) |

The `vendor_backend` minimum is a subset of levels 2 to 4 plus `system.get_access_code` (level 7 in the summary); the `bridge_adapter` minimum is a subset of levels 2 and 3. A Printer chooses `profile` by how it is built, then declares `conformance_level` `Core` as soon as its manifest meets that profile's minimum, so that the schema checks it. `Extended` and `Optional` add nothing a client reads; a Printer MAY use `Extended` once it implements level 5, 6 or 7, and SHOULD meet its profile's Core minimum first, because the schema checks nothing for `Extended`.

For every manifest, whatever its profile and level, the schema also requires `protocol_version` and `schema_version` as three dotted numbers, `profile`, `conformance_level`, `supported_commands`, `required_status_fields` and `supported_features` with at least `lan`, `cloud` and `diff_updates`.

## Minimal conforming Printer: requirements

The table lists what the [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) must do for a Slicer to connect and show live status. It is levels 1 and 2 of the [Implementation guide](implementation-guide.md) as a Slicer sees them on the wire, and each row is required for that. Chapter 4 gives the Printer's three connect-time answers in full; its manifest also lists the level 3 and 4 commands of a complete single-tool printer.

| Behaviour | What happens without it | Defined in |
|---|---|---|
| Be found by discovery, or answer the identity page when added by IP | The Slicer never learns of the Printer | [Discovery](01-discovery.md) |
| Accept the WebSocket upgrade at `/mqtt` on port 8280 with subprotocol `mqtt`, and MQTT 3.1.1 CONNECT with user `orcasonar` and the access code | No session | [LAN connection](02-lan-connection.md) |
| Grant the subscription to `device/{device_id}/report` | Requests are held and never sent | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| Answer `pushing.pushall` with a full `push_status` (`msg` `0`) | The Slicer has no full state | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| Answer `info.get_version` with at least one module, the main firmware named `ota`, a non-empty `sw_ver` on every module and an `sn` on every module other than `ota` and `xm` | Without modules the Slicer has no firmware list; with incomplete modules it re-sends `info.get_version` every 2 s, up to 11 times | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| Publish on the report topic at least every 10 s, whether or not anything changed (a minimal diff will do) | A client treats the Printer as gone after 30 s without a message | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| Report the status fields the registry marks **yes**, with the documented JSON types | Values missing or the rest of a report ignored | [Field registry](04-status-reporting.md#field-registry) |
| Reply to every command, echoing `command` and `sequence_id`, with `result` and `errno` | Clients cannot learn a command's outcome; through the Cloud, a reply without `result` is broadcast to every viewer | [Reply fields](03-message-envelope.md#reply-fields) |

A Slicer connects without an `info.get_capabilities` answer, but level 2 includes it: without it the Slicer sends no filament commands and does not learn the Printer's tools, units and fans ([Command gating](04-status-reporting.md#command-gating), [Topology](06-filament.md#topology)). Levels 3 to 7 add controls, printing, filament, camera and the Cloud; each level's section of the [Implementation guide](implementation-guide.md) ends with the checks that prove it.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: WebSocket upgrade at /mqtt, CONNECT, SUBSCRIBE report
    Printer-->>Slicer: 101, CONNACK 0, SUBACK
    Slicer->>Printer: pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: push_status msg 0 (full snapshot)
    Printer-->>Slicer: get_version reply with ota module
    Note over Slicer: full snapshot plus modules, so the Slicer has a complete state
    loop at least every 10 s
        Printer-->>Slicer: push_status msg 1 (changes only)
    end
    Note over Slicer: 30 s without any message, so the Slicer treats the Printer as gone
```

## Conformance artifacts

The schemas, traces and checklist are published in this specification's repository, `https://github.com/OrcaSlicer/OPCP`. Each path below is relative to the root of that repository.

| Artifact | Path | Kind | Content |
|---|---|---|---|
| Message schema | `orca_printer_comm_v1_1.schema.json` | JSON Schema 2020-12 | One definition per known command and `print.push_status`, selected with `oneOf`; numeric-string `sequence_id`; ack fields `result`, `errno`, `err_code`, `reason`. Unknown fields are allowed everywhere except inside `filament_mapping` entries and the tool entries of `device.extruder.info` |
| Manifest schema | `orca_capability_manifest_v1_1.schema.json` | JSON Schema 2020-12 | Required manifest fields, the command-name pattern, the Core minimum per profile, the `capabilities` block |
| Topology schema | `orca_topology_v1.schema.json` | JSON Schema 2020-12 | `orca.topology.v1`, the hardware that the manifest describes in `capabilities.topology` |
| Filament schema | `orca_filament_v1.schema.json` | JSON Schema 2020-12 | `orca.filament.v1` spool inventory carried in `filament_state` |
| Golden traces (10 files) | `golden/` | JSON Lines | Expected-valid flows |
| Negative traces (9 files) | `negative/` | JSON Lines | Malformed input, refusals and recovery |
| Conformance checklist | `conformance_checklist.md` | Table | A template with one row per part of this specification: sections → check → artifacts → pass/fail → evidence ([step 4](#step-4-fill-in-the-conformance-checklist)) |

### What each trace covers

| Trace | Flow | Key expectation |
|---|---|---|
| `golden/01_connect_initial_sync` | Connect, `pushall`, `get_version`, `get_access_code` over the Cloud | First report is a full snapshot (`msg` `0`) |
| `golden/02_print_lifecycle_pause_resume_cancel` | `gcode_file`, pause, resume, stop, and the cancel's [status checkpoint](09-cloud-printer.md#job-and-connection-state) | `gcode_state` walks `PREPARE`, `RUNNING`, `PAUSE`, then `FAILED` with `print_error` `0x0300400C` for the cancel; the checkpoint carries `job.state` `cancelled`, and the Cloud derives `job.cancelled` |
| `golden/03_filament_change` | `ams_change_filament` into tool 1 of a two-tool Printer | `ams_status` and the loading bits of `device.extruder.state` while the change runs; the tool's `star`, then its `snow`, name the slot |
| `golden/04_camera_control` | `ipcam_timelapse`, `xcam_control_set` | Status reflects the settings and lists stream URLs |
| `golden/05_upgrade_flow` | An offered firmware update, `upgrade.upgrade_confirm` | `upgrade_state` from the offer through `DOWNLOADING` and `FLASHING` to `UPGRADE_SUCCESS`, then the new `sw_ver` in `info.get_version` |
| `golden/06_filament_slots` | The manifest's units, then `ams_filament_setting` | A 6-slot unit in the manifest and in `ams`; slots addressed by `ams_id` and `slot_id`; one `vir_slot` entry per tool; the whole slot group, `filament_state` included |
| `golden/07_filament_mapping` | Mapped and unmapped `gcode_file` | `extruder_id` names the tool for a slot that reaches two; every entry checked and the map applied before the start; never echoed in status |
| `golden/08_console_stream` | [Console stream](09-cloud-printer.md#console-stream) from the Cloud's `pushing.awake` to its `pushing.hibernate` | The backlog right after the `awake` echo, then new lines with consecutive `n`; the Cloud's `pushing.pushall` answered with a full report; nothing after the Cloud's `hibernate` |
| `golden/09_slot_group` | A unit unplugged, then a spool holder edited | Every report of the group carries `ams`, `vir_slot`, `structure_hash` and `filament_state` whole; the receiver replaces each key, so the box keys of `ams` are gone; slot controls held until the manifest for the new `structure_hash` arrives |
| `golden/10_motion_controls` | `home`, `xyz_ctrl` jog and move to a position, `set_extrusion_length`, `set_fan`, `motors_off`, and `emergency_stop` from the Cloud | `home_state` from `homing` to `idle` and `homed_axes` from `""` to `xyz`; no axis homed after `motors_off` |
| `negative/01_malformed_sequence_id` | Integer `sequence_id` | Schema rejects the request; reply `errno` `-19` |
| `negative/02_unsupported_command` | Unknown command | Reply `errno` `-19`, `"unsupported command"`, not retried |
| `negative/03_stale_diff_recovery` | Diff with no base | Client requests `pushall`; base reset by `msg` `0` |
| `negative/04_auth_failure` | Cloud connector rejections | Classification of each answer; pairing cleared only after the definitive window |
| `negative/05_reconnect_storm` | Lost connection | Exponential backoff capped at 32 s, as on the Cloud leg ([Reconnection](09-cloud-printer.md#reconnection)) |
| `negative/06_filament_mapping_errors` | Mapping refusals and ambiguous starts | No start on refusal; retryable vs non-retryable errors |
| `negative/07_console_stream` | Bad and irregular [`event.console.output`](05-commands.md#eventconsoleoutput) | Schema rejects over 50 lines, over 512 characters, a line break and an unknown `level`; a gap in `n` is shown, not an error; a new `run` starts a new epoch; a message without `run` is rejected; a schema-valid batch sent after the Cloud's `pushing.hibernate` breaks the Printer's rule; the Cloud still relays it as telemetry |
| `negative/08_slot_tool_reach` | Mappings and loads naming a tool a slot cannot reach, or none for a slot that reaches two | Refused with `errno` `-19`, nothing starts or moves; a load without `ams_id` and `extruder_id` fails the schema; a load to another tool of the unit's `feeds` is accepted |
| `negative/09_more_than_15_tools` | A Printer with 16 tools | The manifest lists every tool and status reports tool 0 alone; any other tool in a mapping, a load or `set_nozzle_temp`, every `select_extruder`, and a mapping entry whose slot cannot reach tool 0, named tool or not, refused with `-19`; an absent `extruder_index` means tool 0; a unit behind a switch leaves `tool_now` out while it feeds another tool, and a client still offers its lanes that reach tool 0 |

### Trace record format

Each line of a trace file is one JSON object:

| Field | Type | Required | Description |
|---|---|---|---|
| `trace_id` | string | yes | Flow name, identical on every line of a file |
| `step` | integer | yes | Order within the flow, from 1 |
| `direction` | string | yes | `client_to_printer`, `printer_to_client`, or `client_internal` for a step with no wire message (an implementation-internal decision or a non-MQTT exchange) |
| `tunnel` | string | yes | `lan` or `cloud` |
| `expectation` | string | golden traces | Human-readable description of the step |
| `expected_result` | string | negative traces | Short label of the required outcome, such as `reject_schema`, `error_response`, `request_full_snapshot`, `transient` |
| `message` | object | yes | The OPCP message exactly as on the wire. For `client_internal` steps, a description object (`http`, `retry_delay_ms`, `internal`, `cloud_pairing`) that is not an OPCP message |
| `t_utc` | integer | no | Unix milliseconds. Appears on some records of status reports, beside `message` rather than inside it; a reader of trace files must tolerate it |

```text
{"trace_id":"golden_print_lifecycle","step":5,"direction":"client_to_printer","tunnel":"lan","expectation":"pause request","message":{"print":{"command":"pause","sequence_id":"21002"}}}
{"trace_id":"golden_print_lifecycle","step":6,"direction":"printer_to_client","tunnel":"lan","expectation":"pause ack","message":{"print":{"command":"pause","sequence_id":"21002","result":"success","errno":0}}}
{"trace_id":"neg_stale_diff_recovery","step":1,"direction":"printer_to_client","tunnel":"lan","expected_result":"diff_rejected_no_base","message":{"print":{"command":"push_status","sequence_id":"35001","msg":1,"mc_percent":44}}}
```

Reading the example: step 5 is the Slicer's request as published on `device/{device_id}/request`; step 6 is the Printer's reply on the report topic, echoing `command` and `sequence_id` and adding `result` and `errno`. The negative record is a diff that arrives before any full snapshot; its label says the client must reject it, and the next step of that trace is the client's `pushing.pushall`.

### Limits of the artifacts

- The traces are examples of correct and incorrect exchanges. They are not scripts that drive a Printer: no published tool replays them against an implementation and checks the answers.
- The message schema describes requests. Replies are validated only partly: a reply to a command whose request has required fields (for example the `print.gcode_file` reply, which has no `param`) does not validate. Check replies for `command`, `sequence_id`, `result`, `errno` and `reason` only.
- The message schema has no definition for `info.get_capabilities`, `system.get_settings`, `system.set_update_policy`, `info.get_macros` or `info.get_print_history` (the Schema column of the [command summary](05-commands.md#summary)), so it rejects the Slicer's own `info.get_capabilities` request and a Printer's replies to these commands. Validate the manifest with the manifest schema, and validate the other messages by hand against their chapters. The file routes are HTTP, not messages, and no schema covers them ([One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses)).
- The schemas check the shape of the slot group, the topology and a filament map, not whether they agree: that every unit in `ams.ams[]` has a manifest entry with its `ams_id`, that `lane_feeds` has one entry per lane, that ids are unique, that `structure_hash` is the hash of its block, or that a slot reaches the tool an entry names. Check these against [Filament system](06-filament.md).

## Validating an implementation

The steps go from offline checks to a live session with the Printer, and end with the conformance checklist.

### Step 1: Validate the manifest and your messages

Use any JSON Schema 2020-12 validator. The script below, which needs Python's `jsonschema` package 4.0 or later, reads records in the trace format, so the same file can hold captured traffic and hand-written cases:

```python
import json, sys
from jsonschema import Draft202012Validator

msg = Draft202012Validator(json.load(open("orca_printer_comm_v1_1.schema.json")))
man = Draft202012Validator(json.load(open("orca_capability_manifest_v1_1.schema.json")))

for err in man.iter_errors(json.load(open("my_manifest.json"))):
    print("manifest:", err.json_path, err.message)

for n, line in enumerate(open(sys.argv[1]), 1):
    rec = json.loads(line)
    if rec["direction"] == "client_internal":
        continue
    body = next(iter(rec["message"].values()))
    if isinstance(body, dict) and "result" in body:
        continue  # replies: check command, sequence_id, result, errno by hand
    for err in msg.iter_errors(rec["message"]):
        print(f"line {n}:", err.json_path, err.message)
```

Every `push_status` you emit, your manifest, and every canonical request you accept that the schema defines SHOULD validate. The schemas are a machine-readable aid published with this specification; the text is normative, and where a schema and the text differ, the text wins.

### Step 2: Capture real traffic

Record what your Printer publishes during the flows of the golden traces (connect, a print with pause, resume and stop, and the flows of any level above 4 you implement), write it in the trace format, and run [step 1](#step-1-validate-the-manifest-and-your-messages) on it. Compare the order and content of your replies and reports with the golden traces, and the error replies with the negative traces.

### Step 3: Probe the WebSocket endpoint

The Slicer reaches a Printer only through `/mqtt` on port 8280, so check that path first. This script connects there with the Slicer's user name and subprotocol, sends the Slicer's connect sequence, validates the `push_status`, `get_version` and manifest answers with the schemas, and reports the longest silence on the report topic in 40 s (the liveness rule asks for at most 10 s). It needs Python with `paho-mqtt` 2.0 or later and `jsonschema` 4.0 or later; run it from the root of this specification's repository, or copy the two schema files next to it:

```python
import json, sys, time
import paho.mqtt.client as mqtt
from jsonschema import Draft202012Validator

host, port, device_id, code = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
msg = Draft202012Validator(json.load(open("orca_printer_comm_v1_1.schema.json")))
man = Draft202012Validator(json.load(open("orca_capability_manifest_v1_1.schema.json")))
report, request = f"device/{device_id}/report", f"device/{device_id}/request"
seen = [time.monotonic()]

def on_message(client, userdata, m):
    seen.append(time.monotonic())
    body = json.loads(m.payload)
    inner = next(iter(body.values()))
    if inner.get("command") == "get_capabilities":
        errors = list(man.iter_errors(inner))
    elif inner.get("command") in ("push_status", "get_version"):
        errors = list(msg.iter_errors(body))
    else:
        errors = []
    print(inner.get("command"), inner.get("sequence_id"), "ok" if not errors else [e.message for e in errors])

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"opcp-check-{device_id}",
                protocol=mqtt.MQTTv311, transport="websockets")
c.ws_set_options(path="/mqtt")
c.username_pw_set("orcasonar", code)
c.on_connect = lambda c, u, f, rc, p=None: c.subscribe(report, qos=0)
c.on_subscribe = lambda c, u, mid, rcs, p=None: [c.publish(request, json.dumps(m), qos=0) for m in (
    {"pushing": {"command": "pushall", "sequence_id": "20002", "version": 1, "push_target": 1}},
    {"info": {"command": "get_version", "sequence_id": "20003"}},
    {"info": {"command": "get_capabilities", "sequence_id": "20004"}})]
c.on_message = on_message
c.connect(host, port, keepalive=60)
c.loop_start(); time.sleep(40); c.loop_stop(); c.disconnect()
seen.append(time.monotonic())
print("longest silence on the report topic: %.1f s" % max(b - a for a, b in zip(seen, seen[1:])))
```

```sh
python3 opcp_ws_check.py 192.0.2.10 8280 printer-0a1b2c3d4e <access-code>
```

Unlike the Slicer, the script uses its own client id and subscribes at QoS 0, so it does not show how the Printer treats a QoS 1 subscription that is never acknowledged ([Topics and QoS](02-lan-connection.md#topics-and-qos)). Against a conforming Printer it prints one `ok` line for each of the three answers and a longest silence of at most 10 s.

### Test tools outside this specification

A protocol test tool, a simulator of a complete Printer and a stand-in for the Cloud's connector routes are part of OrcaSonar, `https://github.com/OrcaSlicer/OrcaSonar`. Their READMEs say how to use them against a Printer of your own.

### Step 4: Fill in the conformance checklist

The checklist is a template with one row per part of this specification. A row names the sections it covers, what to check, and the artifacts that exercise it: the schemas and traces, or the implementation's own tests where no published artifact covers the row. Mark each row of a level you implement as pass or fail and note your evidence: a capture, a test run, or the output of one of the steps above. A row of a level you do not implement is not applicable.

The checklist records the outcome. What to build is in the implementation checklist that closes each chapter.

## Implementation checklist

**Security** ([Security](11-security.md))

- [ ] Refuse a CONNECT with a wrong access code, with return code `5`; limit failed attempts per source.
- [ ] Generate a random access code on first start, show it to the owner, replace it on factory reset.
- [ ] Clients may only publish on `device/{device_id}/request` and only subscribe to the report topic (and to the capability topic, if you publish one).
- [ ] Refuse cross-origin WebSocket upgrades at `/mqtt` and unknown `Host` values on HTTP endpoints that change state or return private data, whether or not the request carries an `Origin`.
- [ ] Serve plain `ws://`; if you also offer `wss://`, present a certificate valid for the address the user enters.
- [ ] Use HTTPS and `wss://` to the Cloud with certificate verification; store the connector token readable only by your service.
- [ ] Put `result` in every reply and never in a report.
- [ ] Never log or publish credentials; omit URLs that carry them.
- [ ] Back off with jitter (32 s cap) and honour `Retry-After` on the Cloud leg; bound command queues on the LAN.
- [ ] Confine every path to a root, refuse control characters in anything that becomes G-code, cap sizes.

**Versioning and extensions** ([Versioning and extensions](12-versioning.md))

- [ ] Send `protocol_version` `"1.1.0"`, `schema_version`, `profile` and `conformance_level` in the manifest only; add no top-level keys to messages.
- [ ] Ignore unknown fields and top-level keys; answer unknown commands in a known namespace with `errno` `-19`, `"unsupported command"`.
- [ ] Never change the type or meaning of a canonical field; use `null` for unknown capability flags.
- [ ] If you send `capabilities.protocol`, give it the same commands and features as the top level.
- [ ] Put vendor fields under `ext.{vendor}`, name vendor commands `{namespace}.{vendor}_{name}` and vendor flags `support_{vendor}_{feature}`.

**Conformance and testing**

- [ ] Implement everything the [Implementation guide](implementation-guide.md) lists for the levels you claim. Declare `profile` by how the Printer is built and `conformance_level` `Core` once the manifest meets that profile's Core minimum.
- [ ] Meet every row of the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table.
- [ ] Validate your manifest, reports and accepted requests with the schemas.
- [ ] Capture your traffic for the golden flows and compare it with the traces.
- [ ] Probe `/mqtt` with the [step 3](#step-3-probe-the-websocket-endpoint) script.
- [ ] Check the full flow with a Slicer and record the evidence in the conformance checklist.
