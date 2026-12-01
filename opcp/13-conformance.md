# Conformance and testing

Part of the [Orca Printing Communication Protocol](README.md) specification.

The existing schemas, traces and test tool described in this chapter validate the legacy error representation, not the replacement in [Error identifiers](14-error-identifiers.md). They cannot establish conformance to that replacement.

This part defines what a Printer has to do to claim OPCP conformance and the smallest set of behaviours that makes OrcaSlicer's device view work. It says where the published artifacts are (schemas, traces, the test tool, the simulator) and how to test an implementation with them, step by step. Use it to plan an implementation and to check it before release.

## In brief

- Pick the levels you implement. The [Implementation guide](implementation-guide.md) lists everything each level needs; [Profiles and levels](#profiles-and-levels) maps the levels onto the manifest.
- In the capability manifest, declare `profile` by how the Printer is built and `conformance_level` `Core` once the manifest meets that profile's Core minimum ([The manifest's `profile` and `conformance_level`](#the-manifests-profile-and-conformance_level)).
- Meet every row of the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table first: it is what makes OrcaSlicer's device view work.
- Fetch the schemas, golden and negative traces and conformance checklist from this specification's repository, and the test tool under `tools/opcp_protocol_test/`, the simulator under `sim/` and the fake Cloud gateway under `cmd/fleet-sim/fakegw/` from the OrcaSonar repository ([Conformance artifacts](#conformance-artifacts)).
- Test in the order of [Validating an implementation](#validating-an-implementation): the schemas, your captured traffic, the `/mqtt` probe script, `opcp-test` (TCP MQTT only), the simulator, the Cloud leg, OrcaSlicer itself, and finally the conformance checklist.
- When something goes wrong in OrcaSlicer, look the symptom up in [Troubleshooting](#troubleshooting).
- The [Implementation checklist](#implementation-checklist) also holds the checklist items of [Security](11-security.md) and [Versioning and extensions](12-versioning.md).

## Profiles and levels

This specification has one level vocabulary: the seven implementation levels of the [overview](README.md#what-a-printer-has-to-implement) (1 Visible, 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera, 7 Cloud). The [Implementation guide](implementation-guide.md) lists, level by level, what a Printer listens on, answers, reports and declares, and the Level column of the [command summary](05-commands.md#summary) agrees with it. This section maps the levels onto the capability manifest's `profile` and `conformance_level`.

A Printer that claims a level implements that level and the levels below it. Levels 1 and 2 are the smallest useful implementation, and a Printer that implements 1 to 4 is a complete single-tool printer; [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) shows its three answers.

### The manifest's `profile` and `conformance_level`

The capability manifest carries two further values, defined by the manifest schema and the reference implementation. No client changes its behaviour on either; the Cloud shows `conformance_level` in its printer information.

| Field | Values | Meaning |
|---|---|---|
| `profile` | `vendor_backend` | The printer firmware, or software on the printer's own controller, implements OPCP itself |
| | `bridge_adapter` | A separate service translates OPCP to a firmware that speaks another protocol; OrcaSonar for Klipper is one |
| `conformance_level` | `Core` | The manifest meets the Core minimum of its profile (below), which the schema checks |
| | `Extended`, `Optional` | Declarations without machine-checked content: the schema checks nothing for them, not even the Core minimum |

The Core minimum maps onto the levels like this (the manifest schema checks each column):

| Profile at `Core` | Schema requires in `supported_commands` | Schema requires in `required_status_fields` | Schema also requires |
|---|---|---|---|
| `vendor_backend` | `pushing.pushall`, `info.get_version`, `print.push_status`, `print.pause`, `print.resume`, `print.stop`, `print.gcode_line`, `print.gcode_file`, `print.set_bed_temp`, `print.set_nozzle_temp`, `system.get_access_code` | `command`, `msg`, `gcode_state`, `mc_percent`, `print_error`, `nozzle_temper`, `bed_temper` | — |
| `bridge_adapter` | `pushing.pushall`, `print.push_status`, `print.pause`, `print.resume`, `print.stop`, `print.gcode_line` | — | `bridge_requirements` with `native_transport_ingest`, `normalization`, `capability_mapping`, `canonical_emit`, `status_cache` and `thread_safe_callbacks` all `true` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) explains each) |

The `vendor_backend` minimum is a subset of levels 2 to 4 plus `system.get_access_code` (level 7 in the summary); the `bridge_adapter` minimum is a subset of levels 2 and 3. A Printer chooses `profile` by how it is built, then declares `conformance_level` `Core` as soon as its manifest meets that profile's minimum, so that the schema checks it. `Extended` and `Optional` add nothing a client reads; a Printer MAY use `Extended` once it implements level 5, 6 or 7, and SHOULD meet its profile's Core minimum first, because the schema checks nothing for `Extended`.

For every manifest, whatever its profile and level, the schema also requires `protocol_version` and `schema_version` as three dotted numbers, `profile`, `conformance_level`, `supported_commands`, `required_status_fields` and `supported_features` with at least `lan`, `cloud` and `diff_updates`.

> **Reference implementation.** OrcaSonar declares `profile` `bridge_adapter` and `conformance_level` `Core`, with `protocol_version` and `schema_version` `"1.1.0"`, while implementing levels 1 to 7; its manifest validates against the manifest schema.

## Minimal conforming Printer: requirements

The table lists what the [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) must do for OrcaSlicer's device view to be usable: the printer connects and shows live status. It is levels 1 and 2 of the [Implementation guide](implementation-guide.md) as the Slicer experiences them, and each row is required for that. Chapter 4 gives the Printer's three connect-time answers in full; its manifest also lists the level 3 and 4 commands of a complete single-tool printer.

| Behaviour | What the Slicer does without it | Defined in |
|---|---|---|
| Be found by discovery, or answer the identity page when added by IP | The printer never appears | [Discovery](01-discovery.md) |
| Accept the WebSocket upgrade at `/mqtt` on port 8280 with subprotocol `mqtt`, and MQTT 3.1.1 CONNECT with user `orcasonar` and the access code | Connection never completes | [LAN connection](02-lan-connection.md) |
| Grant the subscription to `device/{device_id}/report` | Requests are held and never sent | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| Answer `pushing.pushall` with a full `push_status` (`msg` `0`) | The status panel stays empty and its controls stay disabled | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| Answer `info.get_version` with at least one module, the main firmware named `ota`, a non-empty `sw_ver` on every module and an `sn` on every module other than `ota` and `xm` | Without modules the status panel stays empty; with incomplete modules the Slicer re-sends `info.get_version` every 2 s, up to 11 times | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| Publish on the report topic at least every 10 s, whether or not anything changed (a minimal diff will do) | After 30 s of silence the printer is shown as disconnected until its next message | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| Report the status fields the registry marks **yes**, with the documented JSON types | Values missing or the rest of a report ignored | [Field registry](04-status-reporting.md#field-registry) |
| Reply to every command, echoing `command` and `sequence_id`, with `result` and `errno` | Clients cannot learn a command's outcome; through the Cloud, a reply without `result` is broadcast to every viewer | [Reply fields](03-message-envelope.md#reply-fields) |

The device view also works without an `info.get_capabilities` answer, but level 2 includes it: without it the filament features stay refused and the nozzle diameter stays unknown. Levels 3 to 7 add controls, printing, filament, camera and the Cloud; each level's section of the [Implementation guide](implementation-guide.md) ends with the checks that prove it.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: WebSocket upgrade at /mqtt, CONNECT, SUBSCRIBE report
    Printer-->>Slicer: 101, CONNACK 0, SUBACK
    Slicer->>Printer: pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: push_status msg 0 (full snapshot)
    Printer-->>Slicer: get_version reply with ota module
    Note over Slicer: full snapshot plus modules, so the status panel is enabled
    loop at least every 10 s
        Printer-->>Slicer: push_status msg 1 (changes only)
    end
    Note over Slicer: 30 s without any message, so the printer is shown disconnected
```

> **Reference implementation.** OrcaSonar misses one row: its `info.get_version` modules carry no `sn` ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)).

## Conformance artifacts

The schemas, traces and checklist are published in this specification's repository, `https://github.com/OrcaSlicer/OPCP`. The test tool, simulator and fake Cloud gateway are part of OrcaSonar, `https://github.com/OrcaSlicer/OrcaSonar`. Each path below is relative to the root of the repository that holds the artifact.

| Artifact | Path | Kind | Content |
|---|---|---|---|
| Message schema | `orca_printer_comm_v1_1.schema.json` | JSON Schema 2020-12 | One definition per known command and `print.push_status`, selected with `oneOf`; numeric-string `sequence_id`; ack fields `result`, `errno`, `err_code`, `reason`. Unknown fields are allowed everywhere except inside `filament_mapping` entries |
| Manifest schema | `orca_capability_manifest_v1_1.schema.json` | JSON Schema 2020-12 | Required manifest fields, the command-name pattern, the Core minimum per profile, the `capabilities` block |
| Topology schema | `orca_topology_v1.schema.json` | JSON Schema 2020-12 | `orca.topology.v1` structure (manifest) and state (reports) |
| Filament schema | `orca_filament_v1.schema.json` | JSON Schema 2020-12 | `orca.filament.v1` spool inventory carried in `filament_state` |
| Golden traces (8 files) | `golden/` | JSON Lines | Expected-valid flows |
| Negative traces (7 files) | `negative/` | JSON Lines | Malformed input, refusals and recovery |
| Conformance checklist | `conformance_checklist.md` | Table | A template with one row per part of this specification: sections → check → artifacts → pass/fail → evidence ([step 8](#step-8-fill-in-the-conformance-checklist)) |
| Protocol test tool | `tools/opcp_protocol_test/` | Python | `opcp-test` ([step 4](#step-4-run-the-live-protocol-test)) |
| Simulator | `sim/` | Docker | The reference Printer on simulated Klipper ([step 5](#step-5-compare-with-the-reference-simulator)) |
| Fake Cloud gateway | `cmd/fleet-sim/fakegw/` | Go | A stand-in for the Cloud's connector routes ([step 6](#step-6-test-the-cloud-leg)) |

### What each trace covers

| Trace | Flow | Key expectation |
|---|---|---|
| `golden/01_connect_initial_sync` | Connect, `pushall`, `get_version`, `get_access_code` over the Cloud | First report is a full snapshot (`msg` `0`) |
| `golden/02_print_lifecycle_pause_resume_cancel` | `gcode_file`, pause, resume, stop | `gcode_state` walks `PREPARE`, `RUNNING`, `PAUSE`, then `FAILED` with `print_error` `0` for the cancel |
| `golden/03_filament_change` | `ams_change_filament` | Target tray reported, then change complete |
| `golden/04_camera_control` | `ipcam_timelapse`, `xcam_control_set` | Status reflects the settings and lists stream URLs |
| `golden/05_upgrade_flow` | An offered firmware update, `upgrade.upgrade_confirm` | `upgrade_state` from the offer through `DOWNLOADING` and `FLASHING` to `UPGRADE_SUCCESS`, then the new `sw_ver` in `info.get_version` |
| `golden/06_filament_slots` | `ams_filament_setting` | One virtual tray per tool; box trays; `filament_state` |
| `golden/07_filament_mapping` | Mapped and unmapped `gcode_file` | Mapping committed before start; never echoed in status |
| `golden/08_console_stream` | [Console stream](09-cloud-printer.md#console-stream) from the Cloud's `pushing.awake` to its `pushing.hibernate` | The backlog right after the `awake` echo, then new lines with consecutive `n`; the Cloud's `pushing.pushall` answered with a full report; nothing after the Cloud's `hibernate` |
| `negative/01_malformed_sequence_id` | Integer `sequence_id` | Schema rejects the request; reply `errno` `-19` |
| `negative/02_unsupported_command` | Unknown command | Reply `errno` `-19`, `"unsupported command"`, not retried |
| `negative/03_stale_diff_recovery` | Diff with no base | Client requests `pushall`; base reset by `msg` `0` |
| `negative/04_auth_failure` | Cloud connector rejections | Classification of each answer; pairing cleared only after the definitive window |
| `negative/05_reconnect_storm` | Lost connection | Exponential backoff capped at 32 s, as on the Cloud leg ([Reconnection](09-cloud-printer.md#reconnection)); the Slicer's own LAN retries cap at 30 s ([Reconnection and backoff](02-lan-connection.md#reconnection-and-backoff)) |
| `negative/06_filament_mapping_errors` | Mapping refusals and ambiguous starts | No start on refusal; retryable vs non-retryable errors |
| `negative/07_console_stream` | Bad and irregular [`event.console.output`](05-commands.md#eventconsoleoutput) | Schema rejects over 50 lines, over 512 characters, a line break and an unknown `level`; a gap in `n` is shown, not an error; a new `run` starts a new epoch; a message without `run` is rejected; a schema-valid batch sent after the Cloud's `pushing.hibernate` breaks the Printer's rule; the Cloud still relays it as telemetry |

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
| `t_utc` | integer | no | Unix milliseconds. Appears only on two records of `golden/06_filament_slots`, beside `message` rather than inside it; a reader of trace files must tolerate it |

```text
{"trace_id":"golden_print_lifecycle","step":5,"direction":"client_to_printer","tunnel":"lan","expectation":"pause request","message":{"print":{"command":"pause","sequence_id":"21002"}}}
{"trace_id":"golden_print_lifecycle","step":6,"direction":"printer_to_client","tunnel":"lan","expectation":"pause ack","message":{"print":{"command":"pause","sequence_id":"21002","result":"success","errno":0}}}
{"trace_id":"neg_stale_diff_recovery","step":1,"direction":"printer_to_client","tunnel":"lan","expected_result":"diff_rejected_no_base","message":{"print":{"command":"push_status","sequence_id":"35001","msg":1,"mc_percent":44}}}
```

Reading the example: step 5 is the Slicer's request as published on `device/{device_id}/request`; step 6 is the Printer's reply on the report topic, echoing `command` and `sequence_id` and adding `result` and `errno`. The negative record is a diff that arrives before any full snapshot; its label says the client must reject it, and the next step of that trace is the client's `pushing.pushall`.

### Limits of the artifacts

- The traces are examples of correct and incorrect exchanges. They are not scripts that drive a Printer: no published tool replays them against an implementation and checks the answers.
- The message schema describes requests. Replies are validated only partly: a reply to a command whose request has required fields (for example the `print.gcode_file` reply, which has no `param`) does not validate. Check replies for `command`, `sequence_id`, `result`, `errno` and `reason` only.
- The message schema has no definition for `info.get_capabilities`, the `files.*` commands, `timelapse.wake`, `system.get_settings`, `system.set_settings` or `system.set_update_policy` (the Schema column of the [command summary](05-commands.md#summary)), so it rejects the Slicer's own `info.get_capabilities` request and the reference Printer's replies to these commands. Validate the manifest with the manifest schema, and validate the other messages by hand against their chapters.

## Validating an implementation

The steps go from offline checks to the real Slicer.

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

Every `push_status` you emit, your manifest, and every canonical request you accept that the schema defines SHOULD validate. The schemas are a machine-readable aid published with the reference implementation; this specification is normative, and where a schema and the text differ, the text wins.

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

Unlike the Slicer, the script uses its own client id and subscribes at QoS 0, so it does not show how the Printer treats a QoS 1 subscription that is never acknowledged ([Topics and QoS](02-lan-connection.md#topics-and-qos)). Against the reference simulator it prints one `ok` line for each of the three answers and a longest silence of about 2 s, the interval at which an idle OrcaSonar printer publishes an empty diff.

### Step 4: Run the live protocol test

The OPCP protocol test tool (`opcp-test`, in `tools/opcp_protocol_test`) connects as an MQTT client, sends commands and checks the answers. It speaks only plain TCP MQTT:

- `--target orcasonar`: plain MQTT, default port 2026, user `orcasonar`.
- By default the tool expects MQTT over TLS on port 8883, which an OPCP Printer does not serve, so every run passes `--target orcasonar`.

It has no WebSocket mode, so it can test only a Printer that also exposes a plain TCP MQTT listener, with the same user name, access code and topics as `/mqtt` ([L-SONAR-16](appendix-c-known-limitations.md#l-sonar-16)). For a Printer that serves only `/mqtt`, [step 3](#step-3-probe-the-websocket-endpoint) is the live check.

The tool needs Python 3.9 or later and either uv or pip. From the tool's directory:

```sh
uv sync     # or: python3 -m venv .venv && .venv/bin/pip install -e .   (then run .venv/bin/opcp-test)
uv run opcp-test --target orcasonar --ip 192.0.2.10 --port 2026 --code <access-code> --serial {device_id} connect
uv run opcp-test --target orcasonar --ip 192.0.2.10 --port 2026 --code <access-code> --serial {device_id} status
uv run opcp-test --target orcasonar --ip 192.0.2.10 --port 2026 --code <access-code> --serial {device_id} cmd version --json
uv run opcp-test --target orcasonar --ip 192.0.2.10 --code <access-code> --serial {device_id} test
uv run opcp-test conformance
```

Install with `pip install -e .`, not from `requirements.txt`, which lacks Pillow and leaves the tool unable to start. On a Python newer than 3.14, `uv sync` builds `rpds-py` from source and needs a Rust toolchain; `uv sync --python 3.14` avoids that.

| Command | Checks |
|---|---|
| `connect` | CONNECT with user `orcasonar` and the code, and the report subscription |
| `status` | Live display of parsed `push_status` reports; sends `pushing.pushall` |
| `cmd NAME` | One command and its reply. `NAME` is one of `pushall`, `version` (or `get_version`), `light_on`, `light_off`, `home`, `center`, `stop_buzzer`, `get_access_code`, `calibration`, `idle_ignore`, `ignore_error`, `consistency_confirm`. Several of these change the printer's state |
| `test` | Connection; subscription; a report within 5 s of `pushall`; a `get_version` reply with an `ota` module; an answer to `print.extrusion_cali_get` (a `fail` with a `reason` passes); `sequence_id` echo; parsing of status, temperatures, filament, camera and `xcam` fields; schema validity of the tool's own requests; the offline trace checks of `conformance`. It always connects to port 2026 for `--target orcasonar` and ignores `--port`. Exits non-zero on any failure, which with the published traces includes the `golden/07_filament_mapping` failure described for `conformance`, so judge a run by its individual results |
| `conformance` | Offline: validates the published traces with the schema. It checks the artifacts and your toolchain, not your Printer. It reports `golden/07_filament_mapping` as failed, because it validates that trace's `client_internal` steps as messages, and exits `1` |

Pass `--serial` with your device id. Without it the tool subscribes to every topic (`#`) and learns the id from the first message, which a broker that enforces topic permissions may refuse; OrcaSonar's broker grants it.

The option `--envelope`, placed before the command name, adds the top-level keys `_protocol_version` and `_schema_version` to every request that `status`, `interactive` and `cmd` send. Use it to check that your Printer ignores unknown top-level keys.

### Step 5: Compare with the reference simulator

The simulator runs real Klipper on a simulated micro-controller with OrcaSonar attached, in Docker, so you can watch the reference Printer answer the same requests. From the root of the OrcaSonar source tree:

```sh
./sim/build_orca_sim.sh --run          # build the image and start the container
./sim/build_orca_sim.sh --smoke        # build, start and run the acceptance suite
./sim/build_orca_sim.sh --logs         # follow the container logs
./sim/build_orca_sim.sh --stop         # remove the container and its data volume
docker compose -f sim/docker-compose.yml up -d --build   # the same image with Compose
```

| Host port | Service |
|---|---|
| 2026 | MQTT over TCP (use with `opcp-test`) |
| 8280 | HTTP: `/mqtt` for the Slicer, identity pages, `/healthz`, `/files/thumbnail`, the Moonraker-compatible API |
| 7125 | Moonraker-compatible API |
| 80 | Mainsail, with `/server/` proxied to port 7125: this is where the Slicer's free-space check and upload arrive. Published by the build script, not by Compose |

These are the default image's host ports. Other image variants publish them with an offset. Under OrbStack the build script publishes no ports; the container's ports are reached at `orca-klipper-sim.orb.local` instead, so use that name wherever the commands here say `localhost` or `127.0.0.1`. The access code is fixed and documented in the simulator's README; the user name is `orcasonar`. Read the device id from the identity page:

```sh
curl -s http://localhost:8280/
```

```text
OrcaSonar running
device_id=orcasonar-0a1b2c3d4e
mqtt=127.0.0.1:2026
```

Run the same `opcp-test` commands against the simulator (`--ip 127.0.0.1 --port 2026`) and against your Printer, and compare the replies and reports. Multicast discovery does not reach a Docker container, so add the simulator to OrcaSlicer by address (`127.0.0.1`).

### Step 6: Test the Cloud leg

OrcaSonar's sources include a stand-in for the Cloud's connector routes. Building it needs a Go toolchain, and the binaries carry the `fleetsim` build tag:

```sh
make fleet-sim
bin/fleet-sim-fakegw --addr 127.0.0.1:18787
```

- It serves the MQTT session, status and capability routes and the camera socket, and accepts any well-formed connector token.
- It injects failures (error codes with `Retry-After`, latency, dropped connections) through `POST /_fakegw/faults` and `POST /_fakegw/drop`.
- It does not implement registration, verification or unpairing.

Version 1.1 names no test Cloud for vendors, so registration, verification, unpairing and self-deauth can be tested only against the production Cloud with an account of your own, within its limits of 100 printers and 20 live pairing codes. The Cloud's web dashboard drives every Cloud flow a Printer serves ([Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer)).

### Step 7: Connect OrcaSlicer

Add the Printer by IP (Windows and Linux) or let discovery find it, select it on the device page, and walk through the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table: status shown, controls enabled, no disconnects while idle, pause, resume and stop working on a print. Test with and without signing in to the Cloud in OrcaSlicer: only a signed-in Slicer probes a silent printer ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)). Through the Cloud, today's OrcaSlicer shows status, sends commands and plays the camera, but it cannot print or browse files ([Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer)).

### Step 8: Fill in the conformance checklist

The checklist is a template with one row per part of this specification. A row names the sections it covers, what to check, and the schemas, traces and reference tests that exercise it. Mark each row of a level you implement as pass or fail and note your evidence: a capture, a test run, or the output of one of the steps above. A row of a level you do not implement is not applicable. The checklist's second table applies to the reference implementation only.

The checklist records the outcome. What to build is in the implementation checklist that closes each chapter.

## Troubleshooting

| Symptom in OrcaSlicer | Likely cause |
|---|---|
| "Incorrect password", and the stored access code is cleared | CONNACK return code `5`: the code does not match |
| "Connect … failed! [SN:…, code=4]" | CONNACK return code `4` |
| The printer stays "connecting" and never comes up | The upgrade response lacks `Sec-WebSocket-Protocol: mqtt`, no CONNACK arrives within 10 s, or the CONNACK is not at the start of the first WebSocket message |
| Connected, but the status panel stays empty and its controls disabled | No full `push_status` (`msg` `0`) after `pushing.pushall`, or no module list in the `info.get_version` reply |
| The Printer receives `info.get_version` every 2 s, up to 11 times in a row | A module has an empty `sw_ver`, or a module other than `ota` and `xm` has no `sn` |
| The *Device* tab shows "Please set up your printer connection to view the device." | The preset's vendor is not one that OrcaSlicer assigns to another agent, and the preference *Use printer agents instead of print hosts* is off ([L-SLICER-20](appendix-c-known-limitations.md#l-slicer-20)) |
| *Send* is disabled: "The selected printer (…) is incompatible with the print file configuration" | The Printer's `model_id` is absent or differs from the active printer preset's ([L-SLICER-19](appendix-c-known-limitations.md#l-slicer-19)) |
| *Send* is disabled: "Not all filaments used in slicing are mapped to the printer." | Every filament slot the Printer reports is empty, so the sliced filament has no slot to map to; set a slot's filament first ([Filament system](06-filament.md)) |
| The printer flips to disconnected roughly every 30 s while idle | No message on the report topic for 30 s; publish at least every 10 s |
| Some values never update, or stop updating after one report | A known field sent with the wrong JSON type, or a diff the Slicer cannot merge (it then requests `pushall`, at most once every 3 s) |
| Filament actions refused as "not supported" | No `info.get_capabilities` reply, or the manifest lacks `fms`, `filament_slots` or the command |
| A command does nothing and no reply arrives | The Printer dropped it (a queue or rate limit) or failed to echo `sequence_id` |
| Native upload fails before data is sent | Check that `/files/space` is reachable on the session port and accepts the Printer's access code. Native requests do not use the separate Moonraker API key or a trusted-network bypass. |
| A legacy upload fails before any data is sent | Nothing answers `GET /server/files/directory?path=gcodes` on port 80 (443 with `https://`) of the printer's host, or the Printer requires a credential there: the legacy Slicer sends none on that request. |
| A legacy upload is refused as out of storage although space is free | `disk_usage.free` is read as a 32-bit integer; report `min(free, 2147483647)` ([Free-space check](07-files-and-print-jobs.md#free-space-check)). Native clients use `free_bytes`. |
| Native upload response is lost | The file may already be stored. Check the printer's file list; do not automatically repeat the upload or start a print. |
| `wss://` connection fails | LAN TLS is not interoperable in 1.1 ([TLS](02-lan-connection.md#tls)); where it is reached, the certificate does not match the address, or its CA is not in the printer preset's CA file |
| Commands through the Cloud are dropped silently | The command carries an extra top-level key, is not on the Cloud's allowlist, has a malformed `sequence_id`, exceeds 32 KiB, needs a role the user does not have, or fails one of the Cloud's argument checks ([Reply confidentiality on the Cloud](11-security.md#reply-confidentiality-on-the-cloud)) |
| The Printer's Cloud session closes with `4429` | More than 600 inbound units in 10 s: one per WebSocket frame, pings included, plus one per further MQTT packet or SUBSCRIBE or UNSUBSCRIBE filter in the same frame ([MQTT session rules](09-cloud-printer.md#mqtt-session-rules)) |
| The Cloud closes the Printer's session on a large reply | An MQTT packet over 64 KiB |
| Printing and the file list work on the LAN but not through the Cloud from OrcaSlicer | Today's OrcaSlicer performs neither through the Cloud ([Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer)); test them with the Cloud's web dashboard |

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
- [ ] Probe `/mqtt` with the [step 3](#step-3-probe-the-websocket-endpoint) script; run `opcp-test ... test` as well if your Printer exposes TCP MQTT, read its individual results, and compare with the reference simulator.
- [ ] Check the full flow in OrcaSlicer and record the evidence in the conformance checklist.
