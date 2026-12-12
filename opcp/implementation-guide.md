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
| Every accepted request | Exactly one reply on the report topic with the namespace, `command` and `sequence_id` unchanged, `result` and, on failure, `reason` without an absolute host path; request parameters not echoed (SHOULD NOT), except the fields a command's reply defines, such as the stored slot in a `print.ams_filament_setting` reply | MUST | [Reply fields](03-message-envelope.md#reply-fields) |
| A failure | `result` `-19`, `-4`, `-1` or `-6020` | MUST | [Error model](03-message-envelope.md#error-model) |
| An unknown command in a known namespace; an inbound `print.push_status` | `-19` `"unsupported command"`; `-19` `"push_status is outbound-only"` | MUST | [Malformed requests](03-message-envelope.md#malformed-requests) |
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
| A message on the report topic at least every 10 s, whether or not anything changed; a diff whose `print` object carries only `command` and `msg`, with no `sequence_id`, will do (a `t_utc`, if sent, sits beside `print`); a `files.*` reply does not count | — | SHOULD | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| A `gcode_state` change at once, other changes within a few seconds | — | SHOULD | [Cadence and liveness](04-status-reporting.md#cadence-and-liveness) |
| `gcode_state`, in every full snapshot: `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED`, `SLICING`; a cancel `FAILED` with `print_error` `0x0300400C`, a fault `FAILED` with its own positive code | string | MUST | [Print state machine](04-status-reporting.md#print-state-machine) |
| `mc_percent`, `mc_remaining_time` (minutes), `print_error`, in every full snapshot | integer | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `subtask_name`, while a job is loaded | string | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `nozzle_temper`, `nozzle_target_temper` (tool 0), `bed_temper`, `bed_target_temper`, in every full snapshot | number | MUST | [Temperatures](04-status-reporting.md#temperatures) |
| `device.extruder` with every tool, numbered 0 to n − 1, and `device.nozzle` with each tool's nozzle, a diameter above 0 and `type` `"N/A"` for a nozzle the Printer does not know, a single tool included, whole in every full snapshot and in every diff that changes them; tool 0 alone above 15 tools | object | MUST | [Tool status](04-status-reporting.md#tool-status), [Nozzle status](04-status-reporting.md#nozzle-status) |
| `structure_hash`, equal to the manifest's, in every full snapshot and in a diff when it changes, when the manifest carries `capabilities.topology` | string | MUST | [Manifest lifetime](04-status-reporting.md#manifest-lifetime) |
| `job_id`; `task_id`, `subtask_id`, `project_id` and `profile_id`, the task ids of a vendor's cloud service; `net` | — | SHOULD NOT | [Field registry](04-status-reporting.md#field-registry) |
| `homed_axes`, and `print_options` for each option whose setting the Printer can read back, in every full snapshot and in a diff when they change | string, object | SHOULD | [Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options) |
| `wifi_signal` (`"-52dBm"`) | string | optional | [Connectivity](04-status-reporting.md#connectivity) |
| `{"event":{"event":"client.disconnected"}}` before an orderly shutdown | event | SHOULD | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `protocol_version`, `schema_version` | `"1.1.0"` | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `profile` | `vendor_backend` or `bridge_adapter`, by how the Printer is built | MUST | [The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level) |
| `conformance_level` | `Core` once the manifest meets its profile's Core minimum, otherwise `Extended` or `Optional` | MUST | [The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level) |
| `supported_commands` | Only commands the Printer accepts; every one of them (SHOULD) | MUST | [`info.get_capabilities`](05-commands.md#infoget_capabilities) |
| `required_status_fields` | Array of field names | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `supported_features.lan`, `.diff_updates` | booleans; `diff_updates` `true` | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `bridge_requirements` | Six booleans, all `true` | MUST, for `bridge_adapter` at `Core` | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags` | `null` or no key for an unknown flag, never `false` (MUST NOT); the same values as in `push_status` | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags.support_mqtt_alive` | `true` when the Printer publishes at least every 10 s on the LAN session | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |
| `capabilities.topology` with `tools[]` and `structure_hash` | object | optional | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), [Topology](06-filament.md#topology) |
| The whole manifest validates against the manifest schema | — | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| The silence probe a Slicer may send, which the signal turns off | `support_mqtt_alive` `true` (manifest or status) | No more `pushing.start` after 20 s of silence | — |
| Filament presence in each tool | Bit 16 of `device.extruder.info[].info` set (status) | — | Bit 1 of the same field |

**Check it**

1. Run the `/mqtt` probe script of [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint): it prints `ok` for the full snapshot, `info.get_version` and `info.get_capabilities`, and a longest silence of at most 10 s.
2. Validate the manifest and a captured full snapshot with the script of [step 1](13-conformance.md#step-1-validate-the-manifest-and-your-messages).
3. Every row of [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) holds, and no `info.get_version` request repeats 2 s apart.

## Level 3: Controllable

Pause, resume and stop work, and the temperature, motion, fan, speed, light and error-dialog commands act on the Printer.

**Listen on**

Nothing beyond level 2: every command arrives on the LAN session.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.pause`, `print.resume`, `print.stop` | Plain ack once the firmware acted, then the status (`PAUSE`, `RUNNING`, `FAILED`); `-4` with the firmware's reason when it refuses | MUST | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| The same with nothing to act on | No change to the job or the state (MUST); `result` `-19` with a `reason` | SHOULD | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| `print.set_bed_temp` `{temp}`, `print.set_nozzle_temp` `{target_temp, extruder_index}`, an absent `extruder_index` meaning the current tool | Plain ack | MUST | [`print.set_bed_temp`](05-commands.md#printset_bed_temp), [`print.set_nozzle_temp`](05-commands.md#printset_nozzle_temp) |
| `print.xyz_ctrl` `{axis, dir, distance}` or `{axis, position}`, for X, Y or Z | Plain ack; `-19` for an invalid value, an axis that is not homed, a move the Printer can tell is out of range, or while a job is preparing or printing (`PREPARE`, `SLICING`, `RUNNING`); `-4` when the firmware refuses the move | MUST | [`print.xyz_ctrl`](05-commands.md#printxyz_ctrl) |
| `print.home` `{axes}` | A reply once the axes are homed; `-19` while a job is preparing or printing, for `z` while it is paused, and while another homing runs | MUST | [`print.home`](05-commands.md#printhome) |
| `print.set_extrusion_length` `{extruder_index, length, speed}` | Plain ack; `-19` for another tool than the current one, while a job is preparing or printing, or for an extrusion the firmware would refuse; `-4` when it refuses | MUST | [`print.set_extrusion_length`](05-commands.md#printset_extrusion_length) |
| `print.motors_off` | Plain ack, then `homed_axes` `""`; `-19` while a job is preparing, printing or paused | MUST | [`print.motors_off`](05-commands.md#printmotors_off) |
| `print.emergency_stop` | Plain ack once the stop is issued, never refused because a job runs; `-6020` while the firmware is not connected | MUST | [`print.emergency_stop`](05-commands.md#printemergency_stop) |
| `print.gcode_line` `{param}`, any script | The script passed to the firmware unchanged; the reply once the firmware finished it | MUST | [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.pause`, `print.resume`, `print.stop`, `print.home` or `print.gcode_line` that the firmware has not finished within 10 s | Ack with `"running": true` and a `reason`; never a failure while the command keeps running | MUST | [Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts) |
| `print.set_fan` `{fan_index, speed}`, for a fan the Printer declares | `fan_index` `1` the current tool's part-cooling fan, `2` auxiliary, `3` chamber fan, or, with `capabilities.airduct`, any fan the current mode's `ctrl` lists; `speed` a percentage the Printer rounds to its fan's steps; plain ack, `-19` for a fan the Printer does not have or the mode does not let the user set | MUST | [`print.set_fan`](05-commands.md#printset_fan) |
| `print.set_airduct` `{modeId, submode}`, with `capabilities.airduct` | Plain ack once the mode is in effect; `-19` for a mode the manifest does not list, or `submode` `1` without `cooling_filter`; a mode change while a job is in progress MAY be refused | MUST | [`print.set_airduct`](05-commands.md#printset_airduct) |
| `print.close_air_filt`, from a Printer that lists it | During stage `66`, the purification stopped and a plain ack; outside it, nothing changed (MUST) and `-19` (SHOULD) | MUST | [`print.close_air_filt`](05-commands.md#printclose_air_filt) |
| `print.emergency_stop`, and `print.gcode_line` containing `M112` | Emergency stop ahead of queued work and of any script, past any command rate limit | SHOULD | [`print.emergency_stop`](05-commands.md#printemergency_stop), [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.print_speed` `{param}`: `"1"` to `"4"` | Plain ack | MUST | [`print.print_speed`](05-commands.md#printprint_speed) |
| `system.ledctrl` `{led_node, led_mode}`, one request per node: the Slicer's lamp toggle sends it twice, for `chamber_light` and `chamber_light2`; another client may switch any light in `lights_report`, `toolhead_light` included | Plain ack; `-19` for a node without a light, such as `work_light` on a Printer without one; `-1` while the Printer cannot yet tell which light is which | MUST | [`system.ledctrl`](05-commands.md#systemledctrl) |
| `system.uiop` `{name, action: "close", source, type, err}`, when the user closes the error dialog | Plain ack | MUST | [`system.uiop`](05-commands.md#systemuiop) |
| `print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.buzzer_ctrl`, `print.resume` and `print.stop` with `err` | Plain ack; `print.buzzer_ctrl` `-19` without a buzzer. Sent only for a code whose meaning and actions the client knows ([Errors](04-status-reporting.md#errors)) | MUST | [Error dialog](05-commands.md#error-dialog) |
| A gated command whose gate signal the Printer reports (**Optional** below) | Implemented as its entry defines | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do) |
| A level-3 command for hardware the Printer does not have (chamber heater, light, buzzer, calibration routine) | `-19`; the command left out of `supported_commands` | MUST | [Summary](05-commands.md#summary) |
| A command outside the levels, or another command OPCP does not define | `-19` `"unsupported command"` | MUST | [Commands outside the levels](05-commands.md#commands-outside-the-levels) |
| `print.set_ctt` failing | `-2` and `-4` only with the meanings the error model gives them; a firmware failure `-1` | SHOULD | [Error model](03-message-envelope.md#error-model) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `spd_mag`, the factor in effect after `print.print_speed` | integer | SHOULD | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `spd_lvl`, `1` to `4` | integer | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `fan_gear`, or `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed` on the 0–15 scale | integer; strings | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `lights_report`, with the nodes `chamber_light`, `chamber_light2`, `toolhead_light` and `work_light` in that order, and `[]` once a reported light is gone | array of `{node, mode}` | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `print_error` kept while the condition lasts, back to `0` when it clears, `0` before the same code is raised again; a new fault under a different code than the fault before it; codes that keep the level in bits 12–15 | integer | SHOULD | [Errors](04-status-reporting.md#errors) |
| `home_state`, by a Printer that accepts `print.home`, in every full snapshot and in a diff when it changes | string | MUST | [Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options) |
| `ctt`, `chamber_temper` | number | optional | [Temperatures](04-status-reporting.md#temperatures) |
| `device.airduct` `{modeCur, subMode, parts[]}`, with `capabilities.airduct`, whole in every full snapshot and in every diff that changes it; never the list of modes | object | MUST | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `stg_cur` `66`, with `66` in `stg`, while the Printer purifies the chamber air after a print, from a Printer that lists `print.close_air_filt` | integer | MUST | [Stage fields](04-status-reporting.md#stage-fields) |
| `cali_version`, at the top level of `print`, changed with every change of the pressure-advance table | integer | optional | [Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters) |
| `upgrade_state`: `new_version_state`, `status`, `progress`, `new_ver_list`, `force_upgrade`, `consistency_request` | object; `progress` a string (MUST) | optional | [Firmware update state](04-status-reporting.md#firmware-update-state) |
| `upgrade_state` during a LAN update: no `dis_state`, every failure as `UPGRADE_FAIL`, `online.version` changed when the session survives the update | — | SHOULD | [Firmware and upgrade](05-commands.md#firmware-and-upgrade) |
| `support_*` flags in `push_status`, with the same values as in the manifest | boolean, integer or object | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_commands` | Each level-3 command the Printer accepts (SHOULD), and none it would refuse | MUST | [`info.get_capabilities`](05-commands.md#infoget_capabilities) |
| `capabilities.flags.support_*` of the features below | `true` only for a feature the Printer implements, which it then MUST implement; `null` or no key when unknown | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do), [Capability flags](04-status-reporting.md#capability-flags) |
| `capabilities.fan_indexes` | The printer-wide fans `print.set_fan` sets, `2` and `3`; `[]` for neither | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.topology.tools[].part_fan` | `true` for a tool with its own part-cooling fan, `false` for one without | SHOULD | [Topology](06-filament.md#topology) |
| `capabilities.airduct` | `modes[]` with each mode's `id`, `ctrl` and `off` fan ids, and `cooling_filter`, from a Printer that runs its fans in airflow modes | MUST, with airflow modes | [`print.set_airduct`](05-commands.md#printset_airduct) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Chamber target temperature | `support_chamber_temp_edit` `true` or `{min, max}` (manifest; status with `support_chamber_temp_edit_range`) | `print.set_ctt` `{ctt_val}` | `ctt` |
| Part-cooling fan | `part_fan` of the current tool not `false` (manifest) | `print.set_fan` `fan_index` `1` | `fan_gear` bits 0–7, or `cooling_fan_speed` |
| Auxiliary and chamber fans | `capabilities.fan_indexes` with `2` or `3` (manifest); without it, `support_aux_fan`, `support_chamber_fan` `true` (manifest) | `print.set_fan` `fan_index` `2`, `3` | `fan_gear` bits 8–15 and 16–23, or `big_fan1_speed`, `big_fan2_speed` |
| Airflow modes and the cooling filter | `capabilities.airduct` (manifest); the filter switch with `cooling_filter` `true`; a mode change while no job is in progress (status `gcode_state`) | `print.set_airduct`, and `print.set_fan` for each fan the current mode's `ctrl` lists | `device.airduct` |
| Skip the chamber-air purification | `print.close_air_filt` listed (manifest), while `stg_cur` is `66` (status) | `print.close_air_filt` | `stg_cur` |
| Step-loss recovery | `support_auto_recovery_step_loss` `true` (manifest or status) | `print.print_option` `{auto_recovery, option}` | `print_options.auto_recovery` |
| Prompt sound | `support_prompt_sound` `true` (manifest or status) | `print.print_option` `{sound_enable}` | `print_options.sound_enable` |
| Tangle detection | `support_filament_tangle_detect` `true` (manifest or status) | `print.print_option` `{filament_tangle_detect}` | `print_options.filament_tangle_detect` |
| Auto-refill | `support_filament_backup` `true` (manifest or status) | `print.print_option` `{auto_switch_filament}` | `print_options.auto_switch_filament` |
| Print cache | `support_save_remote_print_file_to_storage` `true` (status only) | `system.print_cache_set` `{config}` | none: the value it last sent |
| Calibration steps, while the Printer is not printing | bit 0 `support_ai_monitoring` and `support_lidar_calibration`; bit 1 `support_bed_leveling` non-zero; bit 2 always; bit 3 `support_motor_noise_cali` (manifest or status); bits 4–6 `support_nozzle_offset_calibration`, `support_high_tempbed_calibration`, `support_clump_position_calibration` (status) | `print.calibration` `{option}` | `gcode_file` containing `auto_cali_for_user`, `stg`, `stg_cur` |
| Pressure-advance results | `cali_version` ≥ 0 (status) | `print.extrusion_cali_get`, also on each change of `cali_version`; `print.extrusion_cali_set`; `print.extrusion_cali_del` | `cali_version` |
| Nozzle refresh | `support_refresh_nozzle` `true` (manifest or status) | `print.refresh_nozzle` | — |
| Firmware update | `upgrade_state.new_version_state` `1`, no `dis_state`, a `status` neither in progress nor finished (status) | `upgrade.upgrade_confirm` `{src_id: 1}` | `upgrade_state.status`, `progress`; then `info.get_version` |
| Mandatory update | `upgrade_state.force_upgrade` `true` (status) | `upgrade.upgrade_confirm` | `upgrade_state.status`, `progress` |
| Firmware consistency | `upgrade_state.consistency_request` `true` (status) | `upgrade.consistency_confirm` | `upgrade_state.status`, `progress` |

`print_options` reports the state of the print-option switches ([Homed axes and print options](04-status-reporting.md#homed-axes-and-print-options)); the print cache has no status field. While `upgrade_state.status` is an in-progress value, the Printer SHOULD refuse a print start with `-19` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)). [Capability flags](04-status-reporting.md#capability-flags) defines every flag.

**Check it**

1. Pause, resume and stop a print (from a Slicer, or by publishing the commands): each reply precedes its status report, and `gcode_state` goes `PAUSE`, `RUNNING`, then `FAILED` with `print_error` `0x0300400C` (50348044), the cancel code.
2. Add `{"print":{"command":"pause","sequence_id":"20101"}}` to the requests of the [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint) probe script and run it on an idle printer: the reply is `result` `-19`, and the first pause of the next print still works.
3. Send `print.home`, `print.xyz_ctrl`, `print.set_bed_temp`, `print.set_nozzle_temp` and `print.print_speed`: every reply is `result` `0`, and `home_state`, `homed_axes`, the targets, `spd_lvl` and `spd_mag` follow in status.
4. Publish `system.ledctrl` for `chamber_light` and then `chamber_light2`, as a Slicer does for one lamp toggle: a node with a light is acked, a node without one answers `-19`, and `lights_report` follows.
5. Publish a command outside the levels, such as `print.back_to_center`: the reply is `-19` `"unsupported command"`.
6. With airflow modes, switch the cooling filter on and change the mode with `print.set_airduct`, and skip a purification with `print.close_air_filt`: compare the replies and `device.airduct` and `stg_cur` with `golden/12_chamber_drying_camera`.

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
| `print.gcode_file` `{param}` | The named file in `gcodes` started (plate 1 of a `.gcode.3mf`), then the reply; refused with `-19` while `PREPARE`, `RUNNING`, `PAUSE` or `SLICING`, or for a missing or unsafe file; `-4` when the outcome is ambiguous | MUST | [Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file) |
| Every client path, in a file command or a byte transfer | Confined to its root, every write to the `gcodes` root; names the firmware cannot quote safely refused | MUST | [The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) |
| A `sequence_id` of any number of digits | Read and echoed like any other | MUST | [`sequence_id`](03-message-envelope.md#sequence_id) |
| `files.list` `{root, path}`, from `gcodes` or `timelapse` | `root`, `path`, one level of `entries` and `truncated`, the whole reply within 56 KiB serialized; in `timelapse`, the videos without their pictures | MUST | [Listing a directory](07-files-and-print-jobs.md#listing-a-directory) |
| `files.metadata` `{root, path}`, from `gcodes` or `timelapse` | `path`, `size`, `modified`, and `estimated_time`, `filament_weight_total` when known | MUST | [File metadata](07-files-and-print-jobs.md#file-metadata) |
| `GET /files/download?root&path`, from `gcodes` or `timelapse` | The bytes, `200`, or `206` for a range, with an `ETag`; `Range` and `If-Range` honoured; `416` for a range outside the file, `404` for an unknown file | MUST | [Downloading a file](07-files-and-print-jobs.md#downloading-a-file) |
| The same with `part=thumbnail` | `200` with PNG or JPEG (a QOI image converted to PNG, MUST), `204` without a picture | MUST | [Downloading a file](07-files-and-print-jobs.md#downloading-a-file) |
| `files.delete` `{root, path}` | One regular file in `gcodes` deleted; the reply echoes `path` | MUST | [Deleting and moving files](07-files-and-print-jobs.md#deleting-and-moving-files) |
| `files.delete` `{root: "timelapse", path}`, from a Printer with timelapse videos | The video and its picture deleted; `-19` for a picture's path and for the video being recorded | MUST | [Timelapse](07-files-and-print-jobs.md#timelapse) |
| `files.move` `{root, path, to}`, `files.mkdir` and `files.rmdir` `{root, path}` | The reply echoes `path`, and `to` for a move; `-19` `"unsupported command"` from a Printer without the command | MAY | [Deleting and moving files](07-files-and-print-jobs.md#deleting-and-moving-files) |
| A file command that fails | A negative `result`, with the code and `reason` its section gives | MUST | [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers) |
| `info.get_print_history` `{limit}`, from a Printer that lists it | `stats`, the newest jobs first and `truncated`, from all the history the Printer keeps, within 48 KiB | MAY; MUST when listed | [`info.get_print_history`](05-commands.md#infoget_print_history) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `sdcard`, in every full snapshot and in a diff when it changes | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| `support_send_to_sd` `true`, in status or in the manifest flags | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| The started job, promptly, through to `FINISH` or `FAILED`: `gcode_state`, `subtask_name`, `mc_percent`, `mc_remaining_time` | string, integer | MUST | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `gcode_file` as the path, relative to the `gcodes` root, of the file the job started from, not a staging copy; `subtask_name` as that file's name | string | SHOULD | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `layer_num`, `total_layer_num` | integer | optional | [Job and progress](04-status-reporting.md#job-and-progress) |
| `gcode_file_prepare_percent`, with `PREPARE` | string, never a number (MUST NOT) | optional | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `thumbnail_url`, without credentials (MUST NOT carry them) | string | optional | [Job and progress](04-status-reporting.md#job-and-progress) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_commands` | `print.gcode_file`, `files.space`, `files.list`, `files.metadata`, `files.delete`, and each of `files.move`, `files.mkdir`, `files.rmdir` and `info.get_print_history` the Printer accepts | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags.support_send_to_sd` | `true`, or the same in status | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Job thumbnail | `thumbnail_url` (status), for a local job | — (a plain `GET` of the URL) | `thumbnail_url` |
| Preparation progress | `gcode_state` `PREPARE` (status) | — | `gcode_file_prepare_percent` |
| Print history | `info.get_print_history` listed in `supported_commands` (manifest) | `info.get_print_history` `{limit}` | — (reply data) |

**Check it**

1. Publish `{"files":{"command":"space","sequence_id":"20110"}}`: the reply carries `free_bytes`. Then browse with `files.list`, `files.metadata` and `files.delete` and compare the replies with `golden/11_file_commands` ([What each trace covers](13-conformance.md#what-each-trace-covers)).
2. `curl -i -H 'X-Api-Key: <access-code>' 'http://192.0.2.10:8280/files/download?root=gcodes&path=Cube.gcode&part=thumbnail'` returns `200` with `image/png`, and `204` for a file without a picture. Without `part` it returns the file, with `-H 'Range: bytes=0-99'` a `206` with the first 100 bytes, and without the `X-Api-Key` header `401`.
3. Publish `print.gcode_file` for a missing file, and again while a print runs: both replies are `-19` and nothing starts.
4. Capture a print with pause, resume and stop and compare it with `golden/02_print_lifecycle_pause_resume_cancel` ([step 2](13-conformance.md#step-2-capture-real-traffic)).

## Level 5: Multi-material

A Slicer reads the external spool and the box slots, edits, loads and unloads slots, and maps a job's filaments to slots.

**Listen on**

Nothing beyond levels 2 and 4.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.ams_filament_setting` `{ams_id, slot_id, tray_type, tray_info_idx, tray_color, nozzle_temp_min, nozzle_temp_max, setting_id}`, with `filament_slots` advertised | The slot addressed by `ams_id`/`slot_id` (`tray_id` ignored), the record persisted, a reply (SHOULD) carrying the complete slot as stored, then the new status; a failure reply without slot fields | MUST | [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) |
| `print.gcode_file` with `filament_mapping` `[{filament_index, ams_id, slot_id, extruder_id}]`, with `filament_mapping` advertised | Every entry validated, each slot checked against its `extruder_id` whenever one is given, the map applied atomically with the start, for that job only, never written to slot records or status | MUST | [Mapping rules](06-filament.md#mapping-rules) |
| A non-empty `filament_mapping` without `filament_mapping` advertised; an address that names no configured slot; an entry whose slot cannot reach its `extruder_id`, or that names no tool for a slot that reaches several; above 15 tools, an entry whose slot cannot reach tool 0 | `-19`, no start | MUST | [Mapping rules](06-filament.md#mapping-rules), [Slot identity](06-filament.md#slot-identity) |
| `print.ams_change_filament` `{ams_id, slot_id, extruder_id, curr_temp, tar_temp}` for a load, with `slot_id` `255` for an unload of the tool `extruder_id`, with `fms` and the command listed | Ack on acceptance, then the tool's `star` and `snow` in `device.extruder`; `-19` for a slot that cannot reach the tool; `target` ignored; `curr_temp` and `tar_temp` hints only, never relied on for safety (MUST NOT) | MUST, if the Printer loads filament | [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) |
| `print.ams_control` `{param}`, `print.ams_user_setting` `{ams_id: -1, …}`, `print.ams_get_rfid` `{ams_id, slot_id}`, `print.auto_stop_ams_dry`, with `fms` and the command listed | Plain ack; `-19`, never `0`, for one the Printer does not support | MUST | [Box control](06-filament.md#box-control-and-maintenance-commands) |
| `print.ams_filament_drying` `{ams_id, mode, filament, temp, duration, rotate_tray, cooling_temp}`, for a unit with `dryer` `true`, with the command listed | Plain ack once the unit started or stopped; `-19` for a unit without a dryer, a `temp` outside its `dry_temp_min` to `dry_temp_max`, a `duration` outside 1 to 24, or a start the unit cannot make; `humidity` and `close_power_conflict` ignored | MUST | [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) |
| `print.ams_change_filament` failing | `-2` and `-4` only with the meanings the error model gives them, with `soft_temp` in the failure reply when the filament would soften | SHOULD | [Error model](03-message-envelope.md#error-model), [print.ams_change_filament](06-filament.md#printams_change_filament--load-or-unload) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| The slot group: `ams` (`ams[]`), one `vir_slot` entry per tool, `structure_hash`, and `filament_state` from a Printer that reports a spool inventory, in every full snapshot, also without a box | object, array, string | MUST | [The slot group](06-filament.md#the-slot-group), [Delivery rules](06-filament.md#delivery-rules) |
| The whole slot group in every diff in which any part of it changes | — | MUST | [The slot group](06-filament.md#the-slot-group) |
| Every filament field in its exact JSON type, the string ids and temperatures included | as tabled | MUST | [Trays](06-filament.md#trays-amsamstray-and-vir_slot), [The `ams` object](06-filament.md#the-ams-object) |
| Every slot as the pair `(ams_id, slot_id)`; external slot of tool *n* `ams_id` 255 − *n*; box `ams_id`s 0 to 239, each kept for its unit's serial; 1 to 64 lanes per unit and at most 64 box slots in all | — | MUST | [Slot identity](06-filament.md#slot-identity), [Units](06-filament.md#units) |
| `tray_info_idx` stored verbatim and reported back unchanged | string | MUST | [Filament identity](06-filament.md#filament-identity) |
| The Orca `filament_id`, or an empty id with the correct `tray_type`, for material the Printer learns by itself | string | SHOULD | [Filament identity](06-filament.md#filament-identity) |
| Empty, unknown and unconfigured slots in the defined forms; a configured slot kept listed while it is empty or unknown | — | SHOULD | [Empty, unknown and unconfigured slots](06-filament.md#empty-unknown-and-unconfigured-slots) |
| Each tool's `snow`, `star` and `spre` in `device.extruder`, kept current from the Printer's own load and unload state | integer | MUST, if the Printer loads filament | [Active slot](06-filament.md#active-slot) |
| `ams_status`, `main` `1` from accepting a load or an unload until it ends, with `device.extruder.state` bits 15–19 set for the same time | integer | optional | [Filament change progress](04-status-reporting.md#filament-change-progress) |
| The new slot group promptly after any slot change | — | SHOULD | [Delivery rules](06-filament.md#delivery-rules) |
| `filament_state`, the spool inventory, in every report of the slot group, by a Printer that reports one | object | MUST | [Spool inventory](06-filament.md#spool-inventory-filament_state) |
| `dry_status` of every unit with `dryer` `true`, and `dry_time`, `dry_sub_status`, `dry_setting` and `dry_sf_reason` while they hold anything, in `ams.ams[]`, from a Printer that lists `print.ams_filament_drying` | integer, object, array | MUST | [`print.ams_filament_drying`](06-filament.md#printams_filament_drying--dry-a-unit) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_features.filament_slots`, `.fms`, `.filament_mapping` | booleans, truthful | MUST | [Capability advertisement](06-filament.md#capability-advertisement) |
| `supported_features.filament_slots` | `true` also without a box | SHOULD | [A Printer without a multi-material unit](06-filament.md#a-printer-without-a-multi-material-unit) |
| `supported_commands` | Each `fms` command the Printer accepts, and none it would refuse | MUST | [Capability advertisement](06-filament.md#capability-advertisement) |
| `capabilities.topology.material_units[]` | One entry per unit: `ams_id`, `model`, `lane_count`, `feeds`, `lane_feeds` where lanes go to different tools, `dryer`, `dry_temp_min` and `dry_temp_max` with `dryer` `true`, `rfid`, and `sn` when the hardware has one | MUST | [Units](06-filament.md#units) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Slot editing | `filament_slots` `true` (manifest) | `print.ams_filament_setting` | The slot's tray fields |
| Load and unload | `fms` `true` and `print.ams_change_filament` listed (manifest) | `print.ams_change_filament` | Each tool's `star` and `snow` in `device.extruder` |
| Filament change progress | `ams_status` (status) | — | `ams_status`, and bits 15–19 of `device.extruder.state` |
| Resume, retry or abort a stalled filament change | `fms` `true` and `print.ams_control` listed (manifest) | `print.ams_control` | — |
| RFID and remaining-filament options | `fms` `true` and `print.ams_user_setting` listed (manifest); the remaining-filament option also `support_update_remain` (manifest or status) | `print.ams_user_setting` | `ams.power_on_flag`, `ams.insert_flag`, `ams.calibrate_remain_flag` |
| Re-read a spool tag | `fms` `true` and `print.ams_get_rfid` listed (manifest) | `print.ams_get_rfid` | The slot's tray fields and `rfid_state` |
| Stop drying | `fms` `true` and `print.auto_stop_ams_dry` listed (manifest) | `print.auto_stop_ams_dry` | — |
| Dry a unit | `print.ams_filament_drying` listed and the unit's `dryer` `true` (manifest); a start while `dry_status` is `0` or `3` and `dry_sf_reason` holds no reason but `6` (status) | `print.ams_filament_drying` | `dry_status`, `dry_sub_status`, `dry_setting`, `dry_time`, `dry_sf_reason` |
| Slot mapping for a print | `filament_mapping` `true` (manifest) and at least one box in `ams.ams[]` (status) | `print.gcode_file` with `filament_mapping` | — (the map is never reported) |

**Check it**

1. Write a slot with `print.ams_filament_setting`: the ack, then a status report with the new record; the record survives a restart of the Printer.
2. Load and unload with `print.ams_change_filament`: the tool's `star` in `device.extruder` names the slot being loaded, then its `snow` equals it, and after the unload `snow` names no slot.
3. Start a print with `print.gcode_file` and a two-entry `filament_mapping`: the job feeds from the mapped slots, and no status report carries the map.
4. Publish a mapped `print.gcode_file` naming an unconfigured slot: `-19`, and nothing starts.
5. Compare captured traffic with `golden/03_filament_change`, `golden/06_filament_slots`, `golden/07_filament_mapping`, `golden/12_chamber_drying_camera` and `negative/06_filament_mapping_errors` ([What each trace covers](13-conformance.md#what-each-trace-covers)).

## Level 6: Camera

A Slicer plays the Printer's camera on the LAN and changes the camera and AI-detection settings the Printer reports.

**Listen on**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| The stream URLs advertised in `ipcam.stream_mode` | HTTP MJPEG or snapshots, or RTSP, on any port, without authentication | MUST | [LAN playback](08-camera.md#lan-playback) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET` of an `http` stream URL | A continuous `multipart/x-mixed-replace` MJPEG stream at least 320 px wide, never stalling for more than 5 s | MUST | [LAN playback](08-camera.md#lan-playback) |
| `GET` of an `http_snapshot` URL with `_orca_frame=<epoch-ms>` appended, every 200 ms | One fresh, complete image per request | MUST | [LAN playback](08-camera.md#lan-playback) |
| `camera.ipcam_record_set`, `camera.ipcam_timelapse`, `camera.ipcam_cap_pic_set` `{control}`, `camera.ipcam_resolution_set` `{resolution}`, for a setting the camera has | Plain ack, then the new value in `ipcam` | SHOULD | [Camera control commands](08-camera.md#camera-control-commands) |
| The same, for a setting the camera does not have | `-19` `"unsupported command"` | MUST | [Camera control commands](08-camera.md#camera-control-commands) |
| `xcam.xcam_control_set` `{module_name, control, enable, print_halt, halt_print_sensitivity}`, with AI detection | Plain ack, then the module state in `xcam` under its module name | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `camera.ipcam_get_media_info` `{sub_command: "is_timelapse_storage_enough", total_layer}`, from a Printer that lists it | `is_enough` and `file_count`, from the storage as it is now; the reply does not echo `sub_command` | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |
| `camera.ipcam_delete_oldest_timelapse` `{total_layer}`, from a Printer that lists it | The oldest videos deleted until a video of `total_layer` layers fits, none when it fits already or cannot fit at all (`-19`), then the reply; `"running": true` MAY come first when the deletions outlast the reply time | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |
| `xcam.buildplate_marker_detector` in every `xcam`, from a Printer with that detector | boolean | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `ipcam.stream_mode`, best first with a playable entry at the top, in every full snapshot while a stream is available; `[]` in a diff to withdraw it | array of `{mode, url}` | MUST | [`stream_mode` entries](08-camera.md#stream_mode-entries), [How the Slicer reads it](08-camera.md#how-the-slicer-reads-it) |
| A `stream_mode` URL with credentials, a loopback or unspecified host, or no host; credentials in `rtsp_url` | — | MUST NOT | [`stream_mode` entries](08-camera.md#stream_mode-entries) |
| A URL the Printer only inferred, probed before it is advertised | — | SHOULD | [`stream_mode` entries](08-camera.md#stream_mode-entries) |
| `ipcam.resolution`, `resolution_supported`, `ipcam_record`, `timelapse`, `ipcam_dev`, kept at the actual values | strings, array of string | SHOULD | [Camera control commands](08-camera.md#camera-control-commands) |
| `ipcam.flip_horizontal`, `flip_vertical`, `rotation`, defaults included, in every report that carries `ipcam` while the camera is enabled; the frames sent unturned | boolean, boolean, integer | SHOULD | [Camera orientation](08-camera.md#camera-orientation) |
| `xcam`: `printing_monitor`, `first_layer_inspector`, `buildplate_marker_detector`, `halt_print_sensitivity`, with AI detection | booleans, string | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `xcam.cfg` | integer | SHOULD NOT | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |
| `ipcam.cap_pic`, only from a Printer that takes print snapshots | string | optional | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status) |
| `device.cam.tl_free_kb`, `tl_total_kb`, in every full snapshot and in a diff when either changes, from a Printer that lists the timelapse storage commands | integer | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |
| Every `ipcam` and `xcam` field reported, with exactly the JSON type its table gives | — | MUST | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status), [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_1080dpi`, `support_timelapse`, `support_ai_monitoring`, `support_first_layer_inspect`, `support_build_plate_marker_detect` | `true` only for a feature the Printer implements | optional | [Capability flags](04-status-reporting.md#capability-flags) |
| `supported_features.camera` | boolean; no client gates on it | optional | [Other camera signals](08-camera.md#other-camera-signals) |
| `supported_commands` | `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse` together, or neither | MUST | [Timelapse storage](08-camera.md#timelapse-storage) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Live view | `ipcam.stream_mode` with a recognised entry (status, full snapshot) | — (the Slicer opens the first recognised URL) | `ipcam.stream_mode` |
| Recording | `ipcam.ipcam_dev` `"1"` or absent, and `sdcard` `true` (status) | `camera.ipcam_record_set` | `ipcam.ipcam_record` |
| Resolution | `support_1080dpi` `true` (manifest or status) and more than one `ipcam.resolution_supported` value (status) | `camera.ipcam_resolution_set` | `ipcam.resolution` |
| Timelapse | `support_timelapse` `true` (manifest or status) | — (the Slicer sends no `camera.ipcam_timelapse`) | `ipcam.timelapse` |
| Print snapshots | `ipcam.cap_pic` present (status) | `camera.ipcam_cap_pic_set` | `ipcam.cap_pic` |
| Timelapse storage check before a print | `camera.ipcam_get_media_info` and `camera.ipcam_delete_oldest_timelapse` listed (manifest), while `ipcam.timelapse` is `"enable"` (status) | `camera.ipcam_get_media_info`, then `camera.ipcam_delete_oldest_timelapse` on the user's yes | `device.cam.tl_free_kb`, `tl_total_kb` |
| AI monitoring | `support_ai_monitoring` `true` (manifest or status) | `xcam.xcam_control_set` `printing_monitor` | `xcam.printing_monitor` |
| First-layer inspection | `support_first_layer_inspect` `true` (manifest or status) | `xcam.xcam_control_set` `first_layer_inspector` | `xcam.first_layer_inspector` |
| Build-plate marker detection | `support_build_plate_marker_detect` `true` (manifest or status), or `xcam.buildplate_marker_detector` present (status) | `xcam.xcam_control_set` `buildplate_marker_detector` | `xcam.buildplate_marker_detector` |

**Check it**

1. In a captured full snapshot, the `stream_mode` URLs carry a routable address and no credentials.
2. Fetch the snapshot URL twice with `curl`, once with `&_orca_frame=1` appended: two fresh images.
3. Compare a print snapshot switch and a timelapse storage check with `golden/12_chamber_drying_camera` ([What each trace covers](13-conformance.md#what-each-trace-covers)).

## The minimal conforming Printer

The [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) of chapter 4 (its idle full snapshot, `info.get_version` reply and capability manifest) is exactly levels 1 to 4 of this guide for a single-tool printer. Its manifest lists the level 2 to 4 commands such a printer accepts and leaves out the level-3 commands for hardware it does not have, which it answers `-19`. [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) and [Validating an implementation](13-conformance.md#validating-an-implementation) say how to check it.
