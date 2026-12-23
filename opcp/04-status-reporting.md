# Status reporting and data model

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol tells the Slicer what the Printer is doing: job state, progress, temperatures, fans, lights, errors, firmware versions and the features the Printer supports. The Printer streams its state as `print.push_status` reports (a full snapshot on request, diffs in between) and answers two queries, `info.get_version` and `info.get_capabilities`. Every Printer needs this chapter: the Slicer treats the Printer as ready, and sends it a print, only once it has a full snapshot and an `info.get_version` reply ([Initial synchronisation](#initial-synchronisation)). Filament slots (`ams`, `vir_slot`) and camera fields (`ipcam`, `xcam`) travel in the same reports and are defined in [Filament system](06-filament.md) and [Camera](08-camera.md).

## What a Printer must do

1. MUST publish status as `print.push_status` on the report topic, with `msg` the integer `0` (full snapshot) or `1` (diff) and no `result` field ([`print.push_status`](#printpush_status)).
2. SHOULD give every report of state a numeric-string `sequence_id` from one counter of your own, normally its next value, leave it off the idle keep-alive, and SHOULD deliver reports to the Slicer at QoS 0 ([`print.push_status`](#printpush_status), [`sequence_id`](03-message-envelope.md#sequence_id), [Topics and QoS](02-lan-connection.md#topics-and-qos)).
3. MUST answer every `pushing.pushall` with a full snapshot of the current state, never from a duplicate-request cache ([`pushing.pushall`](#pushingpushall)).
4. MUST send a full snapshot as your first report after startup, after a reset of your state source, and after losing a diff ([Full snapshots and diffs](#full-snapshots-and-diffs)).
5. MUST, between full snapshots, send diffs that carry each changed field with its absolute value and every array but `console` complete, and clear a value by sending it empty, never by omitting it ([Full snapshots and diffs](#full-snapshots-and-diffs)).
6. SHOULD report a `gcode_state` change at once and other changes within a few seconds, and MUST publish on the LAN report topic at least every 10 s ([Cadence and liveness](#cadence-and-liveness)).
7. MUST use only the seven `gcode_state` values, and report a cancel as `FAILED` with `print_error` `0x0300400C` (50348044) and a fault as `FAILED` with the fault's own positive `print_error` ([Print state machine](#print-state-machine)).
8. MUST always send the required fields, in exactly the JSON types of the field registry ([Required fields](#required-fields)).
9. SHOULD leave out the fields the registry marks for omission (`job_id`, the task ids of a vendor's cloud service, `net`) ([Field registry](#field-registry)).
10. MUST answer `info.get_version` with at least one module, the main firmware as `ota`, and a non-empty `sw_ver` on every module ([Version reporting](#version-reporting-infoget_version)).
11. SHOULD give every module other than `ota` and `xm` an `sn` ([Version reporting](#version-reporting-infoget_version)).
12. MUST answer `info.get_capabilities` with a manifest that carries every key marked **yes** and gives `null` (or no key), never `false`, for an unknown flag ([Capability reporting](#capability-reporting-infoget_capabilities)).
13. SHOULD repeat the `support_*` values of `push_status` in the manifest, and make the `info.get_capabilities` reply validate against the message schema ([Capability reporting](#capability-reporting-infoget_capabilities)).
14. MUST keep every report under 64 KiB serialized ([`print.push_status`](#printpush_status)).
15. SHOULD report its homed axes in `homed_axes`, and the setting of each print option it offers and can read back in `print_options`, and MUST report `home_state` if it accepts `print.home`, each in every full snapshot and in a diff when it changes ([Homed axes and print options](#homed-axes-and-print-options)).
16. MUST report every tool, numbered 0 to n − 1, in `device.extruder`, and every nozzle it knows in `device.nozzle`, each tool's `hnow` naming the nozzle mounted on it, a single-tool Printer included, both blocks in every full snapshot or neither, keep both through a firmware restart, and with more than 15 tools report tool 0 and its nozzle, if any, alone ([Tool status](#tool-status), [Nozzle status](#nozzle-status)).
17. MUST, when anything in the manifest changes, its topology included, publish the whole new manifest on the report topic, without a `sequence_id`, before the first status report that reflects the change ([Manifest lifetime](#manifest-lifetime), [Topology changes](06-filament.md#topology-changes)).
18. MUST use canonical named fields, put extension state in `print.extensions.<name>` and extension capabilities in the manifest's `extensions.<name>` ([Extensions](12-versioning.md#extensions)), and never report job-scoped filament mapping in status ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)).
19. MUST keep `upgrade_state.consistency_request` `true` until successful verification, clear it only then, refuse print starts while it is `true`, while `upgrade_state.force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), and make every non-null `upgrade_state.module_profiles[].selected_id` and `running_id` reference that entry's `profiles` ([Firmware update state](#firmware-update-state), [Firmware module profiles](#firmware-module-profiles)).
20. MUST keep reported nozzle racks, rack positions and mounted nozzles coherent in one report: refer only to existing complete `device.nozzle.info` entries, never report a nozzle both mounted and occupying a rack dock, allow an occupied unidentified dock, treat electrical connection as distinct from occupancy, keep home positions independent of occupancy, and omit unresolved exchange references ([Nozzle status](#nozzle-status)).
21. MUST, when you report `support_airflow_control` `true`, accept [`print.set_airflow`](05-commands.md#printset_airflow) only for a mode advertised in `device.airflow.modes[]`, accept `cooling_filter_enabled` only with mode `cooling` and `support_cooling_filter` `true`, refuse invalid or unsupported requests with `result -19`, and report the effective state in `device.airflow` after the numeric ack. Keep `parts[].min_percent` no greater than `max_percent`, allowing `state_percent` `0` as off below the minimum; `device.airflow.parts[]` describes non-standard actuators only, and fixed fan indices, `fan_gear`, fan speed strings and air purification remain canonical controls ([Airflow](#airflow)).
22. SHOULD report what its firmware and its own service print in `console`: the latest lines in a full snapshot, and only the new ones in diffs that carry nothing else ([Console output](#console-output)).

The [Minimal conforming Printer](#minimal-conforming-printer) gives the three connect-time answers of a single-tool printer in full. Start from it.

## How status is delivered

All status traffic uses the device's report topic `device/{device_id}/report` (Printer → Slicer) and request topic `device/{device_id}/request` (Slicer → Printer), as defined in [Topics and QoS](02-lan-connection.md#topics-and-qos).

On the LAN every subscribed client receives every report and reply, including other clients' `pushall` snapshots ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)). A Printer SHOULD deliver reports and replies at QoS 0 ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

| Message | Direction | Purpose |
|---|---|---|
| `print.push_status` | Printer → Slicer, unsolicited | Full snapshot (`msg: 0`) or diff (`msg: 1`) of printer state |
| `pushing.pushall` | Slicer → Printer | Asks for a full snapshot. The answer is a `push_status` with `msg: 0`, not an ack |
| `info.get_version` | Slicer → Printer, reply | Firmware module list |
| `info.get_capabilities` | Slicer → Printer, reply | Capability manifest |
| `event` (`client.connected`, `client.disconnected`) | Printer → Slicer | `client.disconnected` marks the device offline. Any other message marks it online, except a `files.*` reply to the client's own file command ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)) |

### Initial synchronisation

At every connect the Slicer sends `pushing.pushall`, `info.get_version` and `info.get_capabilities` with the same fixed `sequence_id`s ([Handshake](02-lan-connection.md#handshake)), so a Printer answers each of them afresh and never from a duplicate-request cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

The Slicer treats the Printer as ready once it has received a full snapshot (a `push_status` with `msg` `0`) and an `info.get_version` reply whose `module` array has at least one entry. Until then it sends the Printer no print.

## `print.push_status`

`print.push_status` is the Printer's unsolicited status report. Its envelope fields are below; the status fields it carries are in the [field registry](#field-registry).

A `push_status` MUST NOT carry a `result` field, which belongs to replies ([Message classes](03-message-envelope.md#message-classes)). A report MUST stay under 64 KiB serialized ([Size limits](03-message-envelope.md#size-limits)).

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31002", "print_percent": 26 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"push_status"` |
| `msg` | integer | yes | `0` = full snapshot, `1` = diff, always as an integer. A client may discard a report without it or with any other value, `"0"` and `"1"` included |
| `sequence_id` | string | SHOULD | Numeric string from the Printer's one counter for a report of state, normally its next value, in the Printer band `30000`–`999999999`. The idle keep-alive carries none ([`sequence_id`](03-message-envelope.md#sequence_id)) |

A report MAY carry `t_utc` at the top level of the message, beside `print` and not inside it: an integer, the time the Printer captured the state, in UTC milliseconds. It is informational ([Timestamps](03-message-envelope.md#timestamps)).

### Full snapshots and diffs

A receiver keeps one copy of each Printer's state. A full snapshot establishes a new base for later diffs. A diff is merged into the base: objects merge key by key at every depth, scalars and arrays replace the stored value whole, and keys absent from the diff keep their stored value, except for the rules below. The slot group ([The slot group](06-filament.md#the-slot-group)) replaces each of its keys, `ams` and `vir_slot`, whole, never merging inside them, so a key that the new value leaves out, such as `ams.cfs` after a feeder is removed, is gone. The error `message` also has explicit clearing rules when `print_error` changes ([Errors](#errors)). `console` carries lines instead of state and is not merged at all ([Console output](#console-output)). A receiver may retain previously parsed values for fields a full snapshot leaves out, subject to each field's own rules, such as those of `device.extruder` and `device.nozzle` ([Tool status](#tool-status), [Nozzle status](#nozzle-status)), `ipcam.streams` ([How the Slicer reads it](08-camera.md#how-the-slicer-reads-it)) and `cali_version` ([Fields defined in other chapters](#fields-defined-in-other-chapters)). A diff that arrives before any full snapshot has no base: the receiver discards it and asks for a full snapshot with `pushing.pushall`. Every field but `console` is read from the merged copy.

The optional open objects `device.settings`, `device.cam`, `device.storage`, `device.power`, `device.firmware` and `device.airflow` merge key by key like other objects: a diff may carry only changed children, a receiver ignores unknown children and keeps them with the stored object, and an absent child keeps its stored value. A sender puts extension state and capabilities only under the named `extensions` object (`print.extensions.<name>` in status, `info.extensions.<name>` in the manifest), never in unknown open-object keys ([Extensions](12-versioning.md#extensions)). A diff cannot remove a child, and a field with no value is omitted rather than sent as `null` ([Value conventions](03-message-envelope.md#value-conventions)). `gcode_state` is the only job-state representation, and job details are flat fields of `print` (`subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`, and the other job fields); OPCP defines no nested `job` object or `job_state` field. Consequences for a Printer:

- A diff cannot remove a field except inside the slot group or under the error `message` clearing rules. To clear other values, send them explicitly (`""`, `0`, `false`, `[]`).
- A diff MAY carry nested objects partially (`"upgrade_state": {"progress": "40"}`) or whole. Both merge the same way. Arrays (`lights_report`, `hms`, `vir_slot`, `ams.ams`) MUST always be sent complete, and an array that has become empty is sent as `[]`. The one exception is `console`, of which a diff carries only the new lines. Once a session has reported a light, a Printer that has no light left MUST send `lights_report: []` and never leave the field out, so that a diff clears the last light.
- A Printer at level 5 sends `ams` and `vir_slot` as one group: a report that carries either carries both, each whole.
- The Slicer cannot detect a lost diff. Diffs carry absolute values, so a field missed in one diff stays stale until it changes again or a full snapshot arrives.

A Printer MUST send a full snapshot:

| When | Why |
|---|---|
| In answer to every `pushing.pushall` | The Slicer depends on it for readiness and diff recovery |
| As its first report after it starts | No receiver has a base for its diffs |
| As its first report after its own state source was reset (for example, a firmware reconnect) | The previous base is invalid |
| After it failed to deliver a diff it produced, for example one dropped from an internal queue (a QoS 0 delivery the Printer cannot observe does not count, nor does a diff with `console`) | Receivers missed a change and cannot detect it |

A Printer SHOULD also send a full snapshot after any change that removes a field, and send an explicit empty value for each field it clears: a receiver may keep the last value of a field that a report leaves out.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: no full snapshot yet
    Printer-->>Slicer: push_status msg=1
    Note over Slicer: no base, diff discarded
    Slicer->>Printer: pushing.pushall
    Printer-->>Slicer: push_status msg=0
    Note over Slicer: base replaced, diffs merge again
    Printer-->>Slicer: push_status msg=1
```

### Example: full snapshot

A single-tool Printer mid-print, with one external spool and an MJPEG camera. Its manifest, its topology included, is the example in [Capability reporting](#capability-reporting-infoget_capabilities): the snapshot repeats each flag to which the manifest gives a value, except those the [Capability flags](#capability-flags) table marks *manifest*.

```json
{
  "t_utc": 1763020800000,
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "31001",
    "gcode_state": "RUNNING",
    "print_percent": 25,
    "print_remain_time": 30,
    "print_error": 0,
    "subtask_name": "benchy.gcode",
    "gcode_file": "benchy.gcode",
    "layer_num": 134,
    "total_layer_num": 649,
    "nozzle_temper": 210.0,
    "nozzle_target_temper": 210,
    "bed_temper": 60.0,
    "bed_target_temper": 60,
    "device": {
      "extruder": {
        "state": 1,
        "info": [{ "id": 0, "temp": 13762770, "info": 65546, "snow": 65280, "star": 65280, "spre": 65535, "hnow": 0 }]
      },
      "nozzle": { "info": [{ "id": 0, "diameter": 0.4, "type": "HS01" }] }
    },
    "fan_gear": 128,
    "cooling_fan_speed": "8",
    "big_fan1_speed": "0",
    "heatbreak_fan_speed": "15",
    "spd_lvl": 2,
    "spd_mag": 100,
    "lights_report": [{ "node": "chamber_light", "mode": "on" }],
    "sdcard": true,
    "support_send_to_sd": true,
    "support_bed_leveling": 2,
    "support_chamber": true,
    "support_chamber_temp_edit": true,
    "support_chamber_temp_edit_range": [0, 60],
    "hms": [],
    "wifi_signal": "-52dBm",
    "ams": { "ams": [] },
    "vir_slot": [
      {
        "id": "255",
        "tray_type": "PLA",
        "tray_info_idx": "OFDSrzZ8",
        "tray_color": "FFFFFFFF",
        "nozzle_temp_min": "190",
        "nozzle_temp_max": "230",
        "tag_uid": "0000000000000000"
      }
    ],
    "ipcam": {
      "streams": [{ "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" }]
    }
  }
}
```

In `device.extruder`, `temp` packs 210 °C as both the current and the target temperature, `info` says that a nozzle is mounted and that filament is present (bits 1, 3 and 16), and `snow` names the external slot `(255, 0)` as the slot loaded now ([Tool status](#tool-status)). The Printer has no chamber fan (its manifest's `support_chamber_fan` is `false`), so it leaves out `big_fan2_speed` ([Fans, speed and lights](#fans-speed-and-lights)).

### Example: diffs

Progress two seconds later. The tool's whole-degree temperature has not changed, so the diff leaves `device.extruder` out:

```json
{
  "t_utc": 1763020802000,
  "print": {
    "command": "push_status",
    "msg": 1,
    "sequence_id": "31002",
    "print_percent": 26,
    "print_remain_time": 29,
    "layer_num": 139,
    "nozzle_temper": 210.3
  }
}
```

A light switched off. The array is sent complete:

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31003", "lights_report": [{ "node": "chamber_light", "mode": "off" }] } }
```

### Cadence and liveness

The Printer pushes on change; the Slicer asks for no report rate. A Printer SHOULD report a `gcode_state` change immediately and other changes within a few seconds. Progress, layer and temperature updates every 1–2 s while printing are enough. Temperature jitter below 0.1 °C SHOULD NOT trigger reports.

The liveness rule is stated once, in [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness): a Printer MUST publish on the report topic at least every 10 s whether or not anything changed, and a client treats a Printer that is silent for 30 s as disconnected until its next message. When nothing changed, a diff whose `print` carries only `command` and `msg` is a valid keep-alive, with or without `t_utc` beside `print`. It carries no `sequence_id` and takes no value from the Printer's counter.

## `pushing.pushall`

The Printer MUST answer every `pushall`, at any time, with a full `print.push_status` (`msg: 0`). The answer carries the Printer's own status `sequence_id`, not the request's, and no separate ack is sent. A Printer MUST NOT serve the answer from a duplicate-request cache: a repeated `sequence_id` still gets the current state ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)). The snapshot it sends becomes the base for its next diffs.

```json
{ "pushing": { "command": "pushall", "sequence_id": "20002", "version": 1, "push_target": 1 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"pushall"` |
| `sequence_id` | string | yes | Numeric string |
| `version` | integer | no | Always `1` from the Slicer. No other value is defined |
| `push_target` | integer | no | Always `1` from the Slicer. No other value is defined |

## Print state machine

`gcode_state` is the single source of job state. The Slicer acts on the current value only. Neither side enforces transitions, but a Printer SHOULD follow the flow below.

A Printer MUST send only the values in the table below. A user cancel is `FAILED` with `print_error` `0x0300400C` (50348044), the cancel code. A fault is `FAILED` with the fault's own positive `print_error`.

| `gcode_state` | Meaning | Job in progress |
|---|---|---|
| `IDLE` | No job | no |
| `PREPARE` | Job accepted, file being prepared; progress in `gcode_file_prepare_percent` | yes |
| `RUNNING` | Printing | yes |
| `PAUSE` | Paused | yes |
| `FINISH` | Job completed | no |
| `FAILED` | Job ended by a cancel (`print_error` `0x0300400C`) or by a fault (any other positive `print_error`) | no |
| `SLICING` | Slicing in a vendor's cloud service; position in `queue_number` | yes |

A Printer refuses a print start while a job is in progress ([Starting a print](07-files-and-print-jobs.md#starting-a-print)). A client tells a cancel from a fault by the code, and reports a fault for `FAILED` only when `print_error` is positive and not `0x0300400C`.

A Printer MAY stay in `FINISH` or `FAILED` until the next job starts, or return to `IDLE` when the job is cleared on the printer (for example when the user dismisses it on the touchscreen). A Printer accepts a print start in all three states ([Starting a print](07-files-and-print-jobs.md#starting-a-print)).

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PREPARE: print start accepted
    PREPARE --> RUNNING: first move
    IDLE --> RUNNING: job starts without PREPARE
    RUNNING --> PAUSE: print.pause, filament runout, fault pause
    PAUSE --> RUNNING: print.resume
    RUNNING --> FINISH: job completed
    RUNNING --> FAILED: print.stop or fault
    PAUSE --> FAILED: print.stop or fault
    PREPARE --> FAILED: start failure
    FINISH --> PREPARE: next job
    FAILED --> PREPARE: next job
    FINISH --> RUNNING: next job without PREPARE
    FAILED --> RUNNING: next job without PREPARE
    FINISH --> IDLE: job cleared
    FAILED --> IDLE: job cleared
```

The current stage within a job is reported separately, in the [stage fields](#stage-fields).

## Minimal conforming Printer

The three answers below are complete for a single-tool Printer with no multi-material unit and no camera that implements levels 1 to 4 (Visible, Connected, Controllable, Printable). It also answers the level-4 file commands and serves the byte transfers, a file's download and its upload, as HTTP routes on the session's port; neither is among these answers ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers), [Downloading a file](07-files-and-print-jobs.md#downloading-a-file)). The answers validate against the message schema ([Conformance artifacts](13-conformance.md#conformance-artifacts)). Values that are not fixed (temperatures, version strings, `agent_id`) are examples.

The full snapshot that answers `pushing.pushall` while idle:

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30001",
    "gcode_state": "IDLE",
    "print_percent": 0,
    "print_remain_time": 0,
    "print_error": 0,
    "hms": [],
    "nozzle_temper": 24.2,
    "nozzle_target_temper": 0,
    "bed_temper": 23.8,
    "bed_target_temper": 0,
    "device": {
      "extruder": {
        "state": 1,
        "info": [{ "id": 0, "temp": 24, "info": 8, "snow": 65535, "star": 65535, "spre": 65535, "hnow": 0 }]
      },
      "nozzle": { "info": [{ "id": 0, "diameter": 0.4, "type": "brass" }] }
    },
    "sdcard": true,
    "support_send_to_sd": true,
    "homed_axes": "",
    "home_state": "idle",
    "fan_gear": 0,
    "spd_lvl": 2,
    "spd_mag": 100
  }
}
```

| Field | Why it is there |
|---|---|
| `command`, `msg` `0` | A full snapshot; it becomes the base for later diffs |
| `sequence_id` | The Printer's own counter, outside the other producer bands of [`sequence_id`](03-message-envelope.md#sequence_id) |
| `gcode_state` | The job state |
| `print_percent`, `print_remain_time` | Progress and minutes left; integers, `0` when idle |
| `print_error`, `hms` | No current condition or health items |
| `nozzle_temper`, `nozzle_target_temper` | The single tool's temperature and target |
| `bed_temper`, `bed_target_temper` | The bed's temperature and target |
| `device.extruder` | The one tool: count 1 and current tool 0 (`state` `1`), its temperatures in whole degrees, a nozzle mounted, no filament reading (`info` `8`) and no slot loaded ([Tool status](#tool-status)) |
| `device.nozzle` | The tool's nozzle ([Nozzle status](#nozzle-status)) |
| `sdcard` | Storage is usable; without it the Slicer refuses to print over the LAN |
| `support_send_to_sd` | The Printer accepts files sent to its storage |
| `homed_axes`, `home_state` | No axis homed yet, and no homing run: `home_state` is required because the Printer accepts `print.home`, and `homed_axes` is recommended ([Homed axes and print options](#homed-axes-and-print-options)) |
| `fan_gear` | Optional: fan readings (all off) |
| `spd_lvl`, `spd_mag` | Optional: the selected speed level and its percentage |

While a job is loaded the Printer adds `subtask_name`, and `layer_num`/`total_layer_num` while printing. `ams` and `vir_slot` belong to level 5: a Printer that reports any filament slot, its spool holder included, MUST send them as the slot group in every full snapshot ([The slot group](06-filament.md#the-slot-group)). This Printer reports none. A Printer with a camera adds `ipcam` ([Camera](08-camera.md)).

The `info.get_version` reply. A single `ota` module needs no `sn`, so the Slicer sends no re-requests:

```json
{"info":{"command":"get_version","sequence_id":"20003","result":0,"module":[{"name":"ota","sw_ver":"1.0.0","product_name":"Example Printer","visible":true}]}}
```

The `info.get_capabilities` reply:

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "agent_id": "example-firmware",
    "capabilities": {
      "flags": {
        "support_send_to_sd": true,
        "support_filament_slots": false, "support_fms": false, "support_filament_mapping": false,
        "support_aux_fan": false, "support_chamber_fan": false
      },
      "topology": {
        "tools": [ { "id": "T0", "part_fan": true } ]
      }
    }
  }
}
```

| Field | Why it is there |
|---|---|
| `protocol_version`, `schema_version` | Required by the schema |
| `capabilities.flags` | `support_send_to_sd`, matching the snapshot; the three filament flags `false`, because the Printer has no slots to edit; `support_aux_fan` and `support_chamber_fan` `false`, because it has no auxiliary or chamber fan, so `print.set_fan` sets only the part-cooling fan; unknown flags are left out (absent means unknown) |
| `capabilities.topology` | The one tool, with its own part-cooling fan; no `material_units`, because the Printer does not implement level 5 |

## Field registry

All fields live in the `print` object of `push_status`. The **Required** column uses three values:

- **yes**: a Printer MUST always send the field.
- **print**: a Printer that accepts prints MUST send it; the Slicer sends no print without it.
- **no**: optional. A receiver keeps its own default until the field arrives.

Use exactly the types below: a receiver may stop reading a report at a field of the wrong type. In particular, fan speeds are decimal **strings** and layer numbers are **integers**.

The registry defines named fields as part of OPCP 1.1. The job, stage, device-settings, airflow, device-mode, camera-transport and device-telemetry fields leave `protocol_version` and `schema_version` at `1.1.0`, add no requirement to existing fields, and do not change command gates. Use canonical named fields; a receiver MUST ignore unknown keys in open objects, and a sender puts extension state and capabilities only under `print.extensions.<name>` and the manifest's `extensions.<name>` ([Extensions](12-versioning.md#extensions)), never using an unknown key to redefine a canonical field ([Canonical status fields](#canonical-status-fields)).

### Required fields

Besides `command` and `msg` ([`print.push_status`](#printpush_status)), these are the fields the registry marks **yes** or **print**. Each is specified in full in the section linked from its row.

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state ([Print state machine](#print-state-machine)) |
| `print_percent` | integer (or string of digits) | **yes** | Progress, 0–100 ([Job and progress](#job-and-progress)) |
| `print_remain_time` | integer (or numeric string) | **yes** | Remaining time in **minutes**, `0` while unknown ([Job and progress](#job-and-progress)) |
| `subtask_name` | string | **yes** | Job display name. Needed while a job is loaded; it may be absent while `IDLE` ([Job and progress](#job-and-progress)) |
| `print_error` | integer | **yes** | Current device condition, `0` = none ([Errors](#errors)) |
| `hms` | array of object | **yes** | Current health items, `[]` = none ([Errors](#errors)) |
| `nozzle_temper`, `nozzle_target_temper` | number | **yes** | Tool 0's nozzle °C and target °C ([Temperatures](#temperatures)) |
| `device.extruder`, `device.nozzle` | object | **yes** | Each tool's state, and the Printer's nozzles, sent from the time the Printer knows its tools and has a diameter for every mounted nozzle, through a firmware restart too ([Tool status](#tool-status), [Nozzle status](#nozzle-status)): a full snapshot carries both or neither, and a diff may carry either |
| `bed_temper`, `bed_target_temper` | number | **yes** | Bed °C and target °C ([Temperatures](#temperatures)) |
| `sdcard` | boolean | **print** | Printer storage present and usable. MUST be in every full snapshot ([Storage](#storage-and-status-level-capability-flags)) |
| `support_send_to_sd` | boolean | **print** | Printer accepts files sent to its storage ([Storage](#storage-and-status-level-capability-flags)) |

### Job and progress

Job state is carried only by `gcode_state`, and job details are flat fields of `print`; there is no nested `job` object or `job_state` field.

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state (see [Print state machine](#print-state-machine)) |
| `print_percent` | integer (or string of digits) | **yes** | Progress, 0–100 |
| `print_remain_time` | integer (or numeric string) | **yes** | Remaining time in **minutes**. `0` while unknown |
| `subtask_name` | string | **yes** | Job display name. Needed while a job is loaded; it may be absent while `IDLE` |
| `gcode_file` | string | no | File being printed. A Printer reports each of its calibration runs under a name that says which it is, with `print_type` `"system"`: one that contains `auto_cali_for_user` for the built-in calibration ([`print.calibration`](05-commands.md#printcalibration)), `auto_filament_cali` for pressure-advance calibration ([`print.extrusion_cali`](05-commands.md#printextrusion_cali)) and `abs_flowcalib_cali` for flow-ratio calibration ([`print.flowrate_cali`](05-commands.md#printflowrate_cali)). A client also reads a name that contains `extrusion_cali` or `user_cali_manual_pa` as a calibration print, and may refuse to start a print while the built-in calibration runs. A Printer SHOULD NOT report a user job under any of these names |
| `layer_num` | integer | no | Current layer |
| `total_layer_num` | integer | no | Total layers; `0` when unknown |
| `gcode_file_prepare_percent` | string | no | Progress of `PREPARE`, decimal 0–100 |
| `thumbnail_url` | string | no | `http://` or `https://` URL of a PNG or JPEG image of a local job, which a client fetches with a plain `GET` without credentials. Every subscriber reads the report, so the URL MUST NOT carry credentials |
| `print_type` | string | no | Values `idle`, `local`, `system`. `system` marks a system or calibration job |
| `queue_number` | integer | no | Position in the slicing queue of a vendor's cloud service |
| `job_id` | string or integer | no | Job identity. OPCP 1.1 defines no job id for a Printer to report, and a Printer SHOULD omit it |
| `task_id`, `subtask_id`, `project_id`, `profile_id` | string | no | Task identity in a vendor's cloud service. When `subtask_id`, `project_id` and `profile_id` are all present and none is empty or `"0"`, a client may treat the job as a task of a vendor's cloud service. A Printer SHOULD omit them, or send `"0"`, so the job is treated as a local file job |
| `plate_idx` | integer or numeric string | no | The plate of a job started with [`print.project_file`](07-files-and-print-jobs.md#printproject_file): the `N` of its `Metadata/plate_<N>.gcode` |
| `job_attr` | integer | no | Job bitmask (bits 4–7 = job state) |

### Stage fields

| Field | Type | Required | Description |
|---|---|---|---|
| `stg` | array of integer | no | Stage ids of the current job, in order; `stg_cur` is meaningful only while `stg` is non-empty |
| `stg_cur` | integer | no | Current stage id (labels below), `255` or `-1` when idle |
| `stg_cd` | integer | no | Seconds remaining in the current stage, `0` when unknown |
| `gcode_line_number` | integer | no | Current G-code line number, `0` when unknown |

`stg_cur` ids map to the labels below. While a Printer purifies the chamber air after a print, it reports `stg_cur` `66`, and a client may offer to skip the purification with [`print.close_air_filt`](05-commands.md#printclose_air_filt).

<details>
<summary>All <code>stg_cur</code> labels (61 ids)</summary>

| Id | Label | Id | Label | Id | Label |
|---|---|---|---|---|---|
| 0 | Printing | 20 | Pause (nozzle temperature malfunction) | 40 | High temperature auto bed leveling |
| 1 | Auto bed leveling | 21 | Pause (heatbed temperature malfunction) | 41 | Auto Check: Quick Release Lever |
| 2 | Heatbed preheating | 22 | Filament unloading | 42 | Auto Check: Door and Upper Cover |
| 3 | Vibration compensation | 23 | Pause (step loss) | 43 | Laser Calibration |
| 4 | Changing filament | 24 | Filament loading | 44 | Auto Check: Platform |
| 5 | M400 pause | 25 | Motor noise cancellation | 45 | Confirming BirdsEye Camera location |
| 6 | Paused (filament ran out) | 26 | Pause (AMS offline) | 46 | Calibrating BirdsEye Camera |
| 7 | Heating nozzle | 27 | Pause (low speed of the heatbreak fan) | 47 | Auto bed leveling - phase 1 |
| 8 | Calibrating dynamic flow | 28 | Pause (chamber temperature control problem) | 48 | Auto bed leveling - phase 2 |
| 9 | Scanning bed surface | 29 | Cooling chamber | 49 | Heating chamber |
| 10 | Inspecting first layer | 30 | Pause (G-code inserted by user) | 50 | Cooling heatbed |
| 11 | Identifying build plate type | 31 | Motor noise showoff | 51 | Printing calibration lines |
| 12 | Calibrating Micro Lidar | 32 | Pause (nozzle clumping) | 52 | Auto Check: Material |
| 13 | Homing toolhead | 33 | Pause (cutter error) | 53 | Live View Camera Calibration |
| 14 | Cleaning nozzle tip | 34 | Pause (first layer error) | 54 | Waiting for heatbed to reach target temperature |
| 15 | Checking extruder temperature | 35 | Pause (nozzle clog) | 55 | Auto Check: Material Position |
| 16 | Paused by the user | 36 | Measuring motion precision | 56 | Cutting Module Offset Calibration |
| 17 | Pause (front cover fall off) | 37 | Enhancing motion precision | 57 | Measuring Surface |
| 18 | Calibrating the micro lidar | 38 | Measure motion accuracy | 58 | Thermal Preconditioning for first layer optimization |
| 19 | Calibrating flow ratio | 39 | Nozzle offset calibration | 65 | Calibrating the detection position of nozzle clumping |
| | | | | 66 | Purifying the chamber air |

</details>

### Temperatures

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_temper` | number | **yes** | Tool 0's nozzle °C |
| `nozzle_target_temper` | number | **yes** | Tool 0's nozzle target °C, `0` = off |
| `bed_temper` | number | **yes** | Bed °C |
| `bed_target_temper` | number | **yes** | Bed target °C, `0` = off |
| `chamber_temper` | number | no | Chamber °C |
| `ctt` | number | no | Chamber target °C, set with `print.set_ctt` |
| `frame_temper` | number | no | Frame °C |
| `nozzle_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the nozzle target |
| `bed_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the bed target |
| `bed_temperature_limit` | integer | no | Bed target cap when `bed_temp_range` is absent |

`nozzle_temper` and `nozzle_target_temper` report tool 0 with decimals. Every tool's temperatures, tool 0's included, are also in `device.extruder`, in whole degrees ([Tool status](#tool-status)).

### Tool status

Every Printer reports its tools in `device.extruder`, a single-tool Printer included, numbered 0 to n − 1 whatever its firmware calls them. It sends the block as soon as it knows each tool's current and target temperature and which tool is current, and it never reports a guessed current tool. The block holds at most 15 tools; a Printer with more reports tool 0 alone (below).

| Field | Type | Required | Description |
|---|---|---|---|
| `device.extruder.state` | integer | **yes** | Bits 0–3: the tool count, 1 to 15. Bits 4–7: the current tool. Bits 8–11: the target tool, equal to the current tool unless a switch is in progress. Bits 12–14: the switch state, `0` idle, `1` busy, `2` switching, `3` failed. Bits 15–18: the tool being loaded or unloaded. Bit 19: set while a load or an unload runs. A Printer that cannot see a switch or a load sends `0` in bits 12–19; one that reports `ams_status` sets bits 15–19 for as long as its `main` is `1` ([Filament change progress](#filament-change-progress)) |
| `device.extruder.info` | array of object | **yes** | One entry per tool, in ascending `id` order, `id` 0 to n − 1 with no gap. A Printer sends no other key in an entry than those below |
| `info[].id` | integer | **yes** | The tool's number |
| `info[].temp` | integer | **yes** | Current °C in bits 0–15 and target °C in bits 16–31, both in whole degrees |
| `info[].info` | integer | **yes** | Bit 16: the Printer has a current reading of whether filament is present in the tool. Bit 1: filament is present in the tool; `0` while bit 16 is `0`, because a client may read bit 1 alone. Bit 3: a nozzle is mounted. A Printer sends every other bit as `0`, and a client ignores them |
| `info[].snow`, `info[].star`, `info[].spre` | integer | **yes** | The slot loaded now, the slot being loaded, and the slot loaded before, each as `(ams_id << 8) \| slot_id`, from the Printer's own load and unload state. Tool n's external slot is `ams_id` 255 − n, slot 0 ([Slot identity](06-filament.md#slot-identity)). None, or unknown, is 65535 on every tool, and a client reads any value whose `slot_id` is `0xFF` as none. While a load runs on the tool, its `star` names the slot being loaded; while an unload runs on it, `star` is 65535; while no change runs on it, `star` equals `snow` |
| `info[].hnow` | integer | **yes** | The `id` of the `device.nozzle` entry of the nozzle mounted on the tool now, 0 to 63 ([Nozzle status](#nozzle-status)). While bit 3 of `info` is `0`, no nozzle is mounted, and a client ignores `hnow` |
| `info[].filam_bak` | array of integer | no | Empty-only field: `[]` or absent; refill candidates use `ams.backup_groups` |

- A Printer sends `device.extruder` whole in every full snapshot and in every diff in which any part of it changes.
- Once sent, the block stays in every full snapshot of the session. While the Printer cannot read its tools, such as while its firmware restarts, it goes on sending the block as it last sent it, every tool with the state it last read, so that a client goes on showing every tool. A Printer withdraws the block only with a full snapshot that leaves it out: when its tools change to a layout the block cannot describe, or while it has no positive diameter for a mounted nozzle ([Nozzle status](#nozzle-status)). Unlike other fields, a client drops the block, and `device.nozzle` with it, when a full snapshot leaves it out ([Full snapshots and diffs](#full-snapshots-and-diffs)), and reads tool 0 from `nozzle_temper` and `nozzle_target_temper` until the block returns.
- A client reads each tool from `device.extruder` whenever it is present. `vir_slot` has one entry per tool ([Slot identity](06-filament.md#slot-identity)), and each tool's hardware is in the manifest's `topology` ([Topology](06-filament.md#topology)).

**More than 15 tools.** A Printer with more than 15 tools reports as a single-tool Printer: `device.extruder` for tool 0 alone, with a tool count of 1; one `vir_slot` entry, `"255"`; in `ams.ams[]` only the units with at least one lane that reaches tool 0, each with all its trays, and a unit behind a switch with `tool_now` only while it is routed to tool 0; and `device.nozzle` with the entry of tool 0's nozzle alone, or an empty list while tool 0 has none mounted. Its manifest's `topology` still lists every tool and every unit, because the topology describes the hardware, and a client offers only the lanes whose `feeds` or `lane_feeds` reach `T0`, whatever a switched unit's route ([Slot identity](06-filament.md#slot-identity)). The Printer reports `support_tool_select` `false` and refuses `print.select_extruder` with `-19` for every `extruder_index`, 0 included. It refuses with `-19` every command that names a tool other than 0 in `extruder_index` or `extruder_id`, among them `print.set_nozzle_temp`, `print.set_extrusion_length`, a load, an unload and a `filament_mapping` entry, and every `filament_mapping` entry whose slot cannot reach tool 0, whether or not it names a tool. An absent `extruder_index` means tool 0.

### Nozzle status

`device.nozzle` lists the nozzles the Printer knows, beside `device.extruder`: each nozzle mounted on a tool, and each spare it holds off the tools, such as in a rack. Each tool's `hnow` names the nozzle mounted on it ([Tool status](#tool-status)). It is the one report of a nozzle: the manifest, its topology included, describes none.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.nozzle.info` | array of object | **yes**, with `device.extruder` in a full snapshot | One entry per nozzle, at most 64; from a Printer with more than 15 tools, the entry of tool 0's nozzle alone. An empty list when the Printer has no nozzle to report. The entries need not be in `id` order |
| `info[].id` | integer | **yes** | The nozzle's number, 0 to 63, which no other entry has. It is an index with no other meaning: a nozzle keeps its number for as long as the Printer knows it, through a swap, and the numbers need not run without gaps |
| `info[].diameter` | number | **yes** | Millimetres, greater than 0, such as `0.4` |
| `info[].type` | string | **yes** | A four-character code such as `HS01`, whose second character is the flow (`S` standard, `H` high flow) and whose last two are the material (`00` stainless steel, `01` hardened steel, `05` tungsten carbide); the material's name, `"brass"`, `"stainless_steel"`, `"hardened_steel"` or `"tungsten_carbide"`, when the flow is not known; `"N/A"` when the Printer does not know the nozzle |
| `info[].p_t` | integer | no | Accumulated nozzle printing time in seconds, `0` to `2147483647` |
| `info[].c_t` | integer | no | Nozzle switch count, `0` to `2147483647` |
| `info[].home_position` | object | no | The nozzle's home position in a rack, independent of whether that position is occupied now: `{rack_id, position_id}` referencing topology `nozzle_racks[]` ([Nozzle racks](06-filament.md#nozzle-racks)). |
| `info[].home_position.rack_id` | string | yes in `home_position` | Rack id, matching a topology rack and a reported rack when `racks[]` is present. |
| `info[].home_position.position_id` | integer | yes in `home_position` | Position id, `0` or more, within that rack. |
| `info[].metadata_reliable` | boolean | no | Whether this nozzle's stored metadata is reliable. |
| `info[].condition` | string | no | `normal`, `abnormal` or `unknown`; absent means unknown. |
| `info[].thermal_state` | string | no | `idle`, `heating`, `holding` or `cooling`. |
| `info[].wear_percent` | number | no | Normalized wear percentage, `0` to `100`, only when the adapter has a verified normalized scale; never convert raw vendor wear automatically ([Canonical status fields](#canonical-status-fields)). |
| `device.nozzle.reader_state` | string | no | Nozzle reader state: `idle` or `refreshing` |
| `device.nozzle.reading_count` | integer | no | Nozzle reader count, `0` to `15`; `0` when the read has finished |
| `device.nozzle.reading_index` | integer | no | Current nozzle reader position, `0` to `15`; this is the reader position, not a canonical nozzle id |
| `device.nozzle.racks` | array of object | no | Live physical rack and position state, linked by id to topology `nozzle_racks[]` ([Nozzle racks](06-filament.md#nozzle-racks)). `[]` when no rack is present. Each rack has a unique id. |
| `racks[].id` | string | yes in a rack | Rack id, non-empty; unique within `racks` and matching topology `nozzle_racks[].id`. |
| `racks[].position` | string | yes in a rack | Rack mechanism position: `center`, `a_top`, `b_top` or `unknown`. |
| `racks[].state` | string | yes in a rack | `idle`, `centering_nozzle`, `centering_tool`, `calibrating`, `cutting`, `unlocking`, `lifting`, `placing`, `picking`, `locking` or `unknown`. |
| `racks[].calibrated` | boolean | no | Whether the rack is calibrated; omit when unknown. |
| `racks[].positions` | array of object | yes in a rack | Live rack positions; position ids unique within the rack. |
| `racks[].positions[].id` | integer | yes in a position | Position id, `0` or more, matching a topology position. |
| `racks[].positions[].occupied` | boolean | yes in a position | Whether a nozzle, identified or unidentified, occupies the dock. |
| `racks[].positions[].nozzle_id` | integer | no | Occupying nozzle id `0`–`63`, present only when occupied and identified, and naming an entry of the complete `info` list. Omit for an occupied unidentified dock and whenever empty. |
| `racks[].positions[].connected` | boolean | no | Whether the dock is electrically connected; connection is not occupancy. |
| `device.nozzle.exchange` | object or null | no | Nozzle exchange in progress: `{tool_id, source_nozzle_id?, target_nozzle_id?}`, or `null` when none. Unresolved source or target references are omitted. |
| `exchange.tool_id` | string | yes in an exchange | Tool id `"T0"`, `"T1"`, … whose nozzle is being exchanged. |
| `exchange.source_nozzle_id` | integer | no | Source nozzle id `0`–`63` from complete `info`; omitted when unresolved. |
| `exchange.target_nozzle_id` | integer | no | Target nozzle id `0`–`63` from complete `info`; omitted when unresolved. |

The optional `info[].p_t`, `info[].c_t` and named rack/nozzle fields extend each nozzle entry; they do not replace `id`, `diameter` or `type`. Packed nozzle fields outside this table, such as `src_id`, `tar_id`, `exist`, `hc`, `wear`, `stat`, `addr_id`, `snow`, `bind_ams`, vendor holder `pos`/`stat`/`exist`/`hc`/`entries` and packed masks, are not part of OPCP status; the named fields and `exchange`/`racks` structures replace them. The optional `device.nozzle.reader_state`, `reading_count` and `reading_index` fields report a nozzle-reader scan; `device.nozzle.state` is not an OPCP named field.

Every `device.nozzle` block a report carries MUST include the complete `info` list, because `info` is required in the block. A status-only reader update therefore still carries the complete nozzle list, not the reader fields alone; the schema rejects a nozzle block without `info`.

- A full snapshot carries both `device.extruder` and `device.nozzle`, or neither. A Printer sends `device.nozzle` whole in every full snapshot that carries `device.extruder`, and in every diff in which an entry changes, comes or goes; a diff may carry either block alone. It withdraws the two blocks only together, with a full snapshot that leaves both out. A swap that only moves nozzles between the tools and the spares changes no entry: it shows as a change of `hnow` in `device.extruder`.
- The `hnow` of each tool with a nozzle mounted names an entry of the `device.nozzle` last sent, the one in the same report included, and no two tools name the same entry. An entry that no tool names is a spare. Bit 3 of `device.extruder.info[].info` is authoritative for mounting: when set, `hnow` names the mounted nozzle; when clear, `hnow` is ignored. Topology `nozzle_racks[]` describes where racks and positions are and which tools they serve; status `device.nozzle.racks[]` and the per-nozzle `home_position` describe live positions and home positions, never installed nozzle identities in the topology.
- A Printer whose nozzles stay on their tools numbers each nozzle as its tool, so that each tool's `hnow` is its own number.
- A client that finds a tool's `hnow` naming no entry shows that tool's nozzle as unknown, and keeps the rest of the block.

**Nozzle racks and exchange.** `device.nozzle.racks[]` pairs each rack id with its position, mechanism state, optional calibration and position occupancy; `positions[].id` values are unique within a rack, and `nozzle_id` names an entry of the complete `info` list. An occupied dock may omit `nozzle_id` when the nozzle is unidentified; an empty dock omits it. `connected` is electrical continuity and never means occupancy. A nozzle MUST NOT both be mounted on a tool and occupy a rack dock in the same report: mounting comes from tool bit 3 and `hnow`, occupancy from `racks[].positions[]`. `home_position` names the rack and position where a nozzle belongs and is independent of current occupancy. `exchange` names the tool and, when resolved, source and target nozzle ids from the complete `info` list; unresolved references are omitted, and `null` means no exchange runs. `wear_percent` is sent only when the adapter has a verified normalized 0–100 scale, never converted from raw vendor `wear`; raw masks, nibbles and packed holder fields remain forbidden. Any report carrying a nozzle, rack or reader update MUST carry the complete `info` list, and mounting and occupancy in the same report MUST be coherent.

A Printer that does not know a mounted nozzle sends its `type` as `"N/A"` with the diameter its firmware is configured for. It never sends a diameter of `0` or less for an unknown nozzle: a client ignores a `device.nozzle` block in which any diameter is not greater than 0, and keeps the nozzles it had before. When it reports a mounted nozzle, its diameter is greater than 0: the one the Printer identified, or else the one its firmware is configured for. While it has no positive diameter for a mounted nozzle, such as before it has first read its configuration, it reports neither block: it withdraws both with a full snapshot that leaves them out ([Tool status](#tool-status)), and sends them again once it has one. It lists a spare only once it knows the spare's diameter.

A diff from a two-tool Printer whose nozzles stay on their tools, after a 0.6 mm brass nozzle was fitted to tool 1:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31006","device":{"nozzle":{"info":[{"id":0,"diameter":0.4,"type":"HS01"},{"id":1,"diameter":0.6,"type":"brass"}]}}}}
```

A two-tool Printer with two spare nozzles in a rack reports four nozzles. Its full snapshot, with other `push_status` fields trimmed, shows tool 0 holding nozzle 0 and tool 1 holding nozzle 1; nozzles 2 and 3 are spares:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"31010","gcode_state":"IDLE","device":{"extruder":{"state":2,"info":[{"id":0,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0},{"id":1,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":1}]},"nozzle":{"info":[{"id":0,"diameter":0.4,"type":"HS01"},{"id":1,"diameter":0.4,"type":"HS01"},{"id":2,"diameter":0.4,"type":"HH01"},{"id":3,"diameter":0.6,"type":"HS00"}]}}}}
```

Tool 1 then swaps nozzle 1 for nozzle 3. No entry changes, so the diff carries `device.extruder` alone, with tool 1's `hnow` 3; nozzle 1 is now a spare:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31011","device":{"extruder":{"state":2,"info":[{"id":0,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0},{"id":1,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":3}]}}}}
```

A status-only nozzle reader update still carries the complete nozzle list, with the optional reader fields beside it:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31012","device":{"nozzle":{"reader_state":"refreshing","reading_count":4,"reading_index":1,"info":[{"id":0,"diameter":0.4,"type":"HS01","p_t":123456,"c_t":42},{"id":1,"diameter":0.4,"type":"HS01"},{"id":2,"diameter":0.4,"type":"HH01"},{"id":3,"diameter":0.6,"type":"HS00"}]}}}}
```

### Filament change progress

A client learns that a load or an unload runs, and on which tool, from bits 15–19 of `device.extruder.state` ([Tool status](#tool-status)). `ams_status` tells it which step the change is on.

| Field | Type | Required | Description |
|---|---|---|---|
| `ams_status` | integer | no | `main << 8 \| sub`. `main` `0`: no filament change runs; `1`: a load or an unload runs, on any tool. Other `main` values are reserved. Absent means the Printer does not report it, and a client then shows no step of a change; it reads a reserved `main` the same way |

While `main` is `1`, `sub` names the step that runs:

| `sub` | While the Printer is | Loading from a box | Loading from an external spool | Unloading |
|---|---|---|---|---|
| `0x02` | heating the nozzle | yes | yes | yes |
| `0x03` | cutting the filament | yes | — | yes |
| `0x04` | pulling back the loaded filament | yes | — | yes |
| `0x05` | pushing the new filament to the nozzle | yes | yes | — |
| `0x06` | waiting for the user to confirm that the filament comes out, which a client answers with [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) `"done"` | — | yes | — |
| `0x07` | purging the old filament | yes | yes | — |
| `0x08` | checking where the filament is | yes | — | yes |
| `0x09` | changing filament, at a step it cannot tell | yes | yes | yes |

- A Printer that reports `ams_status` sends it in every full snapshot and in a diff when it changes. It sends `main` `1` from the moment it accepts a load or an unload ([`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload)) until the change ends or fails, then `0`, and sets the loading bits of `device.extruder.state`, 15–19, for the same time.
- A Printer names a step only when it can see it, and sends `0x09` otherwise.
- `ams.cfs` lists the steps a Printer runs by their `sub` codes, which a client shows ([The `ams` object](06-filament.md#the-ams-object)); `sub` marks the one that runs.

A diff as a load from a box reaches the step that pushes the new filament to the nozzle (`0x0105`):

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31007","ams_status":261}}
```

### Fans, speed and lights

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_gear` | integer | no | Packed PWM, 0–255 per byte. Bits 0–7 = part cooling, bits 8–15 = auxiliary (`big_fan1`), bits 16–23 = chamber (`big_fan2`). When present, the three string fields below are ignored |
| `cooling_fan_speed` | string | no | Part cooling fan, decimal **0–15** |
| `big_fan1_speed` | string | no | Auxiliary fan, decimal 0–15 |
| `big_fan2_speed` | string | no | Chamber fan, decimal 0–15 |
| `heatbreak_fan_speed` | string | no | Heatbreak fan, decimal |
| `spd_mag` | integer | no | Speed percentage (100 = normal). SHOULD report the factor in effect after `print.print_speed` |
| `spd_lvl` | integer | no | Speed preset: 1 Silent, 2 Standard, 3 Sport, 4 Ludicrous. The factor each level maps to is the Printer's choice ([`print.print_speed`](05-commands.md#printprint_speed)) |
| `lights_report` | array of object | no | `{"node": string, "mode": "on" \| "off" \| "flashing"}`, one entry per light the Printer shows (a light its owner hid is left out), in the order `chamber_light`, `chamber_light2`, `toolhead_light`, `work_light` ([`system.ledctrl`](05-commands.md#systemledctrl)). Once a session has reported a light, a Printer with no light left sends `[]`, never leaving the field out |

A Printer leaves out the string field of a fan it does not have or does not show, such as one its owner hid. On a Printer with several tools, `cooling_fan_speed`, `heatbreak_fan_speed` and the `toolhead_light` entry describe the active tool, and are absent while that tool has no such fan or light. A field that goes away needs a full snapshot, because a diff cannot remove it ([Full snapshots and diffs](#full-snapshots-and-diffs)).

### Storage and status-level capability flags

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | **print** | Printer storage present and usable. MUST be in every full snapshot. `false` or absent: the Slicer sends no LAN print ([Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status)) |
| `support_send_to_sd` | boolean | **print** | The Printer accepts files sent to its storage ([Capability flags](#capability-flags)) |
| `support_bed_leveling` | integer | no | 0 none, 1 on/off, 2 automatic; 1 or more: `print.calibration` bit 1 levels the bed, and a print start takes `auto_bed_leveling` ([Capability flags](#capability-flags)) |
| Other `support_*` | boolean, integer, object or null | no | Remaining documented OPCP flags of [Capability flags](#capability-flags) that are not marked manifest-only |
| `flag3` | integer | no | Packed vendor bit field, not a canonical named status field; SHOULD be omitted. Use canonical named fields instead ([Canonical status fields](#canonical-status-fields)) |

### Errors

| Field | Type | Required | Description |
|---|---|---|---|
| `print_error` | integer | **yes** | Current device condition, `0` = none: a code from `0` to `2147483647` in the layout of [Device conditions](14-error-identifiers.md#device-conditions). Each change to a new positive value reports a new condition, except the cancel code `0x0300400C` ([Print state machine](#print-state-machine)) |
| `message` | string | no | The Printer's own text for `print_error`; an empty string clears it |
| `hms` | array of object | **yes** | Current health items, each with `attr` and `code` in the layout of [HMS health items](14-error-identifiers.md#hms-health-items) and an optional `message`. The array replaces the stored list; `[]` clears it |

[Error identifiers](14-error-identifiers.md) defines the codes. A full snapshot MUST include `print_error` and the complete `hms` array, including `[]` when empty. A diff omitting `hms` leaves it unchanged; one containing it replaces the entire array. Duplicate HMS `attr`/`code` pairs are allowed.

These diffs show a device condition with the Printer's own text, and a health item that names box 1's slot 5 ([Boxes and slots](14-error-identifiers.md#boxes-and-slots)):

```json
{"print":{"command":"push_status","msg":1,"print_error":50350083,"message":"MCU 'mcu' shutdown: Timer too close"}}
```

```json
{"print":{"command":"push_status","msg":1,"hms":[{"attr":117514245,"code":131073}]}}
```

A full snapshot that omits `message` clears previous text even if `print_error` is unchanged. In a diff, changing `print_error` without `message` clears previous text; omitting both leaves both unchanged. A diff changing only the text MUST include `print_error`; an empty `message` clears text. Status is current state, not occurrence history.

A client presents each change of `print_error` to a new positive value other than the cancel code once: the same value sent again is not a new fault, and `0` means no fault. When its user dismisses the error, the client sends `system.uiop` with `action` `"close"`. It sends the other error-handling commands (`print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.resume` and `print.stop` with `err`, `print.buzzer_ctrl`) only for a code whose meaning and actions it knows ([Error dialog](05-commands.md#error-dialog)), so a Printer whose codes no client knows receives only `system.uiop`. A Printer SHOULD keep `print_error` at its code while the condition lasts, SHOULD return it to `0` when the condition clears, when the next job starts or on `print.clean_print_error`, and SHOULD report `0` before it raises the same code again. A client may read `print_error` only about once a second, and only while it shows the Printer, so a `0` between two faults can go unseen. A Printer SHOULD therefore raise a new fault with a different `print_error` than the fault before it, for example by alternating between two codes of the same meaning. A `system.uiop` close tells it the user has seen the error; it MAY close its own dialog then.

The [error-dialog commands](05-commands.md#error-dialog) answer the status condition, never a reply's `err_code` or an HMS item.

### Connectivity

| Field | Type | Required | Description |
|---|---|---|---|
| `wifi_signal` | string | no | `"<dBm>dBm"`, for example `"-52dBm"` |
| `net` | object | no | `conf` (integer, bit 0 = wired) and `info[]` (`ip` as uint32, first octet in the low byte). A client may use these addresses to reach the Printer. A Printer SHOULD omit `net`, and one that sends it MUST give only addresses at which a client on its LAN reaches it |
| `online` | object | no | `ahb` (boolean), `rfid` (boolean), `version` (integer). A change of `version` makes the Slicer re-request `info.get_version` |

### Firmware update state

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.status` | string | no | Values: `DOWNLOADING`, `FLASHING`, `UPGRADE_REQUEST`, `PRE_FLASH_START` and `PRE_FLASH_SUCCESS` (in progress: a client sends no print and the Printer refuses a print start with `result` `-19`), and `UPGRADE_SUCCESS`, `DOWNLOAD_FAIL`, `FLASH_FAIL`, `PRE_FLASH_FAIL` and `UPGRADE_FAIL` (finished). Used only when `dis_state` is absent |
| `upgrade_state.dis_state` | integer | no | 0 none, 1 available, 2 in progress (a client sends no print and the Printer refuses a print start with `result` `-19`), 3 finished (a client requests `info.get_version` again). A client may ignore `1` on the LAN, so a Printer that offers an update over the LAN SHOULD omit `dis_state` and use `new_version_state` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |
| `upgrade_state.progress` | string | no | Decimal percentage. MUST be a string |
| `upgrade_state.new_version_state` | integer | no | `1` = the Printer offers a new version. With `dis_state` absent and `status` neither in progress nor finished, a client may then send `upgrade.upgrade_confirm` |
| `upgrade_state.force_upgrade` | boolean | no | `true`: the Printer needs an update before it prints. A client sends no print meanwhile and the Printer refuses a print start with `result` `-19`; the client sends `upgrade.upgrade_confirm` once its user agrees |
| `upgrade_state.err_code` | integer | no | Last update error |
| `upgrade_state.module`, `upgrade_state.message`, `upgrade_state.ota_new_version_number` | string | no | Display data |
| `upgrade_state.new_ver_list` | array | no | `{name, cur_ver, new_ver}` per module |
| `upgrade_state.consistency_request` | boolean | no | `true` means one or more components need repair before printing. A Printer MUST refuse `print.project_file` and `print.gcode_file` with `result` `-19` while it is `true`. It stays `true` while the request is outstanding, including during recovery and after a failure, and clears only after successful verification (in a `UPGRADE_SUCCESS` report when verification already completed, or a later report after success); see [Consistency recovery](#firmware-update-state) ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |
| `upgrade_state.module_profiles` | array | no | Complete module profile inventory and selection; see [Firmware module profiles](#firmware-module-profiles) |

Consistency recovery is separate from a firmware version offer. A Printer reports `upgrade_state.consistency_request` `true` while components need repair before printing; it keeps the field `true` during the repair and after a failure, retains or reasserts it after a restart until the repair is successful, and clears it only once it has verified the repaired components. A report with `status` `UPGRADE_SUCCESS` may clear `consistency_request` in the same report when verification has already completed, or `consistency_request` may stay `true` in that report and clear in a later verification report; it MUST stay `true` and MUST NOT clear while an update is in progress (`dis_state` `2` or an in-progress `status`), after a failed update (`UPGRADE_FAIL`, `DOWNLOAD_FAIL`, `FLASH_FAIL` or `PRE_FLASH_FAIL`), or while `force_upgrade` is `true`. A Printer MUST reject `print.project_file` and `print.gcode_file` with `result` `-19` while `consistency_request` is `true`, while `force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), even when `consistency_request` is absent or `false`. A client offers consistency confirmation only when the manifest flag `support_consistency_recovery` is `true`, `consistency_request` is `true`, no update is in progress, the user agrees, and no mandatory update takes precedence. `force_upgrade` `true` takes precedence: the client offers that update first and keeps consistency recovery outstanding if it is still needed afterwards. A successful `upgrade.consistency_confirm` reply accepts the command and does not mean repaired; progress, status and error reporting reuse the update fields and values ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)). The manifest flag is manifest-only and promises control through `upgrade.consistency_confirm` and a truthful `consistency_request` readback.

### Firmware module profiles

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.module_profiles` | array | no | Complete list of selectable firmware profiles, with entries for the modules that report them; `[]` when none. In a diff the array is sent whole ([Full snapshots and diffs](#full-snapshots-and-diffs)) |
| `upgrade_state.module_profiles[].module` | string | yes | Module id, matching an `info.get_version` `module[].name`; unique within the list. |
| `upgrade_state.module_profiles[].profiles` | array | yes | The selectable profiles of this module, each `{id, name, version}`. Profile ids are unique within the module. |
| `upgrade_state.module_profiles[].profiles[].id` | string | yes | Profile id referenced by `selected_id` and `running_id`. |
| `upgrade_state.module_profiles[].profiles[].name` | string | yes | Display name of the profile. |
| `upgrade_state.module_profiles[].profiles[].version` | string | yes | Version string of the profile. |
| `upgrade_state.module_profiles[].selected_id` | string or null | yes | The id of the selected profile in `profiles`, or `null` when none is selected. A non-null value MUST equal a `profiles[].id` in the same entry. |
| `upgrade_state.module_profiles[].running_id` | string or null | yes | The id of the profile running on the module, or `null` when no profile is running. A non-null value MUST equal a `profiles[].id` in the same entry. |
| `upgrade_state.module_profiles[].state` | string | yes | `idle`, or `switching` while a selected profile is being activated. |

`selected_id` and `running_id` are nullable, and a non-null value that names no profile in that entry's `profiles` is invalid. How a module stages, flashes or verifies a profile is private to the Printer; the protocol reports only the inventory, the selected and running profile and the coarse `state`. Module versions are reported in `info.get_version` and, where profiles are reported, in that profile's `version` ([Canonical status fields](#canonical-status-fields)).

### Homed axes and print options

| Field | Type | Required | Description |
|---|---|---|---|
| `homed_axes` | string | no | The axes that are homed, as the lowercase letters `x`, `y` and `z` in that order; `""` when none is. Homing an axis adds its letter. Turning the motors off ([`print.motors_off`](05-commands.md#printmotors_off), or the firmware's own command) and a firmware restart remove them |
| `home_state` | string | no | The outcome of [`print.home`](05-commands.md#printhome): `"homing"` from the moment the Printer accepts it until homing ends, then `"idle"`, or `"failed"` until the next `print.home`; `"idle"` before any homing. A Printer that accepts `print.home` MUST send it. It reports `"failed"` also when the firmware disconnects or restarts during homing |
| `print_options` | object | no | The setting in effect of each print option the Printer offers and can read back, keyed by its [`print.print_option`](05-commands.md#printprint_option) field: the booleans `auto_recovery`, `sound_enable`, `nozzle_blob_detect`, `filament_tangle_detect`, `auto_switch_filament`, `air_print_detect` and `idle_heating_protection`, and `air_purification` as its integer `0` to `2` |

- A Printer that sends any of these fields MUST send it in every full snapshot, and in a diff whenever it changes. A diff carries only the `print_options` keys that changed ([Full snapshots and diffs](#full-snapshots-and-diffs)).
- When homing ends, `homed_axes` reports the homed axes.
- The Slicer reads `homed_axes` before it jogs an axis, asks its user to home an X, Y or Z axis whose letter is missing, and homes it with [`print.home`](05-commands.md#printhome) ([`print.xyz_ctrl`](05-commands.md#printxyz_ctrl)). Without `homed_axes`, it treats every axis as homed and leaves it to the Printer to refuse the jog.
- An option the Printer does not offer, or whose setting it cannot read back, has no key in `print_options`. Whether a client offers an option at all depends on its flag ([Capability flags](#capability-flags)), never on `print_options`.

A diff after homing, from a Printer whose prompt sound was just turned off:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31004","homed_axes":"xyz","home_state":"idle","print_options":{"sound_enable":false}}}
```

### Device settings

`device.settings` is an optional open object with no required children. Each named field below is an optional readback of one Printer setting; a receiver ignores unknown settings beside them, and a sender puts extension-owned settings under `print.extensions.<name>` ([Extensions](12-versioning.md#extensions)). A Printer that sends a field sends it in every full snapshot and in a diff when it changes.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.settings.save_remote_print_file_to_storage` | boolean | no | Whether files printed from a vendor's cloud service stay on the Printer's storage, the readback of [`system.print_cache_set`](05-commands.md#systemprint_cache_set) |
| `device.settings.door_open_check` | integer | no | Door-open behaviour, the readback of [`system.set_door_stat`](05-commands.md#systemset_door_stat): `0` ignore, `1` warn, `2` pause the print |
| `device.settings.lamp_close_recheck` | boolean | no | Whether turning the lamp off during a task risks disrupting AI monitoring, so the Printer warns before closing the lamp |

`print_options` reports the boolean [`print.print_option`](05-commands.md#printprint_option) switches, with `air_purification` as the one integer value. `idle_heating_protection` is controlled through `print.print_option` with `0` off and `1` on, gated by the manifest-only capability flag `support_idle_heating_protection`, and read back as the boolean `print_options.idle_heating_protection`; `true` promises control and readback, `false` means unsupported, and absent or `null` is unknown. The flag is not a status field. A Printer refuses with `result -19` an unsupported, unavailable or invalid value and reports the readback in `print_options` after the numeric ack. A Printer omits a setting it cannot read; `null` is not a value for these typed fields.

### Device hardware, power and links

Optional named status fields report the print storage medium and removable storage state, upgrade kit, power supply, filament switches and their routes, component links, and firmware channel. They are telemetry and do not replace the existing storage, timelapse, filament-slot or command rules. `device.storage.print_medium` and `device.storage.removable_state` are separate from `sdcard`, `support_send_to_sd`, free space and timelapse storage; `sdcard` remains the authoritative LAN print/send usability gate ([Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status)). `device.filament_switches` and `device.links` are complete arrays and `[]` clears each.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.storage.print_medium` | string | no | Print medium: `internal`, `removable`, `other` or `unknown`. Pairs with manifest `support_internal_storage_print`; it does not replace `sdcard`, `support_send_to_sd`, free space or timelapse storage rules. |
| `device.storage.removable_state` | string | no | Removable storage diagnostic: `absent`, `ready`, `error`, `read_only` or `unknown`. Diagnostic only; it does not replace `sdcard`, `support_send_to_sd`, `device.storage.print_medium` or timelapse storage rules. |
| `device.upgrade_kit_installed` | boolean | no | Whether an upgrade kit is installed; paired with manifest `support_upgrade_kit`. |
| `device.power` | object | no | Open power object; `input_voltage_v` is optional, so a diff may carry only that child and merge with the stored object. |
| `device.power.input_voltage_v` | number | no | Positive input voltage in volts, the canonical power measurement; omit when unknown. |
| `device.filament_switches` | array of object | no | Complete list of physical filament switches present or known; `[]` clears. Each switch has a unique id. |
| `device.filament_switches[].id` | string | yes | Non-empty switch id, unique within the array. |
| `device.filament_switches[].installed` | boolean | yes | Whether the switch is installed. |
| `device.filament_switches[].calibration` | string | yes | `idle`, `running` or `unknown`. |
| `device.filament_switches[].routes` | array of object | yes | Complete routes of the switch; `port` values are unique within the switch. |
| `device.filament_switches[].routes[].port` | string | yes | Non-empty port name. |
| `device.filament_switches[].routes[].filament_present` | boolean | no | Whether filament is present on the route when known. |
| `device.links` | array of object | no | Complete list of link states; `[]` clears. Each `(kind, id)` pair is unique. |
| `device.links[].kind` | string | yes | `toolhead` or `material_unit`. |
| `device.links[].id` | string | yes | Non-empty link/component id. |
| `device.links[].state` | string | yes | `online`, `offline`, `fault` or `unknown`. |
| `device.firmware` | object | no | Open firmware object; `build_channel` is optional. |
| `device.firmware.build_channel` | string | no | `engineering` or `production`, the canonical firmware channel; omit when unknown. |

`device.storage.removable_state` is diagnostic only: `ready` never substitutes for `sdcard: true`, and `absent`, `error` or `read_only` does not alone forbid a print when usable storage keeps `sdcard: true`. `device.extruder.info[].filam_bak` stays empty-only (`[]` or omitted); do not use it as a backup list. Interchangeable refill candidates use `ams.backup_groups` ([Backup groups](06-filament.md#backup-groups)). Filament-switch routes carry unique ports and optional `filament_present` sensors; switch ids are unique. Existing job mapping remains forbidden in status, and validity markers are omitted. Transport flags map to existing commands such as `print.home`, `print.xyz_ctrl` and `print.set_bed_temp` or remain internal or omitted; they add no status fields.

### Device modes and extension modules

Optional status fields report the current device mode and installed extension modules. The manifest advertises supported modes in `capabilities.device_modes[]` and extension kinds in `capabilities.extension_types[]`. The current mode does not define how laser or cutting jobs execute or which interlocks they require: OPCP leaves job execution and interlocks for non-FDM modes out of scope, and a non-FDM mode is not a promise of laser/cutting job support.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.mode` | string | no | Current device mode: `fdm`, `laser`, `cutting` or `unknown`. `device.type` is not canonical status. |
| `device.extension_modules` | array of object | no | Complete array of extension modules present or known; `[]` clears. Sending an array replaces the stored list whole. Each entry has a unique `id`. |
| `device.extension_modules[].id` | string | yes | Non-empty module id, unique within the array. |
| `device.extension_modules[].kind` | string | yes | `cutter`, `laser`, `fan` or `other`. |
| `device.extension_modules[].model` | string | no | Display model. |
| `device.extension_modules[].mount_state` | string | no | `not_mounted`, `mounted`, `missing_module` or `missing_cable`. |
| `device.extension_modules[].calibration_state` | string | no | Calibration category: `none`, `initial` or `mount`. It names a category, not completion of calibration. |

`device.extension_modules` travels complete and `[]` clears it. `calibration_state` never means calibration has completed; a client may offer calibration but does not treat `mount` or `initial` as done. `device.ext_tool` and packed extension structures are not part of OPCP status ([Canonical status fields](#canonical-status-fields)).

### Airflow

`device.airflow` is an optional open object reporting the effective airflow mode, cooling-filter selection and non-standard actuator inventory. A Printer that sends it sends the object in every full snapshot and in a diff when it changes; `modes` and `parts` are arrays and travel complete, replacing the stored arrays when present. The fixed fan indices `1`, `2` and `3`, `fan_gear`, the fan speed strings, `print.set_fan` and `print_options.air_purification` remain canonical for the existing fans and keep their meanings; `device.airflow.parts[]` describes non-standard actuators only and does not define those fans ([Fans, speed and lights](#fans-speed-and-lights), [`print.set_fan`](05-commands.md#printset_fan)).

| Field | Type | Required | Description |
|---|---|---|---|
| `device.airflow.mode` | string | no | Effective mode: `cooling`, `heating`, `exhaust`, `full_cooling` or `unknown`. |
| `device.airflow.cooling_filter_enabled` | boolean | no | Whether the cooling-mode filter is selected; only meaningful in `cooling` mode and under `support_cooling_filter`. |
| `device.airflow.modes` | array of object | no | Advertised modes available to [`print.set_airflow`](05-commands.md#printset_airflow), with `{mode, manual_parts, off_parts}`. `mode` values are unique; `manual_parts` and `off_parts` are unique arrays of `parts[].id` strings and MUST be disjoint; every listed id MUST name a part. Parts not listed in a mode are automatic. |
| `device.airflow.modes[].mode` | string | yes | `cooling`, `heating`, `exhaust` or `full_cooling`. |
| `device.airflow.modes[].manual_parts` | array of string | yes | Part ids run manually in this mode; unique and disjoint from `off_parts`. |
| `device.airflow.modes[].off_parts` | array of string | yes | Part ids forced off in this mode; unique and disjoint from `manual_parts`. |
| `device.airflow.parts` | array of object | no | Actuator parts; `id` values are unique within the array. |
| `device.airflow.parts[].id` | string | yes | Non-empty part id referenced by mode policies. |
| `device.airflow.parts[].kind` | string | yes | `fan` or `damper`. |
| `device.airflow.parts[].function` | string | yes | Non-standard actuator function: `controller`, `recirculation`, `filter`, `chamber_damper`, `recirculation_damper`, `top_damper` or `other`. Standard fans are reported and controlled by the existing fixed fan fields and commands, not as airflow parts. |
| `device.airflow.parts[].tool_id` | string | no | Tool id `"T0"`, `"T1"`, … for a tool-specific part; must name a reported tool. |
| `device.airflow.parts[].state_percent` | integer | no | Effective actuator percentage, `0` to `100`. `0` is off and may be below `min_percent`; the actuator does not run below its minimum. |
| `device.airflow.parts[].min_percent` | integer | no | Lowest running percentage, `0` to `100`; no greater than `max_percent`. |
| `device.airflow.parts[].max_percent` | integer | no | Highest running percentage, `0` to `100`. |

Raw vendor airflow mode numbers, submodes, packed part ids and `255` sentinels are not canonical status; use these named fields, and do not infer or publish a canonical mode from unverified numerical translation. A vendor sub-mode polarity is unverified: only a verified adapter translation may map raw vendor airflow values to `device.airflow.mode` and policy. Raw mode numbers and packed ids remain forbidden in optional fields.

### Console output

A Printer SHOULD report what its firmware and its own service print, for clients that show a console. The lines travel in `console`, the oldest first. They are a history and not a state, so `console` follows rules of its own: a diff carries only the new lines, and a client adds them to those it has.

`console` is an optional part of a report. A report without it has no line to report, and says nothing else. No flag tells whether a Printer reports its console: a client offers one for every Printer.

| Field | Type | Required | Description |
|---|---|---|---|
| `console` | array of object | no | In a full snapshot the latest lines, in a diff the new lines only. It has at least one line, and is left out when there is none |
| `console[].t` | integer | **yes** | The time the Printer received the line from the firmware, or printed it itself, in UTC milliseconds. A line keeps its time when a later full snapshot carries it again |
| `console[].txt` | string | **yes** | The text of one line, without a line break. A mark that the firmware puts in front of a line to tell its kind or its level is left out; the rest is as printed |
| `console[].lvl` | string | no | `error` or `warning` for a line that the firmware or the service prints as one. `info`, or no `lvl`, for every other line |
| `console[].src` | string | no | Who printed the line: `service` for the Printer's own service; `firmware`, or no `src`, for the printer firmware |

For the Printer:

- A full snapshot SHOULD carry the latest lines, so that a client that connects shows what was printed before. The latest 100 are enough.
- A diff with `console` MUST carry nothing else in `print` beside `command`, `msg` and `sequence_id`. A change of state travels in a diff of its own, so a client can add the lines and leave its copy of the state alone.
- A diff carries only lines printed after those of the reports before it, a full snapshot included.
- New lines SHOULD go out at once, those printed together in one diff. Ten such diffs a second are enough.
- A Printer keeps a report within its [size limit](03-message-envelope.md#size-limits) by leaving lines out of it: the oldest ones in a full snapshot, and in a diff the newest ones, which follow in the next diff.
- A lost diff with `console` needs no full snapshot. The lines return with the next one, if they are still among the latest.

For the client:

- A client takes `console` from the report itself and never from its merged copy, in which the last lines would seem to be printed again with every later diff.
- The lines of a full snapshot replace those the client has; it MAY keep the ones older than the snapshot's first line. A full snapshot without `console` changes none of them. The lines of a diff go after those it has. The order is that of the list, because lines that the firmware printed together have the same `t`.
- `txt` and `src` are for people. A client shows them as plain text, never as markup. It MAY filter the lines it shows by them, for example to hide temperature reports, and decides nothing else by them. A `lvl` it does not know counts as `info`.
- A line names no command, and the commands that clients send are not in the list. A line at `error` does not say that a job stopped: `gcode_state` and `print_error` do ([Print state machine](#print-state-machine), [Errors](#errors)).

A diff with a temperature report, a move that the firmware refused, and a line of the Printer's own service:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31005","console":[{"t":1763020804120,"txt":"B:24.5 /0.0 T0:25.4 /0.0"},{"t":1763020804480,"txt":"Must home axis first","lvl":"error"},{"t":1763020804910,"txt":"drying did not start: the unit is busy","lvl":"error","src":"service"}]}}
```

### Fields defined in other chapters

| Field | Type | Required | Description |
|---|---|---|---|
| `ams`, `vir_slot` | object, array | no | Level 5, the slot group ([The slot group](06-filament.md#the-slot-group)). `ams.ams[]` lists the units present with their trays, including optional named drying-fan telemetry `dry_fan1_on` and `dry_fan2_on` ([Units](06-filament.md#units)) and optional zone telemetry in `zone_info[]` ([Drying zones](06-filament.md#drying-zones)), and `vir_slot[]` holds one spool holder per tool. A Printer that implements level 5 MUST send the group in every full snapshot, also without a multi-material unit |
| `ipcam`, `xcam` | object | no | Defined in [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam). `ipcam.recording` reports recording active now, distinct from the configured `ipcam_record` policy; `ipcam.virtual_camera` reports whether virtual-camera mode is enabled. `xcam` carries the detector states and sensitivities; `spaghetti_detector` remains the alias of `printing_monitor` |
| `device.cam.tl_free_kb`, `device.cam.tl_total_kb` | integer | no | The free and the total room, in KiB, of the storage the Printer saves timelapse videos to, from a Printer that offers the timelapse storage check ([Timelapse storage](08-camera.md#timelapse-storage)); when both are present, `tl_free_kb` is no greater than `tl_total_kb` |
| `device.cam.has_timelapse_kit` | boolean | no | The Printer has the timelapse hardware kit ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `s_obj` | array of integer | no | The objects of the current job that the Printer skips, by their `identify_id` in the job's project, which [`print.skip_objects`](05-commands.md#printskip_objects) takes ([Objects of a job](07-files-and-print-jobs.md#objects-of-a-job)), the whole list each time; `[]` when it skips none, such as after a new job starts. A client replaces its list with each one it receives and shows those objects as skipped |
| `cali_version` | integer | no | Version of the Printer's pressure-advance table, at the top level of the `print` object, changed whenever the table changes. `0` or more: the Printer keeps a table and accepts `print.extrusion_cali_get`, `print.extrusion_cali_set` and `print.extrusion_cali_del`; a client reads the whole table again on each change. Absent means no table ([Calibration](05-commands.md#calibration)) |
| `extensions` | object | no | The live state of the Printer's extensions, one object per extension under its name ([The `extensions` object](12-versioning.md#the-extensions-object)). OPCP defines no key inside an extension |

### Additional job and motion fields (optional)

A Printer MAY send these fields for any client that shows them. The Slicer reads none of them.

| Field | Type | Required | Description |
|---|---|---|---|
| `print_duration` | integer | no | Elapsed print time, seconds |
| `fila_used_mm` | number | no | Filament used in this job, mm |
| `flow_factor` | number | no | Flow multiplier (1.0 = 100 %) |
| `spd_now` | number | no | Toolhead speed, mm/s |

## Canonical status fields

Canonical named fields are OPCP. Existing canonical fields stay authoritative; do not encode canonical data as packed or vendor-specific fields, and do not define a duplicate or alias where a canonical field exists. Extension state and capabilities have their own place in status and the manifest, and extensions send commands through `system.ext_cmd` ([Extensions](12-versioning.md#extensions), [The `extensions` object](12-versioning.md#the-extensions-object), [`system.ext_cmd`](05-commands.md#systemext_cmd)); OPCP does not inspect the contents of an extension's entry.

The following representations are not part of OPCP status:

- Job-scoped filament mapping: `print.mapping`, `print.filament_mapping` and `print.ams_mapping`; the only canonical home is `filament_mapping` on a print start ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)).
- Nested job representation: `print.job`, `print.job.job_state` and top-level `print.job_state` are not OPCP status; use `gcode_state` and flat job fields ([Job and progress](#job-and-progress)).
- AMS masks and packed unit `info`, including `ams_exist_bits`, `tray_exist_bits`, `tray_read_done_bits`, `tray_reading_bits`, `tray_is_bbl_bits`, `tray_now`, `tray_tar` and `ams.ams[].info` ([Slot identity](06-filament.md#slot-identity)).
- Packed temperature, home and nozzle fields such as `device.bed_temp`, `device.ctc`, `home_flag`, `cfg`, `fun`, `fun2`, `aux`, `stat`, `bambu_additive` and the private rack/nozzle fields in [Nozzle status](#nozzle-status). Existing canonical packed fields such as `device.extruder.state`, `device.extruder.info[].temp` and `info`, `fan_gear` and `ams_status` remain valid.
- Vendor sentinel collisions: `device.fila_switch.out` `14` (`0xE`) is a vendor sentinel, not tool 14.

Drying zones use the canonical topology `zones[]`, status `zone_info[]` and `print.ams_zone_drying` model with no averages; zone temperature ranges are optional overrides that inherit the unit range when omitted; idle heating protection is controlled by `print.print_option` and read back in `print_options`, `door_open_check` and `save_remote_print_file_to_storage` read back the settings of `system.set_door_stat` and `system.print_cache_set`, and `lamp_close_recheck` remains readback-only.

## Version reporting (`info.get_version`)

The reply lists the Printer's firmware modules. The Slicer treats the device as ready only once a reply with at least one module has arrived ([Initial synchronisation](#initial-synchronisation)).

```json
{ "info": { "command": "get_version", "sequence_id": "20003" } }
```

```json
{
  "info": {
    "command": "get_version",
    "sequence_id": "20003",
    "result": 0,
    "module": [
      { "name": "ota", "sw_ver": "1.4.2", "product_name": "Example Printer", "visible": true },
      { "name": "mcu", "sw_ver": "v0.12.0-155-g4cfa266e", "hw_ver": "", "sn": "<mcu-serial>", "product_name": "stm32h723xx", "visible": true }
    ]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"get_version"` |
| `sequence_id` | string | yes | Echo of the request |
| `result` | integer | yes | `0` on success, as on every reply ([Reply fields](03-message-envelope.md#reply-fields)) |
| `module` | array of object | yes | At least one entry. Each successful reply replaces the previous list; a failed one leaves it as it was |
| `module[].name` | string | yes | Module id, unique within the list. `ota` is the main firmware: its `sw_ver` is the Printer's firmware version |
| `module[].sw_ver` | string | yes | Version string. An empty value can make a client request the version again (below) |
| `module[].sn` | string | SHOULD | Module serial. A module other than `ota` and `xm` without a non-empty `sn` can make a client request the version again (below) |
| `module[].hw_ver`, `module[].product_name` | string | no | Display data |
| `module[].visible` | boolean | no | Module meant to be shown to the user |
| `module[].new_ver`, `module[].sw_new_ver` | string | no | Available version |
| `module[].flag` | integer | no | Firmware flag |

A module field of another type than the table gives (for example a numeric `sw_ver` or a string `flag`) can leave a client without a module list, so it never treats the Printer as ready.

If a module has an empty `sw_ver`, or a module other than `ota` and `xm` has an empty `sn`, a client may request `info.get_version` again, a bounded number of times. A reply with a negative `result` ends the requests. A Printer that reports a single `ota` module needs no `sn` and never triggers them.

## Capability reporting (`info.get_capabilities`)

The capability manifest tells the Slicer which optional features the Printer has, each as a documented flag or named extension entry, and describes its hardware in `capabilities.topology` ([Topology](06-filament.md#topology)). It lists no commands: a Printer answers a command it does not implement with `-19`, and a client sends a command with a documented gate only when every condition that gate names holds, including the flag value or the extension membership it names ([Command gating](#command-gating)). The manifest also lists every extension the Printer has in its `extensions` object ([Extensions](12-versioning.md#extensions)). The Slicer requests it at every connect, as the fourth message of the connect sequence, and the Printer publishes it again, unasked, whenever it changes ([Manifest lifetime](#manifest-lifetime)). The reply is the manifest merged into a success ack.

Fields marked **yes** in the table below MUST be in every manifest. The `info.get_capabilities` reply SHOULD validate against the message schema `orca_printer_comm_v1_1.schema.json`, which is published with this specification and checks a reply with `result` `0` as a manifest ([Conformance artifacts](13-conformance.md#conformance-artifacts)); this text is normative, and where the schema and this text differ, the text wins. Keys this section does not define are allowed; a client ignores the ones it does not recognise.

```json
{ "info": { "command": "get_capabilities", "sequence_id": "20004" } }
```

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "agent_id": "example-firmware",
    "capabilities": {
      "flags": {
        "support_filament_slots": true,
        "support_fms": false,
        "support_filament_mapping": false,
        "support_send_to_sd": true,
        "support_bed_leveling": 2,
        "support_chamber": true,
        "support_chamber_temp_edit": { "min": 0, "max": 60 },
        "support_aux_fan": true,
        "support_chamber_fan": false,
        "support_first_layer_inspect": null,
        "support_timelapse": null,
        "support_ai_monitoring": null
      },
      "topology": {
        "tools": [ { "id": "T0", "part_fan": true } ],
        "material_units": []
      }
    }
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command`, `sequence_id`, `result` | | yes | Standard ack fields, with `sequence_id` echoed |
| `protocol_version`, `schema_version` | string | yes | `"1.1.0"`, three dotted numbers. Informational |
| `agent_id` | string | no | Implementation id |
| `capabilities.flags` | object | no | Feature flags named `support_` followed by lower-case letters, digits and `_`, valued boolean, integer, object or `null`. [Capability flags](#capability-flags) defines each flag, and [Command gating](#command-gating) gives the commands they gate |
| `capabilities.calibration` | object | no | Optional calibration capabilities: `pa_auto_method` is `standard` or `slot_aware`, or `null` when unknown; absent means unknown. It is informational and does not change the `support_pa_calibration` gate ([Capability advertisement](06-filament.md#capability-advertisement), [Calibration](05-commands.md#calibration)) |
| `capabilities.device_modes` | array of string | no | Optional unique subset of `fdm`, `laser` and `cutting`: the device modes the Printer supports ([Device modes and extension modules](#device-modes-and-extension-modules)) |
| `capabilities.extension_types` | array of string | no | Optional unique subset of `cutter`, `laser`, `fan` and `other`: extension module kinds the Printer supports ([Device modes and extension modules](#device-modes-and-extension-modules)) |
| `capabilities.topology` | object | for level 5 | The hardware: the tools, the units and which tools each unit can feed ([Topology](06-filament.md#topology)). A Printer that implements level 5 MUST send it; status names units and tools only by id |
| `capabilities.machine_model` | object | no | `{name, model_id}`, the printer's model as its operator declared it. A client takes the Printer's model from a non-empty `model_id`, which follows the rules for `model_id` in [Device identity](01-discovery.md#device-identity) and SHOULD equal the one discovery carries: it looks the value up among the models it knows, and one it does not recognise leaves the Printer's model unknown, even when discovery named a known one, so the client makes no model check before a print. An absent or empty `model_id` leaves the model as it was. `name` is informational |
| `extensions` | object | no | Every extension the Printer has, one object per extension under its name, with the extension's capabilities ([The `extensions` object](12-versioning.md#the-extensions-object)). OPCP defines no key inside an extension |

Flags follow a tristate contract. `true`, `false`, an integer or an object is authoritative. `null` or an absent key means unknown. In status, whose diffs leave keys out, a receiver keeps what it knew. A manifest is always sent whole, so a flag that is unknown in the newest manifest opens no gate, unless the gate also accepts the flag's status value ([Command gating](#command-gating)), as each gate that the [command summary](05-commands.md#summary) marks *manifest or status* does. A Printer MUST NOT send `false` to mean "unknown".

### Command gating

A client gates these commands on the manifest:

| Command | Sent only when |
|---|---|
| `print.ams_filament_setting` | `support_filament_slots` is `true`; writes carrying `cols` and `ctype` additionally require `support_manual_multicolor` `true` ([Slot editing](06-filament.md#slot-editing)) |
| `pa_profile_mode`, `external_change_assist` on `print.project_file` and `print.gcode_file` | their manifest flags `support_pa_profile_mode` and `support_external_change_assist` are `true` ([Job options](07-files-and-print-jobs.md#job-options)) |
| `print.ams_change_filament`, `print.ams_control`, `print.ams_user_setting`, `print.auto_stop_ams_dry` | `support_fms` is `true` ([Box control](06-filament.md#box-control-and-maintenance-commands)) |
| `print.ams_get_rfid` | `support_fms` is `true`, for a slot of a unit whose `material_units[]` entry has `rfid` `true` |
| `filament_mapping` on `print.project_file` and `print.gcode_file` | `support_filament_mapping` is `true` |
| Each job option on `print.project_file` and `print.gcode_file` | its flag offers it ([Job options](07-files-and-print-jobs.md#job-options)) |
| `paths` on `files.delete` and `files.metadata` | `support_files_batch` is `true` ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)) |
| `info.delete_print_history` | `support_print_history_delete` is `true` ([`info.delete_print_history`](05-commands.md#infodelete_print_history)) |
| `print.set_airflow` | `support_airflow_control` is `true` (manifest), for a mode advertised in status `device.airflow.modes[]`; `cooling_filter_enabled` additionally requires `support_cooling_filter` `true` and mode `cooling` ([Airflow](#airflow)) |
| `print.close_air_filt` | `support_air_purification` is `1` or more, while status `stg_cur` is `66` |
| `print.ams_filament_drying` | `support_remote_dry` is `true`, for a unit whose `material_units[]` entry has `dryer` `true` (unit-wide only) |
| `print.ams_zone_drying` | `support_zone_drying` is `true`, for a topology zone whose parent `material_units[]` entry has a matching `zones[]` entry with `dryer` `true` ([Drying zones](06-filament.md#drying-zones)) |
| `upgrade.consistency_confirm` | `support_consistency_recovery` is `true` (manifest), status `upgrade_state.consistency_request` is `true`, no update is in progress, the user agrees, and no mandatory update takes precedence ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |
| `camera.ipcam_timelapse` | `support_timelapse` is `true` (manifest or status) |
| `camera.ipcam_get_media_info`, `camera.ipcam_delete_oldest_timelapse` | `support_timelapse` is `true` (manifest or status), before a print that records a timelapse |
| `print.skip_objects` | `support_skip_objects` is `true`, while a job started with `print.project_file` runs whose plate has `label_object_enabled` `true` |
| `print.extrusion_cali`, `print.extrusion_cali_get_result` | `support_pa_calibration` is `1` or more |
| `print.flowrate_cali`, `print.flowrate_get_result` | `support_flow_ratio_calibration` is `true` |
| `system.set_door_stat` | `support_door_check` is `true` |
| `system.ext_cmd` | the manifest's `extensions` lists the extension the command is for |

Other flags gate other commands, as the [Capability flags](#capability-flags) table and the [command summary](05-commands.md#summary) give them. A client may send every other command without a gate, so a Printer answers a command it does not implement `-19` ([What a Printer must do](05-commands.md#what-a-printer-must-do), item 7).

For flags that may appear in both places, a Printer SHOULD report identical values in the manifest and in `push_status`; manifest-only flags appear only in the manifest, and a client applies both values when known.

### Manifest lifetime

A client requests the manifest at every connect, and again until it has a usable reply, one with `result` `0`. Until then it sends no gated command, because a reply with a negative `result` advertises nothing. The manifest holds until the Printer sends another. Whenever anything in it changes, a flag, the model, the topology ([Topology changes](06-filament.md#topology-changes)) or the list of extensions, the Printer MUST publish the whole new manifest on the report topic without being asked: the `info` message of a usable reply, `command` `get_capabilities` and `result` `0`, without a `sequence_id`, because no request asked for it. It MUST publish it before the first status report that reflects the change. The report topic delivers messages in the order the Printer publishes them, so a client holds the new manifest before it reads status that depends on it.

```json
{"info":{"command":"get_capabilities","result":0,"protocol_version":"1.1.0","schema_version":"1.1.0","capabilities":{"flags":{"support_filament_slots":true,"support_fms":false,"support_filament_mapping":false,"support_send_to_sd":true},"topology":{"tools":[{"id":"T0","part_fan":true}],"material_units":[{"ams_id":0,"model":"Box 4","lane_count":4,"feeds":["T0"],"dryer":false,"rfid":false}]}}}}
```

A client replaces its manifest with every usable one it receives, a reply or not, and from then on gates by the new flags and extension membership; a command it sent under the old manifest for a feature that is gone is answered `-19`, and it drops the stored state of any extension the new manifest does not list ([The `extensions` object](12-versioning.md#the-extensions-object)). It keeps at most one `info.get_capabilities` request in flight, and requests the manifest again when status names a unit or a tool its topology does not describe, as it can between connecting and the reply.

### Capability flags

Each flag says the Printer has a feature, and for most of them which command or field it then accepts. A Printer reports each flag it knows in `push_status` and repeats it, with the same value, in the manifest's `capabilities.flags`; a flag the table marks *manifest* is reported in the manifest only and is not repeated as a status field, and a client reads it from the latest manifest only, because it describes how the Printer is built and changes only with a new manifest. It sends `true` only for a feature it implements and `false` when it knows it lacks it, and leaves the flag out, or sends `null`, while it does not know. A client treats an absent or `null` flag as not supported until it learns otherwise. The [command summary](05-commands.md#summary) names the gate of each command. The table lists every flag: a capability of an extension goes in the `extensions` object instead ([Extensions](12-versioning.md#extensions)).

| Flag | Type | What it says about the Printer |
|---|---|---|
| `support_filament_slots` | boolean, manifest | Stores slot records and accepts [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) ([Capability advertisement](06-filament.md#capability-advertisement)) |
| `support_manual_multicolor` | boolean, manifest | With `support_filament_slots` `true`, accepts `cols` and `ctype` manual multicolour metadata on [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record), and promises the stored metadata is echoed and reported; `false` unsupported, absent or `null` unknown. Writes without `cols`/`ctype` do not require it |
| `support_fms` | boolean, manifest | Bridges the physical filament commands: `print.ams_change_filament`, `print.ams_control`, `print.ams_user_setting`, `print.ams_get_rfid` and `print.auto_stop_ams_dry` ([Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control)) |
| `support_filament_mapping` | boolean, manifest | Accepts `filament_mapping` on `print.project_file` and `print.gcode_file` ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)) |
| `support_remote_dry` | boolean, manifest | Accepts unit-wide [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) for every unit whose `material_units[]` entry has `dryer` `true`; it does not gate zone drying |
| `support_zone_drying` | boolean, manifest | Accepts [`print.ams_zone_drying`](06-filament.md#printams_zone_drying--dry-a-unit-zone) for every topology zone with `dryer` `true`; manifest-only |
| `support_consistency_recovery` | boolean, manifest | Accepts [`upgrade.consistency_confirm`](05-commands.md#upgradeconsistency_confirm) and reports `upgrade_state.consistency_request` truthfully; `true` promises control and the readback, `false` means unsupported, and absent or `null` is unknown. Manifest-only ([Firmware and upgrade](05-commands.md#firmware-and-upgrade), [Firmware update state](#firmware-update-state)) |
| `support_air_purification` | integer, manifest | `0` none. `1`: purifies the chamber air after a print by filtering it inside the build space, reporting `stg_cur` `66`; stops it on [`print.close_air_filt`](05-commands.md#printclose_air_filt); accepts [`print.print_option`](05-commands.md#printprint_option) `air_purification` `0` and `1`. `2`: as `1`, and can also exhaust the air out of the Printer, `air_purification` `2` |
| `support_airflow_control` | boolean, manifest | Accepts [`print.set_airflow`](05-commands.md#printset_airflow) for modes advertised in `device.airflow.modes[]` and reports effective `device.airflow` state; `true` promises control and readback, `false` unsupported, absent or `null` unknown ([Airflow](#airflow)) |
| `support_cooling_filter` | boolean, manifest | Accepts `cooling_filter_enabled` on [`print.set_airflow`](05-commands.md#printset_airflow) with `mode` `cooling` and reports `device.airflow.cooling_filter_enabled`; `true` promises control and readback, `false` unsupported, absent or `null` unknown |
| `support_send_to_sd` | boolean | Accepts files sent to its storage ([Files and print jobs](07-files-and-print-jobs.md)) |
| `support_files_batch` | boolean, manifest | Accepts `paths`, several files in one request, on `files.delete` and `files.metadata` ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)) |
| `support_print_history_delete` | boolean, manifest | Deletes jobs from its print history on [`info.delete_print_history`](05-commands.md#infodelete_print_history) |
| `support_bed_leveling` | integer | `0` none, `1` on/off, `2` automatic. `1` or more: `print.calibration` bit 1 levels the bed, and a print start takes `auto_bed_leveling` `0` and `1`, and `2` at `2` ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_chamber` | boolean | The build space is enclosed |
| `support_chamber_temp_edit` | boolean, or `{min, max}` in the manifest; in `push_status` with `support_chamber_temp_edit_range` `[min, max]` | Accepts `print.set_ctt` within the range |
| `support_aux_fan`, `support_chamber_fan` | boolean, manifest | Has the auxiliary or the chamber fan, which [`print.set_fan`](05-commands.md#printset_fan) sets as `fan_index` `2` or `3` |
| `support_timelapse` | boolean | Records timelapses, reported in `ipcam.timelapse`; accepts `camera.ipcam_timelapse`, which turns recording on and off for jobs that do not say, and the `timelapse` job option ([Job options](07-files-and-print-jobs.md#job-options)), and answers the timelapse storage check ([Camera control commands](08-camera.md#camera-control-commands), [Timelapse storage](08-camera.md#timelapse-storage)) |
| `support_remote_liveview` | boolean, manifest | Availability of remote live view; informational only, carrying no credentials, endpoints or new command, and not gating `ipcam.streams` or weakening its security rules ([Camera](08-camera.md#other-camera-signals)) |
| `support_remote_file_transfer` | boolean, manifest | Availability of remote file transfer; informational only, not credentials, endpoints or a new command; LAN transfers and their `X-Api-Key` rules are unchanged ([Files and print jobs](07-files-and-print-jobs.md#file-commands-and-transfers)) |
| `support_model_download` | boolean, manifest | Availability of model download; informational only, not credentials, endpoints or a new command |
| `support_internal_storage_print` | boolean, manifest | The Printer can print from internal storage; pairs with `device.storage.print_medium`, stays separate from `sdcard`/free-space and timelapse storage rules ([Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status)) |
| `support_upgrade_kit` | boolean, manifest | The Printer supports an upgrade kit and may report `device.upgrade_kit_installed`; informational, no new command |
| `support_internal_timelapse` | boolean, manifest | Has internal timelapse recording capability ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect` | boolean | Accepts `xcam.xcam_control_set` for `first_layer_inspector`, `printing_monitor` and `buildplate_marker_detector` respectively |
| `support_xcam_pileup_detector` | boolean, manifest | Accepts `xcam.xcam_control_set` module `pileup_detector`; reports `xcam.pileup_detector` and `xcam.pileup_detector_sensitivity` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_clump_detector` | boolean, manifest | Accepts `xcam.xcam_control_set` module `clump_detector`; reports `xcam.clump_detector` and `xcam.clump_detector_sensitivity`; distinct from `support_nozzle_blob_detect` and `print_options.nozzle_blob_detect` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_airprint_detector` | boolean, manifest | Accepts `xcam.xcam_control_set` module `airprint_detector`; reports `xcam.airprint_detector` and `xcam.airprint_detector_sensitivity`; distinct from `support_air_print_detect` and `print_options.air_print_detect` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_plate_offset_switch` | boolean, manifest | Accepts `xcam.xcam_control_set` module `plate_offset_switch`; reports `xcam.plate_offset_switch` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_fod_check` | boolean, manifest | Accepts `xcam.xcam_control_set` module `fod_check`; reports `xcam.fod_check` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_model_movement_check` | boolean, manifest | Accepts `xcam.xcam_control_set` module `model_movement_check`; reports `xcam.model_movement_check` ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_lidar_calibration` | boolean | With `support_ai_monitoring`: accepts `print.calibration` bit 0 |
| `support_nozzle_blob_detect`, `support_air_print_detect` | boolean, manifest | Accepts the firmware `print.print_option` `nozzle_blob_detect` and `air_print_detect` respectively; these are distinct from the camera `xcam` `clump_detector` and `airprint_detector` states |
| `support_auto_recovery_step_loss`, `support_prompt_sound`, `support_filament_tangle_detect`, `support_filament_backup` | boolean | Accepts `print.print_option` `auto_recovery`, `sound_enable`, `filament_tangle_detect` and `auto_switch_filament` respectively |
| `support_idle_heating_protection` | boolean, manifest | Accepts [`print.print_option`](05-commands.md#printprint_option) `idle_heating_protection` `0` and `1` and promises the boolean readback in `print_options.idle_heating_protection`; unsupported, unavailable or invalid writes are refused with `result -19` ([Device settings](#device-settings)) |
| `support_update_remain` | boolean | Accepts `print.ams_user_setting` `calibrate_remain_flag` |
| `support_1080dpi` | boolean | Accepts `camera.ipcam_resolution_set` `"1080p"` |
| `support_cloud_print_only` | boolean | Accepts prints only through a vendor's cloud service; a client does not upload over the LAN |
| `support_motor_noise_cali`, `support_high_tempbed_calibration`, `support_clump_position_calibration` | boolean | Accepts `print.calibration` bits 3, 5 and 6 respectively |
| `support_nozzle_offset_calibration` | integer | `0` none, `1` on/off, `2` automatic. `1` or more: accepts `print.calibration` bit 4, and a print start takes `nozzle_offset_cali` `0` and `1`, and `2` at `2` ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_user_preset` | boolean | Stores any `tray_info_idx`, user presets included |
| `support_refresh_nozzle` | boolean | Accepts `print.refresh_nozzle` |
| `support_save_remote_print_file_to_storage` | boolean | Accepts `system.print_cache_set` |
| `support_skip_objects` | boolean, manifest | Skips objects of a running `print.project_file` job on [`print.skip_objects`](05-commands.md#printskip_objects), by their `identify_id`, and reports them in `s_obj` |
| `support_pa_calibration` | integer, manifest | `0` none, `1` on/off, `2` automatic. `1` or more: runs pressure-advance calibration, accepting [`print.extrusion_cali`](05-commands.md#printextrusion_cali) and `print.extrusion_cali_get_result`, and a print start takes `extrude_cali_flag` `0` and `1`, and `2` at `2` ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_pa_profile_mode` | boolean, manifest | Accepts the `pa_profile_mode` job option on [`print.project_file`](07-files-and-print-jobs.md#printproject_file) and [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file); `shared` is scoped to tools with compatible material and nozzle type, and automatic flow-dynamics calibration takes precedence; `true` promises control, `false` unsupported, absent or `null` unknown |
| `support_external_change_assist` | boolean, manifest | Accepts the `external_change_assist` job option on [`print.project_file`](07-files-and-print-jobs.md#printproject_file) and [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file); `true` promises control, `false` unsupported, absent or `null` unknown |
| `support_flow_ratio_calibration` | boolean, manifest | Runs flow-ratio calibration: accepts [`print.flowrate_cali`](05-commands.md#printflowrate_cali) and `print.flowrate_get_result` |
| `support_door_check` | boolean, manifest | Senses its door opening, and accepts [`system.set_door_stat`](05-commands.md#systemset_door_stat) |
| `support_tool_select` | boolean, manifest | Has two to fifteen tools, each reachable with [`print.select_extruder`](05-commands.md#printselect_extruder) (below) |
| `support_print_all`, `support_print_without_sd`, `support_tunnel_mqtt`, `support_ams_humidity`, `support_command_ams_switch`, `support_flow_calibration`, `support_auto_flow_calibration`, `support_chamber_temp_display`, `support_chamber_temp_switch_heating`, `support_build_plate_marker_detect_type` | — | Reserved, with no meaning in OPCP 1.1. A Printer leaves them out |

A Printer sends `support_tool_select: true` only when it has two to fifteen tools and can switch to each of them with `print.select_extruder`, and `false` when it knows that this does not hold: one tool, more than fifteen, or a tool it cannot switch to. Until it knows, for example before it has read its firmware's configuration, it leaves the flag out. The flag says nothing about the moment: a Printer that sends `true` still refuses a switch while a job is printing or paused ([`print.select_extruder`](05-commands.md#printselect_extruder)).

The flat job fields and named status fields in this chapter, including `device.settings`, the camera storage fields and `upgrade_state.module_profiles`, add no command gate of their own; where a field has a documented manifest-only capability flag (such as `support_idle_heating_protection`, `support_internal_timelapse`, `support_zone_drying`, `support_consistency_recovery` or the `support_xcam_*` flags), that flag remains manifest-only and is not repeated as a status field. A flag that gates a command names its gate in the [command summary](05-commands.md#summary). A client ignores fields it does not know, and extension data stays under the named `extensions` object ([Compatibility within 1.x](12-versioning.md#compatibility-within-1x), [Extensions](12-versioning.md#extensions)).

## Health and self-diagnosis

Printer health items may be reported in `hms` as defined above. An HTTP, socket or authentication request failure is not automatically a device condition or HMS item.

## Implementation checklist

- [ ] Publish `{"print":{"command":"push_status",...}}` on `device/{device_id}/report`, with `msg` as the integer `0` or `1` and `sequence_id` as a numeric string from one counter of your own, `30000`–`999999999`, left off the idle keep-alive. Never put a `result` field in it. Publish reports and replies preferably at QoS 0.
- [ ] Answer every `pushing.pushall` with a full snapshot (`msg: 0`), and compute later diffs against that snapshot. Never answer `pushall`, `info.get_version` or `info.get_capabilities` from a duplicate-request cache.
- [ ] Send a full snapshot first after startup, after any reset of your state source and after losing a diff.
- [ ] Send each changed field with its absolute value. Send arrays complete, except `console`. Clear a value by sending an empty value, never by omitting the field.
- [ ] Send at least one report every 10 s, whether or not anything changed. A client treats the Printer as disconnected after 30 s of silence. A minimal diff works as a keep-alive.
- [ ] Report `gcode_state` using only `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` or `SLICING`. Report a cancel as `FAILED` with `print_error` `0x0300400C`.
- [ ] Always include `gcode_state`, `print_percent`, `print_remain_time` (minutes), `print_error`, `hms`, `subtask_name` while a job is loaded, the bed temperatures and the nozzle temperatures (a multi-tool Printer reports tool 0 there), and `sdcard: true` if the Printer accepts prints. Compare your answers with the [minimal conforming Printer](#minimal-conforming-printer).
- [ ] Report job state only in `gcode_state` and job details as flat `print` fields (`subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`, and the other job fields); never send a nested `job` object or `job_state` field.
- [ ] Report every tool, numbered 0 to n − 1, in `device.extruder`, and every nozzle you know in `device.nozzle`, each tool's `hnow` naming the nozzle mounted on it, both blocks whole in every full snapshot, or neither, and each in every diff that changes it; with more than 15 tools, report tool 0 and its nozzle, if any, alone.
- [ ] For nozzle racks, keep topology `nozzle_racks[]` static and free of installed identities; report live `device.nozzle.racks[]` with unique rack and position ids, `position`, `state`, optional `calibrated`, `occupied`, optional `nozzle_id` from complete `info`, and `connected`; omit unresolved exchange references or send `exchange` `null`; enforce mounted-rack exclusivity using bit 3 and `hnow`, allow occupied unidentified docks, keep `home_position` independent of occupancy, and report `wear_percent` only from a verified normalized scale never raw vendor `wear`; every nozzle/rack/reader update carries complete `info`.
- [ ] At level 5, send `ams` and `vir_slot` together, each whole. Describe your hardware in the manifest's `capabilities.topology`, and whenever the manifest changes, publish it whole, without a `sequence_id`, before the first status report that reflects the change. For zones, include `zones[]` in the unit's topology with optional temperature overrides inheriting the unit range when omitted, and report `zone_info[]` with whole slot-group replacement and no averages ([Drying zones](06-filament.md#drying-zones)).
- [ ] Use the exact JSON types in the field registry: fan strings on the 0–15 scale, or `fan_gear`; integer layers; string `upgrade_state.progress`.
- [ ] Omit the fields the registry marks for omission (`job_id`, the task ids of a vendor's cloud service, `net`).
- [ ] Report `homed_axes`, `home_state` if you accept `print.home`, and `print_options` for each option whose setting you can read back, in every full snapshot and in a diff when they change.
- [ ] If you report `support_idle_heating_protection` `true`, accept `print.print_option` `idle_heating_protection` `0`/`1`, refuse unsupported, unavailable or invalid values with `result -19`, and report the boolean readback in `print_options.idle_heating_protection` after the numeric ack.
- [ ] If you report `support_consistency_recovery` `true`: report `upgrade_state.consistency_request` truthfully, refuse `print.project_file` and `print.gcode_file` with `result -19` while it is `true`, while `force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), accept `upgrade.consistency_confirm` only for an outstanding request with no update in progress and no `force_upgrade` update pending, keep `result 0` an acceptance and not a repair, clear the request only after successful verification (a `UPGRADE_SUCCESS` report may clear it when verification already completed, or a later report may clear it after success) while retaining or reasserting it on failure, and refresh versions through `info.get_version`; send no firmware image or URL and define no rollback. Report `module_profiles` as a complete list whose `selected_id` and `running_id` reference `profiles` or are `null`.
- [ ] Report `capabilities.calibration.pa_auto_method` only as `standard`, `slot_aware` or `null`, without changing the `support_pa_calibration` gate.
- [ ] If you report `support_manual_multicolor` `true`, accept `cols` and `ctype` on `print.ams_filament_setting` with `support_filament_slots` `true`: require the pair, accept gradient 0 and segmented 1 with at least two colours and single 2 with exactly one, require `tray_color` to match the first colour, refuse malformed pairs, wrong colour counts or a mismatched first colour with `result -19` and no partial write, echo stored metadata in a complete success reply, remove previous multicolour metadata on a single-colour replacement, keep empty `tray_type`/`tray_info_idx` clear semantics, and leave status `ctype` permissive for historical records and unknown values. Report `ams.backup_groups` with unique tool groups of at least two unique present configured reachable slots, `[]` clearing all, unordered candidates that grant no commands and are not job mapping; keep `support_filament_backup` and `auto_switch_filament` controlling refill.
- [ ] If you report `support_pa_profile_mode` or `support_external_change_assist` `true`, carry out `pa_profile_mode` (`shared` or `per_nozzle`, with `shared` scoped to compatible material and nozzle types and automatic flow-dynamics calibration taking precedence) and `external_change_assist` on both print starts and refuse unsupported values with `result -19` before side effects; absent options keep existing behavior and `filament_mapping` entries stay closed.
- [ ] For `device.airflow`, report only non-standard actuators and keep part ids unique, mode parts referencing existing parts, mode `manual_parts` and `off_parts` disjoint, mode values unique, `min_percent` no greater than `max_percent`, and `state_percent` integers `0`–`100` with `0` allowed as off below the minimum; unlisted parts are automatic. With `support_airflow_control`, accept `print.set_airflow` only for an advertised mode and report the effective state after the ack; with `support_cooling_filter`, accept `cooling_filter_enabled` only with mode `cooling`; refuse invalid or unsupported requests `-19`. Keep fixed fan indices, `fan_gear`, fan speed strings, `print.set_fan` and `print_options.air_purification` canonical and unchanged. Never publish raw vendor airflow mode numbers, submodes, packed ids or `255` sentinels; require verified adapter translation of unverified submode polarity.
- [ ] Report `device.mode` only as `fdm`, `laser`, `cutting` or `unknown`, and `device.extension_modules` as a complete array with unique ids and valid kinds/mount/calibration categories, `[]` to clear. Do not treat a non-FDM mode as defining laser/cutting job execution or interlocks, and do not treat `calibration_state` as completion; keep vendor `device.ext_tool` private.
- [ ] Report `support_remote_liveview`, `support_remote_file_transfer` and `support_model_download` only as manifest availability flags, never as credentials, endpoints or new commands; keep `ipcam.streams` playback advertisement and URL security rules unchanged, and never publish vendor `tutk`, `agora`, `brtc`, `relay`, `auth`, `session` or credential fields in canonical `ipcam`.
- [ ] For device hardware telemetry, keep `device.storage.print_medium` and `device.storage.removable_state` separate from `sdcard`/free-space/timelapse storage, with `sdcard` still the authoritative LAN print/send usability gate; report `removable_state` only as `absent`, `ready`, `error`, `read_only` or `unknown`, `device.upgrade_kit_installed`, open `device.power` with optional positive `input_voltage_v`, complete `device.filament_switches` and `device.links` arrays with unique switch ids/ports and unique link `(kind,id)` pairs (`[]` clears), and optional `device.firmware.build_channel`. Filament-switch routes carry unique ports and optional `filament_present` sensors, and MQTT transport/validity-marker aliases stay mapped to existing commands or omitted.
- [ ] Use canonical named fields and keep extension state and capabilities under the named `extensions` object in status and the manifest. Never report job-scoped mapping in status; keep AMS masks/unit `info`, packed temperature/home/nozzle fields and `device.fila_switch.out` `14` sentinels out of canonical status.
- [ ] Report what your firmware and your service print in `console`: the latest lines in a full snapshot, and only the new ones in a diff that carries nothing else.
- [ ] Answer `info.get_version` with at least one module: `ota` holding the firmware version, a non-empty `sw_ver` on every module, and an `sn` on every module other than `ota` and `xm`.
- [ ] Answer `info.get_capabilities` with a manifest that carries every required key and validates against the message schema. Report each flag you know truthfully, the manifest-only ones such as `support_fms`, `support_filament_slots` and `support_filament_mapping` included. Use `null`, never `false`, for unknown flags. Report your printer-wide fans with `support_aux_fan` and `support_chamber_fan`.
- [ ] Report each `support_*` flag except manifest-only flags in `push_status` and repeat it, with the same value, in the manifest.
- [ ] Send the manifest flag `support_tool_select`: `true` only with two to fifteen tools that the Printer can each switch to, `false` when it knows otherwise, and no flag until it knows.
- [ ] Keep every report under 64 KiB serialized.
