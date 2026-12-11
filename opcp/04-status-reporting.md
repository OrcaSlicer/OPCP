# Status reporting and data model

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol tells the Slicer what the Printer is doing: job state, progress, temperatures, fans, lights, errors, firmware versions and the features the Printer supports. The Printer streams its state as `print.push_status` reports (a full snapshot on request, diffs in between) and answers two queries, `info.get_version` and `info.get_capabilities`. Every Printer needs this chapter: the Slicer treats the Printer as ready, and sends it a print, only once it has a full snapshot and an `info.get_version` reply ([Initial synchronisation](#initial-synchronisation)). Filament slots (`ams`, `vir_slot`) and camera fields (`ipcam`, `xcam`) travel in the same reports and are defined in [Filament system](06-filament.md) and [Camera](08-camera.md).

## What a Printer must do

1. MUST publish status as `print.push_status` on the report topic, with `msg` the integer `0` (full snapshot) or `1` (diff) and no `result` field ([`print.push_status`](#printpush_status)).
2. SHOULD give every report of state a numeric-string `sequence_id` from one counter of your own, normally its next value, leave it off the idle keep-alive, and SHOULD deliver reports to the Slicer at QoS 0 ([`print.push_status`](#printpush_status), [`sequence_id`](03-message-envelope.md#sequence_id), [Topics and QoS](02-lan-connection.md#topics-and-qos)).
3. MUST answer every `pushing.pushall` with a full snapshot of the current state, never from a duplicate-request cache ([`pushing.pushall`](#pushingpushall)).
4. MUST send a full snapshot as your first report after startup, after a reset of your state source, and after losing a diff ([Full snapshots and diffs](#full-snapshots-and-diffs)).
5. MUST, between full snapshots, send diffs that carry each changed field with its absolute value and every array complete, and clear a value by sending it empty, never by omitting it ([Full snapshots and diffs](#full-snapshots-and-diffs)).
6. SHOULD report a `gcode_state` change at once and other changes within a few seconds, and SHOULD publish on the LAN report topic at least every 10 s ([Cadence and liveness](#cadence-and-liveness)).
7. MUST use only the seven `gcode_state` values, and report a cancel as `FAILED` with `print_error: 0` and a fault as `FAILED` with a non-zero `print_error` ([Print state machine](#print-state-machine)).
8. MUST always send the required fields, in exactly the JSON types of the field registry ([Required fields](#required-fields)).
9. SHOULD leave out the fields the registry marks for omission (`cfg`, `fun`, `aux`, `stat`, `device`, `home_flag`, `job_id`, cloud task ids, `net`), and SHOULD report a multi-tool Printer as a single tool ([Field registry](#field-registry), [Multi-tool Printers](#temperatures)).
10. MUST answer `info.get_version` with at least one module, the main firmware as `ota`, and a non-empty `sw_ver` on every module ([Version reporting](#version-reporting-infoget_version)).
11. SHOULD give every module other than `ota` and `xm` an `sn` ([Version reporting](#version-reporting-infoget_version)).
12. MUST answer `info.get_capabilities` with a manifest that carries every key marked **yes** and gives `null` (or no key), never `false`, for an unknown flag ([Capability reporting](#capability-reporting-infoget_capabilities)).
13. SHOULD list every command you accept, repeat the `support_*` values of `push_status`, and make the manifest validate against the manifest schema ([Capability reporting](#capability-reporting-infoget_capabilities)).
14. MUST keep every report under 64 KiB on the Cloud leg ([`print.push_status`](#printpush_status)).

The [Minimal conforming Printer](#minimal-conforming-printer) gives the three connect-time answers of a single-tool printer in full. Start from it.

## How status is delivered

All status traffic uses the device's report topic `device/{device_id}/report` (Printer → Slicer) and request topic `device/{device_id}/request` (Slicer → Printer), as defined in [Topics and QoS](02-lan-connection.md#topics-and-qos). Over the Cloud the same frames travel unchanged.

On the LAN every subscribed client receives every report and reply, including other clients' `pushall` snapshots ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)). A Printer SHOULD deliver reports and replies at QoS 0 ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

| Message | Direction | Purpose |
|---|---|---|
| `print.push_status` | Printer → Slicer, unsolicited | Full snapshot (`msg: 0`) or diff (`msg: 1`) of printer state |
| `pushing.pushall` | Slicer → Printer | Asks for a full snapshot. The answer is a `push_status` with `msg: 0`, not an ack |
| `pushing.hibernate`, `pushing.awake` | Cloud → Printer | Cloud only: they stop and resume a Printer's status reports on the Cloud leg, and `awake` brings no snapshot ([Hibernation](09-cloud-printer.md#hibernation)) |
| `info.get_version` | Slicer → Printer, reply | Firmware module list |
| `info.get_capabilities` | Slicer → Printer, reply | Capability manifest |
| `event` (`client.connected`, `client.disconnected`, `console.output`) | Printer → Slicer | `client.disconnected` marks the device offline. Any other message marks it online |

### Initial synchronisation

At every connect the Slicer sends `pushing.pushall`, `info.get_version` and `info.get_capabilities` with the same fixed `sequence_id`s ([Handshake](02-lan-connection.md#handshake)), so a Printer answers each of them afresh and never from a duplicate-request cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

The Slicer treats the Printer as ready once it has received a full snapshot (a `push_status` with `msg` `0`) and an `info.get_version` reply whose `module` array has at least one entry. Until then it sends the Printer no print.

## `print.push_status`

`print.push_status` is the Printer's unsolicited status report. Its envelope fields are below; the status fields it carries are in the [field registry](#field-registry).

A `push_status` MUST NOT carry a `result` field. The Cloud uses `result` to recognise command echoes, and an echo is not broadcast. A report MUST stay under 64 KiB on the Cloud leg.

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31002", "mc_percent": 26 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"push_status"` |
| `msg` | integer | yes | `0` = full snapshot, `1` = diff, always as an integer. A client may discard a report with any other value, `"0"` and `"1"` included |
| `sequence_id` | string | SHOULD | Numeric string from the Printer's one counter for a report of state, normally its next value, in the Printer band `30000`–`999999999` and never in the Cloud-minted band. The idle keep-alive carries none ([`sequence_id`](03-message-envelope.md#sequence_id)) |
| `t_utc` | integer | no | Time the Printer captured this state, UTC milliseconds, sent inside `print`. Informational ([Timestamps](03-message-envelope.md#timestamps)) |

### Full snapshots and diffs

A receiver keeps one copy of each Printer's state. A full snapshot replaces the copy. A diff is merged into it: objects merge key by key at every depth, scalars and arrays replace the stored value whole, and keys absent from the diff keep their stored value. A diff that arrives before any full snapshot has no base: the receiver discards it and asks for a full snapshot with `pushing.pushall`. Every report is read from the merged copy, so a field keeps its last value until a report sends it again. Consequences for a Printer:

- A diff cannot remove a field. To clear a value, send it explicitly (`""`, `0`, `false`, `[]`). A receiver may keep the last value of a field that a full snapshot leaves out.
- A diff MAY carry nested objects partially (`"upgrade_state": {"progress": "40"}`) or whole. Both merge the same way. Arrays (`lights_report`, `hms`, `vir_slot`, `ams.ams`) MUST always be sent complete, and an array that has become empty is sent as `[]`. Once a session has reported a light, a Printer that has no light left MUST send `lights_report: []` and never leave the field out, so that a diff clears the last light.
- The Slicer cannot detect a lost diff. Diffs carry absolute values, so a field missed in one diff stays stale until it changes again or a full snapshot arrives.

A Printer MUST send a full snapshot:

| When | Why |
|---|---|
| In answer to every `pushing.pushall` | The Slicer depends on it for readiness and diff recovery |
| As its first report after it starts | No receiver has a base for its diffs |
| As its first report after its own state source was reset (for example, a firmware reconnect) | The previous base is invalid |
| After it failed to deliver a diff it produced, for example one dropped from an internal queue (a QoS 0 delivery the Printer cannot observe does not count) | Receivers missed a change and cannot detect it |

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

A single-tool Printer mid-print, with one external spool and an MJPEG camera.

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "31001",
    "t_utc": 1763020800000,
    "gcode_state": "RUNNING",
    "mc_percent": 25,
    "mc_remaining_time": 30,
    "print_error": 0,
    "subtask_name": "benchy.gcode",
    "gcode_file": "benchy.gcode",
    "layer_num": 134,
    "total_layer_num": 649,
    "nozzle_temper": 210.0,
    "nozzle_target_temper": 210,
    "bed_temper": 60.0,
    "bed_target_temper": 60,
    "fan_gear": 128,
    "cooling_fan_speed": "8",
    "big_fan1_speed": "0",
    "big_fan2_speed": "0",
    "heatbreak_fan_speed": "15",
    "spd_lvl": 2,
    "spd_mag": 100,
    "lights_report": [{ "node": "chamber_light", "mode": "on" }],
    "sdcard": true,
    "support_send_to_sd": true,
    "support_bed_leveling": 2,
    "hms": [],
    "wifi_signal": "-52dBm",
    "ams": { "ams": [], "ams_exist_bits": "0", "tray_exist_bits": "0" },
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
      "stream_mode": [{ "mode": "http", "url": "http://192.0.2.10/webcam/?action=stream" }]
    }
  }
}
```

### Example: diffs

Progress two seconds later:

```json
{
  "print": {
    "command": "push_status",
    "msg": 1,
    "sequence_id": "31002",
    "t_utc": 1763020802000,
    "mc_percent": 26,
    "mc_remaining_time": 29,
    "layer_num": 139,
    "nozzle_temper": 209.8
  }
}
```

A light switched off. The array is sent complete:

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31003", "lights_report": [{ "node": "chamber_light", "mode": "off" }] } }
```

### Cadence and liveness

The Printer pushes on change; the Slicer asks for no report rate. A Printer SHOULD report a `gcode_state` change immediately and other changes within a few seconds. Progress, layer and temperature updates every 1–2 s while printing are enough. Temperature jitter below 0.1 °C SHOULD NOT trigger reports.

The liveness rule is stated once, in [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness): a Printer SHOULD publish on the report topic at least every 10 s whether or not anything changed, on the LAN always and on the Cloud leg while the Printer is awake ([Hibernation](09-cloud-printer.md#hibernation)), and a client treats a Printer that is silent for 30 s as disconnected until its next message. When nothing changed, a diff carrying only `command` and `msg` (and optionally `t_utc`) is a valid keep-alive. It carries no `sequence_id` and takes no value from the Printer's counter.

## `pushing.pushall`

The Printer MUST answer every `pushall`, at any time, with a full `print.push_status` (`msg: 0`). The answer carries the Printer's own status `sequence_id`, not the request's, and no separate ack is sent. A Printer MUST NOT serve the answer from a duplicate-request cache: a repeated `sequence_id` still gets the current state ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)). The snapshot it sends becomes the base for its next diffs. The Cloud accepts any `push_status` whose `msg` is the integer `0` as the answer to a pending `pushall`.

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

A Printer MUST send only the values in the table below. A user cancel is `FAILED` with `print_error: 0`. A fault is `FAILED` with a non-zero `print_error`.

| `gcode_state` | Meaning | Job in progress |
|---|---|---|
| `IDLE` | No job | no |
| `PREPARE` | Job accepted, file being fetched or prepared; progress in `gcode_file_prepare_percent` | yes |
| `RUNNING` | Printing | yes |
| `PAUSE` | Paused | yes |
| `FINISH` | Job completed | no |
| `FAILED` | Job ended by a fault (`print_error` > 0) or by a cancel (`print_error` `0`) | no |
| `SLICING` | Cloud slicing; position in `queue_number` | yes |

A Printer refuses a print start while a job is in progress ([Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file)). A client reports a fault for `FAILED` only when `print_error` is positive.

A Printer MAY stay in `FINISH` or `FAILED` until the next job starts, or return to `IDLE` when the job is cleared on the printer (for example when the user dismisses it on the touchscreen). A Printer accepts a print start in all three states ([Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file)).

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PREPARE: print.gcode_file / project_file accepted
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

The three answers below are complete for a single-tool Printer with no multi-material unit and no camera that implements levels 1 to 4 (Visible, Connected, Controllable, Printable). They validate against the message and manifest schemas ([Conformance artifacts](13-conformance.md#conformance-artifacts)). Values that are not fixed (temperatures, version strings, `agent_id`) are examples.

The full snapshot that answers `pushing.pushall` while idle:

```json
{
  "print": {
    "command": "push_status",
    "msg": 0,
    "sequence_id": "30001",
    "gcode_state": "IDLE",
    "mc_percent": 0,
    "mc_remaining_time": 0,
    "print_error": 0,
    "nozzle_temper": 24.5,
    "nozzle_target_temper": 0,
    "bed_temper": 23.8,
    "bed_target_temper": 0,
    "sdcard": true,
    "support_send_to_sd": true,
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
| `mc_percent`, `mc_remaining_time` | Progress and minutes left; integers, `0` when idle |
| `print_error` | `0`: no fault |
| `nozzle_temper`, `nozzle_target_temper` | The single tool's temperature and target |
| `bed_temper`, `bed_target_temper` | The bed's temperature and target |
| `sdcard` | Storage is usable; without it the Slicer refuses to print over the LAN |
| `support_send_to_sd` | The Printer accepts files sent to its storage |
| `fan_gear` | Optional: fan readings (all off) |
| `spd_lvl`, `spd_mag` | Optional: the selected speed level and its percentage |

While a job is loaded the Printer adds `subtask_name`, and `layer_num`/`total_layer_num` while printing. `ams` and `vir_slot` belong to level 5: a Printer that reports any filament slot, its spool holder included, MUST send both in every full snapshot, as in [Example: single tool, no box](06-filament.md#example-single-tool-no-box) ([Delivery rules](06-filament.md#delivery-rules)). This Printer reports none. A Printer with a camera adds `ipcam` ([Camera](08-camera.md)).

The `info.get_version` reply. A single `ota` module needs no `sn`, so the Slicer sends no re-requests:

```json
{"info":{"command":"get_version","sequence_id":"20003","result":"success","errno":0,"module":[{"name":"ota","sw_ver":"1.0.0","product_name":"Example Printer","visible":true}]}}
```

The `info.get_capabilities` reply:

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": "success",
    "errno": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "profile": "vendor_backend",
    "conformance_level": "Core",
    "agent_id": "example-firmware",
    "supported_commands": [
      "files.delete", "files.list", "files.metadata",
      "info.get_capabilities", "info.get_version",
      "print.clean_print_error", "print.gcode_file", "print.gcode_line", "print.idle_ignore", "print.ignore",
      "print.pause", "print.print_speed", "print.push_status", "print.resume", "print.set_bed_temp",
      "print.set_nozzle_temp", "print.stop", "print.xyz_ctrl",
      "pushing.pushall", "system.get_access_code", "system.uiop"
    ],
    "required_status_fields": ["command", "msg", "gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper"],
    "supported_features": {
      "lan": true, "cloud": false, "diff_updates": true,
      "fms": false, "filament_slots": false, "filament_mapping": false
    },
    "capabilities": {
      "flags_schema": "orca.capabilities.v1",
      "flags": { "support_send_to_sd": true },
      "topology": {
        "topology_schema": "orca.topology.v1",
        "structure_hash": "sha256:29d4151b94ecaa72",
        "tools": [{ "id": "T0", "nozzle": { "diameter_mm": 0.4 } }]
      }
    }
  }
}
```

| Field | Why it is there |
|---|---|
| `protocol_version`, `schema_version` | Required by the schema |
| `profile` `vendor_backend`, `conformance_level` `Core` | Firmware that implements OPCP itself; at `Core` the schema checks the minimum command list, which includes `system.get_access_code` |
| `supported_commands` | Every command the Printer accepts from levels 2 to 4 of the [command summary](05-commands.md#summary), plus `system.get_access_code` (level 7), which the `vendor_backend` Core minimum requires. The level-3 commands for hardware it does not have (chamber heater, light, buzzer, calibration routines) and the gated ones whose signal it does not report are left out and answered `-19` |
| `required_status_fields` | The fields the `vendor_backend` Core minimum requires |
| `supported_features` | `lan`, `cloud` and `diff_updates` are required; the three filament gates are `false` because the Printer has no slots to edit |
| `capabilities.flags` | `support_send_to_sd`, matching the snapshot; unknown flags are left out (absent means unknown) |
| `capabilities.topology` | Gives the Slicer the nozzle diameter |

## Field registry

All fields live in the `print` object of `push_status`. The **Required** column uses three values:

- **yes**: a Printer MUST always send the field.
- **print**: a Printer that accepts prints MUST send it; the Slicer sends no print without it.
- **no**: optional. A receiver keeps its own default until the field arrives.

Use exactly the types below: a receiver may stop reading a report at a field of the wrong type. In particular, fan speeds are decimal **strings** and layer numbers are **integers**.

### Required fields

Besides `command` and `msg` ([`print.push_status`](#printpush_status)), these are the fields the registry marks **yes** or **print**. Each is specified in full in the section linked from its row.

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state ([Print state machine](#print-state-machine)) |
| `mc_percent` | integer (or string of digits) | **yes** | Progress, 0–100 ([Job and progress](#job-and-progress)) |
| `mc_remaining_time` | integer (or numeric string) | **yes** | Remaining time in **minutes**, `0` while unknown ([Job and progress](#job-and-progress)) |
| `subtask_name` | string | **yes** | Job display name. Needed while a job is loaded; it may be absent while `IDLE` ([Job and progress](#job-and-progress)) |
| `print_error` | integer | **yes** | Active job error code, `0` = none ([Errors](#errors)) |
| `nozzle_temper`, `nozzle_target_temper` | number | **yes** (single tool) | Nozzle °C and target °C ([Temperatures](#temperatures)) |
| `bed_temper`, `bed_target_temper` | number | **yes** | Bed °C and target °C ([Temperatures](#temperatures)) |
| `sdcard` | boolean | **print** | Printer storage present and usable. MUST be in every full snapshot ([Storage](#storage-and-status-level-capability-flags)) |
| `support_send_to_sd` | boolean | **print** | Printer accepts files sent to its storage ([Storage](#storage-and-status-level-capability-flags)) |

### Job and progress

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state (see [Print state machine](#print-state-machine)) |
| `mc_percent` | integer (or string of digits) | **yes** | Progress, 0–100 |
| `mc_remaining_time` | integer (or numeric string) | **yes** | Remaining time in **minutes**. `0` while unknown |
| `subtask_name` | string | **yes** | Job display name. Needed while a job is loaded; it may be absent while `IDLE` |
| `gcode_file` | string | no | File being printed. A name that contains `auto_cali_for_user` marks the Printer's built-in calibration ([`print.calibration`](05-commands.md#printcalibration)), and one that contains `extrusion_cali`, `auto_filament_cali`, `user_cali_manual_pa` or `abs_flowcalib_cali` a calibration print; a client may refuse to start a print while the built-in calibration runs. A Printer SHOULD NOT report a user job under such a name |
| `layer_num` | integer | no | Current layer |
| `total_layer_num` | integer | no | Total layers; `0` when unknown |
| `gcode_file_prepare_percent` | string | no | Progress of `PREPARE`, decimal 0–100 |
| `thumbnail_url` | string | no | `http://` or `https://` URL of a PNG or JPEG image of a local (non-cloud) job, which a client fetches with a plain `GET` without credentials. The Cloud relays the report unchanged to its MQTT clients, so the URL MUST NOT carry credentials |
| `print_type` | string | no | Values `idle`, `local`, `cloud`, `system`. `system` marks a system or calibration job |
| `queue_number` | integer | no | Cloud slicing queue position |
| `job_id` | string or integer | no | Job identity. OPCP 1.1 defines no job id for a Printer to report, and a Printer SHOULD omit it |
| `task_id`, `subtask_id`, `project_id`, `profile_id` | string | no | Cloud task identity. When `subtask_id`, `project_id` and `profile_id` are all present and none is empty or `"0"`, a client may treat the job as a task of another vendor's cloud service. A Printer SHOULD omit them, or send `"0"`, so the job is treated as a local file job |
| `plate_idx` | integer or numeric string | no | Plate index of the job |
| `job_attr` | integer | no | Job bitmask (bits 4–7 = job state) |

### Stage fields

| Field | Type | Required | Description |
|---|---|---|---|
| `stg` | array of integer | no | Stage ids of the current job, in order; `stg_cur` is meaningful only while `stg` is non-empty |
| `stg_cur` | integer | no | Current stage id (labels below), `255` or `-1` when idle |
| `mc_print_stage` | integer or numeric string | no | Coarse stage: `"1"` when idle or finished and `"2"` while printing |
| `mc_print_sub_stage` | integer | no | Informational |
| `mc_print_error_code` | integer | no | Informational |

`stg_cur` ids map to the labels below.

<details>
<summary>All <code>stg_cur</code> labels (66 ids)</summary>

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

</details>

### Temperatures

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_temper` | number | **yes** (single tool) | Nozzle °C |
| `nozzle_target_temper` | number | **yes** (single tool) | Nozzle target °C, `0` = off |
| `bed_temper` | number | **yes** | Bed °C |
| `bed_target_temper` | number | **yes** | Bed target °C, `0` = off |
| `chamber_temper` | number | no | Chamber °C |
| `ctt` | number | no | Chamber target °C, set with `print.set_ctt` |
| `frame_temper` | number | no | Frame °C |
| `nozzle_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the nozzle target |
| `bed_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the bed target |
| `bed_temperature_limit` | integer | no | Bed target cap when `bed_temp_range` is absent |

**Multi-tool Printers.** For the temperature fields above, a multi-tool Printer SHOULD report as a single tool: tool 0 in `nozzle_temper` and `nozzle_target_temper`, no `cfg`, `fun`, `aux`, `stat` or `device`, and one `vir_slot` entry per tool. Its other tool temperatures are then not shown by the Slicer, and the OPCP commands keep working. Optional [`nozzle_state`](#nozzle-information) can describe the nozzles of those tools without the bit-field form.

A Printer that sends `cfg`, `fun`, `aux` and `stat` together uses another vendor's status form, the bit-field status form, in which a client reads per-tool state from `device.extruder`, sets fans with [`print.set_fan`](05-commands.md#printset_fan) instead of `M106` lines in `print.gcode_line`, and controls the Printer with commands OPCP does not define ([Commands outside the protocol](05-commands.md#commands-outside-the-protocol)).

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
| `support_bed_leveling` | integer | no | 0 none, 1 on/off, 2 automatic; non-zero: `print.calibration` bit 1 levels the bed ([Capability flags](#capability-flags)) |
| `support_mqtt_alive` | boolean | no | `true`: the Printer publishes at least every 10 s, so a client needs no silence probe ([Capability flags](#capability-flags)) |
| Other `support_*` | boolean | no | The flags of [Capability flags](#capability-flags) |
| `cfg`, `fun`, `fun2`, `aux`, `stat` | string (hex) | no | Bit fields of another vendor's status form. `cfg`, `fun`, `aux` and `stat` sent together make a client set fans with `print.set_fan` and use commands OPCP does not define ([Multi-tool Printers](#temperatures)). A Printer SHOULD omit them |
| `home_flag`, `flag3` | integer | no | Bitfields. SHOULD be omitted |

### Errors

| Field | Type | Required | Description |
|---|---|---|---|
| `print_error` | integer | **yes** | Active job error code, `0` (or any value ≤ 0) = none. Each change to a new positive value reports a new fault. Bits 12–15 give the level: `0x4` error, `0x8` warning, `0xC` info |
| `hms` | array of object | no | Health items `{"attr": uint32, "code": uint32}`. `attr` bits 24–31 = module, 16–23 = module number, 8–15 = part. `code` bits 16–31 = level, 0–15 = message code. Other keys are ignored. The list replaces the stored one; send `[]` to clear |

OPCP 1.1 defines no field that carries the text of a Printer's error and allocates no `print_error` or `hms` codes to vendors. A client may look up the text and follow-up actions of a code by the first three characters of the device id, which on other vendors' printers are a serial-number prefix, so a Printer whose device id begins with such a prefix gets that vendor's texts and actions for its codes. Until 1.1 defines them, a Printer SHOULD keep `print_error` codes in the bit layout above, SHOULD use a device id that does not begin with another vendor's serial-number prefix, for example one that begins with a letter as `printer-0a1b2c3d4e` does ([Device identity](01-discovery.md#device-identity)), and MAY carry its own text under `ext` ([Vendor fields](12-versioning.md#vendor-fields)).

A client presents each change of `print_error` to a new positive value once: the same value sent again is not a new fault, and `0` or below means no fault. When its user dismisses the error, the client sends `system.uiop` with `action` `"close"`. It sends the other error-handling commands (`print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.resume` and `print.stop` with `err`, `print.buzzer_ctrl`) only for a code whose meaning and actions it knows ([Error dialog](05-commands.md#error-dialog)), so a Printer whose codes no client knows receives only `system.uiop`. A Printer SHOULD keep `print_error` at its code while the condition lasts, SHOULD return it to `0` when the condition clears, when the next job starts or on `print.clean_print_error`, and SHOULD report `0` before it raises the same code again. A client may read `print_error` only about once a second, and only while it shows the Printer, so a `0` between two faults can go unseen. A Printer SHOULD therefore raise a new fault with a different `print_error` than the fault before it, for example by alternating between two codes of the same meaning. A `system.uiop` close tells it the user has seen the error; it MAY close its own dialog then.

### Connectivity

| Field | Type | Required | Description |
|---|---|---|---|
| `wifi_signal` | string | no | `"<dBm>dBm"`, for example `"-52dBm"` |
| `net` | object | no | `conf` (integer, bit 0 = wired) and `info[]` (`ip` as uint32, first octet in the low byte). A client may use these addresses to reach the Printer. A Printer SHOULD omit `net`, and one that sends it MUST give only addresses at which a client on its LAN reaches it |
| `online` | object | no | `ahb` (boolean), `rfid` (boolean), `version` (integer). A change of `version` makes the Slicer re-request `info.get_version` |

### Firmware update state

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.status` | string | no | Values: `DOWNLOADING`, `FLASHING`, `UPGRADE_REQUEST`, `PRE_FLASH_START` and `PRE_FLASH_SUCCESS` (in progress: a client sends no print), and `UPGRADE_SUCCESS`, `DOWNLOAD_FAIL`, `FLASH_FAIL`, `PRE_FLASH_FAIL` and `UPGRADE_FAIL` (finished). Used only when `dis_state` is absent |
| `upgrade_state.dis_state` | integer | no | 0 none, 1 available, 2 in progress (a client sends no print), 3 finished (a client requests `info.get_version` again). A client may ignore `1` on the LAN, so a Printer that offers an update over the LAN SHOULD omit `dis_state` and use `new_version_state` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |
| `upgrade_state.progress` | string | no | Decimal percentage. MUST be a string |
| `upgrade_state.new_version_state` | integer | no | `1` = the Printer offers a new version. With `dis_state` absent and `status` neither in progress nor finished, a client may then send `upgrade.upgrade_confirm` |
| `upgrade_state.force_upgrade`, `upgrade_state.consistency_request` | boolean | no | `true`: the Printer needs an update (or a firmware-consistency repair) before it prints. A client sends no print meanwhile, and sends `upgrade.upgrade_confirm` (or `upgrade.consistency_confirm`) once its user agrees |
| `upgrade_state.err_code` | integer | no | Last update error |
| `upgrade_state.module`, `upgrade_state.message`, `upgrade_state.ota_new_version_number` | string | no | Display data |
| `upgrade_state.new_ver_list` | array | no | `{name, cur_ver, new_ver}` per module |

### Fields defined in other chapters

| Field | Type | Required | Description |
|---|---|---|---|
| `ams`, `vir_slot` | object, array | no | Level 5. Defined in [Status model](06-filament.md#status-model). `ams` holds `ams[]` units, `ams_exist_bits` and `tray_exist_bits`. `vir_slot[]` holds one external slot per tool. A Printer that implements level 5 MUST send both in every full snapshot, also without a multi-material unit ([Delivery rules](06-filament.md#delivery-rules)) |
| `filament_state`, `topology_state` | object | no | Defined in [Vendor-neutral views](06-filament.md#vendor-neutral-views-optional). Cloud clients read both |
| `ipcam`, `xcam` | object | no | Defined in [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `nozzle_diameter`, `nozzle_type` | number or string, string | no | Legacy single-nozzle data; send both or neither. The manifest's `capabilities.topology` also carries the diameter ([Capability reporting](#capability-reporting-infoget_capabilities)) |
| `nozzle_state` | object | no | Per-tool nozzle diameter, material and flow class ([Nozzle information](#nozzle-information)) |
| `s_obj` | array of integer | no | Skipped objects, defined with the print-control commands |
| `cali_version` | integer | no | Version of the Printer's pressure-advance table, at the top level of the `print` object, changed whenever the table changes. `0` or more: the Printer keeps a table and accepts `print.extrusion_cali_get`, `print.extrusion_cali_set` and `print.extrusion_cali_del`; a client reads the table again on each change. Absent means no table ([Calibration](05-commands.md#calibration)) |

### Nozzle information

`nozzle_state` reports the nozzle information known for each tool without using the bit-field status form. It is optional. Its values describe the Printer's configuration or an owner's declaration, not proof that a nozzle is physically present or that its properties have been measured.

| Field | Type | Meaning |
|---|---|---|
| `tools` | array or `null` | Required. The complete set of tool entries for which nozzle information is reported. `null` means the information is unavailable; `[]` clears all reported entries. Neither asserts that the Printer has no tools or no nozzles |
| `tools[].id` | string | Required. The tool's topology ID, such as `T0` or `T1`. IDs MUST be unique in the array and match `^T[0-9]+$`. An ID also present in `capabilities.topology.tools[]` MUST identify the same tool; match IDs as strings, not by array position. Status may name a tool absent from a cached topology |
| `tools[].diameter_mm` | positive number or `null` | Nozzle diameter in millimetres |
| `tools[].material` | string or `null` | Nozzle material, not filament material |
| `tools[].flow_class` | string or `null` | Nozzle flow class |

Each property of a tool entry is independent. A missing or `null` diameter, material or flow class means that property is unknown, not zero, a default, or the value from an earlier entry. A known diameter MUST be greater than zero. Strings MUST be non-empty. A missing tool entry means its nozzle information is unknown; it does not mean the tool or its nozzle is absent. These `null` values are permitted in this field.

An understanding client MUST NOT apply a `nozzle_state` with duplicate tool IDs. It retains its last valid nozzle state until it receives a valid replacement.

The material values are `brass`, `stainless_steel`, `hardened_steel` and `tungsten_carbide`. The flow classes are `standard`, `high_flow`, `tpu_high_flow` and `e3d_high_flow`. Both vocabularies are extensible: a Printer MAY send another non-empty value. A client MUST preserve an unfamiliar value when passing the state on and MUST NOT infer its material properties or flow class. A brand name is not a nozzle material.

```json
{
  "print": {
    "command": "push_status",
    "msg": 1,
    "nozzle_state": {
      "tools": [
        { "id": "T0", "diameter_mm": 0.4, "material": "brass", "flow_class": "standard" },
        { "id": "T1", "diameter_mm": 0.25, "material": null, "flow_class": "high_flow" }
      ]
    }
  }
}
```

A Printer that implements `nozzle_state` MUST include it in every full snapshot and MUST report its current value on a change, subject to [Cloud hibernation](09-cloud-printer.md#hibernation). If a change was held back while hibernating, the next status report after waking MUST include the current value, unless a full snapshot has already reported it. In a diff, omitting the field leaves its last value unchanged. When included, `tools` is the complete array or `null`, never a partial array: it replaces the earlier value. For example, removing a declaration clears its material and flow class but does not itself clear an independently known diameter. If the source disconnects, the Printer MUST mark any nozzle information it can no longer establish unknown rather than report an old reading as current. It MAY retain a declaration it still knows, without inventing a tool association.

An understanding client uses `nozzle_state` in preference to the manifest topology and the legacy `nozzle_diameter` and `nozzle_type` fields, even when the state says a value is unknown or an entry is absent. It MUST NOT replace an explicit unknown with a cached older value. A manifest received later does not override the state.

At the start of a connection, the client MUST discard any `nozzle_state` from the previous connection. A full snapshot without `nozzle_state` clears a previously stored `nozzle_state`, even if the receiver retains other fields the snapshot omits. Until a new `nozzle_state` is accepted, the client may use legacy nozzle fields supplied since that full snapshot; it MUST NOT use older cached status as fallback. It may use this connection's manifest as fallback only if it has not accepted a `nozzle_state` on this connection, because a manifest cannot reflect a later nozzle change. A discarded diff or rejected state does not count as accepted. On a multi-tool Printer the legacy single-nozzle fields describe `T0`, not every tool. Their `nozzle_type` string has no OPCP material or flow vocabulary; clients MUST NOT assume that an arbitrary value is a canonical material or flow class.

`nozzle_state` is status, not capability topology: a nozzle change does not require a changed manifest or `structure_hash`. Like other status diffs it may be lost; a full snapshot, including the answer to `pushing.pushall` and the first report after a state-source reset, carries the then-current information.

### Additional job and motion fields (optional)

A Printer MAY send these fields. The Slicer reads none of them. Cloud clients show all of them except `mcu_awake`, which no client reads: they read them from the frames of a relay session ([Receiving reports](10-cloud-client.md#receiving-reports)).

| Field | Type | Required | Description |
|---|---|---|---|
| `klipper_state` | string | no | Raw firmware job state, lower case (`cancelled` separates cancel from fault) |
| `klipper_message` | string | no | The firmware's reason for a fault: Klipper's `print_stats.message` for a failed job, or `webhooks.state_message` while the firmware is in `shutdown`/`error`. Absent for a cancel or a fault with no reason |
| `mc_print_duration` | integer | no | Elapsed print time, seconds |
| `filament_used_mm` | number | no | Filament used in this job, mm |
| `current_layer`, `total_layer` | integer | no | Same values as `layer_num` and `total_layer_num` |
| `extrude_factor` | number | no | Flow multiplier (1.0 = 100 %) |
| `live_velocity` | number | no | Toolhead speed, mm/s |
| `mcu_awake` | number | no | Controller busy time per statistics window, seconds |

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
    "result": "success",
    "errno": 0,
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
| `result` | string | yes | `"success"` or `"fail"`, as on every reply ([Reply fields](03-message-envelope.md#reply-fields)). The Cloud does not route a reply without `result` as an echo |
| `errno` | integer | yes | `0` on success |
| `module` | array of object | yes | At least one entry. Each reply replaces the previous list |
| `module[].name` | string | yes | Module id, unique within the list. `ota` is the main firmware: its `sw_ver` is the Printer's firmware version |
| `module[].sw_ver` | string | yes | Version string. An empty value can make a client request the version again (below) |
| `module[].sn` | string | SHOULD | Module serial. A module other than `ota` and `xm` without a non-empty `sn` can make a client request the version again (below) |
| `module[].hw_ver`, `module[].product_name` | string | no | Display data |
| `module[].visible` | boolean | no | Module meant to be shown to the user |
| `module[].new_ver`, `module[].sw_new_ver` | string | no | Available version |
| `module[].flag` | integer | no | Firmware flag |

A module field of another type than the table gives (for example a numeric `sw_ver` or a string `flag`) can leave a client without a module list, so it never treats the Printer as ready.

If a module has an empty `sw_ver`, or a module other than `ota` and `xm` has an empty `sn`, a client may request `info.get_version` again, a bounded number of times. A reply with `result: "fail"` ends the requests. A Printer that reports a single `ota` module needs no `sn` and never triggers them.

## Capability reporting (`info.get_capabilities`)

The capability manifest tells the Slicer which optional commands and features the Printer bridges. It also tells the Slicer which hardware features the Printer has. The Slicer requests it once per connection, as the fourth message of the connect sequence. The reply is the manifest merged into a success ack.

Fields marked **yes** in the table below MUST be in every manifest. The manifest SHOULD validate against the manifest schema `orca_capability_manifest_v1_1.schema.json`, which is published with this specification ([Conformance artifacts](13-conformance.md#conformance-artifacts)); this text is normative, and where the schema and this text differ, the text wins. Keys this section does not define are allowed and ignored.

The Cloud uses the reply only when `result` is `"success"`, returns `protocol_version` and `conformance_level` in its printer information, and passes the `capabilities` block through unchanged. It relays commands from its own allow-list, not from `supported_commands`, and validates nothing else.

```json
{ "info": { "command": "get_capabilities", "sequence_id": "20004" } }
```

```json
{
  "info": {
    "command": "get_capabilities",
    "sequence_id": "20004",
    "result": "success",
    "errno": 0,
    "protocol_version": "1.1.0",
    "schema_version": "1.1.0",
    "profile": "vendor_backend",
    "conformance_level": "Core",
    "agent_id": "example-firmware",
    "supported_commands": [
      "info.get_capabilities", "info.get_version", "print.ams_filament_setting",
      "print.gcode_file", "print.gcode_line", "print.pause", "print.push_status",
      "print.resume", "print.set_bed_temp", "print.set_nozzle_temp", "print.stop",
      "pushing.pushall", "system.get_access_code"
    ],
    "required_status_fields": ["command", "msg", "gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper"],
    "supported_features": {
      "lan": true, "cloud": false, "diff_updates": true, "fms": false,
      "filament_slots": true, "filament_mapping": false, "camera": true,
      "ai_detection": false, "upgrade": false
    },
    "capabilities": {
      "source": "firmware",
      "flags_schema": "orca.capabilities.v1",
      "protocol": {
        "supported_commands": [
          "info.get_capabilities", "info.get_version", "print.ams_filament_setting",
          "print.gcode_file", "print.gcode_line", "print.pause", "print.push_status",
          "print.resume", "print.set_bed_temp", "print.set_nozzle_temp", "print.stop",
          "pushing.pushall", "system.get_access_code"
        ],
        "required_status_fields": ["command", "msg", "gcode_state", "mc_percent", "print_error", "nozzle_temper", "bed_temper"],
        "features": { "lan": true, "cloud": false, "diff_updates": true, "fms": false, "filament_slots": true, "filament_mapping": false, "camera": true }
      },
      "flags": {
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
        "topology_schema": "orca.topology.v1",
        "structure_hash": "sha256:29d4151b94ecaa72",
        "tools": [{ "id": "T0", "nozzle": { "diameter_mm": 0.4 } }]
      }
    }
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command`, `sequence_id`, `result`, `errno` | | yes | Standard ack fields, with `sequence_id` echoed |
| `protocol_version`, `schema_version` | string | yes | `"1.1.0"`, three dotted numbers. Informational; the Cloud returns `protocol_version` in its printer information |
| `profile` | string | yes | `vendor_backend` when the firmware, or software on the printer's own controller, implements OPCP itself; `bridge_adapter` when a separate service translates OPCP to a firmware that speaks another protocol, for example a service that runs beside Klipper. Informational: it decides only which Core minimum the schema checks ([Profiles and levels](13-conformance.md#profiles-and-levels)) |
| `conformance_level` | string | yes | `Core`, `Extended` or `Optional`. Informational; the Cloud returns it in its printer information. Only `Core` has machine-checked content ([Profiles and levels](13-conformance.md#profiles-and-levels)) |
| `agent_id` | string | no | Implementation id |
| `supported_commands` | array of string | yes | `namespace.command` names the Printer accepts, each matching `^(pushing\|info\|print\|system\|camera\|xcam\|upgrade\|event\|files)\.[a-z_]+$` |
| `required_status_fields` | array of string | yes | `push_status` fields always present. Informational |
| `supported_features` | object | yes | Connector-scope features. Boolean values for the keys below; other keys MAY carry other types. A missing or non-boolean value means `false` |
| `supported_features.lan` | boolean | yes | The LAN session of [LAN connection and handshake](02-lan-connection.md) is available |
| `supported_features.cloud` | boolean | yes | The Printer's Cloud leg ([Cloud relay: printer side](09-cloud-printer.md)) is enabled. Informational |
| `supported_features.diff_updates` | boolean | yes | The Printer sends `msg: 1` diffs. `true` for every Printer that follows this chapter |
| `supported_features.fms`, `.filament_slots`, `.filament_mapping` | boolean | no | Filament gates read by the Slicer ([Command gating](#command-gating), [Capability advertisement](06-filament.md#capability-advertisement)) |
| `supported_features.project_file_mapping` | boolean | no | `true` when the Printer honours `filament_mapping` on `print.project_file` ([Capability advertisement](06-filament.md#capability-advertisement)). Read by whoever starts a Cloud print job |
| `supported_features.console_stream` | boolean | no | `true` when the Printer sends [`event.console.output`](05-commands.md#eventconsoleoutput) on the Cloud leg from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, which needs `hibernate` in its connector capability map ([Console stream](09-cloud-printer.md#console-stream)) |
| `supported_features.camera`, `.ai_detection`, `.upgrade`, `.binding` | boolean | no | Informational. `binding` means the Printer is paired with a Cloud account |
| `bridge_requirements` | object of boolean | for `bridge_adapter` at `Core` | Self-declaration that the translator meets the bridge pipeline. At `Core` the schema requires all six keys and requires each to be `true`: `native_transport_ingest` (it reads the firmware's own interface), `normalization` (it converts native types, enums and nulls to the canonical ones), `capability_mapping` (it maps the firmware's features onto the manifest's features and flags), `canonical_emit` (it emits canonical replies, status and events), `status_cache` (it keeps a status cache from which it builds full snapshots when the firmware delivers only changes) and `thread_safe_callbacks` (it delivers firmware callbacks without races). Informational |
| `capabilities.flags_schema` | string | no | `"orca.capabilities.v1"` |
| `capabilities.protocol.supported_commands`, `.features` | array, object | no | Same meaning as the top-level fields. The command lists add up; for a feature in both, the `protocol` copy wins |
| `capabilities.flags` | object | no | Hardware flags named `support_` followed by lower-case letters, digits and `_`, valued boolean, integer, object or `null`. [Capability flags](#capability-flags) defines each flag |
| `capabilities.topology` | object | no | Tool structure ([Topology](06-filament.md#topology-structure-versus-state)). When present it carries `topology_schema` `"orca.topology.v1"` and `structure_hash`: `"sha256:"` followed by the first 16 lower-case hex digits of the SHA-256 of the block without `structure_hash`, serialised as compact JSON (no spaces) with the keys sorted at every level and numbers in their shortest form (`0.4`, `1`). The hash is informational |
| `capabilities.machine_model` | object | no | `{name, model_id}` declared by the operator. Informational: the Cloud passes it through in its printer information |

Flags follow a tristate contract. `true`, `false`, an integer or an object is authoritative. `null` or an absent key means unknown, and a receiver keeps what it knew. A Printer MUST NOT send `false` to mean "unknown".

### Command gating

The Slicer gates these commands on the manifest:

| Command | Sent only when |
|---|---|
| `print.ams_filament_setting` | `supported_features.filament_slots` is `true` |
| `print.ams_change_filament`, `print.ams_control`, `print.ams_user_setting`, `print.ams_get_rfid`, `print.auto_stop_ams_dry` | `supported_features.fms` is `true` and the command is listed |
| Any other `print.ams_*` command | The command is listed |
| `filament_mapping` on `print.gcode_file` | `supported_features.filament_mapping` is `true` |
| `print.set_bed_temp` | The command is listed, or no manifest has arrived yet. Otherwise the Slicer sets the bed target with `print.gcode_line` `M140 S<t>` |

It may send any other command whether or not it is listed, so a Printer answers a command it does not implement `-19` ([What a Printer must do](05-commands.md#what-a-printer-must-do), item 11).

A client requests the manifest once per connection and uses it until that connection ends. A Printer cannot change it within a session; a change takes effect at the next connection. A reply with `result: "fail"` advertises nothing, so no gated command is sent.

A Printer SHOULD report identical values in the manifest and in `push_status`: a client may apply either value. A [`nozzle_state`](#nozzle-information) change can supersede nozzle information in the manifest during the connection.

### Capability flags

Each flag says the Printer has a feature, and for most of them which command or field it then accepts. A Printer reports each flag it knows in `push_status` and repeats it, with the same value, in the manifest's `capabilities.flags`; `support_tool_select` is reported in the manifest. It sends `true` only for a feature it implements and `false` when it knows it lacks it, and leaves the flag out, or sends `null`, while it does not know. A client treats an absent or `null` flag as not supported until it learns otherwise. The Cloud passes the manifest's flags through in its printer information. The [command summary](05-commands.md#summary) names the gate of each command.

| Flag | Type | What it says about the Printer |
|---|---|---|
| `support_send_to_sd` | boolean | Accepts files sent to its storage ([Files and print jobs](07-files-and-print-jobs.md)) |
| `support_bed_leveling` | integer | `0` none, `1` on/off, `2` automatic. Non-zero: `print.calibration` bit 1 levels the bed |
| `support_chamber` | boolean | The build space is enclosed |
| `support_chamber_temp_edit` | boolean, or `{min, max}` in the manifest; in `push_status` with `support_chamber_temp_edit_range` `[min, max]` | Accepts `print.set_ctt` within the range |
| `support_aux_fan`, `support_chamber_fan` | boolean | Has the auxiliary or the chamber fan, and sets it from `print.gcode_line` `M106 P2` or `M106 P3` |
| `support_mqtt_alive` | boolean | Publishes at least every 10 s, on the LAN and on the Cloud leg while awake, so a client needs no silence probe ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)) |
| `support_timelapse` | boolean | Records timelapses, reported in `ipcam.timelapse` |
| `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect` | boolean | Accepts `xcam.xcam_control_set` for `first_layer_inspector`, `printing_monitor` and `buildplate_marker_detector` respectively |
| `support_lidar_calibration` | boolean | With `support_ai_monitoring`: accepts `print.calibration` bit 0 |
| `support_auto_recovery_step_loss`, `support_prompt_sound`, `support_filament_tangle_detect`, `support_filament_backup` | boolean | Accepts `print.print_option` `auto_recovery`, `sound_enable`, `filament_tangle_detect` and `auto_switch_filament` respectively |
| `support_update_remain` | boolean | Accepts `print.ams_user_setting` `calibrate_remain_flag` |
| `support_1080dpi` | boolean | Accepts `camera.ipcam_resolution_set` `"1080p"` |
| `support_cloud_print_only` | boolean | Accepts prints only through the Cloud; a client does not upload over the LAN |
| `support_motor_noise_cali`, `support_nozzle_offset_calibration`, `support_high_tempbed_calibration`, `support_clump_position_calibration` | boolean | Accepts `print.calibration` bits 3, 4, 5 and 6 respectively |
| `support_user_preset` | boolean | Stores any `tray_info_idx`, user presets included |
| `support_refresh_nozzle` | boolean | Accepts `print.refresh_nozzle` |
| `support_save_remote_print_file_to_storage` | boolean | Accepts `system.print_cache_set` |
| `support_tool_select` | boolean, manifest | Has two to fifteen tools, each reachable with [`print.select_extruder`](05-commands.md#printselect_extruder) (below) |
| `support_print_all`, `support_print_without_sd`, `support_tunnel_mqtt`, `support_nozzle_blob_detect`, `support_ams_humidity`, `support_command_ams_switch`, `support_flow_calibration`, `support_auto_flow_calibration`, `support_chamber_temp_display`, `support_chamber_temp_switch_heating`, `support_build_plate_marker_detect_type` | — | Reserved, with no meaning in OPCP 1.1. A Printer leaves them out |

A Printer sends `support_tool_select: true` only when it has two to fifteen tools and can switch to each of them with `print.select_extruder`, and `false` when it knows that this does not hold: one tool, more than fifteen, or a tool it cannot switch to. Until it knows, for example before it has read its firmware's configuration, it leaves the flag out. The flag says nothing about the moment: a Printer that sends `true` still refuses a switch while a job is printing or paused ([`print.select_extruder`](05-commands.md#printselect_extruder)).

## Health and self-diagnosis

Printer health diagnostics (socket, authentication and camera faults) are not part of the LAN protocol, and the Slicer reads no health diagnostics. A Printer reports a job-affecting fault through `gcode_state: "FAILED"` and `print_error`. On the Cloud leg a Printer MAY report its health issues in its status checkpoints, as `status.health` ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). A Printer MAY expose richer diagnostics elsewhere.

## Implementation checklist

- [ ] Publish `{"print":{"command":"push_status",...}}` on `device/{device_id}/report`, with `msg` as the integer `0` or `1` and `sequence_id` as a numeric string from one counter of your own, `30000`–`999999999`, left off the idle keep-alive. Never put a `result` field in it. Publish reports and replies preferably at QoS 0.
- [ ] Answer every `pushing.pushall` with a full snapshot (`msg: 0`), and compute later diffs against that snapshot. Never answer `pushall`, `info.get_version` or `info.get_capabilities` from a duplicate-request cache.
- [ ] Send a full snapshot first after startup, after any reset of your state source and after losing a diff.
- [ ] Send each changed field with its absolute value. Send arrays complete. Clear a value by sending an empty value, never by omitting the field.
- [ ] Send at least one report every 10 s, whether or not anything changed: on the LAN always, through the Cloud while awake. A client treats the Printer as disconnected after 30 s of silence. A minimal diff works as a keep-alive.
- [ ] Report `gcode_state` using only `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` or `SLICING`. Report a cancel as `FAILED` with `print_error: 0`.
- [ ] Always include `gcode_state`, `mc_percent`, `mc_remaining_time` (minutes), `print_error`, `subtask_name` while a job is loaded, the bed temperatures and the nozzle temperatures (a multi-tool Printer reports tool 0 there), and `sdcard: true` if the Printer accepts prints. Compare your answers with the [minimal conforming Printer](#minimal-conforming-printer).
- [ ] Use the exact JSON types in the field registry: fan strings on the 0–15 scale, or `fan_gear`; integer layers; string `upgrade_state.progress`.
- [ ] Omit the fields the registry marks for omission (`cfg`, `fun`, `aux`, `stat`, `device`, `home_flag`, `job_id`, cloud task ids, `net`).
- [ ] Answer `info.get_version` with at least one module: `ota` holding the firmware version, a non-empty `sw_ver` on every module, and an `sn` on every module other than `ota` and `xm`.
- [ ] Answer `info.get_capabilities` with a manifest that carries every required key and validates against the manifest schema. List every command you accept and set `fms`, `filament_slots` and `filament_mapping` truthfully. Use `null`, never `false`, for unknown flags. Give `tools[].nozzle.diameter_mm` when known.
- [ ] Report each `support_*` flag in `push_status` and repeat it, with the same value, in the manifest.
- [ ] For a Cloud tool switch, send the manifest flag `support_tool_select`: `true` only with two to fifteen tools that the Printer can each switch to, `false` when it knows otherwise, and no flag until it knows.
- [ ] Keep every report under 64 KiB.
