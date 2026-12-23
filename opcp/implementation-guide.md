# Implementation guide

Part of the [Orca Printing Communication Protocol](README.md) specification.

This is the build sheet. It lists, level by level, everything a Printer listens on, answers, reports and declares, and the optional features with the wire signal that makes a client offer each one. Each line carries its requirement keyword and a link to the section that specifies it; *optional* marks a field or message that the owner chapter lists as not required. The chapters are the authority for the detail, and this guide for what belongs to which level. A level builds on the levels before it ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Level 1: Visible

A Slicer on the LAN finds the Printer by discovery and can add it by address.

**Listen on**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| SSDP search, group `239.255.255.250` joined on the LAN interface | UDP 1900, IPv4 | MUST | [SSDP search](01-discovery.md#ssdp-search) |
| Identity page `GET /` | HTTP, the port the user types (8280 when none is typed) | MUST, to be added by address; SHOULD be on 8280 | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `M-SEARCH` with `ST: urn:orcaslicer-org:device:orcasonar` | One unicast `HTTP/1.1 200 OK` to the request's source address and port, from an address that serves the HTTP endpoints, with `USN: uuid:<device_id>::urn:orcaslicer-org:device:orcasonar` and `LOCATION`, at most 4096 bytes | MUST | [Search response](01-discovery.md#search-response-printer--slicer), [Network scope](01-discovery.md#network-scope) |
| The same | Sent within 2 s (`MX`); the identity page's URL with an explicit port as `LOCATION`; the `DEVICE-NAME.ORCASLICER.ORG` and `MODEL-ID.ORCASLICER.ORG` headers | SHOULD | [Search response](01-discovery.md#search-response-printer--slicer) |
| `GET /`, unauthenticated | `200` `text/plain` with a single-line `device_id=<device_id>`, and no other key ending in that text before it | MUST | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |
| The same | `device_name=` and `model_id=` lines | SHOULD | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `NOTIFY` `ssdp:alive` announcements, sent from the address that serves HTTP | UDP multicast 1900 | MAY (a Slicer takes one as a discovery answer, which finds the Printer where the network drops the Slicer's search) | [Announcements](01-discovery.md#announcements-optional) |
| mDNS / DNS-SD services | UDP `224.0.0.251:5353` | MAY (the Slicer ignores them) | [mDNS / DNS-SD](01-discovery.md#mdns--dns-sd-advertisements-optional) |

**Declare**

Level 1 has no capability manifest; the Printer declares its identity in discovery.

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `device_id`, in `USN`, `device_id=` and the MQTT topics | Generated once, never changed, identical everywhere; no `/`, `+`, `#` or `::`; at most 82 bytes | MUST | [Device identity](01-discovery.md#device-identity) |
| The same | A lowercase DNS label, 1–63 characters of `[a-z0-9-]`; not beginning with another vendor's serial-number prefix (beginning with a letter avoids it) | SHOULD | [Device identity](01-discovery.md#device-identity), [Errors](04-status-reporting.md#errors) |
| `model_id`, in `MODEL-ID.ORCASLICER.ORG` and `model_id=` | The `model_id` of the printer's OrcaSlicer system profile; at most 128 bytes | SHOULD; MUST for prints to be sent from that profile (level 4) | [Device identity](01-discovery.md#device-identity) |
| `device_name`, in `DEVICE-NAME.ORCASLICER.ORG` and `device_name=` | The owner's name for the printer, UTF-8 without control characters, at most 512 bytes | optional | [Device identity](01-discovery.md#device-identity) |

**Optional at this level**

None.

**Check it**

1. An `M-SEARCH` for `urn:orcaslicer-org:device:orcasonar` ([M-SEARCH request](01-discovery.md#m-search-request-slicer--printer)) gets one response with the `USN` `uuid:printer-0a1b2c3d4e::urn:orcaslicer-org:device:orcasonar`, a `LOCATION` and the two identity headers.
2. `curl -s http://192.0.2.10:8280/` returns the `device_id=`, `device_name=` and `model_id=` lines.

## Level 2: Connected

A Slicer connects with the access code, receives live state, temperatures and progress, and keeps the Printer connected while it idles.

**Listen on**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| LAN session `GET /mqtt`: WebSocket, then MQTT 3.1.1 | Plain `ws://`, TCP 8280 | MUST | [Addressing](02-lan-connection.md#addressing), [TLS](02-lan-connection.md#tls) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET /mqtt` upgrade with `Sec-WebSocket-Protocol: mqtt` | `101` with `Sec-WebSocket-Protocol: mqtt` exactly; binary messages carrying the MQTT byte stream | MUST | [WebSocket upgrade](02-lan-connection.md#websocket-upgrade) |
| MQTT `CONNECT`: level 4, clean session, keep-alive 60, no Will, client id up to 106 characters, user `orcasonar`, password = the access code (8 to 12 ASCII letters and digits) | `CONNACK` within 10 s of the TCP connect; a wrong code refused at `CONNECT`; an existing session with the same client id closed and the new one kept | MUST | [MQTT CONNECT](02-lan-connection.md#mqtt-connect), [LAN authentication](02-lan-connection.md#lan-authentication-and-the-access-code) |
| The same, with a wrong code, user name or a missing password | `CONNACK` return code `5`, never `4`; the code compared exactly | SHOULD | [CONNACK](02-lan-connection.md#connack) |
| `SUBSCRIBE device/{device_id}/report` | `SUBACK` `0x00` or `0x01` | MUST | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| QoS 0 `PUBLISH` on `device/{device_id}/request`, including a burst of requests, some of them repeats, right after the `SUBACK` | Each request answered on its own merits | MUST | [Handshake](02-lan-connection.md#handshake) |
| `PINGREQ` | `PINGRESP`; a session that sends nothing for 90 s is closed (SHOULD) | MUST | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| `pushing.pushall` | A full `print.push_status` (`msg` `0`) with the Printer's own `sequence_id`, never from a cache, within a few seconds (SHOULD) | MUST | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| `info.get_version` | `module[]` with at least one entry, the main firmware as `ota`, a non-empty `sw_ver` on every entry | MUST | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| The same | An `sn` on every module other than `ota` and `xm` | SHOULD | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| `info.get_capabilities` | The capability manifest (**Declare** below), never from a cache | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| Every accepted request | Exactly one reply on the report topic with the namespace, `command` and `sequence_id` unchanged and `result`; optional `reason` has no absolute host path. Request parameters are not echoed (SHOULD NOT), except fields a command's reply defines | MUST | [Reply fields](03-message-envelope.md#reply-fields) |
| A failure | `result` `-19`, `-4`, `-1` or `-6020` | MUST | [Error model](03-message-envelope.md#error-model) |
| An unknown command in a known namespace; an inbound `print.push_status` | `-19`; a `reason` such as `"unsupported command"` or `"push_status is outbound-only"` is optional | MUST | [Malformed requests](03-message-envelope.md#malformed-requests) |
| A malformed request: no one known namespace, no `command`, no `sequence_id`, or a `sequence_id` that is not a digit string | Never executed (MUST); dropped, except that a `sequence_id` sent as a whole number is answered `-19` `"sequence_id must be numeric string"` with its digits | SHOULD | [Malformed requests](03-message-envelope.md#malformed-requests) |
| A repeated `sequence_id` | Executed again; an exact repeat of an Action or Job-start command MAY be replayed on the same LAN session within a few seconds, never more than 10 s after the first | MUST | [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) |
| An abrupt close | A normal end of session; nothing carried into the next one | MUST | [Disconnect](02-lan-connection.md#disconnect), [Reconnection and backoff](02-lan-connection.md#reconnection-and-backoff) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `print.push_status` full snapshot, `msg` `0`: the first report after start-up, after a reset of the state source and after a lost diff | object | MUST | [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) |
| Diffs, `msg` `1`: absolute values, arrays complete, a value cleared by sending it empty | object | MUST | [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) |
| `result` in a report | — | MUST NOT | [`print.push_status`](04-status-reporting.md#printpush_status) |
| `sequence_id` of a report of state: Printer band `30000`–`999999999`, normally one value per report from one counter. Of the idle keep-alive: none | string of digits | SHOULD | [`sequence_id`](03-message-envelope.md#sequence_id) |
| Every reply and every status report under 64 KiB serialized | — | MUST | [Size limits](03-message-envelope.md#size-limits) |
| Reports and replies delivered to the Slicer at QoS 0; at QoS 1, delivery that continues when PUBACKs come late or never (MUST) | — | SHOULD | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| A message on the report topic at least every 10 s, whether or not anything changed; a diff whose `print` object carries only `command` and `msg`, with no `sequence_id`, will do (a `t_utc`, if sent, sits beside `print`); a `files.*` reply does not count | — | MUST | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| A `gcode_state` change at once, other changes within a few seconds | — | SHOULD | [Cadence and liveness](04-status-reporting.md#cadence-and-liveness) |
| `gcode_state`, in every full snapshot: `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED`, `SLICING`; a cancel `FAILED` with `print_error` `0x0300400C`, a fault `FAILED` with its own positive code | string | MUST | [Print state machine](04-status-reporting.md#print-state-machine) |
| `print_percent`, `print_remain_time` (minutes), `print_error`, in every full snapshot | integer | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `hms`, in every full snapshot, `[]` when there is no health item | array | MUST | [Errors](04-status-reporting.md#errors) |
| `subtask_name`, while a job is loaded | string | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `nozzle_temper`, `nozzle_target_temper` (tool 0), `bed_temper`, `bed_target_temper`, in every full snapshot | number | MUST | [Temperatures](04-status-reporting.md#temperatures) |
| `device.extruder` with every tool, numbered 0 to n − 1, and `device.nozzle` with every nozzle the Printer knows, each tool's `hnow` naming the one mounted on it, a diameter above 0 and `type` `"N/A"` for a nozzle the Printer does not know, a single tool included; both blocks whole in every full snapshot, or neither, through a firmware restart too, and each in every diff that changes it; tool 0 and its nozzle, if any, alone above 15 tools | object | MUST | [Tool status](04-status-reporting.md#tool-status), [Nozzle status](04-status-reporting.md#nozzle-status) |
| `device.nozzle.reader_state`, `reading_count`, `reading_index`, per-nozzle `p_t`, `c_t`, `home_position`, `metadata_reliable`, `condition`, `thermal_state`, `wear_percent`, and top-level `racks[]`/`exchange`, when reported; every nozzle block carries the complete `info` list | string, integer, number, object, array, boolean | optional | [Nozzle status](04-status-reporting.md#nozzle-status) |
| `job_id`; `task_id`, `subtask_id`, `project_id` and `profile_id`, the task ids of a vendor's cloud service; `net` | — | SHOULD NOT | [Field registry](04-status-reporting.md#field-registry) |
| `homed_axes`, and `print_options` for each option whose setting the Printer can read back, in every full snapshot and in a diff when they change | string, object | SHOULD | [Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options) |
| `stg_cd`, `gcode_line_number`, and the named readbacks in `device.settings`, when reported | integer, object | optional | [Stage fields](04-status-reporting.md#stage-fields), [Device settings](04-status-reporting.md#device-settings) |
| `ipcam.recording`, `ipcam.virtual_camera`, `device.cam.has_timelapse_kit` and the `device.cam.tl_free_kb`/`tl_total_kb` pair, when reported | boolean, string, integer | optional | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status), [Timelapse storage](08-camera.md#timelapse-storage) |
| `device.mode` and complete `device.extension_modules[]` with unique ids, canonical kinds and mount/calibration categories when reported | string, array of object | optional | [Device modes and extension modules](04-status-reporting.md#device-modes-and-extension-modules) |
| `device.storage.print_medium`, `device.storage.removable_state`, `device.upgrade_kit_installed`, open `device.power` with optional positive `input_voltage_v`, complete `device.filament_switches[]` and `device.links[]`, and optional `device.firmware.build_channel` when reported | string, boolean, object, array | optional | [Device hardware, power and links](04-status-reporting.md#device-hardware-power-and-links) |
| `wifi_signal` (`"-52dBm"`) | string | optional | [Connectivity](04-status-reporting.md#connectivity) |
| `{"event":{"event":"client.disconnected"}}` before an orderly shutdown | event | SHOULD | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |

Named status fields are part of OPCP 1.1: they leave `protocol_version` and `schema_version` at `1.1.0`, change no existing field type or required set, and add no command gate. Where a named field has a documented manifest-only capability flag (such as `support_idle_heating_protection`, `support_internal_timelapse` or the `support_xcam_*` flags), that flag remains manifest-only and gates no new command. Clients ignore unknown keys, including keys inside the open `device.settings`, `device.cam`, `device.storage`, `device.power`, `device.firmware` and `device.airflow` objects. Job state is carried only by `gcode_state`, and job details are flat `print` fields (`subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`, etc.); there is no nested `job` object or `job_state` field. Use canonical named fields and keep extension state and capabilities only under the named `extensions` object (`print.extensions.<name>` in status, `info.extensions.<name>` in the manifest; [Extensions](12-versioning.md#extensions)). Job-scoped mapping (`print.mapping`, `print.filament_mapping`, `print.ams_mapping`), AMS masks/unit `info`, packed temperature/home/nozzle fields and sentinel collisions such as `device.fila_switch.out` `14` remain forbidden in canonical status ([Canonical status fields](04-status-reporting.md#canonical-status-fields)).

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `protocol_version`, `schema_version` | `"1.1.0"` | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags` | `null` or no key for an unknown flag, never `false` (MUST NOT); the same values as in `push_status` | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.topology` with `tools[]` | One entry per tool, every tool listed | MAY; MUST at level 5 | [Topology](06-filament.md#topology) |
| `capabilities.limits` and `capabilities.calibration` | Optional truthfully reported material capacity `max_job_filaments`/`max_slot_colors` (1 or more, distinct from spool colours, slots and `filament_index`) and `calibration.pa_auto_method` `standard`, `slot_aware` or `null`; vendor 32-colour capability implies 32 only when `max_job_filaments` is 32 and false does not establish 16 | optional | [Material capacity](06-filament.md#material-capacity), [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.device_modes`, `capabilities.extension_types` | Optional unique subsets of `fdm`/`laser`/`cutting` and `cutter`/`laser`/`fan`/`other`; non-FDM mode defines no laser/cutting job execution or interlocks | optional | [Device modes and extension modules](04-status-reporting.md#device-modes-and-extension-modules) |
| `capabilities.flags.support_internal_storage_print`, `support_upgrade_kit` | Manifest-only booleans or `null`; internal-storage print pairs with `device.storage.print_medium` and upgrade kit with `device.upgrade_kit_installed` | optional | [Capability flags](04-status-reporting.md#capability-flags), [Device hardware, power and links](04-status-reporting.md#device-hardware-power-and-links) |
| The whole new manifest, pushed without a `sequence_id`, whenever anything in it changes, before the first status report that reflects the change | `info.get_capabilities`, `result` `0` | MUST | [Manifest lifetime](04-status-reporting.md#manifest-lifetime) |
| The whole `info.get_capabilities` reply validates against the message schema | — | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Filament presence in each tool | Bit 16 of `device.extruder.info[].info` set (status) | — | Bit 1 of the same field |

**Check it**

1. Run the `/mqtt` probe script of [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint): it prints `ok` for the full snapshot, `info.get_version` and `info.get_capabilities`, and a longest silence of at most 10 s.
2. Validate the manifest and a captured full snapshot with the script of [step 1](13-conformance.md#step-1-validate-the-manifest-and-your-messages).
3. Every row of [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) holds, and no `info.get_version` request repeats 2 s apart.
4. If you report optional named status fields, validate a full snapshot and a diff: `stg_cd` and `gcode_line_number` keep their documented ranges, flat job fields (`gcode_state`, `subtask_name`, `gcode_file`, `print_percent`, `print_remain_time`, `layer_num`, `total_layer_num`) stay flat with no nested `job` object or `job_state`, and a benign `print.extensions.acme` extension object survives validation; compare with `golden/19_status_settings_and_camera`.
5. If you report nozzle reader or per-nozzle telemetry, validate a reader update and telemetry: every `device.nozzle` block includes the complete `info` list, `reader_state`/`reading_count`/`reading_index` stay in their enums and ranges, and `p_t`/`c_t` keep their bounds; compare with `golden/21_nozzle_and_drying_fans` and `negative/14_nozzle_and_drying_fans`.
6. Validate named extension state and capabilities alongside canonical fields: a benign `print.extensions.acme` status object and manifest `extensions.acme` capability entry coexist with canonical named fields, while forbidden status job mapping, AMS masks/unit `info` and schema-rejected non-canonical packed fields fail, and malformed extension names or entries fail; compare with `golden/19_extensions`, `golden/22_extension_boundaries` and `negative/15_extension_boundaries`.
7. If you report nozzle racks, validate topology `nozzle_racks[]` references and live `device.nozzle.racks[]`/`exchange`/per-nozzle fields: mounted `hnow` from bit 3 and rack occupancy are exclusive and in the same complete `info` report, unidentified occupied docks are allowed, `home_position` is independent of occupancy, and normalized `wear_percent` is never auto-converted from raw `wear`; compare with `golden/27_nozzle_racks` and `negative/20_nozzle_racks`.
8. If you report device modes or extension modules, validate unique manifest `device_modes`/`extension_types`, canonical `device.mode` and complete `device.extension_modules[]` with unique ids and valid mount/calibration categories, `[]` clearing; calibration category is not completion and non-FDM mode does not define laser/cutting job execution or interlocks; compare with `golden/29_extension_modules` and `negative/22_extension_modules`.
9. If you report remaining device hardware telemetry, validate `device.storage.print_medium` and `device.storage.removable_state` (`absent`, `ready`, `error`, `read_only` or `unknown`, diagnostic only with `sdcard` authoritative) separately from sdcard/timelapse storage, open `device.power` with optional positive `input_voltage_v` only when known, complete `device.filament_switches[]`/`device.links[]` with unique switch ids, route ports and link pairs and optional route presence sensors (`[]` clears), and optional `device.firmware.build_channel`; compare with `golden/31_telemetry_routing_power_links` and `negative/24_telemetry_routing_power_links`.

## Level 3: Controllable

Pause, resume and stop work, and the temperature, motion, fan, speed, light and error-dialog commands act on the Printer.

**Listen on**

Nothing beyond level 2: every command arrives on the LAN session.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.pause`, `print.resume`, `print.stop` | Plain ack, then the status (`PAUSE`, `RUNNING`, `FAILED`) once the firmware has acted | MUST | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| The same with nothing to act on | No change to the job or the state (MUST); `result` `-19` with a `reason` | SHOULD | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| `print.set_bed_temp` `{temp}`, `print.set_nozzle_temp` `{target_temp, extruder_index}`, an absent `extruder_index` meaning the current tool | Plain ack | MUST | [`print.set_bed_temp`](05-commands.md#printset_bed_temp), [`print.set_nozzle_temp`](05-commands.md#printset_nozzle_temp) |
| `print.xyz_ctrl` `{axis, dir, distance}` or `{axis, position}`, for X, Y or Z | Plain ack; `-19` for an invalid value, an axis that is not homed, a move the Printer can tell is out of range, or while a job is preparing or printing (`PREPARE`, `SLICING`, `RUNNING`) | MUST | [`print.xyz_ctrl`](05-commands.md#printxyz_ctrl) |
| `print.home` `{axes}` | Plain ack, then `home_state`; `-19` while a job is preparing or printing, for `z` while it is paused, and while another homing runs | MUST | [`print.home`](05-commands.md#printhome) |
| `print.set_extrusion_length` `{extruder_index, length, speed}` | Plain ack; `-19` for another tool than the current one, while a job is preparing or printing, or for an extrusion the firmware would refuse | MUST | [`print.set_extrusion_length`](05-commands.md#printset_extrusion_length) |
| `print.motors_off` | Plain ack, then `homed_axes` `""`; `-19` while a job is preparing, printing or paused | MUST | [`print.motors_off`](05-commands.md#printmotors_off) |
| `print.emergency_stop` | Plain ack once the stop is issued, never refused because a job runs; `-6020` while the firmware is not connected | MUST | [`print.emergency_stop`](05-commands.md#printemergency_stop) |
| `print.gcode_line` `{param}`, any script | The script passed to the firmware unchanged, and a plain ack once it was successfully sent | MUST | [`print.gcode_line`](05-commands.md#printgcode_line) |
| Every command that the Printer sends on to the printer firmware | The reply as soon as the command was successfully sent to the firmware, never waiting for its result; a failure only when the command was not sent and never will be | MUST | [Firmware commands](03-message-envelope.md#firmware-commands) |
| `print.set_fan` `{fan_index, speed}`, for a fan the Printer declares | `fan_index` `1` the current tool's part-cooling fan, `2` auxiliary, `3` chamber fan; `speed` a percentage the Printer rounds to its fan's steps; plain ack, `-19` for a fan the Printer does not have | MUST | [`print.set_fan`](05-commands.md#printset_fan) |
| `print.set_airflow` `{mode, cooling_filter_enabled?}`, from a Printer that reports `support_airflow_control` `true` | Plain ack, then effective `device.airflow`; `-19` for a mode not advertised in `device.airflow.modes[]`, a filter selection outside `cooling` mode or without `support_cooling_filter` `true`, or an invalid/unsupported value; effective state follows in status | MUST | [`print.set_airflow`](05-commands.md#printset_airflow) |
| `print.close_air_filt`, from a Printer that reports `support_air_purification` `1` or more | During stage `66`, the purification stopped and a plain ack; outside it, nothing changed (MUST) and `-19` (SHOULD) | MUST | [`print.close_air_filt`](05-commands.md#printclose_air_filt) |
| `print.emergency_stop`, and `print.gcode_line` containing `M112` | Emergency stop ahead of queued work and of any script, past any command rate limit | SHOULD | [`print.emergency_stop`](05-commands.md#printemergency_stop), [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.print_speed` `{param}`: `"1"` to `"4"` | Plain ack | MUST | [`print.print_speed`](05-commands.md#printprint_speed) |
| `system.ledctrl` `{led_node, led_mode}`, one request per node: the Slicer's lamp toggle sends it twice, for `chamber_light` and `chamber_light2`; another client may switch any light in `lights_report`, `toolhead_light` included | Plain ack; `-19` for a node without a light, such as `work_light` on a Printer without one; `-1` while the Printer cannot yet tell which light is which | MUST | [`system.ledctrl`](05-commands.md#systemledctrl) |
| `system.uiop` `{name, action: "close", source, type, err}`, when the user closes the error dialog | Plain ack | MUST | [`system.uiop`](05-commands.md#systemuiop) |
| `print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.buzzer_ctrl`, `print.resume` and `print.stop` with `err` | Plain ack; `print.buzzer_ctrl` `-19` without a buzzer. Sent only for a code whose meaning and actions the client knows ([Errors](04-status-reporting.md#errors)) | MUST | [Error dialog](05-commands.md#error-dialog) |
| A gated command whose gate signal the Printer reports (**Optional** below) | Implemented as its entry defines | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do) |
| A level-3 command for hardware the Printer does not have (chamber heater, light, buzzer, calibration routine) | `-19` | MUST | [Summary](05-commands.md#summary) |
| A command outside the levels that the Printer does not implement, or another command OPCP does not define | `-19`, optionally with `reason` | MUST | [Commands outside the levels](05-commands.md#commands-outside-the-levels) |
| `print.set_ctt` | The outcome in `result`; a temperature notice (`0300D002`, `0300D003`) in `err_code` never chooses it | MUST | [Error model](03-message-envelope.md#error-model) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `spd_mag`, the factor in effect after `print.print_speed` | integer | SHOULD | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `spd_lvl`, `1` to `4` | integer | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `fan_gear`, or `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed` on the 0–15 scale | integer; strings | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `lights_report`, with the nodes `chamber_light`, `chamber_light2`, `toolhead_light` and `work_light` in that order, and `[]` once a reported light is gone | array of `{node, mode}` | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `device.airflow`: effective `mode`, `cooling_filter_enabled`, advertised `modes[]` and non-standard actuator `parts[]` with normalized percentages, unique part ids, resolving mode refs, disjoint manual/off sets and `min_percent` no greater than `max_percent`; `0` may mean off below minimum; fixed fan controls stay canonical outside `parts[]` | object | optional | [Airflow](04-status-reporting.md#airflow) |
| `print_error` kept while the condition lasts, back to `0` when it clears, `0` before the same code is raised again; a new fault under a different code than the fault before it; codes in the layout of [Error identifiers](14-error-identifiers.md), the box's `ams_id` in the unit byte | integer | SHOULD | [Errors](04-status-reporting.md#errors) |
| `home_state`, by a Printer that accepts `print.home`, in every full snapshot and in a diff when it changes | string | MUST | [Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options) |
| `ctt`, `chamber_temper` | number | optional | [Temperatures](04-status-reporting.md#temperatures) |
| `stg_cur` `66`, with `66` in `stg`, while the Printer purifies the chamber air after a print, from a Printer that lists `print.close_air_filt` | integer | MUST | [Stage fields](04-status-reporting.md#stage-fields) |
| `cali_version`, at the top level of `print`, changed with every change of the pressure-advance table | integer | optional | [Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters) |
| `upgrade_state`: `new_version_state`, `status`, `progress`, `new_ver_list`, `force_upgrade`, `consistency_request`, `module_profiles` | object; `progress` a string (MUST); `module_profiles` entries reference profiles or `null` | optional | [Firmware update state](04-status-reporting.md#firmware-update-state), [Firmware module profiles](04-status-reporting.md#firmware-module-profiles) |
| `upgrade_state` during a LAN update: no `dis_state`, every failure as `UPGRADE_FAIL`, `online.version` changed when the session survives the update | — | SHOULD | [Firmware and upgrade](05-commands.md#firmware-and-upgrade) |
| `support_*` flags in `push_status`, with the same values as in the manifest | boolean, integer or object | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_*` of the features below | `true` only for a feature the Printer implements, which it then MUST implement; `null` or no key when unknown | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do), [Capability flags](04-status-reporting.md#capability-flags) |
| `support_aux_fan`, `support_chamber_fan` in `capabilities.flags` | `true` for each printer-wide fan `print.set_fan` sets, `2` auxiliary and `3` chamber; `false` for one the Printer does not have | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |
| `support_airflow_control`, `support_cooling_filter` in `capabilities.flags` | Manifest-only booleans: `true` when `print.set_airflow` and truthful `device.airflow` state are implemented, and for `support_cooling_filter` when cooling-mode filter selection and readback are implemented; `false` unsupported, absent or `null` unknown | optional | [Capability flags](04-status-reporting.md#capability-flags), [Airflow](04-status-reporting.md#airflow) |
| `support_idle_heating_protection` in `capabilities.flags` | Manifest-only boolean: `true` when control through `print.print_option` and the boolean `print_options.idle_heating_protection` readback are implemented; `false` unsupported; absent or `null` unknown | optional | [Capability flags](04-status-reporting.md#capability-flags), [Device settings](04-status-reporting.md#device-settings), [`print.print_option`](05-commands.md#printprint_option) |
| `support_consistency_recovery` in `capabilities.flags` | Manifest-only boolean: `true` when `upgrade.consistency_confirm` and the truthful `upgrade_state.consistency_request` readback are implemented; `false` unsupported; absent or `null` unknown. The flag promises control and readback | optional | [Capability flags](04-status-reporting.md#capability-flags), [Firmware update state](04-status-reporting.md#firmware-update-state), [Firmware and upgrade](05-commands.md#firmware-and-upgrade) |
| `support_pa_profile_mode`, `support_external_change_assist` in `capabilities.flags` | Manifest-only booleans: `true` when the matching `pa_profile_mode` or `external_change_assist` job option is accepted on both print starts; `false` unsupported; absent or `null` unknown | optional | [Capability flags](04-status-reporting.md#capability-flags), [Job options](07-files-and-print-jobs.md#job-options) |
| `topology.tools[].part_fan`, in the manifest | `true` for a tool with its own part-cooling fan, `false` for one without | SHOULD | [Topology](06-filament.md#topology) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Chamber target temperature | `support_chamber_temp_edit` `true` or `{min, max}` (manifest; status with `support_chamber_temp_edit_range`) | `print.set_ctt` `{ctt_val}` | `ctt` |
| Part-cooling fan | `part_fan` of the current tool not `false` (manifest `topology`) | `print.set_fan` `fan_index` `1` | `fan_gear` bits 0–7, or `cooling_fan_speed` |
| Auxiliary and chamber fans | `support_aux_fan`, `support_chamber_fan` `true` (manifest) | `print.set_fan` `fan_index` `2`, `3` | `fan_gear` bits 8–15 and 16–23, or `big_fan1_speed`, `big_fan2_speed` |
| Skip the chamber-air purification | `support_air_purification` `1` or more (manifest), while `stg_cur` is `66` (status) | `print.close_air_filt` | `stg_cur` |
| Step-loss recovery | `support_auto_recovery_step_loss` `true` (manifest or status) | `print.print_option` `{auto_recovery, option}` | `print_options.auto_recovery` |
| Prompt sound | `support_prompt_sound` `true` (manifest or status) | `print.print_option` `{sound_enable}` | `print_options.sound_enable` |
| Tangle detection | `support_filament_tangle_detect` `true` (manifest or status) | `print.print_option` `{filament_tangle_detect}` | `print_options.filament_tangle_detect` |
| Auto-refill | `support_filament_backup` `true` (manifest or status) | `print.print_option` `{auto_switch_filament}` | `print_options.auto_switch_filament` |
| Nozzle blob detection | `support_nozzle_blob_detect` `true` (manifest) | `print.print_option` `{nozzle_blob_detect}` | `print_options.nozzle_blob_detect` |
| Air-printing detection | `support_air_print_detect` `true` (manifest) | `print.print_option` `{air_print_detect}` | `print_options.air_print_detect` |
| Idle heating protection | `support_idle_heating_protection` `true` (manifest) | `print.print_option` `{idle_heating_protection}` | `print_options.idle_heating_protection` |
| Job options when sending a print | `support_timelapse`, `support_bed_leveling`, `support_pa_calibration`, `support_nozzle_offset_calibration`, `support_pa_profile_mode` and `support_external_change_assist`, one for each option; `2` offers the automatic value for the level flags | `timelapse`, `auto_bed_leveling`, `extrude_cali_flag`, `nozzle_offset_cali`, `pa_profile_mode` and `external_change_assist` on `print.project_file` and `print.gcode_file`; absent keeps existing behavior and `filament_mapping` entries stay closed | `stg_cur` `1`, `8`, `39` |
| Chamber-air purification at the end of a print | `support_air_purification` `1` or more (manifest); exhausting it outside, `2` | `print.print_option` `{air_purification}` | `print_options.air_purification` |
| Airflow mode control | `support_airflow_control` `true` (manifest), with an advertised mode in `device.airflow.modes[]` (status); `support_cooling_filter` `true` for cooling filter | `print.set_airflow` `{mode, cooling_filter_enabled?}` | `device.airflow.mode`, `cooling_filter_enabled`, `modes[]`, `parts[]` |
| Print cache | `support_save_remote_print_file_to_storage` `true` (manifest or status) | `system.print_cache_set` `{config}` | `device.settings.save_remote_print_file_to_storage` |
| Door-open behaviour | `support_door_check` `true` (manifest) | `system.set_door_stat` `{config}` | `device.settings.door_open_check` |
| Named safety and device readbacks | `lamp_close_recheck` and other named readbacks when reported | — | `device.settings.lamp_close_recheck` |
| Calibration steps, while the Printer is not printing | bit 0 `support_ai_monitoring` and `support_lidar_calibration`; bit 1 `support_bed_leveling` non-zero; bit 2 always; bit 3 `support_motor_noise_cali` (manifest or status); bit 4 `support_nozzle_offset_calibration` `1` or more; bits 5–6 `support_high_tempbed_calibration`, `support_clump_position_calibration` (manifest or status) | `print.calibration` `{option}` | `gcode_file` containing `auto_cali_for_user`, `stg`, `stg_cur` |
| Pressure-advance results | `cali_version` ≥ 0 (status) | `print.extrusion_cali_get` for the whole table, again on each change of `cali_version`; `print.extrusion_cali_set`; `print.extrusion_cali_del` | `cali_version` |
| Nozzle refresh | `support_refresh_nozzle` `true` (manifest or status) | `print.refresh_nozzle` | — |
| Firmware update | `upgrade_state.new_version_state` `1`, no `dis_state`, a `status` neither in progress nor finished (status) | `upgrade.upgrade_confirm` `{src_id: 1}` | `upgrade_state.status`, `progress`; then `info.get_version` |
| Mandatory update | `upgrade_state.force_upgrade` `true` (status) | `upgrade.upgrade_confirm` | `upgrade_state.status`, `progress` |
| Consistency recovery | `support_consistency_recovery` `true` (manifest), `upgrade_state.consistency_request` `true` (status), no update in progress, user approval; `force_upgrade` takes precedence | `upgrade.consistency_confirm` `{src_id: 1}` | `upgrade_state.status`, `progress`, `err_code`, `consistency_request`; then `info.get_version` |

`print_options` reports the state of the print-option switches ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)); `device.settings` reports named readbacks including the print cache and door-open behaviour ([Device settings](04-status-reporting.md#device-settings)). `print_options` holds the boolean fields plus `air_purification`. `idle_heating_protection` is controlled through `print.print_option`: a true manifest flag promises control and the boolean `print_options.idle_heating_protection` readback; unsupported, unavailable or invalid writes are refused `-19`, and a successful numeric ack is followed by the status readback. While `upgrade_state` reports an update in progress (`dis_state` `2` or an in-progress `status`), or `force_upgrade` is `true`, the Printer MUST refuse a print start with `-19`; while `upgrade_state.consistency_request` is `true` it MUST also refuse `print.project_file` and `print.gcode_file` with `-19`, even when `consistency_request` is absent or `false`, and the client offers `upgrade.consistency_confirm` only under its gate, with `force_upgrade` taking precedence, `result 0` an acceptance rather than a repair, `consistency_request` cleared only after successful verification (in a `UPGRADE_SUCCESS` report when verification already completed, or a later report after success) and retained or reasserted on failure, and module versions refreshed through `info.get_version` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade), [Firmware update state](04-status-reporting.md#firmware-update-state)). Module profiles validate with non-null `selected_id` and `running_id` referencing `profiles`; flash mechanics remain private. [Capability flags](04-status-reporting.md#capability-flags) defines every flag.

**Check it**

1. Pause, resume and stop a print (from a Slicer, or by publishing the commands): each reply precedes its status report, and `gcode_state` goes `PAUSE`, `RUNNING`, then `FAILED` with `print_error` `0x0300400C` (50348044), the cancel code.
2. Add `{"print":{"command":"pause","sequence_id":"20101"}}` to the requests of the [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint) probe script and run it on an idle printer: the reply is `result` `-19`, and the first pause of the next print still works.
3. Send `print.home`, `print.xyz_ctrl`, `print.set_bed_temp`, `print.set_nozzle_temp` and `print.print_speed`: every reply is `result` `0`, and `home_state`, `homed_axes`, the targets, `spd_lvl` and `spd_mag` follow in status.
4. Publish `system.ledctrl` for `chamber_light` and then `chamber_light2`, as a Slicer does for one lamp toggle: a node with a light is acked, a node without one answers `-19`, and `lights_report` follows.
5. Publish a command OPCP does not define, such as the `print.teleport_head` of `negative/02_unsupported_command`: the reply is `-19` `"unsupported command"`. A command outside the levels is no test, because a Printer may implement it.
6. If you purify the chamber air after a print, skip a purification with `print.close_air_filt`: compare the reply and `stg_cur` with `golden/12_chamber_drying_camera`.
7. If you report `support_idle_heating_protection`, report the manifest-only capability flag truthfully in the manifest and not as a status field; control `print.print_option` `idle_heating_protection`, refuse unsupported, unavailable or invalid values with `result -19`, and report the boolean readback in `print_options.idle_heating_protection` after the numeric ack; compare with `golden/23_safety_controls` and `negative/16_safety_controls`.
8. If you report `support_consistency_recovery` `true`, validate `upgrade_state.consistency_request`, reject print starts with `result -19` while it is outstanding, while `force_upgrade` is `true`, or while an update is in progress, accept `upgrade.consistency_confirm` only under its gate, keep `result 0` an acceptance, clear only after verification (at `UPGRADE_SUCCESS` when verification completed, or a later report after success) and retain/reassert on failure, refresh versions through `info.get_version`, and validate `module_profiles` references; compare with `golden/25_consistency_recovery` and `negative/18_consistency_recovery`.
9. If you report `support_airflow_control` `true`, report only non-standard actuators in `device.airflow.parts[]`, validate mode/part references, unique ids, disjoint manual/off sets and percentage bounds; keep fixed fan indices, `fan_gear`, fan speed strings, `print.set_fan` and `print_options.air_purification` canonical and unchanged; accept `print.set_airflow` only for an advertised mode, accept `cooling_filter_enabled` only with mode `cooling` and `support_cooling_filter` `true`, refuse invalid/unsupported requests `-19`, and report effective state after the ack; never publish raw vendor airflow mode numbers, submodes, packed ids or `255` sentinels, and require verified adapter translation of unverified submode polarity; compare with `golden/28_airflow` and `negative/21_airflow`.

## Level 4: Printable

A Slicer uploads jobs over the LAN and starts them, and lists, previews, downloads, prints and deletes the Printer's files.

**Listen on**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| The byte transfers: `GET /files/download`, and the upload `POST /files/uploads`, `PUT /files/uploads/{upload_id}`, `POST /files/uploads/{upload_id}/commit` | HTTP(S), LAN session port | MUST | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |

The file commands arrive on the LAN session, like every command.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| Any byte transfer without the access code as `X-Api-Key`, or with a wrong one | `401` | MUST | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| `files.space` | `free_bytes`, the bytes available in the `gcodes` root | MUST | [Free space](07-files-and-print-jobs.md#free-space) |
| `POST /files/uploads` `{root, path, size}`, a `PUT` of the bytes to its `upload_url`, then `POST /files/uploads/{upload_id}/commit` | `{upload_id, upload_url, expires_at}`; the file stored atomically, replacing an existing one, and `201 {path, size}` at the commit, never before the file is in place; an upload that fails before its commit leaves any existing file intact | MUST | [Uploading a file](07-files-and-print-jobs.md#uploading-a-file) |
| The upload of `verify_job.gcode` before a print or send, and when the user re-enters the address after a failed send | Accepted like any upload | MUST | [Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload) |
| Each job option whose flag the Printer reports, on `print.project_file` and `print.gcode_file` | The option carried out, the step reported as its stage while it runs; `-19` and no start for an option the Printer does not offer | MUST | [Job options](07-files-and-print-jobs.md#job-options) |
| `print.project_file` `{param, file}`, and the `.gcode` form `print.gcode_file` `{param}` | The start of the named plate of the `.gcode.3mf`, or of the named `.gcode`, sent to the firmware, and the reply once it was successfully sent; refused with `-19` while `PREPARE`, `RUNNING`, `PAUSE` or `SLICING`, while `upgrade_state.consistency_request` is `true`, while `force_upgrade` is `true` or an update is in progress (`dis_state` `2` or an in-progress `status`), for a missing file, a dotfile, or a name with a control character, whitespace, `;`, `#`, `*` or `\`, for a plate the archive holds no G-code for, and for a `.gcode.3mf` on `print.gcode_file`; another job left as it is when the firmware refuses the start | MUST | [Starting a print](07-files-and-print-jobs.md#starting-a-print), [Firmware update state](04-status-reporting.md#firmware-update-state) |
| Every client path, in a file command or a byte transfer | Confined to its root, every write to the `gcodes` root | MUST | [The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) |
| A `sequence_id` of any number of digits | Read and echoed like any other | MUST | [`sequence_id`](03-message-envelope.md#sequence_id) |
| `files.list` `{root, path, sort, order, filter, offset}`, from `gcodes` or `timelapse` | `root`, `path`, one level of `entries`, filtered, sorted and from `offset` as asked, `total` and `truncated`, the whole reply within 56 KiB serialized; in `timelapse`, the videos without their pictures; `-19` for an unknown `sort` or `order` and an invalid `filter` | MUST | [Listing a directory](07-files-and-print-jobs.md#listing-a-directory) |
| `files.metadata` `{root, path}`, from `gcodes` or `timelapse` | `path`, `size`, `modified`, and `estimated_time`, `filament_weight_total` when known | MUST | [File metadata](07-files-and-print-jobs.md#file-metadata) |
| `files.metadata` `{root, paths}`, from a Printer with `support_files_batch` `true` | `results[]`, one entry per file handled, in request order, each with `path`, `result` and, at `0`, the file's metadata, a missing file failing with `-19`; the files not reached within the reply time or size in `deferred`; `-19` and no `results` for both `path` and `paths`, `paths` outside 1 to 20 entries, or `paths` over 48 KiB | MUST | [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files) |
| `GET /files/project_file?file_rel_path`, from a Printer with `support_skip_objects` `true` | The file from the archive of the current job, started with `print.project_file`, until the next job starts or the job is cleared, with an `ETag` that changes with the job; `404` for a file the archive lacks, `409` while no such job is current | MUST | [Files of the current project](07-files-and-print-jobs.md#files-of-the-current-project) |
| `GET /files/download?root&path`, from `gcodes` or `timelapse` | The bytes, `200`, or `206` for a range, with an `ETag`; `Range` and `If-Range` honoured; `416` for a range outside the file, `404` for an unknown file | MUST | [Downloading a file](07-files-and-print-jobs.md#downloading-a-file) |
| The same with `part=thumbnail` | `200` with PNG or JPEG (a QOI image converted to PNG, MUST), `204` without a picture | MUST | [Downloading a file](07-files-and-print-jobs.md#downloading-a-file) |
| `files.delete` `{root, path}` | One regular file in `gcodes` deleted; the reply echoes `path` | MUST | [Deleting and moving files](07-files-and-print-jobs.md#deleting-and-moving-files) |
| `files.delete` `{root: "timelapse", path}`, from a Printer with timelapse videos | The video and its picture deleted; `-19` for a picture's path and for the video being recorded | MUST | [Timelapse](07-files-and-print-jobs.md#timelapse) |
| `files.delete` `{root, paths}`, from a Printer with `support_files_batch` `true` | Each entry deleted in order under the rules of a single delete, a missing file counted as deleted; `result` `0` alone when every entry is gone, otherwise the first failure's `result` and every entry not known to be deleted in `failed`; a reply within the 10 s reply time, `-4`, or the `result` of an earlier entry that failed, with every entry not finished in `failed` when it stops there, and no entry started after the reply; `-19`, nothing deleted and no `failed`, for both `path` and `paths`, `paths` outside 1 to 50 entries, or `paths` over 48 KiB | MUST | [Deleting several files](07-files-and-print-jobs.md#deleting-several-files) |
| `files.move` `{root, path, to}`, `files.mkdir` and `files.rmdir` `{root, path}` | The reply echoes `path`, and `to` for a move; `-19` `"unsupported command"` from a Printer without the command | MAY | [Deleting and moving files](07-files-and-print-jobs.md#deleting-and-moving-files) |
| A file command that fails | A negative `result`; optional `reason` must not contain an absolute host path | MUST | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| `info.get_print_history` `{filter, status, since, until, offset, limit}` | `stats`, `total`, the matching jobs newest first from `offset`, and `truncated`, from all the history the Printer keeps, within 48 KiB; `-19` for an invalid `filter`, a `status` list over 6 entries, or an invalid `since`, `until` or `offset` | MUST | [`info.get_print_history`](05-commands.md#infoget_print_history) |
| `info.delete_print_history` `{ids}`, `{since, until}` or `{all: true}`, from a Printer with `support_print_history_delete` `true` | The jobs deleted, never one that is printing or paused; by `ids`, every id not known to be deleted in `failed`, an id the Printer does not hold counted as deleted; by a range or `all`, `deleted`, the jobs it knows it deleted; a reply within the 10 s reply time, `-4` or the `result` of an earlier id that failed when it stops there, and no deletion started after the reply; `-19`, nothing deleted and no `failed`, for none or more than one of the three forms, `ids` outside 1 to 50 entries or with an id that is not a string of 1 to 64 characters, a `since` or `until` that is not a JSON integer, or an `all` other than `true` | MUST | [`info.delete_print_history`](05-commands.md#infodelete_print_history) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `sdcard`, in every full snapshot and in a diff when it changes | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| `support_send_to_sd` `true`, in status or in the manifest flags | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| `device.storage.print_medium`, `device.storage.removable_state` and `support_internal_storage_print`, when reported; separate from `sdcard`, free-space and timelapse storage rules, with `sdcard` authoritative for usability | string, boolean | optional | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| The started job, promptly, through to `FINISH` or `FAILED`: `gcode_state`, `subtask_name`, `print_percent`, `print_remain_time` | string, integer | MUST | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `gcode_file` as the path, relative to the `gcodes` root, of the file the job started from, not a staging copy; `subtask_name` as that file's name; `plate_idx` as the plate of a `print.project_file` job | string, integer | SHOULD | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `layer_num`, `total_layer_num` | integer | optional | [Job and progress](04-status-reporting.md#job-and-progress) |
| `gcode_file_prepare_percent`, with `PREPARE` | string, never a number (MUST NOT) | optional | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `thumbnail_url`, without credentials (MUST NOT carry them) | string | optional | [Job and progress](04-status-reporting.md#job-and-progress) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_send_to_sd` | `true`, or the same in status | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| `capabilities.flags.support_files_batch`, `support_print_history_delete` | booleans in the manifest only, `true` only for a feature the Printer implements, which it then MUST implement; `null` or no key when unknown | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do), [Capability flags](04-status-reporting.md#capability-flags) |
| `capabilities.flags.support_remote_file_transfer`, `support_model_download` | Manifest-only availability booleans or `null`; informational only, carrying no credentials, endpoints or new commands, and leaving transfer and `X-Api-Key` rules unchanged | optional | [Capability flags](04-status-reporting.md#capability-flags), [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Job thumbnail | `thumbnail_url` (status), for a local job | — (a plain `GET` of the URL) | `thumbnail_url` |
| Preparation progress | `gcode_state` `PREPARE` (status) | — | `gcode_file_prepare_percent` |
| Deleting and reading several files in one request | `support_files_batch` `true` (manifest) | `files.delete` and `files.metadata` `{root, paths}` | — (reply data) |
| Deleting print history | `support_print_history_delete` `true` (manifest) | `info.delete_print_history` `{ids}`, `{since, until}` or `{all: true}` | — (reply data) |

**Check it**

1. Publish `{"files":{"command":"space","sequence_id":"20110"}}`: the reply carries `free_bytes`. Then browse with `files.list`, `files.metadata` and `files.delete` and compare the replies with `golden/11_file_commands` ([What each trace covers](13-conformance.md#what-each-trace-covers)).
2. `curl -i -H 'X-Api-Key: <access-code>' 'http://192.0.2.10:8280/files/download?root=gcodes&path=Cube.gcode&part=thumbnail'` returns `200` with `image/png`, and `204` for a file without a picture. Without `part` it returns the file, with `-H 'Range: bytes=0-99'` a `206` with the first 100 bytes, and without the `X-Api-Key` header `401`.
3. Publish `print.project_file` for a missing file, and again while a print runs: both replies are `-19` and nothing starts.
4. Capture a print with pause, resume and stop and compare it with `golden/02_print_lifecycle_pause_resume_cancel` ([step 2](13-conformance.md#step-2-capture-real-traffic)).
5. Publish `info.get_print_history` with a `filter`, a `status` and an `offset`: the reply carries `total` and only the matching jobs, and `stats` over every finished job. A `filter` that is not valid RE2 syntax is refused with `-19`.
6. If you report `support_files_batch` or `support_print_history_delete`, delete and read several files with `paths`, and delete jobs by `ids`, by a range and with `all`, and compare the replies with `golden/17_batch_files_and_history`. Send the malformed requests of `negative/11_batch_requests` — both `path` and `paths`, too many, oversized or malformed `paths`, invalid ids or query fields, and `all` false — and confirm each is refused with `-19` and nothing is read or deleted; compare its mixed failure-then-timeout steps for the earlier failure's `result` kept in `failed`.
7. If you report `support_pa_profile_mode` or `support_external_change_assist`, carry out `pa_profile_mode` (`shared`/`per_nozzle`, with `shared` scoped to compatible material and nozzle types and automatic flow-dynamics calibration taking precedence) and `external_change_assist` on both print starts, refuse unsupported options with `-19` before side effects, keep absent options at existing behavior, and keep `filament_mapping` entries closed; compare with `golden/26_multicolor_material_capacity` and `negative/19_multicolor_material_capacity`.

## Level 5: Multi-material

A Slicer reads the external spool and the box slots, edits, loads and unloads slots, and maps a job's filaments to slots.

**Listen on**

Nothing beyond levels 2 and 4.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.ams_filament_setting` `{ams_id, slot_id, tray_type, tray_info_idx, tray_color, cols, ctype, nozzle_temp_min, nozzle_temp_max, setting_id}`, with `support_filament_slots` `true` | The slot addressed by `ams_id`/`slot_id` (`tray_id` ignored), the record persisted atomically, a reply (SHOULD) carrying the complete slot as stored including paired multicolour metadata when present, then the new status; a failure reply without slot fields; `cols`/`ctype` writes require `support_manual_multicolor`, and malformed pairs, colours, first-colour mismatch or capacity violations are refused `-19` with no partial write | MUST | [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) |
| `print.project_file` or `print.gcode_file` with `filament_mapping` `[{filament_index, ams_id, slot_id, extruder_id}]`, with `support_filament_mapping` `true` | Every entry validated, each slot checked against its `extruder_id` whenever one is given, the map applied atomically with the start, for that job only, never written to slot records or status | MUST | [Mapping rules](06-filament.md#mapping-rules) |
| A non-empty `filament_mapping` while `support_filament_mapping` is not `true`; an address that names no configured slot; an entry whose slot cannot reach its `extruder_id`, or that names no tool for a slot that reaches several; above 15 tools, an entry whose slot cannot reach tool 0 | `-19`, no start | MUST | [Mapping rules](06-filament.md#mapping-rules), [Slot identity](06-filament.md#slot-identity) |
| `print.ams_change_filament` `{ams_id, slot_id, extruder_id, curr_temp, tar_temp}` for a load, with `slot_id` `255` for an unload of the tool `extruder_id`, with `support_fms` `true` | Ack on acceptance, then the tool's `star` and `snow` in `device.extruder`; `-19` for a slot that cannot reach the tool; `target` ignored; `curr_temp` and `tar_temp` hints only, never relied on for safety (MUST NOT) | MUST, if the Printer loads filament | [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) |
| `print.ams_control` `{param}`, `print.ams_user_setting` `{ams_id: -1, …}`, `print.ams_get_rfid` `{ams_id, slot_id}`, `print.auto_stop_ams_dry`, with `support_fms` `true` | Plain ack; `-19`, never `0`, for one the Printer does not support, and for a tag read of a slot of a unit without `rfid` | MUST | [Box control](06-filament.md#box-control-and-maintenance-commands) |
| `print.ams_filament_drying` `{ams_id, mode, filament, temp, duration, rotate_tray, cooling_temp}`, for a unit with `dryer` `true`, with `support_remote_dry` `true` | Plain ack; `-19` for a unit without a dryer, a `temp` outside its `dry_temp_min` to `dry_temp_max`, a `duration` outside 1 to 24, or a start the unit cannot make; `humidity` and `close_power_conflict` ignored; unit-wide only | MUST | [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) |
| `print.ams_zone_drying` `{ams_id, zone_id, mode, filament, temp, duration, rotate_tray, cooling_temp}`, for a topology zone with `dryer` `true`, with `support_zone_drying` `true` | Plain ack; `-19` for unknown/mismatched parent unit or zone, a non-dryable zone, a `temp` outside the effective zone range (optional override or inherited unit range), a `duration` outside 1 to 24, a start the zone cannot make, or a conflict; stop addresses that zone alone | MUST | [`print.ams_zone_drying`](06-filament.md#printams_zone_drying--dry-a-unit-zone) |
| `print.ams_change_filament` refused because the filament would soften | `-19` with `0300D001` (the chamber) or `0700D001` (the box, its `ams_id` in the unit byte) in `err_code`, and `soft_temp` | SHOULD | [Error model](03-message-envelope.md#error-model), [print.ams_change_filament](06-filament.md#printams_change_filament--load-or-unload) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| The slot group: `ams` (`ams[]`), one `vir_slot` entry per tool, in every full snapshot, also without a box | object, array | MUST | [The slot group](06-filament.md#the-slot-group), [Delivery rules](06-filament.md#delivery-rules) |
| The whole slot group in every diff in which any part of it changes | — | MUST | [The slot group](06-filament.md#the-slot-group) |
| Every filament field in its exact JSON type, the string ids and temperatures included | as tabled | MUST | [Trays](06-filament.md#trays-amsamstray-and-vir_slot), [The `ams` object](06-filament.md#the-ams-object) |
| Every slot as the pair `(ams_id, slot_id)`; external slot of tool *n* `ams_id` 255 − *n*; box `ams_id`s 0 to 239, each kept for its unit's serial; 1 to 64 lanes per unit and at most 64 box slots in all | — | MUST | [Slot identity](06-filament.md#slot-identity), [Units](06-filament.md#units) |
| `tray_info_idx` stored verbatim and reported back unchanged | string | MUST | [Filament identity](06-filament.md#filament-identity) |
| The Orca `filament_id`, or an empty id with the correct `tray_type`, for material the Printer learns by itself | string | SHOULD | [Filament identity](06-filament.md#filament-identity) |
| Empty, unknown and unconfigured slots in the defined forms; a configured slot kept listed while it is empty or unknown | — | SHOULD | [Empty, unknown and unconfigured slots](06-filament.md#empty-unknown-and-unconfigured-slots) |
| Each tool's `snow`, `star` and `spre` in `device.extruder`, kept current from the Printer's own load and unload state | integer | MUST, if the Printer loads filament | [Active slot](06-filament.md#active-slot) |
| `ams_status`, `main` `1` from accepting a load or an unload until it ends, with `device.extruder.state` bits 15–19 set for the same time | integer | optional | [Filament change progress](04-status-reporting.md#filament-change-progress) |
| The new slot group promptly after any slot change | — | SHOULD | [Delivery rules](06-filament.md#delivery-rules) |
| `dry_status` of every unit with `dryer` `true`, and `dry_time`, `dry_sub_status`, `dry_setting` and `dry_sf_reason` while they hold anything, in `ams.ams[]`, from a Printer that lists `print.ams_filament_drying` | integer, object, array | MUST | [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) |
| `zone_info[]` for reported topology zones: required `zone_id`, shared optional drying and sensor fields; whole slot-group delivery with omission dropping a zone, no packed zone `info`, no averages, and no repeated fan fields | object, array | MUST when zones are reported; optional otherwise | [Drying zones](06-filament.md#drying-zones) |
| `dry_fan1_on`, `dry_fan2_on` once at unit scope in `ams.ams[]` when the drying fan state is known; omit an unavailable or unknown fan, never send `null`, repeat in `zone_info[]`, or pack it into unit `info` | boolean | optional | [Units](06-filament.md#units) |
| `ams.backup_groups[]`: unique per-tool groups of at least two unique present, configured, reachable `SlotRef` slots; `[]` clears; unordered refill candidates granting no commands and never job mapping | array of object | optional | [Backup groups](06-filament.md#backup-groups) |
| `tray` multicolour metadata `cols`/`ctype`: paired controlled writes, permissive status readback including historical `1` with single and unknown values; single-colour/clear removes metadata | array of strings, integer | optional | [Trays](06-filament.md#trays-amsamstray-and-vir_slot), [Slot editing](06-filament.md#slot-editing) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_filament_slots`, `support_manual_multicolor`, `support_fms`, `support_filament_mapping`, `support_remote_dry`, `support_zone_drying` | booleans, truthful, in the manifest; `support_manual_multicolor` accepts paired `cols`/`ctype` with `support_filament_slots`, `support_remote_dry` gates unit-wide drying only, `support_zone_drying` gates zone drying | MUST | [Capability advertisement](06-filament.md#capability-advertisement) |
| `capabilities.limits.max_job_filaments`, `max_slot_colors`, `capabilities.calibration.pa_auto_method` | Material capacity 1 or more each, distinct from spool colours, slots and `filament_index`; optional calibration method `standard`, `slot_aware` or `null`, informational and not changing `support_pa_calibration` | optional | [Material capacity](06-filament.md#material-capacity) |
| `capabilities.flags.support_filament_slots` | `true` also without a box | SHOULD | [A Printer without a multi-material unit](06-filament.md#a-printer-without-a-multi-material-unit) |
| `topology.material_units[]`, in the manifest | One entry per unit: `ams_id`, `model`, `lane_count`, `feeds`, `lane_feeds` where lanes go to different tools, `dryer`, `dry_temp_min` and `dry_temp_max` with `dryer` `true`, optional `zones[]` with unique `zone_id`, parent-unit slots, no dryable overlap and optional temperature overrides inheriting the unit range, `rfid`, and `sn` when the hardware has one | MUST | [Units](06-filament.md#units), [Drying zones](06-filament.md#drying-zones) |
| `topology.nozzle_racks[]`, in the manifest | Optional static physical racks: non-empty unique `id`, `kind` `shared` or `direct`, unique position ids and non-empty unique existing `tools`; free of installed nozzle identities, with slot reachability left to unit feeds | optional | [Nozzle racks](06-filament.md#nozzle-racks) |
| `topology.tools[].material_support` | Optional map of non-empty material names to booleans; informational tool capability, not a job gate, and closed `device.extruder.info[]` entries are unchanged | optional | [Topology](06-filament.md#topology) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Slot editing | `support_filament_slots` `true` (manifest) | `print.ams_filament_setting` | The slot's tray fields |
| Load and unload | `support_fms` `true` (manifest) | `print.ams_change_filament` | Each tool's `star` and `snow` in `device.extruder` |
| Filament change progress | `ams_status` (status) | — | `ams_status`, and bits 15–19 of `device.extruder.state` |
| Confirm, resume, retry or abort a filament change | `support_fms` `true` (manifest) | `print.ams_control` | — |
| RFID and remaining-filament options | `support_fms` `true` (manifest); the remaining-filament option also `support_update_remain` (manifest or status) | `print.ams_user_setting` | `ams.power_on_flag`, `ams.insert_flag`, `ams.calibrate_remain_flag` |
| Re-read a spool tag | `support_fms` `true` (manifest), for a unit with `rfid` `true` (topology) | `print.ams_get_rfid` | The slot's tray fields and `rfid_state` |
| Stop drying | `support_fms` `true` (manifest) | `print.auto_stop_ams_dry` | — |
| Dry a unit | `support_remote_dry` `true` (manifest) and the unit's `dryer` `true` (manifest `topology`); a start while `dry_status` is `0` or `3` and `dry_sf_reason` holds no reason but `6` (status) | `print.ams_filament_drying` (unit-wide) | `dry_status`, `dry_sub_status`, `dry_setting`, `dry_time`, `dry_sf_reason`; `dry_fan1_on`, `dry_fan2_on` when known |
| Dry a unit zone | `support_zone_drying` `true` (manifest) and the topology zone's `dryer` `true`; a start while the zone's `dry_status` is `0` or `3` and `dry_sf_reason` holds no reason but `6` (status) | `print.ams_zone_drying` | `zone_info[]` and unit-level drying fields |
| Slot mapping for a print | `support_filament_mapping` `true` (manifest) and at least one box in `ams.ams[]` (status) | `print.project_file` with `filament_mapping` | — (the map is never reported) |
| Manual multicolour slot metadata | `support_filament_slots` and `support_manual_multicolor` `true` (manifest) | `print.ams_filament_setting` with paired `cols`/`ctype` | The slot's `cols`/`ctype` in status |
| Refill candidate groups | `support_filament_backup` `true` (manifest or status); refill itself remains controlled by `print.print_option` `auto_switch_filament` | — (read-only hints; no command) | `ams.backup_groups[]` |

**Check it**

1. Write a slot with `print.ams_filament_setting`: the ack, then a status report with the new record; the record survives a restart of the Printer.
2. Load and unload with `print.ams_change_filament`: the tool's `star` in `device.extruder` names the slot being loaded, then its `snow` equals it, and after the unload `snow` names no slot.
3. Start a print with `print.project_file` and a two-entry `filament_mapping`: the job feeds from the mapped slots, and no status report carries the map.
4. Publish a mapped `print.project_file` naming an unconfigured slot: `-19`, and nothing starts.
5. Compare captured traffic with `golden/03_filament_change`, `golden/06_filament_slots`, `golden/07_filament_mapping`, `golden/12_chamber_drying_camera` and `negative/06_filament_mapping_errors` ([What each trace covers](13-conformance.md#what-each-trace-covers)).
6. If you report drying fan telemetry, validate `dry_fan1_on` and `dry_fan2_on` once at unit scope as booleans when known and omitted when unavailable or unknown; `null` must fail the schema, they do not repeat in `zone_info[]`, and unit `info` remains forbidden; compare with `golden/21_nozzle_and_drying_fans` and `negative/14_nozzle_and_drying_fans`.
7. For reported topology zones, validate `zone_id` uniqueness in the parent unit, each `zone_slots` entry belongs to that unit below `lane_count`, dryable zones do not overlap, optional `dry_temp_min`/`dry_temp_max` override the unit range and inherit it when omitted, and sensor-only zones may cover multiple lanes or ambient sensing; compare with `golden/24_drying_zones` and `negative/17_drying_zones`.
8. For `support_zone_drying` `true`, start and stop zones with `print.ams_zone_drying`: refuse unknown/mismatched ownership, non-dryable zones, out-of-range effective temperature or duration, invalid state or conflicts with `-19`, address stop to only that zone, report `zone_info[]` whole without averages, and keep unit-wide `print.ams_filament_drying` unchanged; keep canonical AMS/controller translations and put additional extension state under `print.extensions.<name>` ([Canonical status fields](04-status-reporting.md#canonical-status-fields), [Extensions](12-versioning.md#extensions)).
9. If you report `support_manual_multicolor` `true`, validate paired `cols`/`ctype` writes, counts, first-colour match, `max_slot_colors` capacity, stored reply echo, single-colour/clear metadata removal and permissive status `ctype`; validate backup groups reference present configured reachable slots and clear with `[]`; compare with `golden/26_multicolor_material_capacity` and `negative/19_multicolor_material_capacity`.
10. Validate material capacity fields `capabilities.limits.max_job_filaments` and `max_slot_colors` as integers of 1 or more and keep job material capacity distinct from spool colour counts, slots and `filament_index`; vendor 32-colour capability true means 32 only when the actual limit is 32, and false does not establish 16.
11. If you report `topology.tools[].material_support`, keep it a map of non-empty material names to booleans and do not use it to change slot or mapping rules or reopen closed tool status entries.
12. Validate the additional filament material features: multicolour metadata, capacity limits, backup groups and job options compare with `golden/26_multicolor_material_capacity` and `negative/19_multicolor_material_capacity`.

## Level 6: Camera

A Slicer plays the Printer's camera on the LAN and changes the camera and AI-detection settings the Printer reports.

**Listen on**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| The stream URLs advertised in `ipcam.streams` | HTTP MJPEG or snapshots, or RTSP, on any port, without authentication | MUST | [LAN playback](08-camera.md#lan-playback) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET` of an `http` stream URL | A continuous `multipart/x-mixed-replace` MJPEG stream at least 320 px wide, never stalling for more than 5 s | MUST | [LAN playback](08-camera.md#lan-playback) |
| `GET` of an `http_snapshot` URL with `_orca_frame=<epoch-ms>` appended, every 200 ms | One fresh, complete image per request | MUST | [LAN playback](08-camera.md#lan-playback) |
| `camera.ipcam_record_set`, `camera.ipcam_cap_pic_set` `{control}`, `camera.ipcam_resolution_set` `{resolution}`, for a setting the camera has | Plain ack, then the new value in `ipcam` | SHOULD | [Camera control commands](08-camera.md#camera-control-commands) |
| The same, for a setting the camera does not have | `-19`, optionally with `reason` | MUST | [Camera control commands](08-camera.md#camera-control-commands) |
| `xcam.xcam_control_set` `{module_name, control, enable, print_halt, halt_print_sensitivity}`, with AI detection | Plain ack, then the module state in `xcam` under its module name; `halt_print_sensitivity` accepts `low`/`medium`/`high` with no `never_halt` value | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `camera.ipcam_timelapse` `{control}`, from a Printer with `support_timelapse` `true` | Plain ack, then the new value in `ipcam.timelapse` | MUST | [Camera control commands](08-camera.md#camera-control-commands) |
| `camera.ipcam_get_media_info` `{sub_command: "is_timelapse_storage_enough", total_layer}`, from a Printer with `support_timelapse` `true` | `is_enough` and `file_count`, from the storage as it is now; the reply does not echo `sub_command` | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |
| `camera.ipcam_delete_oldest_timelapse` `{total_layer}`, from a Printer with `support_timelapse` `true` | The oldest videos deleted until a video of `total_layer` layers fits, none when it fits already or cannot fit at all (`-19`), then the reply, which MAY come earlier when the deletions would outlast the reply time | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |
| `xcam.buildplate_marker_detector` in every `xcam`, from a Printer with that detector | boolean | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `xcam.xcam_control_set` for each module whose `support_xcam_*` flag is `true`; report its state and sensitivity field in `xcam` | boolean, string or null | MUST when the flag is `true` | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `ipcam.streams`, best first with a playable entry at the top, in every full snapshot while a stream is available; `[]` in a diff to withdraw it | array of `{mode, url}` | MUST | [`streams` entries](08-camera.md#streams-entries), [How the Slicer reads it](08-camera.md#how-the-slicer-reads-it) |
| A `streams` URL with credentials, a loopback or unspecified host, or no host; credentials in `rtsp_url` | — | MUST NOT | [`streams` entries](08-camera.md#streams-entries) |
| A URL the Printer only inferred, probed before it is advertised | — | SHOULD | [`streams` entries](08-camera.md#streams-entries) |
| `ipcam.resolution`, `resolution_supported`, `ipcam_record`, `timelapse`, `ipcam_dev`, kept at the actual values, and `ipcam.recording`, `ipcam.virtual_camera` when reported | strings, array of string, boolean | SHOULD | [Camera control commands](08-camera.md#camera-control-commands), [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) |
| `ipcam.flip_h`, `flip_v`, `rotation`, defaults included, in every report that carries `ipcam` while the camera is enabled; the frames sent unturned | boolean, boolean, integer | SHOULD | [Camera orientation](08-camera.md#camera-orientation) |
| `xcam`: `printing_monitor` with its `spaghetti_detector` alias, `first_layer_inspector`, `buildplate_marker_detector`, `halt_print_sensitivity` (`low`/`medium`/`high`, no `never_halt`), and the independent pileup, clump, airprint, plate-offset, FOD and model-movement detector states and sensitivities when their capability is true | booleans, string, string or null | MUST when the module capability is true | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `xcam.cfg` | integer | SHOULD NOT | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `ipcam.cap_pic`, only from a Printer that takes print snapshots | string | optional | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) |
| `device.cam.tl_free_kb`, `tl_total_kb`, in every full snapshot and in a diff when either changes, from a Printer with `support_timelapse` `true`; optional `has_timelapse_kit`, and when both pair values are present, free is no greater than total | boolean, integer | MUST for the pair, optional for the kit flag | [Timelapse storage](08-camera.md#timelapse-storage) |
| Every `ipcam` and `xcam` field reported, with exactly the JSON type its table gives | — | MUST | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status), [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_1080dpi`, `support_timelapse`, `support_ai_monitoring`, `support_first_layer_inspect`, `support_build_plate_marker_detect` | `true` only for a feature the Printer implements | optional | [Capability flags](04-status-reporting.md#capability-flags) |
| `capabilities.flags.support_xcam_pileup_detector`, `support_xcam_clump_detector`, `support_xcam_airprint_detector`, `support_xcam_plate_offset_switch`, `support_xcam_fod_check`, `support_xcam_model_movement_check` | Manifest-only `true` when the module is accepted by `xcam.xcam_control_set` and its state and sensitivity are reported; `false` unsupported; absent or `null` unknown | optional | [Capability flags](04-status-reporting.md#capability-flags), [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `capabilities.flags.support_internal_timelapse` | Manifest-only: `true` for internal timelapse recording capability, `false` unsupported, absent or `null` unknown; never repeated as a status field | optional | [Capability flags](04-status-reporting.md#capability-flags), [Timelapse storage](08-camera.md#timelapse-storage) |
| `capabilities.flags.support_remote_liveview` | Manifest-only availability boolean or `null`; informational only, no credentials, endpoints or new commands, and not gating or replacing `ipcam.streams` | optional | [Capability flags](04-status-reporting.md#capability-flags), [Other camera signals](08-camera.md#other-camera-signals) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Live view | `ipcam.streams` with a recognised entry (status, full snapshot) | — (the Slicer opens the first recognised URL) | `ipcam.streams` |
| Recording | `ipcam.ipcam_dev` `"1"` or absent, and `sdcard` `true` (status) | `camera.ipcam_record_set` | `ipcam.ipcam_record` policy and `ipcam.recording` active state |
| Resolution | `support_1080dpi` `true` (manifest or status) and more than one `ipcam.resolution_supported` value (status) | `camera.ipcam_resolution_set` | `ipcam.resolution` |
| Timelapse | `support_timelapse` `true` (manifest or status) | `camera.ipcam_timelapse` | `ipcam.timelapse` |
| Print snapshots | `ipcam.cap_pic` present (status) | `camera.ipcam_cap_pic_set` | `ipcam.cap_pic` |
| Timelapse storage check before a print | `support_timelapse` `true` (manifest or status), before a print that records a timelapse: its `timelapse` job option `true`, or absent while `ipcam.timelapse` is `"enable"` (status) | `camera.ipcam_get_media_info`, then `camera.ipcam_delete_oldest_timelapse` on the user's yes | `device.cam.tl_free_kb`, `tl_total_kb` |
| AI monitoring | `support_ai_monitoring` `true` (manifest or status) | `xcam.xcam_control_set` `printing_monitor` | `xcam.printing_monitor` |
| First-layer inspection | `support_first_layer_inspect` `true` (manifest or status) | `xcam.xcam_control_set` `first_layer_inspector` | `xcam.first_layer_inspector` |
| Build-plate marker detection | `support_build_plate_marker_detect` `true` (manifest or status), or `xcam.buildplate_marker_detector` present (status) | `xcam.xcam_control_set` `buildplate_marker_detector` | `xcam.buildplate_marker_detector` |
| Pile-up, clump, air-print, plate-offset, FOD and model-movement detectors | `support_xcam_pileup_detector`, `support_xcam_clump_detector`, `support_xcam_airprint_detector`, `support_xcam_plate_offset_switch`, `support_xcam_fod_check`, `support_xcam_model_movement_check` `true` (manifest) | `xcam.xcam_control_set` with the matching module name | corresponding `xcam` state and sensitivity fields; camera clump/airprint are distinct from firmware `print_options.nozzle_blob_detect` and `air_print_detect` |
| Nozzle rack telemetry | topology `nozzle_racks[]` (manifest) | — (read-only status; `support_refresh_nozzle` remains a separate command gate) | `device.nozzle.racks[]`, `exchange`, per-nozzle `home_position`, condition, thermal state and normalized wear |

**Check it**

1. In a captured full snapshot, the `streams` URLs carry a routable address and no credentials.
2. Fetch the snapshot URL twice with `curl`, once with `&_orca_frame=1` appended: two fresh images.
3. Compare a print snapshot switch and a timelapse storage check with `golden/12_chamber_drying_camera` ([What each trace covers](13-conformance.md#what-each-trace-covers)).
4. Validate a captured report that carries `device.cam` storage: `tl_free_kb` is no greater than `tl_total_kb`, `ipcam.recording` tracks active recording state while `ipcam.ipcam_record` remains the configured policy, and `streams` remains the sole playback advertisement; compare with `golden/19_status_settings_and_camera`.
5. Validate a manifest and status with XCAM detector capabilities and states: a `support_xcam_*` flag is manifest-only and `true` means its module is accepted and state reported, `halt_print_sensitivity` accepts only `low`/`medium`/`high` (no `never_halt`), sensitivity fields accept `null` clearing while omission retains, `spaghetti_detector` stays the alias of `printing_monitor`, and camera `clump_detector`/`airprint_detector` stay distinct from firmware print options; compare with `golden/20_xcam_capabilities` and `negative/13_xcam_capabilities`.
6. Advertise playback only through `ipcam.streams`; vendor-private `ipcam.liveview`, `ipcam.file`, `ipcam.tutk_server` and `ipcam.stream_url` are not canonical, `rtsp_url` is display-only, and vendor `tutk`, `agora`, `brtc`, `relay`, `auth`, `session` or credential fields are never published in canonical `ipcam` or anywhere else in reports, with secrets kept out of reports including named extension entries ([Secrets in logs and reports](11-security.md#secrets-in-logs-and-reports)); `xcam.cfg` SHOULD be omitted, and live-view/file-transfer/model-download flags are availability only.
7. Map a usable LAN `stream_url` only to a verified `ipcam.streams` entry: RTSP/RTSPS to `rtsp`, continuous MJPEG HTTP(S) to `http`, still image to `http_snapshot`, best first, full report and `[]` withdrawal, omitting unknown/opaque/credential-bearing URLs and applying all stream security rules; compare with `golden/30_camera_transport` and `negative/23_camera_transport`.

## The minimal conforming Printer

The [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) of chapter 4 (its idle full snapshot, `info.get_version` reply and capability manifest) is exactly levels 1 to 4 of this guide for a single-tool printer. It answers the level-3 commands for hardware it does not have with `-19`. [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) and [Validating an implementation](13-conformance.md#validating-an-implementation) say how to check it.
