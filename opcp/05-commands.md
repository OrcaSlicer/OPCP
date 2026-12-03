# Command reference

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter is the catalogue of commands: every command the protocol defines, every command the Slicer can emit, and the device-layer commands a Printer receives and refuses. A Printer needs it from level 2 on. Find a command in the [summary](#summary) and follow its link. The sections hold the commands of levels 2 to 7 in level order, then the [commands outside the levels](#commands-outside-the-levels) and the device-layer messages; what else each level needs is in the [Implementation guide](implementation-guide.md). The filament, file and camera commands are specified in [Filament system](06-filament.md), [Files and print jobs](07-files-and-print-jobs.md#file-browser-the-files-namespace) and [Camera](08-camera.md#camera-control-commands), and only summarised here.

## What a Printer must do

1. MUST, for level 2, answer `pushing.pushall` with a full status frame, answer `info.get_version` and `info.get_capabilities`, and publish `print.push_status` ([Session and synchronisation](#session-and-synchronisation)).
2. MUST, for level 3, implement [print control](#print-control), [motion and temperature](#motion-and-temperature), [G-code passthrough](#g-code-passthrough), [fans, lights and speed](#fans-lights-and-speed) and the [error-dialog commands](#error-dialog), and every gated level-3 command, such as a [`print.print_option`](#printprint_option) field or an [update confirm](#upgradeupgrade_confirm--upgradeconsistency_confirm), whose gate signal you report ([Summary](#summary)).
3. MUST, for level 4, implement [`print.gcode_file`](#printgcode_file) and `files.list`, `files.metadata` and `files.delete` ([Files](#files)).
4. MUST, for level 5, implement `print.ams_filament_setting` when you advertise `filament_slots`, the feeder commands you list when you advertise `fms`, and `filament_mapping` on `print.gcode_file` when you advertise `filament_mapping` ([Filament](#filament)).
5. SHOULD, for level 6, implement the `camera.*` command of every camera setting you have and `xcam.xcam_control_set` for your AI detectors ([Camera and AI detection](#camera-and-ai-detection)).
6. MUST, to print through the Cloud, implement [`print.project_file`](#printproject_file).
7. MAY implement the other level-7 commands ([Summary](#summary)).
8. MUST list in `supported_commands` only commands you accept, and SHOULD list every one of them; `files.upload` and `files.upload_cancel` need not be listed, because the Cloud gates them on the connector capability `file_download`, and `pushing.hibernate` and `pushing.awake` are not listed, because only the Cloud sends them and it gates them on the connector capability `hibernate` ([`info.get_capabilities`](#infoget_capabilities), [Capabilities](09-cloud-printer.md#capabilities)).
9. SHOULD, with a `vendor_backend` manifest at `Core`, implement and list `system.get_access_code`, which that Core minimum requires ([`system.get_access_code`](#systemget_access_code)).
10. MUST answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` and `system.get_settings` from current state, never from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).
11. MUST answer every command you do not implement, including a gated command whose gate you do not meet and the device-layer commands outside the protocol, with `errno -19`, and leave it out of `supported_commands` ([Summary](#summary), [Commands outside the levels](#commands-outside-the-levels), [Device-layer commands outside the protocol](#device-layer-commands-outside-the-protocol)).
12. SHOULD treat a `print.gcode_line` script that contains `M112` as an emergency stop that bypasses queued work ([`print.gcode_line`](#printgcode_line)).
13. SHOULD interpret fan changes sent as `M106 P<1|2|3>` lines in `print.gcode_line`, unless your status frames use the bit-field status form ([`print.gcode_line`](#printgcode_line)).
14. SHOULD use `errno -2` and `-4` on `print.set_ctt` and `print.ams_change_filament` only with the meanings the [Error model](03-message-envelope.md#error-model) gives them.
15. MUST, when you set `hibernate` in the connector capability map, honour `pushing.hibernate` and `pushing.awake` on the Cloud channel, whatever band their `sequence_id` is in, and answer them `-19` on the LAN ([`pushing.hibernate` / `pushing.awake`](#pushinghibernate--pushingawake)).
16. MUST, when you advertise `console_stream`, also set `hibernate`, send console lines on the Cloud leg only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, and keep to the size and rate limits of [`event.console.output`](#eventconsoleoutput).
17. MUST, when you implement `print.select_extruder`, refuse it while a job is printing or paused and for a tool you cannot switch to ([`print.select_extruder`](#printselect_extruder)).
18. MUST, when you advertise the connector capability `macros`, answer `info.get_macros` within its count and length limits and 48 KiB, and set `truncated` when you cut anything ([`info.get_macros`](#infoget_macros)).

## Summary

One row per command, ordered by level and, within a level, by section; the commands outside the levels come last. The command name links to its entry.

| Command | Level | Direction | Slicer | Schema | Gate |
|---|---|---|---|---|---|
| [`pushing.pushall`](#pushingpushall) | 2 | S→P | Yes | Yes | — |
| [`info.get_version`](#infoget_version) | 2 | S/C→P | Yes | Yes | — |
| [`info.get_capabilities`](#infoget_capabilities) | 2 | S/C→P | Yes | — | — |
| [`print.push_status`](#printpush_status) | 2 | P→S | consumes | Yes | — |
| [`event.client.connected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | consumes | Yes | — |
| [`event.client.disconnected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | consumes | Yes | — |
| [`event.console.output`](#eventconsoleoutput) | 2 (optional) | P→S/C | No | Yes | Cloud: connector capabilities `console_stream` and `hibernate`, sent only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate` ([Console stream](09-cloud-printer.md#console-stream)); LAN: — |
| [`print.pause`](#printpause--printresume--printstop) | 3 | S→P | Yes | Yes | — |
| [`print.resume`](#printpause--printresume--printstop) | 3 | S→P | Yes | Yes | — |
| [`print.stop`](#printpause--printresume--printstop) | 3 | S→P | Yes | Yes | — |
| [`print.clean_print_error`](#printclean_print_error) | 3 | S→P | Gated | Yes | status `print_error` > 0 and a button that the code's catalogue entry lists, which only a device id with a catalogued serial prefix has ([Errors](04-status-reporting.md#errors)) |
| [`print.idle_ignore`](#printidle_ignore--printignore) | 3 | S→P | Gated | Yes | status `print_error` > 0 and a button that the code's catalogue entry lists, which only a device id with a catalogued serial prefix has ([Errors](04-status-reporting.md#errors)) |
| [`print.ignore`](#printidle_ignore--printignore) | 3 | S→P | Gated | Yes | status `print_error` > 0 and a button that the code's catalogue entry lists, which only a device id with a catalogued serial prefix has ([Errors](04-status-reporting.md#errors)) |
| [`system.uiop`](#systemuiop) | 3 | S→P | Yes | Yes | status `print_error` > 0: sent when the user closes the error dialog |
| [`print.buzzer_ctrl`](#printbuzzer_ctrl) | 3 | S→P | Gated | Yes | status `print_error` > 0 and a button that the code's catalogue entry lists, which only a device id with a catalogued serial prefix has ([Errors](04-status-reporting.md#errors)) |
| [`print.set_bed_temp`](#printset_bed_temp) | 3 | S→P | Yes | Yes | — |
| [`print.set_nozzle_temp`](#printset_nozzle_temp) | 3 | S→P | Yes | Yes | — |
| [`print.set_ctt`](#printset_ctt) | 3 | S→P | Gated | Yes | `support_chamber_temp_edit` `true` or `{min, max}` (manifest or status) |
| [`print.xyz_ctrl`](#printxyz_ctrl) | 3 | S→P | Yes | Yes | — |
| [`print.gcode_line`](#printgcode_line) | 3 | S→P | Yes | Yes | — |
| [`print.print_speed`](#printprint_speed) | 3 | S→P | Yes | Yes | — |
| [`print.print_option`](#printprint_option) | 3 | S→P | Gated | Yes | one flag per field (manifest or status): `auto_recovery` `support_auto_recovery_step_loss`, `sound_enable` `support_prompt_sound`, `filament_tangle_detect` `support_filament_tangle_detect`, `auto_switch_filament` `support_filament_backup`; the other fields only behind status fields outside the protocol ([`print.print_option`](#printprint_option)) |
| [`system.ledctrl`](#systemledctrl) | 3 | S→P | Yes | Yes | — (the device page's Lamp button is always offered) |
| [`print.calibration`](#printcalibration) | 3 | S→P | Yes | Yes | — (the Calibration button is offered whenever the Printer is not printing; each `option` bit has its own flag, [`print.calibration`](#printcalibration)) |
| [`print.extrusion_cali_set`](#printextrusion_cali_set) | 3 | S→P | Gated | Yes | status `cali_version` ≥ 0: saving a manual pressure-advance result, or editing the history of *Manage result* ([Calibration](#calibration)) |
| [`print.extrusion_cali_del`](#printextrusion_cali_del) | 3 | S→P | Gated | Yes | status `cali_version` ≥ 0: deleting from the history of *Manage result* ([Calibration](#calibration)) |
| [`print.extrusion_cali_get`](#printextrusion_cali_get) | 3 | S→P | Gated | Yes | status `cali_version` ≥ 0: each change of `cali_version`, and the history dialog of *Manage result* ([Calibration](#calibration)) |
| [`print.refresh_nozzle`](#printrefresh_nozzle) | 3 | S→P | Gated | Yes | `support_refresh_nozzle` `true` (manifest or status): the nozzle refresh button of the *Printer Parts* dialog; also a catalogue error-dialog button |
| [`upgrade.upgrade_confirm`](#upgradeupgrade_confirm--upgradeconsistency_confirm) | 3 | S→P | Gated | Yes | status `upgrade_state.force_upgrade` `true`, or status `upgrade_state.new_version_state` `1` without `dis_state`, which enables *Update firmware* on the device page's *Update* tab ([Firmware and upgrade](#firmware-and-upgrade)) |
| [`upgrade.consistency_confirm`](#upgradeupgrade_confirm--upgradeconsistency_confirm) | 3 | S→P | Gated | Yes | status `upgrade_state.consistency_request` `true` |
| [`system.print_cache_set`](#systemprint_cache_set) | 3 | S→P | Gated | Yes | status `support_save_remote_print_file_to_storage` `true` (read from `push_status` only), inside the *Print Options* dialog ([Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads)) |
| [`print.gcode_file`](#printgcode_file) | 4 | S→P | Yes | Yes | `filament_mapping` feature (level 5) for mapped starts |
| [`files.list`](#files) | 4 | S/C→P | Yes | — | LAN: — (the *Storage* tab uses it for every Orca-agent printer); Cloud: connector capability `files` |
| [`files.metadata`](#files) | 4 | S/C→P | Yes | — | LAN: — (the *Storage* tab uses it for every Orca-agent printer); Cloud: connector capability `files` |
| [`files.delete`](#files) | 4 | S/C→P | Yes | — | LAN: — (the *Storage* tab uses it for every Orca-agent printer); Cloud: connector capability `files` |
| [`print.ams_change_filament`](#filament) | 5 | S→P | Gated | Yes | `fms` + advertised |
| [`print.ams_control`](#filament) | 5 | S→P | Gated | Yes | `fms` + advertised |
| [`print.ams_user_setting`](#filament) | 5 | S→P | Gated | Yes | `fms` + advertised |
| [`print.ams_filament_setting`](#filament) | 5 | S→P | Gated | Yes | `filament_slots` |
| [`print.ams_get_rfid`](#filament) | 5 | S→P | Gated | Yes | `fms` + advertised |
| [`print.auto_stop_ams_dry`](#filament) | 5 | S→P | Gated | Yes | `fms` + advertised |
| [`camera.ipcam_record_set`](#camera-and-ai-detection) | 6 | S→P | Gated | Yes | status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true` |
| [`camera.ipcam_timelapse`](#camera-and-ai-detection) | 6 | S→P | No | Yes | — |
| [`camera.ipcam_resolution_set`](#camera-and-ai-detection) | 6 | S→P | Gated | Yes | `support_1080dpi` `true` (manifest or status) and more than one status `ipcam.resolution_supported` value |
| [`xcam.xcam_control_set`](#camera-and-ai-detection) | 6 | S→P | Gated | Yes | per module (manifest or status): `printing_monitor` `support_ai_monitoring`, `first_layer_inspector` `support_first_layer_inspect`, `buildplate_marker_detector` `support_build_plate_marker_detect` or status `xcam.buildplate_marker_detector`; the four other detectors only behind `fun` bits 42–45 |
| [`pushing.hibernate`](#pushinghibernate--pushingawake) | 7 | C→P | No | Yes | Sent by the Cloud only, to a Printer whose connector capability map sets `hibernate` |
| [`pushing.awake`](#pushinghibernate--pushingawake) | 7 | C→P | No | Yes | Sent by the Cloud only, to a Printer whose connector capability map sets `hibernate` |
| [`upgrade.start`](#upgradestart) | 7 | S/C→P | Other | Yes | Cloud: only `module: "orcasonar"` |
| [`print.project_file`](#printproject_file) | 7 | C→P | Other | Yes | — |
| [`files.thumbnails`](#files) | 7 | C→P | No | — | connector capability `file_thumbnails` |
| [`files.move`](#files) | 7 | C→P | No | — | connector capability `files` |
| [`files.mkdir`](#files) | 7 | C→P | No | — | connector capability `files` |
| [`files.rmdir`](#files) | 7 | C→P | No | — | connector capability `files` |
| [`files.upload`](#files) | 7 | C→P | No | — | connector capability `file_download` |
| [`files.upload_cancel`](#files) | 7 | C→P | No | — | connector capability `file_download` |
| [`timelapse.wake`](#camera-and-ai-detection) | 7 | C→P | No | — | connector capability `timelapse` |
| [`system.get_access_code`](#systemget_access_code) | 7 | C→P | Other | Yes | Cloud: owner or operator role, for the printer-information request |
| [`system.set_update_policy`](#systemset_update_policy) | 7 | C→P | No | — | — |
| [`system.set_settings`](#systemset_settings) | 7 | C→P | No | — | — |
| [`system.get_settings`](#systemget_settings) | 7 | C→P | No | — | — |
| [`info.get_macros`](#infoget_macros) | 7 | C→P | No | — | connector capability `macros` |
| [`print.skip_objects`](#printskip_objects) | — | S→P | Other | Yes | `fun` bit 49 |
| [`print.back_to_center`](#printback_to_center) | — | S→P | Other | Yes | `fun` bit 32 |
| [`print.select_extruder`](#printselect_extruder) | — | S/C→P | Other | Yes | Slicer: status `device.extruder` with two or more tools, read only in the bit-field status form; Cloud: manifest flag `support_tool_select` `true` |
| [`print.set_extrusion_length`](#printset_extrusion_length) | — | S→P | Other | Yes | bit-field status form (`cfg`, `fun`, `aux`, `stat`) |
| [`print.project_prepare`](#printproject_prepare) | — | S→P | Other | Yes | — |
| [`print.extrusion_cali`](#printextrusion_cali) | — | S→P | Other | Yes | an X1- or O-series `model_id` and status `support_flow_calibration` `true` ([Calibration](#calibration)) |
| [`print.extrusion_cali_get_result`](#printextrusion_cali_get_result) | — | S→P | Other | Yes | an X1- or O-series `model_id` and status `support_flow_calibration` `true` ([Calibration](#calibration)) |
| [`print.extrusion_cali_sel`](#printextrusion_cali_sel) | — | S→P | Other | Yes | other agents only |
| [`print.flowrate_cali`](#printflowrate_cali) | — | S→P | Other | Yes | an X1- or O-series `model_id` and manifest flag `support_flow_calibration` `true` ([Calibration](#calibration)) |
| [`print.flowrate_get_result`](#printflowrate_get_result) | — | S→P | Other | Yes | an X1- or O-series `model_id` and manifest flag `support_flow_calibration` `true` ([Calibration](#calibration)) |
| [`system.set_door_stat`](#systemset_door_stat) | — | S→P | Other | Yes | `fun` bit 12, so only behind the bit-field status form |
| [`system.bind`](#cloud-and-binding) | — | →P | No | Yes | — |
| [`system.connect`](#cloud-and-binding) | — | →P | No | Yes | — |
| [`system.disconnect`](#cloud-and-binding) | — | →P | No | Yes | — |

The columns:

- **Level**: the implementation level of the [overview](README.md#what-a-printer-has-to-implement) the command belongs to: 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera, 7 Cloud (level 1, Visible, has no commands). A Printer that implements a level answers that level's commands; a command for hardware the Printer does not have (a chamber heater, a light, a buzzer, a calibration routine) it answers with `errno -19`, and it leaves that command out of `supported_commands`. `—` marks the [commands outside the levels](#commands-outside-the-levels): device-layer commands the Slicer sends only through its other printer agents or behind status fields an OPCP Printer does not report, and schema entries with no implementation. This is the only level vocabulary of the specification. The [Implementation guide](implementation-guide.md) lists the same levels with everything else each one needs, and [Profiles and levels](13-conformance.md#profiles-and-levels) maps them onto the manifest's `profile` and `conformance_level`.
- **Direction**: S = Slicer, C = Cloud, P = Printer. `→P` marks a request to the Printer that the schema defines and no client sends.
- **Slicer**: `Yes`, sent to an Orca-agent printer in normal use. `Gated`, sent only when the printer's status or capabilities enable the matching control (gate named). `Other`, sent only by OrcaSlicer's other printer agents, or behind capability bits, status fields or model ids that an OPCP Printer does not report. `No`, never sent. `files.thumbnails` counts as `No`: the Slicer sends it only through the Cloud, which today's OrcaSlicer does not reach ([Cloud flows and OrcaSlicer](10-cloud-client.md#cloud-flows-and-orcaslicer)).
- **Gate**: the wire signal that makes the Slicer offer the control, and where the Slicer reads it: "manifest" is `capabilities.flags` of the capability manifest and "status" is `push_status`. [Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads) gives each flag's default and typical value. The Slicer gates only the `print.ams_*` commands on `supported_commands` ([How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest)).
- **Schema**: whether the message schema defines the command ([Conformance artifacts](13-conformance.md#conformance-artifacts)). `Yes`, it does, so a request can be validated against it. `—`, it does not, and this specification is the command's only definition. A command without a schema definition is checked by hand ([Limits of the artifacts](13-conformance.md#limits-of-the-artifacts)).

Every command routed to the printer firmware can also fail with `-6020` (firmware not connected) or `-4` (firmware rejected or timed out) ([Error model](03-message-envelope.md#error-model)); entries below list only the extra cases. Each entry gives what the command does; its direction and level; the request fields; the reply and any extra errors; and a request and a reply example.

> **Reference implementation.** OrcaSonar lists in `supported_commands` only part of what it accepts (a simulated reference printer without a box lists 53 commands), executes some commands it does not list, and answers `success` for a command it forwards to a firmware macro that is not defined ([L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14)).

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

> **Reference implementation.** On the Cloud channel OrcaSonar switches its status reports on every `hibernate` and `awake`, and on the LAN it answers both `-19` `"unsupported command"`, without involving the firmware. Each Cloud session starts awake. It advertises `hibernate: true` in its connector capability map.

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
| `module[].visible` | boolean | No | Show on the device page's *Update* tab. |
| `module[].flag` | integer | No | Firmware flags. |

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","result":"success","errno":0,"module":[{"name":"ota","sw_ver":"v0.12.0-450","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"v0.12.0-450","product_name":"stm32f446xx","sn":"SN-EXAMPLE-0001","visible":true}]}}
```

A Printer service that updates itself MAY add a module named `orcasonar` with its own version in `sw_ver` and, while a newer release of it is offered, that release in `sw_new_ver`. A Cloud shows a non-empty `sw_new_ver` as an available update.

> **Reference implementation.** OrcaSonar's modules other than `ota` carry no `sn` ([L-SONAR-05](appendix-c-known-limitations.md#l-sonar-05)). It adds the `orcasonar` module, with `visible` absent, whenever its build can update itself.

### `info.get_capabilities`

Returns the capability manifest, merged into the `info` object.\
Slicer or Cloud → Printer · Level 2

No request fields. The Slicer sends it at every connect and discards the previous answer on disconnect.

**Reply:** the manifest, which carries the keys [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) marks required and SHOULD validate against the manifest schema; that section explains every key. The fields the Slicer reads from this reply are:

| Reply field | Type | Required | Description |
|---|---|---|---|
| `supported_commands` | array of string | Yes | Fully qualified commands the Printer accepts. |
| `supported_features` | object of boolean | Yes | The Slicer reads `fms`, `filament_slots`, `filament_mapping`. |
| `capabilities.protocol.supported_commands` / `.features` | array / object | No | Merged with the top-level lists. |
| `capabilities.flags` | object | No | `support_*` values (`true`/`false` authoritative, `null` unknown). |
| `capabilities.topology.tools[].nozzle.diameter_mm` | number | No | First positive value becomes the nozzle diameter shown in the Slicer. |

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

> **Reference implementation.** OrcaSonar publishes `client.connected` when its service starts and `client.disconnected` when it stops, at QoS 0, not retained, on the LAN broker only. They describe the Printer service, not individual client sessions; a Slicer that connects later never sees `client.connected`.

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

On the Cloud leg a Printer sends it only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, starting with a backlog of recent lines ([Console stream](09-cloud-printer.md#console-stream)). On the LAN a Printer MAY publish it on the report topic under the same limits. The Slicer ignores it, though like any message it marks the printer online ([How status is delivered](04-status-reporting.md#how-status-is-delivered)).

```json
{"event":{"event":"console.output","run":"b7e2c41f","lines":[{"n":1042,"t":1794816000120,"text":"// Run Current: 0.90A Hold Current: 0.90A"},{"n":1043,"t":1794816000480,"text":"!! No trigger on x after full movement","level":"error"}]}}
```

> **Reference implementation.** OrcaSonar does not send `console.output` and does not advertise `console_stream`.

## Print control

### `print.pause` / `print.resume` / `print.stop`

Pause, resume or cancel the current job.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | No | Slicer sends `""`; `"reserve"` when acting from a device-error dialog. |
| `err` | string | No | Device error code as a decimal string (`"50348044"` for `0300400C`) when acting from an error dialog (`resume`, `stop`). |
| `job_id` | string | No | Sent with `resume` and `stop` from an error dialog, carrying status `job_id`, or `""` when status carried none, which is the case for a Printer that omits it ([Job and progress](04-status-reporting.md#job-and-progress)); and with `stop` from the task list of the Slicer's *Multi-device* tab, which only its other printer agents use. Ignored. |

**Reply:** plain ack once the firmware accepted the action, or an ack with `"running": true` when the firmware has not finished it within the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the status effects and the rule for a command with nothing to act on.

```json
{"print":{"command":"stop","sequence_id":"20021","param":"","job_id":"1186"}}
```

```json
{"print":{"command":"stop","sequence_id":"20021","result":"success","errno":0}}
```

## Error dialog

The commands the Slicer sends from its device-error dialog. The dialog opens on each new positive status `print_error`. Closing it sends `system.uiop`; the other commands come only from buttons that the Slicer's catalogue entry for the code lists. The Slicer keys that catalogue by the first three characters of the device id, and has entries only for the serial prefixes it ships error texts for ([Errors](04-status-reporting.md#errors)). A Printer whose device id begins with none of them therefore receives only `system.uiop`.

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

The Slicer sends it when the user closes the error dialog, and together with `clean_print_error`.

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

> **Reference implementation.** Without a vendor buzzer macro, OrcaSonar also refuses `start` while printing with `-19`.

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
| `extruder_index` | integer | Yes | Tool index, ≥ 0; `0` on single-tool printers. The Slicer always sends it. |

**Reply:** plain ack.

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","extruder_index":0,"target_temp":215}}
```

```json
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar accepts a request without `extruder_index`, and answers an index the firmware does not have `-4` `"Extruder not configured"`.

### `print.set_ctt`

Sets the chamber target.\
Slicer → Printer · Level 3, gated

Offered when the printer reports `support_chamber_temp_edit`.

| Field | Type | Required | Description |
|---|---|---|---|
| `ctt_val` | number | Yes | Chamber target in °C (aliases `ctt`, `temp`). |

**Reply:** plain ack. **Errors:** `-2` and `-4` carry the Slicer-interpreted meanings in the [error model](03-message-envelope.md#error-model); a firmware failure is `-1`.

```json
{"print":{"command":"set_ctt","sequence_id":"20040","ctt_val":45}}
```

```json
{"print":{"command":"set_ctt","sequence_id":"20040","result":"success","errno":0}}
```

> **Reference implementation.** On a printer with neither a vendor chamber command nor a chamber heater, OrcaSonar acks `success` with no effect.

### `print.xyz_ctrl`

Jogs one axis by a relative distance.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axis` | string | Yes | `"X"`, `"Y"`, `"Z"` or `"E"`. |
| `dir` | integer | Yes | `1` (towards the positive end of the axis) or `-1`. Apply as given. The Slicer inverts the Y and Z buttons only for printer models its built-in printer data marks as bed-slingers; for every other model, which includes every OPCP Printer, `dir` is the sign of the requested move. |
| `distance` | number | Yes | Millimetres, > 0. |
| `mode` | integer | No | Step class (`0` small, `1` large); not sent by the Slicer to Orca printers. |

**Reply:** plain ack. **Errors:** `-19` invalid axis/dir/distance, or the printer is printing.

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","axis":"Z","dir":-1,"distance":10}}
```

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20037","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar accepts the axis letter in either case, and answers a jog on an unhomed axis `-4` with the firmware's `"Must home axis first: …"`.

## G-code passthrough

### `print.gcode_line`

Runs raw G-code.\
Slicer → Printer · Level 3

The Slicer uses it for homing (`G28`), bed levelling (`G29`), absolute mode (`G90`), and fan control on printers whose status frames do not use the bit-field status form (`"M106 P<fan> S<speed> \n"`, where `P1` is the part fan, `P2` the auxiliary fan, `P3` the chamber fan, and `<speed>` is the 0–10 slider level times 25.5 rounded down: `0`, `25`, `51` … `229`, `255`).

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | One or more G-code lines separated by `\n`; the Slicer terminates each with `\n`. Alias `gcode`. |

A script that contains an `M112` line (optionally `N`-numbered, `;` comments stripped) is an emergency stop: the Printer SHOULD stop the firmware immediately, ahead of queued commands and of the rest of the script. The Slicer never sends `M112`; the Cloud's web dashboard sends its emergency stop as `gcode_line` with `param` `"M112"`.

A script that is one fan line is a fan command. Such a line, after the whitespace around it is trimmed, is `M106` in any case with `P1`, `P2` or `P3` and `S0` to `S255`, in either order, and nothing else; the Slicer sends `"M106 P<fan> S<speed> \n"`. A Printer that interprets these lines ([What a Printer must do](#what-a-printer-must-do), item 13) SHOULD set the fan that `P` names, as the matching [`print.print_option`](#printprint_option) fan field does, and answer `-19` for a fan it does not report. It SHOULD NOT pass such a line to a firmware `M106` that ignores `P`, which would set the part-cooling fan instead. Every other script, including one that holds a fan line among other lines, goes to the firmware unchanged.

**Reply:** after the firmware finished the script, or an ack with `"running": true` when a script such as a long heat-and-wait is still running at the end of the reply time ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)).

| Field | Type | Required | Description |
|---|---|---|---|
| `output` | array of strings | No | In a success reply (also a `running` ack): the console lines the firmware printed while the script ran, oldest first, such as `M105`'s temperatures or Klipper's `// Unknown command:"FOO"`. `[]` when it printed nothing; absent when the Printer does not report output. Lines another client's script printed in the same window MAY be included. A failure keeps the firmware's error in `reason` and need not carry `output`. Like `reason`, a line MUST NOT contain an absolute path on the Printer's host. |
| `output_truncated` | boolean | No | `true` when the Printer dropped lines to keep the reply small. |

```json
{"print":{"command":"gcode_line","sequence_id":"20011","param":"G28\n"}}
```

```json
{"print":{"command":"gcode_line","sequence_id":"20011","result":"success","errno":0}}
```

```json
{"print":{"command":"gcode_line","sequence_id":"20014","result":"success","errno":0,"output":["T:25.0 /0.0 B:25.1 /0.0"]}}
```

The Slicer does not read `output`; the Cloud's web console shows it. A Printer that advertises `console_stream`, and with it `hibernate`, also sends these lines in [`event.console.output`](#eventconsoleoutput); the reply and its `output` stay as they are.

```mermaid
sequenceDiagram
    participant Cloud
    participant Printer
    participant Firmware
    Cloud->>Printer: gcode_line "M109 S220" (1000004711)
    Printer->>Firmware: M109 S220 (waits for heat)
    Cloud->>Printer: gcode_line "M112" (1000004712)
    Note over Printer: M112 bypasses queued G-code
    Printer->>Firmware: emergency stop
    Printer-->>Cloud: 1000004712 result "success"
    Note over Printer,Firmware: the interrupted script (1000004711) ends with a firmware-dependent reply
```

> **Reference implementation.** OrcaSonar acks an unknown G-code command `success`, with Klipper's `// Unknown command:"…"` line in `output`, and answers an out-of-range move `-4` with the firmware's text. Its `output` holds at most 50 lines and 8 KiB, and an absolute host path in a line is cut to its base name. It sets the fan that a one-line `M106 P<n> S<v>` script names through its fan mapping, and answers `-19` when that fan is hidden; every other script goes to Klipper, whose stock `M106` ignores `P` ([Fans, lights and speed](appendix-d-reference-implementation.md#fans-lights-and-speed)).

## Fans, lights and speed

### `print.print_speed`

Sets the speed level.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | `"1"` silent, `"2"` standard, `"3"` sport, `"4"` ludicrous. |

The speed factor each level selects is the Printer's choice; the reference uses 50, 100, 124 and 166 %. The Printer reports the level in `spd_lvl` and the factor in `spd_mag`.

**Reply:** plain ack.

```json
{"print":{"command":"print_speed","sequence_id":"20044","param":"3"}}
```

```json
{"print":{"command":"print_speed","sequence_id":"20044","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar answers a numeric `param` `-19`.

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
| `air_purification` | integer | No | Air purification at print end: `0` off, `1` inside, `2` outside (sent only behind status fields outside the protocol). |
| `nozzle_blob_detect_v2` | integer | No | Smart blob detection: `0` off, `1` on, `2` auto (sent only behind status fields outside the protocol). |
| `fan_speed` | integer | No | Part fan, 0–255 (the Slicer does not send it). |
| `aux_fan_speed` | integer | No | Auxiliary fan, 0–255. |
| `chamber_fan_speed` | integer | No | Chamber fan, 0–255. |

**Reply:** plain ack. **Errors:** `-19` no known option, wrong type, out-of-range fan value, or the fan cannot be controlled.

Which signal makes the Slicer offer each field, and where it reads the state back:

| Field | Control in OrcaSlicer | Signal that enables it | State the Slicer shows |
|---|---|---|---|
| `auto_recovery` (with `option` bit 0) | Step-loss recovery switch, *Print Options* dialog | `support_auto_recovery_step_loss` `true` (manifest or status) | The value it last sent |
| `sound_enable` | Prompt-sound switch, *Print Options* dialog | `support_prompt_sound` `true` (manifest or status) | The value it last sent |
| `filament_tangle_detect` | Tangle-detection switch, *Print Options* dialog | `support_filament_tangle_detect` `true` (manifest or status) | The value it last sent |
| `auto_switch_filament` | Auto-refill switch, *AMS Settings* dialog | `support_filament_backup` `true` (manifest or status) | The value it last sent |
| `air_print_detect` | Air-printing switch, *AMS Settings* dialog | `home_flag` bit 29 only | — |
| `nozzle_blob_detect` | none: the switch is disabled in the Slicer | — | — |
| `air_purification`, `nozzle_blob_detect_v2` | Detection options | `cfg` bits only | — |
| `fan_speed`, `aux_fan_speed`, `chamber_fan_speed` | none | — | — |

The *Print Options* dialog opens from a button that appears only with one of four flags ([Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads)). No OPCP status field reports these option states: the Slicer reads them only from the bit fields `cfg` and `home_flag`, which a Printer SHOULD omit, so for an OPCP Printer it shows the value it last sent during the current run, and off before that.

```json
{"print":{"command":"print_option","sequence_id":"20045","sound_enable":false}}
```

```json
{"print":{"command":"print_option","sequence_id":"20045","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar answers a request for a fan the printer does not have `-19` (`"aux fan is not available on this printer"`). It does not know `air_purification` or `nozzle_blob_detect_v2`, and answers a request carrying only those `-19`.

### `system.ledctrl`

Switches a light.\
Slicer → Printer · Level 3

The device page always offers the Lamp button and shows it on or off from status `lights_report` node `chamber_light` ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)). Each toggle sends two requests, one for `chamber_light` and one for `chamber_light2`, with `led_mode` `"on"` or `"off"` and the flash fields below; a Printer with one light answers the second `-19`, and a Printer without a light answers both `-19`. The Cloud's web dashboard shows a switch for each light in `lights_report` and sends one request per switch.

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

> **Reference implementation.** OrcaSonar switches the light off for every `led_mode` other than `"on"`, including `"flashing"`. It finds each light from the owner's choice or from the names in Klipper's configuration ([Fans, lights and speed](appendix-d-reference-implementation.md#fans-lights-and-speed)).

## Calibration

The printer's built-in calibration routines ([`print.calibration`](#printcalibration)), pressure-advance calibration (`extrusion_cali*`), flow-ratio calibration (`flowrate_*`), and the nozzle re-read after a nozzle change ([`print.refresh_nozzle`](#printrefresh_nozzle)). All are Slicer → Printer. `print.calibration`, `print.extrusion_cali_set`, `print.extrusion_cali_del`, `print.extrusion_cali_get` and `print.refresh_nozzle` are level 3; the other five are outside the levels, because the Slicer sends them only to X1- and O-series models (next paragraph), and are specified in [Commands outside the levels](#commands-outside-the-levels).

The Slicer's calibration wizard decides what to offer from the printer series, which it looks up for the reported `model_id` in its built-in printer data. A model it does not find there, and so every OPCP Printer that reports a `model_id` of its own, counts as a series for which the wizard offers no automatic calibration, so the Slicer never sends `print.extrusion_cali`, `print.extrusion_cali_get_result`, `print.flowrate_cali` or `print.flowrate_get_result`. Only for X1- and O-series models does it offer automatic pressure-advance calibration, when a status report carries `support_flow_calibration: true`, and automatic flow-ratio calibration, when the manifest flags carry it. The status field `cali_version`, an integer at the top level of `push_status` that a Printer changes whenever its pressure-advance table changes, gates the rest: with `cali_version` ≥ 0 the wizard shows *Manage result*, whose history dialog sends `print.extrusion_cali_get`, `print.extrusion_cali_set` and `print.extrusion_cali_del`, and stores a manual pressure-advance result with `print.extrusion_cali_set`; without it the Slicer keeps manual results in its own presets. The Slicer also sends `print.extrusion_cali_get` (with `filament_id` `""`) whenever a status report's `cali_version` differs from the value it last requested for. All three of these commands therefore need `cali_version` ≥ 0: a Printer that omits it receives none of them. `cali_idx` is the index of an entry in the Printer's table, which the Printer assigns (the Slicer sends `-1` for a new entry); `confidence` in a result is `0` for a usable result, and the Slicer treats any other value as a failed calibration; `nozzle_id` is an opaque nozzle label that the Slicer sends back as it received it. Nozzle diameters and coefficients are strings ([value conventions](03-message-envelope.md#value-conventions)); the Slicer sends `nozzle_diameter` `"0"` for any nozzle other than 0.2, 0.4, 0.6 or 0.8 mm.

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

The Calibration dialog shows one check box per step and offers each step only with its signal; a Printer runs the steps whose bits are set and ignores bits it does not implement:

| Bit | Step | Offered when |
|---|---|---|
| 0 | Lidar or camera calibration | `support_ai_monitoring` and `support_lidar_calibration` `true` (manifest or status) |
| 1 | Bed levelling | `support_bed_leveling` non-zero (manifest or status) |
| 2 | Vibration compensation | Always |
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
| `filaments` | array of object | Yes | Per entry: `tray_id`, `cali_idx`, `extruder_id`, `nozzle_id`, `nozzle_diameter`, `ams_id`, `slot_id`, `filament_id`, `setting_id`, `name`, `k_value` (string), `n_coef` (string). |

The older single-slot form sends `tray_id`, `k_value` (number) and `n_coef` (number) at the top level.

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","nozzle_diameter":"0.4","filaments":[{"tray_id":2,"ams_id":0,"slot_id":2,"extruder_id":0,"filament_id":"OFDSrzZ8","setting_id":"","name":"PLA 0.4","k_value":"0.040000","n_coef":"0.0","cali_idx":-1}]}}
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

> **Reference implementation (calibration).** OrcaSonar answers a `nozzle_diameter` that is not a number above zero, including the Slicer's `"0"` for an unlisted nozzle size, `-19` (`"nozzle_diameter must be numeric"`), always replies to the `*_get` and `*_get_result` commands with an empty `filaments` array, and answers `extrusion_cali_sel` `-19`.

## Firmware and upgrade

On the LAN the Orca agent never sends a firmware image or URL. The Printer finds and fetches its own update, offers it in status, and starts it when the user confirms in the Slicer. The sequence, as far as version 1.1 defines it ([Firmware update state](04-status-reporting.md#firmware-update-state) gives the fields):

1. The Printer learns of a new version by its own means and reports it in `upgrade_state`: `new_version_state` `1`, no `dis_state`, a `status` that is neither in progress nor finished (for example `"IDLE"`), and `new_ver_list` with `{"name": "ota", "cur_ver": …, "new_ver": …}`, so that the version reads `cur_ver->new_ver`. The *Update* tab of the device page then enables *Update firmware*.
2. The user presses *Update firmware* and confirms. The Slicer sends `upgrade.upgrade_confirm` `{"src_id": 1}` and shows the update as in progress.
3. The Printer acks and reports `status` `DOWNLOADING`, then `FLASHING`, with `progress` as a decimal string. While `status` is an in-progress value the Slicer refuses to send a print; the Printer SHOULD refuse a print start meanwhile with `-19`.
4. It reports the outcome: `UPGRADE_SUCCESS`, or for any failure `UPGRADE_FAIL`, which it SHOULD use because the Slicer shows "Update failed" only for `UPGRADE_FAIL` and "Update successful" for every other finished value ([L-SLICER-17](appendix-c-known-limitations.md#l-slicer-17)). Once the new firmware runs, it clears `new_version_state` and `new_ver_list` and reports a `status` that is neither in progress nor finished.
5. It reports the new `sw_ver` in `info.get_version`. The Slicer asks again at its next connection, when `online.version` changes and when `dis_state` becomes 3, so a Printer that keeps the LAN session through the update SHOULD change `online.version`.

A mandatory update sets `force_upgrade` `true`, and a firmware-consistency repair sets `consistency_request` `true`. Either makes the print dialog refuse to print and makes the *Update* tab ask the user to update now, which sends `upgrade.upgrade_confirm` or `upgrade.consistency_confirm`; the sequence then continues at step 3.

Version 1.1 leaves undefined how the Printer finds, fetches and verifies an update, how a single module or accessory is offered, rollback, and a vendor-neutral update through the Cloud, which relays only `upgrade.start` with `module: "orcasonar"` ([`upgrade.start`](#upgradestart)).

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Printer-->>Slicer: push_status upgrade_state {new_version_state 1, status "IDLE", new_ver_list}
    Note over Slicer: Update tab enables "Update firmware"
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

Through the Cloud only `{"command":"start","module":"orcasonar"}` (plus `sequence_id`) is relayed; it means "update the Printer service to the owner's update channel". Version 1.1 defines no vendor-neutral module name, so a Printer that is not OrcaSonar answers it `-19` `"unsupported command"` unless it implements an update of its own Printer service with that meaning. The Slicer sends firmware updates only through its other printer agents.

The Cloud form, and the reply of a Printer that does not implement it:

```json
{"upgrade":{"command":"start","sequence_id":"2000004715","module":"orcasonar"}}
```

```json
{"upgrade":{"command":"start","sequence_id":"2000004715","result":"fail","errno":-19,"reason":"unsupported command"}}
```

> **Reference implementation.** OrcaSonar answers `-1` when it refuses to start its own update (`module: "orcasonar"`); a check or an install that fails after the ack is reported in `system.get_settings` ([Firmware update](appendix-d-reference-implementation.md#firmware-update)). It answers every other `module`, and a request without one, `-19` `"unsupported command"`.

### `upgrade.upgrade_confirm` / `upgrade.consistency_confirm`

Confirm an update the printer is waiting on; `consistency_confirm` answers a firmware-consistency prompt.\
Slicer → Printer · Level 3, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | `1` = Slicer. |

The Slicer sends `upgrade_confirm` when the user confirms the update dialog that status `upgrade_state.force_upgrade: true` opens, or presses *Update firmware* on the device page's *Update* tab, which `upgrade_state.new_version_state` `1` enables, and `consistency_confirm` when the user confirms the dialog that `upgrade_state.consistency_request: true` opens ([Firmware and upgrade](#firmware-and-upgrade)).

**Reply:** plain ack. A reply with a positive `err_code` opens the Slicer's error dialog. The Slicer shows "upgrading" when it receives the `upgrade_confirm` reply.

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
| `filament_mapping` | array of object | No | Per-print assignment `{filament_index, ams_id, slot_id}` (integers). Absent or empty means no mapping. |

**Reply:** plain ack. **Errors:** `-19` missing, unsafe or absent file, printer already printing or paused, invalid mapping, mapping not configured; `-4` print state unknown or start outcome ambiguous (retry later).

```json
{"print":{"command":"gcode_file","sequence_id":"1794816000123456789","param":"benchy.gcode","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2}]}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"1794816000123456789","result":"success","errno":0}}
```

### `print.project_file`

Downloads a file from a URL into the G-code root and optionally starts it.\
Cloud → Printer · Level 7

The Cloud sends it with its own download URL; the Slicer sends it only through its other printer agents. [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) owns the full definition; in summary:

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

**Reply:** data `filename` (string), `size` (integer). **Errors:** `-1` with the failure in `reason`; a refused start carries the `errno` that `print.gcode_file` gives for it (`-19` or `-4`). The Slicer's reply handler treats `result: "FAIL"` (upper case) as a failed start.

```json
{"print":{"command":"project_file","sequence_id":"2000004711","url":"https://api.example.com/api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download?token=<download-token>","param":"benchy.gcode","subtask_name":"benchy","size":1843200,"start":true,"expires_at":1794816900}}
```

```json
{"print":{"command":"project_file","sequence_id":"2000004711","result":"success","errno":0,"filename":"benchy.gcode","size":1843200}}
```

## Files

[File browser: the `files` namespace](07-files-and-print-jobs.md#file-browser-the-files-namespace) specifies these commands; this table summarises them. `files.*` requests carry `root` (default `"gcodes"`) and a root-relative `path`.

| Command | Direction | Purpose | Key fields |
|---|---|---|---|
| [`files.list`](07-files-and-print-jobs.md#fileslist) | Slicer/Cloud → Printer | One directory level | `root`, `path` → `entries[]`, `truncated` |
| [`files.metadata`](07-files-and-print-jobs.md#filesmetadata) | Slicer/Cloud → Printer | Print time, filament, temperatures | `path` (required) |
| [`files.thumbnails`](07-files-and-print-jobs.md#filesthumbnails-cloud) | Cloud → Printer (Slicers use it only through the Cloud) | Up to 40 embedded thumbnails | `paths[]`, `max_width`, `max_bytes` |
| [`files.delete`](07-files-and-print-jobs.md#filesdelete-filesmove-filesmkdir-filesrmdir) | Slicer/Cloud → Printer | Delete a file | `path` (gcodes root only) |
| [`files.move`](07-files-and-print-jobs.md#filesdelete-filesmove-filesmkdir-filesrmdir) | Cloud → Printer | Rename or move | `path`, `to` |
| [`files.mkdir`](07-files-and-print-jobs.md#filesdelete-filesmove-filesmkdir-filesrmdir) | Cloud → Printer | Create a directory | `path` |
| [`files.rmdir`](07-files-and-print-jobs.md#filesdelete-filesmove-filesmkdir-filesrmdir) | Cloud → Printer | Remove an empty directory | `path` |
| [`files.upload`](07-files-and-print-jobs.md#downloading-a-printer-file-through-the-cloud-filesupload-optional) | Cloud → Printer | Push a file to the Cloud for download | Cloud channel only |
| [`files.upload_cancel`](07-files-and-print-jobs.md#downloading-a-printer-file-through-the-cloud-filesupload-optional) | Cloud → Printer | Abort `files.upload` | Cloud channel only |

**Errors:** `-19` missing `path`/`to` or non-writable root; `-4` storage failure. The Slicer matches `files.*` replies by `sequence_id` and fails the operation after 10 s.

```json
{"files":{"command":"list","sequence_id":"1794816000123456790","root":"gcodes","path":""}}
```

```json
{"files":{"command":"list","sequence_id":"1794816000123456790","result":"success","errno":0,"root":"gcodes","path":"","entries":[{"name":"benchy.gcode","path":"benchy.gcode","is_dir":false,"size":1843200,"modified":1794815000.5}],"truncated":false}}
```

## Filament

[Slot editing](06-filament.md#slot-editing) and [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control) in [Filament system](06-filament.md) specify these commands; this table summarises them. All are Slicer → Printer and answered with a plain ack, except `ams_filament_setting`, whose success reply SHOULD carry the slot as stored. The Slicer sends `ams_filament_setting` only when the capability reply has `filament_slots: true`, and the other feeder commands only when it has `fms: true` and lists the command in `supported_commands`; otherwise it refuses them locally ([How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest)). It removes `setting_id` from `ams_filament_setting` before sending.

| Command | Key fields | Purpose |
|---|---|---|
| [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) | `target` (0–255), `slot_id`, `ams_id`, `curr_temp`, `tar_temp`, `soft_temp`, `extruder_id` | Load (or unload: `target` and `slot_id` `255`) a slot. |
| [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) | `param` (or `action`): `resume`, `reset`, `pause`, `done`, `abort` | Control a filament change in progress. |
| [`print.ams_user_setting`](06-filament.md#box-control-and-maintenance-commands) | `ams_id`, `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` | Feeder detection options; the Slicer sends `ams_id: -1` for all units. |
| [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | `ams_id`, `slot_id`, `tray_id`, `tray_type`, `tray_info_idx`, `tray_color`, `nozzle_temp_min`, `nozzle_temp_max` | Record the filament in a slot. |
| [`print.ams_get_rfid`](06-filament.md#box-control-and-maintenance-commands) | `tray_id`: the flat index `4 × ams_id + slot_id`, or, from a Printer that uses the bit-field status form, the slot index within its box | Re-read a spool tag. |
| [`print.auto_stop_ams_dry`](06-filament.md#box-control-and-maintenance-commands) | — | Stop drying. |

```json
{"print":{"command":"ams_control","sequence_id":"20047","param":"resume"}}
```

```json
{"print":{"command":"ams_control","sequence_id":"20047","result":"success","errno":0}}
```

## Camera and AI detection

[Camera control commands](08-camera.md#camera-control-commands) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) specify these commands, and [Timelapse](07-files-and-print-jobs.md#timelapse) and [The timelapse socket](08-camera.md#the-timelapse-socket) specify `timelapse.wake`; this table summarises them. All are Slicer → Printer except `timelapse.wake`. A Printer with a camera SHOULD implement the `camera.*` command of each setting its camera has, and answers the others `-19` ([Camera control commands](08-camera.md#camera-control-commands) states the rule).

| Command | Key fields | Purpose |
|---|---|---|
| `camera.ipcam_record_set` | `control`: `"enable"` / `"disable"` | Record during prints. The Slicer shows the switch unless status reports `ipcam.ipcam_dev` other than `"1"`, and sends it only while status `sdcard` is `true`. |
| `camera.ipcam_timelapse` | `control`: `"enable"` / `"disable"` | Timelapse during prints. The Slicer has no control that sends it; other clients may. |
| `camera.ipcam_resolution_set` | `resolution`: `"720p"` / `"1080p"` | Camera resolution. The Slicer offers the switch only when `support_1080dpi` is true and `ipcam.resolution_supported` lists more than one value. |
| `xcam.xcam_control_set` | `module_name` (required), `control` (boolean), `enable` (boolean, same value), `print_halt` (boolean), `halt_print_sensitivity` (string) | Enable an AI-detection module. |
| `timelapse.wake` | — | Cloud → Printer: open the timelapse transfer socket now. Fixed `sequence_id` `"90000"`; MUST NOT be deduplicated ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)). A Printer that does not implement it answers `-19` `"unsupported command"`; one that implements it but cannot serve a transfer answers `-1`. |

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

No request fields. OrcaSlicer's Orca agent never sends it; another of its printer agents does, on that agent's cloud connect path. The Cloud sends it for an owner's or operator's printer-information request ([One printer](10-cloud-client.md#one-printer)) and relays it only from clients with the operator role. The schema's `vendor_backend` Core minimum requires it in `supported_commands`.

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

The Slicer offers the switch in its *Print Options* dialog when status `support_save_remote_print_file_to_storage` is `true` (it does not read that flag from the manifest), and sends the command only when the value changes. It reads the setting back only from `cfg` bit 19, so for an OPCP Printer it shows the value it last sent during the current run.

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

The channel belongs to the Printer, which may also let its owner choose it on the Printer itself. The Cloud sends `channel` only when the owner changes it through the Cloud, and the policy it sends on every connect ([Connecting](09-cloud-printer.md#connecting)) has none, so a reconnect never undoes a choice made on the Printer. A Printer applies and keeps the channel it is sent, and reports its current one as `update_channel` in the `local` block of [`system.get_settings`](#systemget_settings).

**Reply:** plain ack. **Errors:** `"unsupported command"` (`-19`) from a Printer that does not implement it; `-1` cannot apply or persist.

```json
{"system":{"command":"set_update_policy","sequence_id":"2000004712","enabled":false,"channel":"beta"}}
```

```json
{"system":{"command":"set_update_policy","sequence_id":"2000004712","result":"success","errno":0}}
```

### `system.set_settings`

Applies Cloud-editable device settings.\
Cloud → Printer · Level 7

Only the sections below are honoured; any other key is ignored. The settings shape is the reference implementation's; a Printer whose settings differ answers `-19` `"unsupported command"`.

| Field | Type | Required | Description |
|---|---|---|---|
| `camera.enabled` | boolean | No | Camera on/off. |
| `camera.source_type` | string | No | `"none"`, `"moonraker"`, `"mjpeg"` or `"snapshot"`. |
| `camera.source_url` | string | No | Camera source URL. |
| `camera.fps` | integer | No | Frame rate. |
| `camera.max_peers` | integer | No | Concurrent remote viewers. |
| `discovery.mdns_enabled` | boolean | No | mDNS advertising. |
| `discovery.ssdp_enabled` | boolean | No | SSDP advertising. |
| `moonraker_compat.enabled` | boolean | No | Reference-implementation compatibility API. |
| `devices` | object | No | Which firmware objects are the Printer's lights and fans, by slot. Applied at once, without a restart (below). |

**Reply:** data `applied`: `"restarting"`, `"deferred: <reason>"`, `"now"` or `"no change"`. `"now"` means every section applied at once without a restart; only a request whose sections all apply that way gets it, which today means `devices` alone. A request that mixes `devices` with a section that needs a restart reports the restart outcome, and `devices` still applies at once. **Errors:** `-19` no recognised section or invalid value, or `"unsupported command"` from a Printer that does not implement it; `-1` the Printer implements the command but cannot apply settings now; `-4` the Printer could not store the settings.

```json
{"system":{"command":"set_settings","sequence_id":"2000004713","camera":{"enabled":true,"fps":8},"discovery":{"mdns_enabled":false}}}
```

```json
{"system":{"command":"set_settings","sequence_id":"2000004713","result":"success","errno":0,"applied":"restarting"}}
```

**The `devices` section.** Each key is a slot. A slot in the request replaces that whole slot; a slot left out keeps what is stored.

| Slot | What it drives | Per tool |
|---|---|---|
| `chamber_light` | `system.ledctrl` `chamber_light` | No |
| `chamber_light2` | `system.ledctrl` `chamber_light2` | No |
| `toolhead_light` | `system.ledctrl` `toolhead_light` | Yes |
| `part_cooling_fan` | The part-cooling fan: `M106 P1`, status `cooling_fan_speed` | Yes |
| `aux_fan` | The auxiliary fan: `M106 P2`, `print_option` `aux_fan_speed`, status `big_fan1_speed` | No |
| `chamber_fan` | The chamber fan: `M106 P3`, `print_option` `chamber_fan_speed`, status `big_fan2_speed` | No |
| `hotend_fan` | The hotend fan's reading, status `heatbreak_fan_speed`; no command sets it | Yes |

A slot's value is one of:

| Value | Meaning |
|---|---|
| `{"mode": "name"}` | The Printer picks the slot's objects by their names in the firmware's configuration. |
| `{"mode": "hide"}` | The slot has no object: its command answers `-19` and its status field is left out. |
| `{"mode": "choose", "objects": [<object>, …]}` | These objects, switched together. For a slot that is not per tool. |
| `{"mode": "choose", "tools": {"*" \| "T<n>": [<object>, …]}}` | For a per-tool slot. A tool's objects are those under `"*"` plus those under its own key; `T0` is the first tool. A client sends every tool key of the slot. |

An `<object>` is the firmware's name for an object. For Klipper it is the configuration section, such as `output_pin Light`, `neopixel T0_leds` or `fan`, and the name after the type matches `^[A-Za-z0-9_.-]+$`. Each object name is at most 64 characters, each list at most 16 objects, a slot at most 16 tool keys, and the serialized `devices` value at most 8 KiB, both in the request and once it is merged with the stored mapping. One object serves one slot.

A refused `devices` section is answered `-19` with two data fields: `field`, the slot or tool at fault as `devices.<slot>` or `devices.<slot>.<tool>`, and `object`, the object at fault when there is one. While the firmware is not connected, the Printer checks only the section's shape and stores it; the problems show in `system.get_settings` once the firmware connects.

```json
{"system":{"command":"set_settings","sequence_id":"2000004715","devices":{"chamber_light":{"mode":"choose","objects":["output_pin Light"]},"toolhead_light":{"mode":"choose","tools":{"T0":["neopixel T0_leds"],"T1":["neopixel T1_leds"]}}}}}
```

```json
{"system":{"command":"set_settings","sequence_id":"2000004715","result":"success","errno":0,"applied":"now"}}
```

```json
{"system":{"command":"set_settings","sequence_id":"2000004716","result":"fail","errno":-19,"reason":"neopixel T9_leds is not on this printer","field":"devices.toolhead_light.T1","object":"neopixel T9_leds"}}
```

### `system.get_settings`

Returns the current Cloud-editable settings.\
Cloud → Printer · Level 7

No request fields. MUST NOT be served from a duplicate cache.

**Reply:** data `settings` (same shape as `set_settings`, with the stored `devices` section) and a read-only `local` block: `camera_webrtc_enabled` (boolean), `update_enabled` (boolean, always `false`: the Printer service installs an update only when a person asks; it is still sent because Clouds that read it as an automatic-updates switch require it), `update_channel` (string), `connector_version` (string), the optional `camera_source_available` (boolean), and the optional update fields below.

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

`camera_source_available` says whether the Printer could turn its camera on with its current camera settings. It is `false` for source type `"none"`, and for `"moonraker"` when the webcam list names no enabled stream and no local stream answers. It is `true` for an `"mjpeg"` or `"snapshot"` source with an address, even one that is down. A Printer MAY omit it while the camera is on, or when it cannot tell within its reply time. A missing field means unknown, and a Cloud MUST NOT read it as `false`. The value may come from a recent check of the camera source; that check is an observation of the camera, not the duplicate cache that [What a Printer must do](#what-a-printer-must-do) item 10 forbids.

`local.devices` describes the Printer's lights and fans for an editor of the `devices` section. It and `settings.devices` come from one snapshot of the mapping.

| Field | Type | Description |
|---|---|---|
| `known` | boolean | The Printer has read its firmware's objects. `false` while the firmware is not connected, and `objects` is then empty. |
| `revision` | integer | Identifies the mapping in force; it changes whenever the mapping does. |
| `truncated` | boolean | Parts of the block were left out to keep it within 16 KiB (below). |
| `tools` | array of strings | The tools, `"T0"`, `"T1"`, … |
| `problems` | array of `{code}` | Problems with the whole stored section. |
| `objects` | array of objects | The firmware's light and fan objects: `name` (as an `<object>` above), `type`, `kind` (`"light"`, `"fan"` or `"either"`), `auto` (`true` for a fan the firmware runs by itself), `pwm` (`true` when it takes a level, not only on and off), `eligible` (the slots it can fill), and, when they apply, `tool`, `slot` (the slot it is on) and `problem`. |
| `slots` | object | Per slot: `shown` (boolean), `mode`, `tools` (for each tool key, or `"*"`, the objects it drives as `{name, source}`, with `source` `"chosen"`, `"role"`, `"alias"` or `"klipper"`), `problems` (`{code, object?, tool?}`), and, when entries were left out, `more` (for each tool key, how many further objects) and `more_tools` (how many tools). |

The problem codes are `missing_object` (a chosen object is not in the firmware), `wrong_type` (it cannot fill that slot), `used_by_other_slot`, `unknown_tool`, `unsafe_name`, `klipper_not_connected` and `invalid_stored_entry` (a stored slot, or the whole stored section, that cannot be used; it is left out of the mapping in force).

The whole `local.devices` is at most 16 KiB. Past that, the Printer leaves out, in this order, objects on no slot, objects on a slot, a slot's problems after the first, a slot's objects after the first for each tool (counted in `more`), and last the entries of whole tools from the highest down (counted in `more_tools`), and it sets `truncated`. It never leaves out a slot's `shown` and `mode`, nor `settings.devices`. An editor offers to add an object by its name while `known` is `false` or `truncated` is `true`.

```json
{"system":{"command":"get_settings","sequence_id":"2000004714"}}
```

```json
{"system":{"command":"get_settings","sequence_id":"2000004714","result":"success","errno":0,"settings":{"camera":{"enabled":false,"source_type":"mjpeg","source_url":"http://192.0.2.10/webcam/?action=stream","fps":8,"max_peers":2},"discovery":{"mdns_enabled":true,"ssdp_enabled":true},"moonraker_compat":{"enabled":false}},"local":{"camera_webrtc_enabled":true,"update_enabled":false,"update_channel":"stable","connector_version":"1.4.2","camera_source_available":true,"update_busy":false,"update_last_check":1794816000,"update_last_outcome":"up_to_date","update_latest_version":"1.4.2"}}}
```

The `devices` part of a reply from a printer with two tools whose chamber light the owner chose, whose toolhead lights were found by their names, and whose fans have no names the Printer knows:

```json
{"settings":{"devices":{"chamber_light":{"mode":"choose","objects":["output_pin Light"]}}},"local":{"devices":{"known":true,"revision":4,"truncated":false,"tools":["T0","T1"],"problems":[],"objects":[{"name":"output_pin Light","type":"output_pin","kind":"light","auto":false,"pwm":false,"eligible":["chamber_light","chamber_light2","toolhead_light"],"slot":"chamber_light"},{"name":"neopixel T0_leds","type":"neopixel","kind":"light","auto":false,"pwm":true,"eligible":["chamber_light","chamber_light2","toolhead_light"],"tool":"T0","slot":"toolhead_light"},{"name":"neopixel T1_leds","type":"neopixel","kind":"light","auto":false,"pwm":true,"eligible":["chamber_light","chamber_light2","toolhead_light"],"tool":"T1","slot":"toolhead_light"}],"slots":{"chamber_light":{"shown":true,"mode":"choose","tools":{"*":[{"name":"output_pin Light","source":"chosen"}]},"problems":[]},"toolhead_light":{"shown":true,"mode":"name","tools":{"T0":[{"name":"neopixel T0_leds","source":"alias"}],"T1":[{"name":"neopixel T1_leds","source":"alias"}]},"problems":[]},"chamber_light2":{"shown":false,"mode":"name","tools":{},"problems":[]},"part_cooling_fan":{"shown":false,"mode":"name","tools":{},"problems":[]},"aux_fan":{"shown":false,"mode":"name","tools":{},"problems":[]},"chamber_fan":{"shown":false,"mode":"name","tools":{},"problems":[]},"hotend_fan":{"shown":false,"mode":"name","tools":{},"problems":[]}}}}}
```

## Macros

### `info.get_macros`

Lists the firmware macros a person can run.\
Cloud → Printer · Level 7

The Cloud sends it for the macro list of its web dashboard, to a Printer that advertises the connector capability `macros` ([Capabilities](09-cloud-printer.md#capabilities)). A macro runs as [`print.gcode_line`](#printgcode_line): its name, then optional `NAME=VALUE` parameters separated by spaces.

No request fields.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `macros` | array of object | Yes | The macros a person can run, sorted by `name`; `[]` when there are none. At most 200. |
| `macros[].name` | string | Yes | The command that runs the macro: 1–64 characters, upper-case letters, digits and `_`. |
| `macros[].description` | string | Yes | The macro's description on one line, at most 160 characters; `""` when it has none. |
| `macros[].params` | array of object | No | The parameters the Printer finds the macro reading, at most 8, in the order they first appear in it. Absent when it finds none. |
| `macros[].params[].name` | string | Yes | Parameter name: 1–32 characters, upper-case letters, digits and `_`. |
| `macros[].params[].default` | string | No | The macro's own default for the parameter, at most 64 characters, when it is a literal value. A client shows it as a hint; a parameter the user leaves empty is not sent. |
| `truncated` | boolean | Yes | `true` when the reply leaves out a macro or parameter the Printer has, or shortens a description or default, to keep within these limits. |

A Printer leaves out the macros that are not meant to be run by hand: names that begin with `_`, the usual mark of a helper macro, and the macros behind its own commands, which expect the arguments of those commands. It never shortens a name, which would run another command: a macro or parameter whose name breaks the rules above is left out. The whole serialized reply MUST stay within 48 KiB, so that it fits one packet on the Cloud leg with room to spare ([Report size](09-cloud-printer.md#report-size)); a Printer with more than fits leaves out macros from the end of the sorted list.

**Errors:** `-6020` while the Printer cannot read its macros from the firmware: it has no connection to it, or the connection is still starting. `"unsupported command"` (`-19`) from a Printer that does not implement it.

```json
{"info":{"command":"get_macros","sequence_id":"2000004720"}}
```

```json
{"info":{"command":"get_macros","sequence_id":"2000004720","result":"success","errno":0,"macros":[{"name":"LIGHTS_ON","description":"Case light on"},{"name":"PURGE","description":"","params":[{"name":"LENGTH","default":"30"},{"name":"TEMP"}]}],"truncated":false}}
```

> **Reference implementation.** OrcaSonar builds the list from what it read when Klipper connected: the `gcode_macro` objects of `objects/list`, and the description and template of each from `configfile.settings`. Klipper's default description, `G-Code macro`, becomes `""`. It leaves out the names that begin with `_` and `ORCA_`, the prefix of the macros its commands run ([Commands outside the manifest and printer macros](appendix-d-reference-implementation.md#commands-outside-the-manifest-and-printer-macros)); `T<n>` macros stay in the list. It finds the parameters as `params.NAME`, `params['NAME']` or `params["NAME"]` in the template, and a default as a number or quoted string in a `|default(…)` right after one. It answers `-6020` until Klipper is connected and those reads are done.

## Commands outside the levels

These commands belong to no level: the Slicer sends them only through its other printer agents, or only behind status fields, capability bits or `model_id`s that an OPCP Printer does not report, and the last three are schema entries that nothing sends. A Printer that implements one follows its entry below; a Printer that does not answers it `errno -19` `"unsupported command"` and leaves it out of `supported_commands` ([What a Printer must do](#what-a-printer-must-do), item 11).

### `print.skip_objects`

Skips objects of the running print.\
Slicer → Printer · outside the levels

The Slicer offers it only when the printer reports the part-skip bit (`fun` bit 49).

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

Homes or centres the toolhead.\
Slicer → Printer · outside the levels

No request fields. The Slicer uses it only when the printer reports the MQTT-homing bit (`fun` bit 32); otherwise "Home" sends `gcode_line` `"G28\n"` (`"G28 X\n"` while printing).

**Reply:** plain ack. **Errors:** `-19` while printing.

```json
{"print":{"command":"back_to_center","sequence_id":"20038"}}
```

```json
{"print":{"command":"back_to_center","sequence_id":"20038","result":"success","errno":0}}
```

> **Reference implementation.** Without a vendor macro, OrcaSonar also refuses the move with `-19` while a print is paused and when X and Y are not homed.

### `print.select_extruder`

Switches the active tool on multi-tool printers.\
Slicer or Cloud → Printer · outside the levels

The Slicer offers its extruder switch behind the bit-field status form. The Cloud relays the command from owners and operators ([Publishing commands](10-cloud-client.md#publishing-commands)), and its web dashboard offers a tool switch only while the manifest flag `support_tool_select` is `true` ([Capability flags the Cloud reads](04-status-reporting.md#capability-flags-the-cloud-reads)).

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | Tool index, ≥ 0 and below the tool count. |

A Printer MUST refuse the switch while a job is printing or paused, because a job that resumes on another tool is spoiled. It MUST also refuse it for a tool it has no way to switch to, rather than acknowledge a switch that did nothing.

**Reply:** plain ack. **Errors:** `-19` index out of range, fewer than two tools, a job printing or paused, or a tool the Printer cannot switch to.

```json
{"print":{"command":"select_extruder","sequence_id":"20042","extruder_index":1}}
```

```json
{"print":{"command":"select_extruder","sequence_id":"20042","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar runs the tool's `T<n>` command, and counts it as present when Klipper has a `gcode_macro T<n>` object or its `gcode/help` lists `T<n>`, both read once per Klipper connection. Until `gcode/help` has been read, it refuses a tool that has no such macro. It also refuses the switch until the job state of the current Klipper connection has been read, since after a reconnect a print may still be running.

### `print.set_extrusion_length`

Extrudes or retracts on one tool.\
Slicer → Printer · outside the levels

The Slicer uses it only when the printer's status frames use the bit-field status form (a `print` object that carries all of `cfg`, `fun`, `aux` and `stat`); otherwise the extruder jog sends `xyz_ctrl` with `axis: "E"` and `distance` `10`.

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | Tool index, ≥ 0. |
| `length` | integer | Yes | Millimetres; the Slicer sends `10` and `-10`. |

**Reply:** plain ack.

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","extruder_index":0,"length":-10}}
```

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","result":"success","errno":0}}
```

> **Reference implementation.** OrcaSonar acks `success` with no effect when the firmware defines no extrusion macro, and answers a fractional `length` `-19`.

### `print.project_prepare`

Prepares a cloud job on another agent's path. Not used with Orca printers.\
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
Slicer → Printer · outside the levels (X1- and O-series models only)

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `mode` | integer | No | Calibration mode. |
| `filaments` | array of object | Yes | Per slot: `tray_id`, `ams_id`, `slot_id`, `extruder_id`, `nozzle_id`, `bed_temp`, `nozzle_temp`, `filament_id`, `setting_id`, `nozzle_diameter` (string), `max_volumetric_speed` (string). |

**Reply:** plain ack. **Errors:** reply errors carry a `reason` the Slicer shows, for this command and for `flowrate_cali`: `"invalid nozzle_diameter"`, `"nozzle_diameter is not supported"`, `"nozzle_diameter is not matched"`, `"invalid handle_flowrate_cali param"` and `"generate auto filament cali gcode failure"` map to fixed messages, any other text is shown as is. A failure reply without `reason` is not shown.

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","nozzle_diameter":"0.4","mode":0,"filaments":[{"tray_id":2,"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","nozzle_diameter":"0.4","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"extrusion_cali","sequence_id":"20060","result":"success","errno":0}}
```

</details>

### `print.extrusion_cali_get_result`

Fetches the result of the last pressure-advance run.\
Slicer → Printer · outside the levels (X1- and O-series models only)

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |

**Reply:** data `nozzle_diameter` (string) and `filaments[]` with `filament_id`, `setting_id`, `ams_id`, `slot_id`, `tray_id`, `extruder_id`, `nozzle_id`, `k_value`, `n_coef`, `confidence` (integer).

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","result":"success","errno":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","setting_id":"","ams_id":0,"slot_id":2,"tray_id":2,"k_value":"0.038","n_coef":"0.000","confidence":0}]}}
```

</details>

### `print.extrusion_cali_sel`

Selects a stored entry for a slot. Sent only on other agents' paths.\
Slicer → Printer · outside the levels

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `cali_idx` | integer | Yes | Entry index. |
| `tray_id`, `ams_id`, `slot_id` | integer | No | Slot address. |
| `filament_id` | string | No | Filament id. |
| `nozzle_diameter` | string | No | `"0.4"`. |

**Reply:** plain ack.

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","tray_id":2,"ams_id":0,"slot_id":2,"cali_idx":3,"filament_id":"OFDSrzZ8","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","result":"success","errno":0}}
```

</details>

### `print.flowrate_cali`

Starts flow-ratio calibration.\
Slicer → Printer · outside the levels (X1- and O-series models only)

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |
| `tray_id` | integer | No | First slot. |
| `filaments` | array of object | Yes | Non-empty. Per slot: `tray_id`, `ams_id`, `slot_id`, `extruder_id`, `bed_temp`, `nozzle_temp`, `filament_id`, `setting_id`, `def_flow_ratio` (string), `max_volumetric_speed` (string). |

**Reply:** plain ack. **Errors:** as for [`print.extrusion_cali`](#printextrusion_cali): a `reason` the Slicer shows.

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","tray_id":2,"nozzle_diameter":"0.4","filaments":[{"tray_id":2,"ams_id":0,"slot_id":2,"extruder_id":0,"bed_temp":60,"nozzle_temp":220,"filament_id":"OFDSrzZ8","setting_id":"","def_flow_ratio":"0.980000","max_volumetric_speed":"12.000000"}]}}
```

```json
{"print":{"command":"flowrate_cali","sequence_id":"20066","result":"success","errno":0}}
```

</details>

### `print.flowrate_get_result`

Fetches flow-ratio results.\
Slicer → Printer · outside the levels (X1- and O-series models only)

<details>
<summary>Request, reply and examples</summary>

| Field | Type | Required | Description |
|---|---|---|---|
| `nozzle_diameter` | string | Yes | `"0.4"`. |

**Reply:** data `nozzle_diameter` (string) and `filaments[]` with `tray_id`, `filament_id`, `setting_id`, `flow_ratio` (string), `confidence` (integer).

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","nozzle_diameter":"0.4"}}
```

```json
{"print":{"command":"flowrate_get_result","sequence_id":"20067","result":"success","errno":0,"nozzle_diameter":"0.4","filaments":[{"tray_id":2,"filament_id":"OFDSrzZ8","setting_id":"","flow_ratio":"0.975","confidence":1}]}}
```

</details>

### `system.set_door_stat`

Sets the door-open behaviour.\
Slicer → Printer · outside the levels

The Slicer offers the door check only when status `fun` bit 12 is set, which it reads only in the bit-field status form, and reads the setting back from `cfg` bits 20–21; an OPCP Printer that omits them never receives this command.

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

`system.bind` (`access_code` string), `system.connect` and `system.disconnect` are defined in the message schema for a cloud-binding profile but have no implementation: the Slicer never sends them and the reference Printer answers `errno -19`. Binding to the Cloud is specified in [Pairing](09-cloud-printer.md#pairing) and does not use these commands.

## Device-layer messages a Printer still receives

OrcaSlicer's device layer builds the commands for all of the Slicer's printer agents. The Orca agent rewrites only the commands listed in [Appendix A](appendix-a-slicer-compatibility.md#commands) and gates `print.ams_*` on advertised capabilities; everything else reaches the Printer as the device layer builds it. The table lists the messages a Printer receives from OrcaSlicer in that form and how to answer each; commands the protocol does not define at all are in the [next section](#device-layer-commands-outside-the-protocol).

| Message | Sent when | How the Printer should respond |
|---|---|---|
| `pushing.pushall` `{version: 1, push_target: 1}` | connect; whenever a difference cannot be merged; when the print-send dialog opens for a printer without a LAN session; and, while the user is signed in, as the keep-alive of [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) | Publish a full `print.push_status` (`msg: 0`), not an acknowledgement ([`pushing.pushall`](#pushingpushall)) |
| `pushing.start` (device layer, own id) | while the user is signed in, as the silence probe of [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness), unless the status carried `support_mqtt_alive: true` | Answer `errno -19` `"unsupported command"`, as for any command outside the protocol; the Slicer ignores the answer, and a Printer that reports `support_mqtt_alive: true` never receives it ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)) |
| `info.get_version` | connect, again when `online.version` changes or `upgrade_state.dis_state` becomes 3, and when the print-send or firmware pages refresh | Reply with `module[]` entries that pass the Slicer's check, or it re-requests the version ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)) |
| `system.get_access_code` | not sent by the Orca agent; sent on other agents' cloud paths, and by the Cloud for an owner's or operator's printer-information request | Reply with `access_code` (the reference implementation answers on any path; [`system.get_access_code`](#systemget_access_code)) |
| `print.extrusion_cali_get` `{filament_id, nozzle_diameter[, extruder_id, nozzle_id, nozzle_pos, nozzle_sn]}` | the history dialog of *Manage result* loads, or a status report's `cali_version` changes; both need `cali_version` ≥ 0, so a Printer that omits it never receives the command ([Calibration](#calibration)) | Reply with `filaments: []` and `result: "success"` when there is no table |
| `print.set_fan` `{fan_index, speed}` (`speed` a percentage in steps of 10), `print.set_airduct` `{modeId, submode}` | user changes a fan or the airduct mode: `set_fan` only when the status carries all four of `cfg`, `fun`, `aux`, `stat`, `set_airduct` only when it also carries `device.airduct` | Implement them, or do not send all four keys; without them the Slicer uses `gcode_line` `"M106 P{fan} S{0-255} \n"` (`P1` part cooling, `P2` auxiliary, `P3` chamber) |
| `print.extrusion_cali_sel` `{ams_id, slot_id, tray_id, cali_idx, filament_id, nozzle_diameter}` | not sent by the Orca agent: the slot dialog sends it only on other agents' paths ([`print.extrusion_cali_sel`](#printextrusion_cali_sel)) | Apply it or answer `errno: -19` |
| `print.gcode_line` | the fan fallback above (`M106 P{fan} S{0-255} \n`, as the device layer builds it), and the Orca agent's own `"G28\n"` / `"G28 X\n"` (home), `"G29\n"` (bed levelling) and `"G90\n"`. The Orca agent never sends the `M620`, `M1002` or `M211` sequences of other agents | Set the fan that a one-line fan script names, or answer `-19` for a fan you do not report ([`print.gcode_line`](#printgcode_line)); run other scripts as far as the firmware understands them, and answer `result: "fail"` otherwise |

## Device-layer commands outside the protocol

The Slicer can emit these commands when a printer reports the capability or status fields that enable them. They are not part of OPCP: a Printer answers them `errno -19` "unsupported command", as it answers every command it does not implement ([What a Printer must do](#what-a-printer-must-do), item 11), and the Cloud does not relay them. The Slicer's Orca agent refuses the `print.ams_*` ones locally unless the Printer lists them in `supported_commands`, and shows the user a "not supported" notice; it sends the others, and the user sees only that the control has no effect.

| Command | Slicer feature |
|---|---|
| `print.set_fan` (`fan_index`: an air-duct part id from status `device.airduct`; `speed`: 0–100 in steps of 10) | Fan control when status frames use the bit-field status form (`cfg`, `fun`, `aux`, `stat`) |
| `print.set_airduct` (`modeId`, `submode`) | Air-duct mode |
| `print.set_against_continued_heating_mode` (`enable`) | Heating protection |
| `print.close_air_filt` | Air purification off |
| `print.ams_filament_drying` (`ams_id`, `mode`, `filament`, `temp`, `duration`, …) | Feeder drying start/stop |
| `print.ams_reset` | Feeder reset |
| `print.get_auto_nozzle_mapping` | Nozzle mapping |
| `print.nozzle_holder_ctrl`, `print.nozzle_info_confirm`, `print.holder_nozzle_refresh` | Nozzle rack |
| `camera.ipcam_cap_pic_set` (`control`) | Snapshot on error |
| `camera.ipcam_get_media_info`, `camera.ipcam_delete_oldest_timelapse` (`storage`, `total_layer`) | Timelapse storage check |
| `upgrade.mc_for_ams_firmware_upgrade`, `upgrade.wtm_upgrade` | Accessory firmware |
| `print.<command>` with `err_index`, `err_ignored`, `rm_idx` | Echo of a printer-requested "proceed" action |

> **Reference implementation.** OrcaSonar implements `print.set_fan` for `fan_index` 1 to 3 ([Fans, lights and speed](appendix-d-reference-implementation.md#fans-lights-and-speed)). It answers each of the others, and `print.extrusion_cali_sel`, `system.bind`, `system.connect` and `files.upload` on the LAN, with `-19` `"unsupported command"`.

## Implementation checklist

- [ ] Implement the commands of every level you claim, from the Level column of the [summary](#summary): at least level 2 (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, the outbound `print.push_status`) and, for a usable printer, level 3 (`print.pause`, `print.resume`, `print.stop`, `print.set_bed_temp`, `print.set_nozzle_temp`, `print.xyz_ctrl`, `print.gcode_line`, …) and level 4 (`print.gcode_file`, `files.list`, `files.metadata`, `files.delete`).
- [ ] Answer `pushing.pushall` with a `msg: 0` status frame carrying your own `sequence_id`.
- [ ] Return `module[]` from `info.get_version` with `name` and `sw_ver` on every entry and `sn` on every entry other than `ota` and `xm`.
- [ ] Return the capability manifest from `info.get_capabilities`, listing in `supported_commands` only commands you accept, and every one of them apart from the Cloud-gated ones [rule 8](#what-a-printer-must-do) names, and the `fms` / `filament_slots` / `filament_mapping` features.
- [ ] With a `vendor_backend` manifest at `Core`, implement and list `system.get_access_code`.
- [ ] Answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` and `system.get_settings` from current state, never from a duplicate cache.
- [ ] Treat `xyz_ctrl` `distance` as millimetres and `dir` as already corrected for machine kinematics.
- [ ] Report a gate signal (a `support_*` flag, `cali_version`, `upgrade_state`) only for a control you implement; [Capability flags the Slicer reads](04-status-reporting.md#capability-flags-the-slicer-reads) gives the effect of each flag.
- [ ] Treat any `gcode_line` containing `M112` as an emergency stop that bypasses queued work.
- [ ] Expect fan changes as `gcode_line` `M106 P<1|2|3> S<0-255>`, and interpret `P` yourself (`P2` auxiliary, `P3` chamber), unless your status frames use the bit-field status form. Set the fan a one-line fan script names, answer `-19` for a fan you do not report, and never hand such a line to a firmware `M106` that ignores `P`.
- [ ] Answer `system.ledctrl` for `toolhead_light` with the active tool's light, and a node without a light, such as `work_light` on a Printer without one, with `-19`.
- [ ] Use `set_ctt` / `ams_change_filament` `errno -2`/`-4` only with the meanings the [Error model](03-message-envelope.md#error-model) gives them.
- [ ] Answer every command you do not implement, including the [device-layer commands outside the protocol](#device-layer-commands-outside-the-protocol), with `errno -19`.
- [ ] If you advertise `console_stream`: set `hibernate` too, send `event.console.output` on the Cloud leg only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`, with every line the firmware prints and none of the commands, at most 50 lines and 8 KiB per message and 10 messages in any 10 s, dropping the oldest unsent lines over that.
- [ ] If you implement `print.select_extruder`: refuse it with `-19` while a job is printing or paused and for a tool you cannot switch to.
- [ ] If you advertise the connector capability `macros`: answer `info.get_macros` with the macros a person can run, sorted by name, at most 200, with names, descriptions, parameters and defaults within their limits, the whole reply within 48 KiB, and `truncated` when anything was cut.
- [ ] If the Printer uses the Cloud: implement `timelapse.wake`, `system.set_update_policy`, `system.set_settings`, `system.get_settings` or answer them `-19` `"unsupported command"`.
- [ ] If the Cloud is to stop your status reports while nobody watches: advertise `hibernate` in the connector capability map, start every Cloud session awake, honour `pushing.hibernate` / `pushing.awake` on the Cloud channel whatever band their `sequence_id` is in and answer them `-19` on the LAN, and keep replies and `pushing.pushall` answers flowing while hibernating. Without `hibernate`, answer both `-19`, as any command you do not implement.
