# Command reference

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter lists every command of the protocol. The [summary](#summary) has one row per command, with its level and its gate. The entries follow in level order, then the [commands outside the levels](#commands-outside-the-levels). [Commands outside the protocol](#commands-outside-the-protocol) says how a Printer answers any other command. The chapter applies from level 2 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

Other chapters define what some commands carry or do, and the entries here link to them: [Status reporting](04-status-reporting.md) for the status report and the three handshake requests, [Files and print jobs](07-files-and-print-jobs.md) for job control, the print starts and the file commands, [Filament system](06-filament.md) for the filament commands, and [Camera](08-camera.md#camera-control-commands) for the camera commands.

## Summary

One row per command, ordered by level and, within a level, by section; the commands outside the levels come last. The command name links to its entry.

| Command | Level | Direction | Schema | Gate |
|---|---|---|---|---|
| [`pushing.pushall`](#pushingpushall) | 2 | C→P | Yes | — |
| [`info.get_version`](#infoget_version) | 2 | C→P | Yes | — |
| [`info.get_capabilities`](#infoget_capabilities) | 2 | C→P | Yes | — |
| [`print.push_status`](#printpush_status) | 2 | P→C | Yes | — |
| [`event.client.connected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→C | Yes | — |
| [`event.client.disconnected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→C | Yes | — |
| [`print.pause`](#printpause--printresume--printstop) | 3 | C→P | Yes | — |
| [`print.resume`](#printpause--printresume--printstop) | 3 | C→P | Yes | — |
| [`print.stop`](#printpause--printresume--printstop) | 3 | C→P | Yes | — |
| [`print.emergency_stop`](#printemergency_stop) | 3 | C→P | Yes | — |
| [`print.clean_print_error`](#printclean_print_error) | 3 | C→P | Yes | — (answers a device condition in status `print_error`, [Error dialog](#error-dialog)) |
| [`print.idle_ignore`](#printidle_ignore--printignore) | 3 | C→P | Yes | — (answers a device condition in status `print_error`, [Error dialog](#error-dialog)) |
| [`print.ignore`](#printidle_ignore--printignore) | 3 | C→P | Yes | — (answers a device condition in status `print_error`, [Error dialog](#error-dialog)) |
| [`system.uiop`](#systemuiop) | 3 | C→P | Yes | — (answers a device condition in status `print_error`, [Error dialog](#error-dialog)) |
| [`print.buzzer_ctrl`](#printbuzzer_ctrl) | 3 | C→P | Yes | — |
| [`print.set_bed_temp`](#printset_bed_temp) | 3 | C→P | Yes | — |
| [`print.set_nozzle_temp`](#printset_nozzle_temp) | 3 | C→P | Yes | — |
| [`print.set_ctt`](#printset_ctt) | 3 | C→P | Yes | `support_chamber_temp_edit` `true` (manifest or status) or `{min, max}` (manifest) |
| [`print.set_filament_box_temp`](#printset_filament_box_temp) | 3 | C→P | Yes | status `filament_box_heaters[]` lists the heater `id` |
| [`print.xyz_ctrl`](#printxyz_ctrl) | 3 | C→P | Yes | — |
| [`print.home`](#printhome) | 3 | C→P | Yes | — |
| [`print.set_extrusion_length`](#printset_extrusion_length) | 3 | C→P | Yes | — |
| [`print.motors_off`](#printmotors_off) | 3 | C→P | Yes | — |
| [`print.gcode_line`](#printgcode_line) | 3 | C→P | Yes | — |
| [`print.print_speed`](#printprint_speed) | 3 | C→P | Yes | — |
| [`print.print_option`](#printprint_option) | 3 | C→P | Yes | per field ([`print.print_option`](#printprint_option)) |
| [`print.set_fan`](#printset_fan) | 3 | C→P | Yes | per `fan_index`: `1` unless the current tool's `part_fan` in the manifest's `topology.tools[]` is `false`; `2` and `3` with the manifest flags `support_aux_fan` and `support_chamber_fan` ([`print.set_fan`](#printset_fan)) |
| [`print.set_airflow`](#printset_airflow) | 3 (optional) | C→P | Yes | — |
| [`print.close_air_filt`](#printclose_air_filt) | 3 | C→P | Yes | manifest flag `support_air_purification` `1` or more, while status `stg_cur` is `66` ([`print.close_air_filt`](#printclose_air_filt)) |
| [`system.ledctrl`](#systemledctrl) | 3 | C→P | Yes | — |
| [`print.calibration`](#printcalibration) | 3 | C→P | Yes | flags per `option` bit, none for bit 2 ([`print.calibration`](#printcalibration)) |
| [`print.extrusion_cali_set`](#printextrusion_cali_set) | 3 | C→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_del`](#printextrusion_cali_del) | 3 | C→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_get`](#printextrusion_cali_get) | 3 | C→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.refresh_nozzle`](#printrefresh_nozzle) | 3 | C→P | Yes | `support_refresh_nozzle` `true` (manifest or status) |
| [`upgrade.upgrade_confirm`](#upgradeupgrade_confirm) | 3 | C→P | Yes | status `upgrade_state` offers an update or has `force_upgrade` `true` ([Firmware and upgrade](#firmware-and-upgrade)) |
| [`upgrade.consistency_confirm`](#upgradeconsistency_confirm) | 3 (optional) | C→P | Yes | — |
| [`system.print_cache_set`](#systemprint_cache_set) | 3 | C→P | Yes | `support_save_remote_print_file_to_storage` `true` (manifest or status) |
| [`print.project_file`](#printproject_file) | 4 | C→P | Yes | `filament_mapping` with manifest flag `support_filament_mapping` `true` (level 5); each job option by its flag ([Job options](07-files-and-print-jobs.md#job-options)) |
| [`print.gcode_file`](#printgcode_file) | 4 | C→P | Yes | `filament_mapping` with manifest flag `support_filament_mapping` `true` (level 5); each job option by its flag ([Job options](07-files-and-print-jobs.md#job-options)) |
| [`files.space`](#files) | 4 | C→P | Yes | — |
| [`files.list`](#files) | 4 | C→P | Yes | — |
| [`files.metadata`](#files) | 4 | C→P | Yes | `paths` with manifest flag `support_files_batch` `true` |
| [`files.delete`](#files) | 4 | C→P | Yes | `paths` with manifest flag `support_files_batch` `true` |
| [`files.move`](#files) | 4 (optional) | C→P | Yes | — |
| [`files.mkdir`](#files) | 4 (optional) | C→P | Yes | — |
| [`files.rmdir`](#files) | 4 (optional) | C→P | Yes | — |
| [`info.get_print_history`](#infoget_print_history) | 4 | C→P | Yes | — |
| [`info.delete_print_history`](#infodelete_print_history) | 4 | C→P | Yes | manifest flag `support_print_history_delete` `true` |
| [`print.ams_change_filament`](#filament) | 5 | C→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_control`](#filament) | 5 | C→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_user_setting`](#filament) | 5 | C→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_filament_setting`](#filament) | 5 | C→P | Yes | manifest flag `support_filament_slots` `true` |
| [`print.ams_get_rfid`](#filament) | 5 | C→P | Yes | manifest flag `support_fms` `true`, for a slot of a unit whose topology entry has `rfid` `true` |
| [`print.auto_stop_ams_dry`](#filament) | 5 | C→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_filament_drying`](#filament) | 5 | C→P | Yes | manifest flag `support_remote_dry` `true`, for a unit whose topology entry has `dryer` `true` |
| [`print.ams_zone_drying`](#filament) | 5 (optional) | C→P | Yes | — |
| [`camera.ipcam_record_set`](#camera-and-ai-detection) | 6 | C→P | Yes | status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true` |
| [`camera.ipcam_timelapse`](#camera-and-ai-detection) | 6 | C→P | Yes | `support_timelapse` `true` (manifest or status) |
| [`camera.ipcam_resolution_set`](#camera-and-ai-detection) | 6 | C→P | Yes | `support_1080dpi` `true` (manifest or status) and more than one status `ipcam.resolution_supported` value |
| [`camera.ipcam_cap_pic_set`](#camera-and-ai-detection) | 6 | C→P | Yes | status `ipcam.cap_pic` present |
| [`camera.ipcam_get_media_info`](#camera-and-ai-detection) | 6 | C→P | Yes | `support_timelapse` `true` (manifest or status) |
| [`camera.ipcam_delete_oldest_timelapse`](#camera-and-ai-detection) | 6 | C→P | Yes | `support_timelapse` `true` (manifest or status) |
| [`xcam.xcam_control_set`](#camera-and-ai-detection) | 6 | C→P | Yes | per module, as [Camera AI modules](08-camera.md#camera-ai-modules-xcam) gives it |
| [`print.skip_objects`](#printskip_objects) | — | C→P | Yes | manifest flag `support_skip_objects` `true`, while a `print.project_file` job whose plate labels its objects is in progress |
| [`print.select_extruder`](#printselect_extruder) | — | C→P | Yes | manifest flag `support_tool_select` `true` |
| [`print.extrusion_cali`](#printextrusion_cali) | — | C→P | Yes | manifest flag `support_pa_calibration` `1` or more |
| [`print.extrusion_cali_get_result`](#printextrusion_cali_get_result) | — | C→P | Yes | manifest flag `support_pa_calibration` `1` or more |
| [`print.extrusion_cali_sel`](#printextrusion_cali_sel) | — | C→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.flowrate_cali`](#printflowrate_cali) | — | C→P | Yes | manifest flag `support_flow_ratio_calibration` `true` |
| [`print.flowrate_get_result`](#printflowrate_get_result) | — | C→P | Yes | manifest flag `support_flow_ratio_calibration` `true` |
| [`print.nozzle_rack_move`](#printnozzle_rack_move) | — | C→P | Yes | manifest flag `support_nozzle_rack_control` `true` |
| [`print.nozzle_rack_read`](#printnozzle_rack_read) | — | C→P | Yes | manifest flag `support_nozzle_rack_control` `true` |
| [`print.nozzle_rack_confirm`](#printnozzle_rack_confirm) | — | C→P | Yes | manifest flag `support_nozzle_rack_control` `true` |
| [`system.set_door_stat`](#systemset_door_stat) | — | C→P | Yes | manifest flag `support_door_check` `true` |
| [`system.ext_cmd`](#systemext_cmd) | — | C→P | Yes | manifest `extensions` lists the extension |

The columns:

- **Level**: the level the command belongs to ([Levels](13-conformance.md#levels)); level 1 has no commands. `(optional)` marks a command or an event that its level does not require, and `—` a [command outside the levels](#commands-outside-the-levels), which the protocol defines and no level requires.
- **Direction**: C = Client, P = Printer.
- **Schema**: `Yes` when the message schema defines the command ([Conformance artifacts](13-conformance.md#conformance-artifacts)).
- **Gate**: the signal by which the Printer says that it accepts the command ([Command gating](04-status-reporting.md#command-gating)), and where it reports it: "manifest" is the capability manifest and "status" is `print.push_status`. [Capability flags](04-status-reporting.md#capability-flags) defines each flag. A cell that names a part of the request gates that part alone, and the rest of the command has no gate. A cell may add the state in which the command applies, such as a stage or a job in progress. `—`: the command has no gate.

A Printer that implements a level from 2 to 5 MUST implement every command of that level that has no gate and is not marked `(optional)`. A Printer that reports the gate of a command or of a part of a request, of levels 3 to 5 or outside the levels, MUST implement what it gates; for `system.ext_cmd` this holds only when it lists an extension that takes commands. A command is implemented as its entry, or the section its entry links to, defines. The commands that `support_fms` gates and the commands of level 6 follow rules of their own instead ([Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control), [Camera control commands](08-camera.md#camera-control-commands)).

A command for hardware that the Printer does not have, such as a chamber heater, a light, a buzzer or a calibration routine, is the exception: the Printer MUST answer it with `result` `-19`, as every other command that it does not implement ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).

## Reading an entry

Each entry gives what the command does, its direction and level, its gate, its request fields, its reply with the errors of its own, and an example request and reply. Where a description gives another name for a field, the Printer accepts the field under either name.

The **Reply** of most commands is a plain ack ([Reply fields](03-message-envelope.md#reply-fields)). In answer to a [firmware command](03-message-envelope.md#firmware-commands), a plain ack says that the command was successfully sent to the firmware, not that it has ended; status shows what the command did ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)).

**Errors** lists only the failures particular to the command. Every command can also fail as the [Error model](03-message-envelope.md#error-model) says, a firmware command among them with `-6020` or `-4`.

## Session and synchronisation

The three requests of the [handshake](02-lan-connection.md#handshake), the status report and the availability events. [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) says how a Printer answers one of the three requests that is repeated.

### `pushing.pushall`

Requests a full snapshot.\
Client → Printer · Level 2

**Reply:** none. The answer is a full snapshot, under the Printer's own `sequence_id`. [`pushing.pushall`](04-status-reporting.md#pushingpushall) defines it and the two request fields.

```json
{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

The full snapshot of an idle single-tool Printer whose manifest is the [`info.get_capabilities`](#infoget_capabilities) example below, with its external slot empty. It carries the slot group because the manifest reports `support_filament_slots` `true` ([The slot group](06-filament.md#the-slot-group)); the [Field registry](04-status-reporting.md#field-registry) defines the other fields:

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","print_percent":0,"print_remain_time":0,"print_error":0,"hms":[],"nozzle_temper":24.2,"nozzle_target_temper":0,"bed_temper":23.9,"bed_target_temper":0,"device":{"extruder":{"state":1,"info":[{"id":0,"temp":24,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0}]},"nozzle":{"info":[{"id":0,"diameter":0.4}]}},"sdcard":true,"support_send_to_sd":true,"homed_axes":"","home_state":"idle","ams":{"ams":[]},"vir_slot":[{"id":"255","tray_type":"","tray_info_idx":"","tray_color":"00000000","nozzle_temp_min":"0","nozzle_temp_max":"0","tag_uid":"0000000000000000"}]},"t_utc":1794816000000}
```

### `info.get_version`

Returns the Printer's modules with their software and hardware versions.\
Client → Printer · Level 2

No request fields.

**Reply:** `module`, an array with one entry per module. [Version reporting](04-status-reporting.md#version-reporting-infoget_version) defines its fields.

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","result":0,"module":[{"name":"ota","sw_ver":"v0.12.0-450","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"v0.12.0-450","product_name":"stm32f446xx","sn":"SN-EXAMPLE-0001","visible":true}]}}
```

### `info.get_capabilities`

Returns the capability manifest, merged into the `info` object.\
Client → Printer · Level 2

No request fields. [Manifest lifetime](04-status-reporting.md#manifest-lifetime) says how long a manifest holds and when the Printer publishes one unasked.

**Reply:** the manifest, as [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) defines it. **Errors:** `-1` when the Printer cannot build the manifest.

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":0,"protocol_version":"1.1.0","schema_version":"1.1.0","capabilities":{"flags":{"support_filament_slots":true,"support_fms":false,"support_filament_mapping":false,"support_send_to_sd":true},"topology":{"tools":[{"id":"T0","part_fan":true}],"material_units":[]}}}}
```

### `print.push_status`

The Printer's status report, a full snapshot or a diff.\
Printer → Client · Level 2

[`print.push_status`](04-status-reporting.md#printpush_status) defines the message and its fields; the full snapshot under [`pushing.pushall`](#pushingpushall) is an example. A Printer answers a `print.push_status` that is sent to it with `result` `-19` ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)).

### `event.client.connected` / `event.client.disconnected`

Availability events on the report topic.\
Printer → Client · Level 2, optional

`client.disconnected` says that the Printer is going offline, and `client.connected` that it is online. [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) says when a Printer publishes `client.disconnected` and which messages count as a sign of life, and [Envelope](03-message-envelope.md#envelope) gives the form of an event.

```json
{"event":{"event":"client.connected"}}
```

## Print control

### `print.pause` / `print.resume` / `print.stop`

Pause, resume or cancel the current job.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | No | `""`, or `"reserve"` in a command that answers a device condition. OPCP gives neither value a meaning. |
| `err` | string | No | On `resume` and `stop`: the device condition the command answers, status `print_error` as a string of decimal digits (`"50348038"` for `0x03004006`) ([Error dialog](#error-dialog)). A Printer MAY ignore it. |
| `job_id` | string | No | On `resume` and `stop`: status `job_id`, or `""` when status carries none ([Job and progress](04-status-reporting.md#job-and-progress)). A Printer ignores it. |

**Reply:** plain ack; `gcode_state` shows when the job has paused, resumed or ended. [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the status effects and the rule for a command with nothing to act on.

```json
{"print":{"command":"stop","sequence_id":"20021","param":"","job_id":"1186"}}
```

```json
{"print":{"command":"stop","sequence_id":"20021","result":0}}
```

### `print.emergency_stop`

Stops the printer at once.\
Client → Printer · Level 3

No request fields.

A Printer SHOULD act on it at once, ahead of every command that it has accepted and not finished, a running script included, and SHOULD exempt it from the bounds that hold for other commands ([Rate limiting](11-security.md#rate-limiting)). It MUST NOT refuse the command because a job is in progress.

A Client that offers an emergency stop SHOULD send it as this command and not as a line of [`print.gcode_line`](#printgcode_line), which may wait behind the command it is meant to stop.

**Reply:** plain ack once the stop was successfully sent to the firmware.

```json
{"print":{"command":"emergency_stop","sequence_id":"20022"}}
```

```json
{"print":{"command":"emergency_stop","sequence_id":"20022","result":0}}
```

An emergency stop while a script waits for heat:

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    participant Firmware
    Client->>Printer: gcode_line "M109 S220" (20023)
    Printer->>Firmware: M109 S220 (waits for heat)
    Printer-->>Client: 20023 result 0
    Client->>Printer: emergency_stop (20024)
    Note over Printer: emergency_stop bypasses queued G-code
    Printer->>Firmware: emergency stop
    Printer-->>Client: 20024 result 0
    Note over Printer,Client: no second message follows for the interrupted script (20023)
```

## Error dialog

The error-dialog commands are `print.clean_print_error`, `print.idle_ignore`, `print.ignore` and `system.uiop`, and `print.resume` and `print.stop` when they carry `err`. They answer the device condition that the Printer reports in status `print_error` ([Errors](04-status-reporting.md#errors)), never a reply's `err_code` or an HMS item, and never the cancel code, which reports a cancel, not a fault ([Print state machine](04-status-reporting.md#print-state-machine)). A Client MAY send any of them for a condition, or none. The encoding of the condition's code differs between the commands, and each entry gives it. `print.buzzer_ctrl`, the last entry of this section, answers no condition.

The examples answer the condition `0x03004006` (50348038), an error in the layout of [Device conditions](14-error-identifiers.md#device-conditions).

### `print.clean_print_error`

Asks the Printer to clear the device condition it reports in status `print_error` ([Errors](04-status-reporting.md#errors)).\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `subtask_id` | string | No | Status `subtask_id`, or `""` when status carries none ([Job and progress](04-status-reporting.md#job-and-progress)). |
| `print_error` | integer | No | The condition to clear: status `print_error`. |

**Reply:** plain ack.

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","subtask_id":"1186","print_error":50348038}}
```

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","result":0}}
```

### `print.idle_ignore` / `print.ignore`

Dismiss the device condition in status `print_error`, while idle (`idle_ignore`) or during a job (`ignore`).\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `err` | string | Yes | The condition: status `print_error` as a string of decimal digits (`"50348038"` for `0x03004006`). |
| `type` | integer | Yes for `idle_ignore` | `0`, the only value defined: the user asks not to be told of this condition again. |
| `param` | string | No (`ignore`) | `"reserve"`. OPCP gives it no meaning. |
| `job_id` | string | No (`ignore`) | Status `job_id`, or `""` when status carries none. A Printer ignores it. |

**Reply:** plain ack.

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","err":"50348038","type":0}}
```

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","result":0}}
```

### `system.uiop`

Tells the Printer that the user has seen the device condition `err` and closed the dialog on it at the Client.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | `"print_error"`, the only value defined: the dialog on the condition in status `print_error`. |
| `action` | string | Yes | `"close"`, the only value defined. |
| `source` | integer | Yes | Who closed the dialog: `1`, a Client. No other value is defined. |
| `type` | string | Yes | `"dialog"`, the only value defined. |
| `err` | string | Yes | The condition: status `print_error` as 8 upper-case hexadecimal digits. |

**Reply:** plain ack.

```json
{"system":{"command":"uiop","sequence_id":"20034","name":"print_error","action":"close","source":1,"type":"dialog","err":"03004006"}}
```

```json
{"system":{"command":"uiop","sequence_id":"20034","result":0}}
```

### `print.buzzer_ctrl`

Silences or sounds the buzzer.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `ctrl` | string | No | `"start"` sounds the buzzer, `"stop"` silences it. Absent means `"stop"`. |
| `mode` | integer | No | OPCP gives it no meaning: `ctrl` alone says what the buzzer does. |

**Reply:** plain ack. **Errors:** `-19` when the Printer has no buzzer.

```json
{"print":{"command":"buzzer_ctrl","sequence_id":"20035","ctrl":"stop"}}
```

```json
{"print":{"command":"buzzer_ctrl","sequence_id":"20035","result":0}}
```

## Motion and temperature

A Printer MUST refuse these commands with `result` `-19` in the job states (`gcode_state`, [Print state machine](04-status-reporting.md#print-state-machine)) that this table marks as refused:

| Command | `PREPARE`, `SLICING`, `RUNNING` | `PAUSE` |
|---|---|---|
| [`print.xyz_ctrl`](#printxyz_ctrl) | refused | accepted |
| [`print.home`](#printhome) | refused | refused when it includes `z`; `x` and `y` as its entry says |
| [`print.set_extrusion_length`](#printset_extrusion_length) | refused | accepted |
| [`print.motors_off`](#printmotors_off) | refused | refused, because the job could not then resume at its place |

After a jog, a move to a position or an extrusion, whether it ran or was refused, a Printer SHOULD leave the firmware's positioning modes as they were: absolute or relative coordinates, for the axes and for the extruder (`G90`/`G91`, `M82`/`M83`). A later [`print.gcode_line`](#printgcode_line) script or a resumed job runs in those modes.

### `print.set_bed_temp`

Sets the bed target.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `temp` | number | Yes | Target in °C; `0` turns the heater off. |

**Reply:** plain ack.

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","temp":60}}
```

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
```

### `print.set_nozzle_temp`

Sets a nozzle target.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `target_temp` | number | Yes | Target in °C; `0` turns the heater off. A Printer also accepts it as `temp`. |
| `extruder_index` | integer | No | The tool, ≥ 0 and below the tool count ([Tool status](04-status-reporting.md#tool-status)). Absent means the tool that is current when the Printer runs the command, or tool 0 on a Printer with more tools than `device.extruder` holds, which reports tool 0 alone. |

**Reply:** plain ack. **Errors:** `-19` for an `extruder_index` that names no tool the Printer reports ([Tool status](04-status-reporting.md#tool-status)).

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","extruder_index":0,"target_temp":215}}
```

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","result":0}}
```

### `print.set_ctt`

Sets the chamber target.\
Client → Printer · Level 3, gated

**Gate:** `support_chamber_temp_edit` `true`, in the manifest or in status, or `{min, max}`, in the manifest ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `ctt_val` | number | Yes | Chamber target in °C; `0` turns chamber control off. A Printer also accepts it as `ctt` or `temp`. |

**Reply:** plain ack. The reply can carry a temperature notice in `err_code`, whatever its `result` ([Temperature notifications](14-error-identifiers.md#temperature-notifications)). The notice `0300D003` says that the target was too low for chamber control, which the Printer has turned off with its target at `0`.

```json
{"print":{"command":"set_ctt","sequence_id":"20040","ctt_val":45}}
```

```json
{"print":{"command":"set_ctt","sequence_id":"20040","result":0}}
```

### `print.set_filament_box_temp`

Sets a filament box heater target.\
Client → Printer · Level 3, gated

**Gate:** status `filament_box_heaters[]` lists a heater with that `id` ([Filament box heaters](04-status-reporting.md#filament-box-heaters)).

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | integer | Yes | The heater's id, one of the `id` values in `filament_box_heaters` ([Filament box heaters](04-status-reporting.md#filament-box-heaters)). |
| `temp` | integer | Yes | Target in °C; `0` turns the heater off. |

**Reply:** plain ack; status `filament_box_heaters[].target` reports the new target, and `filament_box_heaters[].temp` the current temperature. **Errors:** `-19` for an `id` that names no heater in `filament_box_heaters`, and for a `temp` below `0` or above that heater's `max`.

```json
{"print":{"command":"set_filament_box_temp","sequence_id":"20051","id":0,"temp":50}}
```

```json
{"print":{"command":"set_filament_box_temp","sequence_id":"20051","result":0}}
```

### `print.xyz_ctrl`

Jogs one axis by a relative distance, or moves it to a position.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axis` | string | Yes | `"X"`, `"Y"` or `"Z"`. |
| `dir` | integer | For a jog | `1` moves towards the positive end of the axis and `-1` towards the negative end, in the coordinates the printer's G-code moves use, whatever the printer's kinematics. Left out with `position`. |
| `distance` | number | For a jog | Millimetres, > 0. Left out with `position`. |
| `mode` | integer | No | Step class of a jog: `0` small, `1` large. It does not change the move: `distance` alone gives its size. |
| `position` | number | For a move to a position | Millimetres, in the coordinates the printer's G-code moves use, offsets included, not machine coordinates. |

A request carries either `dir` and `distance`, a jog, or `position`, a move to a position. It carries no speed: the Printer chooses the speed. Extruding is [`print.set_extrusion_length`](#printset_extrusion_length).

**Reply:** plain ack. **Errors:** `-19` in the job states that [Motion and temperature](#motion-and-temperature) gives. The Printer MUST also answer `-19` to a request with both forms or neither, with another axis, or with an invalid `dir` or `distance`, for an axis that is not homed (status `homed_axes`, [Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)), and for a move that it can tell, before moving, is past the axis's range.

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","axis":"Z","dir":-1,"distance":10}}
```

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","result":0}}
```

A move to a position:

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20048","axis":"Z","position":20}}
```

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20048","result":0}}
```

### `print.home`

Homes axes.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axes` | string | No | The axes to home, as the letters `x`, `y` and `z` in any case. Absent or `""` homes all three. |

While a job is paused, the Printer MUST refuse a homing of `x`, `y` or both unless that homing never lowers the nozzle, though it may lift it, and leaves the job able to resume at its place. A homing that includes `z`, as one with `axes` absent or `""` does, is refused in `PAUSE` ([Motion and temperature](#motion-and-temperature)), because it resets the height that the resume depends on.

**Reply:** plain ack. **Errors:** `-19` in the job states that [Motion and temperature](#motion-and-temperature) gives, and for a letter other than `x`, `y` or `z`. The Printer MUST also answer `-19` while an earlier `print.home` has not ended (status `home_state` `"homing"`).

How a homing ends shows in status `home_state` and `homed_axes` ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)). Until it has ended, [`print.xyz_ctrl`](#printxyz_ctrl) is refused for an axis that is not homed yet.

```json
{"print":{"command":"home","sequence_id":"20039","axes":"xyz"}}
```

```json
{"print":{"command":"home","sequence_id":"20039","result":0}}
```

### `print.set_extrusion_length`

Extrudes or retracts on the current tool.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | The number of the current tool, ≥ 0 ([Tool status](04-status-reporting.md#tool-status)). |
| `length` | number | Yes | Millimetres of filament; negative retracts. |
| `speed` | number | No | Millimetres per second, > 0. Absent, the Printer uses its own extrusion speed. |

Naming the tool keeps an extrusion off a tool the sender did not mean. When a command sent earlier changes the current tool before the extrusion runs, a Printer SHOULD extrude nothing.

**Reply:** plain ack. **Errors:** `-19` in the job states that [Motion and temperature](#motion-and-temperature) gives. The Printer MUST also answer `-19` when the named tool is not the current one, and for an extrusion that it can tell the firmware would refuse, such as one with a cold nozzle or of a length past the extruder's limit.

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","extruder_index":1,"length":10,"speed":5}}
```

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","result":0}}
```

### `print.motors_off`

Turns the stepper motors off.\
Client → Printer · Level 3

No request fields. Afterwards `homed_axes` reports no axis homed ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

**Reply:** plain ack. **Errors:** `-19` in the job states that [Motion and temperature](#motion-and-temperature) gives.

```json
{"print":{"command":"motors_off","sequence_id":"20041"}}
```

```json
{"print":{"command":"motors_off","sequence_id":"20041","result":0}}
```

## G-code passthrough

### `print.gcode_line`

Runs a G-code script on the printer firmware.\
Client → Printer · Level 3

The Printer MUST pass the script to the firmware unchanged. OPCP gives no line of it a meaning: a control that has a command of its own, such as an emergency stop, has that command's guarantees only when it is sent as that command.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | One or more G-code lines separated by `\n`; a `\n` after the last line is allowed. A Printer also accepts it as `gcode`. |

**Reply:** plain ack. No message says when the script ends or whether it succeeded ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)). A Printer that reports `console` lists the script and what the firmware prints there ([Console output](04-status-reporting.md#console-output)).

```json
{"print":{"command":"gcode_line","sequence_id":"20011","param":"M105\n"}}
```

```json
{"print":{"command":"gcode_line","sequence_id":"20011","result":0}}
```

## Fans, lights and speed

### `print.print_speed`

Sets the speed level.\
Client → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | `"1"` silent, `"2"` standard, `"3"` sport, `"4"` ludicrous. |

The speed factor each level selects is the Printer's choice. Status `spd_lvl` reports the level and `spd_mag` the factor in effect ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)).

**Reply:** plain ack.

```json
{"print":{"command":"print_speed","sequence_id":"20044","param":"3"}}
```

```json
{"print":{"command":"print_speed","sequence_id":"20044","result":0}}
```

### `print.print_option`

Turns the Printer's standing options on and off.\
Client → Printer · Level 3, gated per field

Each field is a setting the Printer keeps for every job until it is changed again, such as its prompt sounds or its tangle detection. A print start carries none of them; its own choices are the [job options](07-files-and-print-jobs.md#job-options).

A request carries one or more of these fields. The Gate column gives the flag, if any, that offers each field ([Capability flags](04-status-reporting.md#capability-flags)):

| Field | Type | Required | Description | Gate |
|---|---|---|---|---|
| `auto_recovery` | boolean | No | Recover from step loss. | `support_auto_recovery_step_loss` `true` (manifest or status) |
| `option` | integer | No | Bit field whose bit 0 repeats `auto_recovery`. The Printer reads `auto_recovery`; `option` alone names no option. | As `auto_recovery` |
| `sound_enable` | boolean | No | Prompt sounds. | `support_prompt_sound` `true` (manifest or status) |
| `filament_tangle_detect` | boolean | No | Tangle detection. | `support_filament_tangle_detect` `true` (manifest or status) |
| `auto_switch_filament` | boolean | No | Auto-refill: when a slot runs out, the job goes on from another slot with the same filament. | `support_filament_backup` `true` (manifest or status) |
| `nozzle_blob_detect` | boolean | No | Nozzle blob detection: the Printer watches for filament clumped on the nozzle. | `support_nozzle_blob_detect` `true` (manifest) |
| `air_print_detect` | boolean | No | Air-printing detection: the Printer watches for a nozzle that extrudes nothing. | `support_air_print_detect` `true` (manifest) |
| `air_purification` | integer | No | Chamber-air purification at the end of a print: `0` off, `1` filtered inside the build space, `2` exhausted out of the Printer. | `support_air_purification` `1` or more (manifest); the value `2` only when the flag is `2` |
| `idle_heating_protection` | integer | No | Idle heating protection: `0` off, `1` on. Status `print_options.idle_heating_protection` is a boolean. | — (optional) |

The settings in effect show in status `print_options` ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

**Reply:** plain ack. **Errors:** `-19` for a request that carries none of these fields, or `option` alone, for a value of the wrong type or out of range, and for an option the Printer does not offer.

```json
{"print":{"command":"print_option","sequence_id":"20045","sound_enable":false}}
```

```json
{"print":{"command":"print_option","sequence_id":"20045","result":0}}
```

### `print.set_fan`

Sets the speed of one fan.\
Client → Printer · Level 3, gated per `fan_index`

**Gate:** `fan_index` `1` unless the current tool's `part_fan` in the manifest's `topology.tools[]` is `false` ([Topology](06-filament.md#topology)); `2` with the manifest flag `support_aux_fan` `true`, and `3` with `support_chamber_fan` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_index` | integer | Yes | `1` the current tool's part-cooling fan, `2` the auxiliary fan, `3` the chamber fan. |
| `speed` | integer | Yes | Percent, `0` to `100`. The Printer rounds it to the steps its fan supports. |

**Reply:** plain ack; a Printer that reports the fan shows its speed in status ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)). **Errors:** the Printer MUST answer `-19` for a fan it does not have, such as `1` while the current tool has no part-cooling fan. `-19` also answers a fan it cannot set and a `speed` out of range.

```json
{"print":{"command":"set_fan","sequence_id":"20049","fan_index":2,"speed":60}}
```

```json
{"print":{"command":"set_fan","sequence_id":"20049","result":0}}
```

### `print.set_airflow`

Selects an airflow mode and optionally the filter.\
Client → Printer · Level 3, optional

| Field | Type | Required | Description |
|---|---|---|---|
| `mode` | string | Yes | `cooling`, `heating`, `exhaust` or `full_cooling`. |
| `cooling_filter_enabled` | boolean | No | Airflow filter selection. |

**Reply:** plain ack.

```json
{"print":{"command":"set_airflow","sequence_id":"20050","mode":"cooling","cooling_filter_enabled":true}}
```

```json
{"print":{"command":"set_airflow","sequence_id":"20050","result":0}}
```

### `print.close_air_filt`

Stops the chamber-air purification that a Printer runs after a print.\
Client → Printer · Level 3, gated

**Gate:** the manifest flag `support_air_purification` `1` or more ([Capability flags](04-status-reporting.md#capability-flags)). The command applies while status `stg_cur` is `66`.

A Printer that reports the flag at `1` or more MUST report `stg_cur` `66`, with `66` in `stg`, while it purifies the chamber air after a print ([Stage fields](04-status-reporting.md#stage-fields)), and MUST stop the purification on this command.

No request fields.

**Reply:** plain ack; status leaves stage `66` once the purification has stopped. Outside stage `66` the Printer MUST leave its state unchanged and SHOULD answer `-19`, as for a [job-control command with nothing to act on](07-files-and-print-jobs.md#job-control-pause-resume-stop).

```json
{"print":{"command":"close_air_filt","sequence_id":"20095"}}
```

```json
{"print":{"command":"close_air_filt","sequence_id":"20095","result":0}}
```

### `system.ledctrl`

Switches a light.\
Client → Printer · Level 3

A request switches one light. Status `lights_report` lists the lights a Printer reports and their modes ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)).

| Field | Type | Required | Description |
|---|---|---|---|
| `led_node` | string | Yes | The light, one of the nodes below. |
| `led_mode` | string | Yes | `"on"`, `"off"` or `"flashing"`. |
| `led_on_time` | integer | No | With `flashing`: on-time of a flash, ms. |
| `led_off_time` | integer | No | With `flashing`: off-time of a flash, ms. |
| `loop_times` | integer | No | With `flashing`: number of flash cycles. |
| `interval_time` | integer | No | With `flashing`: pause between cycles, ms. |

The light nodes:

| `led_node` | Light |
|---|---|
| `chamber_light` | The main light of the build space. |
| `chamber_light2` | A second chamber light. |
| `toolhead_light` | The light on the toolhead. On a Printer with several tools it is the current tool's light. |
| `work_light` | A work light, apart from the chamber lights and the toolhead light. |

**Reply:** plain ack. **Errors:** the Printer MUST answer `-19` for a node with no light on this Printer, such as `toolhead_light` while the current tool has none, and `-1` while it cannot yet tell which light is which. `-19` also answers an unknown `led_node` or `led_mode`.

```json
{"system":{"command":"ledctrl","sequence_id":"20046","led_node":"chamber_light","led_mode":"on"}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"20046","result":0}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"20092","led_node":"toolhead_light","led_mode":"off"}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"20092","result":-19,"reason":"no light on toolhead_light"}}
```

## Calibration

This section defines the printer's built-in calibration routines ([`print.calibration`](#printcalibration)), the commands that read and edit the pressure-advance table, and the re-read of the nozzles after a nozzle change ([`print.refresh_nozzle`](#printrefresh_nozzle)). The commands that run a pressure-advance or a flow-ratio calibration, and the one that selects an entry of the table for a slot, are in [Commands outside the levels](#commands-outside-the-levels).

The pressure-advance table holds the pressure-advance values that a Printer stores. It has four commands: [`print.extrusion_cali_get`](#printextrusion_cali_get), [`print.extrusion_cali_set`](#printextrusion_cali_set), [`print.extrusion_cali_del`](#printextrusion_cali_del) and [`print.extrusion_cali_sel`](#printextrusion_cali_sel).

**Gate** of the four commands: status `cali_version` `0` or more, by which a Printer says that it keeps a table and accepts the four commands. The Printer changes `cali_version` whenever the table changes, so that a Client can tell that a table it has read is out of date. A Printer that leaves `cali_version` out accepts none of the four ([Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters)).

The fields that the calibration commands share:

| Field | Type | Description |
|---|---|---|
| `cali_idx` | integer | The index of an entry in the Printer's table, which the Printer assigns. In an entry of `print.extrusion_cali_set`, `-1` or no `cali_idx` asks for a new entry. |
| `filament_id`, `setting_id` | string | The filament the entry is for, and one preset of it ([Filament identity](06-filament.md#filament-identity)). |
| `ams_id`, `slot_id` | integer | The slot, in every entry that names one ([Slot identity](06-filament.md#slot-identity)). A Printer ignores `tray_id`. |
| `extruder_id` | integer | The tool a calibration runs on, or the tool a result is stored for ([Tool status](04-status-reporting.md#tool-status)). For a slot that reaches more than one tool, the entry's `extruder_id` decides. |
| `nozzle_id` | string | The nozzle a calibration runs with, or the nozzle a result is stored for: an opaque label, which the Printer gives in the entries of its replies. A request that carries it for such an entry carries it as the Printer gave it. |
| `nozzle_diameter` | string | A nozzle diameter: a decimal number of millimetres, such as `"0.4"`, or `"0"` when the sender has no diameter to give. |
| `k_value`, `n_coef`, `max_volumetric_speed`, `def_flow_ratio`, `flow_ratio` | string | A decimal number, except where an entry gives another type. |
| `confidence` | integer | In a result: `0` for a usable result, any other value for a failed calibration. |

### `print.calibration`

Runs the printer's built-in calibration routines.\
Client → Printer · Level 3, gated per `option` bit

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `option` | integer | Yes | Bit mask of the steps to run, ≥ 0 (below). |

A Printer runs the steps whose bits are set and ignores bits it does not implement. The gate of each step ([Capability flags](04-status-reporting.md#capability-flags)):

| Bit | Step | Gate |
|---|---|---|
| 0 | Lidar or camera calibration | `support_ai_monitoring` and `support_lidar_calibration` `true` (manifest or status) |
| 1 | Bed levelling | `support_bed_leveling` `1` or more (manifest or status) |
| 2 | Vibration compensation | None; no flag reports this step |
| 3 | Motor noise cancellation | `support_motor_noise_cali` `true` (manifest or status) |
| 4 | Nozzle offset calibration | `support_nozzle_offset_calibration` `1` or more (manifest or status) |
| 5 | High-temperature heatbed calibration | `support_high_tempbed_calibration` `true` (manifest or status) |
| 6 | Nozzle-clumping detection position | `support_clump_position_calibration` `true` (manifest or status) |

The Printer reports the run as a calibration run, in `gcode_file` and `print_type` ([Job and progress](04-status-reporting.md#job-and-progress)). A Printer that reports stages shows the run's steps in `stg` and `stg_cur` ([Stage fields](04-status-reporting.md#stage-fields)).

**Reply:** plain ack.

```json
{"print":{"command":"calibration","sequence_id":"20036","option":6}}
```

```json
{"print":{"command":"calibration","sequence_id":"20036","result":0}}
```

</details>

### `print.extrusion_cali_set`

Stores pressure-advance values.\
Client → Printer · Level 3, gated

**Gate:** status `cali_version`, as for every command of the pressure-advance table ([Calibration](#calibration)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | The nozzle diameter, such as `"0.4"`. |
| `filaments` | array of object | Yes, except in the single-slot form | The entries to store. The fields of an entry are `name`, a string that names it, and, of the [shared fields](#calibration), `ams_id`, `slot_id`, `cali_idx`, `extruder_id`, `nozzle_id`, `nozzle_diameter`, `filament_id`, `setting_id`, `k_value` and `n_coef`. |

The single-slot form has `ams_id`, `slot_id`, `k_value` (number) and `n_coef` (number) at the top level instead of `filaments`.

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"filament_id":"OFDSrzZ8","setting_id":"","name":"PLA 0.4","k_value":"0.040000","n_coef":"0.0","cali_idx":-1}]}}
```

```json
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","result":0}}
```

</details>

### `print.extrusion_cali_del`

Deletes a stored entry.\
Client → Printer · Level 3, gated

**Gate:** status `cali_version`, as for every command of the pressure-advance table ([Calibration](#calibration)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `cali_idx` | integer | Yes | The index of the entry to delete. |
| `filament_id` | string | Yes | The entry's filament. |
| `nozzle_diameter` | string | Yes | The entry's nozzle diameter, such as `"0.4"`. |
| `extruder_id` / `nozzle_id` | integer / string | No | The entry's tool and nozzle label. |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_del","sequence_id":"20062","filament_id":"OFDSrzZ8","cali_idx":3,"nozzle_diameter":"0.4","extruder_id":0,"nozzle_id":"HS00-0.4"}}
```

```json
{"print":{"command":"extrusion_cali_del","sequence_id":"20062","result":0}}
```

</details>

### `print.extrusion_cali_get`

Lists stored pressure-advance entries.\
Client → Printer · Level 3, gated

**Gate:** status `cali_version`, as for every command of the pressure-advance table ([Calibration](#calibration)).

A read with `filament_id` `""` and no other field returns the whole table: every filament's, tool's and nozzle's entries, those of nozzles that are not mounted included, each with its own `nozzle_diameter`. The fields `nozzle_diameter`, `extruder_id` and `nozzle_id` narrow a read to the entries that match them all. A nozzle swap changes neither the table nor `cali_version`.

A Printer whose reply would not fit answers `result` `-1` ([Size limits](03-message-envelope.md#size-limits)); a narrowed read returns a part of the table.

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_id` | string | Yes | Filament id; `""` for every filament. |
| `nozzle_diameter` | string | No | Only the entries for that diameter, such as `"0.4"`; absent, every diameter's. |
| `extruder_id` / `nozzle_id` | integer / string | No | Only the entries of that tool or nozzle; absent, every tool's. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | When the request named one | The request's value. |
| `filaments` | array of object | Yes | Entries: `filament_id`, `name`, `cali_idx`, `k_value`, `n_coef` (string or number), `nozzle_diameter` (string), optional `setting_id`, `extruder_id`, `nozzle_id`. |

The whole table of a Printer with a 0.4 mm nozzle on tool 0 and a 0.6 mm nozzle on tool 1, which also keeps an entry from when tool 1 carried a 0.8 mm nozzle:

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20063","filament_id":""}}
```

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20063","result":0,"filaments":[{"filament_id":"OFDSrzZ8","name":"PLA 0.4","cali_idx":3,"k_value":"0.040","n_coef":"0.000","extruder_id":0,"nozzle_id":"HS00-0.4","nozzle_diameter":"0.4"},{"filament_id":"OFDSrzZ8","name":"PLA 0.6","cali_idx":5,"k_value":"0.028","n_coef":"0.000","extruder_id":1,"nozzle_id":"HS00-0.6","nozzle_diameter":"0.6"},{"filament_id":"OFDSrzZ8","name":"PLA 0.8","cali_idx":6,"k_value":"0.020","n_coef":"0.000","extruder_id":1,"nozzle_id":"HS00-0.8","nozzle_diameter":"0.8"}]}}
```

A read narrowed to one filament and diameter:

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20069","filament_id":"OFDSrzZ8","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20069","result":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","name":"PLA 0.4","cali_idx":3,"k_value":"0.040","n_coef":"0.000","extruder_id":0,"nozzle_id":"HS00-0.4","nozzle_diameter":"0.4"}]}}
```

</details>

### `print.refresh_nozzle`

Asks the Printer to read its nozzles again, after a nozzle change.\
Client → Printer · Level 3, gated

**Gate:** `support_refresh_nozzle` `true`, in the manifest or in status ([Capability flags](04-status-reporting.md#capability-flags)).

<details>
<summary>Request, reply and examples</summary>

No request fields.

**Reply:** plain ack; a change the Printer finds shows in status `device.nozzle` and in each tool's `hnow` ([Nozzle status](04-status-reporting.md#nozzle-status)).

```json
{"print":{"command":"refresh_nozzle","sequence_id":"20068"}}
```

```json
{"print":{"command":"refresh_nozzle","sequence_id":"20068","result":0}}
```

</details>

## Firmware and upgrade

No message of the protocol carries a firmware image or its address. A Printer that updates its firmware offers the update in status `upgrade_state` ([Firmware update state](04-status-reporting.md#firmware-update-state)) and starts it on [`upgrade.upgrade_confirm`](#upgradeupgrade_confirm). How an update of a single module or accessory is offered, and rollback, are outside version 1.1. The sequence:

1. The Printer offers an update by reporting `upgrade_state` with `new_version_state` `1`, without `dis_state`, and with a `status` that is neither in progress nor finished, such as `"IDLE"`. It names the versions in `new_ver_list`: `{"name": "ota", "cur_ver": …, "new_ver": …}` for the main firmware.
2. A Client accepts the offer with `upgrade.upgrade_confirm` `{"src_id": 1}`.
3. The Printer answers with a plain ack and reports `status` `DOWNLOADING`, then `FLASHING`, with `progress`. [Reply](07-files-and-print-jobs.md#reply) gives the answer to a print start meanwhile.
4. It reports the outcome: `UPGRADE_SUCCESS`, or `UPGRADE_FAIL`, which it SHOULD use for every failure. Once the new firmware runs, it clears `new_version_state` and `new_ver_list`, as [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) says, and reports a `status` that is neither in progress nor finished.
5. It reports the new `sw_ver` in `info.get_version`. A Printer that keeps the LAN session through the update SHOULD change status `online.version`, whose change says that the answer to `info.get_version` has changed ([Connectivity](04-status-reporting.md#connectivity)).

A Printer that needs an update before it prints reports `upgrade_state.force_upgrade` `true`. `upgrade.upgrade_confirm` then starts the update, and the sequence continues at step 3.

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Printer-->>Client: push_status upgrade_state {new_version_state 1, status "IDLE", new_ver_list}
    Client->>Printer: upgrade.upgrade_confirm {src_id:1}
    Printer-->>Client: reply result 0
    Printer-->>Client: push_status upgrade_state.status "DOWNLOADING", progress
    Printer-->>Client: push_status upgrade_state.status "FLASHING", progress
    Printer-->>Client: push_status upgrade_state.status "UPGRADE_SUCCESS"
    Printer-->>Client: push_status upgrade_state {new_version_state 0, status "IDLE", new_ver_list []}, a new online.version
    Client->>Printer: info.get_version
    Printer-->>Client: module list with the new sw_ver
```

### `upgrade.upgrade_confirm`

Starts the update the Printer offers, or the one it needs before it prints.\
Client → Printer · Level 3, gated

**Gate:** status `upgrade_state` offers an update or has `force_upgrade` `true` ([Firmware and upgrade](#firmware-and-upgrade)).

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | Who confirms the update: `1`, a Client. No other value is defined. |

**Reply:** plain ack; status `upgrade_state` then shows the update. **Errors:** `-19` when the Printer neither offers an update nor needs one.

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","src_id":1}}
```

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","result":0}}
```

### `upgrade.consistency_confirm`

Confirms consistency recovery.\
Client → Printer · Level 3, optional

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | Who confirms recovery: `1`, a Client. No other value is defined. |

**Reply:** plain ack.

```json
{"upgrade":{"command":"consistency_confirm","sequence_id":"20082","src_id":1}}
```

```json
{"upgrade":{"command":"consistency_confirm","sequence_id":"20082","result":0}}
```

## System and settings

### `system.print_cache_set`

Sets whether the Printer keeps in its storage the file of a job it receives from a vendor's cloud service, a route outside OPCP.\
Client → Printer · Level 3, gated

**Gate:** `support_save_remote_print_file_to_storage` `true`, in the manifest or in status ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | boolean | Yes | `true` keeps the files, `false` does not. |

When present, status `device.settings.save_remote_print_file_to_storage` reports the setting ([Device settings](04-status-reporting.md#device-settings)).

**Reply:** plain ack.

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","config":true}}
```

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","result":0}}
```

## Starting a print

[Starting a print](07-files-and-print-jobs.md#starting-a-print) defines the two commands: their fields, the checks the Printer makes, the job options, the reply and its errors. [Per-print filament mapping](06-filament.md#per-print-filament-mapping) defines `filament_mapping` and the errors it adds. Both requests can also carry the optional fields `pa_profile_mode` and `external_change_assist`.

### `print.project_file`

Starts one plate of a sliced project, a `.gcode.3mf` in the `gcodes` root.\
Client → Printer · Level 4

The request names the plate in `param` and the archive in `file`, and can carry `filament_mapping` and job options ([`print.project_file`](07-files-and-print-jobs.md#printproject_file)).

**Reply:** plain ack ([Reply](07-files-and-print-jobs.md#reply)).

```json
{"print":{"command":"project_file","sequence_id":"20054","param":"Metadata/plate_2.gcode","file":"Cube.gcode.3mf","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2,"extruder_id":0}]}}
```

```json
{"print":{"command":"project_file","sequence_id":"20054","result":0}}
```

### `print.gcode_file`

Starts a plain `.gcode` in the `gcodes` root.\
Client → Printer · Level 4

The request names the file in `param`, and can carry `filament_mapping` and job options ([`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file)).

**Reply:** plain ack ([Reply](07-files-and-print-jobs.md#reply)).

```json
{"print":{"command":"gcode_file","sequence_id":"20055","param":"benchy.gcode","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2,"extruder_id":0}]}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"20055","result":0}}
```

## Files

[File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) defines these commands. All are Client → Printer and belong to level 4. `files.move`, `files.mkdir` and `files.rmdir` are optional, and `paths`, which names several files in one `files.metadata` or `files.delete`, has a gate of its own ([Summary](#summary)).

| Command | Purpose |
|---|---|
| [`files.space`](07-files-and-print-jobs.md#free-space) | Free space in the `gcodes` root. |
| [`files.list`](07-files-and-print-jobs.md#listing-a-directory) | One directory level, filtered, sorted and a page at a time. |
| [`files.metadata`](07-files-and-print-jobs.md#file-metadata) | Print time, filament and temperatures of a file, or of several files ([Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)). |
| [`files.delete`](07-files-and-print-jobs.md#deleting-and-moving-files) | Delete a file, or several files ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files)). |
| [`files.move`](07-files-and-print-jobs.md#deleting-and-moving-files) | Rename or move a file or a directory. |
| [`files.mkdir`](07-files-and-print-jobs.md#deleting-and-moving-files) | Create a directory. |
| [`files.rmdir`](07-files-and-print-jobs.md#deleting-and-moving-files) | Remove an empty directory. |

A file's bytes travel over HTTP, not in commands: the [download](07-files-and-print-jobs.md#downloading-a-file) of a file or its picture, the read of a [file of the current project](07-files-and-print-jobs.md#files-of-the-current-project) and the [upload](07-files-and-print-jobs.md#uploading-a-file). [`print.project_file`](#printproject_file) or [`print.gcode_file`](#printgcode_file) starts a print of a stored file.

```json
{"files":{"command":"list","sequence_id":"20050","root":"gcodes","path":""}}
```

```json
{"files":{"command":"list","sequence_id":"20050","result":0,"root":"gcodes","path":"","entries":[{"name":"benchy.gcode","path":"benchy.gcode","is_dir":false,"size":1843200,"modified":1794815000.5}],"total":1,"truncated":false}}
```

## Print history

### `info.get_print_history`

Returns the print jobs the Printer keeps, newest first, searched and a page at a time, with totals.\
Client → Printer · Level 4

| Request field | Type | Required | Description |
|---|---|---|---|
| `filter` | string | No | A regular expression that a job's `file_name` must match, with the syntax, the length limit and the matching rules of the `files.list` `filter` ([Listing a directory](07-files-and-print-jobs.md#listing-a-directory)). A job whose `file_name` is `null` matches only an absent or empty filter. Absent or empty: every job. |
| `status` | array of string | No | Only jobs whose `status` is one of these values (below), at most 6 entries. Absent or empty: every status. |
| `since`, `until` | integer | No | Unix seconds, as JSON integers only, not numeric strings: only jobs whose `started_time` is at or after `since` and at or before `until`. Either may be absent. |
| `offset` | integer | No | ≥ 0, as a JSON integer only, not a numeric string. How many matching jobs, newest first, come before the first one the reply carries. Default `0`. |
| `limit` | integer | No | The most jobs to return, 1–50; default 50. A Printer clamps a value outside 1–50 into that range, and uses 50 when the field is absent or not an integer: a wrong `limit` is never an error. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `stats` | object | Yes | Totals over every finished job the Printer keeps and every finished job deleted with [`info.delete_print_history`](#infodelete_print_history), whatever the query, `offset`, `limit` or `truncated` leave out of `jobs`. Jobs that are `printing` or `paused` are not counted. |
| `stats.total_prints` | integer | Yes | `completed` + `cancelled` + `failed` + `interrupted`. |
| `stats.completed`, `stats.cancelled`, `stats.failed`, `stats.interrupted` | integer | Yes | The number of finished jobs with that `status`. |
| `stats.total_print_seconds` | integer | Yes | The sum of the counted jobs' `duration_seconds`, a `null` counting as 0. |
| `stats.success_rate` | number | Yes | `completed` / (`completed` + `failed`), from 0 to 1; `0` when both are 0. |
| `total` | integer | Yes | How many jobs match the query: the length of the whole newest-first list that `offset` counts into. |
| `jobs` | array of object | Yes | The matching jobs that follow the first `offset`, at most `limit` of them, newest first by `started_time`. Jobs with the same `started_time` stand in the same order in every reply. `[]` when there are none. |
| `jobs[].id` | string | Yes | The job's id, 1 to 64 Unicode code points, stable on this Printer and never reused for another job. |
| `jobs[].file_name` | string or null | Yes | The path of the printed file as the Printer stores it, relative to the `gcodes` root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)); `null` when unknown. |
| `jobs[].status` | string | Yes | The state of the job, one of the values below. |
| `jobs[].started_time` | integer | Yes | Unix seconds when the job started. |
| `jobs[].ended_time` | integer or null | Yes | Unix seconds when the job ended, or, for a job the Printer found cut off, for example after a restart, when it found it; `null` while the job is `printing` or `paused`. |
| `jobs[].duration_seconds` | integer or null | Yes | Time spent printing, without pauses; `null` while the job is `printing` or `paused`, and when the Printer recorded no time for the job. |
| `truncated` | boolean | Yes | `true` when matching jobs that follow the last one in `jobs`, within `limit`, were left out to keep the reply within its size limit (below). |

| `status` | Meaning |
|---|---|
| `printing` | The job is running now. |
| `paused` | The job is paused now. |
| `completed` | The job printed to the end. |
| `cancelled` | A person stopped the job. |
| `failed` | The job ended with an error. |
| `interrupted` | The job ended because the firmware or the Printer shut down, restarted or lost its connection, or because of an emergency stop, or the Printer found it cut off, for example after a restart. |

A Printer leaves out a job whose state is none of these six.

`filter`, `status`, `since` and `until` combine: a job matches the query only when it matches each of them that the request carries. A `since` later than `until` matches no job, and an `offset` at or past `total` returns no jobs; neither is an error. A Printer that keeps no jobs answers with `jobs` `[]` and `total` `0`.

The Printer MUST answer from all the history it keeps, as it is when it handles the request, with every query field of the request applied ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)). When a job starts or is deleted between two requests, the next page can therefore repeat or miss a job. The Printer answers also while its firmware is not connected.

The Printer MUST keep the serialized `info` object of the reply within 48 KiB, a tighter limit than the general one ([Size limits](03-message-envelope.md#size-limits)). It ends `jobs` where the next job would take the object past that limit, and sets `truncated`. The same request with `offset` raised by the number of jobs received gives the jobs left out.

**Errors:** the Printer MUST refuse with `-19` a request with a query field it cannot apply: a `filter` that is not a string, is not valid RE2 syntax or is too long; a `status` that is not an array of strings, holds a value other than the six or has too many entries; a `since` or `until` that is not a JSON integer; and an `offset` that is negative or not a JSON integer.

```json
{"info":{"command":"get_print_history","sequence_id":"20093","limit":2}}
```

```json
{"info":{"command":"get_print_history","sequence_id":"20093","result":0,"stats":{"total_prints":12,"completed":9,"cancelled":2,"failed":1,"interrupted":0,"total_print_seconds":151200,"success_rate":0.9},"total":13,"jobs":[{"id":"000014","file_name":"benchy.gcode","status":"printing","started_time":1800000000,"ended_time":null,"duration_seconds":null},{"id":"000013","file_name":"parts/bracket.gcode","status":"completed","started_time":1799990000,"ended_time":1799997300,"duration_seconds":7140}],"truncated":false}}
```

This request asks for the newest of the failed and cancelled jobs whose file names contain `benchy` in any case and that started between the two times. Two jobs match; `stats` still counts every finished job, whatever the query leaves out:

```json
{"info":{"command":"get_print_history","sequence_id":"20099","filter":"(?i)benchy","status":["failed","cancelled"],"since":1790000000,"until":1798000000,"offset":0,"limit":1}}
```

```json
{"info":{"command":"get_print_history","sequence_id":"20099","result":0,"stats":{"total_prints":12,"completed":9,"cancelled":2,"failed":1,"interrupted":0,"total_print_seconds":151200,"success_rate":0.9},"total":2,"jobs":[{"id":"000009","file_name":"benchy_v2.gcode","status":"failed","started_time":1797000000,"ended_time":1797001200,"duration_seconds":1180}],"truncated":false}}
```

### `info.delete_print_history`

Deletes jobs from the print history the Printer keeps, for good.\
Client → Printer · Level 4, gated

**Gate:** the manifest flag `support_print_history_delete` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

A request carries exactly one of three forms: `ids`, a range, or `all`.

| Request field | Type | Required | Description |
|---|---|---|---|
| `ids` | array of string | One of the three forms | 1 to 50 job ids, as `jobs[].id` of [`info.get_print_history`](#infoget_print_history) gives them. |
| `since`, `until` | integer | One of the three forms | A range: Unix seconds, as JSON integers only, inclusive bounds on `started_time`, as in `info.get_print_history`. A range carries at least one of them, and deletes the matching jobs that are not `printing` or `paused`. |
| `all` | boolean | One of the three forms | `true`, the only value accepted, because it deletes every job that is not `printing` or `paused`. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `failed` | array of string | In a failure reply to `ids`, except a refusal of the whole request | The ids not known to be deleted, exactly as sent, in request order. |
| `deleted` | integer | In a reply to a range or `all` with `result` `0` or `-4` | ≥ 0: how many jobs the Printer knows it deleted; `0` when none matched. |

The command reaches the jobs that `info.get_print_history` lists, and no others. The Printer MUST NOT delete a job that is `printing` or `paused`: named in `ids`, it fails with `-19`; a range or `all` leaves it in place, and that is no failure. Deleted jobs stay counted in `stats` ([`info.get_print_history`](#infoget_print_history)).

The Printer replies within the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)), whether or not it has finished, and MUST NOT start a deletion after it replies. A deletion already under way can still complete after the reply.

**By `ids`.**

- The Printer MUST count an id it does not hold as deleted, because the job is already gone; the id of a job that `info.get_print_history` does not list counts as deleted too. An id that is not deleted appears in `failed` as often as it was sent.
- When no id failed, the reply carries only the standard fields, with `result` `0`.
- Otherwise `result` is the result of the first id that failed, and `failed` lists every id not known to be deleted: every id not in `failed` was deleted or was already gone. A failure reply to `ids` without `failed` deleted nothing.
- An id that a storage failure keeps the Printer from deleting fails with `-4`, and `failed` then lists every id not yet deleted.
- When the Printer stops at the reply time, it MUST answer `-4`, or the `result` of an earlier id that failed, with every id it did not finish in `failed`, the id of a deletion it started and cannot confirm included.

**By a range or `all`.** A range with `since` later than `until` matches no job. A storage failure is `-4`, and `deleted` gives how many jobs the Printer deleted before it. When the Printer stops at the reply time, it MUST answer `-4` with `deleted` so far. After a `-4`, more jobs than `deleted` can be gone.

`info.delete_print_history` is an Action ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)): a repeated range or `all` can delete jobs that finished since the first request.

**Errors:** the Printer MUST refuse a request whole with `-19`, deleting nothing and sending no `failed`, when it carries none or more than one of the three forms, an `ids` that is empty, has too many entries or holds an entry that is not a string of the length a job's id has, a `since` or `until` that is not a JSON integer, or an `all` other than `true`.

By `ids`, one of which names a job that is still running:

```json
{"info":{"command":"delete_print_history","sequence_id":"20104","ids":["000013","000012","000014"]}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20104","result":-19,"reason":"not deleted: 000014 (the job is still running)","failed":["000014"]}}
```

By a range:

```json
{"info":{"command":"delete_print_history","sequence_id":"20105","since":1790000000,"until":1798000000}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20105","result":0,"deleted":4}}
```

With `all`:

```json
{"info":{"command":"delete_print_history","sequence_id":"20106","all":true}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20106","result":0,"deleted":6}}
```

## Filament

[Slot editing](06-filament.md#slot-editing) and [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control) define these commands. All are Client → Printer and belong to level 5; the [summary](#summary) gives their gates, if any.

| Command | Purpose |
|---|---|
| [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) | Load a slot into a tool, or unload a tool. |
| [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) | Act on the filament change that runs. |
| [`print.ams_user_setting`](06-filament.md#box-control-and-maintenance-commands) | Set the units' options: reading spool tags at power-on and on insertion, and estimating the filament left. |
| [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | Record the filament in a slot, with optional multicolour fields `cols` and `ctype`. |
| [`print.ams_get_rfid`](06-filament.md#box-control-and-maintenance-commands) | Read the spool tag of a slot again. |
| [`print.auto_stop_ams_dry`](06-filament.md#box-control-and-maintenance-commands) | Stop the drying of every unit. |
| [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) | Start or stop drying one unit. |
| [`print.ams_zone_drying`](06-filament.md#printams_zone_drying--dry-a-unit-zone) | Start or stop drying one zone of a unit. |

```json
{"print":{"command":"ams_control","sequence_id":"20047","param":"resume"}}
```

```json
{"print":{"command":"ams_control","sequence_id":"20047","result":0}}
```

## Camera and AI detection

[Camera control commands](08-camera.md#camera-control-commands) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) define these commands. All are Client → Printer and belong to level 6; the [summary](#summary) gives the gate of each.

| Command | Purpose |
|---|---|
| [`camera.ipcam_record_set`](08-camera.md#camera-control-commands) | Turn the recording of video during prints on or off. |
| [`camera.ipcam_timelapse`](08-camera.md#camera-control-commands) | Turn on or off the timelapse of each print whose start carries no `timelapse` job option. |
| [`camera.ipcam_resolution_set`](08-camera.md#camera-control-commands) | Set the camera resolution. |
| [`camera.ipcam_cap_pic_set`](08-camera.md#camera-control-commands) | Turn on or off the print snapshots sent to a vendor's cloud service. |
| [`camera.ipcam_get_media_info`](08-camera.md#cameraipcam_get_media_info) | Ask whether the timelapse storage has room for a print's video. |
| [`camera.ipcam_delete_oldest_timelapse`](08-camera.md#cameraipcam_delete_oldest_timelapse) | Delete the oldest timelapse videos until a print's video fits. |
| [`xcam.xcam_control_set`](08-camera.md#camera-ai-modules-xcam) | Turn an AI detector on or off, and set the sensitivity of AI print monitoring. |

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","result":0}}
```

## Commands outside the levels

OPCP defines these commands, and no level requires them. Each has a gate, which its entry names. The [Summary](#summary) gives the rule for a Printer that reports a gate, and [Command gating](04-status-reporting.md#command-gating) the answer of one that does not. [Calibration](#calibration) defines the fields that the calibration commands share.

### `print.skip_objects`

Skips objects of the job in progress.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_skip_objects` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

Only a job that was started with [`print.project_file`](#printproject_file) and whose plate has `label_object_enabled` `true` has objects to skip ([Objects of a job](07-files-and-print-jobs.md#objects-of-a-job)).

| Field | Type | Required | Description |
|---|---|---|---|
| `obj_list` | array of integer | Yes | Non-empty list of the objects to skip, each by its `identify_id` in the job's `Metadata/slice_info.config`, which the Printer serves at [`GET /files/project_file`](07-files-and-print-jobs.md#files-of-the-current-project). |

**Reply:** plain ack; status `s_obj` then lists every object the job skips, those of earlier requests included ([Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters)). An id that is already skipped is no error. **Errors:** `-19`, with no object skipped, while no job is in progress ([Print state machine](04-status-reporting.md#print-state-machine)), for a job with no objects to skip, and when `obj_list` names an id the job's plate does not list.

```json
{"print":{"command":"skip_objects","sequence_id":"20031","obj_list":[148,151]}}
```

```json
{"print":{"command":"skip_objects","sequence_id":"20031","result":0}}
```

### `print.select_extruder`

Switches the current tool of a multi-tool Printer.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_tool_select` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | The tool to switch to, ≥ 0 and below the tool count. |

**Reply:** plain ack; status `device.extruder.state` gives the current tool once the switch has ended ([Tool status](04-status-reporting.md#tool-status)). **Errors:** `-19` for an `extruder_index` that names no tool, and for every `extruder_index` on a Printer that has one tool, or more tools than `device.extruder` holds. The Printer MUST also answer `-19` while a job is in progress ([Print state machine](04-status-reporting.md#print-state-machine)), because a job that resumes on another tool is spoiled, and for a tool that it has no way to switch to, rather than acknowledge a switch that did nothing.

```json
{"print":{"command":"select_extruder","sequence_id":"20042","extruder_index":1}}
```

```json
{"print":{"command":"select_extruder","sequence_id":"20042","result":0}}
```

### `print.extrusion_cali`

Starts pressure-advance calibration.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_pa_calibration` `1` or more ([Capability flags](04-status-reporting.md#capability-flags)).

While the run is in progress, the Printer reports it as a calibration run, in `gcode_file` and `print_type` ([Job and progress](04-status-reporting.md#job-and-progress)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | The nozzle diameter the calibration is for, such as `"0.4"`. |
| `mode` | integer | No | Calibration mode. This version defines no values for it. |
| `filaments` | array of object | Yes | One entry per slot to calibrate. An entry's fields are `bed_temp` and `nozzle_temp` (number), the temperatures to calibrate at in °C, and these [shared fields](#calibration): `ams_id`, `slot_id`, `extruder_id`, `nozzle_id`, `nozzle_diameter`, `filament_id`, `setting_id` and `max_volumetric_speed`. |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","nozzle_diameter":"0.4","mode":0,"filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","nozzle_diameter":"0.4","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","result":0}}
```

</details>

### `print.extrusion_cali_get_result`

Fetches the result of the last pressure-advance run.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_pa_calibration` `1` or more ([Capability flags](04-status-reporting.md#capability-flags)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | The nozzle diameter whose results are requested, such as `"0.4"`. |

**Reply:** `nozzle_diameter` and `filaments`, an array with one entry per calibrated slot. An entry's fields are these [shared fields](#calibration): `ams_id`, `slot_id`, `extruder_id`, `nozzle_id`, `filament_id`, `setting_id`, `k_value`, `n_coef` and `confidence`. `filaments` is `[]` when the Printer holds no result for that diameter.

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","result":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","setting_id":"","ams_id":0,"slot_id":2,"k_value":"0.038","n_coef":"0.000","confidence":0}]}}
```

</details>

### `print.extrusion_cali_sel`

Selects an entry of the pressure-advance table for a slot.\
Client → Printer · outside the levels

**Gate:** status `cali_version`, as for every command of the pressure-advance table ([Calibration](#calibration)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `cali_idx` | integer | Yes | The index of the entry to select; `-1` selects none. |
| `ams_id`, `slot_id` | integer | No | The slot the entry is selected for. |
| `filament_id` | string | No | The entry's filament. |
| `nozzle_diameter` | string | No | The entry's nozzle diameter, such as `"0.4"`. |

**Reply:** plain ack; the slot's `cali_idx` in status, when the Printer reports it, then gives the selected entry ([Trays](06-filament.md#trays-amsamstray-and-vir_slot)).

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","ams_id":0,"slot_id":2,"cali_idx":3,"filament_id":"OFDSrzZ8","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","result":0}}
```

</details>

### `print.flowrate_cali`

Starts flow-ratio calibration.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_flow_ratio_calibration` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

While the run is in progress, the Printer reports it as a calibration run, in `gcode_file` and `print_type` ([Job and progress](04-status-reporting.md#job-and-progress)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | The nozzle diameter the calibration is for, such as `"0.4"`. |
| `ams_id`, `slot_id` | integer | No | The slot of the first `filaments` entry, repeated. |
| `filaments` | array of object | Yes | Non-empty, one entry per slot to calibrate. An entry's fields are `bed_temp` and `nozzle_temp` (number), the temperatures to calibrate at in °C, and these [shared fields](#calibration): `ams_id`, `slot_id`, `extruder_id`, `filament_id`, `setting_id`, `def_flow_ratio` and `max_volumetric_speed`. |

**Reply:** plain ack.

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","ams_id":0,"slot_id":2,"nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","def_flow_ratio":"0.980000","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","result":0}}
```

</details>

### `print.flowrate_get_result`

Fetches the result of the last flow-ratio run.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_flow_ratio_calibration` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | The nozzle diameter whose results are requested, such as `"0.4"`. |

**Reply:** `nozzle_diameter` and `filaments`, an array with one entry per calibrated slot. An entry's fields are these [shared fields](#calibration): `ams_id`, `slot_id`, `filament_id`, `setting_id`, `flow_ratio` and `confidence`. `filaments` is `[]` when the Printer holds no result for that diameter.

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","result":0,"nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"filament_id":"OFDSrzZ8","setting_id":"","flow_ratio":"0.975","confidence":0}]}}
```

</details>

### `print.nozzle_rack_move`

Moves a nozzle rack to a position.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_nozzle_rack_control` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `rack_id` | string | Yes | The rack to move, one of the ids in `capabilities.topology.nozzle_racks[]` ([Nozzle racks](06-filament.md#nozzle-racks)). |
| `position` | string | Yes | Where to move the rack: `center`, `a_top` or `b_top`, the positions status `device.nozzle.racks[].position` reports. |

**Reply:** plain ack; status `device.nozzle.racks[].position` and `device.nozzle.racks[].state` report the move ([Nozzle status](04-status-reporting.md#nozzle-status)). **Errors:** `-19`, with the rack left where it is, when the gate is not met, for a `rack_id` that names no rack of the topology, for a `position` other than the three above, and while a job is printing or paused or another rack operation is running ([Print state machine](04-status-reporting.md#print-state-machine)).

```json
{"print":{"command":"nozzle_rack_move","sequence_id":"20203","rack_id":"rack-a","position":"a_top"}}
```

```json
{"print":{"command":"nozzle_rack_move","sequence_id":"20203","result":0}}
```

### `print.nozzle_rack_read`

Asks the Printer to read the nozzles of a rack, or of one rack position.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_nozzle_rack_control` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `rack_id` | string | Yes | The rack to read, one of the ids in `capabilities.topology.nozzle_racks[]`. |
| `position_id` | integer | No | The position to read, one of the ids in `capabilities.topology.nozzle_racks[].positions[]`; absent reads every position of the rack. |

**Reply:** plain ack; status `device.nozzle.reader_state`, `reading_count` and `reading_index` report the read while it runs, and `device.nozzle.info[]` reports the nozzles it found ([Nozzle status](04-status-reporting.md#nozzle-status)). **Errors:** `-19`, with nothing read, when the gate is not met, for a `rack_id` or `position_id` that the topology does not list, and while a job is printing or paused ([Print state machine](04-status-reporting.md#print-state-machine)).

```json
{"print":{"command":"nozzle_rack_read","sequence_id":"20204","rack_id":"rack-a","position_id":1}}
```

```json
{"print":{"command":"nozzle_rack_read","sequence_id":"20204","result":0}}
```

### `print.nozzle_rack_confirm`

Tells the Printer that the user confirms the nozzle information of a rack, or of one rack position.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_nozzle_rack_control` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `rack_id` | string | Yes | The rack whose nozzles are confirmed, one of the ids in `capabilities.topology.nozzle_racks[]`. |
| `position_id` | integer | No | The position whose nozzle is confirmed; absent confirms every position of the rack. |

**Reply:** plain ack; status `device.nozzle.info[]` reports `metadata_reliable` as the Printer then knows it ([Nozzle status](04-status-reporting.md#nozzle-status)). **Errors:** `-19`, with nothing confirmed, when the gate is not met, for a `rack_id` or `position_id` that the topology does not list, and while a job is printing or paused ([Print state machine](04-status-reporting.md#print-state-machine)).

```json
{"print":{"command":"nozzle_rack_confirm","sequence_id":"20205","rack_id":"rack-a","position_id":1}}
```

```json
{"print":{"command":"nozzle_rack_confirm","sequence_id":"20205","result":0}}
```

### `system.set_door_stat`

Sets what the Printer does when its door opens.\
Client → Printer · outside the levels

**Gate:** the manifest flag `support_door_check` `true` ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | integer | Yes | `0` ignore, `1` warn, `2` pause the print. A Printer also accepts a boolean. |

Status can report the door-open setting in `device.settings.door_open_check` ([Device settings](04-status-reporting.md#device-settings)).

**Reply:** plain ack.

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","config":2}}
```

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","result":0}}
```

### `system.ext_cmd`

Carries a command for one of the Printer's extensions.\
Client → Printer · outside the levels

**Gate:** the extension's entry in the manifest's `extensions` ([The `extensions` object](12-versioning.md#the-extensions-object)).

| Field | Type | Required | Description |
|---|---|---|---|
| `extension` | object | Yes | Everything that concerns the extension, as below. |
| `extension.name` | string | Yes | The name of the extension the command is for, as the manifest lists it. |
| `extension.action` | string | Yes | What the extension is to do, one of the actions it defines: lower-case letters `a`–`z`, digits, `_`, `-` and `.`, beginning with a letter or a digit. |
| other fields of `extension` | any | As the extension defines | The parameters of the action. OPCP defines none. |

**Reply:** `result` as for every command, and an `extension` object that repeats the request's `name` and `action`, so that every Client can tell what the reply answers, and carries the fields the extension answers with. **Errors:** `-19`, with nothing done, when the Printer has no extension of that name, when the extension does not have the action, and when `name` or `action` is missing or invalid. An error reply repeats `extension` with `name` and `action` when the request carried both in valid form, and carries no `extension` otherwise.

```json
{"system":{"command":"ext_cmd","sequence_id":"20091","extension":{"name":"acme","action":"purge_nozzle","length_mm":40}}}
```

```json
{"system":{"command":"ext_cmd","sequence_id":"20091","result":0,"extension":{"name":"acme","action":"purge_nozzle","purged_mm":40}}}
```

## Commands outside the protocol

A command that OPCP does not define, in a namespace the Printer knows, is a command the Printer does not implement, and the Printer answers it with `result` `-19` ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)). A command for an extension is not one of them: it goes in [`system.ext_cmd`](#systemext_cmd).
