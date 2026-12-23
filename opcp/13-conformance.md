# Conformance and testing

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part defines what a Printer has to do to claim OPCP conformance and the smallest set of behaviours with which a Slicer connects to a Printer and shows its live status. It says where the published artifacts are (schemas, traces, the conformance checklist) and how to test an implementation with them, step by step. Use it to plan an implementation and to check it before release.

## In brief

- Pick the levels you implement ([Levels](#levels)). The [Implementation guide](implementation-guide.md) lists everything each level needs.
- Meet every row of the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table first: it is what a Slicer needs to connect and show live status.
- Fetch the schema, golden and negative traces and conformance checklist from this specification's repository ([Conformance artifacts](#conformance-artifacts)).
- Test in the order of [Validating an implementation](#validating-an-implementation): the schema, your captured traffic, the `/mqtt` probe script, and finally the conformance checklist.
- The [Implementation checklist](#implementation-checklist) also holds the checklist items of [Security](11-security.md) and [Versioning and extensions](12-versioning.md).

## Levels

This specification has one level vocabulary: the six implementation levels of the [overview](README.md#what-a-printer-has-to-implement) (1 Visible, 2 Connected, 3 Controllable, 4 Printable, 5 Multi-material, 6 Camera). The [Implementation guide](implementation-guide.md) lists, level by level, what a Printer listens on, answers, reports and declares, and the Level column of the [command summary](05-commands.md#summary) agrees with it.

A Printer that claims a level implements that level and the levels below it. Levels 1 and 2 are the smallest useful implementation, and a Printer that implements 1 to 4 is a complete single-tool printer; [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) shows its three answers.

## Minimal conforming Printer: requirements

The table lists what the [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) must do for a Slicer to connect and show live status. It is levels 1 and 2 of the [Implementation guide](implementation-guide.md) as a Slicer sees them on the wire, and each row is required for that. Chapter 4 gives the Printer's three connect-time answers in full.

| Behaviour | What happens without it | Defined in |
|---|---|---|
| Be found by discovery, or answer the identity page when added by IP | The Slicer never learns of the Printer | [Discovery](01-discovery.md) |
| Accept the WebSocket upgrade at `/mqtt` on port 8280 with subprotocol `mqtt`, and MQTT 3.1.1 CONNECT with user `orcasonar` and the access code | No session | [LAN connection](02-lan-connection.md) |
| Grant the subscription to `device/{device_id}/report` | Requests are held and never sent | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| Answer `pushing.pushall` with a full `push_status` (`msg` `0`) | The Slicer has no full state | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| Answer `info.get_version` with at least one module, the main firmware named `ota`, a non-empty `sw_ver` on every module and an `sn` on every module other than `ota` and `xm` | Without modules the Slicer has no firmware list; with incomplete modules it re-sends `info.get_version` every 2 s, up to 11 times | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| Publish on the report topic at least every 10 s, whether or not anything changed (a minimal diff will do) | A client treats the Printer as gone after 30 s without a message | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| Report the status fields the registry marks **yes**, with the documented JSON types | Values missing or the rest of a report ignored | [Field registry](04-status-reporting.md#field-registry) |
| Reply to every command, echoing `command` and `sequence_id`, with `result` | Clients cannot learn a command's outcome | [Reply fields](03-message-envelope.md#reply-fields) |

A Slicer connects without an `info.get_capabilities` answer, but level 2 includes it: without it the Slicer sends no filament commands and does not learn the Printer's tools, units and fans ([Command gating](04-status-reporting.md#command-gating), [Topology](06-filament.md#topology)). Levels 3 to 6 add controls, printing, filament and camera; each level's section of the [Implementation guide](implementation-guide.md) ends with the checks that prove it.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    Slicer->>Printer: WebSocket upgrade at /mqtt, CONNECT, SUBSCRIBE report
    Printer-->>Slicer: 101, CONNACK 0, SUBACK
    Slicer->>Printer: pushing.pushall, info.get_version, info.get_capabilities
    Printer-->>Slicer: push_status msg 0 (full snapshot)
    Printer-->>Slicer: get_version reply with ota module
    Note over Slicer: full snapshot plus modules, so the Slicer has a complete state
    loop at least every 10 s
        Printer-->>Slicer: push_status msg 1 (changes only)
    end
    Note over Slicer: 30 s without any message, so the Slicer treats the Printer as gone
```

## Conformance artifacts

The schema, traces and checklist are published in this specification's repository, `https://github.com/OrcaSlicer/OPCP`. Each path below is relative to the root of that repository.

| Artifact | Path | Kind | Content |
|---|---|---|---|
| Message schema | `orca_printer_comm_v1_1.schema.json` | JSON Schema 2020-12 | One definition per known command and `print.push_status`, selected with `oneOf`, and the capability manifest, its `topology` included, in a successful `info.get_capabilities` reply or push; numeric-string `sequence_id`; ack fields `result`, `err_code`, `reason`. Unknown fields are allowed except forbidden status representations (`print.job`, `print.job_state`, `print.mapping`, `print.filament_mapping`, `print.ams_mapping`, AMS masks and unit `info`), inside `filament_mapping` entries and inside the tool entries of `device.extruder.info` |
| Golden traces (31 files) | `golden/` | JSON Lines | Expected-valid flows |
| Negative traces (21 files) | `negative/` | JSON Lines | Malformed input, refusals and recovery |
| Conformance checklist | `conformance_checklist.md` | Table | A template with one row per part of this specification: sections → check → artifacts → pass/fail → evidence ([step 4](#step-4-fill-in-the-conformance-checklist)) |

### What each trace covers

| Trace | Flow | Key expectation |
|---|---|---|
| `golden/01_connect_initial_sync` | The handshake: `pushall`, `get_version` and `get_capabilities`, sequence ids `20002` to `20004` | The first report is a full snapshot (`msg` `0`) with every field the registry requires of an idle single-tool Printer; the `get_version` and `get_capabilities` replies echo their requests' ids |
| `golden/02_print_lifecycle_pause_resume_cancel` | `project_file`, pause, resume, stop | Each request is acknowledged; `gcode_state` walks `PREPARE`, `RUNNING`, `PAUSE`, `RUNNING` again, then `FAILED` with `print_error` `0x0300400C` for the cancel |
| `golden/03_filament_change` | `ams_change_filament` into tool 1 of a two-tool Printer | `ams_status` and the loading bits of `device.extruder.state` while the change runs; the tool's `star`, then its `snow`, name the slot |
| `golden/04_camera_control` | `ipcam_timelapse`, `xcam_control_set` | Status reflects the settings and lists stream URLs |
| `golden/05_upgrade_flow` | An offered firmware update, `upgrade.upgrade_confirm` | `upgrade_state` from the offer through `DOWNLOADING` and `FLASHING` to `UPGRADE_SUCCESS`, then the new `sw_ver` in `info.get_version` |
| `golden/06_filament_slots` | The topology's units, then `ams_filament_setting` | A 6-slot unit in the topology and in `ams`; slots addressed by `ams_id` and `slot_id`; one `vir_slot` entry per tool; the whole slot group |
| `golden/07_filament_mapping` | Mapped and unmapped `project_file` | `extruder_id` names the tool for a slot that reaches two; every entry checked and the map applied before the start; never echoed in status |
| `golden/09_slot_group` | A unit unplugged, then a spool holder edited | The Printer pushes the new manifest, whose topology lists no unit, before the status that leaves the unit out; every report of the group carries `ams` and `vir_slot` whole, and the receiver replaces each key, so the box keys of `ams` are gone |
| `golden/10_motion_controls` | `home`, `xyz_ctrl` jog and move to a position, `set_extrusion_length`, `set_fan`, `motors_off` and `emergency_stop` | `home_state` from `homing` to `idle` and `homed_axes` from `""` to `xyz`; no axis homed after `motors_off`; the emergency stop is its own command, issued ahead of any queued work |
| `golden/11_file_commands` | Browsing files with `files.list`, `files.metadata` and `files.delete`, in the `gcodes` root and then the `timelapse` root, newest first; then a filtered page of the `gcodes` root | Each reply echoes `command` and `sequence_id` with `result`; the list is one directory level with `entries`, `total` and `truncated`, sorted, filtered and paged as asked, and the `timelapse` list gives the videos without their pictures; the metadata carries the file's print time and filament; each delete echoes the deleted `path`, and `device.cam.tl_free_kb` reports the room a video's delete freed |
| `golden/12_chamber_drying_camera` | `close_air_filt` during stage 66, `ams_filament_drying` start and stop, `ipcam_cap_pic_set`, and the timelapse storage check with `ipcam_get_media_info` and `ipcam_delete_oldest_timelapse` before a print | `stg_cur` leaves `66`; the unit's drying shows in `ams.ams[]` within the whole slot group; `ipcam.cap_pic` follows the switch; the check reply carries `is_enough` and `file_count` without `sub_command`, and the print is sent after the delete's reply |
| `golden/13_skip_objects` | A project's plate started with `project_file`, then `skip_objects` | The client takes the ids from the plate's `slice_info.config`; the reply is acknowledged, and `s_obj` reports the skipped `identify_id` |
| `golden/14_pa_table` | The pressure-advance table of a Printer whose tools carry 0.4 mm and 0.6 mm nozzles, read whole, then a nozzle swap | One `extrusion_cali_get` with `filament_id` `""` returns every entry, each with its `nozzle_diameter`; the swap changes `device.nozzle` but not `cali_version`, and the client sends no new read |
| `golden/15_job_options` | A print start with job options, to a Printer whose flags offer timelapse, leveling with an automatic mode and flow calibration without one | The client sends only the options the flags offer; the Printer reports each step as its stage, `1` then `8`, before `RUNNING` |
| `golden/16_error_contract` | Temperature notices in replies, then a condition and health items in status | Each notice rides in `err_code` beside its own `result`; the box sits in the unit byte, and a health item names its box and slot; the Printer's text clears with its `print_error`; a cancel is `FAILED` with `0x0300400C`; `0` and `[]` clear |
| `golden/17_batch_files_and_history` | A manifest with `support_files_batch` and `support_print_history_delete`; a `files.delete` of several files that succeeds, and one that fails for a loaded job; a `files.metadata` of several files with a missing file and one it defers, then the deferred file asked for again in another request; a history search; `delete_print_history` by `ids` with a running job, by a range and with `all`; the history read again | The client sends `paths` and `delete_print_history` only under their flags; a delete of several files that removes them all answers `result` `0` alone, and one that fails names the file left in `failed`; the metadata reply gives a `results` entry per file it handled, the missing file failing with `-19`, and the file it did not reach in `deferred`, which the client asks for again in another request and receives in `results`; the search answers the matching jobs with `total`; the running job stays and is named in `failed`; a range or `all` answers `deleted`; the history read again keeps the running job alone and the same `stats` |
| `golden/18_commands_while_busy` | A `gcode_line` that waits for heat, a `set_bed_temp` sent behind it, and a `home` that fails | Every command is answered at once with `result` `0`; the bed's target and the homing's failure show in status, and no second message follows for a command |
| `golden/19_status_settings_and_camera` | A manifest with storage, door, nozzle-blob and timelapse flags and the named acme extension; a full snapshot and a diff with stage, G-code and flat job details (`subtask_name`, `gcode_file`, `print_percent`, `layer_num`, `total_layer_num`), `device.settings`, camera storage `tl_free_kb`/`tl_total_kb`, active recording, and named `print.extensions.acme` extension state; `print_cache_set` and `set_door_stat` acknowledgments with a settings diff | `stg_cd`, `gcode_line_number` and `layer_num` stay in range while `gcode_state` remains `RUNNING`; job state and details stay flat with no nested `job` object or `job_state`; `recording` stays `true` while the `ipcam_record` policy remains `disable`; camera storage `tl_free_kb` is no greater than `tl_total_kb`; the settings diff follows the acknowledgments; the `print.extensions.acme` object and open objects remain valid |
| `golden/20_xcam_capabilities` | A manifest with detector capability and manifest-only flags true, false and null; a full snapshot with states and sensitivities only for supported detached detectors, `printing_monitor` with `halt_print_sensitivity`, and `buildplate_marker_detector`; a diff clearing one sensitivity with null and repeating the marker; a pushed manifest withdrawing the plate-offset detector capability; a status diff clearing the withdrawn detector state and repeating the marker | Detector and manifest-only flags validate with tristate values, with manifest-only flags kept out of status and `true` promising the module and its state; independent pileup, clump, airprint, plate-offset, FOD and model-movement detectors report their states and sensitivities, sensitivities accept `low`/`medium`/`high` and null clearing (never `never_halt`), capability withdrawal arrives in a whole pushed manifest before the status change, `buildplate_marker_detector` appears in every XCAM update |
| `golden/21_nozzle_and_drying_fans` | A full snapshot with nozzle reader fields, a complete four-entry nozzle list carrying `p_t` and `c_t`, and unit-level drying fans `dry_fan1_on`/`dry_fan2_on`; a diff completing the reader with the complete list; a whole slot-group diff setting one drying fan false and omitting the unavailable fan | The schema accepts reader state/count/index with a complete `info` list, per-nozzle `p_t`/`c_t` types and bounds, and drying fan booleans at unit scope; omitted drying fans are allowed while false is explicit, and no unit `info` or AMS masks appear |
| `golden/22_extension_boundaries` | A manifest with a named acme extension capability, level-5 topology and acme extension metadata; a full snapshot with canonical named fields alongside named `print.extensions.acme` extension telemetry; a diff updating `extensions.acme` | Canonical fields and named extension data coexist; extension capabilities and state stay under `extensions.<name>`; slot reports have mandatory topology |
| `golden/23_safety_controls` | A manifest with manifest-only `support_idle_heating_protection`, independent `support_nozzle_blob_detect` and level-5 topology; a full snapshot with `print_options` including the boolean idle readback and the lamp-close readback; `print.print_option` idle write with numeric ack and a `print_options` status readback | The standing idle option accepts `0`/`1`, its flag promises control plus the boolean `print_options.idle_heating_protection` readback, and the readback follows the acknowledgment |
| `golden/24_drying_zones` | A manifest with `support_zone_drying`, `support_remote_dry` and a unit topology with two disjoint dryable zones (one inheriting the unit temperature range, one overriding it) plus a multi-lane sensor-only zone; a full snapshot with `zone_info` and unit-level drying fields; `ams_zone_drying` start and stop without duplicate ignored arguments, acks and whole slot-group diffs showing concurrent zones | Zone ownership, dryable non-overlap, sensor-only multi-lane coverage, optional temperature override/inheritance and no fixed width validate; start and stop address one zone, concurrent zones stay independent without a forced representative, drying fans stay at unit scope, and the slot group is replaced whole |
| `golden/25_consistency_recovery` | A manifest with manifest-only `support_consistency_recovery`; status with `force_upgrade` and `consistency_request`, `module_profiles` with valid references and `null`; mandatory update confirmed before consistency, recovery confirmation with `src_id` 1, progress and failure retaining the request, retry, success pending verification, clearing after verification, and `info.get_version` refresh | `force_upgrade` takes precedence; `result 0` accepts `consistency_confirm` without meaning repaired; failure retains or reasserts `consistency_request`; clearing happens only after successful verification; module version reporting refreshes through `info.get_version` and profile references stay valid |
| `golden/26_multicolor_material_capacity` | A manifest with `support_manual_multicolor`, backup and job-option flags and calibration method; full status with `ams.backup_groups`; gradient and segmented multicolour `ams_filament_setting` writes for box and external slots, complete stored replies, single-colour replacement and clear precedence, whole slot-group diffs, and a print start with `pa_profile_mode` and `external_change_assist` | Manifest flags and calibration method validate; paired `cols`/`ctype` match counts and `tray_color`; success replies echo stored metadata; single-colour writes and clears remove previous metadata; backup groups reference present configured reachable slots; absent/closed `filament_mapping` stays unchanged |
| `golden/27_nozzle_racks` | A manifest with static `nozzle_racks[]` positions and tools and separate `support_refresh_nozzle`; full status with live `racks[]`, `exchange` null and complete per-nozzle fields (`home_position`, reliability, condition, thermal state, normalized wear); exchange in progress; swap with coherent mounting/occupancy; `print.refresh_nozzle` ack; reader update with complete `info` | Static rack topology is free of installed identities and references existing tools, with slot reachability left to unit feeds; mounted `hnow` from bit 3 and rack occupancy are exclusive and coherent, unidentified occupied docks validate, home position is independent of occupancy, exchange references resolve or omit, and every nozzle/rack/reader update carries complete `info` |
| `golden/28_airflow` | A manifest with manifest-only `support_airflow_control` and `support_cooling_filter`; full status with effective airflow mode, filter, advertised mode policies and non-standard actuator parts such as recirculation fans, dampers and filter; `print.set_airflow` cooling-with-filter and heating writes with acks and full status updates showing effective state, including off `0` below `min_percent` | Mode values, non-standard part functions, part ids, references, disjoint manual/off sets and percentage bounds validate; only advertised modes are selected; filter selection stays in `cooling` mode; fixed fan fields, `print.set_fan`, fan strings and purification remain canonical and unchanged; unverified raw vendor airflow translation is not published |
| `golden/29_extension_modules` | A manifest with unique `device_modes` and `extension_types`; full status in `fdm` with cutter/fan extension modules and mount/calibration categories; diff to `laser` with complete list including laser; diff clearing `extension_modules` with `[]` | Device mode and extension kinds use canonical enumerations, module ids stay unique, complete arrays replace whole and `[]` clears; calibration state is a category, not completion; non-FDM modes add no laser/cutting job execution or interlock behaviour |
| `golden/30_camera_transport` | A manifest with availability-only remote live-view, remote file-transfer and model-download flags; full status advertising usable LAN streams mapped to `rtsp`, `http` and `http_snapshot` best first with display-only `rtsp_url`; diff withdrawing streams with `[]` | Availability flags are informational only; stream URLs are ordered best first, match their mode schemes, carry no credentials/loopback and withdraw whole; `rtsp_url` is display-only |
| `golden/31_telemetry_routing_power_links` | A manifest with internal-storage and upgrade-kit flags plus tool `material_support`; full status with storage medium and `removable_state`, upgrade kit, power voltage, filament-switch routes with port presence sensors, links and firmware build channel; diffs update those fields, report `removable_state` `read_only`, merge a voltage-only power diff, and clear switches/links with `[]` | `print_medium` and diagnostic `removable_state` stay separate from sdcard/timelapse rules with `sdcard` still authoritative; `device.power` remains open with optional positive `input_voltage_v`; switch ids and route ports are unique, links are unique, `device.firmware.build_channel` is optional, and complete arrays replace whole |
| `golden/19_extensions` | A manifest and status with two extensions; `system.ext_cmd` with an action one of them has, one it does not have, and one for an extension the Printer does not have; then one extension is removed | Each extension's capabilities and state are under its name and not among the flags; a diff carries only the extension and the key that changed; every reply repeats the extension's `name` and the `action`; both refused commands are answered `-19` and change nothing; the new manifest without the removed extension is pushed before the next status |
| `golden/20_console_output` | A client connects, sends an `M105` and a move that the firmware refuses, and a second client connects | `console` is in both full snapshots; each diff with `console` carries only new lines and nothing else, and a change of state has a diff of its own; the refused move shows as a line at `error` and in no other field; only the line of the Printer's own service has `src`; a line keeps its `t` in the second snapshot |

| `negative/01_malformed_sequence_id` | Integer `sequence_id` | Schema rejects the request; reply `result` `-19` |
| `negative/02_unsupported_command` | Unknown command; an inbound `print.push_status` | Reply `result` `-19`, `"unsupported command"`, not retried; `-19` `"push_status is outbound-only"` |
| `negative/03_stale_diff_recovery` | Diff with no base | Client requests `pushall`; base reset by `msg` `0` |
| `negative/06_filament_mapping_errors` | Mapping refusals and ambiguous starts | No start on refusal; retryable vs non-retryable errors; a start the firmware refuses after the reply, or whose outcome is lost, answered with `0` and followed by no second message |
| `negative/08_slot_tool_reach` | Mappings and loads naming a tool a slot cannot reach, or none for a slot that reaches two | Refused with `result` `-19`, nothing starts or moves; a load without `ams_id` and `extruder_id` fails the schema; a load to another tool of the unit's `feeds` is accepted |
| `negative/09_more_than_15_tools` | A Printer with 16 tools | The manifest's `topology` lists every tool and status reports tool 0 alone; any other tool in a mapping, a load or `set_nozzle_temp`, every `select_extruder`, and a mapping entry whose slot cannot reach tool 0, named tool or not, refused with `-19`; an absent `extruder_index` means tool 0; a unit behind a switch leaves `tool_now` out while it feeds another tool, and a client still offers its lanes that reach tool 0 |
| `negative/10_print_start` | A plate a project does not hold; a project started with `gcode_file`; a job option above its flag's level; a second start while the first waits in the firmware and status still says `IDLE` | The first three are refused with `result` `-19`, and nothing starts; both later starts are sent to the firmware, which refuses the second, and status shows the first one's job |
| `negative/11_batch_requests` | To a Printer that reports `support_files_batch` and `support_print_history_delete`, malformed batch requests: `files.delete` with both `path` and `paths` or more than 50 `paths`; `files.metadata` with more than 20 `paths`, a malformed entry or `paths` over 48 KiB; `delete_print_history` with both `ids` and `all`, empty, over-50 or malformed `ids`, or `all` false; `info.get_print_history` with an invalid `filter`, a `status` over 6 entries, numeric strings for `since` or `until`, or a negative `offset`; mixed failure-then-timeout cases for both deletes; a `delete_print_history` to a Printer without `support_print_history_delete` | The schema rejects the malformed requests, and the Printer that reports both flags refuses each with `result` `-19`, without `results` or `failed`, and does nothing; on the mixed cases the earlier failure's `result` is kept with the remaining entries in `failed`; the Printer without the flag answers `-19` `"unsupported command"` |
| `negative/12_status_settings_and_camera` | Schema-invalid values for the named status fields: negative `stg_cd`; `print_percent` above `100`; mode `3` on `door_open_check`; non-boolean `print_options.idle_heating_protection`, `recording`, `lamp_close_recheck` and `save_remote_print_file_to_storage`; non-object `device.settings`; negative camera storage capacity; forbidden AMS mask and unit `info` | The schema rejects every step |
| `negative/13_xcam_capabilities` | Schema-invalid XCAM values: an unknown sensitivity value; a non-string sensitivity; `halt_print_sensitivity` `never_halt` in request and status; a string internal-timelapse flag; non-boolean pileup, airprint and FOD detector states; a null plate-offset-switch state | The schema rejects every step |
| `negative/14_nozzle_and_drying_fans` | Schema-invalid hardware telemetry: unknown `reader_state`; out-of-range reader count and index; a status-only reader update omitting `info`; negative or oversized per-nozzle `p_t` and `c_t`; forbidden AMS mask and unit `info`; null and non-boolean unit drying fans | The schema rejects every step |
| `negative/15_extension_boundaries` | Schema-invalid extension boundaries: forbidden status job mapping keys; nested `job` object and top-level `job_state`; forbidden AMS mask and unit `info`; schema-rejected packed tool info and entry fields; non-`support_` flag name; and invalid extension shapes (an upper-case extension name and an extension entry that is not an object) | The schema rejects every malformed step, including invalid extension names and entries |
| `negative/16_safety_controls` | Schema-invalid `print.print_option` idle heating protection writes (`2`, boolean, string), followed by a valid write refused with `result` `-19` when the option is unsupported | The schema rejects the invalid modes and values, and the Printer refuses the unsupported write with `-19` while leaving the standing setting unchanged |
| `negative/17_drying_zones` | Schema-invalid zone topology and zone command/status values: negative zone id, duplicate zone slots, invalid zone temperature override type, missing zone id or start fields, duration above 24, zone info missing zone id, packed zone info and out-of-range dry status; plus zone-level drying fan rejection, and valid zone starts refused with `-19` for a sensor-only zone and a temperature outside the inherited zone range | The schema rejects the malformed topology, command and status steps; the semantic checker rejects zone-level `dry_fan1_on`/`dry_fan2_on`; the Printer refuses invalid zone starts with `-19` and changes no zone |
| `negative/18_consistency_recovery` | Schema-invalid consistency values: non-boolean `support_consistency_recovery` and `consistency_request`, malformed `module_profiles` missing required fields or with invalid `state`/`selected_id`/`running_id`, `consistency_confirm` missing or invalid `src_id`, and `consistency_confirm` in the `print` namespace; plus valid starts and confirmations refused with `-19` while consistency is outstanding, a mandatory update takes precedence, an update is in progress, or no request is outstanding | The schema rejects every malformed step and the reserved command name; the Printer refuses starts with `-19` while `consistency_request` is `true`, `force_upgrade` is `true`, or an update is in progress, and refuses confirmations outside their gate, changing nothing |
| `negative/19_multicolor_material_capacity` | Schema-invalid flags, calibration method, multicolour pairs/counts/values, job options and backup groups; plus valid multicolour writes refused with `-19` with a mismatched `tray_color`, and unsupported job options refused with `-19` | The schema rejects malformed multicolour, backup-group, job-option, calibration and flag messages; the Printer enforces first-colour match with `-19` and no partial write and refuses unsupported job options before side effects |
| `negative/20_nozzle_racks` | Schema-invalid nozzle rack topology and live status values: empty rack id, empty/duplicate position tools, negative position id, invalid rack kind, missing/invalid rack state and position occupancy, missing home position fields, invalid condition/thermal state, wear above 100, exchange missing tool and a nozzle block missing complete `info`; plus a semantically incoherent report with a nozzle both mounted and occupying a dock | The schema rejects every malformed topology and status step; the semantic checker rejects mounted/rack exclusivity violations and requires a full snapshot recovery |
| `negative/21_airflow` | Schema-invalid airflow flags, mode, percentage bounds, actuator kinds/non-standard functions and `set_airflow` requests; plus valid `set_airflow` requests refused with `-19` for a mode not advertised, filter outside `cooling` mode, filter without `support_cooling_filter`, and command without `support_airflow_control` | The schema rejects malformed airflow values and commands; the semantic checker catches filter selection outside cooling mode; the Printer refuses unsupported airflow modes/filters with `-19` and changes nothing |
| `negative/22_extension_modules` | Schema-invalid device-mode and extension-type enums, duplicate mode/type lists, invalid status mode, missing module id/kind, invalid mount and calibration states and empty module id; plus a semantically duplicate module-id status | The schema rejects malformed device mode and extension values; the semantic checker rejects duplicate module ids and requires a full snapshot recovery |
| `negative/23_camera_transport` | Schema-invalid transport availability flags, stream mode and URL types; plus semantically invalid streams with credentials, loopback host, credential-shaped query or wrong preference order, forbidden `ipcam.stream_url` and vendor-specific `ipcam.tutk_server`/`ipcam.vendor.agora_channel` transport fields, and credential-bearing `rtsp_url` | The schema rejects malformed flags and stream entries; the semantic checker rejects stream security violations, unordered streams and forbidden vendor camera transport fields inside canonical `ipcam` |
| `negative/24_telemetry_routing_power_links` | Schema-invalid storage medium and `removable_state` enum/null, upgrade-kit and power voltage values, material-support booleans, a filament switch missing required routes, invalid link kinds/states and firmware build channel; plus semantically duplicate switch ids/ports and duplicate links | The schema rejects malformed telemetry/routing fields; the semantic checker rejects duplicate switches, ports and links |

### Trace record format

Each line of a trace file is one JSON object:

| Field | Type | Required | Description |
|---|---|---|---|
| `trace_id` | string | yes | Flow name, identical on every line of a file |
| `step` | integer | yes | Order within the flow, from 1 |
| `direction` | string | yes | `client_to_printer`, `printer_to_client`, or `client_internal` for a step with no wire message (an implementation-internal decision or a non-MQTT exchange) |
| `tunnel` | string | yes | `lan` |
| `expectation` | string | golden traces | Human-readable description of the step |
| `expected_result` | string | negative traces | Short label of the required outcome, such as `reject_schema`, `error_response`, `request_full_snapshot`, `transient` |
| `message` | object | yes | The OPCP message exactly as on the wire, with a status report's `t_utc` at its top level beside `print` ([Timestamps](03-message-envelope.md#timestamps)). For `client_internal` steps, a description object, such as `internal`, that is not an OPCP message |

```text
{"trace_id":"golden_print_lifecycle","step":5,"direction":"client_to_printer","tunnel":"lan","expectation":"pause request","message":{"print":{"command":"pause","sequence_id":"21002"}}}
{"trace_id":"golden_print_lifecycle","step":6,"direction":"printer_to_client","tunnel":"lan","expectation":"pause ack","message":{"print":{"command":"pause","sequence_id":"21002","result":0}}}
{"trace_id":"neg_stale_diff_recovery","step":1,"direction":"printer_to_client","tunnel":"lan","expected_result":"diff_rejected_no_base","message":{"print":{"command":"push_status","sequence_id":"35001","msg":1,"print_percent":44}}}
```

Reading the example: step 5 is the Slicer's request as published on `device/{device_id}/request`; step 6 is the Printer's reply on the report topic, echoing `command` and `sequence_id` and adding `result`. The negative record is a diff that arrives before any full snapshot; its label says the client must reject it, and the next step of that trace is the client's `pushing.pushall`.

### Limits of the artifacts

- The traces are examples of correct and incorrect exchanges. They are not scripts that drive a Printer: no published tool replays them against an implementation and checks the answers.
- The schema and trace checks validate message shapes and replay each published trace file's own manifest and status (wholesale manifest replacement, diff merge, whole-array and slot-group replacement) to check the scenario's internal references. They do not drive a live Printer or verify an implementation's state merge; test the clearing of `message`, the replacement of `hms` and the adding of `console` lines against the implementation.
- The message schema uses the presence of `result` to distinguish a reply from a request. Because a fieldless request can have the same shape as an incomplete reply, validate message direction separately; the schema alone cannot require `result` on every reply. It checks only some command-specific reply data; the [Command reference](05-commands.md) gives the rest.
- The message schema requires `msg` for a status report, but not all fields a full snapshot carries, and it does not type `nozzle_temper`, `nozzle_target_temper`, `bed_temper` and `bed_target_temper`. [Status reporting](04-status-reporting.md#required-fields) gives both which fields a report carries and their types.
- The message schema checks that a diff with `console` carries nothing else, not that its lines are new ([Console output](04-status-reporting.md#console-output)).
- The message schema defines the file commands; the byte transfers are HTTP, not messages, and no schema covers them ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)).
- The message schema checks the names of extensions, that an entry of `extensions` is an object, and that a `system.ext_cmd` has a `name` and an `action`. What else is in an entry or a command is the extension's own, and the schema does not check it. Because it allows unknown fields and flags, it also does not notice a field or a flag that an extension puts anywhere else; it does reject a command name OPCP does not define ([Extensions](12-versioning.md#extensions)).
- The schema checks the shape of the slot group, the topology, a filament map, nozzle racks and `upgrade_state.module_profiles`, not whether they agree. `tools/spec_lint/check_messages.py` checks the cross-field rules where the specification gives enough state: every unit in `ams.ams[]` has a topology entry with its `ams_id`, `lane_feeds` has one entry per lane, ids are unique, a slot reaches the tool an entry names, topology rack-position tools, status rack and home-position references and exchange nozzle references exist, mounted nozzles never also occupy racks, and non-null module profile `selected_id` and `running_id` name entries in `profiles`. An implementation still checks its own traffic against [Filament system](06-filament.md), [Nozzle status](04-status-reporting.md#nozzle-status) and [Firmware module profiles](04-status-reporting.md#firmware-module-profiles).

## Validating an implementation

The steps go from offline checks to a live session with the Printer, and end with the conformance checklist.

### Step 1: Validate the manifest and your messages

Use any JSON Schema 2020-12 validator. The script below, which needs Python's `jsonschema` package 4.0 or later, reads records in the trace format, so the same file can hold captured traffic and hand-written cases:

```python
import json, sys
from jsonschema import Draft202012Validator

msg = Draft202012Validator(json.load(open("orca_printer_comm_v1_1.schema.json")))
namespaces = ("pushing", "info", "print", "system", "camera", "xcam", "upgrade", "files")

capabilities = json.load(open("my_capabilities_reply.json"))
for err in msg.iter_errors(capabilities):
    print("manifest:", err.json_path, err.message)
if "result" not in capabilities.get("info", {}):
    print("manifest: requested reply lacks result")

for n, line in enumerate(open(sys.argv[1]), 1):
    rec = json.loads(line)
    if rec["direction"] == "client_internal":
        continue
    for err in msg.iter_errors(rec["message"]):
        print(f"line {n}:", err.json_path, err.message)
    if rec["direction"] == "printer_to_client":
        for ns in namespaces:
            body = rec["message"].get(ns)
            if not isinstance(body, dict) or "command" not in body:
                continue
            status = ns == "print" and body["command"] == "push_status" and "msg" in body
            if not status and "result" not in body:
                print(f"line {n}: reply lacks result")
```

Every `push_status` you emit, your manifest, and every canonical request you accept that the schema defines SHOULD validate. The schema is a machine-readable aid published with this specification; the text is normative, and where the schema and the text differ, the text wins.

### Step 2: Capture real traffic

Record what your Printer publishes during the flows of the golden traces (connect, a print with pause, resume and stop, and the flows of any level above 4 you implement), write it in the trace format, and run [step 1](#step-1-validate-the-manifest-and-your-messages) on it. Compare the order and content of your replies and reports with the golden traces, and the error replies with the negative traces.

### Step 3: Probe the WebSocket endpoint

The Slicer reaches a Printer only through `/mqtt` on port 8280, so check that path first. This script connects there with the Slicer's user name and subprotocol, sends the Slicer's connect sequence, validates the `push_status`, `get_version` and manifest answers with the schema, and reports the longest silence on the report topic in 40 s (the liveness rule asks for at most 10 s). It needs Python with `paho-mqtt` 2.0 or later and `jsonschema` 4.0 or later; run it from the root of this specification's repository, or copy the schema file next to it:

```python
import json, sys, time
import paho.mqtt.client as mqtt
from jsonschema import Draft202012Validator

host, port, device_id, code = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
msg = Draft202012Validator(json.load(open("orca_printer_comm_v1_1.schema.json")))
report, request = f"device/{device_id}/report", f"device/{device_id}/request"
seen = [time.monotonic()]
NAMESPACES = ("pushing", "info", "print", "system", "camera", "xcam", "upgrade", "files", "event")

def on_message(client, userdata, m):
    seen.append(time.monotonic())
    body = json.loads(m.payload)
    # The namespace object, found by key: metadata such as t_utc may come first.
    inner = next((body[k] for k in body if k in NAMESPACES and isinstance(body[k], dict)), None) if isinstance(body, dict) else None
    if inner is None:
        print("no namespace object:", m.payload[:80])
        return
    if inner.get("command") in ("push_status", "get_version", "get_capabilities"):
        errors = [e.message for e in msg.iter_errors(body)]
        status = inner.get("command") == "push_status" and "msg" in inner
        if not status and "result" not in inner:
            errors.append("reply lacks result")
    else:
        errors = []
    print(inner.get("command"), inner.get("sequence_id"), "ok" if not errors else errors)

c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"opcp-check-{device_id}",
                protocol=mqtt.MQTTv311, transport="websockets")
c.ws_set_options(path="/mqtt")
c.username_pw_set("orcasonar", code)
c.on_connect = lambda c, u, f, rc, p=None: c.subscribe(report, qos=0)
c.on_subscribe = lambda c, u, mid, rcs, p=None: [c.publish(request, json.dumps(m), qos=0) for m in (
    {"pushing": {"command": "pushall", "sequence_id": "20002", "version": 1, "push_target": 1}},
    {"info": {"command": "get_version", "sequence_id": "20003"}},
    {"info": {"command": "get_capabilities", "sequence_id": "20004"}})]
c.on_message = on_message
c.connect(host, port, keepalive=60)
c.loop_start(); time.sleep(40); c.loop_stop(); c.disconnect()
seen.append(time.monotonic())
print("longest silence on the report topic: %.1f s" % max(b - a for a, b in zip(seen, seen[1:])))
```

```sh
python3 opcp_ws_check.py 192.0.2.10 8280 printer-0a1b2c3d4e <access-code>
```

Unlike the Slicer, the script uses its own client id and subscribes at QoS 0, so it does not show how the Printer delivers to a QoS 1 subscription whose PUBACKs come late or never ([Topics and QoS](02-lan-connection.md#topics-and-qos)). Against a conforming Printer it prints one `ok` line for each of the three answers and a longest silence of at most 10 s.

### Test tools outside this specification

A protocol test tool and a simulator of a complete Printer are part of OrcaSonar, `https://github.com/OrcaSlicer/OrcaSonar`. Their READMEs say how to use them against a Printer of your own.

### Step 4: Fill in the conformance checklist

The checklist is a template with one row per part of this specification. A row names the sections it covers, what to check, and the artifacts that exercise it: the schema and traces, or the implementation's own tests where no published artifact covers the row. Mark each row of a level you implement as pass or fail and note your evidence: a capture, a test run, or the output of one of the steps above. A row of a level you do not implement is not applicable.

The checklist records the outcome. What to build is in the implementation checklist that closes each chapter.

## Implementation checklist

**Security** ([Security](11-security.md))

- [ ] Refuse a CONNECT with a wrong access code, with return code `5`; limit failed attempts per source.
- [ ] Generate a random access code on first start, show it to the owner, replace it on factory reset.
- [ ] Clients may only publish on `device/{device_id}/request` and only subscribe to the report topic.
- [ ] Refuse cross-origin WebSocket upgrades at `/mqtt` and unknown `Host` values on HTTP endpoints that change state or return private data, whether or not the request carries an `Origin`.
- [ ] Serve plain `ws://`; if you also offer `wss://`, present a certificate valid for the address the user enters.
- [ ] Never log or publish credentials; omit URLs that carry them.
- [ ] Bound the commands you queue and execute.
- [ ] Confine every path to a root, refuse control characters in anything that becomes G-code, cap sizes.

**Versioning and extensions** ([Versioning and extensions](12-versioning.md))

- [ ] Send `protocol_version` `"1.1.0"` and `schema_version` in the manifest only; add no top-level keys of your own to messages.
- [ ] Ignore unknown fields and top-level keys; answer unknown commands in a known namespace with `result` `-19`; `reason` is optional.
- [ ] Never change the type or meaning of a canonical field; use `null` for unknown capability flags.
- [ ] List every extension in the manifest's `extensions`, put everything an extension adds under its name there and in status, take commands for extensions in `system.ext_cmd` only, repeat `name` and `action` in the reply, and define no namespace, command name, event, flag or field of your own anywhere else.
- [ ] Use canonical named fields and never report job mapping, AMS masks/unit `info`, packed temperature/home/nozzle fields or `device.fila_switch.out` `14` sentinels in canonical status; vendor-specific camera transport/relay/auth/session fields are never published in canonical `ipcam`; drying zones use canonical topology `zones[]` with optional per-zone temperature overrides inheriting the unit range, status `zone_info[]` and `print.ams_zone_drying` with unit-scope fans; firmware consistency uses `upgrade_state.consistency_request`, `upgrade.consistency_confirm` and `support_consistency_recovery`, while module profile selection uses `upgrade_state.module_profiles[]`; multicolour metadata uses paired `cols`/`ctype` on slot writes under `support_manual_multicolor` with permissive status readback, backup candidates use `ams.backup_groups`, and job options `pa_profile_mode`/`external_change_assist` stay under their flags; nozzle racks use static topology `nozzle_racks[]`, live `device.nozzle.racks[]`, `exchange` and named per-nozzle fields with slot reachability in unit feeds, without installed identities in topology; airflow uses `device.airflow` with non-standard actuator parts and `print.set_airflow` under `support_airflow_control`/`support_cooling_filter`, without raw vendor airflow numbers or unverified submode translation while fixed fan controls stay canonical; device modes use `capabilities.device_modes[]` and `device.mode`, and extension modules use `capabilities.extension_types[]` and complete `device.extension_modules[]` with categories rather than completion; camera/file transport availability flags are informational only while usable LAN `stream_url` values map only to verified `ipcam.streams` entries; remaining telemetry uses `device.storage.print_medium`, `device.upgrade_kit_installed`, `device.power.input_voltage_v`, complete `device.filament_switches[]`/`device.links[]` and `device.firmware.build_channel`, with vendor-defined duplicates or aliases mapped to canonical fields where one exists and validity markers omitted (canonical aliases such as `spaghetti_detector` remain valid).

**Conformance and testing**

- [ ] Implement everything the [Implementation guide](implementation-guide.md) lists for the levels you claim.
- [ ] Meet every row of the [Minimal conforming Printer: requirements](#minimal-conforming-printer-requirements) table.
- [ ] Validate your manifest, reports and accepted requests with the schema.
- [ ] Capture your traffic for the golden flows and compare it with the traces.
- [ ] Probe `/mqtt` with the [step 3](#step-3-probe-the-websocket-endpoint) script.
- [ ] Check the full flow with a Slicer and record the evidence in the conformance checklist.
