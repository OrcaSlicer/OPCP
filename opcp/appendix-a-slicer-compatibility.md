# Appendix A: Slicer compatibility

Part of the [Orca Printing Communication Protocol](README.md) specification.

OrcaSlicer's device layer builds the commands and parses the status of every printer agent the Slicer has. The Orca agent, which speaks this protocol, rewrites a few of those commands, refuses some before they leave the Slicer, and passes everything else to the Printer as the device layer built it. The status a Printer reports goes through the same device layer, where a few fields switch how the Slicer reads the rest. This appendix collects what a Printer meets because of that. Read it when a Slicer message arrives that no other chapter mentions, or when a status field changes the Slicer's behaviour in a way you did not expect.

## In brief

- On every (re)connect the Slicer sends `pushing.pushall`, `info.get_version` and `info.get_capabilities` with fixed ids, and never `pushing.start` or `system.get_access_code` ([Handshake](02-lan-connection.md#handshake)).
- The Slicer shows a Printer that has published nothing for 30 s as disconnected, so a Printer publishes on the report topic at least every 10 s, an empty diff when nothing else went out ([Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness)).
- A `sequence_id` repeated in a new session is not a duplicate: the Slicer restarts at 20000 and its handshake always uses 20002–20004 ([Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency)).
- The Orca agent rewrites a few user actions: `xyz_ctrl` carries `distance`, `ams_get_rfid` carries `tray_id`, and temperatures are set with `set_nozzle_temp` and `set_bed_temp` instead of G-code ([Commands](#commands)).
- Commands that the device layer builds for other agents still reach a Printer, which answers those it does not implement with OPCP `errno 2147500034` ([Device-layer messages a Printer still receives](05-commands.md#device-layer-messages-a-printer-still-receives)).
- `cfg`, `fun`, `aux` and `stat` together switch the Slicer to the bit-field status form, so a Printer sends them only if it handles `print.set_fan` and the `device.*` objects they unlock ([Status fields that switch the Slicer's behaviour](#status-fields-that-switch-the-slicers-behaviour)).
- A Printer advertises its cameras in `ipcam.stream_mode` and leaves out the camera fields that other agents read ([Status fields](#status-fields)).

## Commands

| Treatment | Commands |
|---|---|
| Rewritten by the Orca agent | See the next table |
| Refused by the Orca agent before sending | AMS calibration (`M620 C`) and camera start, which it does not translate; the `print.ams_*` commands and `print.auto_stop_ams_dry` that the Printer's capability manifest does not enable ([How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest)). All return the local error −7010 |
| Built by the device layer, outside the protocol, and accepted by the reference implementation | `print.set_fan`, for `fan_index` 1 to 3 (part cooling, auxiliary, chamber) |
| Built by the device layer but not accepted by the reference implementation (`errno` −19) | `print.set_airduct`, `print.extrusion_cali_sel`, `print.set_against_continued_heating_mode`, `print.close_air_filt`, `print.get_auto_nozzle_mapping`, `print.nozzle_holder_ctrl`, `print.holder_nozzle_refresh`, `print.nozzle_info_confirm`, `camera.ipcam_cap_pic_set`, `camera.ipcam_delete_oldest_timelapse`, `camera.ipcam_get_media_info`, `upgrade.mc_for_ams_firmware_upgrade`, `upgrade.wtm_upgrade`. Several are sent only when the status advertises the matching feature (`set_airduct`: [Device-layer messages a Printer still receives](05-commands.md#device-layer-messages-a-printer-still-receives)) |

What the Orca agent sends for the user actions it rewrites:

| User action | Orca agent sends |
|---|---|
| Jog an axis | `xyz_ctrl` `{axis, dir, distance}`, `distance` positive in mm |
| Set nozzle temperature | `set_nozzle_temp` `{extruder_index: 0, target_temp}` |
| Set bed temperature | `set_bed_temp` `{temp}` |
| Home | `back_to_center` when `fun` bit 32 is set, else `gcode_line` with `G28` (`G28 X` while printing); a Printer that sends no `fun` always gets the G-code |
| Re-read a tray's RFID | `ams_get_rfid` `{tray_id}`: the global index `ams_id × 4 + slot` when the status lacks `cfg`/`fun`/`aux`/`stat`; when it carries all four (or sets bit 9 of `flag3`), the slot index within its unit, with the unit dropped |
| Select a tray | `ams_change_filament` `{target}` |
| Edit a slot's filament | `ams_filament_setting` without `setting_id`; refused locally unless the Printer advertises `filament_slots` |

Everything else reaches the Printer as the device layer builds it. [Device-layer messages a Printer still receives](05-commands.md#device-layer-messages-a-printer-still-receives) lists those messages, when the Slicer sends each, and how a Printer answers; [Device-layer commands outside the protocol](05-commands.md#device-layer-commands-outside-the-protocol) lists the ones a Printer answers as unsupported.

## Status fields

The Slicer ignores status keys it does not know, so a Printer may add fields freely. These known fields are read in a way their names do not suggest:

| Fields | How the Slicer reads them |
|---|---|
| `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed` | As steps 0–15, unless `fan_gear` is present ([Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights)) |
| `cfg`, `fun`, `aux`, `stat` | As capability bit fields; all four together switch the Slicer to the bit-field status form ([below](#status-fields-that-switch-the-slicers-behaviour)) |
| `ipcam` | The Orca agent takes cameras from `stream_mode[]` ([`stream_mode` entries](08-camera.md#stream_mode-entries)); `rtsp_url`, `liveview` and `tutk_server` are read only by other agents |
| `nozzle_diameter`, `nozzle_type` | Only as a pair; when the status lacks them, the Orca agent fills them from `get_capabilities` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)) |

A Printer MAY omit the following fields, which the reference implementation does not send; fan readings then need `fan_gear` or 0–15 strings, and the speed menu needs `spd_lvl` ([L-SONAR-07](appendix-c-known-limitations.md#l-sonar-07)): `2D`, `3D`, `ams_status`, `ams_rfid_status`, `ap_err`, `aux_part_fan`, `batch_id`, `cali_version`, `canvas_id`, `care`, `design_id`, `err`, `err2`, `fail_reason`, `fan_gear`, `file`, `force_upgrade`, `fun2`, `gcode_file_prepare_percent`, `hms`, `home_flag`, `hw_switch_state`, `info`, `job`, `job_attr`, `job_id`, `lan_task_id`, `mapping`, `mc_action`, `mc_err`, `mc_print_error_code`, `mc_print_stage`, `mc_print_sub_stage`, `mc_stage`, `model_id`, `net`, `online`, `percent`, `plate_cnt`, `plate_id`, `plate_idx`, `prepare_per`, `print_gcode_action`, `print_real_action`, `print_type`, `profile_id`, `project_id`, `queue*`, `remain_time`, `s_obj`, `spd_lvl`, `state`, `stg`, `stg_cd`, `stg_cur`, `subtask_id`, `task_id`, `upload`, `ver`, `wifi_signal`, `xcam_status`.

> **Reference implementation.** OrcaSonar sends `chamber_temper` only when a chamber sensor is configured, `ams`/`vir_slot` only while a filament layout is active, and `device.extruder` with empty `cfg`/`fun`/`aux`/`stat` only for printers with two to fifteen tools numbered contiguously from 0, and accepts the `print.set_fan` that status form makes the Slicer send. Its fan fields are percentage strings (`"100"` for full speed), not 0–15 steps ([L-SONAR-07](appendix-c-known-limitations.md#l-sonar-07)). It also sends `support_send_to_sd`, `support_bed_leveling`, `klipper_state`, `current_layer`, `total_layer`, `filament_used_mm`, `mc_print_duration`, `extrude_factor`, `live_velocity`, `mcu_awake`, `topology_state`, `filament_state` and `ipcam.stream_mode`.

### Status fields that switch the Slicer's behaviour

| Field | Effect in the Slicer | Guidance |
|---|---|---|
| `cfg`, `fun`, `aux`, `stat` | All four present switches the Slicer to the bit-field status form: `device.*` (multi-extruder, airduct) is read, the fan UI sends `set_fan`, and hex bits drive MQTT homing (`fun` bit 32), MQTT jog (38) and MQTT bed control (39). Empty strings are accepted and yield all-zero bits | Send all four only when you need `device.extruder` parsing; the reference implementation sends `""` for each when the printer has two to fifteen tools, and handles `print.set_fan` |
| `nozzle_diameter` + `nozzle_type` | Nozzle data is parsed only when both are present | Provide them in `get_capabilities` topology (the agent adds them to status) or send both directly |
| `fan_gear`, `*_fan_speed` | Fan readout | Send `fan_gear` (packed 0–255 bytes) or strings on the 0–15 scale |
| `device.airduct` | Enables the airduct UI and `set_airduct` | Omit unless implemented |
| `ipcam.rtsp_url`, `ipcam.liveview`, `ipcam.tutk_server` | Camera selection in other agents | Omit; use `ipcam.stream_mode` |
| `online.version`, `upgrade_state.dis_state` | A change triggers `info.get_version` | Change them only when module versions change |
| `hms`, `home_flag`, `net`, `ver`, `queue*`, `2D`, `3D` | Diagnostics and features outside the protocol; the Slicer has texts for `hms` items only for a known serial prefix ([Errors](04-status-reporting.md#errors)) | MAY be omitted |

## Implementation checklist

- [ ] Accept every namespace the Slicer can send, and answer unknown commands with `result: "fail"`, `errno: 2147500034`, echoing `command` and `sequence_id`.
- [ ] Answer `pushing.pushall` with a `msg: 0` snapshot, not an acknowledgement.
- [ ] Publish on the report topic at least every 10 s even when idle: an empty diff when nothing else went out.
- [ ] Answer `info.get_version` with `module[]` entries that pass the Slicer's check (`sw_ver` always, `sn` except for `ota`/`xm`).
- [ ] Do not treat a `sequence_id` repeated in a new session as a duplicate: the Slicer restarts at 20000 and its handshake always uses 20002–20004.
- [ ] Send `cfg`/`fun`/`aux`/`stat` only if you also handle `print.set_fan` and the `device.*` objects they unlock.
- [ ] Report fans as `fan_gear` or 0–15 strings, and nozzle data as a `nozzle_diameter`/`nozzle_type` pair or through `get_capabilities`.
- [ ] Advertise cameras with `ipcam.stream_mode`, and leave out `ipcam.rtsp_url`, `ipcam.liveview` and `ipcam.tutk_server`.
- [ ] Accept `xyz_ctrl` with `distance` and `ams_get_rfid` with `tray_id`, the shapes the Orca agent sends.
