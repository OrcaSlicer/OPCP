# Message envelope and conventions

Part of the [Orca Printing Communication Protocol](README.md) specification.

The error fields and values described below reflect the legacy representation. [Error identifiers](14-error-identifiers.md) specifies their replacement and takes precedence over conflicting error rules and examples in this chapter.

Every OPCP command, reply, status report and event is one JSON object carried as a single MQTT message. This chapter defines that object: how a request is addressed, how the Printer answers it and how the reply is matched to its request, how failures are reported, how repeated requests are handled, and the value conventions every field follows. An implementer needs it before writing any command handler. The transport (LAN MQTT over WebSocket, or the Cloud relay) does not change the body: requests travel on `device/{device_id}/request`, replies, status reports and events on `device/{device_id}/report` ([Topics and QoS](02-lan-connection.md#topics-and-qos)), and the Cloud relays the same bodies byte for byte.

## What a Printer must do

1. MUST accept a message only when it has exactly one known namespace key whose object carries a non-empty string `command`, and MUST ignore any other top-level key ([Envelope](#envelope)).
2. MUST read `sequence_id` as a string of decimal digits of any length, and MUST echo it, with the namespace and `command`, unchanged in the reply ([`sequence_id`](#sequence_id)).
3. SHOULD number the status reports of state you originate from one counter in the Printer band `30000`–`999999999`, normally one value per report on either leg and the same value on both copies of a mirrored report, and SHOULD leave `sequence_id` off the idle keep-alive ([`sequence_id`](#sequence_id)).
4. MUST NOT give your own messages a `sequence_id` in the Cloud-minted band `2000000000`–`2899999999` ([`sequence_id`](#sequence_id)).
5. MUST answer each accepted request with exactly one reply on the report topic of the channel it arrived on (a `pushing.pushall` with a full snapshot instead), carrying `command`, `sequence_id`, `result`, `errno` and, on failure, `reason` ([Reply fields](#reply-fields)).
6. SHOULD NOT echo request parameters in a reply beyond the reply fields the command defines ([Reply fields](#reply-fields)).
7. MUST report a failure as `result: "fail"` with a negative `errno`: `-19` (rejected), `-4` (firmware failure), `-1` (subsystem unavailable) or `-6020` (firmware disconnected) ([Error model](#error-model)).
8. SHOULD use `-2` and `-4` on `print.set_ctt` and `print.ams_change_filament` only with the meanings the Slicer shows for them ([Error model](#error-model)).
9. SHOULD drop or reject a malformed request as the table in [Malformed requests](#malformed-requests) says.
10. MUST answer every command you do not implement with `-19` `"unsupported command"`, never with silence, and MUST ignore request fields you do not know ([Unknown fields and forward compatibility](#unknown-fields-and-forward-compatibility)).
11. SHOULD execute one client's commands in arrival order, and SHOULD reply within 10 s ([Ordering and timeouts](#ordering-and-timeouts)).
12. MUST execute every request, repeated `sequence_id`s included; MAY suppress an exact repeat only as [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) allows, and MUST NOT suppress anything on the Cloud leg.
13. MUST encode values as [Value conventions](#value-conventions) lists them.
14. SHOULD accept numeric strings for integers and `0`/`1` for booleans ([Value conventions](#value-conventions)).
15. MUST keep every reply and status report under 64 KiB if the Printer also serves the Cloud ([Size limits](#size-limits)).
16. MUST leave out a field that has no value and MUST NOT send `null` for it, unless the field's definition allows `null` ([Value conventions](#value-conventions)).
17. MUST answer a `print.pause`, `print.resume`, `print.stop` or `print.gcode_line` that the firmware has not finished within the reply time with an ack carrying `"running": true` and a `reason`, and MUST NOT answer it as a failure while it keeps running ([Ordering and timeouts](#ordering-and-timeouts)).

## Envelope

A message is a JSON object with exactly one **namespace key**. The value of that key is an object whose `command` field names the operation.

```json
{
  "print": {
    "command": "pause",
    "sequence_id": "20007",
    "param": ""
  }
}
```

Rules:

- The object MUST contain exactly one key from the namespace table below. A Printer ignores any other top-level key, so on the LAN optional metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`) MAY ride alongside the namespace. The Cloud drops a request whose body has any top-level key besides the namespace, so a client MUST NOT add metadata to requests it sends through the Cloud. Neither the Slicer nor the reference Printer sends metadata.
- The namespace value MUST be an object with a non-empty string `command`. The `event` namespace is the exception: it carries `event` (the event name) instead of `command` and has no `sequence_id`.
- The fully qualified command name is `<namespace>.<command>`, for example `print.pause`. The same command name in two namespaces is two different commands.
- Namespace and command names are case-sensitive: `PRINT` is not a namespace, and `SET_BED_TEMP` is an unknown command.

| Namespace | Direction | Carries |
|---|---|---|
| `pushing` | Slicer/Cloud → Printer | status stream control (`pushall`, `start`, `stop`) |
| `info` | Slicer → Printer, reply | `get_version`, `get_capabilities` |
| `print` | both | job control, motion, temperature, fans, filament, calibration, and the outbound `push_status` stream |
| `system` | Slicer/Cloud → Printer | access code, lights, printer options, device settings |
| `camera` | Slicer → Printer | recording, timelapse, resolution |
| `xcam` | Slicer → Printer | AI-detection modules |
| `upgrade` | Slicer/Cloud → Printer | firmware and connector update |
| `files` | Slicer/Cloud → Printer | printer file storage |
| `timelapse` | Cloud → Printer | timelapse transfer wake-up |
| `event` | Printer → Slicer/Cloud | service availability, console output |

## `sequence_id`

`sequence_id` correlates a reply with its request.

| Rule | Detail |
|---|---|
| Type | JSON **string** of decimal digits (`"20007"`, never `20007`). A Printer rejects any other form (see [Malformed requests](#malformed-requests)). |
| Required | On every request and every reply. A status report that carries state SHOULD carry the Printer's own value; the idle keep-alive SHOULD carry none. Events have none. |
| Echo | A reply MUST repeat the request's namespace, `command` and `sequence_id` unchanged. |
| Length | Unbounded on the LAN. The Cloud accepts 1–16 digits and drops anything longer. |

A Printer numbers the status reports of state it originates from one counter. The counter normally goes up by one for every `print.push_status` that reports state, whatever caused it (an answer to `pushing.pushall` or a change) and on whichever leg it goes out. The [idle keep-alive](02-lan-connection.md#keep-alive-and-liveness) says that nothing has changed since the last report, so it is not a report of state: it SHOULD carry no `sequence_id` at all and takes no value from the counter, and a Printer that idles for years never uses the band up. The Cloud never takes an idle keep-alive without a `sequence_id` as the answer to a sequence-keyed request. The values lie in the Printer band `30000`–`999999999`, which starts above the Slicer's band and ends below the web dashboard's. A Printer that hands out `999999999` continues at its first value. One report every second would need 31 years to get there. A Printer's own values MUST NOT lie in the Cloud-minted band `2000000000`–`2899999999`. A Printer MAY start its counter anywhere in the band, restart it when its process restarts, skip values, or repeat a value. A leg's reader sees gaps for the reports that went out only on the other leg. A status report's `sequence_id` is no evidence of a missing report. When processing an otherwise valid `print.push_status` as telemetry, a receiver MUST NOT discard it solely because its `sequence_id` is absent, repeated, out of order, or outside the recommended sender range. It MUST NOT treat a repeated value as a duplicate, and MUST NOT infer order or loss from the values. OrcaSonar starts the counter at `30000`, so its first value is `30001`, and continues at `30001` after `999999999`. What the receivers read:

- The Slicer merges every diff onto its current merged base, so one without a `sequence_id` is applied like any other and inherits that base's `sequence_id`, if it has one: the last full snapshot's, or that of the last numbered diff applied onto it. It treats a reply whose `sequence_id` lies in `20000`–`29999` as an answer to one of its own commands, and only those replies can raise its `err_code` error dialog. Apart from its own band, it reads a report's `sequence_id` only to look up its fan handler's callbacks, whose one callback does nothing. No UI state waits for a status report with a given id. Where the Slicer holds a value it has just sent (a camera setting, a print option), it keeps it for a fixed time or a fixed number of reports and then takes the reported value.
- The Cloud takes a report whose namespace and `sequence_id` match one of its pending requests as that request's answer and does not pass it on. A `print.push_status` answers no such request, whatever its `sequence_id`; a full `msg` 0 report still answers a pending `pushing.pushall` and is passed on all the same. The Cloud treats a report that carries a Cloud-minted `sequence_id` and contains `"result"` as a reply, which reaches no viewer ([Commands the Printer receives](09-cloud-printer.md#commands-the-printer-receives)). It checks no length or band on a report's `sequence_id`; the 1–16-digit limit applies to requests.

Each producer uses its own band:

| Producer | Band |
|---|---|
| Slicer | `20000`–`29999`, the desktop band (exceptions in the next table) |
| Printer status reports of state | `30000`–`999999999`, one counter, normally one value per report on either leg (the reference starts it at `30000`, so its first value is `30001`) |
| Printer idle keep-alive | no `sequence_id` |
| Cloud's own commands (`pushing.hibernate`, `pushing.awake`, `pushing.pushall`) | `90000`–`99999` |
| Cloud `timelapse.wake` | fixed `90000` |
| Cloud web dashboard | `1000000000`–`1899999999` |
| Cloud-minted commands (print jobs, files, settings, update policy, info, and REST commands sent without a `sequence_id`) | `2000000000`–`2899999999`; the Cloud does not relay replies in this band to Slicers |

The Cloud's `90000`–`99999` lie inside the Printer band's numbers. That is safe: the Cloud matches a report against its pending requests by namespace and `sequence_id` together, it puts those ids only on `pushing` and `timelapse` requests, and a Printer sends one back only as the echo of such a request.

How the Slicer generates its values:

| Origin | Value |
|---|---|
| Slicer device layer: UI commands, the keep-alive `pushing.pushall` / `pushing.start`, `info.get_version` | A process-wide counter that starts at `20000` at every launch, so the first id it sends is `20000`, and increases by one per command, shared by all printers. It does not wrap. |
| Slicer connect handshake | Fixed values `20002`–`20004` for the three connect requests; none of them carries `20001` ([Handshake](02-lan-connection.md#handshake)). |
| Slicer `print.gcode_file` and `files.*` | Nanoseconds since the Unix epoch, read at the first such request of the process and incremented per request (19 digits). These exceed the Cloud's 16-digit limit, so the Cloud drops them ([L-SLICER-05](appendix-c-known-limitations.md#l-slicer-05)). |

A `sequence_id` is not unique across sessions: the Slicer restarts at `20000` on every launch, several Slicers may talk to one Printer, and a Printer that restarts its counter issues its first values again. [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) gives the only rule a Printer may apply to repeated ids.

## Message classes

| Class | Direction | Recognised by |
|---|---|---|
| Request | Slicer/Cloud → Printer, request topic | namespace + `command` + `sequence_id`, no `result` |
| Reply (ack or error) | Printer → Slicer, report topic | same namespace and `command` as the request, echoed `sequence_id`, a `result` field |
| Status report | Printer → Slicer, report topic | `print.command == "push_status"`, `msg` `0` (full snapshot) or `1` (diff); a Printer-owned `sequence_id` on a report of state, none on the idle keep-alive |
| Event | Printer → Slicer, report topic | `event.event` string, no `command` |

The Slicer routes every inbound message by namespace and `command` name, not by topic order. It tells a status report from a reply by `command == "push_status"`; everything else in `print` is a reply. This chapter fixes only the envelope fields `command`, `msg` and `sequence_id` of a status report; its payload and diff semantics are in [`print.push_status`](04-status-reporting.md#printpush_status).

Event:

```json
{"event":{"event":"client.disconnected"}}
```

## Reply fields

A Printer MUST send exactly one reply per accepted request, on the report topic of the channel the request arrived on. The exceptions are `pushing.pushall`, which is answered by a full status report instead of an ack, and [malformed requests](#malformed-requests), which get no reply. On the LAN every subscriber receives every reply; through the Cloud a reply (any message with `result`) reaches only the Slicer that sent the request, and only within 60 s of it.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | Yes | The request's command name. |
| `sequence_id` | string | Yes | The request's `sequence_id`, unchanged. |
| `result` | string | Yes | `"success"` or `"fail"`, lower case. |
| `errno` | integer | Yes | `0` on success; a negative code from the [error table](#error-model) on failure. |
| `reason` | string | On failure | Human-readable cause. MAY be present (often `""`) on success. MUST NOT contain an absolute path on the Printer's host: every LAN subscriber, and through the Cloud the requesting client, reads it. |
| `running` | boolean | No | `true` in an ack for a command the Printer accepted that is still running ([Ordering and timeouts](#ordering-and-timeouts)). An ack without it means the command has finished. |
| `err_code` | integer | No | Positive device error code shown to the user as an error dialog. Omit unless it maps to the Slicer's device-error catalogue. |
| command data | any | Per command | Result data (`module`, `access_code`, `entries`, …) as listed in the [Command reference](05-commands.md). |

Success reply:

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":"success","errno":0}}
```

Error reply:

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20013","result":"fail","errno":-19,"reason":"xyz_ctrl is not allowed while printing"}}
```

Rules:

- A reply carries the reply fields its command defines (for example `nozzle_diameter` in the `print.extrusion_cali_get` reply) and otherwise SHOULD NOT echo the request's parameters. The Slicer's reply handlers for `print.print_option` and `xcam.xcam_control_set` read echoed parameters when present and expect all of them; a partial echo makes them fail, and a full echo can overwrite UI state that the next status report would set correctly. Two commands are exceptions. The success reply of `print.ams_filament_setting` SHOULD carry the complete slot as stored, which the Slicer shows the edit from ([Slot editing](06-filament.md#slot-editing)). The reply of a `camera.*` command MAY echo `control` or `resolution`, which the Slicer then takes as the new value ([Camera control commands](08-camera.md#camera-control-commands)). For every other command a plain ack is always safe, and the reference Printer echoes nothing.
- Replies to different requests MAY arrive in any order. The Slicer never waits on one reply before sending the next request.

## Error model

`result: "fail"` plus a negative `errno` reports a failure. `reason` explains it; the Slicer shows `reason` only for failed `print.extrusion_cali` and `print.flowrate_cali` (a few known reasons are replaced by fixed messages, any other text is shown verbatim) and otherwise logs it.

| `errno` | Meaning | Retry |
|---|---|---|
| `0` | Success. | — |
| `-19` | Request rejected: unknown or unsupported command, missing or invalid field, file not found, capability not available, action not allowed in the current printer state, malformed `sequence_id`. | No |
| `-4` | The printer firmware or storage failed the action (a firmware error such as `"Must home axis first"`, a timeout, an I/O or record-store failure, an ambiguous print start). | Only when the cause is transient |
| `-1` | A Printer subsystem needed by the command is unavailable or failed (capability source, settings or update manager, timelapse transfer), a cloud download failed, or a reply was too large for the Cloud. | Later |
| `-6020` | The printer firmware is not connected to the Printer service. | Yes, after reconnect |

The reply has no machine-readable retry flag; retry policy is the client's decision.

Command-specific codes the Slicer interprets. A Printer SHOULD use these values for these commands only with this meaning, because the Slicer shows a fixed message for them:

| Command | `errno` | Slicer message |
|---|---|---|
| `print.set_ctt` | `-2` | Low-temperature filament is loaded; chamber temperature cannot be set. |
| `print.set_ctt` | `-4` | Targets below 40 °C disable chamber control and set the target to 0 °C. |
| `print.ams_change_filament` | `-2` | Chamber too hot for low-temperature filament (or, with `soft_temp`, chamber above `soft_temp`). |
| `print.ams_change_filament` | `-4` with `soft_temp` | Feeder unit above `soft_temp`. |

The Slicer shows the `set_ctt` messages only for replies whose `sequence_id` lies in `20000`–`29999`, and the `ams_change_filament` messages for any reply, whatever its `result`. Because `-4` is taken on `print.set_ctt`, a firmware failure of that command is answered `-1`.

`err_code`: when a reply in `print` or `upgrade` carries a positive integer `err_code` and its `sequence_id` lies in `20000`–`29999`, the Slicer opens its device-error dialog for that code.

> **Reference implementation.** OrcaSonar sends only the codes of the first table, with `result` always `"success"` or `"fail"`. It answers any firmware failure of `print.set_ctt` with `-4` ([L-SONAR-10](appendix-c-known-limitations.md#l-sonar-10)).

### Malformed requests

| Request | Printer behaviour |
|---|---|
| Not JSON, not an object, no known namespace key (`{}`, `{"bogus":{…}}`, `{"PRINT":{…}}`), or more than one known namespace key | Dropped, no reply. An unknown key beside one known namespace is ignored and the request is processed. |
| Namespace value not an object, or `command` missing, empty or not a string | Dropped, no reply. |
| `sequence_id` absent | Dropped, no reply. |
| `sequence_id` present but not a string of digits (a number, `null`, `""`, `"abc"`, `"-5"`) | Error reply, `errno -19`, `reason` `"sequence_id must be numeric string"`, with `sequence_id` set to the received value as a string: a string as received, any other value as its compact JSON text (`21001` → `"21001"`, `null` → `"null"`). No client relies on the exact text: the Slicer sends only digit strings, and the Cloud drops any other id before it reaches the Printer. |
| Known namespace, unknown command | Error reply, `errno -19`, `reason` `"unsupported command"`. |
| `print.push_status` sent to the Printer | Error reply, `errno -19`, `reason` `"push_status is outbound-only"`. |
| An `event` object sent to the Printer | Error reply in the `event` namespace, `command` set to the event name, `sequence_id` `""`, `errno -19`, `reason` `"unsupported command"`. |
| Command known but the Printer lacks the capability | Error reply, `errno -19`. |

The reply to a `print.pause` whose `sequence_id` is the number `21001`:

```json
{"print":{"command":"pause","sequence_id":"21001","result":"fail","errno":-19,"reason":"sequence_id must be numeric string"}}
```

> **Reference implementation.** OrcaSonar echoes a non-string `sequence_id` in its own text form: a number of seven or more digits comes back in exponent form (`730187712` as `"7.30187712e+08"`) and `null` as `"<nil>"`. It answers an `event` object that carries `command` and `sequence_id` instead of `event` with `errno -4`, `reason` `"invalid canonical envelope: missing command"`.

A request that succeeds, followed by an unknown command, a numeric `sequence_id` and a missing `sequence_id`:

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: {"print":{"command":"set_bed_temp","sequence_id":"20012","temp":60}}
    Printer->>Firmware: set bed target 60 °C
    Firmware-->>Printer: ok
    Printer-->>Slicer: {"print":{"command":"set_bed_temp","sequence_id":"20012","result":"success","errno":0}}
    Printer-->>Slicer: push_status msg=1 (bed_target_temper: 60)
    Slicer->>Printer: {"print":{"command":"teleport","sequence_id":"20013"}}
    Printer-->>Slicer: result "fail", errno -19, "unsupported command"
    Slicer->>Printer: {"print":{"command":"pause","sequence_id":20014}}
    Printer-->>Slicer: result "fail", errno -19, "sequence_id must be numeric string"
    Slicer->>Printer: {"print":{"command":"pause"}}
    Note over Printer: no sequence_id: dropped, no reply
```

## Unknown fields and forward compatibility

- A Printer MUST ignore request fields it does not know. The Slicer sends extra fields (`param: ""`, `led_on_time`, `mode`, `version`, `push_target`, …) that a Printer may not use.
- The Slicer ignores reply and status fields it does not know, and a reply that lacks a field it would read is treated as "no data", not an error.
- New fields and new commands are additive. A Printer advertises the commands it accepts in its capability manifest (`supported_commands`). The Slicer gates feeder-unit commands on that list and on the `fms`, `filament_slots` and `filament_mapping` features, refuses them locally when absent, and sends every other command without consulting the list ([How the Slicer uses the manifest](04-status-reporting.md#how-the-slicer-uses-the-manifest)).
- Commands outside the Printer's list MUST still get the `-19` "unsupported command" reply, never silence.

> **Reference implementation.** OrcaSonar answers commands outside its accept set with `-19`, but its accept set is wider than its manifest: it executes `camera.*`, `xcam.*`, `upgrade.upgrade_confirm` and `upgrade.consistency_confirm` when the manifest leaves them out. It acknowledges a command it forwards to an undefined printer macro with `success`, except for the feeder macros, which it checks first (`-19`) ([L-SONAR-14](appendix-c-known-limitations.md#l-sonar-14)).

## Ordering and timeouts

- A Printer SHOULD execute commands from one client in arrival order.
- `print.gcode_line` containing `M112` is an emergency stop and SHOULD bypass any queue (see [`print.gcode_line`](05-commands.md#printgcode_line)).
- A reply SHOULD be sent within 10 s, the reply time.
- Firmware may answer `print.pause`, `print.resume`, `print.stop` and `print.gcode_line` only when the whole macro or script has finished, and a heat-and-wait, homing, or a vendor resume that reheats the nozzle and purges can take minutes. When the firmware has not answered one of these four within the reply time, the Printer MUST reply with an ack that carries `"running": true` and a `reason` saying that the command is still running. It MUST NOT answer the command as a failure while it keeps running, because a failure invites a sender to repeat a move or a resume. A sender learns how the command ends from the status reports: for a resume, `gcode_state` leaving `PAUSE`.
- A firmware error that arrives before such an ack is answered as a failure, as usual.
- A Printer MAY acknowledge a `print.resume` sent while the firmware was idle as running before the reply time ends, once the firmware reports itself busy with it and at least 2 s have passed without an answer.
- Some firmwares answer a print start (`print.gcode_file`, and the start inside `print.project_file`) only after the start G-code has heated the bed and nozzle. A Printer MAY acknowledge such a start as running once the firmware shows it started: the job's file in a printing or preparing state, or the firmware, idle when the start was sent, busy with it for at least 2 s. A firmware error that arrives later then shows in the status reports, not in the reply.
- Any other command whose firmware work outlasts the reply time MAY be answered `errno -4` while the work continues, so a `-4` does not prove that nothing happened.

An ack for a resume that is still running:

```json
{"print":{"command":"resume","sequence_id":"20018","result":"success","errno":0,"running":true,"reason":"accepted; still running"}}
```

> **Reference implementation.** OrcaSonar waits 10 s for Klipper's answer to these four commands, then acknowledges them with `reason` `"accepted; Klipper is still running it"`. It acknowledges a `print.resume` sent while Klipper was idle that way as soon as Klipper reports itself busy (`idle_timeout.state` `Printing`) and 2 s have passed. It acknowledges a print start the same way once `print_stats` names the started file in `printing`, `paused` or a vendor preparing state (`starting`, `startup`, `initializing`, `preparing`), or once Klipper, idle when the start was sent, has been busy for 2 s; a start Moonraker runs is watched through Moonraker's object query, and for an upload that starts the print, the busy time counts only once the whole file has been sent. A start acknowledged early keeps waiting up to 30 minutes for Klipper's answer, applies it to the filament map, and refuses another start (`-19`) meanwhile.

The Slicer is fire-and-forget: it publishes a command and updates its UI from the next status reports. It does not time out or retry ordinary commands. What a Printer sees of its timing:

| Slicer behaviour | Value |
|---|---|
| `files.*` reply timeout | 10 s, then the operation fails; no retry |
| `info.get_version` re-request | while a reply's modules are incomplete, at most 11 times ([Version reporting](04-status-reporting.md#version-reporting-infoget_version)) |
| `pushing.pushall` | at connect; after more than five diffs it could not apply ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)); and as the signed-in keep-alive |
| `pushing.start` | only as the signed-in silence probe, never at connect |
| Online state | any inbound message marks the printer online; `event.client.disconnected` marks it offline |

[Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) states these timers in full.

## Retries, duplicates and idempotency

This is the one rule for repeated requests; the other chapters refer to it:

- A Printer executes every request it receives. Repeated `sequence_id`s are normal: every Slicer restarts its counter at `20000`, the connect handshake reuses `20002`–`20004` on every connection, and the Cloud reuses `90000`–`99999` and the fixed `90000` of `timelapse.wake`.
- A Printer MUST NOT answer `pushing.pushall`, `info.get_version` or `info.get_capabilities` from a cache. Every such request gets the current state.
- A Printer MAY suppress an exact repeat of an Action or Job-start command (same namespace, `command` and `sequence_id`) by replaying its first reply, but only for a repeat that arrives on the same LAN session within a few seconds of the first, and never more than 10 s after it. It MUST NOT suppress anything across LAN sessions, and MUST NOT suppress anything on the Cloud leg: every Cloud client's requests reach the Printer over its one Cloud session, so the Printer cannot tell two clients apart there.

The command classes:

| Class | Commands | Safe to repeat |
|---|---|---|
| Read | `pushing.pushall`, `info.*`, `system.get_access_code`, `system.get_settings`, `files.list`, `files.metadata`, `files.thumbnails` | Yes |
| Set-point | `set_bed_temp`, `set_nozzle_temp`, `set_ctt`, `print_speed`, `print_option`, `ledctrl`, `camera.*`, `xcam.*`, `system.set_*` | Yes, by target value |
| Action | `pause`, `resume`, `stop`, `xyz_ctrl`, `gcode_line`, `ams_change_filament`, `skip_objects` | No |
| Job start | `gcode_file`, `project_file`, `upgrade.start` | No |

> **Reference implementation.** OrcaSonar suppresses no repeat: it runs every request, a repeated `sequence_id` included, on the LAN and the Cloud channel.

## Value conventions

| Kind | Encoding |
|---|---|
| Temperatures | Degrees Celsius, JSON number (the Slicer sends integers). |
| Lengths and distances | Millimetres, JSON number. |
| Fan speeds in `print.print_option` | Integer `0`–`255`. |
| Speed level (`print.print_speed`) | **String** `"1"`–`"4"`. |
| Nozzle diameter in calibration commands | **String**: the Slicer sends only `"0.2"`, `"0.4"`, `"0.6"` or `"0.8"`, and `"0"` for any other diameter. |
| Calibration coefficients inside `filaments[]` (`k_value`, `n_coef`, `max_volumetric_speed`, `def_flow_ratio`) | **Strings** of decimal numbers. |
| Device error codes (`err`) | **String**. `system.uiop` carries 8 upper-case hex digits (`"0300400C"`); the error-dialog commands `print.resume`, `print.stop`, `print.ignore` and `print.idle_ignore` carry the same code in decimal (`"50348044"`). |
| Colours (`tray_color`) | **String** `RRGGBBAA`, 8 hex digits. |
| Booleans | JSON `true` / `false`. |
| Enumerations | Lower-case strings as listed per command (`"enable"`, `"on"`, `"720p"`); `result` is lower case. |
| Feeder addresses | `ams_id` and `slot_id` integers; `ams_id` `255`/`254` address the external spool of the first/second tool ([Slot identity](06-filament.md#slot-identity)). |

A Printer SHOULD accept a numeric string where an integer is expected and `0`/`1` where a boolean is expected, because clients mix both forms.

A field that has no value is left out. Neither side sends `null` for a field unless that field's definition allows it, as the capability flags and the topology fields `diameter_mm` and `unit_name` do ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), [Topology](06-filament.md#topology-structure-versus-state)): the Slicer reads most status fields with a typed read, and a `null` in one can make it ignore the rest of that report.

> **Reference implementation.** Some OrcaSonar fields accept only one form: `print_speed.param` must be a string; `xcam_control_set` `control`/`enable`/`print_halt` must be JSON booleans; and `set_extrusion_length.length`, `buzzer_ctrl.mode` and the `config` of `set_door_stat` / `print_cache_set` must be whole JSON numbers (or booleans for `config`).

## Timestamps

- A status report MAY carry `t_utc`, an integer of **milliseconds** since the Unix epoch, **inside** the `print` object, where the reference Printer puts it. It is informational: the Slicer reads a `t_utc` only at the top level of a message, beside the namespace object, where no Printer sends it, and timestamps messages on arrival ([`print.push_status`](04-status-reporting.md#printpush_status)).
- File times (`modified` in `files.*` replies) are **seconds** since the Unix epoch, JSON number.
- Console line times (`t` in [`event.console.output`](05-commands.md#eventconsoleoutput)) are integer **milliseconds** since the Unix epoch.
- Requests and replies carry no timestamp.

## Size limits

| Limit | Value | Where enforced |
|---|---|---|
| Request body through the Cloud | 32 KiB | Cloud drops larger requests |
| Any MQTT packet on the Printer's Cloud connection | Remaining length (topic, packet id and payload) at most 64 KiB | Cloud closes the Printer's connection on a larger packet ([Report size](09-cloud-printer.md#report-size)) |
| `command` length through the Cloud | 80 characters | Cloud |
| `sequence_id` through the Cloud | 1–16 digits | Cloud |
| `files.list` entries, `files.thumbnails` reply | under 56 KiB serialized | Printer (keeps replies under the 64 KiB packet limit) |
| `info.get_macros` reply | within 48 KiB serialized | Printer ([`info.get_macros`](05-commands.md#infoget_macros)) |
| `event.console.output` | 1–50 lines, at most 8 KiB serialized, each `text` at most 512 characters | Printer ([`event.console.output`](05-commands.md#eventconsoleoutput)) |

No limit is enforced on the LAN. A Printer that also serves the Cloud MUST keep every reply and status report under 64 KiB.

> **Reference implementation.** On the Cloud channel OrcaSonar replaces any reply larger than 60 KiB with a `-1` error reply, `reason` `"reply too large"`, for the same `sequence_id`, and drops a status report of that size.

The Cloud relays only well-formed requests for the commands on its allow-list and drops the rest silently: an unlisted command, a body with more than one top-level key, a `sequence_id` that is not 1–16 digits, a body over 32 KiB, or a command the Slicer's role does not permit. Eight such drops within 60 s close the Slicer's Cloud session. [Publishing commands](10-cloud-client.md#publishing-commands) gives the full policy.

## Implementation checklist

- [ ] Parse exactly one known namespace key; ignore other top-level keys.
- [ ] Require a string `command` and a digit-string `sequence_id`; answer a non-string or non-digit `sequence_id` with `errno -19`, drop messages without a `command` or without a `sequence_id`.
- [ ] Number every status report of state you originate from one counter, normally one value per report, on either leg; leave `sequence_id` off the idle keep-alive; and never use the Cloud-minted band `2000000000`–`2899999999`.
- [ ] Reply once per request on the report topic with `command`, echoed `sequence_id`, `result` (`"success"`/`"fail"`) and `errno`; add `reason` on failure.
- [ ] Do not echo request parameters in replies, except the stored slot in a `print.ams_filament_setting` success reply (SHOULD) and `control` or `resolution` in a `camera.*` reply (MAY).
- [ ] Use `-19` for rejected requests, `-4` for firmware failures, `-1` for unavailable subsystems, `-6020` when the firmware is disconnected; reserve `-2`/`-4` on `set_ctt` and `ams_change_filament` for the meanings the Slicer shows for them (a firmware failure of `set_ctt` is `-1`).
- [ ] Answer unknown commands and inbound `push_status` with `errno -19`.
- [ ] Ignore unknown request fields; accept numeric strings and `0`/`1` booleans.
- [ ] Execute one client's commands in arrival order, let `M112` bypass any queue, and reply within 10 s.
- [ ] Acknowledge a `pause`, `resume`, `stop` or `gcode_line` that the firmware has not finished within 10 s with `"running": true` and a `reason`, never with a failure.
- [ ] Execute every request. Never answer `pushing.pushall`, `info.get_version` or `info.get_capabilities` from a cache; suppress a repeated action only within one LAN session and a few seconds (at most 10 s), never on the Cloud leg.
- [ ] If you send `t_utc` (milliseconds), put it inside `print` on status reports.
- [ ] Keep every message under 64 KiB if the Printer uses the Cloud.
