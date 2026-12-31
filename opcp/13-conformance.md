# Conformance

Part of the [Orca Printing Communication Protocol](README.md) specification.

This chapter defines what it means to conform to OPCP, for a Printer and for a Client. It gives the six levels that a Printer can claim, with an index of what belongs to each, and it names the artifacts published with the specification.

## Conformance targets

The two conformance targets are the two roles of the protocol ([The system at a glance](README.md#the-system-at-a-glance)).

**Printer.** A Printer conforms at level *N* when it meets every requirement that this specification places on a Printer, a sender or a receiver for levels 1 to *N*, and for each feature of a higher level that it has ([Levels](#levels)). A requirement on optional hardware, or on a feature behind a gate such as a capability flag ([Command gating](04-status-reporting.md#command-gating)), binds only a Printer that has the hardware or reports the gate. A requirement on a Printer without them, such as the answer to a command it does not implement ([Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility)), binds that Printer.

**Client.** A Client conforms when it meets every requirement that this specification places on a Client, a sender or a receiver, for the parts of the protocol it uses. A Client claims no level.

The requirement keywords have the meaning that [Conventions](README.md#conventions) gives them: a Printer or a Client that departs from a SHOULD or a SHOULD NOT with a valid reason still conforms.

## Levels

The six levels are 1 [Visible](#level-1-visible), 2 [Connected](#level-2-connected), 3 [Controllable](#level-3-controllable), 4 [Printable](#level-4-printable), 5 [Multi-material](#level-5-multi-material) and 6 [Camera](#level-6-camera). [What a printer has to implement](README.md#what-a-printer-has-to-implement) gives an overview of them.

A Printer that claims a level implements that level and the levels below it, and so conforms at each of them. No message carries a claim: the capability manifest and status say what a Printer offers ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities)). A Printer can have a feature of a level that it does not claim, and the requirements on that feature then bind it all the same. One with a camera and no filament slot, for example, claims level 4 at most, and still reports and serves its camera as [Camera](08-camera.md) defines.

The index below gives the level of each endpoint, command, message, status field and manifest entry, with a link to the section that defines it. A requirement on one of these belongs to its level. Any other requirement belongs to the level from which its chapter applies, which the chapter's introduction names.

The index holds no requirement of its own: the linked section gives the requirement and any condition on it. The last column of its tables says whether the level needs the entry:

- **required**: the level includes it.
- **optional**: the level does not depend on it. The linked section can still recommend it.
- **with** and a name: the level includes it for a Printer that has or reports what is named, such as the capability flag that gates it.

The level of a command is the Level column of the [command summary](05-commands.md#summary), and that section says which commands of its level a Printer implements. The index names the commands that a level requires; the summary has them all.

### Level 1: Visible

[Discovery](01-discovery.md) applies from this level.

| Kind | Name | Needed |
|---|---|---|
| Endpoint | [SSDP search](01-discovery.md#ssdp-search) | required |
| Endpoint | [Identity page `GET /`](01-discovery.md#manual-add-by-ip-address) | required |
| Message | [Search response](01-discovery.md#search-response-printer--client) | required |
| Message | [Announcement](01-discovery.md#announcements-optional) | optional |
| Identity value | [`device_id`](01-discovery.md#device-identity) | required |
| Identity value | [`device_name`](01-discovery.md#device-identity) | optional |
| Identity value | [`model_id`](01-discovery.md#device-identity) | with a vendor's system profile |

### Level 2: Connected

These chapters apply from this level: [LAN connection and handshake](02-lan-connection.md), [Message envelope and conventions](03-message-envelope.md), [Status reporting and data model](04-status-reporting.md), [Command reference](05-commands.md), [Security](11-security.md), [Versioning and extensions](12-versioning.md) and [Error identifiers](14-error-identifiers.md).

| Kind | Name | Needed |
|---|---|---|
| Endpoint | [LAN session `GET /mqtt`](02-lan-connection.md#addressing) | required |
| Session | [WebSocket upgrade](02-lan-connection.md#websocket-upgrade), [MQTT CONNECT](02-lan-connection.md#mqtt-connect), [CONNACK](02-lan-connection.md#connack), [access code](02-lan-connection.md#lan-authentication-and-the-access-code), [topics](02-lan-connection.md#topics-and-qos), [handshake](02-lan-connection.md#handshake), [signs of life](02-lan-connection.md#keep-alive-and-liveness), [end of a session](02-lan-connection.md#disconnect) | required |
| Command | [`pushing.pushall`](04-status-reporting.md#pushingpushall), [`info.get_version`](04-status-reporting.md#version-reporting-infoget_version), [`info.get_capabilities`](04-status-reporting.md#capability-reporting-infoget_capabilities) | required |
| Message | [Reply](03-message-envelope.md#reply-fields), [status report `print.push_status`](04-status-reporting.md#printpush_status), [manifest push](04-status-reporting.md#manifest-lifetime) | required |
| Message | [`event.client.connected`, `event.client.disconnected`](05-commands.md#eventclientconnected--eventclientdisconnected) | optional |
| Status field | [`gcode_state`](04-status-reporting.md#print-state-machine) | required |
| Status field | [`print_percent`, `print_remain_time`, `subtask_name`](04-status-reporting.md#job-and-progress) | required |
| Status field | [`print_error`, `hms`](04-status-reporting.md#errors) | required |
| Status field | [`nozzle_temper`, `nozzle_target_temper`, `bed_temper`, `bed_target_temper`](04-status-reporting.md#temperatures) | required |
| Status field | [`device.extruder`](04-status-reporting.md#tool-status), [`device.nozzle`](04-status-reporting.md#nozzle-status) | required |
| Status field | [`console`](04-status-reporting.md#console-output) | optional |
| Status field | [`wifi_signal`](04-status-reporting.md#connectivity) | optional |
| Status field | [`homed_axes`, `print_options`](04-status-reporting.md#homed-axes-and-print-options) | optional |
| Status field | [`print_options.idle_heating_protection`](04-status-reporting.md#homed-axes-and-print-options) | optional |
| Status field | [`device.settings`](04-status-reporting.md#device-settings) | optional |
| Status field | [`device.storage`, `device.upgrade_kit_installed`, `device.power`, `device.filament_switches`, `device.links`, `device.firmware`](04-status-reporting.md#device-hardware-power-and-links) | optional |
| Status field | [`device.mode`, `device.extension_modules`](04-status-reporting.md#device-modes-and-extension-modules) | optional |
| Status field | [`device.nozzle` reader fields, `racks`, `exchange` and per-nozzle fields including `material` and `flow_class`](04-status-reporting.md#nozzle-status) | optional |
| Manifest entry | [`protocol_version`, `schema_version`](04-status-reporting.md#capability-reporting-infoget_capabilities) | required |
| Manifest entry | [`capabilities.flags`](04-status-reporting.md#capability-flags), [`capabilities.topology`](06-filament.md#topology) | optional |
| Manifest entry | [`capabilities.device_modes`, `capabilities.extension_types`](04-status-reporting.md#capability-reporting-infoget_capabilities) | optional |
| Manifest entry | [`support_upgrade_kit`](04-status-reporting.md#capability-flags) | optional |

### Level 3: Controllable

This level adds the control of the printer and of a running job, in the [Command reference](05-commands.md) and in [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop).

| Kind | Name | Needed |
|---|---|---|
| Command | [`print.pause`, `print.resume`, `print.stop`](05-commands.md#printpause--printresume--printstop), [`print.emergency_stop`](05-commands.md#printemergency_stop) | required |
| Command | [`print.clean_print_error`](05-commands.md#printclean_print_error), [`print.idle_ignore`, `print.ignore`](05-commands.md#printidle_ignore--printignore), [`system.uiop`](05-commands.md#systemuiop), [`print.buzzer_ctrl`](05-commands.md#printbuzzer_ctrl) | required |
| Command | [`print.set_bed_temp`](05-commands.md#printset_bed_temp), [`print.set_nozzle_temp`](05-commands.md#printset_nozzle_temp) | required |
| Command | [`print.xyz_ctrl`](05-commands.md#printxyz_ctrl), [`print.home`](05-commands.md#printhome), [`print.set_extrusion_length`](05-commands.md#printset_extrusion_length), [`print.motors_off`](05-commands.md#printmotors_off) | required |
| Command | [`print.gcode_line`](05-commands.md#printgcode_line) | required |
| Command | [`print.print_speed`](05-commands.md#printprint_speed), [`system.ledctrl`](05-commands.md#systemledctrl) | required |
| Command | [The gated commands of this level](05-commands.md#summary) | with the gate of each |
| Command | [`print.set_airflow`](05-commands.md#printset_airflow) | optional |
| Command | [`upgrade.consistency_confirm`](05-commands.md#upgradeconsistency_confirm) | optional |
| Request field | [`idle_heating_protection` of `print.print_option`](05-commands.md#printprint_option) | optional |
| Status field | [`home_state`](04-status-reporting.md#homed-axes-and-print-options) | with `print.home` |
| Status field | [`chamber_temper`, `ctt`](04-status-reporting.md#temperatures) | optional |
| Status field | [`filament_box_heaters`](04-status-reporting.md#filament-box-heaters) | optional |
| Status field | [`fan_gear`, `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed`, `spd_mag`, `spd_lvl`, `lights_report`](04-status-reporting.md#fans-speed-and-lights) | optional |
| Status field | [`device.airflow`](04-status-reporting.md#airflow) | optional |
| Status field | [`stg`, `stg_cur`, `stg_cd`, `gcode_line_number`](04-status-reporting.md#stage-fields) | optional |
| Status field | [The stage of the chamber-air purification](05-commands.md#printclose_air_filt) | with `support_air_purification` |
| Status field | [`cali_version`](04-status-reporting.md#fields-defined-in-other-chapters) | optional |
| Status field | [`upgrade_state`](04-status-reporting.md#firmware-update-state), [`online.version`](04-status-reporting.md#connectivity) | optional |
| Status field | [`upgrade_state.consistency_request`](04-status-reporting.md#firmware-update-state), [`upgrade_state.module_profiles[]`](04-status-reporting.md#firmware-module-profiles) | optional |
| Status field | [The capability flags in status](04-status-reporting.md#storage-and-status-level-capability-flags) | optional |
| Manifest entry | [The flags that gate commands of this level](04-status-reporting.md#capability-flags), [`part_fan` of a tool in the topology](06-filament.md#topology) | optional |
| Manifest entry | [`support_idle_heating_protection`, `support_airflow_control`, `support_cooling_filter`, `support_consistency_recovery`](04-status-reporting.md#capability-flags) | optional |

### Level 4: Printable

This level adds the storage, the file commands, the byte transfers and the print starts of [Files and print jobs](07-files-and-print-jobs.md), and the [print history](05-commands.md#print-history).

| Kind | Name | Needed |
|---|---|---|
| Endpoint | [Download `GET /files/download`](07-files-and-print-jobs.md#downloading-a-file) | required |
| Endpoint | [Upload `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit`](07-files-and-print-jobs.md#uploading-a-file) | required |
| Endpoint | [Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload) | required |
| Storage | [`gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) | required |
| Storage | [`timelapse` root](07-files-and-print-jobs.md#timelapse) | with timelapse videos |
| Command | [`print.project_file`](07-files-and-print-jobs.md#printproject_file), [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file) | required |
| Command | [`files.space`](07-files-and-print-jobs.md#free-space), [`files.list`](07-files-and-print-jobs.md#listing-a-directory), [`files.metadata`](07-files-and-print-jobs.md#file-metadata), [`files.delete`](07-files-and-print-jobs.md#deleting-and-moving-files) | required |
| Command | [`info.get_print_history`](05-commands.md#infoget_print_history) | required |
| Command | [`files.move`, `files.mkdir`, `files.rmdir`](07-files-and-print-jobs.md#deleting-and-moving-files) | optional |
| Command | [The gated command of this level, and the gated fields of the commands above](05-commands.md#summary) | with the gate of each |
| Request field | [`pa_profile_mode`, `external_change_assist` of `print.project_file`](07-files-and-print-jobs.md#printproject_file) and [`print.gcode_file`](07-files-and-print-jobs.md#printgcode_file) | optional |
| Status field | [`sdcard`, `support_send_to_sd`](07-files-and-print-jobs.md#storage-state-in-printpush_status) | required |
| Status field | [The status of a started job](07-files-and-print-jobs.md#job-status-in-printpush_status) | required |
| Status field | [`gcode_file`, `plate_idx`](07-files-and-print-jobs.md#job-status-in-printpush_status) | optional |
| Status field | [`layer_num`, `total_layer_num`, `gcode_file_prepare_percent`, `thumbnail_url`](04-status-reporting.md#job-and-progress) | optional |
| Status field | [The stage of a job option](07-files-and-print-jobs.md#job-options) | with the flag of the option |
| Manifest entry | [`support_send_to_sd`, and the flags that gate a command, a field or a job option of this level](04-status-reporting.md#capability-flags) | optional |
| Manifest entry | [`support_pa_profile_mode`, `support_external_change_assist`, `support_internal_storage_print`, `support_remote_file_transfer`, `support_model_download`](04-status-reporting.md#capability-flags) | optional |

### Level 5: Multi-material

[Filament system](06-filament.md) applies from this level. The [command summary](05-commands.md#summary) gives the gates of the commands that have one.

| Kind | Name | Needed |
|---|---|---|
| Command | [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | with `support_filament_slots` |
| Command | [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) | with `support_fms` |
| Command | [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) | with `support_remote_dry` |
| Command | [The other commands of this level](05-commands.md#summary) | optional |
| Command | [`print.ams_zone_drying`](06-filament.md#printams_zone_drying--dry-a-unit-zone) | optional |
| Request field | [`filament_mapping` of a print start](06-filament.md#per-print-filament-mapping) | with `support_filament_mapping` |
| Request and reply fields | [`cols`, `ctype` of `print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) | optional |
| Status field | [The slot group](06-filament.md#the-slot-group): [`ams`](06-filament.md#the-ams-object) with its [units](06-filament.md#units) and [trays](06-filament.md#trays-amsamstray-and-vir_slot), and [`vir_slot`](06-filament.md#external-slots-vir_slot) | required |
| Status field | [The active slot of each tool](06-filament.md#active-slot) | required |
| Status field | [`ams_status`](04-status-reporting.md#filament-change-progress) | optional |
| Status field | [The drying fields of a unit](06-filament.md#printams_filament_drying--dry-a-unit) | with `support_remote_dry` |
| Status field | [`ams.backup_groups[]`](06-filament.md#backup-groups) | optional |
| Status field | [Unit `dry_fan1_on`, `dry_fan2_on`](06-filament.md#units), [unit `zone_info[]`](06-filament.md#drying-zones) | optional |
| Manifest entry | [`support_filament_slots`, `support_fms`, `support_filament_mapping`, `support_remote_dry`](06-filament.md#capability-advertisement) | required |
| Manifest entry | [`capabilities.topology`](06-filament.md#topology), with its [units](06-filament.md#units) | required |
| Manifest entry | [`support_update_remain`](04-status-reporting.md#capability-flags) | optional |
| Manifest entry | [`material_units[].zones[]`](06-filament.md#drying-zones), [`tools[].material_support`](06-filament.md#topology), [`nozzle_racks[]`](06-filament.md#nozzle-racks) in the topology | optional |
| Manifest entry | [`capabilities.calibration.pa_auto_method`](06-filament.md#calibration-capability) | optional |
| Manifest entry | [`support_manual_multicolor`, `support_filament_setting_while_printing`, `support_filament_change_abort`, `support_filament_32_colors`, `support_zone_drying`](06-filament.md#capability-advertisement) | optional |

### Level 6: Camera

[Camera](08-camera.md) applies from this level, and to every Printer that has a camera, whatever level it claims. Every command of the level is gated.

| Kind | Name | Needed |
|---|---|---|
| Endpoint | [The URLs of the streams](08-camera.md#lan-playback) | required |
| Command | [`camera.ipcam_timelapse`](08-camera.md#camera-control-commands), [`camera.ipcam_get_media_info`](08-camera.md#cameraipcam_get_media_info), [`camera.ipcam_delete_oldest_timelapse`](08-camera.md#cameraipcam_delete_oldest_timelapse) | with `support_timelapse` |
| Command | [`xcam.xcam_control_set`](08-camera.md#camera-ai-modules-xcam) | with an AI detector |
| Command | [The other commands of this level](05-commands.md#summary) | optional |
| Status field | [`ipcam.streams`](08-camera.md#streams-entries) | required |
| Status field | [The other fields of `ipcam`, including `ipcam.recording` and `ipcam.virtual_camera`](08-camera.md#advertising-the-camera-in-status) | optional |
| Status field | [`device.cam.tl_free_kb`, `device.cam.tl_total_kb`](08-camera.md#timelapse-storage) | with `support_timelapse` |
| Status field | [`device.cam.has_timelapse_kit`](08-camera.md#timelapse-storage) | optional |
| Status field | [`xcam` detector states](08-camera.md#camera-ai-modules-xcam), including [additional detector states](08-camera.md#additional-detector-names-and-status-field-shapes) | with the corresponding detector |
| Status field | [Additional `xcam` sensitivity fields](08-camera.md#additional-detector-names-and-status-field-shapes) | optional |
| Manifest entry | [The flags that gate commands of this level](04-status-reporting.md#capability-flags) | optional |
| Manifest entry | [`support_internal_timelapse`, `support_remote_liveview` and the `support_xcam_*` flags](04-status-reporting.md#capability-flags) | optional |

### Outside the levels

No level requires the commands of this table. The requirements on them bind a Printer that reports the gate, whatever level it claims ([Commands outside the levels](05-commands.md#commands-outside-the-levels)).

| Command | What goes with it | Gate |
|---|---|---|
| [`print.skip_objects`](05-commands.md#printskip_objects) | Status [`s_obj`](04-status-reporting.md#fields-defined-in-other-chapters), endpoint [`GET /files/project_file`](07-files-and-print-jobs.md#files-of-the-current-project) | `support_skip_objects` |
| [`print.select_extruder`](05-commands.md#printselect_extruder) | — | `support_tool_select` |
| [`print.extrusion_cali`](05-commands.md#printextrusion_cali), [`print.extrusion_cali_get_result`](05-commands.md#printextrusion_cali_get_result) | — | `support_pa_calibration` |
| [`print.extrusion_cali_sel`](05-commands.md#printextrusion_cali_sel) | — | status `cali_version` |
| [`print.flowrate_cali`](05-commands.md#printflowrate_cali), [`print.flowrate_get_result`](05-commands.md#printflowrate_get_result) | — | `support_flow_ratio_calibration` |
| [`print.nozzle_rack_move`](05-commands.md#printnozzle_rack_move), [`print.nozzle_rack_read`](05-commands.md#printnozzle_rack_read), [`print.nozzle_rack_confirm`](05-commands.md#printnozzle_rack_confirm) | Rack topology [`nozzle_racks[]`](06-filament.md#nozzle-racks) and status [`device.nozzle`](04-status-reporting.md#nozzle-status) | `support_nozzle_rack_control` |
| [`system.set_door_stat`](05-commands.md#systemset_door_stat) | — | `support_door_check` |
| [`system.ext_cmd`](05-commands.md#systemext_cmd) | [`extensions`](12-versioning.md#the-extensions-object) in status and in the manifest | the extension's entry in the manifest's `extensions` |

No level requires the optional status fields of the [Field registry](04-status-reporting.md#field-registry) that no table above names, nor `agent_id` and `capabilities.machine_model` of the [capability manifest](04-status-reporting.md#capability-reporting-infoget_capabilities). The requirements on them apply from level 2, as [Status reporting](04-status-reporting.md) does.

## Conformance artifacts

The artifacts are published in the repository of this specification, `https://github.com/OrcaSlicer/OPCP`. Each path is relative to its root.

| Artifact | Path | Kind |
|---|---|---|
| Message schema | `orca_printer_comm_v1_1.schema.json` | JSON Schema 2020-12: the messages, the capability manifest included |
| Golden traces | `golden/*.jsonl` | JSON Lines: example exchanges and individual message shapes |
| Negative traces | `negative/*.jsonl` | JSON Lines: malformed messages, refusals and recovery |
| Code catalogue | `catalogs/hms_en_opcp.json` | JSON: the codes that OPCP defines, with their texts ([The OPCP catalogue](14-error-identifiers.md#the-opcp-catalogue)) |
| Conformance checklist | `conformance_checklist.md` | Form for the outcome of a check |
| Testing document | `testing.md` | How to check an implementation, and what the artifacts cover |

The text of this specification is normative: where an artifact and the text differ, the text wins. The codes of the catalogue and their meaning are themselves part of the specification.

A Printer's messages SHOULD validate against the message schema. A message that validates can still break a rule that the schema does not express, and a trace is an example, not a rule.
