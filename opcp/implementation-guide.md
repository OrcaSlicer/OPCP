# Implementation guide

Part of the [Orca Printing Communication Protocol](README.md) specification.

This is the build sheet. It lists, level by level, everything a Printer listens on or dials, answers, reports and declares, and the optional features with the wire signal that makes a client offer each one. Each line carries its requirement keyword and a link to the section that specifies it; *optional* marks a field or message that the owner chapter lists as not required. The chapters are the authority for the detail, and this guide for what belongs to which level. A level builds on the levels before it ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Level 1: Visible

A Slicer on the LAN finds the Printer by discovery and can add it by address.

**Listen on / dial**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| SSDP search, group `239.255.255.250` joined on the LAN interface | UDP 1900, IPv4 | MUST | [SSDP search](01-discovery.md#ssdp-search) |
| Device description at the `LOCATION` URL | HTTP, the port `LOCATION` names (8280 when it names none) | MUST serve; SHOULD be on 8280 | [Device description](01-discovery.md#device-description-slicer--printer-http), [Ports and the LAN connection](01-discovery.md#ports-and-the-lan-connection) |
| Identity page `GET /` | HTTP, the port the user types (8280 when none is typed) | MUST, to be added by address; SHOULD be on 8280 | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `M-SEARCH` with `ST: urn:schemas-upnp-org:device:Basic:1` | One unicast `HTTP/1.1 200 OK` to the request's source address and port, from an address that serves the HTTP endpoints, with `USN: uuid:<device_id>::urn:schemas-upnp-org:device:Basic:1` and `LOCATION`, at most 4096 bytes | MUST | [Search response](01-discovery.md#search-response-printer--slicer), [Network scope](01-discovery.md#network-scope) |
| The same | Sent within 2 s (`MX`); `LOCATION` with an explicit port; no `SERVER` header | SHOULD | [Search response](01-discovery.md#search-response-printer--slicer) |
| `GET /upnp/device.xml` (the `LOCATION` path), unauthenticated | `200` with a UPnP description whose un-prefixed `root/device/UDN` is `uuid:<device_id>` | MUST | [Device description](01-discovery.md#device-description-slicer--printer-http) |
| The same | `friendlyName` and `modelNumber`; the answer within a few hundred milliseconds | SHOULD | [Device description](01-discovery.md#device-description-slicer--printer-http) |
| `GET /`, unauthenticated | `200` `text/plain` with a single-line `device_id=<device_id>`, and no other key ending in that text before it | MUST | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |
| The same | `device_name=` and `model_id=` lines | SHOULD | [Manual add by IP address](01-discovery.md#manual-add-by-ip-address) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `NOTIFY` `ssdp:alive` announcements | UDP multicast 1900 | MAY (the Slicer ignores them) | [Announcements](01-discovery.md#announcements-optional) |
| mDNS / DNS-SD services | UDP `224.0.0.251:5353` | MAY (the Slicer ignores them) | [mDNS / DNS-SD](01-discovery.md#mdns--dns-sd-advertisements-optional) |

**Declare**

Level 1 has no capability manifest; the Printer declares its identity in discovery.

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `device_id`, in `UDN`, `USN`, `device_id=` and the MQTT topics | Generated once, never changed, identical everywhere; no `/`, `+` or `#`; at most 82 bytes | MUST | [Device identity](01-discovery.md#device-identity) |
| The same | A lowercase DNS label, 1–63 characters of `[a-z0-9-]`; not beginning with another vendor's serial-number prefix (beginning with a letter avoids it) | SHOULD | [Device identity](01-discovery.md#device-identity), [Errors](04-status-reporting.md#errors) |
| `model_id`, in `modelNumber` and `model_id=` | The `model_id` of the printer's OrcaSlicer system profile | SHOULD; MUST for prints to be sent from that profile (level 4) | [Device identity](01-discovery.md#device-identity) |
| `device_name`, in `friendlyName` and `device_name=` | The owner's name for the printer | optional | [Device identity](01-discovery.md#device-identity) |

**Optional at this level**

None.

**Check it**

1. `curl -s http://192.0.2.10:8280/upnp/device.xml` returns `200` with `<UDN>uuid:printer-0a1b2c3d4e</UDN>`.
2. `curl -s http://192.0.2.10:8280/` returns the `device_id=`, `device_name=` and `model_id=` lines.

## Level 2: Connected

A Slicer connects with the access code, receives live state, temperatures and progress, and keeps the Printer connected while it idles.

**Listen on / dial**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| LAN session `GET /mqtt`: WebSocket, then MQTT 3.1.1 | Plain `ws://`, TCP 8280 | MUST | [Addressing](02-lan-connection.md#addressing), [TLS](02-lan-connection.md#tls) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET /mqtt` upgrade with `Sec-WebSocket-Protocol: mqtt` | `101` with `Sec-WebSocket-Protocol: mqtt` exactly; binary messages carrying the MQTT byte stream | MUST | [WebSocket upgrade](02-lan-connection.md#websocket-upgrade) |
| MQTT `CONNECT`: level 4, clean session, keep-alive 60, no Will, client id up to 106 characters, user `orcasonar`, password = the access code (8 to 12 ASCII letters and digits) | `CONNACK` `20 02 00 00` as the first four bytes of the first WebSocket message, within 10 s of the TCP connect; a wrong code refused at `CONNECT`; an existing session with the same client id closed and the new one kept | MUST | [MQTT CONNECT](02-lan-connection.md#mqtt-connect), [LAN authentication](02-lan-connection.md#lan-authentication-and-the-access-code) |
| The same, with a wrong code, user name or a missing password | `CONNACK` return code `5`, never `4`; the code compared exactly | SHOULD | [CONNACK](02-lan-connection.md#connack) |
| `SUBSCRIBE device/{device_id}/report` | `SUBACK` `0x00` or `0x01` | MUST | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| QoS 0 `PUBLISH` on `device/{device_id}/request`, including a burst of requests, some of them repeats, right after the `SUBACK` | Each request answered on its own merits | MUST | [Handshake](02-lan-connection.md#handshake) |
| `PINGREQ` | `PINGRESP`; a session that sends nothing for 90 s is closed (SHOULD) | MUST | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| `pushing.hibernate`, `pushing.awake` | `errno 2147500034`, optionally with `reason` `"unsupported command"`, without involving the firmware; the stream keeps flowing | MUST | [`pushing.hibernate` / `pushing.awake`](05-commands.md#pushinghibernate--pushingawake) |
| `pushing.pushall` | A full `print.push_status` (`msg` `0`) with the Printer's own `sequence_id`, never from a cache, within a few seconds (SHOULD) | MUST | [`pushing.pushall`](04-status-reporting.md#pushingpushall) |
| `info.get_version` | `module[]` with at least one entry, the main firmware as `ota`, a non-empty `sw_ver` on every entry | MUST | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| The same | An `sn` on every module other than `ota` and `xm` | SHOULD | [Version reporting](04-status-reporting.md#version-reporting-infoget_version) |
| `info.get_capabilities` | The capability manifest (**Declare** below), never from a cache | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| Every accepted request | Exactly one reply on the report topic with the namespace, `command` and `sequence_id` unchanged, `result`, `errno` and an optional `reason` (no absolute host path when present); request parameters not echoed (SHOULD NOT), except the fields a command's reply defines, such as the stored slot in a `print.ams_filament_setting` reply | MUST | [Reply fields](03-message-envelope.md#reply-fields) |
| A failure | `result` `"fail"`, nonzero unsigned 32-bit `errno` selected from the [error catalogue](14-error-identifiers.md#catalogue), with an optional `reason` retained | MUST | [Error identifiers](14-error-identifiers.md) |
| An unknown command in a known namespace; an inbound `print.push_status` | `2147500034` (optional `reason` `"unsupported command"`); `2147500034` (optional `reason` `"push_status is outbound-only"`) | MUST | [Malformed requests](03-message-envelope.md#malformed-requests) |
| A message without one known namespace, `command` or `sequence_id`; a `sequence_id` that is not a digit string | Dropped; `2147500036` (optional `reason` `"sequence_id must be numeric string"`) | SHOULD | [Malformed requests](03-message-envelope.md#malformed-requests) |
| A repeated `sequence_id` | Executed again; an exact repeat of an Action or Job-start command MAY be replayed on the same LAN session within a few seconds, never more than 10 s after the first | MUST | [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency) |
| An abrupt close | A normal end of session; nothing carried into the next one | MUST | [Disconnect](02-lan-connection.md#disconnect), [Reconnection and backoff](02-lan-connection.md#reconnection-and-backoff) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `print.push_status` full snapshot, `msg` `0`: the first report after start-up, after a reset of the state source and after a lost diff | object | MUST | [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) |
| Diffs, `msg` `1`: absolute values, arrays complete, a value cleared by sending it empty | object | MUST | [Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs) |
| `result` in a report | — | MUST NOT | [`print.push_status`](04-status-reporting.md#printpush_status) |
| `sequence_id` of a report of state: Printer band `30000`–`999999999`, normally one value per report from one counter on both legs. Of the idle keep-alive: none | string of digits | SHOULD; MUST NOT be in `2000000000`–`2899999999` | [`sequence_id`](03-message-envelope.md#sequence_id) |
| Reports and replies delivered to the Slicer at QoS 0; at QoS 1, delivery that continues without PUBACKs (MUST) | — | SHOULD | [Topics and QoS](02-lan-connection.md#topics-and-qos) |
| A message on the report topic at least every 10 s, whether or not anything changed; a diff with only `command` and `msg` (and optionally `t_utc`), with no `sequence_id`, will do | — | SHOULD | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |
| A `gcode_state` change at once, other changes within a few seconds | — | SHOULD | [Cadence and liveness](04-status-reporting.md#cadence-and-liveness) |
| `gcode_state`, in every full snapshot: `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED`, `SLICING`; a cancel `FAILED` with `print_error` `0`, a fault `FAILED` with a non-zero one | string | MUST | [Print state machine](04-status-reporting.md#print-state-machine) |
| `mc_percent`, `mc_remaining_time` (minutes), `print_error`, in every full snapshot | integer | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `subtask_name`, while a job is loaded | string | MUST | [Required fields](04-status-reporting.md#required-fields) |
| `nozzle_temper`, `nozzle_target_temper`, `bed_temper`, `bed_target_temper`, in every full snapshot | number | MUST | [Temperatures](04-status-reporting.md#temperatures) |
| `cfg`, `fun`, `aux`, `stat`, `device`, `home_flag`, `job_id`, Cloud task ids, `net` | — | SHOULD NOT | [Field registry](04-status-reporting.md#field-registry) |
| A multi-tool Printer reported as a single tool | — | SHOULD | [Temperatures](04-status-reporting.md#temperatures) |
| `wifi_signal` (`"-52dBm"`) | string | optional | [Connectivity](04-status-reporting.md#connectivity) |
| `{"event":{"event":"client.disconnected"}}` before an orderly shutdown | event | SHOULD | [Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `protocol_version`, `schema_version` | `"1.1.0"` | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `profile` | `vendor_backend` or `bridge_adapter`, by how the Printer is built | MUST | [The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level) |
| `conformance_level` | `Core` once the manifest meets its profile's Core minimum, otherwise `Extended` or `Optional` | MUST | [The manifest's `profile` and `conformance_level`](13-conformance.md#the-manifests-profile-and-conformance_level) |
| `supported_commands` | Only commands the Printer accepts; every one of them (SHOULD), apart from the Cloud-gated ones [chapter 5](05-commands.md#what-a-printer-must-do) names | MUST | [`info.get_capabilities`](05-commands.md#infoget_capabilities) |
| `required_status_fields` | Array of field names | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `supported_features.lan`, `.cloud`, `.diff_updates` | booleans; `diff_updates` `true` | MUST | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `bridge_requirements` | Six booleans, all `true` | MUST, for `bridge_adapter` at `Core` | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags` | `null` or no key for an unknown flag, never `false` (MUST NOT); the same values as in `push_status` | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags.support_mqtt_alive` | `true` when the Printer publishes at least every 10 s, on the LAN and on the Cloud leg while awake | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |
| `capabilities.topology` with `tools[].nozzle.diameter_mm` and `structure_hash` | object | optional | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| The whole manifest validates against the manifest schema | — | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| The signed-in Slicer's silence probe, which the signal turns off | `support_mqtt_alive` `true` (manifest or status) | No more `pushing.start` after 20 s of silence | — |
| Nozzle diameter | `capabilities.topology.tools[].nozzle.diameter_mm` (manifest) | — | `nozzle_diameter` and `nozzle_type`, which take precedence when both are reported |

**Check it**

1. Run the `/mqtt` probe script of [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint): it prints `ok` for the full snapshot, `info.get_version` and `info.get_capabilities`, and a longest silence of at most 10 s.
2. Validate the manifest and a captured full snapshot with the script of [step 1](13-conformance.md#step-1-validate-the-manifest-and-your-messages).
3. Every row of [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) holds, and no `info.get_version` request repeats 2 s apart.

## Level 3: Controllable

Pause, resume and stop work, and the temperature, motion, fan, speed, light and error-dialog commands act on the Printer.

**Listen on / dial**

Nothing beyond level 2: every command arrives on the LAN session.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.pause`, `print.resume`, `print.stop` | Plain ack once the firmware acted, then the status (`PAUSE`, `RUNNING`, `FAILED`); `2281717760` when it refuses, with an optional `reason` carrying the firmware's text | MUST | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| The same with nothing to act on | No change to the job or the state (MUST); `fail` `2147500037`, with an optional `reason` | SHOULD | [Job control](07-files-and-print-jobs.md#job-control-pause-resume-stop) |
| `print.set_bed_temp` `{temp}`, `print.set_nozzle_temp` `{target_temp, extruder_index}` | Plain ack | MUST | [`print.set_bed_temp`](05-commands.md#printset_bed_temp), [`print.set_nozzle_temp`](05-commands.md#printset_nozzle_temp) |
| `print.xyz_ctrl` `{axis, dir, distance}` | Plain ack; `2147500036` for an invalid value, `2147500037` while printing | MUST | [`print.xyz_ctrl`](05-commands.md#printxyz_ctrl) |
| `print.gcode_line` `{param}`: `G28\n`, `G28 X\n`, `G29\n`, `G90\n`, `M106 P1\|P2\|P3 S0–255` | Reply once the firmware finished the script | MUST | [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.pause`, `print.resume`, `print.stop` or `print.gcode_line` that the firmware has not finished within 10 s | Ack with `"running": true` and a `reason`; never a failure while the command keeps running | MUST | [Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts) |
| The same, `M106 P<n>` | `P1` part, `P2` auxiliary, `P3` chamber fan, unless the status uses the bit-field status form; `2147500036` for a fan the Printer does not report, never handed to a firmware `M106` that ignores `P` | SHOULD | [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.set_fan` `{fan_index, speed}`, to a Printer whose status uses the bit-field status form | `fan_index` `1` part, `2` auxiliary, `3` chamber fan, `speed` in percent; plain ack, `2147500036` for a fan the Printer does not report | SHOULD | [`print.set_fan`](05-commands.md#printset_fan) |
| `print.gcode_line` containing `M112` | Emergency stop ahead of queued work and of the rest of the script, past any command rate limit | SHOULD | [`print.gcode_line`](05-commands.md#printgcode_line) |
| `print.print_speed` `{param}`: `"1"` to `"4"` | Plain ack | MUST | [`print.print_speed`](05-commands.md#printprint_speed) |
| `system.ledctrl` `{led_node, led_mode}`, twice per lamp toggle (`chamber_light`, `chamber_light2`), and from the Cloud once per light in `lights_report`, `toolhead_light` included | Plain ack; `2147500036` for a node without a light, such as `work_light` on a Printer without one; `2147500041` while the Printer cannot yet tell which light is which | MUST | [`system.ledctrl`](05-commands.md#systemledctrl) |
| `system.uiop` `{name, action: "close", source, type, err}`, when the user closes the error dialog | Plain ack | MUST | [`system.uiop`](05-commands.md#systemuiop) |
| `print.clean_print_error`, `print.idle_ignore`, `print.ignore`, `print.buzzer_ctrl`, `print.resume` and `print.stop` with `err` | Plain ack; `print.buzzer_ctrl` `2147500034` without a buzzer. Sent only for a code whose meaning and actions the client knows ([Errors](04-status-reporting.md#errors)) | MUST | [Error dialog](05-commands.md#error-dialog) |
| A gated command whose gate signal the Printer reports (**Optional** below) | Implemented as its entry defines | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do) |
| A level-3 command for hardware the Printer does not have (chamber heater, light, buzzer, calibration routine) | `2147500034`; the command left out of `supported_commands` | MUST | [Summary](05-commands.md#summary) |
| A command outside the levels, or another command OPCP does not define | `2147500034` (optional `reason` `"unsupported command"`) | MUST | [Commands outside the levels](05-commands.md#commands-outside-the-levels) |
| `print.set_ctt` failing | Select `errno` by condition from the [error catalogue](14-error-identifiers.md#catalogue) | SHOULD | [Error identifiers](14-error-identifiers.md) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `spd_mag`, the factor in effect after `print.print_speed` | integer | SHOULD | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `spd_lvl`, `1` to `4` | integer | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `fan_gear`, or `cooling_fan_speed`, `big_fan1_speed`, `big_fan2_speed` on the 0–15 scale | integer; strings | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `lights_report`, with the nodes `chamber_light`, `chamber_light2` and `toolhead_light` in that order, and `[]` once a reported light is gone | array of `{node, mode}` | optional | [Fans, speed and lights](04-status-reporting.md#fans-speed-and-lights) |
| `print_error` kept while the condition lasts, back to `0` when it clears, `0` before the same code is raised again; codes that keep the level in bits 12–15 | integer | SHOULD | [Errors](04-status-reporting.md#errors) |
| `ctt`, `chamber_temper` | number | optional | [Temperatures](04-status-reporting.md#temperatures) |
| `cali_version`, at the top level of `print`, changed with every change of the pressure-advance table | integer | optional | [Fields defined in other chapters](04-status-reporting.md#fields-defined-in-other-chapters) |
| `upgrade_state`: `new_version_state`, `status`, `progress`, `new_ver_list`, `force_upgrade`, `consistency_request` | object; `progress` a string (MUST) | optional | [Firmware update state](04-status-reporting.md#firmware-update-state) |
| `upgrade_state` during a LAN update: no `dis_state`, every failure as `UPGRADE_FAIL`, `online.version` changed when the session survives the update | — | SHOULD | [Firmware and upgrade](05-commands.md#firmware-and-upgrade) |
| `support_*` flags in `push_status`, with the same values as in the manifest | boolean, integer or object | SHOULD | [Capability flags](04-status-reporting.md#capability-flags) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_commands` | Each level-3 command the Printer accepts (SHOULD), and none it would refuse | MUST | [`info.get_capabilities`](05-commands.md#infoget_capabilities) |
| `capabilities.flags.support_*` of the features below | `true` only for a feature the Printer implements, which it then MUST implement; `null` or no key when unknown | MUST | [What a Printer must do](05-commands.md#what-a-printer-must-do), [Capability flags](04-status-reporting.md#capability-flags) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Chamber target temperature | `support_chamber_temp_edit` `true` or `{min, max}` (manifest; status with `support_chamber_temp_edit_range`) | `print.set_ctt` `{ctt_val}` | `ctt` |
| Auxiliary and chamber fans | `support_aux_fan`, `support_chamber_fan` `true` (manifest or status) | `print.gcode_line` `M106 P2`, `M106 P3` | `fan_gear` bits 8–15 and 16–23, or `big_fan1_speed`, `big_fan2_speed` |
| Step-loss recovery | `support_auto_recovery_step_loss` `true` (manifest or status) | `print.print_option` `{auto_recovery, option}` | none: the value it last sent |
| Prompt sound | `support_prompt_sound` `true` (manifest or status) | `print.print_option` `{sound_enable}` | none: the value it last sent |
| Tangle detection | `support_filament_tangle_detect` `true` (manifest or status) | `print.print_option` `{filament_tangle_detect}` | none: the value it last sent |
| Auto-refill | `support_filament_backup` `true` (manifest or status) | `print.print_option` `{auto_switch_filament}` | none: the value it last sent |
| Print cache | `support_save_remote_print_file_to_storage` `true` (status only) | `system.print_cache_set` `{config}` | none: the value it last sent |
| Calibration steps, while the Printer is not printing | bit 0 `support_ai_monitoring` and `support_lidar_calibration`; bit 1 `support_bed_leveling` non-zero; bit 2 always; bit 3 `support_motor_noise_cali` (manifest or status); bits 4–6 `support_nozzle_offset_calibration`, `support_high_tempbed_calibration`, `support_clump_position_calibration` (status) | `print.calibration` `{option}` | `gcode_file` containing `auto_cali_for_user`, `stg`, `stg_cur` |
| Pressure-advance results | `cali_version` ≥ 0 (status) | `print.extrusion_cali_get`, also on each change of `cali_version`; `print.extrusion_cali_set`; `print.extrusion_cali_del` | `cali_version` |
| Nozzle refresh | `support_refresh_nozzle` `true` (manifest or status) | `print.refresh_nozzle` | — |
| Firmware update | `upgrade_state.new_version_state` `1`, no `dis_state`, a `status` neither in progress nor finished (status) | `upgrade.upgrade_confirm` `{src_id: 1}` | `upgrade_state.status`, `progress`; then `info.get_version` |
| Mandatory update | `upgrade_state.force_upgrade` `true` (status) | `upgrade.upgrade_confirm` | `upgrade_state.status`, `progress` |
| Firmware consistency | `upgrade_state.consistency_request` `true` (status) | `upgrade.consistency_confirm` | `upgrade_state.status`, `progress` |

No OPCP status field reports the state of the print-option switches ([`print.print_option`](05-commands.md#printprint_option)). While `upgrade_state.status` is an in-progress value, the Printer SHOULD refuse a print start with `2147500037` ([Firmware and upgrade](05-commands.md#firmware-and-upgrade)). [Capability flags](04-status-reporting.md#capability-flags) defines every flag.

**Check it**

1. Pause, resume and stop a print (from a Slicer, or by publishing the commands): each reply precedes its status report, and `gcode_state` goes `PAUSE`, `RUNNING`, then `FAILED` with `print_error` `0`.
2. Add `{"print":{"command":"pause","sequence_id":"20101"}}` to the requests of the [step 3](13-conformance.md#step-3-probe-the-websocket-endpoint) probe script and run it on an idle printer: the reply is `fail` `2147500037`, and the first pause of the next print still works.
3. Send `print.gcode_line` `G28`, `print.xyz_ctrl`, `print.set_bed_temp`, `print.set_nozzle_temp` and `print.print_speed`: every reply is `success`, and the targets, `spd_lvl` and `spd_mag` follow in status.
4. Publish `system.ledctrl` for `chamber_light` and then `chamber_light2`, as a Slicer does for one lamp toggle: a node with a light is acked, a node without one answers `2147500036`, and `lights_report` follows.
5. Publish a command outside the levels, such as `print.back_to_center`: the reply is `2147500034`, optionally with `reason` `"unsupported command"`.

## Level 4: Printable

A Slicer uploads jobs over the LAN and starts them, and lists, previews, prints and deletes the Printer's files.

**Listen on / dial**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| Native free-space check `GET /files/space` and upload `POST /files/upload` | HTTP(S), LAN session port | MUST | [Native LAN upload](07-files-and-print-jobs.md#native-lan-upload) |
| Thumbnails `GET /files/thumbnail` | HTTP, TCP 8280 | SHOULD | [Thumbnails over HTTP](07-files-and-print-jobs.md#thumbnails-over-http-lan) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET /files/space`, with access code | `200` with a JSON body carrying `free_bytes` | MUST | [Native LAN upload](07-files-and-print-jobs.md#native-lan-upload) |
| `POST /files/upload`, one multipart `file`, with access code | The file stored atomically under the part's name, replacing an existing one; `201` after commit; a partial upload discarded | MUST | [Native LAN upload](07-files-and-print-jobs.md#native-lan-upload) |
| The upload of `verify_job.gcode` before a print or send | Accepted like any upload | MUST | [Connectivity check upload](07-files-and-print-jobs.md#connectivity-check-upload) |
| `print.gcode_file` `{param}` | Start the named file in `gcodes` (plate 1 of a `.gcode.3mf`), then reply; refuse invalid or unsafe files and while a job is active. Select errors by condition from the [error catalogue](14-error-identifiers.md#catalogue); check printer state before retrying an unknown start outcome | MUST | [Starting a print](07-files-and-print-jobs.md#starting-a-print-printgcode_file) |
| Every client path | Confined to the `gcodes` root; names the firmware cannot quote safely refused | MUST | [The `gcodes` root](07-files-and-print-jobs.md#the-gcodes-root) |
| A `sequence_id` of any number of digits on the LAN | Read and echoed like any other | MUST | [`sequence_id`](03-message-envelope.md#sequence_id) |
| `files.list` `{root, path}` | One level of `entries`, under 56 KiB, and `truncated`; within 10 s (SHOULD) | MUST | [`files.list`](07-files-and-print-jobs.md#fileslist) |
| `files.metadata` `{path}` | `path`, `size`, `modified`, and `estimated_time`, `filament_weight_total` when known | MUST | [`files.metadata`](07-files-and-print-jobs.md#filesmetadata) |
| `files.delete` `{path}` | One regular file in `gcodes` deleted | MUST | [`files.delete`, `files.move`, `files.mkdir`](07-files-and-print-jobs.md#filesdelete-filesmove-filesmkdir-filesrmdir) |
| `GET /files/thumbnail?root=gcodes&path=…` | `200` with PNG or JPEG (a QOI thumbnail converted to PNG, MUST), `204` without a thumbnail, `404` for an unknown file | SHOULD | [Thumbnails over HTTP](07-files-and-print-jobs.md#thumbnails-over-http-lan) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `sdcard`, in every full snapshot and in a diff when it changes | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| `support_send_to_sd` `true`, in status or in the manifest flags | boolean | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |
| The started job, promptly, through to `FINISH` or `FAILED`: `gcode_state`, `subtask_name`, `gcode_file`, `mc_percent`, `mc_remaining_time` | string, integer | MUST | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `gcode_file` as the path, relative to the `gcodes` root, of the file the job started from, which `files.thumbnails` and `files.metadata` resolve while the job is loaded (MUST); `subtask_name` as that file's name | string | SHOULD | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `layer_num`, `total_layer_num` | integer | optional | [Job and progress](04-status-reporting.md#job-and-progress) |
| `gcode_file_prepare_percent`, with `PREPARE` | string, never a number (MUST NOT) | optional | [Job status](07-files-and-print-jobs.md#job-status-in-printpush_status) |
| `thumbnail_url`, without credentials (MUST NOT carry them) | string | optional | [Job and progress](04-status-reporting.md#job-and-progress) |
| `home_flag` | — | SHOULD NOT, unless its bits 8–9 are correct | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_commands` | `print.gcode_file`, `files.list`, `files.metadata`, `files.delete` | SHOULD | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| `capabilities.flags.support_send_to_sd` | `true`, or the same in status | MUST | [Storage state](07-files-and-print-jobs.md#storage-state-in-printpush_status) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Job thumbnail | `thumbnail_url` (status), for a local job | — (a plain `GET` of the URL) | `thumbnail_url` |
| Preparation progress | `gcode_state` `PREPARE` (status) | — | `gcode_file_prepare_percent` |

**Check it**

1. `curl -s -H 'X-Api-Key: <access-code>' 'http://192.0.2.10:8280/files/space'` returns `{"free_bytes": …}`, and the same request without the header returns `401`.
2. `curl -i 'http://192.0.2.10:8280/files/thumbnail?root=gcodes&path=Cube.gcode'` returns `200` with `image/png`, and `204` for a file without a thumbnail.
3. Publish `print.gcode_file` for a missing file, and again while a print runs: the replies are `2214608897` and `2147500037`, respectively, and nothing starts.
4. Capture a print with pause, resume and stop and compare it with `golden/02_print_lifecycle_pause_resume_cancel` ([step 2](13-conformance.md#step-2-capture-real-traffic)).

## Level 5: Multi-material

A Slicer reads the external spool and the box slots, edits, loads and unloads slots, and maps a job's filaments to slots.

**Listen on / dial**

Nothing beyond levels 2 and 4.

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `print.ams_filament_setting` `{ams_id, slot_id, tray_id, tray_type, tray_info_idx, tray_color, nozzle_temp_min, nozzle_temp_max}`, with `filament_slots` advertised | The slot addressed by `ams_id`/`slot_id` (`tray_id` ignored), the record persisted, a reply (SHOULD) carrying the complete slot as stored, then the new status; a failure reply without slot fields | MUST | [`print.ams_filament_setting`](06-filament.md#printams_filament_setting--write-a-slot-record) |
| `print.gcode_file` with `filament_mapping` `[{filament_index, ams_id, slot_id}]`, with `filament_mapping` advertised | Every entry validated, the map applied atomically with the start, for that job only, never written to slot records or status | MUST | [Mapping rules](06-filament.md#mapping-rules) |
| A non-empty `filament_mapping` without `filament_mapping` advertised; an address that names no configured slot | Select the error by condition from the [catalogue](14-error-identifiers.md#catalogue), no start | MUST | [Mapping rules](06-filament.md#mapping-rules), [Slot identity](06-filament.md#slot-identity) |
| `print.ams_change_filament` `{target, ams_id, slot_id, curr_temp, tar_temp}`, with `fms` and the command listed | Ack on acceptance, then `tray_tar` and `tray_now` in status | MUST, if the Printer loads filament | [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) |
| The same on a multi-tool Printer, for an external spool without `extruder_id` | `2147500035` | SHOULD | [`print.ams_change_filament`](06-filament.md#printams_change_filament--load-or-unload) |
| `print.ams_control` `{param}`, `print.ams_user_setting` `{ams_id: -1, …}`, `print.ams_get_rfid` `{tray_id}` (flat index), `print.auto_stop_ams_dry`, with `fms` and the command listed | Plain ack; `2147500034`, never `success`, for one the Printer does not support | MUST | [Box control](06-filament.md#box-control-and-maintenance-commands) |
| `print.ams_change_filament` failing | Select `errno` by condition from the [error catalogue](14-error-identifiers.md#catalogue) | SHOULD | [Error identifiers](14-error-identifiers.md) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| `ams` (`ams[]`, `ams_exist_bits`, `tray_exist_bits`) and one `vir_slot` entry per tool, in every full snapshot, also without a box | object, array | MUST | [Delivery rules](06-filament.md#delivery-rules) |
| The complete `ams.ams` and `vir_slot` arrays in every diff that changes them | array | MUST | [Delivery rules](06-filament.md#delivery-rules) |
| Every filament field in its exact JSON type, the string ids, temperatures and bitmasks included | as tabled | MUST | [Trays](06-filament.md#trays-amsamstray-and-vir_slot), [The `ams` object](06-filament.md#the-ams-object) |
| External slot of tool *n* `ams_id` 255 − *n*; stable box `ams_id`s, every flat index 30 or below | — | MUST | [Slot identity](06-filament.md#slot-identity), [Box ids and the flat index](06-filament.md#box-ids-and-the-flat-index) |
| `tray_info_idx` stored verbatim and reported back unchanged | string | MUST | [Filament identity](06-filament.md#filament-identity) |
| The Orca `filament_id`, or an empty id with the correct `tray_type`, for material the Printer learns by itself | string | SHOULD | [Filament identity](06-filament.md#filament-identity) |
| Empty, unknown and unconfigured slots in the defined forms; the `tray_exist_bits` bit of a configured slot kept set | — | SHOULD | [Empty, unknown and unconfigured slots](06-filament.md#empty-unknown-and-unconfigured-slots) |
| `ams.tray_now` together with `ams.tray_tar`, both kept current | string | MUST, when `tray_tar` is reported | [Active slot](06-filament.md#active-slot) |
| The new `ams` or `vir_slot` promptly after any slot change | — | SHOULD | [Delivery rules](06-filament.md#delivery-rules) |
| `filament_state`, in `push_status` and in status checkpoints, by a Printer that pairs with a Cloud | object | SHOULD | [Vendor-neutral views](06-filament.md#vendor-neutral-views-optional) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `supported_features.filament_slots`, `.fms`, `.filament_mapping` | booleans, truthful | MUST | [Capability advertisement](06-filament.md#capability-advertisement) |
| `supported_features.project_file_mapping` | `true` when `filament_mapping` on `print.project_file` is honoured | MUST, with level 7 | [Capability advertisement](06-filament.md#capability-advertisement) |
| `supported_features.filament_slots` | `true` also without a box | SHOULD | [A Printer without a multi-material unit](06-filament.md#a-printer-without-a-multi-material-unit) |
| `supported_commands` | Each `fms` command the Printer accepts, and none it would refuse | MUST | [Capability advertisement](06-filament.md#capability-advertisement) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Slot editing | `filament_slots` `true` (manifest) | `print.ams_filament_setting` | The slot's tray fields |
| Load and unload | `fms` `true` and `print.ams_change_filament` listed (manifest) | `print.ams_change_filament` | `ams.tray_tar`, `ams.tray_now` |
| Resume, retry or abort a stalled filament change | `fms` `true` and `print.ams_control` listed (manifest) | `print.ams_control` | — |
| RFID and remaining-filament options | `fms` `true` and `print.ams_user_setting` listed (manifest); the remaining-filament option also `support_update_remain` (manifest or status) | `print.ams_user_setting` | `ams.power_on_flag`, `ams.insert_flag`, `ams.calibrate_remain_flag` |
| Re-read a spool tag | `fms` `true` and `print.ams_get_rfid` listed (manifest) | `print.ams_get_rfid` | The slot's tray fields |
| Stop drying | `fms` `true` and `print.auto_stop_ams_dry` listed (manifest) | `print.auto_stop_ams_dry` | — |
| Slot mapping for a print | `filament_mapping` `true` (manifest) and at least one box in `ams.ams[]` (status) | `print.gcode_file` with `filament_mapping` | — (the map is never reported) |

**Check it**

1. Write a slot with `print.ams_filament_setting`: the ack, then a status report with the new record; the record survives a restart of the Printer.
2. Load and unload with `print.ams_change_filament`: `tray_tar` names the slot being loaded, then `tray_now` equals it.
3. Start a print with `print.gcode_file` and a two-entry `filament_mapping`: the job feeds from the mapped slots, and no status report carries the map.
4. Publish a mapped `print.gcode_file` naming an unconfigured slot: `2231386114`, and nothing starts.
5. Compare captured traffic with `golden/03_filament_change`, `golden/06_filament_slots`, `golden/07_filament_mapping` and `negative/06_filament_mapping_errors` ([What each trace covers](13-conformance.md#what-each-trace-covers)).

## Level 6: Camera

A Slicer plays the Printer's camera on the LAN and changes the camera and AI-detection settings the Printer reports.

**Listen on / dial**

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| The stream URLs advertised in `ipcam.stream_mode` | HTTP MJPEG or snapshots, or RTSP, on any port, without authentication | MUST | [LAN playback](08-camera.md#lan-playback) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `GET` of an `http` stream URL | A continuous `multipart/x-mixed-replace` MJPEG stream at least 320 px wide, never stalling for more than 5 s | MUST | [LAN playback](08-camera.md#lan-playback) |
| `GET` of an `http_snapshot` URL with `_orca_frame=<epoch-ms>` appended, every 200 ms | One fresh, complete image per request | MUST | [LAN playback](08-camera.md#lan-playback) |
| `camera.ipcam_record_set`, `camera.ipcam_timelapse` `{control}`, `camera.ipcam_resolution_set` `{resolution}`, for a setting the camera has | Plain ack, then the new value in `ipcam` | SHOULD | [Camera control commands](08-camera.md#camera-control-commands) |
| The same, for a setting the camera does not have | `2147500034` (optional `reason` `"unsupported command"`) | MUST | [Camera control commands](08-camera.md#camera-control-commands) |
| `xcam.xcam_control_set` `{module_name, control, enable, print_halt, halt_print_sensitivity}`, with AI detection | Plain ack, then the module state under its canonical name in `xcam` | MUST | [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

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
| Every `ipcam` and `xcam` field reported, with exactly the JSON type its table gives | — | MUST | [Advertising the camera in status](08-camera.md#advertising-the-camera-in-status), [Camera AI modules](08-camera.md#camera-ai-modules-xcam) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| `capabilities.flags.support_1080dpi`, `support_timelapse`, `support_ai_monitoring`, `support_first_layer_inspect`, `support_build_plate_marker_detect` | `true` only for a feature the Printer implements | optional | [Capability flags](04-status-reporting.md#capability-flags) |
| `supported_features.camera` | boolean; no client gates on it | optional | [Other camera signals](08-camera.md#other-camera-signals) |

**Optional at this level**

| Feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field the Slicer reads back |
|---|---|---|---|
| Live view | `ipcam.stream_mode` with a recognised entry (status, full snapshot) | — (the Slicer opens the first recognised URL) | `ipcam.stream_mode` |
| Recording | `ipcam.ipcam_dev` `"1"` or absent, and `sdcard` `true` (status) | `camera.ipcam_record_set` | `ipcam.ipcam_record` |
| Resolution | `support_1080dpi` `true` (manifest or status) and more than one `ipcam.resolution_supported` value (status) | `camera.ipcam_resolution_set` | `ipcam.resolution` |
| Timelapse | `support_timelapse` `true` (manifest or status) | — (the Slicer sends no `camera.ipcam_timelapse`) | `ipcam.timelapse` |
| AI monitoring | `support_ai_monitoring` `true` (manifest or status) | `xcam.xcam_control_set` `printing_monitor` | `xcam.printing_monitor` |
| First-layer inspection | `support_first_layer_inspect` `true` (manifest or status) | `xcam.xcam_control_set` `first_layer_inspector` | `xcam.first_layer_inspector` |
| Build-plate marker detection | `support_build_plate_marker_detect` `true` (manifest or status), or `xcam.buildplate_marker_detector` present (status) | `xcam.xcam_control_set` `buildplate_marker_detector` | `xcam.buildplate_marker_detector` |

**Check it**

1. In a captured full snapshot, the `stream_mode` URLs carry a routable address and no credentials.
2. Fetch the snapshot URL twice with `curl`, once with `&_orca_frame=1` appended: two fresh images.

## Level 7: Cloud

Remote status, control, printing, files and camera work through the Cloud for every Cloud client.

**Listen on / dial**

The Printer only dials out at this level.

| Endpoint | Transport and port | Keyword | Specified in |
|---|---|---|---|
| `POST {api_url}/api/v1/printer-connectors/register`; production `api_url` `https://api.orcaslicer.com` as the default the owner can change (SHOULD) | HTTPS, TCP 443 | MUST | [Pairing](09-cloud-printer.md#pairing), [Overview](09-cloud-printer.md#overview) |
| Command session `wss://…/api/v1/printer-connectors/{connector_id}/mqtt`, `Authorization: Bearer <connector-token>`, subprotocol `mqtt` offered (SHOULD) | WSS, TCP 443, MQTT 3.1.1 | MUST | [Endpoint and upgrade](09-cloud-printer.md#endpoint-and-upgrade) |
| `POST …/{connector_id}/status` | HTTPS, TCP 443 | SHOULD | [Status checkpoints](09-cloud-printer.md#status-checkpoints) |
| `POST …/{connector_id}/capabilities` | HTTPS, TCP 443 | MAY | [Capabilities](09-cloud-printer.md#capabilities) |
| `GET …/{connector_id}/verify`, before redeeming a new code while paired | HTTPS, TCP 443 | SHOULD | [Re-pairing an already paired Printer](09-cloud-printer.md#re-pairing-an-already-paired-printer) |
| `POST …/{connector_id}/unpair`, after a factory reset | HTTPS, TCP 443 | SHOULD | [Unpair](09-cloud-printer.md#unpair-factory-reset) |
| The print-job download URL of `print.project_file` | HTTPS, `Authorization: Bearer <download-token>` | MUST, to print through the Cloud | [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) |
| Camera signaling `…/{connector_id}/camera` | WSS, TCP 443 | MUST, for Cloud viewing | [Dedicated `/camera` socket](08-camera.md#dedicated-camera-socket-fallback) |
| Timelapse signaling `…/{connector_id}/timelapse`, dialed on `timelapse.wake` and pinged at least every 30 s while open | WSS, TCP 443 | MUST, for timelapse downloads, which are MAY | [The timelapse socket](08-camera.md#the-timelapse-socket) |
| File-export upload URLs of `files.upload` | HTTPS | MAY | [`files.upload`](07-files-and-print-jobs.md#downloading-a-printer-file-through-the-cloud-filesupload-optional) |
| WebRTC peers of camera and timelapse viewers | ICE, with at least one STUN server of the Printer's own | SHOULD | [Cloud camera (WebRTC)](08-camera.md#cloud-camera-webrtc) |
| The configured proxy (`HTTPS_PROXY`, `HTTP_PROXY`, `NO_PROXY`), for the HTTPS calls and the WebSocket dials | — | SHOULD | [Proxies](09-cloud-printer.md#proxies) |

**Answer**

| Message | What the Printer sends back | Keyword | Specified in |
|---|---|---|---|
| `201` to `POST /register` | `api_url`, `connector_id`, `connector_token`, `printer_id` persisted together before the first connect; the token never logged | MUST | [Identities and credentials](09-cloud-printer.md#identities-and-credentials) |
| `POST /register` in flight, or answered `429` or `503` | At least 45 s waited for the answer; after a `429` or `503`, the same code retried after `Retry-After`, as the error table says | SHOULD (the wait) | [Register errors and retries](09-cloud-printer.md#register-errors-and-retries) |
| `401` with `2264940547` (`CONNECTOR_UNKNOWN`) or `403` with `2264940548` (`CONNECTOR_REVOKED`) on a connector route, except the route-scoped file-export `upload-urls` route | The only answers taken as evidence that the pairing is gone; a mismatched status/code pair, a string code or any other answer is not definitive; a wait in [150 s, 300 s) before the next dial. On `upload-urls`, `401`, `403` and `404` end only that export and never count toward self-deauth | MUST | [Connector authentication](09-cloud-printer.md#connector-authentication), [Reconnection](09-cloud-printer.md#reconnection) |
| `101` on `/mqtt` | `CONNECT` (MQTT 3.1.1, clean session) within 30 s; `SUBSCRIBE device/{printer_id}/request` right after `CONNACK`; publishing only to `device/{printer_id}/report` | MUST | [MQTT session rules](09-cloud-printer.md#mqtt-session-rules), [Connecting](09-cloud-printer.md#connecting) |
| A close, or a failed dial | A redial with jittered exponential backoff (SHOULD), never before a `Retry-After` (MUST NOT) | MUST add jitter | [Reconnection](09-cloud-printer.md#reconnection) |
| No frame, a pong included, for 360 s | The link treated as dead and redialed | SHOULD | [Keepalive and liveness](09-cloud-printer.md#keepalive-and-liveness) |
| `pushing.hibernate` or `pushing.awake`, whatever band its `sequence_id` is in, with `hibernate` set in the capability map | Ack; status reports stopped or resumed; no snapshot on `awake` | MUST | [Hibernation](09-cloud-printer.md#hibernation) |
| `pushing.pushall` | A full `print.push_status`, awake or hibernating | MUST | [Hibernation](09-cloud-printer.md#hibernation) |
| Every other relayed command | Executed and echoed with its namespace and `sequence_id` unchanged, never suppressed as a duplicate; a frame without `sequence_id` dropped | MUST | [Commands the Printer receives](09-cloud-printer.md#commands-the-printer-receives) |
| `print.project_file` `{url, param, subtask_name, size, expires_at, start, filament_mapping}` | Download with the token as a bearer header, store atomically, start unless `start` is `false` with any mapping applied, reply once with `filename` and `size` | MUST, to print through the Cloud | [`print.project_file`](07-files-and-print-jobs.md#printproject_file-cloud--printer) |
| `system.get_access_code` | `access_code` | MAY; SHOULD with `vendor_backend` at `Core` | [`system.get_access_code`](05-commands.md#systemget_access_code) |
| `files.thumbnails`, `files.move`, `files.mkdir`, `files.rmdir`, `files.upload`, `files.upload_cancel`, `timelapse.wake`, `system.set_update_policy`, `system.get_settings`, `system.set_settings`, `upgrade.start` `{module: "orcasonar"}` | As each entry defines | MAY | [What a Printer must do](05-commands.md#what-a-printer-must-do), [Files](05-commands.md#files) |
| The same, not implemented | `2147500034` (optional `reason` `"unsupported command"`); `timelapse.wake` implemented but unable to serve a transfer selects an error by condition from the [catalogue](14-error-identifiers.md#catalogue) | MUST | [Unknown fields and forward compatibility](03-message-envelope.md#unknown-fields-and-forward-compatibility), [Timelapse](07-files-and-print-jobs.md#timelapse) |
| `camera.start`, `camera.stop` `{viewer_count}` | The camera source running while `viewer_count` > 0 or any peer is open; `camera.started` or `camera.error`; peers kept when signaling is lost | MUST | [Demand](08-camera.md#demand) |
| `webrtc.offer` `{viewer_id, sdp}` | The peer created before the next signaling frame is handled; `webrtc.answer` and trickled `webrtc.ice`, or `webrtc.unavailable` | MUST | [Printer side: frames](08-camera.md#printer-side-frames) |
| `webrtc.ice` `{viewer_id, candidate}`, `candidate` an RTCIceCandidateInit object | The candidate added to that viewer's peer; one for an unknown peer, or one that is not an object, ignored | MUST | [Printer side: frames](08-camera.md#printer-side-frames) |
| `webrtc.closed` | The peer closed | MUST | [WebRTC session](08-camera.md#webrtc-session) |
| A DataChannel opened by a viewer | Only `camera` accepted; whole JPEG frames in both the `orca-jpeg` and the chunked framing; frames skipped under congestion; concurrent peers capped; peers whose channel never opens reaped | MUST | [WebRTC session](08-camera.md#webrtc-session) |
| `camera.hello_ack` `{version: 1}`, after the Printer's `camera.hello` | Camera signaling switched in-band, after a late ack once the frames already read from `/camera` are handled; without an ack within 10 s, the `/camera` socket | MUST | [In-band on the MQTT socket](08-camera.md#in-band-on-the-mqtt-socket-preferred) |

**Report**

| Field or message | Type | Keyword | Specified in |
|---|---|---|---|
| Command echoes, awake or hibernating | report | MUST | [Hibernation](09-cloud-printer.md#hibernation) |
| A message on the report topic at least every 10 s while awake; a diff with only `command` and `msg` (and optionally `t_utc`), with no `sequence_id`, will do | — | SHOULD | [Hibernation](09-cloud-printer.md#hibernation) |
| Every session starts awake: no status report is held back to wait for a `pushing.awake` | — | MUST | [Hibernation](09-cloud-printer.md#hibernation) |
| `print.push_status` after the Cloud's `pushing.hibernate`, other than the answer to a `pushing.pushall` and a report already being published when it arrived | — | SHOULD NOT, until the Cloud's next `pushing.awake` | [Hibernation](09-cloud-printer.md#hibernation) |
| `result`, or a `sequence_id` in `2000000000`–`2899999999`, in a `push_status` | — | MUST NOT | [Commands the Printer receives](09-cloud-printer.md#commands-the-printer-receives) |
| Every MQTT packet, replies and reports alike, at most 64 KiB of remaining length | — | MUST | [Report size](09-cloud-printer.md#report-size) |
| `{"type":"ping"}` text frame on `/mqtt` every 120 s (SHOULD); something at least every 420 s | text frame | MUST | [Keepalive and liveness](09-cloud-printer.md#keepalive-and-liveness) |
| Status checkpoint `orca.printer_state.v1` with `job.state` and `connection.state` mapped from `gcode_state`, on every change of `job.state` and at least every 15 min | JSON over HTTPS | SHOULD; transitions in order and unmerged (MUST) | [Status checkpoints](09-cloud-printer.md#status-checkpoints), [Job and connection state](09-cloud-printer.md#job-and-connection-state) |
| A checkpoint answered `503`, re-sent after `Retry-After` | — | MUST | [Status checkpoints](09-cloud-printer.md#status-checkpoints) |
| The checkpoint's `camera` `{flip_horizontal, flip_vertical, rotation}` with the camera enabled, posted at once when it changes | object | SHOULD | [Status checkpoints](09-cloud-printer.md#status-checkpoints), [Camera orientation](08-camera.md#camera-orientation) |
| `{"type":"ping"}` on `/camera` at least every 30 s, and nothing there but `webrtc.*`, `camera.started`, `camera.error` and the ping | text frame | MUST | [Dedicated `/camera` socket](08-camera.md#dedicated-camera-socket-fallback) |
| `{"type":"camera.hello","versions":[1]}` once per MQTT session after the `SUBACK` | text frame | MAY | [In-band on the MQTT socket](08-camera.md#in-band-on-the-mqtt-socket-preferred) |
| `event.console.output` only from a Cloud `pushing.awake` that starts the stream until the next `pushing.hibernate`: a backlog of up to 100 recent lines first, then new lines; 1 to 50 lines and at most 8 KiB per message; old unsent lines dropped over the rate limit | event | MAY; MUST keep these rules, and set `hibernate`, when `console_stream` is advertised | [Console stream](09-cloud-printer.md#console-stream), [`event.console.output`](05-commands.md#eventconsoleoutput) |

**Declare**

| Entry | Value | Keyword | Specified in |
|---|---|---|---|
| Register `device_name` | The model name the Printer shows its owner | SHOULD | [Register request](09-cloud-printer.md#register-request) |
| Register `model_id` | The `model_id` the Printer reports in discovery | SHOULD | [Register request](09-cloud-printer.md#register-request) |
| Register `connector_name` | The name of the Printer's own firmware or connector | SHOULD | [Register request](09-cloud-printer.md#register-request) |
| Connector capability map, in `register` and `POST /capabilities`, posted only when it changed (SHOULD) | booleans `files`, `file_download`, `file_thumbnails`, `timelapse`, `camera`, `macros`, `hibernate`, and `console_stream`, which needs `hibernate` | MAY | [Capabilities](09-cloud-printer.md#capabilities) |
| Manifest `supported_features.cloud` | `true` while the Cloud leg is enabled | MUST (required key) | [Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities) |
| Manifest `supported_features.console_stream` | `true` when the Printer streams its console on the Cloud leg, which needs `hibernate` in the connector capability map | MAY | [Console stream](09-cloud-printer.md#console-stream) |

**Optional at this level**

| Cloud feature | Signal that enables it (field or flag, where read) | Command the Printer then receives | Status field read back |
|---|---|---|---|
| File browser | `files` `true` (connector capability map) | `files.list`, `files.metadata`, `files.delete`, `files.move`, `files.mkdir`, `files.rmdir` | — (reply data) |
| File thumbnails | `file_thumbnails` `true` (connector capability map) | `files.thumbnails` | — (reply data) |
| Printer-file download | `file_download` `true` (connector capability map) | `files.upload`, `files.upload_cancel` | — (transfer status on the `status_url`) |
| Timelapse transfers | `timelapse` `true` (connector capability map) | `files.list` with `root` `"timelapse"`; `timelapse.wake`, then offers on `/timelapse` | — |
| Console stream | `console_stream` `true`, with `hibernate` `true` (connector capability map) | — (the stream starts with the Cloud's `pushing.awake` and stops with its `pushing.hibernate`) | — (`event.console.output` lines, and `console` in the status call) |
| TURN credentials for viewers | `camera` or `timelapse` `true` (connector capability map); viewing itself needs no flag | `camera.start`, then `webrtc.offer` on the signaling transport | — |
| Printer information, for an owner or operator | — | `system.get_access_code` | — (reply data) |
| Update channel | — (`{enabled: false}` after every request-topic `SUBSCRIBE`; `channel` only when the owner changes it through the Cloud) | `system.set_update_policy` `{enabled: false, channel}` | — |
| Printer health | — | — | `health.issues` and `system` in status checkpoints |
| Available update | — | — | `software.available_version` in status checkpoints; `sw_new_ver` of the `orcasonar` module in `info.get_version` |
| Device settings | — | `system.get_settings`, `system.set_settings` | — (reply data) |
| Owner-started update | — | `upgrade.start` `{module: "orcasonar"}`, then `system.get_settings` until the check has finished | — (the update fields of the `get_settings` `local` block) |

**Check it**

1. Pair with a code from a Cloud account: `register` answers `201`, and the printer is listed (`GET /api/v1/printers`) under its `connector_name`.
2. Watch the printer from a Cloud client (subscribe to its report topic): the Cloud's `pushing.awake` is acked and brings no snapshot, the Cloud's `pushing.pushall` brings a full one, and when the watching ends, its `pushing.hibernate` stops the reports while echoes still flow.
3. Pause and resume with `POST /api/v1/printers/{printer_id}/commands` ([Commands over REST](10-cloud-client.md#commands-over-rest)): the answer is `200` with the echo.
4. Start a print with the print-job routes ([Printing through the Cloud](10-cloud-client.md#printing-through-the-cloud)): `print.project_file` arrives, the download succeeds with the bearer token, one reply follows, status reaches `RUNNING`, and the printer's events show `job.started`.
5. Open a camera viewer (live token, then the signaling socket): the `/camera` socket receives `camera.start` and an offer, the answer is sent, and frames appear.

## The minimal conforming Printer

The [Minimal conforming Printer](04-status-reporting.md#minimal-conforming-printer) of chapter 4 (its idle full snapshot, `info.get_version` reply and capability manifest) is exactly levels 1 to 4 of this guide for a single-tool printer, plus `system.get_access_code`, which its `vendor_backend` profile's Core minimum requires. Its manifest lists the level 2 to 4 commands such a printer accepts and leaves out the level-3 commands for hardware it does not have, which it answers `2147500034`. [Minimal conforming Printer: requirements](13-conformance.md#minimal-conforming-printer-requirements) and [Validating an implementation](13-conformance.md#validating-an-implementation) say how to check it.
