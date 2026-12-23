# Command reference

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter is the catalogue of commands: every command the protocol defines, and the commands outside it that a Printer may receive and refuses. A Printer needs it from level 2 on. Find a command in the [summary](#summary) and follow its link. The sections hold the commands of levels 2 to 6 in level order, then the [commands outside the levels](#commands-outside-the-levels) and the [commands outside the protocol](#commands-outside-the-protocol); what else each level needs is in the [Implementation guide](implementation-guide.md). The filament, file and camera commands are specified in [Filament system](06-filament.md), [Files and print jobs](07-files-and-print-jobs.md#file-commands-and-transfers) and [Camera](08-camera.md#camera-control-commands); this chapter only summarises them.

## What a Printer must do

1. MUST, for level 2, answer `pushing.pushall` with a full status frame, answer `info.get_version` and `info.get_capabilities`, and publish `print.push_status` ([Session and synchronisation](#session-and-synchronisation)).
2. MUST, for level 3, implement [print control](#print-control), [motion and temperature](#motion-and-temperature), [G-code passthrough](#g-code-passthrough), [fans, lights and speed](#fans-lights-and-speed) and the [error-dialog commands](#error-dialog), and every gated level-3 command, such as a [`print.print_option`](#printprint_option) field, a [`print.set_fan`](#printset_fan) fan, an [update confirm](#upgradeupgrade_confirm) or a [consistency confirm](#upgradeconsistency_confirm), whose gate signal you report ([Summary](#summary)).
3. MUST, for level 4, implement [`print.project_file`](#printproject_file) and [`print.gcode_file`](#printgcode_file), the file commands `files.space`, `files.list`, `files.metadata` and `files.delete`, [`info.get_print_history`](#infoget_print_history), and the byte transfers: download, and uploads with their commit ([Files](#files)).
4. MUST, for level 5, implement `print.ams_filament_setting` when you report `support_filament_slots` (including its `cols`/`ctype` manual multicolour metadata when you also report `support_manual_multicolor`), the feeder commands when you report `support_fms`, `filament_mapping` on `print.project_file` and `print.gcode_file` when you report `support_filament_mapping`, and `print.ams_filament_drying` for every unit whose topology entry has `dryer` `true` when you report `support_remote_dry` ([Filament](#filament)).
5. SHOULD, for level 6, implement the `camera.*` command of every camera setting you have and `xcam.xcam_control_set` for your AI detectors ([Camera and AI detection](#camera-and-ai-detection)).
6. MUST answer `pushing.pushall`, `info.get_version` and `info.get_capabilities` from current state, never from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).
7. MUST answer every command you do not implement, including a gated command whose gate you do not meet and the commands OPCP does not define, with `result -19` ([Summary](#summary), [Commands outside the levels](#commands-outside-the-levels), [Commands outside the protocol](#commands-outside-the-protocol)).
8. SHOULD treat `print.emergency_stop`, and a `print.gcode_line` script that contains `M112`, as an emergency stop that bypasses queued work and any command rate limit, and never refuse one because a job is running ([`print.emergency_stop`](#printemergency_stop), [`print.gcode_line`](#printgcode_line)).
9. SHOULD report which fans `print.set_fan` sets: the printer-wide ones, `fan_index` `2` and `3`, with the manifest flags `support_aux_fan` and `support_chamber_fan`, and whether each tool has a part-cooling fan, `fan_index` `1`, in its topology entry's `part_fan` ([`print.set_fan`](#printset_fan)).
10. MUST, when you report `support_air_purification` `1` or more, implement [`print.close_air_filt`](#printclose_air_filt): report `stg_cur` `66` while you purify the chamber air after a print and stop the purification on that command, and change nothing when it arrives outside stage `66`.
11. MUST use `result` for the command outcome independently of any related device condition ([Error model](03-message-envelope.md#error-model)).
12. MUST, when you implement `print.select_extruder`, refuse it while a job is in progress (`PREPARE`, `SLICING`, `RUNNING` or `PAUSE`) and for a tool you cannot switch to ([`print.select_extruder`](#printselect_extruder)).
13. MUST refuse [`print.home`](#printhome), [`print.xyz_ctrl`](#printxyz_ctrl), [`print.set_extrusion_length`](#printset_extrusion_length) and [`print.motors_off`](#printmotors_off) with `result -19` in the job states their entries name, and report how a homing ends in `home_state`.
14. SHOULD leave the firmware's coordinate modes as they were after a jog, a move to a position or an extrusion, whether it ran or was refused ([`print.xyz_ctrl`](#printxyz_ctrl)).
15. MUST, with more than 15 tools, report `support_tool_select` `false`, refuse `print.select_extruder` for every tool, and refuse with `result -19` every command that names a tool other than 0 in `extruder_index` or `extruder_id`, and every `filament_mapping` entry whose slot cannot reach tool 0, whether or not it names a tool ([Tool status](04-status-reporting.md#tool-status), [Mapping rules](06-filament.md#mapping-rules)).
16. MUST answer `info.get_print_history` from all the history you keep, never from a cached copy, within 48 KiB, with its query fields `filter`, `status`, `since`, `until` and `offset` applied and `total` given ([`info.get_print_history`](#infoget_print_history)).
17. MUST implement each command outside the levels whose gate you report: `print.skip_objects`, the pressure-advance and flow-ratio calibration commands and `system.set_door_stat` when you report their manifest flags `true`, `print.extrusion_cali_sel` when you report `cali_version`, and `system.ext_cmd` when your manifest lists an extension that takes commands ([Commands outside the levels](#commands-outside-the-levels)).
18. MUST implement each optional level-4 request whose manifest flag you report `true`: `paths` on `files.delete` and `files.metadata` with `support_files_batch` ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)), and [`info.delete_print_history`](#infodelete_print_history) with `support_print_history_delete`.
19. MUST refuse `print.project_file` and `print.gcode_file` with `result` `-19` while `upgrade_state.consistency_request` is `true`, while `upgrade_state.force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), even when `consistency_request` is absent or `false`, and when it reports `support_consistency_recovery` `true` MUST accept `upgrade.consistency_confirm` only for an outstanding request with no mandatory update or update in progress; a `result` `0` reply accepts the command and does not mean repaired, and the client refreshes versions through `info.get_version` ([Firmware and upgrade](#firmware-and-upgrade)).
20. MUST, when it reports `support_airflow_control` `true`, implement `print.set_airflow` as its entry defines: accept only a mode advertised in `device.airflow.modes[]`, accept `cooling_filter_enabled` only with mode `cooling` when `support_cooling_filter` is `true`, refuse invalid or unsupported requests `-19`, and report the effective `device.airflow` state after the numeric ack; keep fixed fan indices, `fan_gear`, fan speed strings and air purification unchanged ([`print.set_airflow`](#printset_airflow)).

## Summary

One row per command, ordered by level and, within a level, by section; the commands outside the levels come last. The command name links to its entry.

| Command | Level | Direction | Schema | Gate |
|---|---|---|---|---|
| [`pushing.pushall`](#pushingpushall) | 2 | S→P | Yes | — |
| [`info.get_version`](#infoget_version) | 2 | S→P | Yes | — |
| [`info.get_capabilities`](#infoget_capabilities) | 2 | S→P | Yes | — |
| [`print.push_status`](#printpush_status) | 2 | P→S | Yes | — |
| [`event.client.connected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | Yes | — |
| [`event.client.disconnected`](#eventclientconnected--eventclientdisconnected) | 2 (optional) | P→S | Yes | — |
| [`print.pause`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.resume`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.stop`](#printpause--printresume--printstop) | 3 | S→P | Yes | — |
| [`print.emergency_stop`](#printemergency_stop) | 3 | S→P | Yes | — |
| [`print.clean_print_error`](#printclean_print_error) | 3 | S→P | Yes | status `print_error` > 0 and not the cancel code `0x0300400C`, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.idle_ignore`](#printidle_ignore--printignore) | 3 | S→P | Yes | status `print_error` > 0 and not the cancel code `0x0300400C`, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.ignore`](#printidle_ignore--printignore) | 3 | S→P | Yes | status `print_error` > 0 and not the cancel code `0x0300400C`, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`system.uiop`](#systemuiop) | 3 | S→P | Yes | status `print_error` > 0 and not the cancel code `0x0300400C`: sent when the user dismisses the error |
| [`print.buzzer_ctrl`](#printbuzzer_ctrl) | 3 | S→P | Yes | status `print_error` > 0 and not the cancel code `0x0300400C`, for a code whose actions the client knows ([Error dialog](#error-dialog)) |
| [`print.set_bed_temp`](#printset_bed_temp) | 3 | S→P | Yes | — |
| [`print.set_nozzle_temp`](#printset_nozzle_temp) | 3 | S→P | Yes | — |
| [`print.set_ctt`](#printset_ctt) | 3 | S→P | Yes | `support_chamber_temp_edit` `true` or `{min, max}` (manifest or status) |
| [`print.xyz_ctrl`](#printxyz_ctrl) | 3 | S→P | Yes | — |
| [`print.home`](#printhome) | 3 | S→P | Yes | — |
| [`print.set_extrusion_length`](#printset_extrusion_length) | 3 | S→P | Yes | — |
| [`print.motors_off`](#printmotors_off) | 3 | S→P | Yes | — |
| [`print.gcode_line`](#printgcode_line) | 3 | S→P | Yes | — |
| [`print.print_speed`](#printprint_speed) | 3 | S→P | Yes | — |
| [`print.print_option`](#printprint_option) | 3 | S→P | Yes | one flag per field: `auto_recovery` `support_auto_recovery_step_loss`, `sound_enable` `support_prompt_sound`, `filament_tangle_detect` `support_filament_tangle_detect`, `auto_switch_filament` `support_filament_backup` (manifest or status); `nozzle_blob_detect` `support_nozzle_blob_detect`, `air_print_detect` `support_air_print_detect`, `idle_heating_protection` `support_idle_heating_protection`, `air_purification` `support_air_purification` `1` or more (manifest) ([`print.print_option`](#printprint_option)) |
| [`print.set_fan`](#printset_fan) | 3 | S→P | Yes | per `fan_index`: `1` unless the current tool's `part_fan` in the manifest's `topology.tools[]` is `false`; `2` and `3` with the manifest flags `support_aux_fan` and `support_chamber_fan` ([`print.set_fan`](#printset_fan)) |
| [`print.set_airflow`](#printset_airflow) | 3 | S→P | Yes | manifest flag `support_airflow_control` `true`, for a mode advertised in status `device.airflow.modes[]`; `cooling_filter_enabled` additionally requires manifest flag `support_cooling_filter` `true` and mode `cooling` ([Airflow](04-status-reporting.md#airflow)) |
| [`print.close_air_filt`](#printclose_air_filt) | 3 | S→P | Yes | manifest flag `support_air_purification` `1` or more, while status `stg_cur` is `66` ([`print.close_air_filt`](#printclose_air_filt)) |
| [`system.ledctrl`](#systemledctrl) | 3 | S→P | Yes | — |
| [`print.calibration`](#printcalibration) | 3 | S→P | Yes | — (each `option` bit has its own flag, [`print.calibration`](#printcalibration)) |
| [`print.extrusion_cali_set`](#printextrusion_cali_set) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_del`](#printextrusion_cali_del) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.extrusion_cali_get`](#printextrusion_cali_get) | 3 | S→P | Yes | status `cali_version` ≥ 0 ([Calibration](#calibration)) |
| [`print.refresh_nozzle`](#printrefresh_nozzle) | 3 | S→P | Yes | `support_refresh_nozzle` `true` (manifest or status) |
| [`upgrade.upgrade_confirm`](#upgradeupgrade_confirm) | 3 | S→P | Yes | status `upgrade_state.force_upgrade` `true`, or status `upgrade_state.new_version_state` `1` without `dis_state` and with a `status` neither in progress nor finished ([Firmware and upgrade](#firmware-and-upgrade)) |
| [`upgrade.consistency_confirm`](#upgradeconsistency_confirm) | 3 | S→P | Yes | manifest flag `support_consistency_recovery` `true`, status `upgrade_state.consistency_request` `true`, no update in progress, and the user agrees; `force_upgrade` takes precedence ([Firmware and upgrade](#firmware-and-upgrade)) |
| [`system.print_cache_set`](#systemprint_cache_set) | 3 | S→P | Yes | `support_save_remote_print_file_to_storage` `true` (manifest or status) ([Capability flags](04-status-reporting.md#capability-flags)) |
| [`print.project_file`](#printproject_file) | 4 | S→P | Yes | manifest flag `support_filament_mapping` `true` (level 5) for mapped starts; each job option by its flag ([Job options](07-files-and-print-jobs.md#job-options)) |
| [`print.gcode_file`](#printgcode_file) | 4 | S→P | Yes | manifest flag `support_filament_mapping` `true` (level 5) for mapped starts; each job option by its flag ([Job options](07-files-and-print-jobs.md#job-options)) |
| [`files.space`](#files) | 4 | S→P | Yes | — |
| [`files.list`](#files) | 4 | S→P | Yes | — |
| [`files.metadata`](#files) | 4 | S→P | Yes | `paths` with manifest flag `support_files_batch` `true` |
| [`files.delete`](#files) | 4 | S→P | Yes | `paths` with manifest flag `support_files_batch` `true` |
| [`files.move`](#files) | 4 (optional) | S→P | Yes | — |
| [`files.mkdir`](#files) | 4 (optional) | S→P | Yes | — |
| [`files.rmdir`](#files) | 4 (optional) | S→P | Yes | — |
| [`info.get_print_history`](#infoget_print_history) | 4 | S→P | Yes | — |
| [`info.delete_print_history`](#infodelete_print_history) | 4 (optional) | S→P | Yes | manifest flag `support_print_history_delete` `true` |
| [`print.ams_change_filament`](#filament) | 5 | S→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_control`](#filament) | 5 | S→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_user_setting`](#filament) | 5 | S→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_filament_setting`](#filament) | 5 | S→P | Yes | manifest flag `support_filament_slots` `true`; `cols` and `ctype` additionally require manifest flag `support_manual_multicolor` `true` |
| [`print.ams_get_rfid`](#filament) | 5 | S→P | Yes | manifest flag `support_fms` `true`, for a slot of a unit whose topology entry has `rfid` `true` |
| [`print.auto_stop_ams_dry`](#filament) | 5 | S→P | Yes | manifest flag `support_fms` `true` |
| [`print.ams_filament_drying`](#filament) | 5 | S→P | Yes | manifest flag `support_remote_dry` `true`, for a unit whose topology entry has `dryer` `true` (unit-wide only) |
| [`print.ams_zone_drying`](#filament) | 5 | S→P | Yes | manifest flag `support_zone_drying` `true`, for a topology zone whose parent unit has `zones[].dryer` `true` |
| [`camera.ipcam_record_set`](#camera-and-ai-detection) | 6 | S→P | Yes | status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true` |
| [`camera.ipcam_timelapse`](#camera-and-ai-detection) | 6 | S→P | Yes | `support_timelapse` `true` (manifest or status) |
| [`camera.ipcam_resolution_set`](#camera-and-ai-detection) | 6 | S→P | Yes | `support_1080dpi` `true` (manifest or status) and more than one status `ipcam.resolution_supported` value |
| [`camera.ipcam_cap_pic_set`](#camera-and-ai-detection) | 6 | S→P | Yes | status `ipcam.cap_pic` present |
| [`camera.ipcam_get_media_info`](#camera-and-ai-detection) | 6 | S→P | Yes | `support_timelapse` `true` (manifest or status), before a print that records a timelapse |
| [`camera.ipcam_delete_oldest_timelapse`](#camera-and-ai-detection) | 6 | S→P | Yes | `support_timelapse` `true` (manifest or status), before a print that records a timelapse |
| [`xcam.xcam_control_set`](#camera-and-ai-detection) | 6 | S→P | Yes | per module (manifest or status): `printing_monitor` `support_ai_monitoring`, `first_layer_inspector` `support_first_layer_inspect`, `buildplate_marker_detector` `support_build_plate_marker_detect` or status `xcam.buildplate_marker_detector`; manifest-only: `pileup_detector` `support_xcam_pileup_detector`, `clump_detector` `support_xcam_clump_detector`, `airprint_detector` `support_xcam_airprint_detector`, `plate_offset_switch` `support_xcam_plate_offset_switch`, `fod_check` `support_xcam_fod_check`, `model_movement_check` `support_xcam_model_movement_check` |
| [`print.skip_objects`](#printskip_objects) | — | S→P | Yes | manifest flag `support_skip_objects` `true`, while a `print.project_file` job whose plate labels its objects runs |
| [`print.select_extruder`](#printselect_extruder) | — | S→P | Yes | manifest flag `support_tool_select` `true` |
| [`print.extrusion_cali`](#printextrusion_cali) | — | S→P | Yes | manifest flag `support_pa_calibration` `1` or more |
| [`print.extrusion_cali_get_result`](#printextrusion_cali_get_result) | — | S→P | Yes | manifest flag `support_pa_calibration` `1` or more |
| [`print.extrusion_cali_sel`](#printextrusion_cali_sel) | — | S→P | Yes | status `cali_version` ≥ 0 |
| [`print.flowrate_cali`](#printflowrate_cali) | — | S→P | Yes | manifest flag `support_flow_ratio_calibration` `true` |
| [`print.flowrate_get_result`](#printflowrate_get_result) | — | S→P | Yes | manifest flag `support_flow_ratio_calibration` `true` |
| [`system.set_door_stat`](#systemset_door_stat) | — | S→P | Yes | manifest flag `support_door_check` `true` |
| [`system.ext_cmd`](#systemext_cmd) | — | S→P | Yes | manifest `extensions` lists the extension |

The columns:

- **Level**: the implementation level of the [overview](README.md#what-a-printer-has-to-implement) the command belongs to: 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera (level 1, Visible, has no commands). A Printer that implements a level answers that level's commands; a command for hardware the Printer does not have (a chamber heater, a light, a buzzer, a calibration routine) it answers with `result -19`. `—` marks the [commands outside the levels](#commands-outside-the-levels): commands the protocol defines that no level requires. This is the only level vocabulary of the specification. The [Implementation guide](implementation-guide.md) lists the same levels with everything else each one needs.
- **Direction**: S = Slicer, P = Printer.
- **Gate**: the wire signal by which the Printer says it accepts the command, and where it is reported: "manifest" is `capabilities.flags` or the manifest's `extensions` object, and "status" is `push_status`. [Capability flags](04-status-reporting.md#capability-flags) defines each flag, and [Extensions](12-versioning.md#extensions) the named extension entries.
- **Schema**: whether the message schema defines the command ([Conformance artifacts](13-conformance.md#conformance-artifacts)). `Yes`, it does, so a request can be validated against it. `—`, it does not, and this specification is the command's only definition. A command without a schema definition is checked by hand ([Limits of the artifacts](13-conformance.md#limits-of-the-artifacts)).

A command that the Printer sends on to the printer firmware is answered as soon as it was successfully sent to the firmware, so its plain ack, a reply with `result` `0` and no data, does not say that the command has ended ([Firmware commands](03-message-envelope.md#firmware-commands)). Every such command can also be answered `-6020` (firmware not connected) or `-4` (the Printer could not send it to the firmware), and status shows what it did ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)); entries below list only the extra cases. Each entry gives what the command does; its direction and level; the request fields; the reply and any extra errors; and a request and a reply example.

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

The full snapshot of an idle single-tool Printer whose manifest is the [`info.get_capabilities`](#infoget_capabilities) example below, with its spool holder empty. It carries every field a Printer that accepts prints always sends, and the slot group, because the Printer advertises `filament_slots` ([Required fields](04-status-reporting.md#required-fields), [The slot group](06-filament.md#the-slot-group)):

```json
{"print":{"command":"push_status","msg":0,"sequence_id":"30001","gcode_state":"IDLE","print_percent":0,"print_remain_time":0,"print_error":0,"hms":[],"nozzle_temper":24.2,"nozzle_target_temper":0,"bed_temper":23.9,"bed_target_temper":0,"device":{"extruder":{"state":1,"info":[{"id":0,"temp":24,"info":8,"snow":65535,"star":65535,"spre":65535,"hnow":0}]},"nozzle":{"info":[{"id":0,"diameter":0.4,"type":"N/A"}]}},"sdcard":true,"support_send_to_sd":true,"ams":{"ams":[]},"vir_slot":[{"id":"255","tray_type":"","tray_info_idx":"","tray_color":"00000000","tag_uid":"0000000000000000"}]},"t_utc":1794816000000}
```

### `info.get_version`

Reports software and hardware versions.\
Slicer → Printer · Level 2

No request fields.

| Reply field | Type | Required | Description |
|---|---|---|---|
| `module` | array of object | Yes | One entry per component. |
| `module[].name` | string | Yes | Component name. `ota` is the main firmware version shown to the user. |
| `module[].sw_ver` | string | Yes | Software version. |
| `module[].sn` | string | SHOULD, except on `ota` and `xm` | Serial number. Without it the Slicer re-requests `get_version` ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)). |
| `module[].hw_ver` | string | No | Hardware version. |
| `module[].product_name` | string | No | Display name. |
| `module[].sw_new_ver` / `new_ver` | string | No | Available update. |
| `module[].visible` | boolean | No | Module meant to be shown to the user. |
| `module[].flag` | integer | No | Firmware flags. |

```json
{"info":{"command":"get_version","sequence_id":"20003"}}
```

```json
{"info":{"command":"get_version","sequence_id":"20003","result":0,"module":[{"name":"ota","sw_ver":"v0.12.0-450","product_name":"printer-host","visible":true},{"name":"mcu","sw_ver":"v0.12.0-450","product_name":"stm32f446xx","sn":"SN-EXAMPLE-0001","visible":true}]}}
```

### `info.get_capabilities`

Returns the capability manifest, merged into the `info` object.\
Slicer → Printer · Level 2

No request fields. The Slicer sends it at every connect and discards the previous answer on disconnect.

**Reply:** the manifest, which carries the keys [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) marks required and SHOULD validate against the message schema; that section explains every key.

**Errors:** `-1` when the Printer cannot build the manifest. MUST NOT be served from a duplicate cache ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).

```json
{"info":{"command":"get_capabilities","sequence_id":"20004"}}
```

```json
{"info":{"command":"get_capabilities","sequence_id":"20004","result":0,"protocol_version":"1.1.0","schema_version":"1.1.0","capabilities":{"flags":{"support_filament_slots":true,"support_fms":false,"support_filament_mapping":false,"support_send_to_sd":true},"topology":{"tools":[{"id":"T0","part_fan":true}],"material_units":[]}}}}
```

### `print.push_status`

The status stream.\
Printer → Slicer · Level 2

A status frame carries `command: "push_status"` and integer `msg`, `0` for a full snapshot or `1` for a diff. [Status reporting](04-status-reporting.md#printpush_status) defines the fields of a report of state, and `t_utc`, which a report may carry beside `print`; the [`pushing.pushall`](#pushingpushall) reply is an example. The idle keep-alive's `print` carries only `command` and `msg` ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)). A Printer MUST reject a status frame inbound with `result -19`.

### `event.client.connected` / `event.client.disconnected`

Service availability notices on the report topic.\
Printer → Slicer · Level 2, optional

No `command`, no `sequence_id`. The Slicer marks the printer offline on `client.disconnected` and online on any other message except a `files.*` reply to its own file command ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)).

```json
{"event":{"event":"client.connected"}}
```

## Print control

### `print.pause` / `print.resume` / `print.stop`

Pause, resume or cancel the current job.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | No | `""`, or `"reserve"` when sent to handle a device error. |
| `err` | string | No | Device error code as a decimal string (`"50348038"` for `03004006`) when sent to handle a device error (`resume`, `stop`). |
| `job_id` | string | No | Status `job_id`, or `""` when status carried none ([Job and progress](04-status-reporting.md#job-and-progress)); sent with `resume` and `stop` to handle a device error. Ignored. |

**Reply:** plain ack; `gcode_state` shows when the job has paused, resumed or ended. [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) gives the status effects and the rule for a command with nothing to act on.

```json
{"print":{"command":"stop","sequence_id":"20021","param":"","job_id":"1186"}}
```

```json
{"print":{"command":"stop","sequence_id":"20021","result":0}}
```

### `print.emergency_stop`

Stops the printer at once.\
Slicer → Printer · Level 3

No request fields. The Printer stops the firmware immediately, ahead of queued commands and of any script that runs, and past any command rate limit ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)); it MAY bound emergency stops separately ([Rate limiting](11-security.md#rate-limiting)). A running job never makes it refuse.

**Reply:** plain ack once the stop is issued. **Errors:** `-6020` while the firmware is not connected.

Every Printer implements it, so a client that offers an emergency stop sends this command. A [`print.gcode_line`](#printgcode_line) script that contains `M112` stops the Printer the same way.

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

The commands a client sends to handle a fault the Printer reports in `print_error`, never a reply's `err_code` or an HMS item. A client sends `system.uiop` when its user dismisses the error, and the others only for a code whose meaning and actions it knows ([Errors](04-status-reporting.md#errors)), so a Printer that uses codes of its own typically receives only `system.uiop`. A client sends none of them for the cancel code `0x0300400C`, which reports a cancel, not a fault ([Print state machine](04-status-reporting.md#print-state-machine)). The examples handle the fault code `0x03004006` (50348038), whose bits 12–15 give the level `0x4`, an error ([Device conditions](14-error-identifiers.md#device-conditions)).

### `print.clean_print_error`

Clears the current print error after the user dismisses it.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `subtask_id` | string | No | Job the error belongs to. |
| `print_error` | integer | No | The error being cleared (status `print_error`). |

**Reply:** plain ack.

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","subtask_id":"1186","print_error":50348038}}
```

```json
{"print":{"command":"clean_print_error","sequence_id":"20032","result":0}}
```

### `print.idle_ignore` / `print.ignore`

Dismiss a device error while idle (`idle_ignore`) or during a job (`ignore`).\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `err` | string | Yes | Device error code as a decimal string (`"50348038"` for `03004006`). |
| `type` | integer | Yes for `idle_ignore` | Dialog type; the Slicer always sends `0` ("do not remind me again"). |
| `param` | string | No (`ignore`) | Slicer sends `"reserve"`. |
| `job_id` | string | No (`ignore`) | Status `job_id`, or `""` when status carried none. Ignored. |

**Reply:** plain ack.

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","err":"50348038","type":0}}
```

```json
{"print":{"command":"idle_ignore","sequence_id":"20033","result":0}}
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
| `err` | string | Yes | Error code, 8 upper-case hex digits ([Value conventions](03-message-envelope.md#value-conventions)). |

**Reply:** plain ack.

```json
{"system":{"command":"uiop","sequence_id":"20034","name":"print_error","action":"close","source":1,"type":"dialog","err":"03004006"}}
```

```json
{"system":{"command":"uiop","sequence_id":"20034","result":0}}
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
{"print":{"command":"buzzer_ctrl","sequence_id":"20035","result":0}}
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
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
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
{"print":{"command":"set_nozzle_temp","sequence_id":"20014","result":0}}
```

### `print.set_ctt`

Sets the chamber target.\
Slicer → Printer · Level 3, gated

Sent to a Printer that reports `support_chamber_temp_edit`.

| Field | Type | Required | Description |
|---|---|---|---|
| `ctt_val` | number | Yes | Chamber target in °C (aliases `ctt`, `temp`). |

**Reply:** plain ack. A related chamber condition MAY be included in `err_code`; it does not choose `result` ([Error model](03-message-envelope.md#error-model)).

```json
{"print":{"command":"set_ctt","sequence_id":"20040","ctt_val":45}}
```

```json
{"print":{"command":"set_ctt","sequence_id":"20040","result":0}}
```

### `print.xyz_ctrl`

Jogs one axis by a relative distance, or moves it to a position.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axis` | string | Yes | `"X"`, `"Y"` or `"Z"`. |
| `dir` | integer | For a jog | `1` (towards the positive end of the axis, in the coordinates the printer's G-code moves use) or `-1`: the sign of the requested move. Apply as given. Left out with `position`. |
| `distance` | number | For a jog | Millimetres, > 0. Left out with `position`. |
| `mode` | integer | No | Step class of a jog (`0` small, `1` large). |
| `position` | number | For a move to a position | Millimetres, in the coordinates the printer's G-code moves use, offsets included, not machine coordinates. |

A request carries either `dir` and `distance`, a jog, or `position`, a move to a position. With `position`, the Printer moves at the speed it uses for a jog. Extruding is [`print.set_extrusion_length`](#printset_extrusion_length).

While a job is paused, both forms are accepted: the head is the user's to move, by a step or to a point, and either form can cross the part, so a Printer cannot tell a safe move from an unsafe one.

**Reply:** plain ack. **Errors:** `-19` for a request with both forms or neither, for another axis, an invalid `dir` or `distance`, an axis that is not homed, while a job is preparing or printing (`gcode_state` `PREPARE`, `SLICING` or `RUNNING`), and for a move the Printer can tell is past the axis's range before moving.

A Printer SHOULD leave the firmware's coordinate modes as they were after a jog or a move to a position, whether the move ran or was refused.

Before it moves an X, Y or Z axis, the Slicer asks its user to home that axis if `homed_axes` reports it as not homed, and homes it with [`print.home`](#printhome) ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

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
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `axes` | string | No | The axes to home, as the letters `x`, `y` and `z` in any case. Absent or `""` homes all three. |

Homing a running job's axes would move the head mid-layer, so a Printer refuses `print.home` while a job is preparing or printing. While a job is paused, horizontal motion is the user's call, as for a jog: homing X or Y re-finds the carriage or the bed after a skipped step or a hand on the head. Homing Z can move the nozzle toward the part, and it resets the vertical reference the resume depends on, so a Printer refuses it while a job is paused. Where a paused X or Y homing travels across the part, it does so at or above the nozzle's height when homing starts, as a jog would; that height may be one the user jogged to while paused, which is the user's call, as the jog was. A Printer accepts a homing while a job is paused only where homing those axes never lowers the nozzle, though it may lift it away from the part, and it keeps the paused job's saved position for its resume. A Printer that cannot hold its homing for those axes to that refuses it.

**Reply:** plain ack once the homing command was successfully sent to the firmware. **Errors:** `-19` while a job is preparing or printing (`gcode_state` `PREPARE`, `SLICING` or `RUNNING`); while it is paused (`PAUSE`) for `axes` that include `z`, or for a homing the Printer cannot hold to the rule above; for a letter other than `x`, `y` or `z`; and while another `print.home` runs.

A sender learns how homing ends from status. The status field `home_state` is `"homing"` from acceptance until homing ends, then `"idle"`, or `"failed"` until the next `print.home`; `homed_axes` then reports the homed axes ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)). The Printer follows the homing after its reply until the firmware reports the result, and reports `"failed"` when the firmware disconnects or restarts during homing. A client that moves an axis it has just homed waits until `home_state` leaves `"homing"`, because the Printer refuses a move of an axis that is not homed yet.

```json
{"print":{"command":"home","sequence_id":"20039","axes":"xyz"}}
```

```json
{"print":{"command":"home","sequence_id":"20039","result":0}}
```

### `print.set_extrusion_length`

Extrudes or retracts on the current tool.\
Slicer → Printer · Level 3

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | The tool, ≥ 0. It must be the current tool. |
| `length` | number | Yes | Millimetres of filament; negative retracts. |
| `speed` | number | No | Millimetres per second, > 0. Absent, the Printer uses its own extrusion speed. |

The tool index guards against a stale screen: a client names the tool it shows, and the Printer refuses when that is not the current tool. A command still waiting in the firmware can change the tool before the extrusion runs; the Printer SHOULD have the firmware check the tool then, and extrude nothing on another one. A Printer SHOULD leave the firmware's coordinate modes as they were after an extrusion, whether it ran or was refused.

**Reply:** plain ack. **Errors:** `-19` when the named tool is not the current one, while a job is preparing or printing (`gcode_state` `PREPARE`, `SLICING` or `RUNNING`), for an extrusion the Printer can tell the firmware would refuse (a cold nozzle, a length past the extruder's limit), and, on a Printer with more than 15 tools, for an `extruder_index` other than 0 ([Tool status](04-status-reporting.md#tool-status)).

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","extruder_index":1,"length":10,"speed":5}}
```

```json
{"print":{"command":"set_extrusion_length","sequence_id":"20043","result":0}}
```

### `print.motors_off`

Turns the stepper motors off.\
Slicer → Printer · Level 3

No request fields. Afterwards `homed_axes` reports no axis homed ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)).

**Reply:** plain ack. **Errors:** `-19` while a job is preparing, printing or paused (`gcode_state` `PREPARE`, `SLICING`, `RUNNING` or `PAUSE`), because a paused job could not then resume at its place.

```json
{"print":{"command":"motors_off","sequence_id":"20041"}}
```

```json
{"print":{"command":"motors_off","sequence_id":"20041","result":0}}
```

## G-code passthrough

### `print.gcode_line`

Runs raw G-code: a console passthrough.\
Slicer → Printer · Level 3

The Printer passes a client's script to the firmware unchanged. OPCP gives no particular line a meaning except `M112`, and a client sends every standard control as its own command, not as a line.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | One or more G-code lines separated by `\n`; the Slicer terminates each with `\n`. Alias `gcode`. |

A script that contains an `M112` line (optionally `N`-numbered, `;` comments stripped) is an emergency stop: the Printer SHOULD stop the firmware immediately, ahead of queued commands and of the rest of the script, and past any command rate limit; it MAY bound emergency stops separately ([Rate limiting](11-security.md#rate-limiting)). A client that offers an emergency stop sends [`print.emergency_stop`](#printemergency_stop); `M112` keeps its meaning for a user who types it in a console.

**Reply:** plain ack once the script was successfully sent to the firmware, before it has run. No message says when the script ends or whether it succeeded ([Outcome after the reply](03-message-envelope.md#outcome-after-the-reply)). What the firmware prints shows in status `console`, without the command that caused it ([Console output](04-status-reporting.md#console-output)).

```json
{"print":{"command":"gcode_line","sequence_id":"20011","param":"M105\n"}}
```

```json
{"print":{"command":"gcode_line","sequence_id":"20011","result":0}}
```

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
{"print":{"command":"print_speed","sequence_id":"20044","result":0}}
```

### `print.print_option`

Turns the Printer's standing options on and off.\
Slicer → Printer · Level 3, gated

Each field is a setting the Printer keeps for every job until it is changed again, such as its prompt sounds or its tangle detection. A job carries no options of its own. Each request carries one or more of the fields below; at least one is required. The Slicer sends one option per request.

| Field | Type | Required | Description |
|---|---|---|---|
| `option` | integer | No | Bit field; bit 0 is auto-recovery and accompanies `auto_recovery`. |
| `auto_recovery` | boolean | No | Recover from step loss. |
| `sound_enable` | boolean | No | Prompt sounds. |
| `nozzle_blob_detect` | boolean | No | Nozzle blob detection: the Printer watches for filament clumped on the nozzle. |
| `filament_tangle_detect` | boolean | No | Tangle detection. |
| `auto_switch_filament` | boolean | No | Feeder auto-refill, using optional `ams.backup_groups` candidates when reported; backup groups themselves grant no commands ([Backup groups](06-filament.md#backup-groups)). |
| `air_print_detect` | boolean | No | Air-printing detection: the Printer watches for a nozzle that extrudes nothing. |
| `idle_heating_protection` | integer | No | Idle heating protection: `0` off, `1` on. The readback is the boolean `print_options.idle_heating_protection`; unsupported, unavailable or invalid writes are refused with `result -19`. |
| `air_purification` | integer | No | Chamber-air purification at the end of a print: `0` off, `1` filtered inside the build space, `2` exhausted out of the Printer. |

**Reply:** plain ack. **Errors:** `-19` for a request with no known option, a value of the wrong type or out of range, or an option the Printer does not offer.

The signal by which a Printer says it accepts each field:

| Field | Signal |
|---|---|
| `auto_recovery` (with `option` bit 0) | `support_auto_recovery_step_loss` `true` (manifest or status) |
| `sound_enable` | `support_prompt_sound` `true` (manifest or status) |
| `filament_tangle_detect` | `support_filament_tangle_detect` `true` (manifest or status) |
| `auto_switch_filament` | `support_filament_backup` `true` (manifest or status) |
| `nozzle_blob_detect` | `support_nozzle_blob_detect` `true` (manifest) |
| `air_print_detect` | `support_air_print_detect` `true` (manifest) |
| `idle_heating_protection` | `support_idle_heating_protection` `true` (manifest) |
| `air_purification` | `support_air_purification` `1` or more (manifest); `2` only when it is `2` |

The firmware options `nozzle_blob_detect` and `air_print_detect` are distinct from the camera XCAM detectors `clump_detector` and `airprint_detector`; reporting one does not report another ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)).

`idle_heating_protection` is a standing option like the fields above: a flag reported `true` promises control through this command and the boolean readback in `print_options.idle_heating_protection`; `false` means unsupported, and absent or `null` unknown. A Printer refuses with `result` `-19` an option it does not support or cannot write now, and any invalid or out-of-range value. A successful write keeps the usual numeric ack and is reflected in the next status readback; permissions and standing-option persistence follow the other fields of this command.

A client sends a field only when its signal offers it. A Printer reports the setting in effect of each option it offers in `print_options` ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)), which holds the boolean option fields and `air_purification`; `idle_heating_protection` is read back there as a boolean.

```json
{"print":{"command":"print_option","sequence_id":"20045","sound_enable":false}}
```

```json
{"print":{"command":"print_option","sequence_id":"20045","result":0}}
```

### `print.set_fan`

Sets the speed of one fan.\
Slicer → Printer · Level 3, gated

Each `fan_index` names a fixed fan:

| Field | Type | Required | Description |
|---|---|---|---|
| `fan_index` | integer | Yes | `1` the active tool's part-cooling fan, `2` the auxiliary fan, `3` the chamber fan. |
| `speed` | integer | Yes | Percent, `0` to `100`. The Printer rounds it to the steps its fan supports. |

Two kinds of field say which fans a Printer has. The manifest flags `support_aux_fan` and `support_chamber_fan` say whether it has the printer-wide fans, `2` and `3`; a client offers one only when its flag is `true` in the manifest ([Capability flags](04-status-reporting.md#capability-flags)). Each tool's `part_fan` in the manifest's `topology.tools[]` says whether that tool has a part-cooling fan, and absent means unknown, so a client offers `fan_index` `1` unless the current tool's `part_fan` is `false`. When the owner remaps a fan, the Printer publishes a new manifest with the new flags ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)), and a command for a fan that is gone answers `-19`.

**Reply:** plain ack. **Errors:** `-19` for a fan the Printer does not have or cannot set, such as `1` while the active tool has no part-cooling fan, or a `speed` out of range.

```json
{"print":{"command":"set_fan","sequence_id":"20049","fan_index":2,"speed":60}}
```

```json
{"print":{"command":"set_fan","sequence_id":"20049","result":0}}
```

### `print.set_airflow`

Selects one of the Printer's advertised airflow modes and optionally the cooling-mode filter.\
Slicer → Printer · Level 3, gated

The manifest flag `support_airflow_control` `true` says whether the Printer accepts the command; `false` means unsupported and absent or `null` unknown. A client sends it only when the flag is `true` and only a `mode` that status `device.airflow.modes[]` advertises ([Airflow](04-status-reporting.md#airflow)). `cooling_filter_enabled` is accepted only with `mode` `cooling`, and only when manifest flag `support_cooling_filter` is `true`; `false` is unsupported and absent or `null` unknown.

| Field | Type | Required | Description |
|---|---|---|---|
| `mode` | string | Yes | `cooling`, `heating`, `exhaust` or `full_cooling`; must be an advertised mode. |
| `cooling_filter_enabled` | boolean | No | Selects or clears the cooling-mode filter. Only with `mode` `cooling` and `support_cooling_filter` `true`; absent keeps the existing selection. |

**Reply:** plain ack, then status reports the effective `device.airflow` state, including the mode, optional filter selection and current part states. **Errors:** `result` `-19` when `support_airflow_control` is not `true`, for a mode the Printer does not advertise, for `cooling_filter_enabled` outside mode `cooling`, when `support_cooling_filter` is not `true`, or for an invalid value or unsupported mode.

The fixed fan indices of [`print.set_fan`](#printset_fan), `fan_gear`, the fan speed strings and `print_options.air_purification` remain canonical controls and keep their meanings; this command does not replace them, and `device.airflow.parts[]` describes non-standard actuators only, not those existing fans. Do not translate raw vendor airflow mode numbers or submodes blindly: their sub-mode polarity is unverified, and only a verified adapter translation may map them to a canonical mode and part policy. Raw mode numbers, packed ids and `255` sentinels are not canonical values.

```json
{"print":{"command":"set_airflow","sequence_id":"20050","mode":"cooling","cooling_filter_enabled":true}}
```

```json
{"print":{"command":"set_airflow","sequence_id":"20050","result":0}}
```

### `print.close_air_filt`

Stops the chamber-air purification a Printer runs after a print.\
Slicer → Printer · Level 3, gated

Some Printers clean the air of the build space when a print ends, such as the purification that [`print.print_option`](#printprint_option) `air_purification` turns on. While it runs, the Printer reports `stg_cur` `66`, "Purifying the chamber air", with `66` in `stg` ([Stage fields](04-status-reporting.md#stage-fields)). A client offers to skip the purification while `stg_cur` is `66` and the manifest flag `support_air_purification` is `1` or more.

No request fields.

**Reply:** plain ack; status leaves stage `66` once the purification has stopped. Outside stage `66` the command has nothing to act on: it MUST leave the Printer's state unchanged, and SHOULD be answered `result -19` with a `reason`, as a [job-control command with nothing to act on](07-files-and-print-jobs.md#job-control-pause-resume-stop) is.

```json
{"print":{"command":"close_air_filt","sequence_id":"20095"}}
```

```json
{"print":{"command":"close_air_filt","sequence_id":"20095","result":0}}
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

**Reply:** plain ack. **Errors:** `-19` (`"no light on <node>"`) for an unknown `led_node` or a node with no light on this Printer, such as `work_light` on a Printer without a work light, or `toolhead_light` while the active tool has none; `-1` (`"lights not ready"`) while the Printer cannot yet tell which light is which, for example before it has read its firmware's configuration, so retry later.

```json
{"system":{"command":"ledctrl","sequence_id":"20046","led_node":"chamber_light","led_mode":"on","led_on_time":500,"led_off_time":500,"loop_times":1,"interval_time":1000}}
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

The printer's built-in calibration routines ([`print.calibration`](#printcalibration)), pressure-advance calibration (`extrusion_cali*`), flow-ratio calibration (`flowrate_*`), and the nozzle re-read after a nozzle change ([`print.refresh_nozzle`](#printrefresh_nozzle)). All are Slicer → Printer. `print.calibration`, `print.extrusion_cali_set`, `print.extrusion_cali_del`, `print.extrusion_cali_get` and `print.refresh_nozzle` are level 3; the other five are outside the levels and are specified, each with its gate, in [Commands outside the levels](#commands-outside-the-levels).

The status field `cali_version`, an integer at the top level of `push_status` that a Printer changes whenever its pressure-advance table changes, says the Printer keeps a table. With `cali_version` ≥ 0 a client may read the table with `print.extrusion_cali_get`, edit it with `print.extrusion_cali_set` and `print.extrusion_cali_del`, store a manual result with `print.extrusion_cali_set`, and select an entry for a slot with [`print.extrusion_cali_sel`](#printextrusion_cali_sel), and it reads the whole table again whenever `cali_version` changes ([`print.extrusion_cali_get`](#printextrusion_cali_get)). A Printer that omits `cali_version` receives none of the four. `cali_idx` is the index of an entry in the Printer's table, which the Printer assigns (in an `extrusion_cali_set` entry, `-1` or no `cali_idx` asks for a new entry); `confidence` in a result is `0` for a usable result and any other value for a failed calibration; `nozzle_id` is an opaque nozzle label that a client sends back as it received it. Nozzle diameters and coefficients are strings ([value conventions](03-message-envelope.md#value-conventions)).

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
| 4 | Nozzle offset calibration | `support_nozzle_offset_calibration` `1` or more (manifest or status) |
| 5 | High-temperature heatbed calibration | `support_high_tempbed_calibration` `true` (manifest or status) |
| 6 | Nozzle-clumping detection position | `support_clump_position_calibration` `true` (manifest or status) |

The Slicer follows the run through `gcode_file` (a name containing `auto_cali_for_user` marks the built-in calibration, [Job and progress](04-status-reporting.md#job-and-progress)) and `stg` / `stg_cur`.

```json
{"print":{"command":"calibration","sequence_id":"20036","option":6}}
```

```json
{"print":{"command":"calibration","sequence_id":"20036","result":0}}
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
{"print":{"command":"extrusion_cali_set","sequence_id":"20061","result":0}}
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
{"print":{"command":"extrusion_cali_del","sequence_id":"20062","result":0}}
```

</details>

### `print.extrusion_cali_get`

Lists stored pressure-advance entries.\
Slicer → Printer · Level 3, gated

A read with `filament_id` `""` and no other field returns the whole table: every filament's, tool's and nozzle's entries, each with its own `nozzle_diameter`. A client reads the table this way whenever `cali_version` changes, and picks the entries for a tool and its nozzle itself. It then holds the entries of nozzles that are not mounted too, so a nozzle swap, which leaves the table and `cali_version` as they are, needs no new read. The fields `nozzle_diameter`, `extruder_id` and `nozzle_id` narrow a read to the entries that match them all.

A Printer whose whole table does not fit in a reply answers `result` `-1` ([Size limits](03-message-envelope.md#size-limits)). The client then reads once for each diameter in `device.nozzle` ([Nozzle status](04-status-reporting.md#nozzle-status)), and again for a diameter that appears there later.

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
{"print":{"command":"refresh_nozzle","sequence_id":"20068","result":0}}
```

</details>

## Firmware and upgrade

A Slicer sends no firmware image or URL. The Printer finds and fetches its own update, offers it in status, and starts it on `upgrade.upgrade_confirm`. Consistency recovery likewise uses no firmware URL, image or rollback: the Printer carries out the repair and starts it on `upgrade.consistency_confirm`. The update sequence, as far as version 1.1 defines it ([Firmware update state](04-status-reporting.md#firmware-update-state) gives the fields):

1. The Printer learns of a new version by its own means and reports it in `upgrade_state`: `new_version_state` `1`, no `dis_state`, a `status` that is neither in progress nor finished (for example `"IDLE"`), and `new_ver_list` with `{"name": "ota", "cur_ver": …, "new_ver": …}`, so that the version reads `cur_ver->new_ver`. A client can then offer the update.
2. When the user agrees, a client sends `upgrade.upgrade_confirm` `{"src_id": 1}`.
3. The Printer acks and reports `status` `DOWNLOADING`, then `FLASHING`, with `progress` as a decimal string. While `upgrade_state` reports an update in progress (`dis_state` `2` or an in-progress `status`), the Slicer refuses to send a print and the Printer MUST refuse a print start with `-19`.
4. It reports the outcome: `UPGRADE_SUCCESS`, or `UPGRADE_FAIL`, which it SHOULD use for every failure: a client may show any other finished value as a success. Once the new firmware runs, it clears `new_version_state` and `new_ver_list` and reports a `status` that is neither in progress nor finished.
5. It reports the new `sw_ver` in `info.get_version`. The Slicer asks again at its next connection, when `online.version` changes and when `dis_state` becomes 3, so a Printer that keeps the LAN session through the update SHOULD change `online.version`.

A mandatory update sets `force_upgrade` `true`. It tells a client to send no print and the Printer MUST refuse a print start with `-19` while `force_upgrade` is `true`; the client asks its user to update now, sends `upgrade.upgrade_confirm` on the user's yes, and the sequence then continues at step 3.

**Consistency recovery.** A Printer may find that components need repair before printing, separately from a version offer. It reports `upgrade_state.consistency_request` `true` while that request is outstanding and MUST refuse `print.project_file` and `print.gcode_file` with `result` `-19` until it has successfully verified the repair. A client offers recovery only when the manifest flag `support_consistency_recovery` is `true`, status `upgrade_state.consistency_request` is `true`, no update is in progress (neither an in-progress `upgrade_state.status` nor `dis_state` `2`), and the user agrees. A mandatory update takes precedence: while `upgrade_state.force_upgrade` is `true`, the client offers and sends `upgrade.upgrade_confirm` instead, and consistency recovery stays outstanding if it is still needed after the update. When the user agrees to consistency recovery, the client sends `upgrade.consistency_confirm` `{"src_id": 1}`. The Printer's plain `result` `0` reply accepts the command; it does not mean the components are repaired. Recovery reuses the update `status`, `progress` and `err_code` semantics: in-progress values while it runs, decimal-string `progress`, and `UPGRADE_FAIL` with `err_code` on failure. A report with `status` `UPGRADE_SUCCESS` may clear `consistency_request` in the same report when verification has already completed, or `consistency_request` may stay `true` in that report and clear in a later verification report; it MUST stay `true` and MUST NOT clear while an update is in progress (`dis_state` `2` or an in-progress `status`), after a failure, or while `force_upgrade` is `true`, and it is retained or reasserted on failure until verification succeeds. A Printer MUST refuse `print.project_file` and `print.gcode_file` with `result` `-19` while `consistency_request` is `true`, while `force_upgrade` is `true`, or while an update is in progress, even when `consistency_request` is absent or `false`. After recovery finishes and is verified, the client refreshes the module versions through `info.get_version`. Version 1.1 defines no firmware URL or image, no rollback, and leaves the recovery and flash mechanics private to the Printer.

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

Consistency recovery uses the same status fields:

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Printer-->>Slicer: manifest support_consistency_recovery true
    Printer-->>Slicer: push_status upgrade_state {consistency_request true, status "IDLE"}
    Note over Slicer: no print start is sent while consistency_request is true
    Slicer->>Printer: upgrade.consistency_confirm {src_id:1}
    Printer-->>Slicer: ack result 0 (accepted, not repaired)
    Printer-->>Slicer: push_status upgrade_state.status progress consistency_request true
    Printer-->>Slicer: push_status upgrade_state.status "UPGRADE_FAIL", err_code, consistency_request true
    Note over Slicer,Printer: on success, consistency_request clears only after verification
    Slicer->>Printer: info.get_version
    Printer-->>Slicer: module list with the verified sw_ver
```

### `upgrade.upgrade_confirm`

Confirms an update the printer is waiting on.\
Slicer → Printer · Level 3, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | `1` = Slicer. |

A client sends `upgrade_confirm` after its user agrees to an update the Printer offers (status `upgrade_state.new_version_state` `1` without `dis_state` and with a `status` neither in progress nor finished, or `upgrade_state.force_upgrade` `true`) ([Firmware and upgrade](#firmware-and-upgrade)).

**Reply:** plain ack.

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","src_id":1}}
```

```json
{"upgrade":{"command":"upgrade_confirm","sequence_id":"20081","result":0}}
```

### `upgrade.consistency_confirm`

Confirms that the Printer may repair components that need consistency recovery.\
Slicer → Printer · Level 3, gated

| Field | Type | Required | Description |
|---|---|---|---|
| `src_id` | integer | Yes | `1` = Slicer. |

A client sends `consistency_confirm` only after its user agrees to recovery, when the manifest flag `support_consistency_recovery` is `true`, status `upgrade_state.consistency_request` is `true`, no update is in progress, and no mandatory update takes precedence ([Firmware and upgrade](#firmware-and-upgrade)). A mandatory update (`force_upgrade` `true`) takes precedence: the client sends `upgrade.upgrade_confirm` first and leaves consistency recovery outstanding if it remains after the update.

**Reply:** plain ack, `result` `0` once the Printer accepts the request; it does not mean that components are repaired. **Errors:** `-19` when the Printer does not report `support_consistency_recovery` `true`, no consistency request is outstanding, an update is in progress, a mandatory update is pending, or `src_id` is not `1`. Progress and outcome use the update fields and values; `upgrade_state.consistency_request` stays `true` until successful verification and is retained or reasserted on failure ([Firmware update state](04-status-reporting.md#firmware-update-state)).

```json
{"upgrade":{"command":"consistency_confirm","sequence_id":"20082","src_id":1}}
```

```json
{"upgrade":{"command":"consistency_confirm","sequence_id":"20082","result":0}}
```

## System and settings

### `system.print_cache_set`

Sets whether files printed from a vendor's cloud service stay on the printer's storage.\
Slicer → Printer · Level 3, gated

Sent to a Printer that reports `support_save_remote_print_file_to_storage` `true`. When reported, status `device.settings.save_remote_print_file_to_storage` is the readback of this setting ([Device settings](04-status-reporting.md#device-settings)).

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | boolean | Yes | `true` keeps them. `0`/`1` also accepted. |

**Reply:** plain ack.

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","config":true}}
```

```json
{"system":{"command":"print_cache_set","sequence_id":"20091","result":0}}
```

## Starting a print

### `print.project_file`

Starts one plate of a sliced project, a `.gcode.3mf` already on the Printer.\
Slicer → Printer · Level 4

[Starting a print](07-files-and-print-jobs.md#starting-a-print) specifies upload and staging, and [Per-print filament mapping](06-filament.md#per-print-filament-mapping) the mapping rules.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | The plate, named by its G-code in the archive: `"Metadata/plate_2.gcode"`. |
| `file` | string | Yes | Path of the `.gcode.3mf` relative to the Printer's G-code root (`"Cube.gcode.3mf"`, `"sub/part.gcode.3mf"`). |
| `filament_mapping` | array of object | No | As on `print.gcode_file`. |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali`, `pa_profile_mode`, `external_change_assist` | boolean, integer, string | No | Job options, each sent only when its flag offers it ([Job options](07-files-and-print-jobs.md#job-options)). |

**Reply:** plain ack, and the plate's `N` in status `plate_idx` while the job runs. **Errors:** as `print.gcode_file`, and `-19` for a file that is not a `.gcode.3mf` or a plate the archive holds no G-code for ([Reply](07-files-and-print-jobs.md#reply)).

```json
{"print":{"command":"project_file","sequence_id":"20054","param":"Metadata/plate_2.gcode","file":"Cube.gcode.3mf","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2,"extruder_id":0}]}}
```

```json
{"print":{"command":"project_file","sequence_id":"20054","result":0}}
```

### `print.gcode_file`

Starts printing a plain `.gcode` already on the Printer, the legacy form.\
Slicer → Printer · Level 4

[Starting a print](07-files-and-print-jobs.md#starting-a-print) specifies upload and staging, and [Per-print filament mapping](06-filament.md#per-print-filament-mapping) the mapping rules.

| Field | Type | Required | Description |
|---|---|---|---|
| `param` | string | Yes | File path relative to the Printer's G-code root (`"benchy.gcode"`, `"sub/part.gcode"`). |
| `filament_mapping` | array of object | No | Per-print assignment `{filament_index, ams_id, slot_id}` (integers), with `extruder_id`, the tool that prints the filament, required when the slot reaches more than one tool. Absent or empty means no mapping. |
| `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali`, `pa_profile_mode`, `external_change_assist` | boolean, integer, string | No | Job options, each sent only when its flag offers it ([Job options](07-files-and-print-jobs.md#job-options)). |

**Reply:** plain ack. **Errors:** `-19` missing, unsafe or absent file, a `.gcode.3mf`, printer already printing or paused, invalid mapping (a slot that cannot reach the entry's `extruder_id` included), mapping not configured, a job option the Printer does not offer; `-4` print state unknown, or a mapping that could not be applied ([Reply](07-files-and-print-jobs.md#reply)).

```json
{"print":{"command":"gcode_file","sequence_id":"20055","param":"benchy.gcode","filament_mapping":[{"filament_index":0,"ams_id":0,"slot_id":2,"extruder_id":0}]}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"20055","result":0}}
```

## Files

[File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) in [Files and print jobs](07-files-and-print-jobs.md) specifies these commands; this table summarises them. All are Slicer → Printer and belong to level 4; `files.move`, `files.mkdir` and `files.rmdir` are optional, and a Printer without one answers it `-19`, optionally with `reason`. A command that names a file or a directory takes a `root`, `gcodes` (the default) or `timelapse`, and a `path` relative to it; writes stay in the `gcodes` root. `files.metadata` and `files.delete` take `paths`, several files in one request, in place of `path`, from a Printer that reports the manifest flag `support_files_batch` `true`; a client sends `paths` only then, and otherwise one request per file.

| Command | Key fields | Purpose |
|---|---|---|
| [`files.space`](07-files-and-print-jobs.md#free-space) | — | Free space in the `gcodes` root, as `free_bytes`. |
| [`files.list`](07-files-and-print-jobs.md#listing-a-directory) | `root`, `path`, `sort`, `order`, `filter`, `offset` | One directory level, filtered, sorted and a page at a time, as `entries[]`, `total` and `truncated`. |
| [`files.metadata`](07-files-and-print-jobs.md#file-metadata) | `root`, `path` or `paths` | Print time, filament and temperatures of a file, or of up to 20 files as `results[]` and `deferred` ([Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)). |
| [`files.delete`](07-files-and-print-jobs.md#deleting-and-moving-files) | `root`, `path` or `paths` | Delete a file, or up to 50 files, with `failed` naming those not deleted ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files)). |
| [`files.move`](07-files-and-print-jobs.md#deleting-and-moving-files) | `path`, `to` | Rename or move a file. |
| [`files.mkdir`](07-files-and-print-jobs.md#deleting-and-moving-files) | `path` | Create a directory. |
| [`files.rmdir`](07-files-and-print-jobs.md#deleting-and-moving-files) | `path` | Remove an empty directory. |

The byte transfers, [downloading a file](07-files-and-print-jobs.md#downloading-a-file) or its picture and [uploading a file](07-files-and-print-jobs.md#uploading-a-file), are not commands but HTTP routes at the Printer's LAN session address, used with the access code. A print starts from a stored file with [`print.gcode_file`](#printgcode_file).

```json
{"files":{"command":"list","sequence_id":"20050","root":"gcodes","path":""}}
```

```json
{"files":{"command":"list","sequence_id":"20050","result":0,"root":"gcodes","path":"","entries":[{"name":"benchy.gcode","path":"benchy.gcode","is_dir":false,"size":1843200,"modified":1794815000.5}],"total":1,"truncated":false}}
```

## Print history

### `info.get_print_history`

Reads the print jobs the Printer keeps, newest first, searched and a page at a time, with totals.\
Slicer → Printer · Level 4

The print history lives on the Printer. A client reads it with this command only while a view needs it.

| Request field | Type | Required | Description |
|---|---|---|---|
| `filter` | string | No | A regular expression in RE2 syntax, at most 256 characters, that a job's `file_name` must match, under the rules of the `files.list` `filter` ([Listing a directory](07-files-and-print-jobs.md#listing-a-directory)): it matches anywhere unless it uses `^` or `$`, and is case-sensitive unless it begins with `(?i)`. A job whose `file_name` is `null` matches only an absent or empty filter. Absent or empty: every job. |
| `status` | array of string | No | Only jobs whose `status` is one of these values (below), at most 6 entries. Absent or empty: every status. |
| `since`, `until` | integer | No | Unix seconds: only jobs whose `started_time` is at or after `since` and at or before `until`. Either may be absent. |
| `offset` | integer | No | ≥ 0. How many matching jobs, newest first, come before the first one the reply carries. Default `0`. |
| `limit` | integer | No | The most jobs to return, 1–50; default 50. A Printer clamps a value outside 1–50 into that range, and uses 50 when the field is absent or not an integer. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `stats` | object | Yes | Totals over every finished job the Printer keeps, and every finished job deleted with [`info.delete_print_history`](#infodelete_print_history), whatever the query, `offset`, `limit` or `truncated` leave out of `jobs`. Deleting jobs does not change `stats`. Jobs that are `printing` or `paused` are not counted. |
| `stats.total_prints` | integer | Yes | `completed` + `cancelled` + `failed` + `interrupted`. |
| `stats.completed`, `stats.cancelled`, `stats.failed`, `stats.interrupted` | integer | Yes | The number of finished jobs with that `status`. |
| `stats.total_print_seconds` | integer | Yes | The sum of the counted jobs' `duration_seconds`. |
| `stats.success_rate` | number | Yes | `completed` / (`completed` + `failed`), from 0 to 1; `0` when both are 0. |
| `total` | integer | Yes | How many jobs match the query: the length of the whole newest-first list that `offset` counts into. |
| `jobs` | array of object | Yes | The matching jobs, newest first by `started_time`, skipping the first `offset`, at most `limit`; `[]` when there are none. |
| `jobs[].id` | string | Yes | The job's id, 1 to 64 characters, stable on this Printer and never reused for another job. |
| `jobs[].file_name` | string or null | Yes | The path of the printed file as the Printer stores it, relative to the `gcodes` root ([The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root)); `null` when unknown. |
| `jobs[].status` | string | Yes | `printing`, `paused`, `completed`, `cancelled`, `failed` or `interrupted` (below). |
| `jobs[].started_time` | integer | Yes | Unix seconds when the job started. |
| `jobs[].ended_time` | integer or null | Yes | Unix seconds when the job ended; `null` while it is `printing` or `paused`. |
| `jobs[].duration_seconds` | integer or null | Yes | Time spent printing, without pauses; `null` while the job is `printing` or `paused`, and when the Printer recorded no time for the job. |
| `truncated` | boolean | Yes | `true` when matching jobs that follow the last one in `jobs`, within `limit`, were left out to keep within 48 KiB. |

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

A job matches the query when it matches each query field the request carries: `filter` its `file_name`, `status` its `status`, and `since` and `until` its `started_time`; a request without query fields matches every job. `total` counts the matching jobs, and `jobs` lists them newest first, skips the first `offset` and carries at most `limit`. A `since` later than `until` is no error: no job matches, and `total` is `0`. An `offset` at or past `total` is no error either: the reply carries no jobs. Each request reads the history as it is at that moment, so when a job starts or is deleted between two requests, the next page can repeat or miss a job.

The serialized `info` object of the reply MUST stay within 48 KiB, well inside the 64 KiB limit on every reply ([Size limits](03-message-envelope.md#size-limits)); a Printer ends `jobs` where the next job would take it past that limit, and sets `truncated`. A client reads the jobs left out by sending the same request with `offset` raised by the number of jobs it received. The Printer answers from all the history it keeps, as it is now, never from a cached copy of an earlier reply, and answers also while it has no connection to its firmware.

**Errors:** `-19` for a query field the Printer cannot apply: a `filter` that is not a string, is not valid RE2 syntax or is longer than 256 characters (`"invalid filter"`), a `status` that is not an array of strings, holds a value other than the six or has more than 6 entries (`"invalid status"`), a `since` or `until` that is not a JSON integer, and an `offset` that is negative or not a JSON integer (`"invalid offset"`). Unlike other integers ([Value conventions](03-message-envelope.md#value-conventions)), `since`, `until` and `offset` take only JSON integers, not numeric strings. A Printer that keeps no jobs answers with `jobs` `[]` and `total` `0`; every total in `stats` is `0` unless jobs it deleted are still counted there.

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

Deletes jobs from the print history the Printer keeps.\
Slicer → Printer · Level 4, optional

The manifest flag `support_print_history_delete` says whether the Printer accepts it ([Capability flags](04-status-reporting.md#capability-flags)). A client sends it only when the flag is `true`; a Printer without it answers `-19`, optionally with `reason` `"unsupported command"`. Deletion is permanent.

A request carries exactly one of three forms: `ids`, a range, or `all`.

| Request field | Type | Required | Description |
|---|---|---|---|
| `ids` | array of string | One of the three forms | 1 to 50 job ids, each 1 to 64 characters, as `jobs[].id` of [`info.get_print_history`](#infoget_print_history) gives them. |
| `since`, `until` | integer | One of the three forms | A range: Unix seconds, inclusive bounds on `started_time`, with the meaning they have in `info.get_print_history`. A range carries at least one of them. |
| `all` | boolean | One of the three forms | `true`: every job. |

| Reply field | Type | Required | Description |
|---|---|---|---|
| `failed` | array of string | In a failure reply to `ids`, except a refusal of the whole request | The ids not known to be deleted, exactly as sent, in request order. |
| `deleted` | integer | In a reply to a range or `all` with `result` `0` or `-4` | ≥ 0: how many jobs the Printer knows it deleted; `0` when none matched. |

The command reaches only the jobs that `info.get_print_history` returns to the same sender; on the LAN that is every job the Printer keeps. A job that is `printing` or `paused` is never deleted: named in `ids`, it fails with `-19` (`"the job is still running"`); a range or `all` leaves it in place, and that is no failure. Deleting jobs does not change `stats`: the totals of `info.get_print_history` go on counting every finished job deleted, so a client that clears the list keeps the Printer's totals. A Printer counts a deleted job in the totals of each sender whose history showed it, as if it were still kept.

**By `ids`.** The Printer handles the ids in order. An id it does not hold counts as deleted, because the job is already gone, and so does one that `info.get_print_history` would not return to this sender: both get the same answer, so the reply reveals nothing that the history does not. A repeated id is harmless for the same reason, and one that is not deleted appears in `failed` as often as it was sent. When every id was deleted or was already gone, the reply carries only the standard fields, with `result` `0`. When some are not known to be deleted, `result` is the result of the first id that failed, `failed` lists every such id, and `reason` names them for people, such as `"not deleted: 000014 (the job is still running)"`. Every id not in `failed` was deleted or was already gone. The Printer MAY shorten `reason`, for example to `"3 jobs not deleted"`, to keep the reply under 64 KiB; `failed` is the authority, and a client decides from it and from the codes, never from the text. A history-store failure is `-4`, with every id not yet deleted in `failed`. The Printer replies within the reply time of 10 s ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). It SHOULD start no id once too little of that time is left for it, and when it stops it answers `-4`, or the `result` of an earlier id that failed, with every id it did not finish in `failed`. It starts no id after it replies. A deletion it started but saw no outcome for, such as one that timed out, may still complete after the reply; it is in `failed` because the Printer cannot confirm it. Because an id already gone counts as deleted, a client can always send the ids of `failed` again. A failure reply without `failed` deleted nothing.

**By a range or `all`.** The reply carries `deleted`, how many jobs the Printer knows it deleted. A range with `since` later than `until` matches no job. A history-store failure is `-4`, and `deleted` gives how many jobs the Printer deleted before the failure. The Printer replies within the reply time: it SHOULD start no deletion once too little of that time is left, and answers `-4` with `deleted` so far. It starts no deletion after it replies, but one under way may still complete, so after a `-4` more jobs than `deleted` may be gone. A client that sends the request again to delete the rest finds those jobs gone, and the new `deleted` does not count them.

It is an Action ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)): a client does not repeat it blindly, because a repeated range or `all` can delete jobs that finished in between.

**Errors:** `-19`, nothing deleted and no `failed`, for a request the Printer refuses whole: none or more than one of the three forms (`"send one of ids, a range or all"`), `ids` empty or with more than 50 entries (`"ids must hold 1 to 50 entries"`), an id that is not a non-empty string of at most 64 characters, a `since` or `until` that is not a JSON integer, and an `all` other than `true`: unlike other booleans ([Value conventions](03-message-envelope.md#value-conventions)), `all` takes only `true`, because it deletes every job; and like the print-history query ([`info.get_print_history`](#infoget_print_history)), `since` and `until` take only JSON integers, not numeric strings. `-19` for an id whose job is running, and `-4` for a history-store failure or a stop at the reply time, except that by `ids` an earlier failed id's `result` is kept, as above.

```json
{"info":{"command":"delete_print_history","sequence_id":"20104","ids":["000013","000012","000014"]}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20104","result":-19,"reason":"not deleted: 000014 (the job is still running)","failed":["000014"]}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20105","since":1790000000,"until":1798000000}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20105","result":0,"deleted":4}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20106","all":true}}
```

```json
{"info":{"command":"delete_print_history","sequence_id":"20106","result":0,"deleted":6}}
```

## Filament

[Slot editing](06-filament.md#slot-editing) and [Loading, unloading and box control](06-filament.md#loading-unloading-and-box-control) in [Filament system](06-filament.md) specify these commands; this table summarises them. All are Slicer → Printer and answered with a plain ack, except `ams_filament_setting`, whose success reply SHOULD carry the slot as stored. [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) gives the capability a Slicer needs before it sends each of them. A command that names a slot names it by the pair `(ams_id, slot_id)` alone ([Slot identity](06-filament.md#slot-identity)). On a Printer with more than 15 tools, a load or an unload whose `extruder_id` is not 0 is refused with `-19` ([Tool status](04-status-reporting.md#tool-status)).

| Command | Key fields | Purpose |
|---|---|---|
| [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) | `ams_id`, `slot_id`, `extruder_id`, `curr_temp`, `tar_temp` | Load the slot `(ams_id, slot_id)` into the tool `extruder_id`, refused with `-19` when the slot cannot reach that tool; or unload the tool `extruder_id`, with `slot_id` `255`, where `ams_id` carries no meaning. `target` is ignored. A related chamber or feeder condition MAY be returned independently of `result` ([Error model](03-message-envelope.md#error-model)). |
| [`print.ams_control`](06-filament.md#box-control-and-maintenance-commands) | `param` (or `action`): `resume`, `reset`, `pause`, `done`, `abort` | Control a filament change in progress; `done` confirms that the filament came out of the nozzle (`ams_status` `sub` `0x06`). |
| [`print.ams_user_setting`](06-filament.md#box-control-and-maintenance-commands) | `ams_id`, `startup_read_option`, `tray_read_option`, `calibrate_remain_flag` | Feeder detection options; the Slicer sends `ams_id: -1` for all units. |
| [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | `ams_id`, `slot_id`, `tray_type`, `tray_info_idx`, `tray_color`, `cols`, `ctype`, `nozzle_temp_min`, `nozzle_temp_max` | Record the filament in the slot `(ams_id, slot_id)`. `tray_id` is ignored. `cols` and `ctype` are paired manual multicolour metadata requiring `support_manual_multicolor`; without them a write is single-colour and removes previous multicolour metadata. |
| [`print.ams_get_rfid`](06-filament.md#box-control-and-maintenance-commands) | `ams_id`, `slot_id` | Re-read the spool tag of the slot `(ams_id, slot_id)` of a unit whose topology entry has `rfid` `true`. `tray_id` is ignored. |
| [`print.auto_stop_ams_dry`](06-filament.md#box-control-and-maintenance-commands) | — | Stop the drying of every unit. |
| [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) | `ams_id`, `mode`, `filament`, `temp`, `duration` | Start or stop unit-wide drying of one unit whose topology entry has `dryer` `true`, within its `dry_temp_min` to `dry_temp_max`. Gate: `support_remote_dry`; unchanged by zone drying. |
| [`print.ams_zone_drying`](06-filament.md#printams_zone_drying--dry-a-unit-zone) | `ams_id`, `zone_id`, `mode`, `filament`, `temp`, `duration` | Start or stop drying one topology zone of a unit, within that zone's `dry_temp_min` to `dry_temp_max`. Gate: `support_zone_drying`; stop addresses only that zone. |

```json
{"print":{"command":"ams_control","sequence_id":"20047","param":"resume"}}
```

```json
{"print":{"command":"ams_control","sequence_id":"20047","result":0}}
```

## Camera and AI detection

[Camera control commands](08-camera.md#camera-control-commands) and [Camera AI modules](08-camera.md#camera-ai-modules-xcam) specify these commands; this table summarises them. All are Slicer → Printer. A Printer with a camera SHOULD implement the `camera.*` command of each setting its camera has, and answers the others `-19` ([Camera control commands](08-camera.md#camera-control-commands) states the rule).

| Command | Key fields | Purpose |
|---|---|---|
| `camera.ipcam_record_set` | `control`: `"enable"` / `"disable"` | Record during prints. Gate: status `ipcam.ipcam_dev` `"1"` or absent, and status `sdcard` `true`. |
| `camera.ipcam_timelapse` | `control`: `"enable"` / `"disable"` | Timelapse during prints that do not say, without the `timelapse` job option. Gate: `support_timelapse`. |
| `camera.ipcam_resolution_set` | `resolution`: `"720p"` / `"1080p"` | Camera resolution. Gate: `support_1080dpi` `true` and more than one status `ipcam.resolution_supported` value. |
| [`camera.ipcam_cap_pic_set`](08-camera.md#camera-control-commands) | `control`: `"enable"` / `"disable"` | Print snapshots sent to a vendor's cloud service. Gate: status `ipcam.cap_pic` present. |
| [`camera.ipcam_get_media_info`](08-camera.md#cameraipcam_get_media_info) | `sub_command`: `"is_timelapse_storage_enough"`, `total_layer` | Whether the timelapse storage has room for a print's video. Gate: `support_timelapse`, before a print that records a timelapse. |
| [`camera.ipcam_delete_oldest_timelapse`](08-camera.md#cameraipcam_delete_oldest_timelapse) | `total_layer` | Delete the oldest timelapse videos until a print's video fits. Gate: `support_timelapse`, before a print that records a timelapse. |
| `xcam.xcam_control_set` | `module_name` (required), `control` (boolean), `enable` (boolean, same value), `print_halt` (boolean), `halt_print_sensitivity` (string: `low`, `medium` or `high`) | Enable an AI-detection module; gated per module by the capability flags in [Summary](#summary). A `support_xcam_*` flag `true` accepts its module and promises the state is reported in `xcam`; `halt_print_sensitivity` accepts `low`, `medium` or `high` with no `never_halt` value ([Camera AI modules](08-camera.md#camera-ai-modules-xcam)). |

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","control":"enable"}}
```

```json
{"camera":{"command":"ipcam_timelapse","sequence_id":"20070","result":0}}
```

## Commands outside the levels

These commands belong to no level: the protocol defines them, but no level requires them. Each command a client sends has a gate, which says whether the Printer implements it: a manifest flag, for `print.extrusion_cali_sel` the status field `cali_version` of the pressure-advance table, or for `system.ext_cmd` the entry of the extension in the manifest's `extensions` ([Summary](#summary)). A Printer that implements one reports its gate and follows its entry below; a Printer that does not answers it `result -19`, optionally with `reason` ([What a Printer must do](#what-a-printer-must-do)).

### `print.skip_objects`

Skips objects of the running print.\
Slicer → Printer · outside the levels

The manifest flag `support_skip_objects` says whether the Printer accepts it ([Capability flags](04-status-reporting.md#capability-flags)). A client sends it only while a job started with [`print.project_file`](#printproject_file) runs, and only when the job's plate has `label_object_enabled` `true` ([Objects of a job](07-files-and-print-jobs.md#objects-of-a-job)). It reads the plate's objects from the running project with [`GET /files/project_file`](07-files-and-print-jobs.md#files-of-the-current-project).

| Field | Type | Required | Description |
|---|---|---|---|
| `obj_list` | array of integer | Yes | Non-empty list of the objects to skip, each by its `identify_id` in the running job's `Metadata/slice_info.config`. |

**Reply:** plain ack, then the skipped objects in status `s_obj`. **Errors:** `-19` while no job runs, for a job with no objects to skip (a legacy `.gcode`, or a plate whose G-code labels no objects), and for an id the job's plate does not list.

```json
{"print":{"command":"skip_objects","sequence_id":"20031","obj_list":[148,151]}}
```

```json
{"print":{"command":"skip_objects","sequence_id":"20031","result":0}}
```

### `print.select_extruder`

Switches the active tool on multi-tool printers.\
Slicer → Printer · outside the levels

The manifest flag `support_tool_select` says whether the Printer accepts it ([Capability flags](04-status-reporting.md#capability-flags)).

| Field | Type | Required | Description |
|---|---|---|---|
| `extruder_index` | integer | Yes | Tool index, ≥ 0 and below the tool count. |

A Printer MUST refuse the switch while a job is in progress (`PREPARE`, `SLICING`, `RUNNING` or `PAUSE`), because a job that resumes on another tool is spoiled. It MUST also refuse it for a tool it has no way to switch to, rather than acknowledge a switch that did nothing. A Printer with more than 15 tools reports as a single-tool Printer, so it reports `support_tool_select` `false` and refuses the command for every `extruder_index`, 0 included ([Tool status](04-status-reporting.md#tool-status)).

**Reply:** plain ack. **Errors:** `-19` index out of range, fewer than two tools, more than 15 tools, a job in progress, or a tool the Printer cannot switch to.

```json
{"print":{"command":"select_extruder","sequence_id":"20042","extruder_index":1}}
```

```json
{"print":{"command":"select_extruder","sequence_id":"20042","result":0}}
```

### `print.extrusion_cali`

Starts pressure-advance calibration.\
Slicer → Printer · outside the levels

The manifest flag `support_pa_calibration`, at `1` or more, says whether the Printer accepts it and [`print.extrusion_cali_get_result`](#printextrusion_cali_get_result) ([Capability flags](04-status-reporting.md#capability-flags)).

While it runs, the Printer reports it in `gcode_file` under a name that contains `auto_filament_cali` ([Job and progress](04-status-reporting.md#job-and-progress)).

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
{"print":{"command":"extrusion_cali","sequence_id":"20060","result":0}}
```

</details>

### `print.extrusion_cali_get_result`

Fetches the result of the last pressure-advance run.\
Slicer → Printer · outside the levels

Gated, like [`print.extrusion_cali`](#printextrusion_cali), on the manifest flag `support_pa_calibration` at `1` or more.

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
{"print":{"command":"extrusion_cali_get_result","sequence_id":"20064","result":0,"nozzle_diameter":"0.4","filaments":[{"filament_id":"OFDSrzZ8","setting_id":"","ams_id":0,"slot_id":2,"k_value":"0.038","n_coef":"0.000","confidence":0}]}}
```

</details>

### `print.extrusion_cali_sel`

Selects a stored entry for a slot.\
Slicer → Printer · outside the levels

A client sends it while status `cali_version` is ≥ 0, as it sends the other commands of the pressure-advance table ([Calibration](#calibration)).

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
{"print":{"command":"extrusion_cali_sel","sequence_id":"20065","result":0}}
```

</details>

### `print.flowrate_cali`

Starts flow-ratio calibration.\
Slicer → Printer · outside the levels

The manifest flag `support_flow_ratio_calibration` says whether the Printer accepts it and [`print.flowrate_get_result`](#printflowrate_get_result) ([Capability flags](04-status-reporting.md#capability-flags)).

While it runs, the Printer reports it in `gcode_file` under a name that contains `abs_flowcalib_cali` ([Job and progress](04-status-reporting.md#job-and-progress)).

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
{"print":{"command":"flowrate_cali","sequence_id":"20066","result":0}}
```

</details>

### `print.flowrate_get_result`

Fetches flow-ratio results.\
Slicer → Printer · outside the levels

Gated, like [`print.flowrate_cali`](#printflowrate_cali), on the manifest flag `support_flow_ratio_calibration`.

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
{"print":{"command":"flowrate_get_result","sequence_id":"20067","result":0,"nozzle_diameter":"0.4","filaments":[{"ams_id":0,"slot_id":2,"filament_id":"OFDSrzZ8","setting_id":"","flow_ratio":"0.975","confidence":1}]}}
```

</details>

### `system.set_door_stat`

Sets the door-open behaviour.\
Slicer → Printer · outside the levels

The manifest flag `support_door_check` says whether the Printer accepts it ([Capability flags](04-status-reporting.md#capability-flags)). When reported, status `device.settings.door_open_check` reads back the same setting ([Device settings](04-status-reporting.md#device-settings)).

| Field | Type | Required | Description |
|---|---|---|---|
| `config` | integer | Yes | `0` ignore, `1` warn, `2` pause the print. A boolean is also accepted. |

**Reply:** plain ack.

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","config":2}}
```

```json
{"system":{"command":"set_door_stat","sequence_id":"20090","result":0}}
```

### `system.ext_cmd`

Carries a command for one of the Printer's extensions.\
Slicer → Printer · outside the levels

The manifest lists the Printer's extensions by name ([The `extensions` object](12-versioning.md#the-extensions-object)). A client MUST send the command only for an extension that the manifest lists and that the client knows, because only the extension defines what the command does.

| Field | Type | Required | Description |
|---|---|---|---|
| `extension` | object | Yes | Everything that concerns the extension, as below. |
| `extension.name` | string | Yes | The name of the extension the command is for, as the manifest lists it. |
| `extension.action` | string | Yes | What the extension is to do, one of the actions it defines: lower-case letters `a`–`z`, digits, `_`, `-` and `.`, beginning with a letter or a digit. |
| other fields of `extension` | any | As the extension defines | The parameters of the action. OPCP defines none. |

**Reply:** `result` as for every command, and an `extension` object that repeats the request's `name` and `action`, because every client receives the reply, and holds the fields the extension answers with. **Errors:** `-19` when the Printer has no extension of that name, when the extension does not have the action, or when `name` or `action` is missing or invalid; the Printer then does nothing. An error reply carries `extension` with `name` and `action` too, unless the request gave no usable ones.

```json
{"system":{"command":"ext_cmd","sequence_id":"20091","extension":{"name":"acme","action":"purge_nozzle","length_mm":40}}}
```

```json
{"system":{"command":"ext_cmd","sequence_id":"20091","result":0,"extension":{"name":"acme","action":"purge_nozzle","purged_mm":40}}}
```

## Commands outside the protocol

A Slicer may send commands that OPCP does not define. A Printer answers them `result -19`, optionally with `reason`, as it answers every command it does not implement ([What a Printer must do](#what-a-printer-must-do)). A command for an extension is not one of them: it goes in [`system.ext_cmd`](#systemext_cmd).


## Implementation checklist

- [ ] Implement the commands of every level you claim, from the Level column of the [summary](#summary): at least level 2 (`pushing.pushall`, `info.get_version`, `info.get_capabilities`, the outbound `print.push_status`) and, for a usable printer, level 3 (`print.pause`, `print.resume`, `print.stop`, `print.emergency_stop`, `print.set_bed_temp`, `print.set_nozzle_temp`, `print.xyz_ctrl`, `print.home`, `print.set_extrusion_length`, `print.motors_off`, `print.gcode_line`, `print.set_fan`, …) and level 4 (`print.gcode_file`, the [file commands](#files) `files.space`, `files.list`, `files.metadata` and `files.delete`, and the download and upload transfers).
- [ ] Answer `pushing.pushall` with a `msg: 0` status frame carrying your own `sequence_id`.
- [ ] Return `module[]` from `info.get_version` with `name` and `sw_ver` on every entry and `sn` on every entry other than `ota` and `xm`.
- [ ] Return the capability manifest from `info.get_capabilities`, with a truthful flag for each feature you know, `support_fms`, `support_filament_slots` and `support_filament_mapping` among them.
- [ ] Answer `pushing.pushall`, `info.get_version` and `info.get_capabilities` from current state, never from a duplicate cache.
- [ ] Treat `xyz_ctrl` `distance` as millimetres and `dir` as the sign of the move along the axis, applied as given, and `position` as millimetres in the coordinates of the printer's G-code moves; accept X, Y and Z only, and refuse a request with both forms or neither, an axis that is not homed, and any move while a job is preparing or printing.
- [ ] Refuse `print.home` while a job is preparing or printing, and for `z` while it is paused; answer once the command was successfully sent to the firmware, and report how it ends in `home_state`.
- [ ] Refuse `print.set_extrusion_length` when the tool it names is not the current one, and while a job is preparing or printing; refuse `print.motors_off` while a job is preparing, printing or paused.
- [ ] Leave the firmware's coordinate modes as they were after a jog, a move to a position or an extrusion, whether it ran or was refused.
- [ ] Report a gate signal (a `support_*` flag, `cali_version`, `upgrade_state`) only for a command you implement; [Capability flags](04-status-reporting.md#capability-flags) gives each flag's meaning. Availability-only flags (`support_remote_liveview`, `support_remote_file_transfer`, `support_model_download`, `support_internal_storage_print`, `support_upgrade_kit`) gate no command and carry no credentials, endpoints or new commands.
- [ ] If you report `support_consistency_recovery` `true`: report `upgrade_state.consistency_request` truthfully, refuse print starts (`print.project_file`, `print.gcode_file`) with `result -19` while it is `true`, while `force_upgrade` is `true`, or while an update is in progress (`dis_state` `2` or an in-progress `status`), accept `upgrade.consistency_confirm` `{src_id: 1}` only for an outstanding request with no mandatory update or update in progress, keep `result 0` an acceptance rather than a repair, clear `consistency_request` only after successful verification (a `UPGRADE_SUCCESS` report may clear it when verification already completed, or a later report may clear it after success) and retain or reassert it on failure, and refresh versions through `info.get_version`; send no URL or image and define no rollback. Report `module_profiles` with `selected_id` and `running_id` referencing `profiles` or `null`.
- [ ] Treat `print.emergency_stop`, and any `gcode_line` containing `M112`, as an emergency stop that bypasses queued work and any command rate limit, and never refuse one because a job is running.
- [ ] Pass every other `gcode_line` script to the firmware unchanged.
- [ ] Implement `print.set_fan` for `fan_index` `1`, the active tool's part-cooling fan, `2` auxiliary and `3` chamber, rounding `speed`, a percentage, to your fan's steps; report `support_aux_fan` and `support_chamber_fan` in the manifest, set each tool's `part_fan`, and answer `-19` for a fan you do not have.
- [ ] If you report `support_airflow_control`, implement `print.set_airflow`: accept only a mode advertised in `device.airflow.modes[]`, accept `cooling_filter_enabled` only with mode `cooling` and `support_cooling_filter` `true`, refuse invalid or unsupported requests `-19`, and report effective `device.airflow` state after the numeric ack. Report only non-standard actuators in `device.airflow.parts[]`, keep fixed fan indices, `fan_gear`, fan speed strings, `print.set_fan` and `print_options.air_purification` canonical and unchanged, validate unique part ids, mode policy refs, disjoint manual/off sets and `min_percent` no greater than `max_percent`, and allow off `0` below minimum. Never publish raw vendor airflow numbers, submodes, packed ids or `255`; require verified adapter translation of unverified submode polarity.
- [ ] If you purify the chamber air after a print and report `support_air_purification` `1` or more: report `stg_cur` `66` while you purify, stop on the command, and change nothing when it arrives outside stage `66`.
- [ ] Answer `system.ledctrl` for `toolhead_light` with the active tool's light, and a node without a light, such as `work_light` on a Printer without one, with `-19`.
- [ ] If you report `support_idle_heating_protection` `true`, accept `print.print_option` `idle_heating_protection` `0`/`1`, refuse unsupported, unavailable or invalid values with `result -19`, and report the boolean readback in `print_options.idle_heating_protection` after the numeric ack.
- [ ] Choose the `result` of `set_ctt` and `ams_change_filament` independently of related condition notifications.
- [ ] Answer every command you do not implement, including a gated command whose gate you do not meet and the [commands outside the protocol](#commands-outside-the-protocol), with `result -19`.
- [ ] If you implement `print.select_extruder`: refuse it with `-19` while a job is in progress (`PREPARE`, `SLICING`, `RUNNING` or `PAUSE`) and for a tool you cannot switch to.
- [ ] With more than 15 tools: report `support_tool_select` `false`, refuse `print.select_extruder` for every tool, and refuse with `-19` every `extruder_index` or `extruder_id` other than 0 and every `filament_mapping` entry whose slot cannot reach tool 0.
- [ ] Address every slot in a command, a reply or a calibration entry by `ams_id` and `slot_id`, ignore `tray_id` and `target`, and keep `extruder_id` and `nozzle_id` where an entry carries them.
- [ ] If you report `support_zone_drying` `true`: accept `print.ams_zone_drying` for each dryable topology zone, validate parent-unit ownership, zone dryability, temperature range with unit-range inheritance when omitted, duration, state and conflicts with `-19`, let stop address only that zone, and report zone state as in [Drying zones](06-filament.md#drying-zones); keep `support_remote_dry` unit-wide only.
- [ ] If you report `support_manual_multicolor` `true`, accept `cols`/`ctype` as a pair on `print.ams_filament_setting` under `support_filament_slots`: gradient `0` and segmented `1` at least two colours, single `2` exactly one, `tray_color` matching the first, malformed pairs/colours refused `-19` with no partial write, success reply echoes stored metadata, single-colour writes remove prior metadata, and empty material/id clear semantics take precedence; keep status `ctype` permissive for historical/unknown values.
- [ ] Carry out `pa_profile_mode` (`shared`/`per_nozzle`, with `shared` scoped to compatible material and nozzle types and automatic flow-dynamics calibration taking precedence) and `external_change_assist` on both print starts only under `support_pa_profile_mode` and `support_external_change_assist`; refuse unsupported options `-19` before side effects, keep absent options at existing behavior, and leave closed `filament_mapping` entries unchanged.
- [ ] Answer `info.get_print_history` from all the history you keep, never from a cached copy, also while the firmware is disconnected: apply `filter`, `status`, `since`, `until` and `offset`, give `total` in every success reply, the matching jobs newest first, at most `limit`, `stats` over every finished job you keep or deleted with `info.delete_print_history`, whatever the query leaves out, and the `info` object within 48 KiB, with `jobs` ended and `truncated` set when over. Keep each job's id, 1 to 64 characters, stable and never reuse it. Refuse an invalid `filter`, `status`, `since`, `until` or `offset`, including a `status` list longer than 6 entries or a numeric string for `since`, `until` or `offset`, with `-19`. Without jobs, answer with `jobs` `[]` and `total` `0`, and every total in `stats` `0` unless deleted jobs are still counted there.
- [ ] If you report `support_files_batch` `true`: accept `paths` on `files.delete` and `files.metadata`, and handle the entries in order under the rules of a single file, except that a delete counts a file that does not exist as deleted. List every entry a delete does not know it deleted in `failed`; reply within the 10 s reply time, starting no entry once too little of it is left, answering `-4`, or the `result` of an earlier entry that failed, with every entry not finished in `failed`, and start no entry after you reply. Give a metadata read's files in `results[]`, each with its own `result`, and the ones it did not reach in `deferred`, also when the reply's `result` is the first failure's code. Refuse a request with both `path` and `paths`, too many `paths`, or `paths` over 48 KiB (`"paths too long"`), with `-19` and nothing done.
- [ ] If you report `support_print_history_delete` `true`: implement `info.delete_print_history` by `ids`, a range or `all`; never delete a job that is printing or paused, and keep counting the finished jobs you delete in `stats`; answer an id you do not hold, or would not return to the sender, as deleted; list the ids not known to be deleted in `failed`, and give `deleted`, the jobs you know you deleted, for a range or `all`. Reply within the 10 s reply time, starting no deletion once too little of it is left, answer `-4` or the `result` of an earlier id that failed, and start no deletion after you reply. Refuse none or more than one of the three forms, an `ids` outside 1 to 50 entries or with an invalid id, a non-integer `since` or `until`, or an `all` other than `true`, with `-19` and nothing deleted.
