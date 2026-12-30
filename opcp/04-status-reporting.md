# Status reporting and data model

Part of the [Orca Printing Communication Protocol](README.md) specification.

Status reporting tells a Client what the Printer is doing: job state, progress, temperatures, fans, lights and errors. The Printer publishes its state as `print.push_status` reports, each a full snapshot or a diff, and answers `pushing.pushall` with a full snapshot. Its replies to `info.get_version` and `info.get_capabilities` name its firmware versions and the features it supports.

This chapter defines the reports and how they combine, the print states, the status fields, and those two replies. The filament slots (`ams`, `vir_slot`) and the camera fields (`ipcam`, `xcam`) travel in the same reports and are defined in [Filament system](06-filament.md) and [Camera](08-camera.md). The chapter applies from level 2 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## How status is delivered

Status reports travel on the report topic, and the requests that this chapter defines on the request topic ([Topics and QoS](02-lan-connection.md#topics-and-qos)). Every Client receives every report, the full snapshots that answer other Clients' requests included ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)).

| Message | Direction | Purpose |
|---|---|---|
| `print.push_status` | Printer → Client | A full snapshot or a diff of the Printer's state |
| `pushing.pushall` | Client → Printer | Asks for a full snapshot. The answer is a `print.push_status`, not a reply |
| `info.get_version` | Client → Printer, reply | The list of firmware modules |
| `info.get_capabilities` | Client → Printer, reply | The capability manifest, which the Printer also publishes unasked when it changes ([Manifest lifetime](#manifest-lifetime)) |
| `event` (`client.connected`, `client.disconnected`) | Printer → Client | Availability events, not status reports ([`event.client.connected` / `event.client.disconnected`](05-commands.md#eventclientconnected--eventclientdisconnected)) |

## `print.push_status`

`print.push_status` is the status report: a Printer MUST publish its state in this form, on the report topic. It does so on its own as its state changes ([Cadence and liveness](#cadence-and-liveness)), and in answer to [`pushing.pushall`](#pushingpushall). The envelope fields of a report are below; the status fields it carries are in the [field registry](#field-registry).

A `push_status` MUST NOT carry a `result` field: `result` marks a reply ([Message classes](03-message-envelope.md#message-classes)). [Size limits](03-message-envelope.md#size-limits) gives the size limit of a report.

```json
{ "print": { "command": "push_status", "msg": 1, "sequence_id": "31002", "print_percent": 26 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"push_status"` |
| `msg` | integer | yes | `0` = full snapshot, `1` = diff. A Printer MUST send it as a JSON integer: a Client MAY discard a report whose `msg` is absent or has any other value, the strings `"0"` and `"1"` included |
| `sequence_id` | string | SHOULD | On a report that carries state: the Printer's own value, a string of decimal digits ([`sequence_id`](03-message-envelope.md#sequence_id)) |

[Timestamps](03-message-envelope.md#timestamps) defines `t_utc`, an optional time that stands beside `print` in the message, not inside it.

### Full snapshots and diffs

The state a Printer reports is one document, the merged document: the last full snapshot, its base, with every later diff merged into it.

- A full snapshot carries every status field the Printer reports, each with its current value. A Printer MAY send one at any time, and its later diffs build on it, so a Client MUST take every full snapshot as its new base, whether or not it asked for one.
- A diff is merged into that document: objects merge key by key at every depth, a scalar or an array replaces the old value whole, and a key that the diff leaves out keeps its value.
- The slot group is not merged: its keys, `ams` and `vir_slot`, are sent together, and each is replaced whole ([The slot group](06-filament.md#the-slot-group)).
- The error `message` has clearing rules of its own ([Errors](#errors)).
- `console` is a history, not state, and is no part of the merged document ([Console output](#console-output)).

A field that a full snapshot leaves out is not in the merged document. A Client MAY still go on using the value it had for it, unless the field's own definition gives the absence a meaning, as the definitions of `device.extruder` and `device.nozzle` ([Tool status](#tool-status)), `ams_status` ([Filament change progress](#filament-change-progress)), the error `message` ([Errors](#errors)), `sdcard` ([Storage and status-level capability flags](#storage-and-status-level-capability-flags)), `ipcam.streams` ([When `streams` is sent](08-camera.md#when-streams-is-sent)), `ipcam.flip_h`, `flip_v` and `rotation` ([Camera orientation](08-camera.md#camera-orientation)) and `cali_version` ([Fields defined in other chapters](#fields-defined-in-other-chapters)) do.

A diff that arrives before any full snapshot has no base and cannot be applied; [`pushing.pushall`](#pushingpushall) asks for a full snapshot.

What a diff carries:

- A diff MUST carry each changed field with its absolute value, never as a change from the value before. Nothing in a report lets a Client detect a lost diff, so a field missed in one diff stays stale until it changes again or a full snapshot arrives.
- A diff MAY carry a nested object partially (`"upgrade_state": {"progress": "40"}`) or whole; both merge the same way. `device.extruder` and `device.nozzle` are always sent whole ([Tool status](#tool-status)). A Printer MUST send an array complete (`lights_report`, `hms`, `vir_slot`, `ams.ams`), and an array that has become empty as `[]`. The one exception is `console`, of which a diff carries only the new entries.
- A diff cannot remove a field, except inside the slot group or under the clearing rules of the error `message`. To clear any other value in a diff, a Printer MUST send the clearing value its field defines, such as `""`, `0`, `false`, `[]` or, where expressly allowed, `null`, never leave the field out.

Besides its answers to [`pushing.pushall`](#pushingpushall), a Printer MUST send a full snapshot:

| When | Why |
|---|---|
| As its first report after it starts | No Client has a base for its diffs |
| As its first report after it has lost and regained the state it reports, for example when it reconnects to its firmware | The previous base is no longer valid |
| As its next report of state after a diff that it knows was not delivered, unless that diff carried only `console`. A loss it cannot observe, as at QoS 0, does not count | Clients missed a change and cannot detect it |

A Printer SHOULD also send a full snapshot after any change that removes a field, and SHOULD send in it an explicit empty value for each field it clears, because leaving a field out of a full snapshot need not clear it for every Client.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Note over Client: no full snapshot yet
    Printer-->>Client: push_status msg=1
    Note over Client: no base, the diff cannot be applied
    Client->>Printer: pushing.pushall
    Printer-->>Client: push_status msg=0
    Note over Client: new base, later diffs merge into it
    Printer-->>Client: push_status msg=1
```

### Example: full snapshot

A single-tool Printer mid-print, with one external slot and an MJPEG camera. Its manifest, its topology included, is the example in [Capability reporting](#capability-reporting-infoget_capabilities): the snapshot repeats each flag to which the manifest gives a value, except those the [Capability flags](#capability-flags) table marks *manifest*.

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
    "homed_axes": "xyz",
    "home_state": "idle",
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

A Printer publishes a report when its state changes. No command sets a report rate, and this protocol sets no time within which a report follows a change.

[Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) gives the liveness rule: how often a Printer publishes on the report topic whether or not anything changed, and the idle keep-alive it sends when nothing did.

## `pushing.pushall`

`pushing.pushall` asks for a full snapshot: a first base when a Client connects, or a new one when it cannot apply a diff.

The Printer MUST answer every `pushall`, at any time, with a full `print.push_status` (`msg: 0`), unless the request is over one of its bounds on commands ([Rate limiting](11-security.md#rate-limiting)). The answer carries the Printer's own status `sequence_id`, not the request's, and no separate reply is sent. It always reports the current state, also for a repeated `sequence_id` ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

```json
{ "pushing": { "command": "pushall", "sequence_id": "20002", "version": 1, "push_target": 1 } }
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"pushall"` |
| `sequence_id` | string | yes | String of decimal digits |
| `version` | integer | no | `1`, the only value defined. It has no effect |
| `push_target` | integer | no | `1`, the only value defined. It has no effect |

## Print state machine

`gcode_state` is the single source of job state, and its current value alone carries it. The protocol requires no order of values, but a Printer SHOULD follow the transitions of the state diagram below, which is part of this rule.

A Printer MUST send only the values in the table below. It MUST report a job that a user cancelled, with `print.stop` or in any other way, as `FAILED` with `print_error` `0x0300400C` (50348044), the cancel code, and a job that a fault ended as `FAILED` with the fault's own positive `print_error`. [Errors](#errors) says how long a code stays.

| `gcode_state` | Meaning | Job in progress |
|---|---|---|
| `IDLE` | No job | no |
| `PREPARE` | Job accepted, file being prepared; progress in `gcode_file_prepare_percent` | yes |
| `RUNNING` | Printing | yes |
| `PAUSE` | Paused | yes |
| `FINISH` | Job completed | no |
| `FAILED` | Job ended by a cancel or by a fault, told apart by `print_error` | no |
| `SLICING` | Slicing in a vendor's cloud service; position in `queue_number` | yes |

A job is in progress while `gcode_state` has one of the values the table marks yes; the other chapters use the term in that sense. A job is current from its start until the next job starts or `gcode_state` returns to `IDLE`.

A Printer MAY stay in `FINISH` or `FAILED` until the next job starts, or return to `IDLE` when the job is cleared at the printer. [Starting a print](07-files-and-print-jobs.md#starting-a-print) gives the rule for a print start in each state.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> PREPARE: print start accepted
    PREPARE --> RUNNING: printing starts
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

The diagram leaves out `SLICING`. The [stage fields](#stage-fields) report the stage within a job.

## Field registry

All fields live in the `print` object of `push_status`. The **Required** column says when a Printer sends a field:

- **yes**: a Printer MUST send the field in every full snapshot, and in a diff when its value changes. For a key inside an object or an array entry, **yes** means that every such object or entry the Printer sends carries the key.
- **print**: as **yes**, for a Printer that accepts prints.
- **A condition**, alone or after **yes**: as **yes**, while the condition holds.
- **no**: optional. An absent field reports nothing, unless its row gives absence a meaning.

A Printer MUST send each field in the JSON type its row gives. A Client MAY stop reading a report at a field of another type.

### Required fields

Besides `command` and `msg` ([`print.push_status`](#printpush_status)), these are the fields the registry marks **yes** or **print**, without the keys inside an object or an array entry. The linked section defines each field.

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | [Print state machine](#print-state-machine) |
| `print_percent`, `print_remain_time` | integer (or string of decimal digits) | **yes** | [Job and progress](#job-and-progress) |
| `subtask_name` | string | **yes**, while a job is current | [Job and progress](#job-and-progress) |
| `print_error` | integer | **yes** | [Errors](#errors) |
| `hms` | array of object | **yes** | [Errors](#errors) |
| `nozzle_temper`, `nozzle_target_temper`, `bed_temper`, `bed_target_temper` | number | **yes** | [Temperatures](#temperatures) |
| `device.extruder`, `device.nozzle` | object | **yes**, as [Tool status](#tool-status) says | [Tool status](#tool-status), [Nozzle status](#nozzle-status) |
| `home_state` | string | **yes**, from a Printer that accepts `print.home` | [Homed axes and print options](#homed-axes-and-print-options) |
| `sdcard`, `support_send_to_sd` | boolean | **print** | [Storage and status-level capability flags](#storage-and-status-level-capability-flags) |

### Job and progress

| Field | Type | Required | Description |
|---|---|---|---|
| `gcode_state` | string | **yes** | Job state ([Print state machine](#print-state-machine)) |
| `print_percent` | integer (or string of decimal digits) | **yes** | Progress, 0–100 |
| `print_remain_time` | integer (or string of decimal digits) | **yes** | Remaining time in **minutes**, `0` while unknown |
| `subtask_name` | string | **yes**, while a job is current | Job display name ([Job status](07-files-and-print-jobs.md#job-status-in-printpush_status)). [Print state machine](#print-state-machine) says when a job is current |
| `gcode_file` | string | no | The file the job runs ([Job status](07-files-and-print-jobs.md#job-status-in-printpush_status)). The names of calibration runs are given below |
| `layer_num` | integer | no | Current layer |
| `total_layer_num` | integer | no | Total layers; `0` when unknown |
| `gcode_file_prepare_percent` | string | no | Progress of `PREPARE`, a string of decimal digits from `"0"` to `"100"` |
| `thumbnail_url` | string | no | `http://` or `https://` URL of a PNG or JPEG image of a local job, read with a plain `GET` without credentials. The URL MUST NOT carry credentials, because every Client receives the report. Its host is never a loopback or unspecified address, which would point a Client at its own machine: the Printer gives its LAN address instead, and no URL while it knows none |
| `print_type` | string | no | `idle`: no job. `local`: a job started from a file in the Printer's storage. `system`: a job the Printer runs for itself, such as a calibration run |
| `queue_number` | integer | no | Position in the slicing queue of a vendor's cloud service |
| `job_id` | string or integer | no | Job identity. OPCP 1.1 defines no job id for a Printer to report, and a Printer SHOULD omit it |
| `task_id`, `subtask_id`, `project_id`, `profile_id` | string | no | Task identity in a vendor's cloud service. `subtask_id`, `project_id` and `profile_id` all present, none of them empty or `"0"`, report the job as a task of such a service. A Printer SHOULD omit them, or send `"0"` |
| `plate_idx` | integer (or string of decimal digits) | no | The plate of a job started with [`print.project_file`](07-files-and-print-jobs.md#printproject_file): the `N` of its `Metadata/plate_<N>.gcode` |
| `job_attr` | integer | no | Job bitmask. Bits 4–7 hold a job state whose values OPCP 1.1 does not define |

A Printer reports each of its calibration runs with `print_type` `"system"` and a `gcode_file` that contains `auto_cali_for_user` for the built-in calibration ([`print.calibration`](05-commands.md#printcalibration)), `auto_filament_cali` for pressure-advance calibration ([`print.extrusion_cali`](05-commands.md#printextrusion_cali)) or `abs_flowcalib_cali` for flow-ratio calibration ([`print.flowrate_cali`](05-commands.md#printflowrate_cali)). These three strings, and `extrusion_cali` and `user_cali_manual_pa`, mark a calibration run in `gcode_file`: a Printer SHOULD NOT report a user job under a name that contains one of them.

### Stage fields

| Field | Type | Required | Description |
|---|---|---|---|
| `stg` | array of integer | no | The stage ids of the current job, in order |
| `stg_cur` | integer | no | The id of the current stage (table below), `255` or `-1` while no stage runs. It has a meaning only while `stg` is not empty |
| `stg_cd` | integer | no | Seconds remaining in the current stage, `0` when unknown |
| `gcode_line_number` | integer | no | Current G-code line number, `0` when unknown |

While a Printer purifies the chamber air after a print, it reports `stg_cur` `66`. [`print.close_air_filt`](05-commands.md#printclose_air_filt), which stops the purification, gives the rule for a Printer that offers the command.

<details>
<summary>All <code>stg_cur</code> stages (61 ids)</summary>

| Id | Stage | Id | Stage | Id | Stage |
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
| `ctt` | number | no | Chamber target °C, set with [`print.set_ctt`](05-commands.md#printset_ctt) |
| `frame_temper` | number | no | Frame °C |
| `nozzle_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the nozzle target, °C |
| `bed_temp_range` | array of 2 integers | no | Allowed `[min, max]` of the bed target, °C |
| `bed_temperature_limit` | integer | no | Highest allowed bed target, °C, when `bed_temp_range` is absent |

`nozzle_temper` and `nozzle_target_temper` report tool 0 with decimals. Every tool's temperatures, tool 0's included, are also in `device.extruder`, in whole degrees ([Tool status](#tool-status)).

### Tool status

A Printer MUST report every tool in `device.extruder`, a single-tool Printer included, numbered 0 to n − 1 whatever its firmware calls them. The block holds at most 15 tools; a Printer with more reports tool 0 alone (below).

| Field | Type | Required | Description |
|---|---|---|---|
| `device.extruder.state` | integer | **yes** | Bits 0–3: the tool count, 1 to 15. Bits 4–7: the current tool. Bits 8–11: the target tool, equal to the current tool unless a switch is in progress. Bits 12–14: the switch state, `0` idle, `1` busy, `2` switching, `3` failed. Bit 19: set while a load or an unload runs. Bits 15–18: the tool that load or unload runs on, `0` while bit 19 is clear. A Printer that cannot see a switch or a load sends `0` in bits 12–19. [Filament change progress](#filament-change-progress) says how long a Printer that reports `ams_status` sets bit 19 |
| `device.extruder.info` | array of object | **yes** | One entry per tool, in ascending `id` order, `id` 0 to n − 1 with no gap. A Printer sends no other key in an entry than those below |
| `info[].id` | integer | **yes** | The tool's number |
| `info[].temp` | integer | **yes** | Current °C in bits 0–15 and target °C in bits 16–31, both in whole degrees |
| `info[].info` | integer | **yes** | Bit 16: the Printer has a current reading of whether filament is present in the tool. Bit 1: filament is present in the tool; `0` while bit 16 is `0`, so that bit 1 alone never reports filament the Printer has not sensed. Bit 3: a nozzle is mounted. The other bits have no meaning in OPCP 1.1, and a Printer sends them as `0` |
| `info[].snow`, `info[].star`, `info[].spre` | integer | **yes** | The slot loaded now, the slot being loaded, and the slot loaded before, each as `(ams_id << 8) \| slot_id` ([Slot identity](06-filament.md#slot-identity)). 65535 is none, or unknown, on every tool, and any value whose `slot_id` is `0xFF` means the same. While a load runs on the tool, its `star` names the slot being loaded; while an unload runs on it, `star` is 65535; while no change runs on it, `star` equals `snow` |
| `info[].hnow` | integer | **yes** | 0 to 63: the `id` of the `device.nozzle` entry of the nozzle mounted on the tool now ([Nozzle status](#nozzle-status)). While bit 3 of `info` is `0`, no nozzle is mounted, and the number means nothing |
| `info[].filam_bak` | array of integer | no | Reserved, with no meaning in OPCP 1.1. A Printer sends `[]` or leaves it out |

A tool's external slot is reported in `vir_slot` ([External slots](06-filament.md#external-slots-vir_slot)), and its hardware in the manifest's `topology` ([Topology](06-filament.md#topology)).

**When the blocks are sent.** `device.extruder` and `device.nozzle` ([Nozzle status](#nozzle-status)) come and go together:

- A full snapshot MUST carry both blocks or neither. A diff MAY carry either alone.
- A Printer first sends them once it knows each tool's current and target temperature, which tool is current, and a diameter greater than 0 for every mounted nozzle.
- A Printer MUST send each block whole, in a diff too, whenever any part of that block changes.
- Once sent, both blocks MUST stay in every full snapshot until the Printer withdraws them. While it cannot read its tools, such as while its firmware restarts, the Printer MUST go on sending the blocks as it last sent them, every tool with the state it last read, except that a load, an unload or a tool switch that the restart ended no longer shows.
- A Printer withdraws the blocks only with a full snapshot that carries neither: when its tools change and it cannot yet report every one of them, or while it has no diameter greater than 0 for a mounted nozzle. Such a snapshot clears both blocks ([Full snapshots and diffs](#full-snapshots-and-diffs)); tool 0's temperatures are still in `nozzle_temper` and `nozzle_target_temper`. The Printer sends the blocks again once it has every value they need.

**More than 15 tools.** A Printer with more than 15 tools reports as a single-tool Printer:

- `device.extruder` MUST carry tool 0 alone, with a tool count of 1, and `device.nozzle` MUST carry the entry of tool 0's nozzle alone, or an empty list while tool 0 has none mounted.
- The slot group carries one `vir_slot` entry, `"255"`, and in `ams.ams[]` only the units with at least one slot that reaches tool 0 ([Units](06-filament.md#units)), each with all its trays. A unit behind a filament track switch carries `tool_now` only while it is routed to tool 0.
- The manifest's `topology` still lists every tool and every unit, because it describes the hardware.
- The Printer MUST report `support_tool_select` `false` ([Capability flags](#capability-flags)).
- The Printer MUST refuse with `result` `-19` every command that names a tool other than 0 in `extruder_index` or `extruder_id`, the `extruder_id` of a `filament_mapping` entry included; every print start with a `filament_mapping` entry whose slot cannot reach tool 0, whether or not the entry names a tool ([Mapping rules](06-filament.md#mapping-rules)); and [`print.select_extruder`](05-commands.md#printselect_extruder) for every `extruder_index`, 0 included. An absent `extruder_index` means tool 0.

### Nozzle status

A Printer MUST list every nozzle it knows in `device.nozzle`, beside `device.extruder`: each nozzle mounted on a tool, and each spare it holds off the tools, such as in a rack, but a spare only once it knows the spare's diameter. A Printer with more than 15 tools lists the nozzle of tool 0 alone ([Tool status](#tool-status)). Each tool's `hnow` names the nozzle mounted on it. [Tool status](#tool-status) defines `hnow` and says when the two blocks are sent. The manifest can describe [nozzle racks](06-filament.md#nozzle-racks), but only `device.nozzle` reports the nozzles themselves.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.nozzle.info` | array of object | **yes** | One entry per nozzle, at most 64, in any order. An empty list when the Printer has no nozzle to report |
| `info[].id` | integer | **yes** | The nozzle's number, 0 to 63, which no other entry has. It is an index with no other meaning: a nozzle keeps its number for as long as the Printer knows it, through a swap, and the numbers can have gaps |
| `info[].diameter` | number | **yes** | Millimetres, greater than 0, such as `0.4` |
| `info[].type` | string | **yes** | A four-character code such as `HS01`, whose second character is the flow (`S` standard, `H` high flow) and whose last two are the material (`00` stainless steel, `01` hardened steel, `05` tungsten carbide); the material's name, `"brass"`, `"stainless_steel"`, `"hardened_steel"` or `"tungsten_carbide"`, when the code does not describe the flow; `"N/A"` when the type cannot express the known information or the Printer does not know the nozzle |
| `info[].material` | string or null | no | Nozzle material, not filament material. A non-empty string, or `null` when unknown |
| `info[].flow_class` | string or null | no | Nozzle flow class. A non-empty string, or `null` when unknown |
| `info[].p_t` | integer | no | Accumulated nozzle printing time in seconds, `0` to `2147483647` |
| `info[].c_t` | integer | no | Nozzle switch count, `0` to `2147483647` |
| `info[].home_position` | object | no | The nozzle's home position in a rack: `{rack_id, position_id}` ([Nozzle racks](06-filament.md#nozzle-racks)). |
| `info[].home_position.rack_id` | string | yes in `home_position` | Rack id, non-empty. |
| `info[].home_position.position_id` | integer | yes in `home_position` | Position id, `0` or more. |
| `info[].metadata_reliable` | boolean | no | Whether this nozzle's stored metadata is reliable. |
| `info[].condition` | string | no | `normal`, `abnormal` or `unknown`; absent means unknown. |
| `info[].thermal_state` | string | no | `idle`, `heating`, `holding` or `cooling`. |
| `info[].wear_percent` | number | no | Normalized wear percentage, `0` to `100`. |
| `device.nozzle.reader_state` | string | no | Nozzle reader state: `idle` or `refreshing` |
| `device.nozzle.reading_count` | integer | no | Nozzle reader count, `0` to `15`. |
| `device.nozzle.reading_index` | integer | no | Current nozzle reader position, `0` to `15`. |
| `device.nozzle.racks` | array of object | no | Live physical rack and position state ([Nozzle racks](06-filament.md#nozzle-racks)). `[]` when no rack is present. |
| `racks[].id` | string | yes in a rack | Rack id, non-empty. |
| `racks[].position` | string | yes in a rack | Rack mechanism position: `center`, `a_top`, `b_top` or `unknown`. |
| `racks[].state` | string | yes in a rack | `idle`, `centering_nozzle`, `centering_tool`, `calibrating`, `cutting`, `unlocking`, `lifting`, `placing`, `picking`, `locking` or `unknown`. |
| `racks[].calibrated` | boolean | no | Whether the rack is calibrated. |
| `racks[].positions` | array of object | yes in a rack | Live rack positions. |
| `racks[].positions[].id` | integer | yes in a position | Position id, `0` or more. |
| `racks[].positions[].occupied` | boolean | yes in a position | Whether a nozzle, identified or unidentified, occupies the dock. |
| `racks[].positions[].nozzle_id` | integer | no | Occupying nozzle id `0`–`63`. |
| `racks[].positions[].connected` | boolean | no | Whether the dock is electrically connected. |
| `device.nozzle.exchange` | object or null | no | Nozzle exchange in progress: `{tool_id, source_nozzle_id?, target_nozzle_id?}`, or `null` when none. |
| `exchange.tool_id` | string | yes in an exchange | Tool id `"T0"`, `"T1"`, …. |
| `exchange.source_nozzle_id` | integer | no | Source nozzle id `0`–`63`. |
| `exchange.target_nozzle_id` | integer | no | Target nozzle id `0`–`63`. |

The material values are `brass`, `stainless_steel`, `hardened_steel` and `tungsten_carbide`. The flow classes are `standard`, `high_flow`, `tpu_high_flow` and `e3d_high_flow`. Both vocabularies are extensible: a Printer MAY send another non-empty string. A Client that passes a value on MUST preserve an unfamiliar value and MUST NOT infer its properties. A brand name is not a nozzle material.

The optional fields report material and flow independently. For each field, a Client uses its value when present; `null` means unknown and MUST NOT be replaced with a value inferred from `type`. When a field is absent, a Client may use the information that `type` expresses for it. Since `info` is an array, every update replaces each entry whole: an omitted field does not retain its value from an earlier entry.

`type` remains required and may express less detail than the optional fields. A Printer MUST NOT send a `type` that contradicts a known `material` or `flow_class`. A material-only `type` does not assert that flow is unknown: it omits the flow when the code cannot represent the combination. A high-flow code may describe a more specific known high-flow class. When `type` cannot express any known material or flow, the Printer sends `"N/A"`; this does not make independently reported fields unknown. For example, `type` `"brass"` can accompany `material` `"brass"` and `flow_class` `"standard"`, and `"N/A"` can accompany an unfamiliar material. An explicit unknown in an optional field takes precedence over `type` for that field.

- The `hnow` of each tool with a nozzle mounted MUST name an entry of the `device.nozzle` last sent, the one in the same report included, and no two tools name the same entry. An entry that no tool names is a spare. Optional `device.nozzle.racks` reports rack occupancy; [Nozzle racks](06-filament.md#nozzle-racks) defines the tools each position can serve.
- A tool's `hnow` that names no entry leaves that tool's nozzle unknown; the rest of the block still holds.
- A swap between a mounted nozzle and a spare changes the tool's `hnow` in `device.extruder`. If nothing in `device.nozzle` changes, the diff can carry `device.extruder` alone.

A Printer MUST report a mounted nozzle only with a diameter greater than 0: the one it identified, or else the one it is configured for. It MUST report a nozzle it cannot identify with `type` `"N/A"`. A Client MAY ignore a `device.nozzle` block in which any diameter is not greater than 0, and keep the nozzles it had before.

A diff from a two-tool Printer whose nozzles stay on their tools, after a 0.6 mm brass nozzle was fitted to tool 1, whose `hnow` is 1:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31006","device":{"nozzle":{"info":[{"id":0,"diameter":0.4,"type":"HS01"},{"id":1,"diameter":0.6,"type":"brass"}]}}}}
```

A two-tool Printer with two spare nozzles in a rack reports four nozzles. Its full snapshot, with other `push_status` fields trimmed, shows tool 0 holding nozzle 0 and tool 1 holding nozzle 1; nozzles 2 and 3 are spares:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"31010","gcode_state":"IDLE","device":{"extruder":{"state":2,"info":[{"id":0,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0},{"id":1,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":1}]},"nozzle":{"info":[{"id":0,"diameter":0.4,"type":"HS01"},{"id":1,"diameter":0.4,"type":"HS01"},{"id":2,"diameter":0.4,"type":"HH01"},{"id":3,"diameter":0.6,"type":"HS00"}]}}}}
```

Tool 1 then swaps nozzle 1 for nozzle 3. In this example nothing in `device.nozzle` changes, so the diff carries `device.extruder` alone, with tool 1's `hnow` 3; nozzle 1 is now a spare:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31011","device":{"extruder":{"state":2,"info":[{"id":0,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0},{"id":1,"temp":25,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":3}]}}}}
```

A nozzle reader update with the optional reader and telemetry fields:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31012","device":{"nozzle":{"reader_state":"refreshing","reading_count":4,"reading_index":1,"info":[{"id":0,"diameter":0.4,"type":"HS01","p_t":123456,"c_t":42},{"id":1,"diameter":0.4,"type":"HS01"},{"id":2,"diameter":0.4,"type":"HH01"},{"id":3,"diameter":0.6,"type":"HS00"}]}}}}
```

### Filament change progress

Bits 15–19 of `device.extruder.state` report that a load or an unload runs, and on which tool ([Tool status](#tool-status)). `ams_status` reports which step the change is on.

| Field | Type | Required | Description |
|---|---|---|---|
| `ams_status` | integer | no | `main << 8 \| sub`. `main` `0`: no filament change runs; `1`: a load or an unload runs, on any tool. Other `main` values are reserved and mean the same as an absent field. Absent means the Printer does not report the steps of a change |

While `main` is `1`, `sub` names the step that runs:

| `sub` | While the Printer is | Loading from a unit | Loading from an external slot | Unloading |
|---|---|---|---|---|
| `0x02` | heating the nozzle | yes | yes | yes |
| `0x03` | cutting the filament | yes | — | yes |
| `0x04` | pulling back the loaded filament | yes | — | yes |
| `0x05` | pushing the new filament to the nozzle | yes | yes | — |
| `0x06` | waiting for the user to confirm that the filament comes out, which [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) `"done"` confirms | — | yes | — |
| `0x07` | purging the old filament | yes | yes | — |
| `0x08` | checking where the filament is | yes | — | yes |
| `0x09` | changing filament, at a step it cannot tell | yes | yes | yes |

- A Printer that reports `ams_status` sends it in every full snapshot and in a diff when it changes. It MUST send `main` `1`, and set bit 19 of `device.extruder.state` with the tool in bits 15–18, from the moment it accepts a load or an unload ([`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload)) until the change ends or fails, and then `0` in `main` and in these bits.
- A Printer names a step only when it can see it, and sends `0x09` otherwise.
- `ams.cfs` lists the steps a Printer runs, by their `sub` codes ([The `ams` object](06-filament.md#the-ams-object)).

A diff as a load from a unit reaches the step that pushes the new filament to the nozzle (`0x0105`):

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31007","ams_status":261}}
```

### Fans, speed and lights

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_gear` | integer | no | Packed PWM, 0–255 per byte. Bits 0–7 = part cooling, bits 8–15 = auxiliary (`big_fan1`), bits 16–23 = chamber (`big_fan2`). When it is present, it gives the speeds of these three fans, and their string fields below carry nothing |
| `cooling_fan_speed` | string | no | Part cooling fan, an integer `0`–`15` as a decimal string: `0` off, `15` full speed |
| `big_fan1_speed` | string | no | Auxiliary fan, on the same scale |
| `big_fan2_speed` | string | no | Chamber fan, on the same scale |
| `heatbreak_fan_speed` | string | no | Heatbreak fan, on the same scale |
| `spd_mag` | integer | no | Speed percentage (100 = normal). A Printer SHOULD report the factor in effect after [`print.print_speed`](05-commands.md#printprint_speed) |
| `spd_lvl` | integer | no | Speed level, `1` to `4` ([`print.print_speed`](05-commands.md#printprint_speed) names them) |
| `lights_report` | array of object | no | `{"node": string, "mode": "on" \| "off" \| "flashing"}`, one entry per light the Printer reports: `chamber_light`, `chamber_light2`, `toolhead_light` or `work_light` ([`system.ledctrl`](05-commands.md#systemledctrl)). Once a session has reported a light, a Printer that has no light left MUST send `[]` and never leave the field out, so that a diff clears the last light |

A Printer leaves out the string field of a fan it does not have or does not report. On a Printer with several tools, `cooling_fan_speed`, `heatbreak_fan_speed` and the `toolhead_light` entry describe the current tool, and are absent while that tool has no such fan or light. A field that goes away needs a full snapshot, because a diff cannot remove it ([Full snapshots and diffs](#full-snapshots-and-diffs)).

### Storage and status-level capability flags

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | **print** | `true` while the Printer's storage, its [`gcodes` root](07-files-and-print-jobs.md#the-gcodes-root), is present and usable. A full snapshot with `false`, or without the field, reports no usable storage |
| `support_send_to_sd` | boolean | **print** | The Printer accepts files sent to its storage ([Capability flags](#capability-flags)) |
| Other `support_*` | per flag | no | The flags a Printer reports in status, with the types and meanings of [Capability flags](#capability-flags) |
| `flag3` | integer | no | Reserved, with no meaning in OPCP 1.1. A Printer SHOULD omit it |

### Errors

| Field | Type | Required | Description |
|---|---|---|---|
| `print_error` | integer | **yes** | Current device condition, `0` = none: a code in the layout of [Device conditions](14-error-identifiers.md#device-conditions). Each change to a new positive value reports a new condition, except the cancel code ([Print state machine](#print-state-machine)); the same value sent again does not |
| `message` | string | no | The Printer's own text for `print_error` (rules below) |
| `hms` | array of object | **yes** | Current HMS items, each with `attr` and `code` in the layout of [HMS health items](14-error-identifiers.md#hms-health-items) and an optional `message`; `[]` = none |

[Error identifiers](14-error-identifiers.md) defines the codes. Status is current state, not occurrence history:

- A full snapshot MUST include `print_error` and the complete `hms` array, `[]` when empty.
- A report that carries `hms` replaces the whole array, and a diff without it leaves it unchanged. Duplicate `attr`/`code` pairs are allowed.
- `message` belongs to the current `print_error`. A full snapshot without `message` clears the text, even if `print_error` is unchanged. A diff that changes `print_error` without `message` clears it, and a diff that carries neither leaves both unchanged. A diff that changes only the text MUST include `print_error`. An empty `message` clears the text.

These diffs show a device condition with the Printer's own text, and an HMS item that names slot 5 of unit 1 ([Boxes and slots](14-error-identifiers.md#boxes-and-slots)):

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31008","print_error":50350083,"message":"MCU 'mcu' shutdown: Timer too close"}}
```

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31009","hms":[{"attr":117514245,"code":131073}]}}
```

A Printer SHOULD return `print_error` to `0` when the condition clears, when the next job starts or, even while the condition lasts, on [`print.clean_print_error`](05-commands.md#printclean_print_error). It SHOULD keep `print_error` at its code until then, and SHOULD report `0` before it raises the same code again. A Client need not notice a value that another replaced before it looked, so a `0` between two faults can go unseen: a Printer SHOULD therefore raise a new fault with a different `print_error` than the fault before it.

The commands that answer a condition are in [Error dialog](05-commands.md#error-dialog).

### Connectivity

| Field | Type | Required | Description |
|---|---|---|---|
| `wifi_signal` | string | no | `"<dBm>dBm"`, for example `"-52dBm"` |
| `net` | object | no | The Printer's network addresses: `conf` (integer, bit 0 = wired) and `info[]` (`ip` as uint32, first octet in the low byte). A Printer SHOULD omit `net`, and one that sends it MUST give only addresses at which a Client on its LAN reaches it |
| `online` | object | no | `ahb` (boolean), `rfid` (boolean), `version` (integer). A change of `version` says that the Printer's answer to `info.get_version` has changed ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)) |

### Firmware update state

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.status` | string | no | In progress: `DOWNLOADING`, `FLASHING`, `UPGRADE_REQUEST`, `PRE_FLASH_START`, `PRE_FLASH_SUCCESS`. Finished: `UPGRADE_SUCCESS`, `DOWNLOAD_FAIL`, `FLASH_FAIL`, `PRE_FLASH_FAIL`, `UPGRADE_FAIL`. Any other value, such as `"IDLE"`, is neither. `status` counts only while `dis_state` is absent |
| `upgrade_state.dis_state` | integer | no | `0` none, `1` available, `2` in progress, `3` finished. A Client need not act on `1`, so a Printer that offers an update SHOULD omit `dis_state` and use `new_version_state` |
| `upgrade_state.progress` | string | no | Decimal percentage |
| `upgrade_state.new_version_state` | integer | no | `1`: the Printer offers a new version |
| `upgrade_state.force_upgrade` | boolean | no | `true`: the Printer needs an update before it prints |
| `upgrade_state.err_code` | integer | no | Last update error |
| `upgrade_state.module`, `upgrade_state.message`, `upgrade_state.ota_new_version_number` | string | no | Informational text: the module being updated, the Printer's own text about the update, and the version it offers |
| `upgrade_state.new_ver_list` | array of object | no | `{"name": string, "cur_ver": string, "new_ver": string}` per module |
| `upgrade_state.consistency_request` | boolean | no | Consistency recovery request. |
| `upgrade_state.module_profiles` | array of object | no | Module profile inventory and selection ([Firmware module profiles](#firmware-module-profiles)) |

[Firmware and upgrade](05-commands.md#firmware-and-upgrade) gives the sequence of an update and the gate of `upgrade.upgrade_confirm`.

### Firmware module profiles

| Field | Type | Required | Description |
|---|---|---|---|
| `upgrade_state.module_profiles[].module` | string | yes | Module id. |
| `upgrade_state.module_profiles[].profiles` | array of object | yes | The selectable profiles of this module, each `{id, name, version}`. |
| `upgrade_state.module_profiles[].profiles[].id` | string | yes | Profile id. |
| `upgrade_state.module_profiles[].profiles[].name` | string | yes | Display name of the profile. |
| `upgrade_state.module_profiles[].profiles[].version` | string | yes | Version string of the profile. |
| `upgrade_state.module_profiles[].selected_id` | string or null | yes | The id of the selected profile, or `null` when none is selected. |
| `upgrade_state.module_profiles[].running_id` | string or null | yes | The id of the running profile, or `null` when none is running. |
| `upgrade_state.module_profiles[].state` | string | yes | `idle` or `switching`. |

### Homed axes and print options

| Field | Type | Required | Description |
|---|---|---|---|
| `homed_axes` | string | no | The axes that are homed, as the lowercase letters `x`, `y` and `z` in that order; `""` when none is. Homing an axis adds its letter. Turning the motors off ([`print.motors_off`](05-commands.md#printmotors_off), or the firmware's own command) and a firmware restart remove them |
| `home_state` | string | **yes**, from a Printer that accepts `print.home` | The state of the homing that [`print.home`](05-commands.md#printhome) starts: `"idle"` before any homing; `"homing"` from the moment the Printer accepts the command until homing ends; then `"idle"`, or `"failed"` until the next `print.home`. It is `"failed"` also when the firmware disconnects or restarts during homing |
| `print_options` | object | no | The setting in effect of each print option the Printer offers and can read back, keyed by its [`print.print_option`](05-commands.md#printprint_option) field: the booleans `auto_recovery`, `sound_enable`, `nozzle_blob_detect`, `filament_tangle_detect`, `auto_switch_filament`, `air_print_detect` and `idle_heating_protection`, and `air_purification` as its integer `0` to `2` |

- A Printer SHOULD report `homed_axes`, and SHOULD report `print_options`.
- A Printer that sends any of these fields MUST send it in every full snapshot, and in a diff whenever it changes. A diff MAY carry only the `print_options` keys that changed ([Full snapshots and diffs](#full-snapshots-and-diffs)).
- A Printer that does not report `homed_axes` says nothing about which axes are homed. [`print.xyz_ctrl`](05-commands.md#printxyz_ctrl) gives its answer to a move of an axis that is not homed.
- `print_options` is no capability signal: an option the Printer offers can lack a key, and each option's flag says whether the Printer offers it ([Capability flags](#capability-flags)).

A diff after homing, from a Printer whose prompt sound was just turned off:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31004","homed_axes":"xyz","home_state":"idle","print_options":{"sound_enable":false}}}
```

### Device settings

`device.settings` is an optional open object with no required children. Each named field below is an optional report of one Printer setting.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.settings.save_remote_print_file_to_storage` | boolean | no | Whether files printed from a vendor's cloud service stay on the Printer's storage |
| `device.settings.door_open_check` | integer | no | Door-open behaviour: `0` ignore, `1` warn, `2` pause the print |
| `device.settings.lamp_close_recheck` | boolean | no | Whether turning the lamp off during a task risks disrupting AI monitoring |


### Device hardware, power and links

Optional named status fields report the print storage medium, removable storage state, upgrade kit, power supply, filament switches and routes, component links, and firmware channel.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.storage.print_medium` | string | no | Print medium: `internal`, `removable`, `other` or `unknown`. |
| `device.storage.removable_state` | string | no | Removable storage state: `absent`, `ready`, `error`, `read_only` or `unknown`. |
| `device.upgrade_kit_installed` | boolean | no | Whether an upgrade kit is installed. |
| `device.power` | object | no | Open power object; `input_voltage_v` is optional. |
| `device.power.input_voltage_v` | number | no | Positive input voltage in volts. |
| `device.filament_switches` | array of object | no | Physical filament switches present or known. |
| `device.filament_switches[].id` | string | yes | Non-empty switch id. |
| `device.filament_switches[].installed` | boolean | yes | Whether the switch is installed. |
| `device.filament_switches[].calibration` | string | yes | `idle`, `running` or `unknown`. |
| `device.filament_switches[].routes` | array of object | yes | Routes of the switch. |
| `device.filament_switches[].routes[].port` | string | yes | Non-empty port name. |
| `device.filament_switches[].routes[].filament_present` | boolean | no | Whether filament is present on the route when known. |
| `device.links` | array of object | no | Link states. |
| `device.links[].kind` | string | yes | `toolhead` or `material_unit`. |
| `device.links[].id` | string | yes | Non-empty link/component id. |
| `device.links[].state` | string | yes | `online`, `offline`, `fault` or `unknown`. |
| `device.firmware` | object | no | Open firmware object; `build_channel` is optional. |
| `device.firmware.build_channel` | string | no | `engineering` or `production`. |

### Device modes and extension modules

Optional status fields report the current device mode and installed extension modules.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.mode` | string | no | Current device mode: `fdm`, `laser`, `cutting` or `unknown`. |
| `device.extension_modules` | array of object | no | Extension modules present or known. |
| `device.extension_modules[].id` | string | yes | Non-empty module id. |
| `device.extension_modules[].kind` | string | yes | `cutter`, `laser`, `fan` or `other`. |
| `device.extension_modules[].model` | string | no | Display model. |
| `device.extension_modules[].mount_state` | string | no | `not_mounted`, `mounted`, `missing_module` or `missing_cable`. |
| `device.extension_modules[].calibration_state` | string | no | Calibration category: `none`, `initial` or `mount`. |

### Airflow

`device.airflow` is an optional open object reporting the effective airflow mode, the filter selection and the actuator parts. A door uses `kind` `damper`.

| Field | Type | Required | Description |
|---|---|---|---|
| `device.airflow.mode` | string | no | Effective mode: `cooling`, `heating`, `exhaust`, `full_cooling` or `unknown`. |
| `device.airflow.cooling_filter_enabled` | boolean | no | Whether the airflow filter is enabled. |
| `device.airflow.modes` | array of object | no | Airflow modes with `{mode, manual_parts, off_parts}`. |
| `device.airflow.modes[].mode` | string | yes | `cooling`, `heating`, `exhaust` or `full_cooling`. |
| `device.airflow.modes[].manual_parts` | array of string | yes | Part ids run manually in this mode. |
| `device.airflow.modes[].off_parts` | array of string | yes | Part ids forced off in this mode. |
| `device.airflow.parts` | array of object | no | Actuator parts; a door uses `kind` `damper`. |
| `device.airflow.parts[].id` | string | yes | Non-empty part id. |
| `device.airflow.parts[].kind` | string | yes | `fan` or `damper`; a door uses `damper`. |
| `device.airflow.parts[].function` | string | yes | Actuator function: `controller`, `recirculation`, `filter`, `chamber_damper`, `recirculation_damper`, `top_damper` or `other`. |
| `device.airflow.parts[].tool_id` | string | no | Tool id `"T0"`, `"T1"`, … for a tool-specific part. |
| `device.airflow.parts[].state_percent` | integer | no | Effective actuator percentage, `0` to `100`. |
| `device.airflow.parts[].min_percent` | integer | no | Lowest percentage, `0` to `100`. |
| `device.airflow.parts[].max_percent` | integer | no | Highest percentage, `0` to `100`. |

### Console output

A Printer SHOULD report in `console` what its firmware and its own service print, and the commands sent to the firmware. `console` lists them in entries, the oldest first. An entry is what was printed or sent in one go, one line or several, with one time, one level and one source for all of it.

The entries are a history and not a state, so `console` is no part of the merged document ([Full snapshots and diffs](#full-snapshots-and-diffs)): a diff carries only new entries, which add to those of the reports before it. A report without `console` has no entry to report. No flag says whether a Printer reports its console.

| Field | Type | Required | Description |
|---|---|---|---|
| `console` | array of object | no | In a full snapshot the latest entries, in a diff the new entries only. It has at least one entry, and is left out when there is none |
| `console[].t` | integer | **yes** | The time the Printer received the entry from the firmware, printed it itself or sent the command, in milliseconds since the Unix epoch |
| `console[].txt` | string | **yes** | The text of the entry, with `\n` between its lines and none at the end, and without `\r`. A Printer leaves out, in every line, a mark that the firmware puts in front of a line to tell its kind or its level. The rest is as printed, without the credentials and host paths that the rules below keep out |
| `console[].lvl` | string | no | The level of the entry: `error`, `warning` or `info`. No `lvl` means `info` |
| `console[].src` | string | no | Who the entry comes from: `client` for a command that a Client sent; `service` for the Printer's own service; `firmware`, or no `src`, for what the printer firmware printed |

What a Printer sends:

- A full snapshot SHOULD carry the latest entries, so that a Client that connects receives what came before.
- A diff MAY carry `console` beside changed fields or on its own.
- A Printer lists a command as it was sent to the firmware, before its answer, and does not list the lines of a print file.
- An entry never changes: a later full snapshot that carries it again has it with the same `t`, `txt`, `lvl` and `src`.
- A diff carries only entries newer than those of the reports before it. After a full snapshot, that means only what is newer than the snapshot: an entry the snapshot left out does not follow in a diff.
- An entry is atomic: a report carries it whole or not at all. A Printer MUST NOT split an entry over several entries or reports, nor shorten its `txt` to make it fit.
- A Printer keeps a report within its [size limit](03-message-envelope.md#size-limits) by leaving entries out of it, never state.
- An entry MUST NOT hold a credential ([Secrets on the wire](11-security.md#secrets-on-the-wire)) or an absolute path on the Printer's host, because every Client receives it.

What the entries mean:

- A diff that carries only `console` says nothing about the state, not even that it is unchanged.
- A full snapshot says nothing about the entries of earlier reports: one that it does not carry was still printed or sent, and one that it carries again is the same entry, not a new one.
- The order of the entries is that of the list, because entries printed together can have the same `t`.
- `txt` and `src` are for people, and nothing in the protocol depends on them. `txt` is plain text, never markup, and its line breaks are part of it. A `lvl` other than the three above counts as `info`.
- Every Client receives the commands of every Client, its own included. An answer does not say which command it belongs to. An entry at `error` does not say that a job stopped: `gcode_state` and `print_error` do ([Print state machine](#print-state-machine), [Errors](#errors)).

A diff with a command and its answer, an answer of three lines, a move that the firmware refused, and an entry of the Printer's own service:

```json
{"print":{"command":"push_status","msg":1,"sequence_id":"31005","console":[{"t":1763020804090,"txt":"M105","src":"client"},{"t":1763020804120,"txt":"B:24.5 /0.0 T0:25.4 /0.0"},{"t":1763020804300,"txt":"x: homed\ny: homed\nz: not homed"},{"t":1763020804480,"txt":"Must home axis first","lvl":"error"},{"t":1763020804910,"txt":"drying did not start: the unit is busy","lvl":"error","src":"service"}]}}
```

### Fields defined in other chapters

| Field | Type | Required | Description |
|---|---|---|---|
| `ams`, `vir_slot` | object, array | at level 5 | The slot group: the units present with their trays, and one external slot per tool ([The slot group](06-filament.md#the-slot-group)) |
| `ipcam`, `xcam` | object | no | The camera ([Advertising the camera in status](08-camera.md#advertising-the-camera-in-status)) and its AI detection ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `device.cam.tl_free_kb`, `device.cam.tl_total_kb` | integer | with `support_timelapse` `true` | The free and the total room, in KiB, of the storage the Printer saves timelapse videos to ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `device.cam.has_timelapse_kit` | boolean | no | The Printer has the timelapse hardware kit ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `s_obj` | array of integer | no | The objects of the current job that the Printer skips, by their `identify_id` ([Objects of a job](07-files-and-print-jobs.md#objects-of-a-job)), the whole list each time; `[]` when it skips none, such as after a new job starts ([`print.skip_objects`](05-commands.md#printskip_objects)) |
| `cali_version` | integer | no | Version of the Printer's pressure-advance table, changed whenever the table changes. `0` or more: the Printer keeps a table and accepts the four commands of the table ([Calibration](05-commands.md#calibration)). A full snapshot without the field reports no table |
| `extensions` | object | no | The live state of the Printer's extensions, one object per extension under its name ([The `extensions` object](12-versioning.md#the-extensions-object)) |

### Additional job and motion fields (optional)

| Field | Type | Required | Description |
|---|---|---|---|
| `print_duration` | integer | no | Elapsed print time, seconds |
| `fila_used_mm` | number | no | Filament used in this job, mm |
| `flow_factor` | number | no | Flow multiplier (1.0 = 100 %) |
| `spd_now` | number | no | Toolhead speed, mm/s |

## Version reporting (`info.get_version`)

The reply lists the Printer's firmware modules. A Printer MUST answer with at least one module, the main firmware as the module named `ota`, and a non-empty `sw_ver` on every module.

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
      { "name": "mcu", "sw_ver": "1.4.2", "sn": "MCU0001", "product_name": "stm32f446xx", "visible": true }
    ]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"get_version"` |
| `sequence_id` | string | yes | Echo of the request |
| `result` | integer | yes | `0` on success, as on every reply ([Reply fields](03-message-envelope.md#reply-fields)) |
| `module` | array of object | yes, with `result` `0` | The Printer's whole module list, at least one entry: it replaces any list sent before. A reply with a negative `result` says nothing about the modules |
| `module[].name` | string | yes | Module id, unique within the list. `ota` is the main firmware: its `sw_ver` is the Printer's firmware version |
| `module[].sw_ver` | string | yes | Version string, not empty |
| `module[].sn` | string | no | The module's serial number, not empty |
| `module[].hw_ver` | string | no | The module's hardware version |
| `module[].product_name` | string | no | The module's name, for display |
| `module[].visible` | boolean | no | Module meant to be shown to the user |
| `module[].sw_new_ver`, `module[].new_ver` | string | no | The version of an update available for the module, under either name |
| `module[].flag` | integer | no | Firmware flag |

## Capability reporting (`info.get_capabilities`)

The capability manifest tells a Client which optional features the Printer has, each as a flag, and describes its hardware in `capabilities.topology` ([Topology](06-filament.md#topology)). It lists no commands ([Command gating](#command-gating)). A Printer sends it in reply to `info.get_capabilities`, and again, unasked, whenever it changes ([Manifest lifetime](#manifest-lifetime)).

The manifest's keys stand in the `info` object, beside `command`, `result` and, in a reply, `sequence_id`. Every manifest MUST carry the fields that the table below marks yes.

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
| `command`, `result` | string, integer | yes | `"get_capabilities"` and `0` ([Reply fields](03-message-envelope.md#reply-fields)) |
| `sequence_id` | string | in a reply | Echo of the request. A manifest push carries none ([Manifest lifetime](#manifest-lifetime)) |
| `protocol_version`, `schema_version` | string | yes | Three dotted numbers, with the values that [Version identifiers](12-versioning.md#version-identifiers) gives |
| `agent_id` | string | no | Implementation id |
| `capabilities.flags` | object | no | Feature flags named `support_` followed by lower-case letters, digits and `_`, valued boolean, integer, object or `null` ([Capability flags](#capability-flags)) |
| `capabilities.calibration` | object | no | Calibration capabilities, including `pa_auto_method` ([Calibration capability](06-filament.md#calibration-capability)) |
| `capabilities.device_modes` | array of string | no | Supported device modes: `fdm`, `laser`, `cutting` ([Device modes and extension modules](#device-modes-and-extension-modules)) |
| `capabilities.extension_types` | array of string | no | Supported extension module types: `cutter`, `laser`, `fan`, `other` ([Device modes and extension modules](#device-modes-and-extension-modules)) |
| `capabilities.topology` | object | yes at level 5 | The hardware: tools, material units, which tools each unit can feed, and optional nozzle racks ([Topology](06-filament.md#topology)) |
| `capabilities.machine_model` | object | no | `{name, model_id}`, the Printer's model. `model_id` follows the rules for `model_id` in [Device identity](01-discovery.md#device-identity) and SHOULD equal the one discovery carries; where the two differ, the manifest's names the Printer's model. An absent or empty `model_id` says nothing about the model. `name` is the model's name, for display |
| `extensions` | object | no | Every extension the Printer has, one object per extension under its name, with the extension's capabilities ([The `extensions` object](12-versioning.md#the-extensions-object)) |

### Capability flags

Each flag says that the Printer has a feature, and most flags say which command or field it then accepts. The table lists every flag: a capability of an extension goes in the `extensions` object instead ([Extensions](12-versioning.md#extensions)).

A Printer reports each flag it knows, `false` included. A flag that the table marks *manifest* is reported in the manifest only; a Printer MUST NOT send `support_files_batch` or `support_print_history_delete` in `push_status`. A Printer SHOULD report every other flag it knows in both `push_status` and the manifest's `capabilities.flags`, with the same value, so that a Client can read it from either. The range of `support_chamber_temp_edit` has a form for each place: the object `{min, max}` in the manifest, and the field `support_chamber_temp_edit_range` in `push_status`.

A flag's value is authoritative when it is `true`, `false`, an integer or an object. `null`, or no key, means that the Printer does not know, and an unknown flag opens no gate. A Printer MUST send `true`, or a level above `0`, only for a feature it implements. It MUST NOT send `false` to mean "unknown": it leaves the flag out, or sends `null`, until it knows.

A flag that a manifest leaves out is unknown, because each manifest replaces the one before it ([Manifest lifetime](#manifest-lifetime)). A flag that a status diff leaves out keeps its value, as any field does ([Full snapshots and diffs](#full-snapshots-and-diffs)). A flag that is reported in both places is known when either gives it a value.

| Flag | Type | What it says about the Printer |
|---|---|---|
| `support_filament_slots` | boolean, manifest | Stores slot records and accepts [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) ([Slot editing](06-filament.md#slot-editing)) |
| `support_manual_multicolor` | boolean, manifest | Manual multicolour metadata `cols` and `ctype` on [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) |
| `support_filament_setting_while_printing` | boolean, manifest | Filament setting while printing |
| `support_filament_change_abort` | boolean, manifest | Aborting a filament change |
| `support_filament_32_colors` | boolean, manifest | 32-colour filament capability |
| `support_airflow_control` | boolean, manifest | Airflow control ([Airflow](#airflow)) |
| `support_cooling_filter` | boolean, manifest | Cooling filter control ([Airflow](#airflow)) |
| `support_zone_drying` | boolean, manifest | Zone drying ([Drying zones](06-filament.md#drying-zones)) |
| `support_consistency_recovery` | boolean, manifest | Consistency recovery ([Firmware update state](#firmware-update-state)) |
| `support_fms` | boolean, manifest | Operates its filament hardware on these commands: `print.ams_change_filament`, `print.ams_control`, `print.ams_user_setting`, `print.ams_get_rfid` and `print.auto_stop_ams_dry`. [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control) gives the rule for one of them that the Printer does not implement |
| `support_filament_mapping` | boolean, manifest | Accepts `filament_mapping` on `print.project_file` and `print.gcode_file` ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)) |
| `support_remote_dry` | boolean, manifest | Accepts [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) for every unit whose topology entry has `dryer` `true` |
| `support_air_purification` | integer, manifest | `0`: none. `1`: purifies the chamber air after a print, in stage `66`, by filtering it inside the build space; accepts [`print.close_air_filt`](05-commands.md#printclose_air_filt), and [`print.print_option`](05-commands.md#printprint_option) `air_purification` `0` and `1`. `2`: as `1`, and can also exhaust the air out of the Printer, `air_purification` `2` |
| `support_send_to_sd` | boolean | Accepts files sent to its storage ([Files and print jobs](07-files-and-print-jobs.md)) |
| `support_files_batch` | boolean, manifest | Accepts `paths`, several files in one request, on `files.delete` and `files.metadata` ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)) |
| `support_print_history_delete` | boolean, manifest | Deletes jobs from its print history on [`info.delete_print_history`](05-commands.md#infodelete_print_history) |
| `support_bed_leveling` | integer | `0`: none. `1`: levels the bed on `print.calibration` bit 1, and a print start takes `auto_bed_leveling` `0` and `1`. `2`: as `1`, and a print start also takes `auto_bed_leveling` `2`, which leaves the choice to the Printer ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_chamber` | boolean | The build space is enclosed |
| `support_chamber_temp_edit` | boolean; in the manifest also an object `{min, max}` | Accepts [`print.set_ctt`](05-commands.md#printset_ctt). `{min, max}` says so too, and gives the range of targets the Printer takes, in °C |
| `support_chamber_temp_edit_range` | array of 2 numbers `[min, max]`, `push_status` only | Beside `support_chamber_temp_edit` `true`: the bounds that the manifest gives as `{min, max}` |
| `support_aux_fan`, `support_chamber_fan` | boolean, manifest | Has the auxiliary or the chamber fan, which [`print.set_fan`](05-commands.md#printset_fan) sets as `fan_index` `2` or `3` |
| `support_timelapse` | boolean | Records timelapses and reports the standing setting in `ipcam.timelapse`; accepts `camera.ipcam_timelapse` ([Camera control commands](08-camera.md#camera-control-commands)) and the `timelapse` job option ([Job options](07-files-and-print-jobs.md#job-options)), and answers the timelapse storage check ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `support_remote_liveview` | boolean, manifest | Remote live view ([Camera](08-camera.md#other-camera-signals)) |
| `support_remote_file_transfer` | boolean, manifest | Remote file transfer ([Files and print jobs](07-files-and-print-jobs.md#file-commands-and-transfers)) |
| `support_model_download` | boolean, manifest | Model download |
| `support_internal_storage_print` | boolean, manifest | Printing from internal storage. |
| `support_upgrade_kit` | boolean, manifest | Upgrade kit support. |
| `support_internal_timelapse` | boolean, manifest | Internal timelapse recording capability ([Timelapse storage](08-camera.md#timelapse-storage)) |
| `support_first_layer_inspect`, `support_ai_monitoring`, `support_build_plate_marker_detect` | boolean | Accepts `xcam.xcam_control_set` for `first_layer_inspector`, `printing_monitor` and `buildplate_marker_detector` respectively |
| `support_xcam_pileup_detector` | boolean, manifest | XCAM `pileup_detector` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_clump_detector` | boolean, manifest | XCAM `clump_detector` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_airprint_detector` | boolean, manifest | XCAM `airprint_detector` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_plate_offset_switch` | boolean, manifest | XCAM `plate_offset_switch` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_fod_check` | boolean, manifest | XCAM `fod_check` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_xcam_model_movement_check` | boolean, manifest | XCAM `model_movement_check` capability ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)) |
| `support_lidar_calibration` | boolean | With `support_ai_monitoring`: accepts `print.calibration` bit 0 |
| `support_nozzle_blob_detect`, `support_air_print_detect` | boolean, manifest | Accepts `print.print_option` `nozzle_blob_detect` and `air_print_detect` respectively |
| `support_auto_recovery_step_loss`, `support_prompt_sound`, `support_filament_tangle_detect`, `support_filament_backup` | boolean | Accepts `print.print_option` `auto_recovery`, `sound_enable`, `filament_tangle_detect` and `auto_switch_filament` respectively |
| `support_idle_heating_protection` | boolean, manifest | Idle heating protection; [`print.print_option`](05-commands.md#printprint_option) `idle_heating_protection` and `print_options.idle_heating_protection` ([Homed axes and print options](#homed-axes-and-print-options)) |
| `support_update_remain` | boolean | With `support_fms`: accepts `print.ams_user_setting` `calibrate_remain_flag` |
| `support_1080dpi` | boolean | Accepts `camera.ipcam_resolution_set` `"1080p"` |
| `support_cloud_print_only` | boolean | Accepts prints only through a vendor's cloud service, and none over the LAN |
| `support_motor_noise_cali`, `support_high_tempbed_calibration`, `support_clump_position_calibration` | boolean | Accepts `print.calibration` bits 3, 5 and 6 respectively |
| `support_nozzle_offset_calibration` | integer | `0`: none. `1`: calibrates the nozzle offset on `print.calibration` bit 4, and a print start takes `nozzle_offset_cali` `0` and `1`. `2`: as `1`, and a print start also takes `nozzle_offset_cali` `2`, which leaves the choice to the Printer ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_user_preset` | boolean | A slot's `tray_info_idx` can name any filament preset, a user's own presets included ([Filament identity](06-filament.md#filament-identity)) |
| `support_refresh_nozzle` | boolean | Accepts `print.refresh_nozzle` |
| `support_nozzle_rack_control` | boolean, manifest | Accepts [`print.nozzle_rack_move`](05-commands.md#printnozzle_rack_move), [`print.nozzle_rack_read`](05-commands.md#printnozzle_rack_read) and [`print.nozzle_rack_confirm`](05-commands.md#printnozzle_rack_confirm) for the racks its topology lists |
| `support_save_remote_print_file_to_storage` | boolean | Accepts `system.print_cache_set` |
| `support_skip_objects` | boolean, manifest | Skips objects of a `print.project_file` job in progress on [`print.skip_objects`](05-commands.md#printskip_objects), by their `identify_id`, and reports them in `s_obj` |
| `support_pa_calibration` | integer, manifest | `0`: none. `1`: runs pressure-advance calibration on [`print.extrusion_cali`](05-commands.md#printextrusion_cali) and answers `print.extrusion_cali_get_result`, and a print start takes `extrude_cali_flag` `0` and `1`. `2`: as `1`, and a print start also takes `extrude_cali_flag` `2`, which leaves the choice to the Printer ([Job options](07-files-and-print-jobs.md#job-options)) |
| `support_pa_profile_mode` | boolean, manifest | The `pa_profile_mode` field on [`print.project_file`](07-files-and-print-jobs.md#printproject_file) and [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file) |
| `support_external_change_assist` | boolean, manifest | The `external_change_assist` field on [`print.project_file`](07-files-and-print-jobs.md#printproject_file) and [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file) |
| `support_flow_ratio_calibration` | boolean, manifest | Runs flow-ratio calibration: accepts [`print.flowrate_cali`](05-commands.md#printflowrate_cali) and `print.flowrate_get_result` |
| `support_door_check` | boolean, manifest | Senses its door opening, and accepts [`system.set_door_stat`](05-commands.md#systemset_door_stat) |
| `support_tool_select` | boolean, manifest | `true`: has two to fifteen tools and switches to each of them on [`print.select_extruder`](05-commands.md#printselect_extruder). `false`: has one tool, more than fifteen, or a tool it cannot switch to |
| `support_print_all`, `support_print_without_sd`, `support_tunnel_mqtt`, `support_ams_humidity`, `support_command_ams_switch`, `support_flow_calibration`, `support_auto_flow_calibration`, `support_chamber_temp_display`, `support_chamber_temp_switch_heating`, `support_build_plate_marker_detect_type` | — | Reserved, with no meaning in OPCP 1.1. A Printer leaves them out |

### Command gating

A **gate** is the signal by which a Printer says that it accepts a command or a part of a request. It is in the manifest, as a capability flag, a field of the topology or an entry in `extensions`, or it is a status field. The Gate column of the [command summary](05-commands.md#summary) gives the gate of every command, and [Capability flags](#capability-flags) says what each value of a flag means.

A Printer answers `-19` to a gated command whose gate it does not meet, as to every command it does not implement ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).

### Manifest lifetime

A manifest is an `info` message with `command` `get_capabilities` and `result` `0`, whether it answers a request or is pushed. A reply with a negative `result` carries no manifest and says nothing about the Printer's features. Each manifest replaces the one before it whole, and holds until the Printer sends another.

Whenever anything in the manifest changes, a flag, the model, the topology ([Topology changes](06-filament.md#topology-changes)) or the extensions, the Printer MUST publish the whole new manifest on the report topic, unasked and without a `sequence_id`: a **manifest push**. It MUST publish it before the first status report that reflects the change, so that the manifest arrives before the status that depends on it ([Topics and QoS](02-lan-connection.md#topics-and-qos)). Before its first manifest, a Client that has just connected can receive status that names units and tools for which it holds no topology yet.

A Printer answers `-19` to a command for a feature that its newest manifest no longer reports, also when the Client sent it before that manifest arrived.

The manifest push after a four-slot unit was connected to tool 0:

```json
{"info":{"command":"get_capabilities","result":0,"protocol_version":"1.1.0","schema_version":"1.1.0","capabilities":{"flags":{"support_filament_slots":true,"support_fms":false,"support_filament_mapping":false,"support_send_to_sd":true},"topology":{"tools":[{"id":"T0","part_fan":true}],"material_units":[{"ams_id":0,"model":"Box 4","lane_count":4,"feeds":["T0"],"dryer":false,"rfid":false}]}}}}
```
