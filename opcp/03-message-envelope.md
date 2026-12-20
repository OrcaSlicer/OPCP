# Message envelope and conventions

Part of the [Orca Printing Communication Protocol](README.md) specification.

Every OPCP command, reply, status report and event is one JSON object carried as a single MQTT message. This chapter defines that object: how a request is addressed, how the Printer answers it and how the reply is matched to its request, how failures are reported, how a command's outcome is reported after its reply, how repeated requests are handled, and the value conventions every field follows. An implementer needs it before writing any command handler. Requests travel on `device/{device_id}/request`, and replies, status reports and events on `device/{device_id}/report` ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

## What a Printer must do

1. MUST accept a message only when it has exactly one known namespace key whose object carries a non-empty string `command`, and MUST ignore any other top-level key ([Envelope](#envelope)).
2. MUST read `sequence_id` as a string of decimal digits of any length, and MUST echo it, with the namespace and `command`, unchanged in the reply ([`sequence_id`](#sequence_id)).
3. SHOULD number the status reports of state you originate from one counter in the Printer band `30000`–`999999999`, normally one value per report, and SHOULD leave `sequence_id` off the idle keep-alive ([`sequence_id`](#sequence_id)).
4. MUST answer each accepted request with exactly one reply on the report topic (a `pushing.pushall` with a full snapshot instead), carrying `command`, `sequence_id` and `result` ([Reply fields](#reply-fields)).
5. SHOULD NOT echo request parameters in a reply beyond the reply fields the command defines ([Reply fields](#reply-fields)).
6. MUST report a failure as a negative `result`: `-19` (rejected), `-4` (firmware failure), `-1` (subsystem unavailable) or `-6020` (firmware disconnected) ([Error model](#error-model)).
7. MUST NOT set or clear status `print_error` or `hms` by a reply's outcome, nor choose a reply's `result` by a related device condition ([Error model](#error-model)).
8. MUST NOT execute a malformed request, and SHOULD drop it or answer it as the table in [Malformed requests](#malformed-requests) says; item 9 makes the answer to a command you do not implement a MUST.
9. MUST answer every command you do not implement with `-19`, never with silence, and MUST ignore request fields you do not know ([Unknown fields and forward compatibility](#unknown-fields-and-forward-compatibility)).
10. SHOULD execute one client's commands in arrival order, SHOULD let an emergency stop bypass any queue and any command rate limit, and SHOULD reply within 10 s ([Ordering and timeouts](#ordering-and-timeouts)).
11. MUST execute every request, repeated `sequence_id`s included; MAY suppress an exact repeat only as [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) allows.
12. MUST encode values as [Value conventions](#value-conventions) lists them.
13. SHOULD accept numeric strings for integers and `0`/`1` for booleans ([Value conventions](#value-conventions)).
14. MUST NOT send an MQTT packet or a WebSocket message larger than 16 MiB on the LAN, and MUST keep every reply, status report and event under 64 KiB serialized ([Size limits](#size-limits)).
15. MUST leave out a field that has no value and MUST NOT send `null` for it, unless the field's definition allows `null` ([Value conventions](#value-conventions)).
16. MUST answer a firmware command as soon as it has successfully sent the command to the printer firmware, without waiting for the firmware's result, and MUST answer it as a failure only when the command was not sent to the firmware and never will be ([Firmware commands](#firmware-commands)).
17. MUST publish `command.result` when a command it answered with `result` `0` then fails, and when a `print.gcode_line` script ends ([Outcome after the reply](#outcome-after-the-reply)).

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

- The object MUST contain exactly one key from the namespace table below. A Printer ignores any other top-level key, so optional metadata (`protocol_version`, `schema_version`, `sent_at_utc_ms`, `source`, and on a status report `t_utc`, [Timestamps](#timestamps)) MAY ride alongside the namespace.
- The namespace value MUST be an object with a non-empty string `command`. The `event` namespace is the exception: it carries `event` (the event name) instead of `command` and has no `sequence_id`. An event about a command names it inside an object of its own ([Outcome after the reply](#outcome-after-the-reply)).
- The fully qualified command name is `<namespace>.<command>`, for example `print.pause`. The same command name in two namespaces is two different commands.
- Namespace and command names are case-sensitive: `PRINT` is not a namespace, and `SET_BED_TEMP` is an unknown command.

| Namespace | Direction | Carries |
|---|---|---|
| `pushing` | Slicer → Printer | the request for a full snapshot (`pushall`) |
| `info` | Slicer → Printer, reply | `get_version`, `get_capabilities`, `get_print_history`, `delete_print_history` |
| `print` | both | job control, motion, temperature, fans, filament, calibration, and the outbound `push_status` stream |
| `system` | Slicer → Printer | lights and printer options |
| `camera` | Slicer → Printer | recording, timelapse, resolution, print snapshots, timelapse storage |
| `xcam` | Slicer → Printer | AI-detection modules |
| `upgrade` | Slicer → Printer | firmware update |
| `files` | Slicer → Printer | printer file storage: free space, listing, metadata, and deleting, moving and organising files |
| `event` | Printer → Slicer | service availability, and how a command ended |

## `sequence_id`

`sequence_id` correlates a reply with its request.

| Rule | Detail |
|---|---|
| Type | JSON **string** of decimal digits (`"20007"`, never `20007`). A Printer rejects any other form (see [Malformed requests](#malformed-requests)). |
| Required | On every request and every reply. A status report that carries state SHOULD carry the Printer's own value; the idle keep-alive SHOULD carry none. Events and a pushed manifest have none; `command.result` gives its command's inside `outcome`. |
| Echo | A reply MUST repeat the request's namespace, `command` and `sequence_id` unchanged. |
| Length | Unbounded. |

A Printer numbers the status reports of state it originates from one counter. The counter normally goes up by one for every `print.push_status` that reports state, whatever caused it (an answer to `pushing.pushall` or a change). The [idle keep-alive](02-lan-connection.md#keep-alive-and-liveness) says that nothing has changed since the last report, so it is not a report of state: it SHOULD carry no `sequence_id` at all and takes no value from the counter, and a Printer that idles for years never uses the band up. The values lie in the Printer band `30000`–`999999999`, which starts above the Slicer's band. A Printer that hands out `999999999` continues at its first value. One report every second would need 31 years to get there. A Printer MAY start its counter anywhere in the band, restart it when its process restarts, skip values, or repeat a value. A status report's `sequence_id` is no evidence of a missing report. When processing an otherwise valid `print.push_status` as telemetry, a receiver MUST NOT discard it solely because its `sequence_id` is absent, repeated, out of order, or outside the recommended sender range. It MUST NOT treat a repeated value as a duplicate, and MUST NOT infer order or loss from the values.

Each producer uses its own band:

| Producer | Band |
|---|---|
| Slicer | `20000`–`29999` |
| Printer status reports of state | `30000`–`999999999`, one counter, normally one value per report |
| Printer idle keep-alive | no `sequence_id` |
| Printer manifest push | no `sequence_id` |

A `sequence_id` is not unique across sessions. A Slicer's ids recur: it may begin anywhere in its band at each launch, wraps within the band, and may reuse the same ids on every connection. Several Slicers may talk to one Printer, and a Printer that restarts its counter issues its first values again. [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) gives the only rule a Printer may apply to repeated ids.

## Message classes

| Class | Direction | Recognised by |
|---|---|---|
| Request | Slicer → Printer, request topic | namespace + `command` + `sequence_id`, no `result` |
| Reply (ack or error) | Printer → Slicer, report topic | same namespace and `command` as the request, echoed `sequence_id`, a `result` field |
| Status report | Printer → Slicer, report topic | `print.command == "push_status"`, `msg` `0` (full snapshot) or `1` (diff); a Printer-owned `sequence_id` on a report of state, none on the idle keep-alive; never a `result` field |
| Event | Printer → Slicer, report topic | `event.event` string, no `command` |
| Manifest push | Printer → Slicer, report topic | `info.command == "get_capabilities"`, `result` `0`, no `sequence_id`: a new manifest no request asked for ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)) |

The Slicer routes every inbound message by namespace and `command` name, not by topic order. It tells a status report from a reply by `command == "push_status"`; everything else in `print` is a reply. A reply always carries `result` and a status report never does, so any reader can also tell the two apart by that field alone. An event carries no `result` beside its `event` either: `command.result` holds one inside its `outcome` object, so no reader takes it for a reply. This chapter fixes only the envelope fields `command`, `msg` and `sequence_id` of a status report; its payload and diff semantics are in [`print.push_status`](04-status-reporting.md#printpush_status).

Event:

```json
{"event":{"event":"client.disconnected"}}
```

```json
{"event":{"event":"command.result","outcome":{"namespace":"print","command":"home","sequence_id":"20039","result":-4,"reason":"No trigger on x after full movement"}}}
```

## Reply fields

A Printer MUST send exactly one reply per accepted request, on the report topic. The exception is `pushing.pushall`, which is answered by a full status report instead of an ack. A [malformed request](#malformed-requests) is not accepted, and its table says which of them get an error reply. Every subscriber receives every reply.

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | Yes | The request's command name. |
| `sequence_id` | string | Yes | The request's `sequence_id`, unchanged. |
| `result` | integer | Yes | `0` when the Printer carried the command out, or successfully sent it to the printer firmware ([Firmware commands](#firmware-commands)), or accepted timelapse deletions that it finishes after the reply ([Ordering and timeouts](#ordering-and-timeouts)); a negative code from the [error table](#error-model) when it did not. Receivers treat any unrecognized nonzero value as failure. |
| `reason` | string | No | Supplemental human-readable text, on success or failure. MUST NOT contain an absolute path on the Printer's host: every subscriber reads it. |
| `err_code` | integer | No | A device condition related to this request, on success or failure, in the layout of [Device conditions](14-error-identifiers.md#device-conditions). It does not decide `result`, and it does not set or clear status `print_error` or `hms`. It opens none of the [error-dialog commands](05-commands.md#error-dialog), which answer status `print_error` alone. |
| command data | any | Per command | Result data (`module`, `free_bytes`, `entries`, …) as listed in the [Command reference](05-commands.md). |

Success reply:

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
```

Error reply:

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20013","result":-19}}
```

A rejected chamber request with an applicable OPCP condition, without explanatory text:

```json
{"print":{"command":"set_ctt","sequence_id":"20014","result":-19,"err_code":50384898}}
```

Rules:

- A reply carries the reply fields its command defines (for example `nozzle_diameter` in the `print.extrusion_cali_get` reply) and otherwise SHOULD NOT echo the request's parameters: a client may take echoed parameters as the new state, and a partial or early echo can then show wrong values until the next status report. Two commands are exceptions. The success reply of `print.ams_filament_setting` SHOULD carry the complete slot as stored, which a client shows the edit from ([Slot editing](06-filament.md#slot-editing)). The reply of a `camera.*` command MAY echo `control` or `resolution`, which a client then takes as the new value ([Camera control commands](08-camera.md#camera-control-commands)). For every other command a plain ack is always safe.
- A success reply to a firmware command says that the command was successfully sent to the firmware, not that it has ended ([Firmware commands](#firmware-commands)).
- Replies to different requests MAY arrive in any order. The Slicer never waits on one reply before sending the next request.

## Error model

A negative `result` reports a failure, in a reply or in the `outcome` of a [`command.result`](#outcome-after-the-reply). A receiver MUST treat any nonzero `result` it does not know as a failure, not a success. An optional `reason` explains the failure in words.

Decisions are made from codes, not from text. A Printer SHOULD report a related device condition in `err_code` when one applies, and a failure of the request alone needs none ([Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text)).

| `result` | Meaning | Retry |
|---|---|---|
| `0` | Success. In a reply to a firmware command, the command was successfully sent to the firmware. | — |
| `-19` | Request rejected: unknown or unsupported command, missing or invalid field, file not found, capability not available, action not allowed in the current printer state, malformed `sequence_id`. | No |
| `-4` | The printer firmware or storage failed the action (a firmware error such as `"Must home axis first"`, an I/O or record-store failure). In a reply to a firmware command, the Printer could not send the command to the firmware, or could not check whether it may. | Only when the cause is transient |
| `-1` | A Printer subsystem needed by the command is unavailable or failed (capability source, settings or update manager), or a reply was too large ([Size limits](#size-limits)). | Later |
| `-6020` | The printer firmware is not connected to the Printer service. In a `command.result`, the firmware disconnected or restarted before the command ended, which may have run in part. | Yes, after reconnect; after a `command.result`, only once status shows what the command did |

The reply has no machine-readable retry flag; retry policy is the client's decision.

`-4` means a firmware or storage failure on every command. A notice that a chamber or a box is too warm, or that a chamber target turned control off, is a device condition in `err_code`, and it does not choose the `result` ([Temperature notifications](14-error-identifiers.md#temperature-notifications)).

### Malformed requests

A Printer MUST NOT execute a malformed request. The error replies to an unknown command, to a command the Printer lacks the capability for and to an inbound `print.push_status` are required ([Unknown fields and forward compatibility](#unknown-fields-and-forward-compatibility), [`print.push_status`](05-commands.md#printpush_status)); for the other rows a Printer SHOULD do as the table says. Every reply carries a `sequence_id` of digits, so a request that has none the Printer can echo in that form gets no reply.

| Request | Printer behaviour |
|---|---|
| Not JSON, not an object, no known namespace key (`{}`, `{"bogus":{…}}`, `{"PRINT":{…}}`), or more than one known namespace key | Dropped, no reply. An unknown key beside one known namespace is ignored and the request is processed. |
| Namespace value not an object, or `command` missing, empty or not a string | Dropped, no reply. |
| `sequence_id` absent | Dropped, no reply. |
| `sequence_id` a JSON number that is a whole number of zero or more (`21001`) | Error reply, `result -19`, with `sequence_id` the number's digits as a string (`"21001"`). A `reason`, if sent, can say `"sequence_id must be numeric string"`. No client relies on it: the Slicer sends only digit strings. |
| `sequence_id` any other value that is not a string of digits (`null`, `""`, `"abc"`, `"-5"`, `-5`, `2.5`, `true`) | Dropped, no reply: it has no digits to echo. |
| Known namespace, unknown command | Error reply, `result -19`; optional `reason` may say `"unsupported command"`. |
| `print.push_status` sent to the Printer | Error reply, `result -19`; optional `reason` may say `"push_status is outbound-only"`. |
| An `event` object sent to the Printer, which carries `event` instead of `command` | Dropped, no reply: it has no `command` and no `sequence_id`. |
| Command known but the Printer lacks the capability | Error reply, `result -19`. |

The reply to a `print.pause` whose `sequence_id` is the number `21001`:

```json
{"print":{"command":"pause","sequence_id":"21001","result":-19,"reason":"sequence_id must be numeric string"}}
```

A request that succeeds, followed by an unknown command, a numeric `sequence_id` and a missing `sequence_id`:

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: {"print":{"command":"set_bed_temp","sequence_id":"20012","temp":60}}
    Printer->>Firmware: set bed target 60 °C
    Printer-->>Slicer: {"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
    Printer-->>Slicer: push_status msg=1 (bed_target_temper: 60)
    Slicer->>Printer: {"print":{"command":"teleport","sequence_id":"20013"}}
    Printer-->>Slicer: result -19, "unsupported command"
    Slicer->>Printer: {"print":{"command":"pause","sequence_id":20014}}
    Printer-->>Slicer: result -19, "sequence_id must be numeric string"
    Slicer->>Printer: {"print":{"command":"pause"}}
    Note over Printer: no sequence_id: dropped, no reply
```

## Unknown fields and forward compatibility

- A Printer MUST ignore request fields it does not know. The Slicer sends extra fields (`param: ""`, `led_on_time`, `mode`, `version`, `push_target`, …) that a Printer may not use.
- The Slicer ignores reply and status fields it does not know, and a reply that lacks a field it would read is treated as "no data", not an error.
- New fields and new commands are additive. A Printer says which optional features it has with the flags of its capability manifest. The Slicer sends a gated command only when the flag its gate names is `true`, and sends every other command without a gate; a Printer answers a command it does not implement with `-19` ([Command gating](04-status-reporting.md#command-gating)).
- Commands outside the Printer's list MUST still get a `-19` reply, never silence; `reason` is optional.

## Ordering and timeouts

- A Printer SHOULD execute commands from one client in arrival order.
- `print.emergency_stop`, and `print.gcode_line` containing `M112`, are emergency stops: each SHOULD bypass any queue and any command rate limit, and a Printer MAY bound emergency stops separately (see [`print.emergency_stop`](05-commands.md#printemergency_stop), [`print.gcode_line`](05-commands.md#printgcode_line), [Rate limiting](11-security.md#rate-limiting)).
- A reply SHOULD be sent within 10 s, the reply time.
- `files.delete` with `paths` and `info.delete_print_history` reply within the reply time with every entry they cannot confirm as deleted in `failed`, or with the count they can confirm in `deleted` ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [`info.delete_print_history`](05-commands.md#infodelete_print_history)), and `files.metadata` with `paths` defers the files it does not reach ([Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)).
- A Printer MAY answer a `camera.ipcam_delete_oldest_timelapse` with `result` `0` before its deletions have ended, when they would outlast the reply time. A client sends its print on that reply, so the Printer finishes the deletions before that print records its timelapse; `device.cam.tl_free_kb` reports the room they free ([Timelapse storage](08-camera.md#timelapse-storage)).

A Slicer publishes a command and learns from the reply whether it was accepted, and from the status reports and [`command.result`](#outcome-after-the-reply) how it ended. It does not time out or retry ordinary commands; the table gives the exceptions. A client that does time a reply learns nothing from its absence: the Printer may have dropped the request, at its rate limit for example, or carried it out and the reply was lost, so the client does not send an action again on its own ([Retries, duplicates and idempotency](#retries-duplicates-and-idempotency)). What a Printer sees of the Slicer's timing:

| Slicer behaviour | Value |
|---|---|
| `pushing.pushall` | at connect, and again at any time, for example when it cannot apply a diff ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)) |
| `info.get_capabilities` | at connect; again once 10 s have passed since its last request while it has no usable manifest ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)) |
| A `files.*` command | waits 15 s for the reply, then fails the operation; a reply that comes later is ignored |
| Online state | any inbound message other than a `files.*` reply marks the printer online; `event.client.disconnected` marks it offline |

[Keep-alive and liveness](02-lan-connection.md#keep-alive-and-liveness) states the liveness rule.

## Firmware commands

A **firmware command** is one that the Printer sends on to the printer firmware to carry out: G-code, motion, heating, fans and lights, job control, a print start, a filament change, a calibration run. Which commands these are depends on the Printer; `print.gcode_line` always is one. A command the Printer carries out itself, such as a file command, a slot edit or a setting it keeps, is not, and neither is one whose reply carries data from the firmware, such as [`print.extrusion_cali_get`](05-commands.md#printextrusion_cali_get), which is answered once the Printer has the data.

A command is **successfully sent to the firmware** once the Printer has written the whole of it to its connection with the firmware without an error, or, in a Printer that is its own firmware, once it has queued the command to run. The firmware need not have started the command, finished it or answered it.

Firmware may report a command's result only when the whole macro, homing or script has finished, and a heat-and-wait, a homing or a resume that reheats the nozzle and purges can take minutes. The reply to a firmware command therefore says whether the command was successfully sent to the firmware, and nothing about how it ends:

| What happened | Reply |
|---|---|
| The Printer refused the command by its own checks: a missing or invalid field, the job state, an axis that is not homed | `-19`, or the code the command's entry gives |
| The firmware is not connected, or the connection broke before the whole command was written | `-6020` |
| The Printer could not send the command to the firmware, or could not check whether it may | `-4` |
| The command was successfully sent to the firmware | `0` |

- The Printer MUST reply as soon as the command was successfully sent to the firmware. It MUST NOT wait for the firmware's result.
- A failure reply means that the command was not sent to the firmware and never will be. A Printer that cannot send a command within the reply time MUST drop it for good before it answers, and MUST NOT send a command that it has answered as a failure.
- When the connection to the firmware breaks before the whole command was written, the command was not sent, and the reply is `-6020`. Only a Printer that cannot rule out that the firmware received the whole command treats it as sent: it answers `0`, then reports `-6020` in a `command.result` ([Outcome after the reply](#outcome-after-the-reply)).
- The Printer SHOULD send commands to the firmware in the order they arrive, whichever client they come from, and SHOULD NOT hold one back until an earlier one has ended: the firmware runs the commands it receives in order. A command that waits for nothing from the firmware, such as a read or a file command, SHOULD NOT wait behind one that does.
- The Printer checks a command against the state at the time it handles it, not the state an earlier command will leave. A client that homes an axis and then moves it waits until `home_state` leaves `"homing"`.

## Outcome after the reply

Status shows how most commands end: `gcode_state` for a pause, a resume, a stop or a print start, `home_state` and `homed_axes` for a homing, the reported target for a temperature. Status does not say which command failed or why, and shows nothing of how a script ended. For these the Printer publishes the event [`command.result`](05-commands.md#eventcommandresult), which names the command in its `outcome` object and gives its `result`, and for a failure the firmware's `reason`:

- It MUST publish one when a command it answered with `result` `0` then fails: with `-4` when the firmware or storage failed it, and with `-6020` when the firmware disconnected or restarted before the command ended.
- It MUST publish one when a `print.gcode_line` script it answered with `result` `0` ends, whether the script succeeded or failed, because no status field shows its end. The event carries the script's console output, which a failure MAY leave out.
- It SHOULD NOT publish one for any other command that succeeds.

A command whose purpose is to stop or restart the firmware has done what it asked once it has stopped or restarted it, whatever the firmware answers then: `print.emergency_stop`, a script with `M112` or a firmware restart, or `upgrade.upgrade_confirm`. The Printer reports none of them as a failure for it, and the event of such a script carries `0`.

Each command gets at most one `command.result`, after its reply.

- A command that starts something long, such as a print start, a drying, a calibration run or an update, has succeeded once status shows it running. A fault after that is the run's own: it shows in status, for a job in `gcode_state` and `print_error`, and the Printer SHOULD NOT report it as a `command.result` as well.
- A `command.result` does not set or clear status `print_error` or `hms`, as a reply does not.
- The event is delivered like any other message on the report topic, neither retained nor sent again, so a client that was not connected, or that connects to a Printer service that has restarted, never receives it. A client MUST NOT depend on it to become usable again after a command.
- Every subscriber receives the event, and another client may use the same `sequence_id` ([`sequence_id`](#sequence_id)). A client takes it for its own command only when `outcome` carries the namespace, `command` and `sequence_id` of a command that it sent, that was answered with `result` `0`, and that has had no `command.result` yet. Two clients that have the same command under the same `sequence_id` waiting at once cannot tell their events apart, as they cannot tell their replies apart.

A script that waits for heat, answered at once, and a homing that fails behind it:

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    participant Firmware
    Client->>Printer: gcode_line "M109 S220" (20023)
    Printer->>Firmware: M109 S220 (waits for heat)
    Printer-->>Client: 20023 result 0
    Client->>Printer: home (20024)
    Printer->>Firmware: G28 (waits behind the script)
    Printer-->>Client: 20024 result 0
    Firmware-->>Printer: M109 ended
    Printer-->>Client: event command.result, 20023 result 0, output
    Firmware-->>Printer: homing failed
    Printer-->>Client: event command.result, 20024 result -4, reason
```

## Retries, duplicates and idempotency

This is the one rule for repeated requests; the other chapters refer to it:

- A Printer executes every request it receives. Repeated `sequence_id`s are normal: a Slicer may begin anywhere in `20000`–`29999` at each launch, wraps within that band and may reuse the same ids on every connection.
- A Printer MUST NOT answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` or `info.get_print_history` from a cache. Every such request gets the current state.
- A Printer MAY suppress an exact repeat of an Action or Job-start command (same namespace, `command` and `sequence_id`) by replaying its first reply, but only for a repeat that arrives on the same LAN session within a few seconds of the first, and never more than 10 s after it. It MUST NOT suppress anything across LAN sessions.

The command classes:

| Class | Commands | Safe to repeat |
|---|---|---|
| Read | `pushing.pushall`, `info.get_version`, `info.get_capabilities`, `info.get_print_history`, `files.space`, `files.list`, `files.metadata` | Yes |
| Set-point | `set_bed_temp`, `set_nozzle_temp`, `set_ctt`, `print_speed`, `print_option`, `ledctrl`, `camera.*`, `xcam.*`, `system.set_*` | Yes, by target value |
| Action | `pause`, `resume`, `stop`, `xyz_ctrl`, `home`, `set_extrusion_length`, `motors_off`, `gcode_line`, `ams_change_filament`, `skip_objects`, `info.delete_print_history` | No |
| Job start | `project_file`, `gcode_file` | No |

## Value conventions

| Kind | Encoding |
|---|---|
| Temperatures | Degrees Celsius, JSON number (the Slicer sends integers). |
| Lengths and distances | Millimetres, JSON number. |
| Speed level (`print.print_speed`) | **String** `"1"`–`"4"`. |
| Nozzle diameter in calibration commands | **String** of a decimal number of millimetres, such as `"0.4"`; `"0"` when the sender has no diameter to give. |
| Calibration coefficients inside `filaments[]` (`k_value`, `n_coef`, `max_volumetric_speed`, `def_flow_ratio`) | **Strings** of decimal numbers. |
| Device error codes (`err`) | **String**. `system.uiop` carries 8 upper-case hex digits (`"0300400C"`); the error-dialog commands `print.resume`, `print.stop`, `print.ignore` and `print.idle_ignore` carry the same code in decimal (`"50348044"`). |
| Colours (`tray_color`) | **String** `RRGGBBAA`, 8 hex digits. |
| Booleans | JSON `true` / `false`. |
| Enumerations | Lower-case strings as listed per command (`"enable"`, `"on"`, `"720p"`). |
| Feeder addresses | `ams_id` and `slot_id` integers, always as a pair; `ams_id` 255 − n addresses tool n's external spool, 255 down to 241 ([Slot identity](06-filament.md#slot-identity)). |

A Printer SHOULD accept a numeric string where an integer is expected and `0`/`1` where a boolean is expected, because clients mix both forms, except where a field's definition says otherwise: `since`, `until` and `offset` of `info.get_print_history`, and `since` and `until` of `info.delete_print_history`, take only JSON integers, and `all` takes only `true` ([`info.get_print_history`](05-commands.md#infoget_print_history), [`info.delete_print_history`](05-commands.md#infodelete_print_history)).

A field that has no value is left out. Neither side sends `null` for a field unless that field's definition allows it, as the capability flags and the topology field `unit_name` do ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), [Units](06-filament.md#units)): a client may ignore the rest of a report in which a field it reads carries an unexpected `null`.

## Timestamps

- A status report MAY carry `t_utc`, an integer of **milliseconds** since the Unix epoch, at the **top level** of the message, beside `print`, like the optional metadata of the [envelope](#envelope): `{"print":{"command":"push_status","msg":1,"print_percent":26},"t_utc":1763020800000}`. A client reads it only there. It is informational: a Slicer timestamps messages on arrival ([`print.push_status`](04-status-reporting.md#printpush_status)). A client may stop reading a report whose `t_utc` is not a number, so a Printer MUST send it as an integer.
- File times (`modified` in `files.list` entries and the `files.metadata` reply, [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)) are **seconds** since the Unix epoch, JSON number.
- Requests and replies carry no timestamp.

## Size limits

| Limit | Value | Where enforced |
|---|---|---|
| Any MQTT packet or WebSocket message on the LAN | at most 16 MiB | Slicer drops the connection on a larger one ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)) |
| Any reply, status report or event | under 64 KiB serialized | Printer: a reply that would not fit is answered with `result` `-1`, except the replies with limits of their own below; a status report that would not fit is dropped, and a `command.result` drops lines of its `output` (below) |
| `files.list` reply | within 56 KiB serialized, entries dropped from the end and `truncated` set | Printer ([Listing a directory](07-files-and-print-jobs.md#listing-a-directory)) |
| `info.get_print_history` reply | `info` object within 48 KiB serialized, `jobs` ended early and `truncated` set | Printer ([`info.get_print_history`](05-commands.md#infoget_print_history)) |
| `paths` of a `files.delete` or `files.metadata` request | entries at most 48 KiB together, written as JSON strings the way the Printer's replies write them | Printer: a request over it is refused whole with `-19` ([File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers)) |
| `files.metadata` reply with `paths` | under 64 KiB serialized, the files the Printer does not reach listed in `deferred` | Printer ([Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files)) |
| `files.delete` reply with `paths` | under 64 KiB serialized, `reason` shortened or left out, never `failed` | Printer ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files)) |

On the LAN a Printer MUST NOT send an MQTT packet or a WebSocket message larger than 16 MiB: a Slicer drops a connection that carries one ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)). A Printer MUST keep every reply, status report and event under 64 KiB serialized, so that every client can buffer any message with one bounded size. A Printer whose reply would exceed that limit SHOULD send instead a reply for the same namespace, `command` and `sequence_id`, with `result` `-1` and a short `reason`, so the sender is still answered ([Error model](#error-model)); a status report over the limit is dropped instead of published, and a `command.result` over it leaves out lines of its `output` and sets `output_truncated`. The `files.list` and `info.get_print_history` replies have tighter limits of their own within the 64 KiB, which the Printer meets by ending the list of entries or jobs early rather than by failing. A `files.metadata` reply with `paths` meets the 64 KiB in the same way, by deferring the files it does not reach, and a `files.delete` reply with `paths` by shortening `reason`, never `failed`. Neither is answered `-1` for its size, because a request whose `paths` come to more than 48 KiB is refused with `-19`.

## Implementation checklist

- [ ] Parse exactly one known namespace key; ignore other top-level keys.
- [ ] Require a string `command` and a digit-string `sequence_id`. Execute no malformed request: answer a `sequence_id` sent as a whole number with `result -19`, and drop messages without a `command`, without a `sequence_id`, or with any other `sequence_id` that is not a digit string.
- [ ] Number every status report of state you originate from one counter in `30000`–`999999999`, normally one value per report, and leave `sequence_id` off the idle keep-alive.
- [ ] Reply once per request on the report topic with `command`, echoed `sequence_id`, `result` (`0`, or a negative code on failure); `reason` is optional.
- [ ] Do not echo request parameters in replies, except the stored slot in a `print.ams_filament_setting` success reply (SHOULD) and `control` or `resolution` in a `camera.*` reply (MAY).
- [ ] Use `-19` for rejected requests, `-4` for firmware or storage failures, `-1` for unavailable subsystems, and `-6020` when the firmware is disconnected. Send a related device condition in `err_code`, and never let it choose the `result`.
- [ ] Answer unknown commands and inbound `push_status` with `result -19`.
- [ ] Ignore unknown request fields; accept numeric strings and `0`/`1` booleans except where a field takes only JSON integers or another value.
- [ ] Execute one client's commands in arrival order, let `print.emergency_stop` and `M112` bypass any queue and any command rate limit, and reply within 10 s.
- [ ] Answer a firmware command with `result` `0` as soon as it was successfully sent to the firmware, without waiting for the firmware's result, and with a failure only when it was not sent and never will be.
- [ ] Publish `command.result` after the reply when a command then fails (`-4`, or `-6020` when the firmware disconnected or restarted), and when a `print.gcode_line` script ends, with its `output`; at most one per command, and none for another command that succeeds.
- [ ] Execute every request. Never answer `pushing.pushall`, `info.get_version`, `info.get_capabilities` or `info.get_print_history` from a cache; suppress a repeated action only within one LAN session and a few seconds (at most 10 s).
- [ ] If you send `t_utc` (milliseconds, an integer), put it at the top level of a status report, beside `print`.
- [ ] Never send an MQTT packet or a WebSocket message over 16 MiB on the LAN. Keep every reply, status report and event under 64 KiB serialized: `files.list` within 56 KiB, `info.get_print_history` within 48 KiB with `jobs` ended early and `truncated` set, a `files.metadata` reply with `paths` by deferring files, and a `files.delete` reply with `paths` by shortening `reason`, never `failed`. Send any other reply that would not fit as a reply with `result` `-1` instead, drop a status report that would not fit, and drop lines of a `command.result`'s `output`.
