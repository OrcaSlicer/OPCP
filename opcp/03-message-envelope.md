# Message envelope and conventions

Part of the [Orca Printing Communication Protocol](README.md) specification.

Every OPCP message is one UTF-8 JSON object, carried in one MQTT message ([Transport stack](02-lan-connection.md#transport-stack)). A Client publishes its requests on the request topic. The Printer publishes replies, status reports, manifest pushes and events on the report topic ([Topics and QoS](02-lan-connection.md#topics-and-qos)).

This chapter defines the envelope that these messages share, how a reply is matched to its request and what it says, how failures are reported, in which order requests are handled, what happens to a repeated request, and the value, time and size conventions of every message. It applies from level 2 ([What a printer has to implement](README.md#what-a-printer-has-to-implement)).

## Envelope

A message is a JSON object with one **namespace key**. The value of that key is an object whose `command` field names the operation.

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

- A sender MUST put exactly one key from the namespace table below in each message. A receiver MUST ignore every other top-level key that it does not know, so a sender MAY put optional metadata beside the namespace key, such as `t_utc` on a status report ([Timestamps](#timestamps)).
- A sender MUST send the namespace value as an object with a non-empty string `command`. The `event` namespace is the exception: it carries `event`, the name of the event, instead of `command` and has no `sequence_id`.
- The fully qualified command name is `<namespace>.<command>`, for example `print.pause`. The same command name in two namespaces is two different commands.
- Namespace and command names are case-sensitive: `PRINT` is not a namespace, and `SET_BED_TEMP` is an unknown command.

A request travels Client → Printer, and its reply returns Printer → Client in the same namespace. `pushing.pushall` is the exception: a status report, in `print`, answers it.

| Namespace | Requests | Sent by the Printer on its own |
|---|---|---|
| `pushing` | the request for a full snapshot (`pushall`) | — |
| `info` | versions, the capability manifest, the print history | manifest pushes |
| `print` | job control, motion, temperature, fans, filament, calibration | status reports (`push_status`) |
| `system` | lights, printer options and commands for extensions (`ext_cmd`) | — |
| `camera` | recording, timelapse, resolution, print snapshots, timelapse storage | — |
| `xcam` | AI-detection modules | — |
| `upgrade` | firmware update | — |
| `files` | printer file storage: free space, listing, metadata, and deleting, moving and organising files | — |
| `event` | — | service availability |

A Printer knows every namespace of this table, whatever levels it implements.

## `sequence_id`

`sequence_id` correlates a reply with its request.

| Rule | Detail |
|---|---|
| Type | A JSON **string** of one or more decimal digits (`"20007"`, never `20007`). A Client MUST send this form; [Malformed requests](#malformed-requests) gives what a Printer does with any other. |
| Required | On every request and every reply. Events and manifest pushes have none. The rules for status reports are below. |
| Echo | A Printer MUST repeat the request's namespace, `command` and `sequence_id` unchanged in its reply. |
| Length | Any number of digits. A Printer MUST accept and echo a `sequence_id` whatever its length. |

A Printer SHOULD give each status report of state a `sequence_id` that it chooses itself, in the **Printer band** `30000`–`999999999`. The [idle keep-alive](02-lan-connection.md#keep-alive-and-liveness) reports no state: a Printer SHOULD send it without a `sequence_id`.

A receiver MUST NOT discard an otherwise valid `print.push_status` solely because its `sequence_id` is absent, repeated, out of order or outside the Printer band, nor an idle keep-alive solely because it carries one. It MUST NOT treat a repeated value as a duplicate, and MUST NOT infer order or loss from the values.

A `sequence_id` is not unique: the same value can come from several Clients, and from one Client more than once. The namespace, the `command` and the `sequence_id` of a reply together name the request it answers, so two Clients that send the same command under the same number cannot tell their replies apart. [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) says what a Printer does with a repeated one.

## Message classes

| Class | Direction | Recognised by |
|---|---|---|
| Request | Client → Printer, request topic | namespace + `command` + `sequence_id`, no `result` |
| Reply (success or failure) | Printer → Client, report topic | same namespace and `command` as the request, echoed `sequence_id`, a `result` field |
| Status report | Printer → Client, report topic | `print.command == "push_status"`, `msg` `0` (full snapshot) or `1` (diff), no `result` |
| Event | Printer → Client, report topic | `event.event` string, no `command` |
| Manifest push | Printer → Client, report topic | `info.command == "get_capabilities"`, `result` `0`, no `sequence_id`: a new manifest no request asked for ([Manifest lifetime](04-status-reporting.md#manifest-lifetime)) |

In `print`, `result` tells a reply from a status report: a reply always carries it and a status report never does. The `-19` that answers a `push_status` sent to the Printer is therefore a reply, although its `command` is `push_status`. This chapter defines only the envelope of a status report; its fields and the rules of snapshots and diffs are in [`print.push_status`](04-status-reporting.md#printpush_status).

An event:

```json
{"event":{"event":"client.disconnected"}}
```

## Reply fields

A Printer MUST send exactly one reply, on the report topic, to every request that is not [malformed](#malformed-requests); that section says which malformed requests get an error reply. There are two exceptions. A `pushing.pushall` is answered by a full status report instead, and a request that the Printer drops because it is over one of its bounds on commands gets no reply ([Rate limiting](11-security.md#rate-limiting)). Every Client receives every reply, whichever Client sent the request ([Multiple clients and flow control](02-lan-connection.md#multiple-clients-and-flow-control)).

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | Yes | The request's command name. |
| `sequence_id` | string | Yes | The request's `sequence_id`, unchanged. |
| `result` | integer | Yes | `0` for success, a negative code of the [error table](#error-model) for failure. Success means that the Printer carried the command out, unless the command's own section says otherwise; for a [firmware command](#firmware-commands) it means that the command was successfully sent to the firmware. |
| `reason` | string | No | Text for people, on success or failure. A Printer MUST NOT put an absolute path on its host in it, because every Client receives it. |
| `err_code` | integer | No | A device condition related to this request, on success or failure, in the layout of [Device conditions](14-error-identifiers.md#device-conditions). `result` alone gives the outcome of the request: a Printer MUST NOT choose it by such a condition, and MUST NOT set or clear status `print_error` or `hms` by a reply's outcome. |
| command data | any | Per command | Result data (`module`, `free_bytes`, `entries`, …) as the command's definition gives it ([Command reference](05-commands.md)). |

A **plain ack** is a reply with `result` `0` and no command data.

Success reply:

```json
{"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
```

Error reply:

```json
{"print":{"command":"xyz_ctrl","sequence_id":"20013","result":-19}}
```

Error reply with a device condition:

```json
{"print":{"command":"set_ctt","sequence_id":"20014","result":-19,"err_code":50384898}}
```

Rules:

- A reply carries the reply fields its command defines, for example `nozzle_diameter` in the `print.extrusion_cali_get` reply. A Printer SHOULD NOT repeat other parameters of the request in it: a repeated parameter has no defined meaning, and a Client can take it for the value now in effect.
- A Printer MAY send the replies to different requests in any order. A Client MAY send a request before the reply to an earlier one has arrived.

## Error model

`result` gives the outcome of a request. A Printer MUST report a failure with one of the negative codes of this table, and a receiver MUST treat any nonzero `result` it does not know as a failure.

| `result` | Meaning |
|---|---|
| `0` | Success ([Reply fields](#reply-fields)). |
| `-19` | The Printer refused the request: an unknown or unsupported command, a missing or invalid field, a file not found, a capability it lacks, an action not allowed in its current state, or a `sequence_id` sent as a whole number. |
| `-4` | The firmware or the Printer's storage failed the action, or the firmware failed while the Printer fetched data for the reply. For a [firmware command](#firmware-commands): the Printer could not send the command to the firmware, or could not check whether it may. |
| `-1` | A part of the Printer that the command needs, such as the one that provides the manifest, keeps the settings or updates the firmware, is unavailable or failed, or the reply was too large ([Size limits](#size-limits)). |
| `-6020` | The firmware is not connected to the Printer. |

A Printer SHOULD report a related device condition in `err_code` when one applies; a failure of the request alone has none. [Codes and explanatory text](14-error-identifiers.md#codes-and-explanatory-text) gives the rules for these codes and for `reason`.

### Malformed requests

A Printer MUST NOT execute a malformed request, and SHOULD treat one as the table says. Every reply carries a `sequence_id` of decimal digits, so a request that gives the Printer none to echo gets no reply.

| Request | Printer behaviour |
|---|---|
| Not JSON, not an object, no known namespace key (`{}`, `{"bogus":{…}}`, `{"PRINT":{…}}`), or more than one known namespace key | Dropped, no reply. |
| Namespace value not an object, or `command` missing (as in an `event` object), empty or not a string | Dropped, no reply. |
| `sequence_id` absent | Dropped, no reply. |
| `sequence_id` a JSON number that is a whole number of zero or more (`21001`) | Error reply, `result` `-19`, with `sequence_id` the number's digits as a string (`"21001"`). |
| `sequence_id` any other value that is not a string of decimal digits (`null`, `""`, `"abc"`, `"-5"`, `-5`, `2.5`, `true`) | Dropped, no reply: it has no digits to echo. |

A command the Printer does not implement and a `print.push_status` sent to the Printer are not malformed: each gets an error reply ([Unknown fields and forward compatibility](#unknown-fields-and-forward-compatibility)).

The reply to a `print.pause` whose `sequence_id` is the number `21001`:

```json
{"print":{"command":"pause","sequence_id":"21001","result":-19,"reason":"sequence_id must be numeric string"}}
```

A request that succeeds, followed by an unknown command, a numeric `sequence_id` and a missing `sequence_id`:

```mermaid
sequenceDiagram
    participant Client
    participant Printer
    Client->>Printer: {"print":{"command":"set_bed_temp","sequence_id":"20012","temp":60}}
    Printer-->>Client: {"print":{"command":"set_bed_temp","sequence_id":"20012","result":0}}
    Printer-->>Client: push_status msg=1 (bed_target_temper: 60)
    Client->>Printer: {"print":{"command":"teleport","sequence_id":"20013"}}
    Printer-->>Client: result -19, "unsupported command"
    Client->>Printer: {"print":{"command":"pause","sequence_id":20014}}
    Printer-->>Client: result -19, "sequence_id must be numeric string"
    Client->>Printer: {"print":{"command":"pause"}}
    Note over Printer: no sequence_id: dropped, no reply
```

## Unknown fields and forward compatibility

- A receiver MUST ignore every field it does not know, in a request, a reply, a status report or the capability manifest. The section that defines a field can make an exception. For example, a Printer refuses a print start that carries a non-empty `filament_mapping` ([Mapping rules](06-filament.md#mapping-rules)) or a job option ([Job options](07-files-and-print-jobs.md#job-options)) that it does not support.
- New fields and new commands are additive ([Compatibility within 1.x](12-versioning.md#compatibility-within-1x)). The flags of the capability manifest say which optional features a Printer has, and the Gate column of the [command summary](05-commands.md#summary) names the commands that depend on one.
- A Printer MUST answer every command it does not implement, in a namespace it knows, with `result` `-19`. That includes a gated command whose gate it does not meet ([Command gating](04-status-reporting.md#command-gating)), a command for a capability it lacks and a command this protocol does not define.
- A Printer MUST answer a `print.push_status` sent to it with `result` `-19`.

## Ordering and timeouts

- A Printer SHOULD handle one Client's commands in the order they arrive. A firmware command counts as handled once it was successfully sent to the firmware ([Firmware commands](#firmware-commands)).
- A Printer MAY handle a command that needs nothing from the firmware, such as a read or a file command, before an earlier one that does. The entry of [`print.emergency_stop`](05-commands.md#printemergency_stop) gives the other exception to arrival order.
- A Printer SHOULD send the reply to a request within 10 s. These 10 s are the **reply time**.
- For a command whose work can outlast the reply time, the command's own section says what the Printer then does ([Deleting several files](07-files-and-print-jobs.md#deleting-several-files), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files), [`info.delete_print_history`](05-commands.md#infodelete_print_history), [`camera.ipcam_delete_oldest_timelapse`](08-camera.md#cameraipcam_delete_oldest_timelapse)).

A reply that does not come says nothing about its request: the Printer can have dropped the request, for example because it was over a bound ([Rate limiting](11-security.md#rate-limiting)), or it carried the request out and the reply was lost. [Retries, duplicates and idempotency](#retries-duplicates-and-idempotency) gives the rule for sending one again.

## Firmware commands

A **firmware command** is one that the Printer hands to the firmware to carry out: G-code, motion, heating, fans and lights, job control, an emergency stop, a print start, a filament change, a calibration run. Which commands these are depends on the Printer and does not show on the wire; `print.gcode_line` always is one. A command the Printer carries out itself, such as a file command, a slot edit or a setting it keeps, is not, and neither is one whose reply carries data from the firmware, such as [`print.extrusion_cali_get`](05-commands.md#printextrusion_cali_get), which is answered once the Printer has the data.

A command is **successfully sent to the firmware** once the Printer has handed the whole of it to the firmware to run. The firmware need not have started the command, finished it or answered it.

A firmware command can take minutes to end: a heat-and-wait, a homing, a resume that reheats the nozzle and purges. The reply therefore says whether the command was successfully sent to the firmware, and nothing about how it ends:

| What happened | Reply |
|---|---|
| The Printer refused the command by its own checks: a missing or invalid field, the job state, an axis that is not homed | `-19`, or the code the command's entry gives |
| The firmware is not connected, or the connection was lost before the whole command was sent | `-6020` |
| The Printer could not send the command to the firmware, or could not check whether it may | `-4` |
| The command was successfully sent to the firmware | `0` |

- A Printer MUST reply once the command is successfully sent to the firmware, and MUST NOT wait for the firmware's result.
- A Printer MUST answer a firmware command as a failure only when the command was not sent to the firmware and never will be. It MUST NOT send a command to the firmware after the [reply time](#ordering-and-timeouts) has passed, or after it has answered the command as a failure. A Printer that cannot rule out that the firmware received the whole command MUST answer `0`, not a failure.
- A Printer SHOULD NOT hold a firmware command back until an earlier one has ended.
- A Printer judges a command by its state at the time it handles the command, not by the state an earlier command will leave. Status shows when that state is reached ([Outcome after the reply](#outcome-after-the-reply)).

## Outcome after the reply

A command gets one reply, and no message reports how a firmware command ended after it. Status shows the outcome instead:

- What the command changes shows in status: `gcode_state` for a pause, a resume, a stop or a print start, `home_state` and `homed_axes` for a homing, the reported target for a temperature.
- A fault of the printer shows in `print_error` and `hms` ([Errors](04-status-reporting.md#errors)). It names no command.

A command that the firmware refuses or fails after the reply can also change nothing in status and raise no fault, such as a move the firmware refuses or a script with a wrong line. It then shows at most as text in the Printer's [console output](04-status-reporting.md#console-output), which does not say which command it answers either.

Two commands sent while the firmware is busy:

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
    Printer-->>Client: push_status home_state "homing"
    Firmware-->>Printer: homing failed
    Printer-->>Client: push_status home_state "failed"
```

## Retries, duplicates and idempotency

- A Printer MUST treat every request as a new one, to be executed or refused on its own merits, whether or not it has seen its `sequence_id` before. The only exception is the suppression that this list allows.
- A Printer that answers a `pushing.pushall`, an `info.get_version`, an `info.get_capabilities` or an `info.get_print_history` MUST answer it with its current state.
- A Printer MAY suppress an exact repeat of an Action or Job-start command (same namespace, `command` and `sequence_id`) by replaying its first reply, but only for a repeat that arrives on the same LAN session within 10 s of the first. It MUST NOT suppress any other request.
- A Client SHOULD NOT send an Action or Job-start command again on its own because no reply came: if the first one did arrive, the Printer can execute both.
- A request that only reads, such as `files.list`, or that sets a target value, such as `print.set_bed_temp`, is safe to repeat: a second one changes nothing more.

The Action and Job-start commands:

| Class | Commands |
|---|---|
| Action | `print.pause`, `print.resume`, `print.stop`, `print.xyz_ctrl`, `print.home`, `print.set_extrusion_length`, `print.motors_off`, `print.gcode_line`, `print.ams_change_filament`, `print.skip_objects`, `info.delete_print_history`, `system.ext_cmd` |
| Job start | `print.project_file`, `print.gcode_file` |

## Value conventions

A field's own definition gives its type. Where it gives none, a Printer MUST encode the value as this table says.

| Kind | Encoding |
|---|---|
| Temperatures | Degrees Celsius, JSON number. |
| Lengths and distances | Millimetres, JSON number. |
| Booleans | JSON `true` / `false`. |
| Enumerations | Strings, spelled exactly as each field's definition lists them (`"enable"`, `"720p"`, `"RUNNING"`). |

A Printer SHOULD accept a numeric string where an integer is expected and `0`/`1` where a boolean is expected, except where a field's definition says otherwise.

A sender MUST leave out a field that has no value, and MUST NOT send `null` unless the field's definition allows it, as for the capability flags, `unit_name` and the nozzle fields `material` and `flow_class` ([Capability reporting](04-status-reporting.md#capability-reporting-infoget_capabilities), [Units](06-filament.md#units), [Nozzle status](04-status-reporting.md#nozzle-status)). An empty value (`""`, `0`, `false`, `[]`) is a value, not a missing one: a sender sends it where the field's definition or the rules of a diff ask for it ([Full snapshots and diffs](04-status-reporting.md#full-snapshots-and-diffs)).

## Timestamps

- A Printer MAY put `t_utc`, the time it captured the state, in a status report, at the **top level** of the message, beside `print` and not inside it: `{"print":{"command":"push_status","msg":1,"print_percent":26},"t_utc":1763020800000}`. A Printer that sends it MUST send it as an integer, in **milliseconds** since the Unix epoch. Nothing in the protocol depends on its value.
- Other times do not share one unit: some count milliseconds since the Unix epoch and some seconds. Each field's definition gives its unit, for example in [Console output](04-status-reporting.md#console-output), [Listing a directory](07-files-and-print-jobs.md#listing-a-directory) and [`info.get_print_history`](05-commands.md#infoget_print_history).
- This protocol defines no timestamp for a request or a reply itself.

## Size limits

| Limit | Value | Rule |
|---|---|---|
| An MQTT packet or a WebSocket message | at most 16 MiB | A Printer MUST NOT send a larger one; a Client MAY close a connection that carries one. |
| A reply or a status report, serialized | under 64 KiB | A Printer MUST keep each under it, so that a Client can buffer any of them with one bounded size. |

A Printer whose reply would not fit SHOULD send instead a reply for the same namespace, `command` and `sequence_id` with `result` `-1` ([Error model](#error-model)). A status report that would not fit is not published; a Printer leaves entries out of `console` first ([Console output](04-status-reporting.md#console-output)).

Some commands have size limits of their own, which their sections give: [Listing a directory](07-files-and-print-jobs.md#listing-a-directory), [`info.get_print_history`](05-commands.md#infoget_print_history), [File commands and transfers](07-files-and-print-jobs.md#file-commands-and-transfers), [Metadata of several files](07-files-and-print-jobs.md#metadata-of-several-files) and [Deleting several files](07-files-and-print-jobs.md#deleting-several-files).
