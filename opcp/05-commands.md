# Command reference

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter is the catalogue of commands: every command the protocol defines, and the commands outside it that a Printer may receive and refuses. A Printer needs it from level 2 on. Find a command in the [summary](#summary) and follow its link. The sections hold the commands of levels 2 to 7 in level order, then the [commands outside the levels](#commands-outside-the-levels) and the [commands outside the protocol](#commands-outside-the-protocol); what else each level needs is in the [Implementation guide](implementation-guide.md). The filament and camera commands are specified in [Filament system](06-filament.md) and [Camera](08-camera.md#camera-control-commands), and the file routes, which are not commands, in [Files and print jobs](07-files-and-print-jobs.md#one-file-api-at-two-addresses); this chapter only summarises them.

## What a Printer must do

1. MUST, for level 2, answer `pushing.pushall` with a full status frame, answer `info.get_version` and `info.get_capabilities`, and publish `print.push_status` ([Session and synchronisation](#session-and-synchronisation)).
2. MUST, for level 3, implement [print control](#print-control), [motion and temperature](#motion-and-temperature), [G-code passthrough](#g-code-passthrough), [fans, lights and speed](#fans-lights-and-speed) and the [error-dialog commands](#error-dialog), and every gated level-3 command, such as a [`print.print_option`](#printprint_option) field, a [`print.set_fan`](#printset_fan) fan or an [update confirm](#upgradeupgrade_confirm--upgradeconsistency_confirm), whose gate signal you report ([Summary](#summary)).
3. MUST, for level 4, implement [`print.gcode_file`](#printgcode_file) and the file routes level 4 requires: space, list, metadata, download, uploads with their commit, and delete ([Files](#files)).
4. MUST, for level 5, implement `print.ams_filament_setting` when you advertise `filament_slots`, the feeder commands you list when you advertise `fms`, and `filament_mapping` on `print.gcode_file` when you advertise `filament_mapping` ([Filament](#filament)).
5. SHOULD, for level 6, implement the `camera.*` command of every camera setting you have and `xcam.xcam_control_set` for your AI detectors ([Camera and AI detection](#camera-and-ai-detection)).
6. MUST, to print through the Cloud, implement [`print.project_file`](#printproject_file).
7. MAY implement the other level-7 commands ([Summary](#summary)).
8. MUST list in `supported_commands` only commands you accept, and SHOULD list every one of them; `pushing.hibernate` and `pushing.awake` are not listed, because only the Cloud sends them and it gates them on the connector capability `hibernate` ([`info.get_capabilities`](#infoget_capabilities), [Capabilities](09-cloud-printer.md#capabilities)).
9. SHOULD, with a `vendor_backend` manifest at `Core`, implement and list `system.get_access_code`, which that Core minimum requires ([`system.get_access_code`](#systemget_access_code)).
10. MUST answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` and `system.get_settings` from current state, never from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).
11. MUST answer every command you do not implement, including a gated command whose gate you do not meet and the commands OPCP does not define, with `errno -19`, and leave it out of `supported_commands` ([Summary](#summary), [Commands outside the levels](#commands-outside-the-levels), [Commands outside the protocol](#commands-outside-the-protocol)).
12. SHOULD treat `print.emergency_stop`, and a `print.gcode_line` script that contains `M112`, as an emergency stop that bypasses queued work and any command rate limit, and never refuse one because a job is running ([`print.emergency_stop`](#printemergency_stop), [`print.gcode_line`](#printgcode_line)).
13. SHOULD report which fans `print.set_fan` sets: the printer-wide ones, `fan_index` `2` and `3`, in `capabilities.fan_indexes`, and whether each tool has a part-cooling fan, `fan_index` `1`, in its topology entry's `part_fan` ([`print.set_fan`](#printset_fan)).
14. SHOULD use `errno -2` and `-4` on `print.set_ctt` and `print.ams_change_filament` only with the meanings the [Error model](03-message-envelope.md#error-model) gives them.
15. MUST, when you set `hibernate` in the connector capability map, honour `pushing.hibernate` and `pushing.awake` on the Cloud channel, whatever band their `sequence_id` is in, and answer them `-19` on the LAN ([`pushing.hibernate` / `pushing.awake`](#pushinghibernate--pushingawake)).
16. MUST, when you advertise `console_stream`, also set `hibernate`, send console lines on the Cloud leg only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, and keep to the size and rate limits of [`event.console.output`](#eventconsoleoutput).
17. MUST, when you implement `print.select_extruder`, refuse it while a job is printing or paused and for a tool you cannot switch to ([`print.select_extruder`](#printselect_extruder)).
18. MUST, when you advertise the connector capability `macros`, answer `info.get_macros` within its count and length limits and 48 KiB, and set `truncated` when you cut anything ([`info.get_macros`](#infoget_macros)).
19. MUST refuse [`print.home`](#printhome), [`print.xyz_ctrl`](#printxyz_ctrl), [`print.set_extrusion_length`](#printset_extrusion_length) and [`print.motors_off`](#printmotors_off) with `errno -19` in the job states their entries name, and report how a homing ends in `home_state`.
20. SHOULD leave the firmware's coordinate modes as they were after a jog, a move to a position or an extrusion, whether it ran or was refused ([`print.xyz_ctrl`](#printxyz_ctrl)).
21. MUST, with more than 15 tools, leave `print.select_extruder` out of `supported_commands`, refuse it for every tool, and refuse with `errno -19` every command that names a tool other than 0 in `extruder_index` or `extruder_id`, and every `filament_mapping` entry whose slot cannot reach tool 0, whether or not it names a tool ([Tool status](04-status-reporting.md#tool-status), [Mapping rules](06-filament.md#mapping-rules)).
22. MUST, when you advertise the connector capability `print_history`, answer `info.get_print_history` from your current history, never from a cached copy, within 48 KiB, and return no job recorded before your current pairing ([`info.get_print_history`](#infoget_print_history)).

## Summary

One row per command, ordered by level and, within a level, by section; the commands outside the levels come last. The command name links to its entry.

| Command | Level | Direction | Schema | Gate |
|---|---|---|---|---|
| [`pushing.pushall`](#pushingpushall) | 2 | S→P | Yes | — |
| [`info.get_version`](#infoget_version) | 2 | S/C→P | Yes | — |
| [`info.get_capabilities`](#infoget_capabilities) | 2 | S/C→P | — | — |
| [`print.push_status`](#printpush_status) | 2 | P→S | Yes | — |
| [`event.client.connected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | Yes | — |
| [`event.client.disconnected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | Yes | — |
| [`event.console.output`](#eventconsoleoutput) | 2 (optional) | P→S/C | Yes | Cloud: connector capabilities `console_stream` and `hibernate`, sent only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate` ([Console stream](09-cloud-printer.md#console-stream)); LAN: — |
| [`print.pause`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.resume`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.stop`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.emergency_stop`](#printemergency_stop) | 3 | S/C→P | Yes | — |
| [`print.clean_print_error`](#printclean_print_error) | 3 | S→P | Yes | status `print_error` > 0, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.idle_ignore`](#printidle_ignore--printignore) | 3 | S→P | Yes | status `print_error` > 0, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.ignore`](#printidle_ignore--printignore) | 3 | S→P | Yes | status `print_error` > 0, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`system.uiop`](#systemuiop) | 3 | S→P | Yes | status `print_error` > 0: sent when the user dismisses the error |
| [`print.buzzer_ctrl`](#printbuzzer_ctrl) | 3 | S→P | Yes | status `print_error` > 0, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.set_bed_temp`](#printset_bed_temp) | 3 | S→P | Yes | — |
| [`print.set_nozzle_temp`](#printset_nozzle_temp) | 3 | S→P | Yes | — |
| [`print.set_ctt`](#printset_ctt) | 3 | S→P | Yes | `support_chamber_temp_edit` `true` or `{min, max}` (manifest or status) |
| [`print.xyz_ctrl`](#printxyz_ctrl) | 3 | S/C→P | Yes | — |
| [`print.home`](#printhome) | 3 | S/C→P | Yes | — |
| [`print.set_extrusion_length`](#printset_extrusion_length) | 3 | S/C→P | Yes | — |
| [`print.motors_off`](#printmotors_off) | 3 | S/C→P | Yes | — |
| [`print.gcode_line`](#printgcode_line) | 3 | S→P | Yes | — |
| [`print.print_speed`](#printprint_speed) | 3 | S→P | Yes | — |
| [`print.print_option`](#printprint_option) | 3 | S→P | Yes | one flag per field (manifest or status): `auto_recovery` `support_auto_recovery_step_loss`, `sound_enable` `support_prompt_sound`, `filament_tangle_detect` `support_filament_tangle_detect`, `auto_switch_filament` `support_filament_backup`; the other fields have no OPCP signal ([`print.print_option`](#printprint_option)) |
| [`print.set_fan`](#printset_fan) | 3 | S/C→P | Yes | per `fan_index`: `1` unless the current tool's `part_fan` in the manifest's `capabilities.topology.tools[]` is `false`; `2` and `3` in the manifest's `capabilities.fan_indexes`, or, without that field, `support_aux_fan` and `support_chamber_fan` (manifest or status) ([`print.set_fan`](#printset_fan)) |
| [`system.ledctrl`](#systemledctrl) | 3 | S→P | Yes | — |
| [`print.calibration`](#printcalibration) | 3 | S→P | Yes | — (each `option` bit has its own flag, [`print.calibration`](#printcalibration)) |
| [`print.extrusion_cali_set`](#printextrusion_cali_set) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_del`](#printextrusion_cali_del) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_get`](#printextrusion_cali_get) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.refresh_nozzle`](#printrefresh_nozzle) | 3 | S→P | Yes | `support_refresh_nozzle` `true` (manifest or status) |
| [`upgrade.upgrade_confirm`](#upgradeupgrade_confirm--upgradeconsistency_confirm) | 3 | S→P | Yes | status `upgrade_state.force_upgrade` `true`, or status `upgrade_state.new_version_state` `1` without `dis_state` ([Firmware and upgrade](#firmware-and-upgrade)) |
| [`upgrade.consistency_confirm`](#upgradeupgrade_confirm--upgradeconsistency_confirm) | 3 | S→P | Yes | status `upgrade_state.consistency_request` `true` |
| [`system.print_cache_set`](#systemprint_cache_set) | 3 | S→P | Yes | status `support_save_remote_print_file_to_storage` `true` ([Capability flags](04-status-reporting.md#capability-flags)) |
| [`print.gcode_file`](#printgcode_file) | 4 | S→P | Yes | `filament_mapping` feature (level 5) for mapped starts |
| [`print.ams_change_filament`](#filament) | 5 | S→P | Yes | `fms` + advertised |
| [`print.ams_control`](#filament) | 5 | S→P | Yes | `fms` + advertised |
| [`print.ams_user_setting`](#filament) | 5 | S→P | Yes | `fms` + advertised |
| [`print.ams_filament_setting`](#filament) | 5 | S→P | Yes | `filament_slots` |
| [`print.ams_get_rfid`](#filament) | 5 | S→P | Yes | `fms` + advertised |
| [`print.auto_stop_ams_dry`](#filament) | 5 | S→P | Yes | `fms` + advertised |
| [`camera.ipcam_record_set`](#camera-and-ai-detection) | 6 | S→P | Yes | status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true` |
| [`camera.ipcam_timelapse`](#camera-and-ai-detection) | 6 | S→P | Yes | — |
| [`camera.ipcam_resolution_set`](#camera-and-ai-detection) | 6 | S→P | Yes | `support_1080dpi` `true` (manifest or status) and more than one status `ipcam.resolution_supported` value |
| [`xcam.xcam_control_set`](#camera-and-ai-detection) | 6 | S→P | Yes | per module (manifest or status): `printing_monitor` `support_ai_monitoring`, `first_layer_inspector` `support_first_layer_inspect`, `buildplate_marker_detector` `support_build_plate_marker_detect` or status `xcam.buildplate_marker_detector`; the other detectors have no OPCP signal |
| [`pushing.hibernate`](#pushinghibernate--pushingawake) | 7 | C→P | Yes | Sent by the Cloud only, to a Printer whose connector capability map sets `hibernate` |
| [`pushing.awake`](#pushinghibernate--pushingawake) | 7 | C→P | Yes | Sent by the Cloud only, to a Printer whose connector capability map sets `hibernate` |
| [`upgrade.start`](#upgradestart) | 7 | S/C→P | Yes | Cloud: only `module: "orcasonar"`, from the owner |
| [`print.project_file`](#printproject_file) | 7 | C→P | Yes | — |
| [`system.get_access_code`](#systemget_access_code) | 7 | C→P | Yes | Cloud: owner or operator role, for the printer-information request |
| [`system.set_update_policy`](#systemset_update_policy) | 7 | C→P | — | — |
| [`system.get_settings`](#systemget_settings) | 7 | C→P | — | — |
| [`info.get_macros`](#infoget_macros) | 7 | C→P | — | connector capability `macros` |
| [`info.get_print_history`](#infoget_print_history) | 7 | S/C→P | — | Cloud: connector capability `print_history`; LAN: listed in `supported_commands` |
| [`print.skip_objects`](#printskip_objects) | — | S→P | Yes | — |
| [`print.back_to_center`](#printback_to_center) | — | S→P | Yes | — |
| [`print.select_extruder`](#printselect_extruder) | — | S/C→P | Yes | Cloud: manifest flag `support_tool_select` `true` |
| [`print.project_prepare`](#printproject_prepare) | — | S→P | Yes | — |
| [`print.extrusion_cali`](#printextrusion_cali) | — | S→P | Yes | — |
| [`print.extrusion_cali_get_result`](#printextrusion_cali_get_result) | — | S→P | Yes | — |
| [`print.extrusion_cali_sel`](#printextrusion_cali_sel) | — | S→P | Yes | — |
| [`print.flowrate_cali`](#printflowrate_cali) | — | S→P | Yes | — |
| [`print.flowrate_get_result`](#printflowrate_get_result) | — | S→P | Yes | — |
| [`system.set_door_stat`](#systemset_door_stat) | — | S→P | Yes | — |
| [`system.bind`](#cloud-and-binding) | — | →P | Yes | — |
| [`system.connect`](#cloud-and-binding) | — | →P | Yes | — |
| [`system.disconnect`](#cloud-and-binding) | — | →P | Yes | — |

The columns:

- **Level**: the implementation level of the [overview](README.md#what-a-printer-has-to-implement) the command belongs to: 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera, 7 Cloud (level 1, Visible, has no commands). A Printer that implements a level answers that level's commands; a command for hardware the Printer does not have (a chamber heater, a light, a buzzer, a calibration routine) it answers with `errno -19`, and it leaves that command out of `supported_commands`. `—` marks the [commands outside the levels](#commands-outside-the-levels): commands the protocol defines that no level requires. This is the only level vocabulary of the specification. The [Implementation guide](implementation-guide.md) lists the same levels with everything else each one needs, and [Profiles and levels](13-conformance.md#profiles-and-levels) maps them onto the manifest's `profile` and `conformance_level`.
- **Direction**: S = Slicer, C = Cloud, P = Printer. `→P` marks a request to the Printer that the schema defines and no client sends.
- **Gate**: the wire signal by which the Printer says it accepts the command, and where it is reported: "manifest" is `capabilities.flags` of the capability manifest and "status" is `push_status`. [Capability flags](04-status-reporting.md#capability-flags) defines each flag.
- **Schema**: whether the message schema defines the command ([Conformance artifacts](13-conformance.md#conformance-artifacts)). `Yes`, it does, so a request can be validated against it. `—`, it does not, and this specification is the command's only definition. A command without a schema definition is checked by hand ([Limits of the artifacts](13-conformance.md#limits-of-the-artifacts)).

Every command routed to the printer firmware can also fail with `-6020` (firmware not connected) or `-4` (firmware rejected or timed out) ([Error model](03-message-envelope.md#error-model)); entries below list only the extra cases. Each entry gives what the command does; its direction and level; the request fields; the reply and any extra errors; and a request and a reply example.

## Session and synchronisation

The Slicer sends `pushing.pushall`, `info.get_version` and `info.get_capabilities` with fixed `sequence_id`s at every connect, and nothing on deselect ([Handshake](02-lan-connection.md#handshake), [Disconnect](02-lan-connection.md#disconnect)). Replies arrive in whatever order the Printer produces them; the Slicer does not wait for one before sending the next.

### `pushing.pushall`

Requests one full status frame.\
Slicer → Printer · Level 2

| Field | Type | Required | Description |
|---|---|---|---|
| `version` | integer | No | Slicer sends `1`. Ignored. |
| `push_target` | integer | No | Slicer sends `1`. Ignored. |

**Reply:** not an ack. The Printer publishes a `print.push_status` frame with `msg: 0` and its **own** `sequence_id`, and the Slicer resets its diff base on it. A Printer MUST NOT serve this from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

```json
{"pushing":{"command":"pushall","sequence_id":"20002","version":1,"push_target":1}}
```

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","mc_percent":0,"print_error":0,"nozzle_temper":24.6,"bed_temper":23.9,"t_utc":1794816000000}}
```

### `pushing.hibernate` / `pushing.awake`

`hibernate` tells the Printer that nobody watches it through the Cloud; `awake` that someone does.\
Cloud → Printer · Level 7 · sent by the Cloud only, to a Printer whose connector capability map sets `hibernate` ([Capabilities](09-cloud-printer.md#capabilities))

No request fields. **Reply:** plain ack. The commands switch the Printer's status reports on the Cloud leg and nothing else; a Printer answers them without involving the firmware. `awake` triggers no snapshot: whoever needs a full frame, the Cloud included, sends [`pushing.pushall`](#pushingpushall). An `awake` that starts the optional console stream is followed by the stream's backlog, and a repeated `awake` gets its reply without one ([Console stream](09-cloud-printer.md#console-stream)).

A Printer that sets `hibernate` honours them on the Cloud channel, whatever band their `sequence_id` is in. On the LAN, and on a Printer without `hibernate`, they are answered `errno -19` `"unsupported command"`, as for a command it does not implement. A client MUST NOT send either of them; the Cloud refuses them from clients ([Status flow](10-cloud-client.md#status-flow)), and that refusal is what keeps a client from silencing the Printer for the other watchers. The Cloud numbers its own in `90000`–`99999`, but the band does not tell the Printer who sent a command, so the Printer checks only that the `sequence_id` is well formed, as for every command. Neither is listed in `supported_commands`: the connector capability `hibernate` tells the Cloud, their only sender, that it may send them. [Hibernation](09-cloud-printer.md#hibernation) gives the Printer's rules.

```json
{"pushing":{"command":"hibernate","sequence_id":"90003"}}
```

```json
{"pushing":{"command":"hibernate","sequence_id":"90003","result":"success","errno":0}}
```

The Cloud's own commands and a relayed command on the Cloud channel:

```mermaid
sequenceDiagram
    participant Cloud
    participant Printer
    participant Slicer
    Note over Cloud: a viewer opens the printer
    Cloud->>Printer: pushing.awake (sequence_id "90001")
    Printer-->>Cloud: pushing.awake ack
    Cloud->>Printer: pushing.pushall (sequence_id "90002")
    Printer-->>Cloud: push_status msg=0
    Cloud-->>Slicer: push_status msg=0
    Slicer->>Cloud: print.pause (sequence_id "20007")
    Cloud->>Printer: print.pause (relayed unchanged)
    Printer-->>Cloud: print.pause ack
    Cloud-->>Slicer: print.pause ack
    Note over Cloud: last viewer leaves
    Cloud->>Printer: pushing.hibernate (sequence_id "90003")
    Printer-->>Cloud: pushing.hibernate ack
```

### `info.get_version`

Reports software and hardware versions.\
Slicer or Cloud → Printer · Level 2

No request fields.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `module` | array of object | Yes | One entry per component. |
| `module[].name` | string | Yes | Component name. `ota` is the main firmware version shown to the user. |
| `module[].sw_ver` | string | Yes | Software version. |
| `module[].sn` | string | Yes, except `ota` and `xm` | Serial number. Without it the Slicer re-requests `get_version` ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| `module[].hw_ver` | string | No | Hardware version. |
| `module[].product_name` | string | No | Display name. |
| `module[].sw_new_ver` / `new_ver` | string | No | Available update. |
| `module[].visible` | boolean | No | Module meant to be shown to the user. |
| `module[].flag` | integer | No | Firmware flags. |

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","result":"success","errno":0,"module":[{"name":"ota","sw_ver":"v0.12.0-450","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"v0.12.0-450","product_name":"stm32f446xx","sn":"SN-EXAMPLE-0001","visible":true}]}}
```

A Printer service that updates itself MAY add a module named `orcasonar` with its own version in `sw_ver` and, while a newer release of it is offered, that release in `sw_new_ver`. A Cloud shows a non-empty `sw_new_ver` as an available update.

### `info.get_capabilities`

Returns the capability manifest, merged into the `info` object.\
Slicer or Cloud → Printer · Level 2

No request fields. The Slicer sends it at every connect and discards the previous answer on disconnect.

**Reply:** the manifest, which carries the keys [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) marks required and SHOULD validate against the manifest schema; that section explains every key.

**Errors:** `-1` when the Printer cannot build the manifest. MUST NOT be served from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":"success","errno":0,"protocol_version":"1.1.0","schema_version":"1.1.0","profile":"vendor_backend","conformance_level":"Core","supported_commands":["info.get_capabilities","info.get_version","print.ams_filament_setting","print.gcode_file","print.gcode_line","print.pause","print.push_status","print.resume","print.set_bed_temp","print.set_nozzle_temp","print.stop","pushing.pushall","system.get_access_code"],"required_status_fields":["command","msg","gcode_state","mc_percent","print_error","nozzle_temper","bed_temper"],"supported_features":{"lan":true,"cloud":false,"diff_updates":true,"fms":false,"filament_slots":true,"filament_mapping":false},"capabilities":{"flags_schema":"orca.capabilities.v1","flags":{"support_send_to_sd":true,"support_ams_humidity":null}}}}
```

### `print.push_status`

The status stream.\
Printer → Slicer · Level 2

A status frame carries `command: "push_status"` and integer `msg`, `0` for a full snapshot or `1` for a diff. [Status reporting](04-status-reporting.md#printpush_status) defines the fields of a report of state; the [`pushing.pushall`](#pushingpushall) reply is an example. The idle keep-alive carries only `command`, `msg` and, optionally, `t_utc` ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)). A Printer MUST reject a status frame inbound with `errno -19`.

### `event.client.connected` / `event.client.disconnected`

Service availability notices on the report topic.\
Printer → Slicer · Level 2, optional

No `command`, no `sequence_id`. The Slicer marks the printer offline on `client.disconnected` and online on any other message.

```json
{"event":{"event":"client.connected"}}
```

### `event.console.output`

The firmware's console lines, streamed while someone watches.\
Printer → Cloud or Slicer · Level 2, optional; on the Cloud leg level 7

No `command`, no `sequence_id`, no `result`: the Cloud relays it to every watching client like any other event ([Topics](09-cloud-printer.md#topics)). A Printer advertises it with the manifest's `supported_features.console_stream` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)) and, to the Cloud, with `console_stream` in its capability map, beside `hibernate`, without which the Cloud never sends the `pushing.awake` that starts the stream ([Capabilities](09-cloud-printer.md#capabilities)).

| Field | Type | Required | Description |
|---|---|---|---|
| `event` | string | Yes | `"console.output"`. |
| `run` | string | Yes | 1 to 64 characters naming one run of the Printer's service. Every message of a run carries the same value; a restart of the service starts a run with a new value. |
| `lines` | array of object | Yes | 1 to 50 lines, in increasing `n`. |
| `lines[].n` | integer | Yes | Line number, at least `1`. The Printer counts from `1` when a run starts and adds 1 for every line it records. A gap in `n` within a run means lines were dropped. A backlog resends lines with their `n` and `t` unchanged. |
| `lines[].t` | integer | Yes | When the Printer received the line, in milliseconds since the Unix epoch ([Timestamps](03-message-envelope.md#timestamps)). |
| `lines[].text` | string | Yes | One line without a line break, at most 512 characters; the Printer cuts a longer line. Like [`print.gcode_line`](#printgcode_line) `output`, it MUST NOT contain an absolute path on the Printer's host; cutting the path to its base name meets the rule. |
| `lines[].level` | string | No | `"error"` when the firmware marks the line as an error (Klipper `!!`, Marlin `Error:`), `"info"` for other output. Absent means not classified. |

The lines are everything the firmware writes to its console, in answer to any client or on its own: replies, errors, informational lines and macro output. They are not the commands that clients sent. A Printer MUST NOT filter lines by content; it drops lines only under these limits:

- A message MUST carry 1 to 50 lines and MUST NOT exceed 8 KiB.
- A Printer SHOULD send a batch 1 s after the last new line or 2 s after the first line of the batch, whichever comes first, and at once when the batch reaches 50 lines or 8 KiB.
- A Printer MUST NOT send more than 10 `console.output` in any 10 s window, backlog included. Over that rate it MUST drop the oldest unsent lines and MUST NOT renumber the rest, so the gap in `n` shows the loss. On the Cloud leg every message also counts toward the session's inbound budget ([MQTT session rules](09-cloud-printer.md#mqtt-session-rules)).

A Printer SHOULD publish it at QoS 0.

On the Cloud leg a Printer sends it only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, starting with a backlog of recent lines ([Console stream](09-cloud-printer.md#console-stream)). On the LAN a Printer MAY publish it on the report topic under the same limits. Like any message, it tells a client the Printer is alive ([How status is delivered](04-status-reporting.md#how-status-is-delivered)).

```json
{"event":{"event":"console.output","run":"b7e2c41f","lines":[{"n":1042,"t":1794816000120,"text":"// Run Current: 0.90A Hold Current: 0.90A"},{"n":1043,"t":1794816000480,"text":"!! No trigger on x after full movement","level":"error"}]}}
```

## Print control

### `print.pause` / `print.resume` / `print.stop`

Pause, resume or cancel the current job.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | No | `""`, or `"reserve"` when sent to handle a device error. |
| `err` | string | No | Device error code as a decimal string (`"50348044"` for `0300400C`) when sent to handle a device error (`resume`, `stop`). |
| `job_id` | string | No | Status `job_id`, or `""` when status carried none ([Job and progress](04-status-reporting.md#job-and-progress)); sent with `resume` and `stop` to handle a device error. Ignored. |

**Reply:** plain ack once the firmware accepted the action, or an ack with `"running": true` when the firmware has not finished it within the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the status effects and the rule for a command with nothing to act on.

```json
{"print":{"command":"stop","sequence_id":"20021","param":"","job_id":"1186"}}
```

```json
{"print":{"command":"stop","sequence_id":"20021","result":"success","errno":0}}
```

### `print.emergency_stop`

Stops the printer at once.\
Slicer or Cloud → Printer · Level 3

No request fields. The Printer stops the firmware immediately, ahead of queued commands and of any script that runs, and past any command rate limit ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)); it MAY bound emergency stops separately, and so MAY the Cloud's relay ([Rate limiting and storm protection](11-security.md#rate-limiting-and-storm-protection)). The Cloud legs' own frame and packet budgets still apply ([printer side](09-cloud-printer.md#mqtt-session-rules), [client side](10-cloud-client.md#mqtt-session-rules)). A running job never makes it refuse.

**Reply:** plain ack once the stop is issued. **Errors:** `-6020` while the firmware is not connected.

A client sends `M112` through [`print.gcode_line`](#printgcode_line) instead when it cannot rely on this command: the Printer's `supported_commands` does not list it, the client has no manifest, or no success reply arrives within 2 s. An `M112` after a stop that did run changes nothing.

```json
{"print":{"command":"emergency_stop","sequence_id":"20022"}}
```

```json
{"print":{"command":"emergency_stop","sequence_id":"20022","result":"success","errno":0}}
```

An emergency stop while a script waits for heat:

```mermaid
sequenceDiagram
    participant Cloud
    participant Printer
    participant Firmware
    Cloud->>Printer: gcode_line "M109 S220" (1000004711)
    Printer->>Firmware: M109 S220 (waits for heat)
    Cloud->>Printer: emergency_stop (1000004712)
    Note over Printer: emergency_stop bypasses queued G-code
    Printer->>Firmware: emergency stop
    Printer-->>Cloud: 1000004712 result "success"
    Note over Printer,Firmware: the interrupted script (1000004711) ends with a firmware-dependent reply
```

## Error dialog

The commands a client sends to handle a fault the Printer reports in `print_error`. A client sends `system.uiop` when its user dismisses the error, and the others only for a code whose meaning and actions it knows ([Errors](04-status-reporting.md#errors)), so a Printer that uses codes of its own typically receives only `system.uiop`.

### `print.clean_print_error`

Clears the current print error after the user dismisses it.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `subtask_id` | string | No | Job the error belongs to. |
| `print_error` | integer | No | The error being cleared (status `print_error`). |

**Reply:** plain ack.

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","subtask_id":"1186","print_error":50348044}}
```

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","result":"success","errno":0}}
```

### `print.idle_ignore` / `print.ignore`

Dismiss a device error while idle (`idle_ignore`) or during a job (`ignore`).\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `err` | string | Yes | Device error code as a decimal string (`"50348044"` for `0300400C`). |
| `type` | integer | Yes for `idle_ignore` | Dialog type; the Slicer always sends `0` ("do not remind me again"). |
| `param` | string | No (`ignore`) | Slicer sends `"reserve"`. |
| `job_id` | string | No (`ignore`) | Status `job_id`, or `""` when status carried none. Ignored. |

**Reply:** plain ack.

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","err":"50348044","type":0}}
```

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","result":"success","errno":0}}
```

### `system.uiop`

Closes a dialog on the printer's screen.\
Slicer → Printer · Level 3

A client sends it when its user dismisses the error, and together with `print.clean_print_error`.

| Field | Type | Required | Description |
|---|---|---|---|
| `name` | string | Yes | Dialog name; Slicer sends `"print_error"`. |
| `action` | string | Yes | Slicer sends `"close"`. |
| `source` | integer | Yes | `1` = Slicer. |
| `type` | string | Yes | Slicer sends `"dialog"`. |
| `err` | string | Yes | Error code, 8 hex digits. |

**Reply:** plain ack.

```json
{"system":{"command":"uiop","sequence_id":"20034","name":"print_error","action":"close","source":1,"type":"dialog","err":"0300400C"}}
```

```json
{"system":{"command":"uiop","sequence_id":"20034","result":"success","errno":0}}
```

### `print.buzzer_ctrl`

Silences (or sounds) the buzzer.\
Slicer → Printer · Level 3

The Slicer sends only the silence form, `{mode: 0}`, from an error dialog.

| Field | Type | Required | Description |
|---|---|---|---|
| `ctrl` | string | No | `"start"` or `"stop"`. Absent means `"stop"`. |
| `mode` | integer | No | Slicer sends `0`. |

**Reply:** plain ack. **Errors:** `-19` when the Printer has no buzzer.

```json
{"print":{"command":"buzzer_ctrl","sequence_id":"20035","mode":0}}
```

```json
{"print":{"command":"buzzer_ctrl","sequence_id":"20035","result":"success","errno":0}}
```

## Motion and temperature

### `print.set_bed_temp`

Sets the bed target.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `temp` | number | Yes | Target in °C; `0` turns the heater off. |

**Reply:** plain ack.

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","temp":60}}
```

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":"success","errno":0}}
```

### `print.set_nozzle_temp`

Sets a nozzle target.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `target_temp` | number | Yes | Target in °C (alias `temp`). |
| `extruder_index` | integer | No | Tool index, ≥ 0; `0` on single-tool printers. Absent means the tool that is current when the Printer runs the command, as for an `M104` that names no tool, so a client that controls only the current tool need not track which one it is; on a Printer with more than 15 tools it means tool 0. The Slicer always sends it. |

**Reply:** plain ack. **Errors:** `-19`, on a Printer with more than 15 tools, for an `extruder_index` other than 0 ([Tool status](04-status-reporting.md#tool-status)).

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","extruder_index":0,"target_temp":215}}
```

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","result":"success","errno":0}}
```

### `print.set_ctt`

Sets the chamber target.\
Slicer → Printer · Level 3, gated

Sent to a Printer that reports `support_chamber_temp_edit`.

| Field | Type | Required | Description |
|---|---|---|---|
| `ctt_val` | number | Yes | Chamber target in °C (aliases `ctt`, `temp`). |

**Reply:** plain ack. **Errors:** `-2` and `-4` carry the meanings the [error model](03-message-envelope.md#error-model) gives them; a firmware failure is `-1`.

```json
{"print":{"command":"set_ctt","sequence_id":"20040","ctt_val":45}}
```

```json
{"print":{"command":"set_ctt","sequence_id":"20040","result":"success","errno":0}}
```

### `print.xyz_ctrl`

Jogs one axis by a relative distance, or moves it to a position.\
Slicer or Cloud → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axis` | string | Yes | `"X"`, `"Y"` or `"Z"`. |
| `dir` | integer | For a jog | `1` (towards the positive end of the axis) or `-1`: the sign of the requested move. Apply as given. Left out with `position`. |
| `distance` | number | For a jog | Millimetres, > 0. Left out with `position`. |
| `mode` | integer | No | Step class of a jog (`0` small, `1` large). |
| `position` | number | For a move to a position | Millimetres, in the coordinates the printer's G-code moves use, offsets included, not machine coordinates. |

A request carries either `dir` and `distance`, a jog, or `position`, a move to a position. With `position`, the Printer moves at the speed it uses for a jog. Extruding is [`print.set_extrusion_length`](#printset_extrusion_length).

While a job is paused, both forms are accepted: the head is the user's to move, by a step or to a point, and either form can cross the part, so a Printer cannot tell a safe move from an unsafe one.

**Reply:** plain ack. **Errors:** `-19` for a request with both forms or neither, for another axis, an invalid `dir` or `distance`, an axis that is not homed, while a job is printing, and for a move the Printer can tell is past the axis's range before moving; `-4` when the firmware refuses the move.

A Printer SHOULD leave the firmware's coordinate modes as they were after a jog or a move to a position, whether the move ran or was refused.

Before it moves an X, Y or Z axis, the Slicer asks its user to home that axis if `homed_axes` reports it as not homed, and homes it with [`print.home`](#printhome) ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","axis":"Z","dir":-1,"distance":10}}
```

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","result":"success","errno":0}}
```

A move to a position:

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20048","axis":"Z","position":20}}
```

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20048","result":"success","errno":0}}
```

### `print.home`

Homes axes.\
Slicer or Cloud → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axes` | string | No | The axes to home, as the letters `x`, `y` and `z` in any case. Absent or `""` homes all three. |

Homing a running job's axes would move the head mid-layer, so a Printer refuses `print.home` while a job is preparing or printing. While a job is paused, horizontal motion is the user's call, as for a jog: homing X or Y re-finds the carriage or the bed after a skipped step or a hand on the head. Homing Z can move the nozzle toward the part, and it resets the vertical reference the resume depends on, so a Printer refuses it while a job is paused. Where a paused X or Y homing travels across the part, it does so at or above the nozzle's height when homing starts, as a jog would; that height may be one the user jogged to while paused, which is the user's call, as the jog was. A Printer accepts a homing while a job is paused only where homing those axes never lowers the nozzle, though it may lift it away from the part, and it keeps the paused job's saved position for its resume. A Printer that cannot hold its homing for those axes to that refuses it.

**Reply:** after the axes are homed, or an ack with `"running": true` when homing outlasts the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). **Errors:** `-19` while a job is preparing or printing (`gcode_state` `PREPARE`, `SLICING` or `RUNNING`); while it is paused (`PAUSE`) for `axes` that include `z`, or for a homing the Printer cannot hold to the rule above; for a letter other than `x`, `y` or `z`; and while another `print.home` runs.

As for the other commands that may reply `running`, a sender learns how homing ends from status. The status field `home_state` is `"homing"` from acceptance until homing ends, then `"idle"`, or `"failed"` until the next `print.home`; `homed_axes` then reports the homed axes ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)). The Printer follows the homing after its `running` ack until the firmware reports the result, and reports `"failed"` when the firmware disconnects or restarts during homing.

```json
{"print":{"command":"home","sequence_id":"20039","axes":"xyz"}}
```

```json
{"print":{"command":"home","sequence_id":"20039","result":"success","errno":0}}
```

### `print.set_extrusion_length`

Extrudes or retracts on the current tool.\
Slicer or Cloud → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | The tool, ≥ 0. It must be the current tool when the extrusion runs. |
| `length` | number | Yes | Millimetres of filament; negative retracts. |
| `speed` | number | No | Millimetres per second, > 0. Absent, the Printer uses its own extrusion speed. |

The tool index guards against a stale screen: a client names the tool it shows, and the Printer refuses when that is not the tool the extrusion would run on. A Printer SHOULD leave the firmware's coordinate modes as they were after an extrusion, whether it ran or was refused.

**Reply:** plain ack. **Errors:** `-19` when the named tool is not the current one as the extrusion would run, while a job is printing, for an extrusion the Printer can tell the firmware would refuse (a cold nozzle, a length past the extruder's limit), and, on a Printer with more than 15 tools, for an `extruder_index` other than 0 ([Tool status](04-status-reporting.md#tool-status)); `-4` when the firmware refuses it.

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","extruder_index":1,"length":10,"speed":5}}
```

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","result":"success","errno":0}}
```

### `print.motors_off`

Turns the stepper motors off.\
Slicer or Cloud → Printer · Level 3

No request fields. Afterwards `homed_axes` reports no axis homed ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

**Reply:** plain ack. **Errors:** `-19` while a job is printing or paused, because a paused job could not then resume at its place.

```json
{"print":{"command":"motors_off","sequence_id":"20041"}}
```

```json
{"print":{"command":"motors_off","sequence_id":"20041","result":"success","errno":0}}
```

## G-code passthrough

### `print.gcode_line`

Runs raw G-code: a console passthrough.\
Slicer → Printer · Level 3

The Printer passes a client's script to the firmware unchanged. OPCP gives no particular line a meaning except `M112`, and a client sends every standard control as its own command, not as a line.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | One or more G-code lines separated by `\n`; the Slicer terminates each with `\n`. Alias `gcode`. |

A script that contains an `M112` line (optionally `N`-numbered, `;` comments stripped) is an emergency stop: the Printer SHOULD stop the firmware immediately, ahead of queued commands and of the rest of the script, and past any command rate limit; it MAY bound emergency stops separately ([Rate limiting and storm protection](11-security.md#rate-limiting-and-storm-protection)). A client sends an emergency stop as [`print.emergency_stop`](#printemergency_stop), and as `M112` only when it cannot rely on that command; `M112` keeps its meaning for a user who types it in a console too.

**Reply:** after the firmware finished the script, or an ack with `"running": true` when a script such as a long heat-and-wait is still running at the end of the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)).

| Field | Type | Required | Description |
|---|---|---|---|
| `output` | array of strings | No | In a success reply (also a `running` ack): the console lines the firmware printed while the script ran, oldest first, such as `M105`'s temperatures or Klipper's `// Unknown command:"FOO"`. `[]` when it printed nothing; absent when the Printer does not report output. Lines another client's script printed in the same window MAY be included. A failure keeps the firmware's error in `reason` and need not carry `output`. Like `reason`, a line MUST NOT contain an absolute path on the Printer's host. |
| `output_truncated` | boolean | No | `true` when the Printer dropped lines to keep the reply small. |

```json
{"print":{"command":"gcode_line","sequence_id":"20011","param":"M105\n"}}
```

```json
{"print":{"command":"gcode_line","sequence_id":"20011","result":"success","errno":0,"output":["T:25.0 /0.0 B:25.1 /0.0"]}}
```

`output` is for a client to show the user, as a console does. A Printer that advertises `console_stream`, and with it `hibernate`, also sends these lines in [`event.console.output`](#eventconsoleoutput); the reply and its `output` stay as they are.

## Fans, lights and speed

### `print.print_speed`

Sets the speed level.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | `"1"` silent, `"2"` standard, `"3"` sport, `"4"` ludicrous. |

The speed factor each level selects is the Printer's choice, for example 50, 100, 124 and 166 %. The Printer reports the level in `spd_lvl` and the factor in `spd_mag`.

**Reply:** plain ack.

```json
{"print":{"command":"print_speed","sequence_id":"20044","param":"3"}}
```

```json
{"print":{"command":"print_speed","sequence_id":"20044","result":"success","errno":0}}
```

### `print.print_option`

Sets printer options.\
Slicer → Printer · Level 3, gated

Each request carries one or more of the fields below; at least one is required. The Slicer sends one option per request.

| Field | Type | Required | Description |
|---|---|---|---|
| `option` | integer | No | Bit field; bit 0 is auto-recovery and accompanies `auto_recovery`. |
| `auto_recovery` | boolean | No | Recover from step loss. |
| `sound_enable` | boolean | No | Prompt sounds. |
| `nozzle_blob_detect` | boolean | No | Nozzle blob detection. |
| `filament_tangle_detect` | boolean | No | Tangle detection. |
| `auto_switch_filament` | boolean | No | Feeder auto-refill. |
| `air_print_detect` | boolean | No | Air-printing detection. |
| `air_purification` | integer | No | Air purification at print end: `0` off, `1` inside, `2` outside. |
| `nozzle_blob_detect_v2` | integer | No | Smart blob detection: `0` off, `1` on, `2` auto. |
| `fan_speed` | integer | No | Part fan, 0–255. |
| `aux_fan_speed` | integer | No | Auxiliary fan, 0–255. |
| `chamber_fan_speed` | integer | No | Chamber fan, 0–255. |

**Reply:** plain ack. **Errors:** `-19` no known option, wrong type, out-of-range fan value, or the fan cannot be controlled.

The signal by which a Printer says it accepts each field:

| Field | Signal |
|---|---|
| `auto_recovery` (with `option` bit 0) | `support_auto_recovery_step_loss` `true` (manifest or status) |
| `sound_enable` | `support_prompt_sound` `true` (manifest or status) |
| `filament_tangle_detect` | `support_filament_tangle_detect` `true` (manifest or status) |
| `auto_switch_filament` | `support_filament_backup` `true` (manifest or status) |
| the other fields | — |

A Printer reports the setting in effect of the six boolean options in `print_options` ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)). No status field reports `air_purification` or `nozzle_blob_detect_v2`.

```json
{"print":{"command":"print_option","sequence_id":"20045","sound_enable":false}}
```

```json
{"print":{"command":"print_option","sequence_id":"20045","result":"success","errno":0}}
```

### `print.set_fan`

Sets the speed of one fan.\
Slicer → Printer · Level 3, gated

Each `fan_index` names a fixed fan:

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_index` | integer | Yes | `1` the active tool's part-cooling fan, `2` the auxiliary fan, `3` the chamber fan. |
| `speed` | integer | Yes | Percent, `0` to `100`. The Printer rounds it to the steps its fan supports. |

Two manifest fields say which fans a Printer has. `capabilities.fan_indexes` lists the printer-wide indexes it accepts, `2` and `3`: `[]` means neither, and without the field a client goes by `support_aux_fan` and `support_chamber_fan` ([Capability flags](04-status-reporting.md#capability-flags)). Each tool's `part_fan` in `capabilities.topology.tools[]` says whether that tool has a part-cooling fan, and absent means unknown, so a client offers `fan_index` `1` unless the current tool's `part_fan` is `false`. Like the rest of the manifest, these fields hold for the connection: a fan the owner remaps shows after the client reconnects, and until then a removed fan answers `-19`.

**Reply:** plain ack. **Errors:** `-19` for a fan the Printer does not have or cannot set, such as `1` while the active tool has no part-cooling fan, or a `speed` out of range.

```json
{"print":{"command":"set_fan","sequence_id":"20049","fan_index":2,"speed":60}}
```

```json
{"print":{"command":"set_fan","sequence_id":"20049","result":"success","errno":0}}
```

### `system.ledctrl`

Switches a light.\
Slicer → Printer · Level 3

The Printer reports its lights in status `lights_report` ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)). A client may switch several lights at once with one request per node, for example `chamber_light` and `chamber_light2` together. A Printer with one light answers the request for the other node `-19`, and a Printer without a light answers every node `-19`.

| Field | Type | Required | Description |
|---|---|---|---|
| `led_node` | string | Yes | `"chamber_light"`, `"chamber_light2"`, `"toolhead_light"` or `"work_light"`. |
| `led_mode` | string | Yes | `"on"`, `"off"` or `"flashing"`. |
| `led_on_time` | integer | No | Flash on-time, ms (Slicer: 500). |
| `led_off_time` | integer | No | Flash off-time, ms (Slicer: 500). |
| `loop_times` | integer | No | Flash cycles (Slicer: 1). |
| `interval_time` | integer | No | Pause between cycles, ms (Slicer: 1000). |

The light nodes:

| `led_node` | Light |
|---|---|
| `chamber_light` | The main light of the build space. |
| `chamber_light2` | A second chamber light. |
| `toolhead_light` | The light on the toolhead. On a Printer with several tools it is the active tool's light, and its on/off state carries across a tool change: with the light on, the Printer switches on the light of the tool that becomes active and leaves the docked tool's light as it is. |
| `work_light` | The work light of Bambu printers. A Printer without such a light answers it `-19`. |

**Reply:** plain ack. **Errors:** `-19` (`"no light on <node>"`) for an unknown `led_node` or a node with no light on this Printer, such as `work_light` on a Printer without a work light, or `toolhead_light` while the active tool has none; `-1` (`"lights not ready"`) while the Printer cannot yet tell which light is which, for example before it has read its firmware's configuration, so retry later; `-4` with the firmware's message when the firmware fails the switch.

```json
{"system":{"command":"ledctrl","sequence_id":"20046","led_node":"chamber_light","led_mode":"on","led_on_time":500,"led_off_time":500,"loop_times":1,"interval_time":1000}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"20046","result":"success","errno":0}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"2000004720","led_node":"toolhead_light","led_mode":"off"}}
```

```json
{"system":{"command":"ledctrl","sequence_id":"2000004720","result":"fail","errno":-19,"reason":"no light on toolhead_light"}}
```

## Calibration

The printer's built-in calibration routines ([`print.calibration`](#printcalibration)), pressure-advance calibration (`extrusion_cali*`), flow-ratio calibration (`flowrate_*`), and the nozzle re-read after a nozzle change ([`print.refresh_nozzle`](#printrefresh_nozzle)). All are Slicer → Printer. `print.calibration`, `print.extrusion_cali_set`, `print.extrusion_cali_del`, `print.extrusion_cali_get` and `print.refresh_nozzle` are level 3; the other five are outside the levels and are specified in [Commands outside the levels](#commands-outside-the-levels).

The status field `cali_version`, an integer at the top level of `push_status` that a Printer changes whenever its pressure-advance table changes, says the Printer keeps a table. With `cali_version` ≥ 0 a client may read the table with `print.extrusion_cali_get`, edit it with `print.extrusion_cali_set` and `print.extrusion_cali_del`, and store a manual result with `print.extrusion_cali_set`, and it reads the table again (with `filament_id` `""`) whenever `cali_version` changes. A Printer that omits `cali_version` receives none of the three. `cali_idx` is the index of an entry in the Printer's table, which the Printer assigns (`-1` asks for a new entry); `confidence` in a result is `0` for a usable result and any other value for a failed calibration; `nozzle_id` is an opaque nozzle label that a client sends back as it received it. Nozzle diameters and coefficients are strings ([value conventions](03-message-envelope.md#value-conventions)).

A request or a reply that names a slot names it by `ams_id` and `slot_id`, in every entry ([Slot identity](06-filament.md#slot-identity)); a Printer ignores `tray_id` wherever a request carries it. Beside the pair, `extruder_id`, and `nozzle_id` where an entry carries it, say on which tool a calibration runs or for which tool and nozzle its result is stored: for a slot that reaches more than one tool, the entry's `extruder_id` decides. On a Printer with more than 15 tools, an `extruder_id` other than 0 is refused with `-19` ([Tool status](04-status-reporting.md#tool-status)).

Each entry's request fields, reply and examples are in a collapsed block.

### `print.calibration`

Runs the printer's built-in calibration routines.\
Slicer → Printer · Level 3, gated

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `option` | integer | Yes | Bit mask, ≥ 0: bit 0 lidar/camera, bit 1 bed levelling, bit 2 vibration compensation, bit 3 motor noise, bit 4 nozzle offset, bit 5 high-temperature heatbed calibration, bit 6 nozzle-clumping detection position. |

**Reply:** plain ack.

A Printer runs the steps whose bits are set and ignores bits it does not implement. The signal of each step:

| Bit | Step | Signal |
|---|---|---|
| 0 | Lidar or camera calibration | `support_ai_monitoring` and `support_lidar_calibration` `true` (manifest or status) |
| 1 | Bed levelling | `support_bed_leveling` non-zero (manifest or status) |
| 2 | Vibration compensation | — |
| 3 | Motor noise cancellation | `support_motor_noise_cali` `true` (manifest or status) |
| 4 | Nozzle offset calibration | status `support_nozzle_offset_calibration` `true` |
| 5 | High-temperature heatbed calibration | status `support_high_tempbed_calibration` `true` |
| 6 | Nozzle-clumping detection position | status `support_clump_position_calibration` `true` |

The Slicer follows the run through `gcode_file` (a name containing `auto_cali_for_user` marks the built-in calibration, [Job and progress](04-status-reporting.md#job-and-progress)) and `stg` / `stg_cur`.

```json
{"print":{"command":"calibration","sequence_id":"20036","option":6}}
```

```json
{"print":{"command":"calibration","sequence_id":"20036","result":"success","errno":0}}
```

</details>

### `print.extrusion_cali_set`

Stores pressure-advance values.\
Slicer → Printer · Level 3, gated

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `filaments` | array of object | Yes | Per entry: `ams_id`, `slot_id`, `cali_idx`, `extruder_id`, `nozzle_id`, `nozzle_diameter`, `filament_id`, `setting_id`, `name`, `k_value` (string), `n_coef` (string). |

The older single-slot form sends `ams_id`, `slot_id`, `k_value` (number) and `n_coef` (number) at the top level.

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"filament_id":"OFDSrzZ8","setting_id":"","name":"PLA 0.4","k_value":"0.040000","n_coef":"0.0","cali_idx":-1}]}}
```

```json
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","result":"success","errno":0}}
```

</details>

### `print.extrusion_cali_del`

Deletes a stored entry.\
Slicer → Printer · Level 3, gated

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_id` | string | Yes | Filament id. |
| `cali_idx` | integer | Yes | Entry index. |
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `extruder_id` / `nozzle_id` | integer / string | No | Multi-tool addressing. |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_del","sequence_id":"20062","filament_id":"OFDSrzZ8","cali_idx":3,"nozzle_diameter":"0.4","extruder_id":0,"nozzle_id":"HS00-0.4"}}
```

```json
{"print":{"command":"extrusion_cali_del","sequence_id":"20062","result":"success","errno":0}}
```

</details>

### `print.extrusion_cali_get`

Lists stored entries for a filament.\
Slicer → Printer · Level 3, gated

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `filament_id` | string | Yes | Filament id. |
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `extruder_id` / `nozzle_id` | integer / string | No | Multi-tool addressing. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | Reply data with the request's value; the Slicer reads it for every entry. |
| `filaments` | array of object | Yes | Entries: `filament_id`, `name`, `cali_idx`, `k_value`, `n_coef` (string or number), optional `setting_id`, `extruder_id`, `nozzle_id`. |

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20063","filament_id":"OFDSrzZ8","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_get","sequence_id":"20063","result":"success","errno":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","name":"PLA 0.4","cali_idx":3,"k_value":"0.040","n_coef":"0.000"}]}}
```

</details>

### `print.refresh_nozzle`

Re-reads nozzle information after a nozzle change.\
Slicer → Printer · Level 3, gated

Offered when the printer reports `support_refresh_nozzle`.

<details>
<summary>Request, reply and examples</summary>

No request fields. **Reply:** plain ack.

```json
{"print":{"command":"refresh_nozzle","sequence_id":"20068"}}
```

```json
{"print":{"command":"refresh_nozzle","sequence_id":"20068","result":"success","errno":0}}
```

</details>

## Firmware and upgrade

On the LAN a Slicer sends no firmware image or URL. The Printer finds and fetches its own update, offers it in status, and starts it on `upgrade.upgrade_confirm`. The sequence, as far as version 1.1 defines it ([Firmware update state](04-status-reporting.md#firmware-update-state) gives the fields):

1. The Printer learns of a new version by its own means and reports it in `upgrade_state`: `new_version_state` `1`, no `dis_state`, a `status` that is neither in progress nor finished (for example `"IDLE"`), and `new_ver_list` with `{"name": "ota", "cur_ver": …, "new_ver": …}`, so that the version reads `cur_ver->new_ver`. A client can then offer the update.
2. When the user agrees, a client sends `upgrade.upgrade_confirm` `{"src_id": 1}`.
3. The Printer acks and reports `status` `DOWNLOADING`, then `FLASHING`, with `progress` as a decimal string. While `status` is an in-progress value the Slicer refuses to send a print; the Printer SHOULD refuse a print start meanwhile with `-19`.
4. It reports the outcome: `UPGRADE_SUCCESS`, or `UPGRADE_FAIL`, which it SHOULD use for every failure: a client may show any other finished value as a success. Once the new firmware runs, it clears `new_version_state` and `new_ver_list` and reports a `status` that is neither in progress nor finished.
5. It reports the new `sw_ver` in `info.get_version`. The Slicer asks again at its next connection, when `online.version` changes and when `dis_state` becomes 3, so a Printer that keeps the LAN session through the update SHOULD change `online.version`.

A mandatory update sets `force_upgrade` `true`, and a firmware-consistency repair sets `consistency_request` `true`. Either tells a client to send no print and to ask its user to update now; on the user's yes it sends `upgrade.upgrade_confirm` or `upgrade.consistency_confirm`, and the sequence then continues at step 3.

Version 1.1 leaves undefined how the Printer finds, fetches and verifies an update, how a single module or accessory is offered, rollback, and a vendor-neutral update through the Cloud, which relays only `upgrade.start` with `module: "orcasonar"` ([`upgrade.start`](#upgradestart)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Printer-->>Slicer: push_status upgrade_state {new_version_state 1, status "IDLE", new_ver_list}
    Note over Slicer: offers the update
    Slicer->>Printer: upgrade.upgrade_confirm {src_id:1}
    Printer-->>Slicer: ack
    Printer-->>Slicer: push_status upgrade_state.status "DOWNLOADING", progress
    Printer-->>Slicer: push_status upgrade_state.status "FLASHING", progress
    Printer-->>Slicer: push_status upgrade_state.status "UPGRADE_SUCCESS"
    Slicer->>Printer: info.get_version (next connection, or online.version changed)
    Printer-->>Slicer: module list with the new sw_ver
```

### `upgrade.start`

Starts a firmware update of one module, or with `module: "orcasonar"` the Printer service's own update.\
Slicer or Cloud → Printer · Level 7 (Cloud form only)

| Field | Type | Required | Description |
|---|---|---|---|
| `module` | string | Yes | Module to update (`"ota"`, an accessory) or `"orcasonar"`. |
| `url` | string | Yes, except `orcasonar` | Firmware download URL. |
| `version` | string | Yes, except `orcasonar` | Target version. |
| `src_id` | integer | No | `1` = Slicer. |

**Reply:** plain ack, which confirms acceptance. The update of a firmware module reports its progress in status (`upgrade_state`); for `module: "orcasonar"` the update fields of [`system.get_settings`](#systemget_settings) report what the check found.

**Errors:** `-19` when the Printer cannot start its own update now, because an update or a print is running, or because its build cannot update itself; `-1` when its update manager failed; `-19` `"unsupported command"` for a `module` the Printer does not update. `reason` gives the cause, and the Cloud shows it to the owner. A check or an install that fails after the ack shows only in the update fields of [`system.get_settings`](#systemget_settings).

Through the Cloud only `{"command":"start","module":"orcasonar"}` (plus `sequence_id`) is relayed, and only from the printer's owner ([Publishing commands](10-cloud-client.md#publishing-commands)); it means "update the Printer service to the owner's update channel". A Printer that cannot update its own service answers it `-19` `"unsupported command"`.

The Cloud form, and the reply of a Printer that does not implement it:

```json
{"upgrade":{"command":"start","sequence_id":"2000004715","module":"orcasonar"}}
```

```json
{"upgrade":{"command":"start","sequence_id":"2000004715","result":"fail","errno":-19,"reason":"unsupported command"}}
```

### `upgrade.upgrade_confirm` / `upgrade.consistency_confirm`

Confirm an update the printer is waiting on; `consistency_confirm` answers a firmware-consistency prompt.\
Slicer → Printer · Level 3, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | `1` = Slicer. |

A client sends `upgrade_confirm` after its user agrees to an update the Printer offers (status `upgrade_state.new_version_state` `1`, or `upgrade_state.force_upgrade` `true`), and `consistency_confirm` after its user agrees to the repair that `upgrade_state.consistency_request` `true` asks for ([Firmware and upgrade](#firmware-and-upgrade)). The Cloud relays both only from the printer's owner ([Publishing commands](10-cloud-client.md#publishing-commands)).

**Reply:** plain ack.

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","src_id":1}}
```

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","result":"success","errno":0}}
```

## Starting a print

### `print.gcode_file`

Starts printing a file already on the Printer.\
Slicer → Printer · Level 4

[Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file) specifies upload and staging, and [Per-print filament mapping](06-filament.md#per-print-filament-mapping) the mapping rules.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | File path relative to the Printer's G-code root (`"benchy.gcode"`, `"sub/part.gcode"`). |
| `filament_mapping` | array of object | No | Per-print assignment `{filament_index, ams_id, slot_id}` (integers), with `extruder_id`, the tool that prints the filament, required when the slot reaches more than one tool. Absent or empty means no mapping. |

**Reply:** plain ack. **Errors:** `-19` missing, unsafe or absent file, printer already printing or paused, invalid mapping (a slot that cannot reach the entry's `extruder_id` included), mapping not configured; `-4` print state unknown or start outcome ambiguous (retry later).

```json
{"print":{"command":"gcode_file","sequence_id":"1794816000123456789","param":"benchy.gcode","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2,"extruder_id":0}]}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"1794816000123456789","result":"success","errno":0}}
```

### `print.project_file`

Downloads a file from a URL into the G-code root and optionally starts it.\
Cloud → Printer · Level 7

The Cloud sends it with its own download URL. [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) owns the full definition; in summary:

| Field | Type | Required | Description |
|---|---|---|---|
| `url` | string | Yes | HTTPS download URL. Through the Cloud only the Cloud's own print-job download URL for this printer is accepted. |
| `param` | string | Yes | Target file name. |
| `subtask_name` | string | Yes | Display name (`param` without its extension). |
| `size` | integer | Yes | Size in bytes of the stored file. |
| `expires_at` | integer | Yes | Unix seconds when the download token expires. |
| `start` | boolean | No | Start after download. Default `true`. |
| `filament_mapping` | array of object | No | As on `print.gcode_file`; applied the same way. |
| `additional_param` | object | No | Opaque data from the Cloud API caller. |

**Reply:** data `filename` (string), `size` (integer). **Errors:** `-1` with the failure in `reason`; a refused start carries the `errno` that `print.gcode_file` gives for it (`-19` or `-4`).

```json
{"print":{"command":"project_file","sequence_id":"2000004711","url":"https://api.example.com/api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download?token=<download-token>","param":"benchy.gcode","subtask_name":"benchy","size":1843200,"start":true,"expires_at":1794816900}}
```

```json
{"print":{"command":"project_file","sequence_id":"2000004711","result":"success","errno":0,"filename":"benchy.gcode","size":1843200}}
```

## Files

File operations are not commands. Each is an HTTP route with the same path, parameters and answers at two addresses: the Printer's LAN session address, with the access code, and the Cloud's address for the printer, with the user's token. MQTT carries none of them. [One file API at two addresses](07-files-and-print-jobs.md#one-file-api-at-two-addresses) specifies the routes; this table summarises them. A route that names a file or a directory takes a `root`, `gcodes` or `timelapse`, and a `path` relative to it; writes stay in the `gcodes` root.

| Route | Level | Purpose |
|---|---|---|
| `GET /files/space` | 4 | Free space |
| `GET /files/list` | 4 | One directory level |
| `GET /files/metadata` | 4 | Print time, filament, temperatures |
| `GET /files/download` | 4 | A file's bytes, with ranges, or with `part=thumbnail` its picture ([Downloading a file](07-files-and-print-jobs.md#downloading-a-file)) |
| `POST /files/uploads`, then `POST /files/uploads/{upload_id}/commit` | 4 | Upload a file: create the upload, `PUT` the bytes to its `upload_url`, then commit |
| `POST /files/delete` | 4 | Delete a file |
| `POST /files/move`, `POST /files/mkdir`, `POST /files/rmdir` | 4, optional | Rename or move a file, create or remove a directory; a Printer without one answers `501` |

A print starts from a stored file with [`print.gcode_file`](#printgcode_file) on the LAN, and with [`print.project_file`](#printproject_file) through the Cloud.

## Filament

[Slot editing](06-filament.md#slot-editing) and [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control) in [Filament system](06-filament.md) specify these commands; this table summarises them. All are Slicer → Printer and answered with a plain ack, except `ams_filament_setting`, whose success reply SHOULD carry the slot as stored. [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) gives the capability a Slicer needs before it sends each of them. A command that names a slot names it by the pair `(ams_id, slot_id)` alone ([Slot identity](06-filament.md#slot-identity)). On a Printer with more than 15 tools, a load or an unload whose `extruder_id` is not 0 is refused with `-19` ([Tool status](04-status-reporting.md#tool-status)).

| Command | Key fields | Purpose |
|---|---|---|
| [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) | `ams_id`, `slot_id`, `extruder_id`, `curr_temp`, `tar_temp`, `soft_temp` | Load the slot `(ams_id, slot_id)` into the tool `extruder_id`, refused with `-19` when the slot cannot reach that tool; or unload the tool `extruder_id`, with `slot_id` `255`, where `ams_id` carries no meaning. `target` is ignored. |
| [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) | `param` (or `action`): `resume`, `reset`, `pause`, `done`, `abort` | Control a filament change in progress. |
| [`print.ams_user_setting`](06-filament.md#box-control-and-maintenance-commands) | `ams_id`, `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` | Feeder detection options; the Slicer sends `ams_id: -1` for all units. |
| [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | `ams_id`, `slot_id`, `tray_type`, `tray_info_idx`, `tray_color`, `nozzle_temp_min`, `nozzle_temp_max` | Record the filament in the slot `(ams_id, slot_id)`. `tray_id` is ignored. |
| [`print.ams_get_rfid`](06-filament.md#box-control-and-maintenance-commands) | `ams_id`, `slot_id` | Re-read the spool tag of the slot `(ams_id, slot_id)`. `tray_id` is ignored. |
| [`print.auto_stop_ams_dry`](06-filament.md#box-control-and-maintenance-commands) | — | Stop drying. |

```json
{"print":{"command":"ams_control","sequence_id":"20047","param":"resume"}}
```

```json
{"print":{"command":"ams_control","sequence_id":"20047","result":"success","errno":0}}
```

## Camera and AI detection

[Camera control commands](08-camera.md#camera-control-commands) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) specify these commands; this table summarises them. All are Slicer → Printer. A Printer with a camera SHOULD implement the `camera.*` command of each setting its camera has, and answers the others `-19` ([Camera control commands](08-camera.md#camera-control-commands) states the rule).

| Command | Key fields | Purpose |
|---|---|---|
| `camera.ipcam_record_set` | `control`: `"enable"` / `"disable"` | Record during prints. Gate: status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true`. |
| `camera.ipcam_timelapse` | `control`: `"enable"` / `"disable"` | Timelapse during prints. |
| `camera.ipcam_resolution_set` | `resolution`: `"720p"` / `"1080p"` | Camera resolution. Gate: `support_1080dpi` `true` and more than one status `ipcam.resolution_supported` value. |
| `xcam.xcam_control_set` | `module_name` (required), `control` (boolean), `enable` (boolean, same value), `print_halt` (boolean), `halt_print_sensitivity` (string) | Enable an AI-detection module. |

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","result":"success","errno":0}}
```

## System and settings

### `system.get_access_code`

Returns the LAN access code.\
Cloud → Printer · Level 7

No request fields. The Cloud sends it for an owner's or operator's printer-information request ([One printer](10-cloud-client.md#one-printer)) and relays it only from clients with the operator role. The schema's `vendor_backend` Core minimum requires it in `supported_commands`.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `access_code` | string | Yes | LAN credential. |

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710"}}
```

```json
{"system":{"command":"get_access_code","sequence_id":"2000004710","result":"success","errno":0,"access_code":"<access-code>"}}
```

### `system.print_cache_set`

Sets whether files printed from the cloud stay on the printer's storage.\
Slicer → Printer · Level 3, gated

Sent to a Printer that reports `support_save_remote_print_file_to_storage` `true`. No OPCP status field reports the setting.

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | boolean | Yes | `true` keeps them. `0`/`1` also accepted. |

**Reply:** plain ack.

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","config":true}}
```

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","result":"success","errno":0}}
```

### `system.set_update_policy`

Sets the release channel of the Printer service's own updates.\
Cloud → Printer · Level 7

A Printer service updates itself only when a person asks for it, through [`upgrade.start`](#upgradestart) with `module: "orcasonar"` or a control on the Printer itself. It does not install an update by itself. It checks for a newer release by its own means, and reports one in the `software` object of its [status checkpoints](09-cloud-printer.md#status-checkpoints), in the `orcasonar` module of [`info.get_version`](#infoget_version) and in the `local` block of [`system.get_settings`](#systemget_settings), so that a Cloud can tell the owner.

| Field | Type | Required | Description |
|---|---|---|---|
| `channel` | string | No | Release channel, for example `"beta"`. Absent keeps the current channel. |
| `enabled` | boolean | No | Ignored. The Cloud sends `false`, because Printer services from before this version read it as an automatic-updates switch, and `false` stops them installing updates by themselves. |

The channel belongs to the Printer, which may also let its owner choose it on the Printer itself. The Cloud sends `channel` only when the owner changes it through the Cloud, and the policy it sends on every connect ([Connecting](09-cloud-printer.md#connecting)) has none, so a reconnect never undoes a choice made on the Printer. The Cloud relays the command only from the printer's owner ([Publishing commands](10-cloud-client.md#publishing-commands)). A Printer applies and keeps the channel it is sent, and reports its current one as `update_channel` in the `local` block of [`system.get_settings`](#systemget_settings).

**Reply:** plain ack. **Errors:** `"unsupported command"` (`-19`) from a Printer that does not implement it; `-1` cannot apply or persist.

```json
{"system":{"command":"set_update_policy","sequence_id":"2000004712","enabled":false,"channel":"beta"}}
```

```json
{"system":{"command":"set_update_policy","sequence_id":"2000004712","result":"success","errno":0}}
```

### `system.get_settings`

Returns the update state of the Printer service.\
Cloud → Printer · Level 7

No request fields. MUST NOT be served from a duplicate cache.

**Reply:** data `local`, a read-only block: `update_enabled` (boolean, always `false`: the Printer service installs an update only when a person asks; it is still sent because Clouds that read it as an automatic-updates switch require it), `update_channel` (string), `connector_version` (string), and the optional update fields below.

The update fields say what the Printer's last check for an update of its own service found, so that a Cloud can show the result of an [`upgrade.start`](#upgradestart) with `module: "orcasonar"` and offer a newer release. The check may be one the Printer runs by itself, which installs nothing. A missing field means unknown.

| Field | Type | Description |
|---|---|---|
| `update_busy` | boolean | A check or an install is running. |
| `update_last_check` | integer | Unix seconds when the last check ended; for a check that found a release to install, also when that install ended. Omitted before the first check. |
| `update_last_outcome` | string | `"up_to_date"`: the offered release is not newer than the running one. `"not_offered"`: the update server offered no release to this Printer. `"available"`: a newer release was found and nothing was installed. `"applying"`: a newer release is being installed, and the Printer service restarts when it is in place. `"blocked"`: the offered release failed on this Printer before and is skipped until a newer one. `"failed"`: the check or the install failed. |
| `update_last_error` | string | Why, only with `"failed"`. At most 300 characters. |
| `update_latest_version` | string | The version the update server last offered, if any. Omitted when that version is not newer than a release that failed on this Printer before (`"blocked"`). At most 64 characters. |
| `update_available_version` | string | A release newer than the running one that the owner can install now with `upgrade.start`. Omitted while there is none. A failed check keeps the last answer. At most 64 characters. |

A check that ends in `"applying"` keeps `update_busy` `true` until the Printer service restarts; it then reports its new `connector_version`. A Printer MAY keep these fields in memory only, and then reports no outcome after a restart until its next check.

```json
{"system":{"command":"get_settings","sequence_id":"2000004714"}}
```

```json
{"system":{"command":"get_settings","sequence_id":"2000004714","result":"success","errno":0,"local":{"update_enabled":false,"update_channel":"stable","connector_version":"1.4.2","update_busy":false,"update_last_check":1794816000,"update_last_outcome":"up_to_date","update_latest_version":"1.4.2"}}}
```

## Macros

### `info.get_macros`

Lists the firmware macros a person can run.\
Cloud → Printer · Level 7

The Cloud sends it to a Printer that advertises the connector capability `macros` ([Capabilities](09-cloud-printer.md#capabilities)). A macro runs as [`print.gcode_line`](#printgcode_line): its name, then optional `NAME=VALUE` parameters separated by spaces.

No request fields.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `macros` | array of object | Yes | The macros a person can run, sorted by `name`; `[]` when there are none. At most 200. |
| `macros[].name` | string | Yes | The command that runs the macro: 1–64 characters, upper-case letters, digits and `_`. |
| `macros[].description` | string | Yes | The macro's description on one line, at most 160 characters; `""` when it has none. |
| `macros[].params` | array of object | No | The parameters the Printer finds the macro reading, at most 8, in the order they first appear in it. Absent when it finds none. |
| `macros[].params[].name` | string | Yes | Parameter name: 1–32 characters, upper-case letters, digits and `_`. |
| `macros[].params[].default` | string | No | The macro's own default for the parameter, at most 64 characters, when it is a literal value. A client that runs the macro leaves out a parameter the user gives no value, so the macro's own default applies. |
| `truncated` | boolean | Yes | `true` when the reply leaves out a macro or parameter the Printer has, or shortens a description or default, to keep within these limits. |

A Printer leaves out the macros that are not meant to be run by hand: names that begin with `_`, the usual mark of a helper macro, and the macros behind its own commands, which expect the arguments of those commands. It never shortens a name, which would run another command: a macro or parameter whose name breaks the rules above is left out. The whole serialized reply MUST stay within 48 KiB, so that it fits one packet on the Cloud leg with room to spare ([Report size](09-cloud-printer.md#report-size)); a Printer with more than fits leaves out macros from the end of the sorted list.

**Errors:** `-6020` while the Printer cannot read its macros from the firmware: it has no connection to it, or the connection is still starting. `"unsupported command"` (`-19`) from a Printer that does not implement it.

```json
{"info":{"command":"get_macros","sequence_id":"2000004720"}}
```

```json
{"info":{"command":"get_macros","sequence_id":"2000004720","result":"success","errno":0,"macros":[{"name":"LIGHTS_ON","description":"Case light on"},{"name":"PURGE","description":"","params":[{"name":"LENGTH","default":"30"},{"name":"TEMP"}]}],"truncated":false}}
```

## Print history

### `info.get_print_history`

Reads the print jobs the Printer keeps, newest first, with totals.\
Slicer or Cloud → Printer · Level 7

The print history lives on the Printer; the Cloud keeps none. A client reads it with this command only while a view needs it. Through the Cloud a client sends it only to a Printer whose connector capability map sets `print_history` ([Capabilities](09-cloud-printer.md#capabilities)), and any role may send it ([Publishing commands](10-cloud-client.md#publishing-commands)). A Printer that implements it sets that capability and lists the command in `supported_commands`.

| Request field | Type | Required | Description |
|---|---|---|---|
| `limit` | integer | No | The most jobs to return, 1–50; default 50. A Printer clamps a value outside 1–50 into that range, and uses 50 when the field is absent or not an integer. The Cloud refuses a `limit` that is present and not an integer from 1 to 50 ([Publishing commands](10-cloud-client.md#publishing-commands)). |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `stats` | object | Yes | Totals over every finished job the Printer keeps and may return (**Visibility** below), including those that `limit` or `truncated` leave out of `jobs`. Jobs that are `printing` or `paused` are not counted. |
| `stats.total_prints` | integer | Yes | `completed` + `cancelled` + `failed` + `interrupted`. |
| `stats.completed`, `stats.cancelled`, `stats.failed`, `stats.interrupted` | integer | Yes | The number of finished jobs with that `status`. |
| `stats.total_print_seconds` | integer | Yes | The sum of the counted jobs' `duration_seconds`. |
| `stats.success_rate` | number | Yes | `completed` / (`completed` + `failed`), from 0 to 1; `0` when both are 0. |
| `jobs` | array of object | Yes | The newest jobs, newest first by `started_time`, at most `limit`; `[]` when there are none. |
| `jobs[].id` | string | Yes | The job's id, stable on this Printer. |
| `jobs[].file_name` | string or null | Yes | The path of the printed file as the Printer stores it, relative to the `gcodes` root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)); `null` when unknown. |
| `jobs[].status` | string | Yes | `printing`, `paused`, `completed`, `cancelled`, `failed` or `interrupted` (below). |
| `jobs[].started_time` | integer | Yes | Unix seconds when the job started. |
| `jobs[].ended_time` | integer or null | Yes | Unix seconds when the job ended; `null` while it is `printing` or `paused`. |
| `jobs[].duration_seconds` | integer or null | Yes | Time spent printing, without pauses; `null` while the job is `printing` or `paused`, and when the Printer recorded no time for the job. |
| `truncated` | boolean | Yes | `true` when older jobs were left out to keep within 48 KiB. |

| `status` | Meaning |
|---|---|
| `printing` | The job is running now. |
| `paused` | The job is paused now. |
| `completed` | The job printed to the end. |
| `cancelled` | A person stopped the job. |
| `failed` | The job ended with an error. |
| `interrupted` | The job ended because the firmware or the Printer service shut down, restarted or lost its connection. |

A job that the Printer found cut off, for example by a restart, is `interrupted`, and its `ended_time` is when the Printer found it cut off.

A Printer leaves out a job in any other state. One whose firmware keeps a Klipper job history, as Moonraker serves it, maps its statuses so: `completed` to `completed`, `cancelled` to `cancelled`, `error` to `failed`, `klippy_shutdown`, `klippy_disconnect`, `server_exit` and `interrupted` to `interrupted`, and `in_progress` to `paused` while the printer is paused and to `printing` otherwise. It takes `duration_seconds` from the job's `print_duration`, from `total_duration` only when `print_duration` is missing or 0, and sends `null` when both are.

**Visibility.** A Printer MUST NOT return, or count in `stats`, a job it recorded before it was paired with its current Cloud printer, so that a re-pair or a new owner starts with an empty history. When a Printer first runs a version that implements this command, its pairing at that moment keeps the jobs recorded before it. A Printer that is not paired returns the jobs it recorded since it was last unpaired, or all of them when it was never paired.

The serialized `info` object of the reply MUST stay within 48 KiB, so that it fits one packet on the Cloud leg with room to spare ([Report size](09-cloud-printer.md#report-size)); a Printer with more leaves out the oldest jobs and sets `truncated`. It answers from its current history, never from a cached copy of an earlier reply, and answers also while it has no connection to its firmware.

**Errors:** `"unsupported command"` (`-19`) from a Printer that keeps no print history.

```json
{"info":{"command":"get_print_history","sequence_id":"2000004730","limit":2}}
```

```json
{"info":{"command":"get_print_history","sequence_id":"2000004730","result":"success","errno":0,"stats":{"total_prints":12,"completed":9,"cancelled":2,"failed":1,"interrupted":0,"total_print_seconds":151200,"success_rate":0.9},"jobs":[{"id":"000014","file_name":"benchy.gcode","status":"printing","started_time":1800000000,"ended_time":null,"duration_seconds":null},{"id":"000013","file_name":"parts/bracket.gcode","status":"completed","started_time":1799990000,"ended_time":1799997300,"duration_seconds":7140}],"truncated":false}}
```

## Commands outside the levels

These commands belong to no level: the protocol defines them, but no level requires them, and the last three are schema entries that no client sends. A Printer that implements one follows its entry below; a Printer that does not answers it `errno -19` `"unsupported command"` and leaves it out of `supported_commands` ([What a Printer must do](#what-a-printer-must-do), item 11).

### `print.skip_objects`

Skips objects of the running print.\
Slicer → Printer · outside the levels

| Field | Type | Required | Description |
|---|---|---|---|
| `obj_list` | array of integer | Yes | Non-empty list of object ids (≥ 0) from the print's object table. |

**Reply:** plain ack.

```json
{"print":{"command":"skip_objects","sequence_id":"20031","obj_list":[3,7]}}
```

```json
{"print":{"command":"skip_objects","sequence_id":"20031","result":"success","errno":0}}
```

### `print.back_to_center`

Moves the toolhead to the centre.\
Slicer → Printer · outside the levels

No request fields. It only centres the toolhead and homes no axis; a client homes with [`print.home`](#printhome).

**Reply:** plain ack. **Errors:** `-19` while printing.

```json
{"print":{"command":"back_to_center","sequence_id":"20038"}}
```

```json
{"print":{"command":"back_to_center","sequence_id":"20038","result":"success","errno":0}}
```

### `print.select_extruder`

Switches the active tool on multi-tool printers.\
Slicer or Cloud → Printer · outside the levels

The Cloud relays the command from owners and operators ([Publishing commands](10-cloud-client.md#publishing-commands)). The manifest flag `support_tool_select` says whether the Printer accepts it ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | Tool index, ≥ 0 and below the tool count. |

A Printer MUST refuse the switch while a job is printing or paused, because a job that resumes on another tool is spoiled. It MUST also refuse it for a tool it has no way to switch to, rather than acknowledge a switch that did nothing. A Printer with more than 15 tools reports as a single-tool Printer, so it leaves the command out of `supported_commands` and refuses it for every `extruder_index`, 0 included ([Tool status](04-status-reporting.md#tool-status)).

**Reply:** plain ack. **Errors:** `-19` index out of range, fewer than two tools, more than 15 tools, a job printing or paused, or a tool the Printer cannot switch to.

```json
{"print":{"command":"select_extruder","sequence_id":"20042","extruder_index":1}}
```

```json
{"print":{"command":"select_extruder","sequence_id":"20042","result":"success","errno":0}}
```

### `print.project_prepare`

Prepares a cloud job. Defined by the message schema; no OPCP client sends it.\
Slicer → Printer · outside the levels

| Field | Type | Required | Description |
|---|---|---|---|
| `job_id` | string or integer | No | Job identifier. |

**Reply:** plain ack.

```json
{"print":{"command":"project_prepare","sequence_id":"20030","job_id":"1186"}}
```

```json
{"print":{"command":"project_prepare","sequence_id":"20030","result":"success","errno":0}}
```

### `print.extrusion_cali`

Starts pressure-advance calibration.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `mode` | integer | No | Calibration mode. |
| `filaments` | array of object | Yes | Per slot: `ams_id`, `slot_id`, `extruder_id`, `nozzle_id`, `bed_temp`, `nozzle_temp`, `filament_id`, `setting_id`, `nozzle_diameter` (string), `max_volumetric_speed` (string). |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","nozzle_diameter":"0.4","mode":0,"filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","nozzle_diameter":"0.4","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","result":"success","errno":0}}
```

</details>

### `print.extrusion_cali_get_result`

Fetches the result of the last pressure-advance run.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |

**Reply:** data `nozzle_diameter` (string) and `filaments[]` with `filament_id`, `setting_id`, `ams_id`, `slot_id`, `extruder_id`, `nozzle_id`, `k_value`, `n_coef`, `confidence` (integer).

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","result":"success","errno":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","setting_id":"","ams_id":0,"slot_id":2,"k_value":"0.038","n_coef":"0.000","confidence":0}]}}
```

</details>

### `print.extrusion_cali_sel`

Selects a stored entry for a slot.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `cali_idx` | integer | Yes | Entry index. |
| `ams_id`, `slot_id` | integer | No | Slot address. |
| `filament_id` | string | No | Filament id. |
| `nozzle_diameter` | string | No | `"0.4"`. |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","ams_id":0,"slot_id":2,"cali_idx":3,"filament_id":"OFDSrzZ8","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","result":"success","errno":0}}
```

</details>

### `print.flowrate_cali`

Starts flow-ratio calibration.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `ams_id`, `slot_id` | integer | No | First slot. |
| `filaments` | array of object | Yes | Non-empty. Per slot: `ams_id`, `slot_id`, `extruder_id`, `bed_temp`, `nozzle_temp`, `filament_id`, `setting_id`, `def_flow_ratio` (string), `max_volumetric_speed` (string). |

**Reply:** plain ack.

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","ams_id":0,"slot_id":2,"nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","def_flow_ratio":"0.980000","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","result":"success","errno":0}}
```

</details>

### `print.flowrate_get_result`

Fetches flow-ratio results.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |

**Reply:** data `nozzle_diameter` (string) and `filaments[]` with `ams_id`, `slot_id`, `filament_id`, `setting_id`, `flow_ratio` (string), `confidence` (integer).

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","result":"success","errno":0,"nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"filament_id":"OFDSrzZ8","setting_id":"","flow_ratio":"0.975","confidence":1}]}}
```

</details>

### `system.set_door_stat`

Sets the door-open behaviour.\
Slicer → Printer · outside the levels

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | integer | Yes | `0` ignore, `1` warn, `2` pause the print. A boolean is also accepted. |

**Reply:** plain ack.

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","config":2}}
```

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","result":"success","errno":0}}
```

### Cloud and binding

`system.bind` (`access_code` string), `system.connect` and `system.disconnect` are defined in the message schema for a cloud-binding profile but have no implementation: no client sends them, and a Printer answers them `errno -19`. Binding to the Cloud is specified in [Pairing](09-cloud-printer.md#pairing) and does not use these commands.

## Commands outside the protocol

A Slicer may send commands that OPCP does not define. A Printer answers them `errno -19` `"unsupported command"`, as it answers every command it does not implement ([What a Printer must do](#what-a-printer-must-do), item 11), and the Cloud does not relay them.

## Implementation checklist

- [ ] Implement the commands of every level you claim, from the Level column of the [summary](#summary): at least level 2 (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, the outbound `print.push_status`) and, for a usable printer, level 3 (`print.pause`, `print.resume`, `print.stop`, `print.emergency_stop`, `print.set_bed_temp`, `print.set_nozzle_temp`, `print.xyz_ctrl`, `print.home`, `print.set_extrusion_length`, `print.motors_off`, `print.gcode_line`, `print.set_fan`, …) and level 4 (`print.gcode_file` and the [file routes](#files) level 4 requires).
- [ ] Answer `pushing.pushall` with a `msg: 0` status frame carrying your own `sequence_id`.
- [ ] Return `module[]` from `info.get_version` with `name` and `sw_ver` on every entry and `sn` on every entry other than `ota` and `xm`.
- [ ] Return the capability manifest from `info.get_capabilities`, listing in `supported_commands` only commands you accept, and every one of them apart from the Cloud-gated ones [rule 8](#what-a-printer-must-do) names, and the `fms` / `filament_slots` / `filament_mapping` features.
- [ ] With a `vendor_backend` manifest at `Core`, implement and list `system.get_access_code`.
- [ ] Answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` and `system.get_settings` from current state, never from a duplicate cache.
- [ ] Treat `xyz_ctrl` `distance` as millimetres and `dir` as already corrected for machine kinematics, and `position` as millimetres in the coordinates of the printer's G-code moves; accept X, Y and Z only, and refuse a request with both forms or neither, an axis that is not homed, and any move while a job is printing.
- [ ] Refuse `print.home` while a job is preparing or printing, and for `z` while it is paused; answer `running` when homing outlasts the reply time, and report how it ends in `home_state`.
- [ ] Refuse `print.set_extrusion_length` when the tool it names is not the current one as the extrusion would run, and while a job is printing; refuse `print.motors_off` while a job is printing or paused.
- [ ] Leave the firmware's coordinate modes as they were after a jog, a move to a position or an extrusion, whether it ran or was refused.
- [ ] Report a gate signal (a `support_*` flag, `cali_version`, `upgrade_state`) only for a command you implement; [Capability flags](04-status-reporting.md#capability-flags) gives each flag's meaning.
- [ ] Treat `print.emergency_stop`, and any `gcode_line` containing `M112`, as an emergency stop that bypasses queued work and any command rate limit, and never refuse one because a job is running.
- [ ] Pass every other `gcode_line` script to the firmware unchanged.
- [ ] Implement `print.set_fan` for `fan_index` `1`, the active tool's part-cooling fan, `2` auxiliary and `3` chamber, rounding `speed`, a percentage, to your fan's steps; list `2` and `3` in `capabilities.fan_indexes` when you have them, set each tool's `part_fan`, and answer `-19` for a fan you do not have.
- [ ] Answer `system.ledctrl` for `toolhead_light` with the active tool's light, and a node without a light, such as `work_light` on a Printer without one, with `-19`.
- [ ] Use `set_ctt` / `ams_change_filament` `errno -2`/`-4` only with the meanings the [Error model](03-message-envelope.md#error-model) gives them.
- [ ] Answer every command you do not implement, including the [commands outside the protocol](#commands-outside-the-protocol), with `errno -19`.
- [ ] If you advertise `console_stream`: set `hibernate` too, send `event.console.output` on the Cloud leg only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, with every line the firmware prints and none of the commands, at most 50 lines and 8 KiB per message and 10 messages in any 10 s, dropping the oldest unsent lines over that.
- [ ] If you implement `print.select_extruder`: refuse it with `-19` while a job is printing or paused and for a tool you cannot switch to.
- [ ] With more than 15 tools: leave `print.select_extruder` out of `supported_commands`, refuse it for every tool, and refuse with `-19` every `extruder_index` or `extruder_id` other than 0 and every `filament_mapping` entry whose slot cannot reach tool 0.
- [ ] Address every slot in a command, a reply or a calibration entry by `ams_id` and `slot_id`, ignore `tray_id` and `target`, and keep `extruder_id` and `nozzle_id` where an entry carries them.
- [ ] If you advertise the connector capability `macros`: answer `info.get_macros` with the macros a person can run, sorted by name, at most 200, with names, descriptions, parameters and defaults within their limits, the whole reply within 48 KiB, and `truncated` when anything was cut.
- [ ] If you keep a print history: advertise the connector capability `print_history`, list `info.get_print_history`, and answer it from your current history, also while the firmware is disconnected, with the newest jobs first, at most `limit`, `stats` over every finished job you may return, the `info` object within 48 KiB with the oldest jobs dropped and `truncated` set when over, and no job recorded before your current pairing. Without a history, answer it `-19`.
- [ ] If the Printer uses the Cloud: implement `system.set_update_policy` and `system.get_settings`, or answer them `-19` `"unsupported command"`.
- [ ] If the Cloud is to stop your status reports while nobody watches: advertise `hibernate` in the connector capability map, start every Cloud session awake, honour `pushing.hibernate` / `pushing.awake` on the Cloud channel whatever band their `sequence_id` is in and answer them `-19` on the LAN, and keep replies and `pushing.pushall` answers flowing while hibernating. Without `hibernate`, answer both `-19`, as any command you do not implement.
