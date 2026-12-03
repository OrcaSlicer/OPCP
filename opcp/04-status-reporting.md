# Status reporting and data model

Part of the [Orca Printing Communication Protocol](README.md) specification.

The error fields and values described below reflect the legacy representation. [Error identifiers](14-error-identifiers.md) specifies their replacement and takes precedence over conflicting error rules and examples in this chapter.

This part of the protocol tells the Slicer what the Printer is doing: job state, progress, temperatures, fans, lights, errors, firmware versions and the features the Printer supports. The Printer streams its state as `print.push_status` reports (a full snapshot on request, diffs in between) and answers two queries, `info.get_version` and `info.get_capabilities`. Every Printer needs this chapter: until the Slicer has a full snapshot and a version reply, it does not refresh the device page and does not let the user send a print. Filament slots (`ams`, `vir_slot`) and camera fields (`ipcam`, `xcam`) travel in the same reports and are defined in [Filament system](06-filament.md) and [Camera](08-camera.md).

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

On the LAN every subscribed client receives every report and reply, including other clients' `pushall` snapshots ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)), and the Slicer never acknowledges a QoS 1 delivery, so a Printer SHOULD deliver reports and replies at QoS 0 ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

| Message | Direction | Purpose |
|---|---|---|
| `print.push_status` | Printer → Slicer, unsolicited | Full snapshot (`msg: 0`) or diff (`msg: 1`) of printer state |
| `pushing.pushall` | Slicer → Printer | Asks for a full snapshot. The answer is a `push_status` with `msg: 0`, not an ack |
| `pushing.hibernate`, `pushing.awake` | Cloud → Printer | Cloud only: they stop and resume a Printer's status reports on the Cloud leg, and `awake` brings no snapshot ([Hibernation](09-cloud-printer.md#hibernation)) |
| `info.get_version` | Slicer → Printer, reply | Firmware module list |
| `info.get_capabilities` | Slicer → Printer, reply | Capability manifest |
| `event` (`client.connected`, `client.disconnected`, `console.output`) | Printer → Slicer | `client.disconnected` marks the device offline. Any other message marks it online. The Slicer reads nothing else from an event, so it ignores [`console.output`](05-commands.md#eventconsoleoutput) |

### Initial synchronisation

At every connect the Slicer sends `pushing.pushall`, `info.get_version` and `info.get_capabilities` with the same fixed `sequence_id`s ([Handshake](02-lan-connection.md#handshake)), so a Printer answers each of them afresh and never from a duplicate-request cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

The Slicer treats the device as ready only when all three of the following hold:

| Condition | Satisfied by |
|---|---|
| At least one full snapshot received | A `push_status` with `msg: 0`, or with no `msg` field |
| At least one `push_status` received | Any `push_status` |
| Firmware modules known | An `info.get_version` reply whose `module` array has at least one entry |

Until then, the status page is not updated and the send/print dialogs stay in their "reading" state until they time out.

## `print.push_status`

`print.push_status` is the Printer's unsolicited status report. Its envelope fields are below; the status fields it carries are in the [field registry](#field-registry).

A `push_status` MUST NOT carry a `result` field. The Cloud uses `result` to recognise command echoes, and an echo is not broadcast. A report MUST stay under 64 KiB on the Cloud leg.

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31002", "mc_percent": 26 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"push_status"` |
| `msg` | integer | yes | `0` = full snapshot, `1` = diff. The Slicer treats a report without `msg` as full. Any other value, including `"0"` or `"1"` as strings, makes the Slicer discard the report |
| `sequence_id` | string | SHOULD | Numeric string from the Printer's one counter for a report of state, normally its next value, in the Printer band `30000`–`999999999` and never in the Cloud-minted band. The idle keep-alive carries none ([`sequence_id`](03-message-envelope.md#sequence_id)). The Slicer does not check order or gaps, and its absence alone does not prevent processing |
| `t_utc` | integer | no | Time the Printer captured this state, UTC milliseconds, sent inside `print`. Informational: the Slicer reads `t_utc` only beside `print` at the top of the message, for delay statistics, so a `t_utc` inside `print` is not used by the Slicer ([Timestamps](03-message-envelope.md#timestamps)) |

### Full snapshots and diffs

The Slicer keeps one merged JSON document per device:

| Event | Effect on the merged document |
|---|---|
| Full snapshot | Replaces the document with the snapshot |
| Diff | Merged into the document: objects merge key by key at every depth, while scalars and arrays replace the stored value whole. Keys absent from the diff keep their stored value |
| Diff with no stored document (no full snapshot since the device was selected) | The diff is discarded unparsed. After more than five consecutive discarded diffs, the Slicer sends `pushing.pushall`, at most once every 3 s |

Every report is then parsed from the merged document, so a field keeps its last value until it is sent again. Consequences for a Printer:

- A diff cannot remove a field. To clear a value, send it explicitly (`""`, `0`, `false`, `[]`). Fields absent from a later full snapshot vanish from the merged document, but the Slicer keeps the value it already parsed for most of them. The exceptions, reset when absent, are listed in the field registry.
- A diff MAY carry nested objects partially (`"upgrade_state": {"progress": "40"}`) or whole. Both merge the same way. Arrays (`lights_report`, `hms`, `vir_slot`, `ams.ams`) MUST always be sent complete, and an array that has become empty is sent as `[]`. Once a session has reported a light, a Printer that has no light left MUST send `lights_report: []` and never leave the field out, so that a diff clears the last light.
- The Slicer cannot detect a lost diff. Diffs carry absolute values, so a field missed in one diff stays stale until it changes again or a full snapshot arrives.

A Printer MUST send a full snapshot:

| When | Why |
|---|---|
| In answer to every `pushing.pushall` | The Slicer depends on it for readiness and diff recovery |
| As its first report after it starts | No receiver has a base for its diffs |
| As its first report after its own state source was reset (for example, a firmware reconnect) | The previous base is invalid |
| After it failed to deliver a diff it produced, for example one dropped from an internal queue (a QoS 0 delivery the Printer cannot observe does not count) | Receivers missed a change and cannot detect it |

A Printer SHOULD also send a full snapshot after any change that removes a field: the snapshot clears the fields marked "Reset when absent" in the field registry. Every other field keeps its last parsed value in the Slicer, so to clear it the Printer sends an explicit empty value as well.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Note over Slicer: device reselected, merged document cleared
    Printer-->>Slicer: push_status msg=1
    Note over Slicer: no base, diff discarded (1)
    Printer-->>Slicer: push_status msg=1 (x5)
    Note over Slicer: 6 consecutive discards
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

The liveness rule and the Slicer's timers are stated once, in [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness): a Printer SHOULD publish on the report topic at least every 10 s whether or not anything changed, on the LAN always and on the Cloud leg while the Printer is awake ([Hibernation](09-cloud-printer.md#hibernation)), and a Printer that is silent for 30 s is shown as disconnected until its next message. When nothing changed, a diff carrying only `command` and `msg` (and optionally `t_utc`) is a valid keep-alive. It carries no `sequence_id` and takes no value from the Printer's counter.

> **Reference implementation.** OrcaSonar publishes reports and replies at QoS 1 ([L-SONAR-06](appendix-c-known-limitations.md#l-sonar-06)) when its snapshot changes, and, while its Klipper connection is up ([L-SONAR-30](appendix-c-known-limitations.md#l-sonar-30)), an empty diff at QoS 0 whenever nothing has gone out on a report topic for 2 s ([Report pacing and `sequence_id` counters](appendix-d-reference-implementation.md#report-pacing-and-sequence_id-counters)). Its first streamed report after start is a diff rather than a full snapshot ([L-SONAR-11](appendix-c-known-limitations.md#l-sonar-11)). One counter numbers every report of state: the first value is `30001`, and each streamed report and `pushall` answer on either leg takes the next one. Every empty diff carries no id and takes none, so a gap says nothing about a lost report ([Report pacing and `sequence_id` counters](appendix-d-reference-implementation.md#report-pacing-and-sequence_id-counters)).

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

A Printer MUST send only the values in the table below. The Slicer treats any other value as "not printing". A user cancel is `FAILED` with `print_error: 0`. A fault is `FAILED` with a non-zero `print_error`.

| `gcode_state` | Meaning | Slicer treatment |
|---|---|---|
| `IDLE` | No job | Job panel cleared |
| `PREPARE` | Job accepted, file being fetched or prepared | Counts as printing (a new print is refused). Shows "Downloading…" plus `gcode_file_prepare_percent`. Pause and abort disabled |
| `RUNNING` | Printing | Pause enabled. Shows progress, remaining time, layers and stage label |
| `PAUSE` | Paused | Resume enabled |
| `FINISH` | Job completed | Finished job kept on screen. Controls disabled. Not printing |
| `FAILED` | Job ended by a fault or by user cancel | Not printing. Job panel cleared. The error dialog appears only if `print_error` > 0 |
| `SLICING` | Cloud slicing | Counts as printing. Shows "Cloud Slicing…" and `queue_number` |

A Printer MAY stay in `FINISH` or `FAILED` until the next job starts, or return to `IDLE` when the job is cleared on the printer (for example when the user dismisses it on the touchscreen). The Slicer lets the user start a print in all three states.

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

> **Reference implementation.** OrcaSonar reports a job that Klipper ended with an error as `FAILED` with `print_error` `16385` or `16386` (`0x4001` or `0x4002`, which the Slicer shows as `0000-4001` and `0000-4002`) until the next job starts or Klipper's file is reset, each new fault with the other code than the last ([L-SLICER-21](appendix-c-known-limitations.md#l-slicer-21)), and keeps the code after `print.clean_print_error` ([L-SONAR-27](appendix-c-known-limitations.md#l-sonar-27)). A Klipper that cancels a failed job from its `on_error_gcode` ends it as `cancelled`, which OrcaSonar reports as a cancel ([L-SONAR-28](appendix-c-known-limitations.md#l-sonar-28)). A firmware that is itself in its `shutdown` or `error` state gives `FAILED` with `print_error` `1`. On stock Klipper it never reports `PREPARE`, so a job goes straight from `IDLE`, `FINISH` or `FAILED` to `RUNNING` ([L-SONAR-12](appendix-c-known-limitations.md#l-sonar-12)). It also sends the raw native state as `klipper_state` ([Fields the Slicer ignores](#fields-the-slicer-ignores)).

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
| `gcode_state` | The job state; the device page needs it |
| `mc_percent`, `mc_remaining_time` | Progress and minutes left; integers, `0` when idle |
| `print_error` | `0`: no error dialog |
| `nozzle_temper`, `nozzle_target_temper` | The single tool's temperature and target |
| `bed_temper`, `bed_target_temper` | The bed's temperature and target |
| `sdcard` | Storage is usable; without it the Slicer refuses to print over the LAN |
| `support_send_to_sd` | Enables *Send to printer storage* |
| `fan_gear` | Optional: fan readings (all off) |
| `spd_lvl`, `spd_mag` | Optional: the selected speed level and its percentage |

While a job is loaded the Printer adds `subtask_name`, and `layer_num`/`total_layer_num` while printing. `ams` and `vir_slot` belong to level 5: a Printer that reports any filament slot, its spool holder included, MUST send both in every full snapshot, as in [Example: single tool, no box](06-filament.md#example-single-tool-no-box) ([Delivery rules](06-filament.md#delivery-rules)). This Printer reports none, so the Slicer shows no external spool and *Sync filaments* has nothing to read. A Printer with a camera adds `ipcam` ([Camera](08-camera.md)).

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

- **yes**: the Slicer needs the field to work.
- **print**: the Slicer needs it before it lets the user send a print.
- **no**: optional. If it is never sent, the Slicer keeps its default.

The Slicer reads most fields without type checks. A field of the wrong JSON type stops parsing of the rest of that report, while fields already applied stay applied. Use exactly the types below. In particular, fan speeds are decimal **strings** and layer numbers are **integers**.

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
| `sdcard` | boolean | **print** | Printer storage present and usable. Reset when absent, so every full snapshot carries it ([Storage](#storage-and-status-level-capability-flags)) |
| `support_send_to_sd` | boolean | **print** | Printer accepts files sent to its storage ([Storage](#storage-and-status-level-capability-flags)) |

### Job and progress

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state (see [Print state machine](#print-state-machine)) |
| `mc_percent` | integer (or string of digits) | **yes** | Progress, 0–100. Any other value, including a fractional number or `"26.5"`, is ignored |
| `mc_remaining_time` | integer (or numeric string) | **yes** | Remaining time in **minutes**. `0` while unknown. A fractional number is ignored, and a string that does not start with a number stops parsing of the report |
| `subtask_name` | string | **yes** | Job display name, shown in the job panel. Needed while a job is loaded. It may be absent while `IDLE` |
| `gcode_file` | string | no | File being printed. The Slicer treats a job whose `gcode_file` contains `auto_cali_for_user` as the printer's built-in calibration, which blocks new prints while it runs, and one that contains `extrusion_cali`, `auto_filament_cali`, `user_cali_manual_pa` or `abs_flowcalib_cali` as one of its calibration-wizard prints. A Printer SHOULD NOT report a user job under such a name |
| `layer_num` | integer | no | Current layer |
| `total_layer_num` | integer | no | Total layers. Absent or `0` hides the layer readout. Reset when absent |
| `gcode_file_prepare_percent` | string | no | Decimal 0–100, shown during `PREPARE` |
| `thumbnail_url` | string | no | `http://` or `https://` URL of a PNG or JPEG image that the Slicer fetches with a plain `GET`, without credentials, and scales to its job thumbnail, for a local (non-cloud) job. The Cloud relays the report unchanged to its MQTT clients, so the URL MUST NOT carry credentials |
| `print_type` | string | no | Values `idle`, `local`, `cloud`, `system`. `system` marks a system or calibration job, and disables part skipping |
| `queue_number` | integer | no | Cloud slicing queue position. Reset to `0` when absent |
| `job_id` | string or integer | no | Job identity. OPCP 1.1 defines no job id for a Printer to report, and a Printer SHOULD omit it. The Orca printer agent never waits on it; the Slicer copies it into the error-dialog forms of `print.resume`, `print.stop` and `print.ignore` (as `""` when it is absent), where a Printer ignores it |
| `task_id`, `subtask_id`, `project_id`, `profile_id` | string | no | Cloud task identity. When `subtask_id`, `project_id` and `profile_id` are all present and none is empty or `"0"`, the Slicer treats the job as a cloud task and looks it up through the signed-in account's cloud service instead of showing it as a local file job. An Orca Printer SHOULD omit them, or send `"0"`, so the job is treated as a local file job |
| `plate_idx` | integer or numeric string | no | Plate index of the job |
| `job_attr` | integer | no | Job bitmask (bits 4–7 = job state) |

### Stage fields

| Field | Type | Required | Description |
|---|---|---|---|
| `stg` | array of integer | no | Stage ids of the current job, in order. The stage label is shown only when this array is non-empty |
| `stg_cur` | integer | no | Current stage id (labels below), `255` or `-1` when idle |
| `mc_print_stage` | integer or numeric string | no | Coarse stage: `"1"` when idle or finished and `"2"` while printing. The Slicer uses it only to detect the end of its own calibration print (value `1`) |
| `mc_print_sub_stage` | integer | no | Parsed. Not rendered |
| `mc_print_error_code` | integer | no | Parsed. Not rendered. A string value is ignored |

`stg_cur` ids map to the labels below. Any other id shows no label, and `58` also drives a dedicated thermal-preconditioning display.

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
| `nozzle_temper` | number | **yes** (single tool) | Nozzle °C. Used only while the Slicer's tool count is 1: the default, which only `device.extruder.state` in the bit-field status form changes |
| `nozzle_target_temper` | number | **yes** (single tool) | Nozzle target °C, `0` = off |
| `bed_temper` | number | **yes** | Bed °C |
| `bed_target_temper` | number | **yes** | Bed target °C, `0` = off |
| `chamber_temper` | number | no | Chamber °C. Parsed for every Printer, but the current value is displayed only for the X1-series `model_id`s of the Slicer's built-in printer data |
| `ctt` | number | no | Chamber target °C. Editable when `support_chamber_temp_edit` is true |
| `frame_temper` | number | no | Frame °C. Parsed |
| `nozzle_temp_range` | array of 2 integers | no | `[min, max]` limits for the nozzle target input |
| `bed_temp_range` | array of 2 integers | no | `[min, max]`. `max` caps the bed target input |
| `bed_temperature_limit` | integer | no | Bed target cap, used when `bed_temp_range` is absent |
| `device.extruder` | object | no | Per-tool temperatures and the active tool. Read only in the bit-field status form, that is when `cfg`, `fun`, `aux` and `stat` are all present (see below) |

**Multi-tool Printers.** OPCP 1.1 defines no multi-tool status of its own. Until it does, a multi-tool Printer SHOULD report as a single tool: tool 0 in `nozzle_temper` and `nozzle_target_temper`, no `cfg`, `fun`, `aux`, `stat` or `device`, and one `vir_slot` entry per tool. Its other tools are then not shown, and the OPCP commands keep working.

The Slicer reads per-tool state only from `device.extruder`, and only in the bit-field status form, which also changes how it controls the Printer: fans through `print.set_fan` instead of `print.gcode_line` `M106` ([Device-layer commands outside the protocol](05-commands.md#device-layer-commands-outside-the-protocol)), the extruder jog through `print.set_extrusion_length`, and the speed level and lamp state from `cfg` bits ([L-SLICER-16](appendix-c-known-limitations.md#l-slicer-16)). A Printer that sends the bit-field status form receives these commands, which OPCP does not define.

<details>
<summary><code>device.extruder</code> fields (bit-field status form only)</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `state` | integer | yes | Bits 0–3 = tool count. Bits 4–7 = active tool. Bits 8–11 = target tool. Bits 12–14 = switch state |
| `info[]` | array of object | yes | One entry per tool. Every key below MUST be present |
| `info[].id` | integer | yes | Tool index, 0-based |
| `info[].temp` | integer | yes | Bits 0–15 = current °C. Bits 16–31 = target °C |
| `info[].info` | integer | yes | Bit 1 = filament in extruder, bit 2 = filament in buffer, bit 3 = nozzle installed |
| `info[].filam_bak` | array of integer | yes | Backup slots, `[]` if none |
| `info[].spre`, `info[].snow`, `info[].star` | integer | yes | Previous, current and target slot: bits 0–7 = slot, bits 8–15 = unit. Nothing loaded is `((255 − tool) << 8) \| 0xFF` (65535 for tool 0, 65279 for tool 1); `0` means box 0, slot 0 ([Active slot](06-filament.md#active-slot)) |
| `info[].stat` | integer | yes | Bits 0–15 = feeder status, bits 16–31 = RFID status. `0` if unknown |
| `info[].hnow` | integer | yes | Current nozzle id. `0` if unknown |

</details>

### Fans, speed and lights

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_gear` | integer | no | Packed PWM, 0–255 per byte. Bits 0–7 = part cooling, bits 8–15 = auxiliary (`big_fan1`), bits 16–23 = chamber (`big_fan2`). When present, the three string fields below are ignored |
| `cooling_fan_speed` | string | no | Part cooling fan, decimal **0–15** |
| `big_fan1_speed` | string | no | Auxiliary fan, decimal 0–15 |
| `big_fan2_speed` | string | no | Chamber fan, decimal 0–15 |
| `heatbreak_fan_speed` | string | no | Decimal. Parsed, not rendered |
| `spd_mag` | integer | no | Speed percentage (100 = normal), shown as the speed label. SHOULD report the factor in effect after `print.print_speed` |
| `spd_lvl` | integer | no | Speed preset: 1 Silent, 2 Standard, 3 Sport, 4 Ludicrous. Selects the entry in the speed menu. Whenever `cfg` is present, even as `""`, `cfg` bits 8–10 replace it, and an empty `cfg` gives 0 (none). The factor each level maps to is the Printer's choice ([`print.print_speed`](05-commands.md#printprint_speed)) |
| `lights_report` | array of object | no | `{"node": string, "mode": "on" \| "off" \| "flashing"}`, one entry per light the Printer shows (a light its owner hid is left out), in the order `chamber_light`, `chamber_light2`, `toolhead_light`, `work_light` ([`system.ledctrl`](05-commands.md#systemledctrl)). The Slicer reads node `chamber_light` for its lamp toggle; the Cloud shows a switch per node. Once a session has reported a light, a Printer with no light left sends `[]`, never leaving the field out. When `cfg`, `fun`, `aux` and `stat` are all present and `cfg` is non-empty, `cfg` bit 7 overrides it |

Fan readings are displayed in 10 % steps. A `fan_gear` byte `b` shows round(b / 25.5) × 10 %. A string value `s` shows floor(s / 1.5) × 10 %, so `"15"` is 100 % and `"8"` is 50 %. Each string fan that is absent and has no `fan_gear` reads as 0.

A Printer leaves out the string field of a fan it does not have or does not show, such as one its owner hid. On a Printer with several tools, `cooling_fan_speed`, `heatbreak_fan_speed` and the `toolhead_light` entry describe the active tool, and are absent while that tool has no such fan or light. A field that goes away needs a full snapshot, because a diff cannot remove it ([Full snapshots and diffs](#full-snapshots-and-diffs)).

> **Reference implementation.** OrcaSonar reports the four string fan fields as percentages (`"0"`–`"100"`), not on the 0–15 scale, and does not send `fan_gear` or `spd_lvl` ([L-SONAR-07](appendix-c-known-limitations.md#l-sonar-07)).

### Storage and status-level capability flags

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | **print** | Printer storage present and usable. Absent or `false` ⇒ "no storage", which blocks LAN printing. Reset when absent, so every full snapshot carries it ([Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status)) |
| `support_send_to_sd` | boolean | **print** | Printer accepts files sent to its storage. *Send to printer storage* stays disabled until a `true` arrives here or in the manifest flags |
| `support_bed_leveling` | integer | no | 0 none, 1 on/off, 2 automatic. Offers the bed-levelling step of the Calibration dialog ([Capability flags the Slicer reads](#capability-flags-the-slicer-reads)) |
| `support_print_all` | boolean | no | Allows "print all plates". Default false. Read from `push_status` only, never from the manifest |
| `support_print_without_sd` | boolean | no | Lifts the storage check for non-LAN printing. Read from `push_status` only |
| `support_mqtt_alive` | boolean | no | `true` stops the Slicer sending `pushing.start` after 20 s of silence |
| Other `support_*` | boolean | no | The flags of [Capability flags the Slicer reads](#capability-flags-the-slicer-reads), which also lists the ones read from `push_status` only. Non-boolean values are ignored |
| `cfg`, `fun`, `fun2`, `aux`, `stat` | string (hex) | no | Capability and option bitfields. When `cfg`, `fun`, `aux` and `stat` are all present (the bit-field status form), the Slicer decodes their bits and reads `device.*`. A Printer SHOULD omit them (see [Multi-tool Printers](#temperatures)) |
| `home_flag`, `flag3` | integer | no | Bitfields. SHOULD be omitted |

### Errors

| Field | Type | Required | Description |
|---|---|---|---|
| `print_error` | integer | **yes** | Active job error code, `0` (or any value ≤ 0) = none. Each new positive value opens an error dialog showing the code as `XXXX-XXXX` (hex), plus a message on the job panel. Bits 12–15 give the level: `0x4` error, `0x8` warning, `0xC` info |
| `hms` | array of object | no | Health items `{"attr": uint32, "code": uint32}`. `attr` bits 24–31 = module, 16–23 = module number, 8–15 = part. `code` bits 16–31 = level, 0–15 = message code. Other keys are ignored. The list replaces the stored one; send `[]` to clear |

Message texts, and the action buttons of the error dialog, for both `print_error` and `hms` come from an error-text catalogue keyed by the device id's serial prefix, its first three characters. The Slicer ships catalogues for the prefixes `093`, `094`, `20P`, `22E`, `239`, `26A` and `31B`, and while another agent's network plug-in is enabled it fetches the catalogue of any other serial prefix online. A device id that does not begin with a serial prefix, for example one that begins with a letter as `printer-0a1b2c3d4e` does, finds no catalogue: the dialog says "Unknown error." and shows no action button, and HMS items have no description. OPCP 1.1 defines no field whose text the Slicer shows for a Printer's error, and no allocation of `print_error` or `hms` codes to vendors; with such a device id no code carries a catalogue meaning. Until 1.1 defines them, a Printer SHOULD keep `print_error` codes in the bit layout above (so the level shows correctly), SHOULD use a device id that does not begin with a serial prefix, and MAY carry its own text under `ext` ([Vendor fields](12-versioning.md#vendor-fields)), which the Slicer ignores.

The dialog follows `print_error`. It opens once for each change to a new positive value; the same value sent again does not reopen it, and a value of `0` or below clears the error message of the job panel. When the user closes the dialog, the Slicer sends `system.uiop` with `action` `"close"`. The other error-dialog commands (`print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.resume` and `print.stop` with `err`, `print.buzzer_ctrl`) come only from the buttons a catalogue entry lists, so a Printer without a catalogue receives only `system.uiop` ([Error dialog](05-commands.md#error-dialog)). A Printer SHOULD keep `print_error` at its code while the condition lasts, SHOULD return it to `0` when the condition clears, when the next job starts or on `print.clean_print_error`, and SHOULD report `0` before it raises the same code again. A `system.uiop` close tells it the user has seen the error; it MAY close its own dialog then.

### Connectivity

| Field | Type | Required | Description |
|---|---|---|---|
| `wifi_signal` | string | no | `"<dBm>dBm"`, for example `"-52dBm"`. Above −45 shows as strong, −45 to −60 as medium, below −60 as weak. Absent shows medium |
| `net` | object | no | `conf` (integer, bit 0 = wired) and `info[]` (`ip` as uint32, first octet in the low byte). The Slicer **replaces its stored device address** with each non-zero `ip` in turn, so the last one wins, and stops at the first entry without an `ip`. A Printer SHOULD omit it, and one that sends it MUST give only an `ip` at which the Slicer reaches the Printer |
| `online` | object | no | `ahb` (boolean), `rfid` (boolean), `version` (integer). A change of `version` makes the Slicer re-request `info.get_version` |

### Firmware update state

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.status` | string | no | Recognised values: `DOWNLOADING`, `FLASHING`, `UPGRADE_REQUEST`, `PRE_FLASH_START` and `PRE_FLASH_SUCCESS` (in progress, which blocks printing), and `UPGRADE_SUCCESS`, `DOWNLOAD_FAIL`, `FLASH_FAIL`, `PRE_FLASH_FAIL` and `UPGRADE_FAIL` (finished). Used only when `dis_state` is absent |
| `upgrade_state.dis_state` | integer | no | 0 none, 1 available (shown as none on the LAN), 2 in progress (blocks printing), 3 finished (triggers `info.get_version`). Because the Slicer shows 1 as none on the LAN, a Printer that offers an update over the LAN SHOULD omit `dis_state` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |
| `upgrade_state.progress` | string | no | Decimal percentage. MUST be a string |
| `upgrade_state.new_version_state` | integer | no | `1` = new version available. When `dis_state` is absent and `status` is neither in progress nor finished, it enables the *Update firmware* button of the device page's *Update* tab |
| `upgrade_state.force_upgrade`, `upgrade_state.consistency_request` | boolean | no | `true` makes the print dialog refuse to print until the user updates, and makes the *Update* tab ask the user to confirm the update (`upgrade.upgrade_confirm` or `upgrade.consistency_confirm`) |
| `upgrade_state.err_code` | integer | no | Last update error |
| `upgrade_state.module`, `upgrade_state.message`, `upgrade_state.ota_new_version_number` | string | no | Display data |
| `upgrade_state.new_ver_list` | array | no | `{name, cur_ver, new_ver}` per module |

> **Reference implementation.** OrcaSonar reports `status` `UPGRADING` after a confirmation, and never sends `dis_state`. The Slicer does not recognise `UPGRADING` ([L-SONAR-24](appendix-c-known-limitations.md#l-sonar-24)).

### Fields defined in other chapters

| Field | Type | Required | Description |
|---|---|---|---|
| `ams`, `vir_slot` | object, array | no | Level 5. Defined in [Status model](06-filament.md#status-model). `ams` holds `ams[]` units, `ams_exist_bits` and `tray_exist_bits`. `vir_slot[]` holds one external slot per tool. A Printer that implements level 5 MUST send both in every full snapshot, also without a multi-material unit ([Delivery rules](06-filament.md#delivery-rules)); without `vir_slot` the Slicer shows no external spool |
| `filament_state`, `topology_state` | object | no | Defined in [Vendor-neutral views](06-filament.md#vendor-neutral-views-optional). No client reads them in 1.1 |
| `ipcam`, `xcam` | object | no | Defined in [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `nozzle_diameter`, `nozzle_type` | number or string, string | no | Nozzle data, read only when both are present. When the Printer omits them, the Slicer fills them from the capability manifest (see [Capability reporting](#capability-reporting-infoget_capabilities)) |
| `s_obj` | array of integer | no | Skipped objects, defined with the print-control commands |
| `cali_version` | integer | no | Version of the Printer's pressure-advance table, at the top level of the `print` object. `0` or more enables the calibration wizard's *Manage result*; each change makes the Slicer send `print.extrusion_cali_get`. Absent means `-1`, no table ([Calibration](05-commands.md#calibration)) |

### Fields the Slicer ignores

The Slicer ignores these fields.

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

> **Reference implementation.** OrcaSonar emits these fields for Cloud clients, each only while its source reports a value (`mc_print_duration` and `filament_used_mm` only while non-zero). The source is the firmware, except that `current_layer` and `total_layer`, like `layer_num` and `total_layer_num`, come from the layer markers of the file being printed when the firmware reports no layer ([Source of the status snapshot](appendix-d-reference-implementation.md#source-of-the-status-snapshot)).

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
| `result` | string | yes | `"success"` or `"fail"`, as on every reply ([Reply fields](03-message-envelope.md#reply-fields)). A `"fail"` reply stops the Slicer's retries; the Slicer reads the module list also from a reply without `result`, but the Cloud does not route such a reply as an echo |
| `errno` | integer | yes | `0` on success |
| `module` | array of object | yes | At least one entry. The list replaces the Slicer's module list |
| `module[].name` | string | yes | Module id, unique within the list (for a repeated name only the first entry is kept). `ota` is the main firmware: its `sw_ver` is the Printer's firmware version |
| `module[].sw_ver` | string | yes | Version string. An empty value makes the Slicer re-request the version (below) |
| `module[].sn` | string | SHOULD | Module serial. A module other than `ota` and `xm` without a non-empty `sn` makes the Slicer re-request the version (below) |
| `module[].hw_ver`, `module[].product_name` | string | no | Display data |
| `module[].visible` | boolean | no | Module shown in the update view |
| `module[].new_ver`, `module[].sw_new_ver` | string | no | Available version. `new_ver` is read only when `visible` is present |
| `module[].flag` | integer | no | Firmware flag |

The Slicer clears its module list before it reads the reply. A module field of another type than the table gives (for example a numeric `sw_ver` or a string `flag`) stops the reading there, which can leave the module list empty and the device never ready.

If any module has an empty `sw_ver`, or any module other than `ota` or `xm` has an empty `sn`, the Slicer re-sends `info.get_version` 2 s after each such reply, until a reply passes this check or 11 re-sends have gone out. The budget is re-armed whenever the Slicer requests the version afresh, for example on each LAN connect or when `online.version` changes. A reply with `result: "fail"` gets no re-send. The Slicer also exempts `xm`, a module name an OPCP Printer has no use for. A Printer that reports a single `ota` module needs no `sn` at all and never triggers these re-sends.

> **Reference implementation.** OrcaSonar reports an `ota` module plus one module per MCU, and the MCU modules carry no `sn`, so every LAN connection to it spends the whole re-send budget ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)). While no firmware has been detected it answers a single module `{"name": "orcasonar", "sw_ver": "1.1.0", "visible": true}`, and once the firmware is detected but before its versions are read, `{"name": "ota", "sw_ver": "unknown", "visible": true}`.

## Capability reporting (`info.get_capabilities`)

The capability manifest tells the Slicer which optional commands and features the Printer bridges. It also tells the Slicer which hardware features the Printer has. The Slicer requests it once per connection, as the fourth message of the connect sequence. The reply is the manifest merged into a success ack.

Fields marked **yes** in the table below MUST be in every manifest. The manifest SHOULD validate against the manifest schema `orca_capability_manifest_v1_1.schema.json`, which is published with the reference implementation ([Conformance artifacts](13-conformance.md#conformance-artifacts)); this text is normative, and where the schema and this text differ, the text wins. Keys this section does not define are allowed and ignored. What the clients read:

- The Slicer reads only `supported_commands`, `supported_features` (`fms`, `filament_slots`, `filament_mapping`), `capabilities.protocol`, `capabilities.flags` and `capabilities.topology.tools[].nozzle.diameter_mm`, and never checks `result` ([How the Slicer uses the manifest](#how-the-slicer-uses-the-manifest)).
- The Cloud uses the reply only when `result` is `"success"`, returns `protocol_version` and `conformance_level` in its printer information, and passes the `capabilities` block through unchanged; its web dashboard reads only `capabilities.flags`. It relays commands from its own allow-list, not from `supported_commands`, and validates nothing else.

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
        "support_flow_calibration": null,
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
| `protocol_version`, `schema_version` | string | yes | `"1.1.0"`, three dotted numbers. Informational: the Slicer does not read them; the Cloud returns `protocol_version` in its printer information |
| `profile` | string | yes | `vendor_backend` when the firmware, or software on the printer's own controller, implements OPCP itself; `bridge_adapter` when a separate service translates OPCP to a firmware that speaks another protocol (OrcaSonar for Klipper is one). No client changes its behaviour on the value; it decides only which Core minimum the schema checks ([Profiles and levels](13-conformance.md#profiles-and-levels)) |
| `conformance_level` | string | yes | `Core`, `Extended` or `Optional`. Informational: the Slicer does not read it; the Cloud returns it in its printer information. Only `Core` has machine-checked content ([Profiles and levels](13-conformance.md#profiles-and-levels)) |
| `agent_id` | string | no | Implementation id |
| `supported_commands` | array of string | yes | `namespace.command` names the Printer accepts, each matching `^(pushing\|info\|print\|system\|camera\|xcam\|upgrade\|event\|files)\.[a-z_]+$` |
| `required_status_fields` | array of string | yes | `push_status` fields always present. Informational |
| `supported_features` | object | yes | Connector-scope features. Boolean values for the keys below; other keys MAY carry other types. The Slicer reads only `fms`, `filament_slots` and `filament_mapping`, and treats a missing or non-boolean value as `false` |
| `supported_features.lan` | boolean | yes | The LAN session of [LAN connection and handshake](02-lan-connection.md) is available |
| `supported_features.cloud` | boolean | yes | The Printer's Cloud leg ([Cloud relay: printer side](09-cloud-printer.md)) is enabled. Informational |
| `supported_features.diff_updates` | boolean | yes | The Printer sends `msg: 1` diffs. `true` for every Printer that follows this chapter |
| `supported_features.fms`, `.filament_slots`, `.filament_mapping` | boolean | no | Filament gates read by the Slicer ([Capability advertisement](06-filament.md#capability-advertisement)) |
| `supported_features.project_file_mapping` | boolean | no | `true` when the Printer honours `filament_mapping` on `print.project_file` ([Capability advertisement](06-filament.md#capability-advertisement)). Read by whoever starts a Cloud print job; the Slicer does not read it |
| `supported_features.console_stream` | boolean | no | `true` when the Printer sends [`event.console.output`](05-commands.md#eventconsoleoutput) on the Cloud leg from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, which needs `hibernate` in its connector capability map ([Console stream](09-cloud-printer.md#console-stream)). The Slicer does not read it |
| `supported_features.camera`, `.ai_detection`, `.upgrade`, `.binding` | boolean | no | Informational; no client gates on them. `binding` means the Printer is paired with a Cloud account |
| `bridge_requirements` | object of boolean | for `bridge_adapter` at `Core` | Self-declaration that the translator meets the bridge pipeline. At `Core` the schema requires all six keys and requires each to be `true`: `native_transport_ingest` (it reads the firmware's own interface), `normalization` (it converts native types, enums and nulls to the canonical ones), `capability_mapping` (it maps the firmware's features onto the manifest's features and flags), `canonical_emit` (it emits canonical replies, status and events), `status_cache` (it keeps a status cache from which it builds full snapshots when the firmware delivers only changes) and `thread_safe_callbacks` (it delivers firmware callbacks without races). No client reads them |
| `capabilities.flags_schema` | string | no | `"orca.capabilities.v1"` |
| `capabilities.protocol.supported_commands`, `.features` | array, object | no | Same meaning as the top-level fields. The Slicer merges both lists. For features, the `protocol` copy wins |
| `capabilities.flags` | object | no | Hardware flags named `support_` followed by lower-case letters, digits and `_`, valued boolean, integer, object or `null`. [Capability flags the Slicer reads](#capability-flags-the-slicer-reads) lists the ones the Slicer acts on, and [Capability flags the Cloud reads](#capability-flags-the-cloud-reads) the one only the Cloud reads |
| `capabilities.topology` | object | no | Tool structure ([Topology](06-filament.md#topology-structure-versus-state)). When present it carries `topology_schema` `"orca.topology.v1"` and `structure_hash`: `"sha256:"` followed by the first 16 lower-case hex digits of the SHA-256 of the block without `structure_hash`, serialised as compact JSON (no spaces) with the keys sorted at every level and numbers in their shortest form (`0.4`, `1`). No client verifies the hash. The Slicer reads only `tools[].nozzle.diameter_mm` |
| `capabilities.machine_model` | object | no | `{name, model_id}` declared by the operator. Informational: the Cloud passes it through in its printer information, and no client interprets it |

Flags follow a tristate contract. `true`, `false`, an integer or an object is authoritative. `null` or an absent key means unknown, and the Slicer keeps the value it already has (its default, or what `push_status` last set). A Printer MUST NOT send `false` to mean "unknown".

### How the Slicer uses the manifest

| Input | Slicer behaviour |
|---|---|
| `filament_slots` | Enables `print.ams_filament_setting` |
| `fms` **and** the command listed | Enables `print.ams_change_filament`, `print.ams_control`, `print.ams_user_setting`, `print.ams_get_rfid` and `print.auto_stop_ams_dry` |
| Command listed | Enables any other `print.ams_*` command |
| `filament_mapping` | Enables per-print filament mapping on `print.gcode_file` |
| Any other command | Not gated: sent whether or not it is listed |
| `topology.tools[]` | The first positive `nozzle.diameter_mm` is stamped as `nozzle_diameter` with `nozzle_type: "N/A"` on later `push_status` reports that carry no `nozzle_diameter` |
| `flags.support_bed_leveling` (integer), `flags.support_chamber_temp_edit` (boolean or `{min, max}`), and booleans `support_send_to_sd`, `support_chamber`, `support_aux_fan`, `support_chamber_fan`, `support_mqtt_alive`, `support_tunnel_mqtt`, `support_timelapse`, `support_flow_calibration`, `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect`, `support_nozzle_blob_detect`, `support_lidar_calibration`, `support_auto_recovery_step_loss`, `support_filament_backup`, `support_update_remain`, `support_ams_humidity`, `support_prompt_sound`, `support_filament_tangle_detect`, `support_1080dpi`, `support_cloud_print_only`, `support_command_ams_switch`, `support_motor_noise_cali`, `support_user_preset`, `support_refresh_nozzle` | Set the Slicer's matching device flags; [Capability flags the Slicer reads](#capability-flags-the-slicer-reads) gives the effect of each. Other flags in the manifest are ignored |

The Slicer refuses a gated command locally, with a "not supported" message, and never sends it. It forgets a device's manifest when it connects, disconnects or loses the connection, and when the device is unbound. Until a new reply arrives, gated commands are refused. Any `get_capabilities` reply replaces the cached manifest, including a `result: "fail"` reply, which leaves every gated command refused. A Printer cannot push a manifest change into a live session; the Slicer picks it up on its next connection.

Capability sources have no ranking. Each one writes the Slicer's flags when it is parsed:

1. Manifest flags are applied when the reply arrives.
2. `support_*` fields in `push_status` are re-applied from the merged document on every report.
3. Within one report, the bitfields `fun` and `cfg` are decoded after the `support_*` booleans.

A flag that is present in both the manifest and `push_status` therefore ends up with the `push_status` value. A Printer SHOULD report identical values in both places.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: info.get_capabilities
    Printer-->>Slicer: manifest (features, commands, flags, topology)
    Note over Slicer: cache per device, set flags
    Printer-->>Slicer: push_status (no nozzle_diameter)
    Note over Slicer: stamps nozzle_diameter from topology
    Note over Slicer: user starts an AMS action
    alt command enabled by the manifest
        Slicer->>Printer: print.ams_change_filament
    else not enabled
        Note over Slicer: refused locally, not sent
    end
```

> **Reference implementation.** OrcaSonar reports every hardware flag it cannot observe as `null`, and always sends its connector flags `support_tunnel_mqtt`, `support_mqtt_alive`, `support_print_all`, `support_print_without_sd`, `support_cloud_print_only`, `support_user_preset` and `support_save_remote_print_file_to_storage`. It sends `support_print_all` and `support_print_without_sd` only in the manifest, where the Slicer does not read them, so "print all plates" stays refused. `support_mqtt_alive` is always `true`, so a signed-in Slicer sends it no `pushing.start` probe on either leg. It does not advertise `console_stream`.

### Capability flags the Slicer reads

Each flag below sets one device flag in the Slicer. "Manifest, status" means the Slicer reads it from `capabilities.flags` and from `push_status`, with the merge order above; "status" means `push_status` only. A flag that is absent or `null` keeps the Slicer's value, which starts as the default in the table. The last column is the value for a typical Orca printer: a single-tool printer without AI camera, multi-material unit or calibration routines; a Printer sends `true` only for a feature it implements. A control that a flag shows sends its command whether or not the command is listed in `supported_commands`, except the `print.ams_*` commands, which also need the manifest's filament gates ([How the Slicer uses the manifest](#how-the-slicer-uses-the-manifest)); the gate of each command is in the [command summary](05-commands.md#summary).

<details>
<summary>Every flag, its effect, default and typical value</summary>

| Flag | Type | Read from | What it changes in OrcaSlicer | Absent or `null` | Typical Orca printer |
|---|---|---|---|---|---|
| `support_send_to_sd` | boolean | manifest, status | Enables *Send to printer storage*; without `true` the send dialog refuses | `false` | `true` |
| `support_bed_leveling` | integer | manifest, status | Non-zero offers the bed-levelling step of the Calibration dialog (`print.calibration` bit 1) and the print dialog's bed-levelling option, which the Orca agent does not transmit | `0` | `0`, or `1` if `print.calibration` bit 1 levels the bed |
| `support_chamber` | boolean | manifest, status | Marks an enclosure: the print dialog's notice for high-temperature filament then also asks the user to close the door | `false` | `true` for an enclosed printer |
| `support_chamber_temp_edit` | boolean, or `{min, max}` in the manifest | manifest, status (in `push_status` with `support_chamber_temp_edit_range` `[min, max]`) | Makes the chamber target editable on the device page within the range, which sends `print.set_ctt` | `false` | `false`, or the range of a heated chamber |
| `support_aux_fan`, `support_chamber_fan` | boolean | manifest, status | Show the auxiliary and the chamber fan control (`print.gcode_line` `M106 P2`, `M106 P3`) | `false` | `true` for each fan fitted |
| `support_mqtt_alive` | boolean | manifest, status | `true` stops the signed-in Slicer's `pushing.start` probe ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)) | `false` | `true` when the Printer publishes at least every 10 s, on the LAN and on the Cloud leg while awake |
| `support_timelapse` | boolean | manifest, status | Shows the timelapse indicator beside the camera view, on or off from `ipcam.timelapse` | `false` | `true` if the Printer records timelapses |
| `support_flow_calibration` | boolean | manifest; status, with another meaning | From the manifest: offers automatic flow-ratio calibration in the calibration wizard (`print.flowrate_cali`). From `push_status`: offers automatic pressure-advance calibration in the wizard (`print.extrusion_cali`) and the print dialog's flow-dynamics option, which the Orca agent does not transmit | `false` | `false` unless the Printer implements the [calibration](05-commands.md#calibration) commands |
| `support_first_layer_inspect` | boolean | manifest, status | Shows the first-layer inspection switch of the *Print Options* dialog (`xcam.xcam_control_set` `first_layer_inspector`) and the button that opens the dialog | `false` | `false` |
| `support_ai_monitoring` | boolean | manifest, status | Shows the AI monitoring switch (`xcam.xcam_control_set` `printing_monitor`) and the *Print Options* button; with `support_lidar_calibration`, also the lidar step of the Calibration dialog (bit 0) | `false` | `false` |
| `support_build_plate_marker_detect` | boolean | manifest, status; also `true` while status `xcam` carries `buildplate_marker_detector` | Shows the build-plate marker switch (`xcam.xcam_control_set` `buildplate_marker_detector`) and the *Print Options* button | `false` | `false` |
| `support_lidar_calibration` | boolean | manifest, status | With `support_ai_monitoring`, offers the lidar step of the Calibration dialog (bit 0) | `false` | `false` |
| `support_auto_recovery_step_loss` | boolean | manifest, status | Shows the step-loss recovery switch (`print.print_option` `auto_recovery`) and the *Print Options* button | `false` | `true` if the firmware recovers from step loss |
| `support_prompt_sound` | boolean | manifest, status | Shows the prompt-sound switch (`print.print_option` `sound_enable`) inside the *Print Options* dialog | `false` | `true` if the Printer has a buzzer |
| `support_filament_tangle_detect` | boolean | manifest, status | Shows the tangle-detection switch (`print.print_option` `filament_tangle_detect`) inside the *Print Options* dialog | `false` | `false` |
| `support_filament_backup` | boolean | manifest, status | Shows the auto-refill switch of the *AMS Settings* dialog (`print.print_option` `auto_switch_filament`) and the backup hints of the filament mapping | `false` | `false` |
| `support_update_remain` | boolean | manifest, status | Shows the remaining-filament option of the *AMS Settings* dialog (`print.ams_user_setting` `calibrate_remain_flag`) | `false` | `false` |
| `support_1080dpi` | boolean | manifest, status | With more than one `ipcam.resolution_supported` value, offers the resolution switch (`camera.ipcam_resolution_set`) | `false` | `true` if the camera switches resolution |
| `support_cloud_print_only` | boolean | manifest, status | For a printer reached through a Cloud account only: `true` makes a print skip the LAN upload attempt. No effect on a LAN printer | `false` | `false` |
| `support_motor_noise_cali` | boolean | manifest, status | Offers the motor-noise step of the Calibration dialog (bit 3) | `false` | `false` |
| `support_user_preset` | boolean | manifest, status | Lists the user's own filament presets, besides the system presets, in the slot-edit and calibration-history dialogs | `false` | `true`, because a Printer stores any `tray_info_idx` |
| `support_refresh_nozzle` | boolean | manifest, status | Shows the nozzle refresh button of the *Printer Parts* dialog (`print.refresh_nozzle`) | `false` | `false` |
| `support_tunnel_mqtt`, `support_nozzle_blob_detect`, `support_ams_humidity`, `support_command_ams_switch` | boolean | manifest, status | Nothing with the Orca agent: no control or path uses them | `false` | omit |
| `support_print_all` | boolean | status | Allows *print all plates* | `false` | `true` if supported |
| `support_print_without_sd` | boolean | status | Lifts the storage check for printing that is not over the LAN | `false` | omit |
| `support_save_remote_print_file_to_storage` | boolean | status | Shows the switch for keeping Cloud-printed files in storage (`system.print_cache_set`) inside the *Print Options* dialog | `false` | `false` |
| `support_nozzle_offset_calibration`, `support_high_tempbed_calibration`, `support_clump_position_calibration` | boolean | status | Offer the nozzle-offset, high-temperature-bed and nozzle-clumping steps of the Calibration dialog (bits 4, 5 and 6) | `false` | `false` |
| `support_auto_flow_calibration` | boolean | status | With status `support_flow_calibration`, offers the automatic mode of the print dialog's flow-dynamics option, which the Orca agent does not transmit | `false` | omit |
| `support_chamber_temp_display`, `support_chamber_temp_switch_heating`, `support_build_plate_marker_detect_type` | boolean, integer, integer | status | Chamber and detector details with no effect a Printer needs | — | omit |

</details>

The *Print Options* button of the device page appears only when `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect` or `support_auto_recovery_step_loss` is `true`, so the switches inside the dialog (`support_prompt_sound`, `support_filament_tangle_detect`, `support_save_remote_print_file_to_storage`) are reachable only together with one of these four ([L-SLICER-18](appendix-c-known-limitations.md#l-slicer-18)). The Calibration dialog's vibration-compensation step (bit 2) is always offered.

### Capability flags the Cloud reads

The Cloud's web dashboard reads `capabilities.flags` from the manifest, which the Cloud passes through in its printer information. The flag below exists for the Cloud only; the Slicer does not read it.

| Flag | Type | Read from | What it changes in the Cloud | Absent or `null` |
|---|---|---|---|---|
| `support_tool_select` | boolean | manifest | `true` shows the tool switch of the printer's controls, which sends [`print.select_extruder`](05-commands.md#printselect_extruder) | The tool switch stays hidden |

A Printer sends `support_tool_select: true` only when it has two to fifteen tools and can switch to each of them with `print.select_extruder`, and `false` when it knows that this does not hold: one tool, more than fifteen, or a tool it cannot switch to. Until it knows, for example before it has read its firmware's configuration, it leaves the flag out. The flag says nothing about the moment: a Printer that sends `true` still refuses a switch while a job is printing or paused ([`print.select_extruder`](05-commands.md#printselect_extruder)).

> **Reference implementation.** OrcaSonar counts the hotends Klipper lists (`extruder`, `extruder1`, …) as the tools, and a tool as one it can switch to when Klipper has its `T<n>` command. It leaves the flag out until Klipper's objects are read, and while a tool that has no `gcode_macro T<n>` waits on `gcode/help`.

## Health and self-diagnosis

Printer health diagnostics (socket, authentication and camera faults) are not part of the Slicer protocol. A Printer reports a job-affecting fault through `gcode_state: "FAILED"` and `print_error`. A Printer MAY expose richer diagnostics elsewhere.

> **Reference implementation.** OrcaSonar serves `GET /healthz` on its HTTP port and adds the same issue list to its Cloud status snapshot ([Status checkpoints](09-cloud-printer.md#status-checkpoints)). The Slicer reads neither.

## Implementation checklist

- [ ] Publish `{"print":{"command":"push_status",...}}` on `device/{device_id}/report`, with `msg` as the integer `0` or `1` and `sequence_id` as a numeric string from one counter of your own, `30000`–`999999999`, left off the idle keep-alive. Never put a `result` field in it. Publish reports and replies preferably at QoS 0, since the Slicer never acknowledges QoS 1.
- [ ] Answer every `pushing.pushall` with a full snapshot (`msg: 0`), and compute later diffs against that snapshot. Never answer `pushall`, `info.get_version` or `info.get_capabilities` from a duplicate-request cache.
- [ ] Send a full snapshot first after startup, after any reset of your state source and after losing a diff.
- [ ] Send each changed field with its absolute value. Send arrays complete. Clear a value by sending an empty value, never by omitting the field.
- [ ] Send at least one report every 10 s, whether or not anything changed: on the LAN always, through the Cloud while awake. After 30 s of silence the Slicer shows the printer as disconnected. A minimal diff works as a keep-alive.
- [ ] Report `gcode_state` using only `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` or `SLICING`. Report a cancel as `FAILED` with `print_error: 0`.
- [ ] Always include `gcode_state`, `mc_percent`, `mc_remaining_time` (minutes), `print_error`, `subtask_name` while a job is loaded, the bed temperatures and the nozzle temperatures (a multi-tool Printer reports tool 0 there), and `sdcard: true` if the Printer accepts prints. Compare your answers with the [minimal conforming Printer](#minimal-conforming-printer).
- [ ] Use the exact JSON types in the field registry: fan strings on the 0–15 scale, or `fan_gear`; integer layers; string `upgrade_state.progress`.
- [ ] Omit the fields the registry marks for omission (`cfg`, `fun`, `aux`, `stat`, `device`, `home_flag`, `job_id`, cloud task ids, `net`).
- [ ] Answer `info.get_version` with at least one module: `ota` holding the firmware version, a non-empty `sw_ver` on every module, and an `sn` on every module other than `ota` and `xm`.
- [ ] Answer `info.get_capabilities` with a manifest that carries every required key and validates against the manifest schema. List every command you accept and set `fms`, `filament_slots` and `filament_mapping` truthfully. Use `null`, never `false`, for unknown flags. Give `tools[].nozzle.diameter_mm` when known.
- [ ] Keep `support_*` values identical in the manifest and in `push_status`. If the Printer supports them, send `support_print_all` and `support_print_without_sd` in `push_status`: the Slicer does not read them from the manifest.
- [ ] For a Cloud tool switch, send the manifest flag `support_tool_select`: `true` only with two to fifteen tools that the Printer can each switch to, `false` when it knows otherwise, and no flag until it knows.
- [ ] Keep every report under 64 KiB.
