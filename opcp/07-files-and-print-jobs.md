# Files and print jobs

Part of the [Orca Printing Communication Protocol](README.md) specification.

This part of the protocol gets a sliced job onto the Printer and runs it: uploading G-code, starting a print, pausing, resuming and stopping it, browsing and managing the files already in the Printer's storage, and handling timelapse videos. An implementer needs it as soon as the Printer should accept work from the Slicer. On the LAN, file bytes travel over HTTP and every command travels over the MQTT session at `ws://<host>:8280/mqtt` ([Addressing](02-lan-connection.md#addressing)), with the topics of [Topics and QoS](02-lan-connection.md#topics-and-qos) and the envelope and reply fields of [Message envelope](03-message-envelope.md#reply-fields). Through the Cloud, file bytes never ride MQTT: the Slicer uploads to the Cloud, and the Printer downloads from a signed URL that the Cloud hands it inside a command.

## What a Printer must do

1. MUST serve the native free-space check and upload on the LAN session's HTTP port ([Native LAN upload](#native-lan-upload)).
2. MUST report `sdcard` in every full snapshot, without which the Slicer refuses to print or send, and `support_send_to_sd: true` ([Storage state](#storage-state-in-printpush_status)).
3. MUST confine every client path to the `gcodes` root, and refuse names the firmware cannot quote safely ([The `gcodes` root](#the-gcodes-root)).
4. MUST answer the native free-space check with available bytes in `free_bytes` ([Native LAN upload](#native-lan-upload)).
5. MUST store each native upload atomically under the name it arrives with, replacing an existing file, and answer `201`, `verify_job.gcode` included ([Native LAN upload](#native-lan-upload), [Connectivity check upload](#connectivity-check-upload)).
6. MUST, on `print.gcode_file`, start the named stored file (plate 1 of a `.gcode.3mf`, with any `filament_mapping` applied), then reply ([Starting a print](#starting-a-print-printgcode_file)).
7. MUST reflect the started job in `print.push_status` promptly, through to `FINISH` or `FAILED`, and SHOULD give in `gcode_file` the path of the file the job started from ([Job status](#job-status-in-printpush_status)).
8. MUST pause, resume and stop the job, and MUST change nothing when a command has nothing to act on ([Job control](#job-control-pause-resume-stop)).
9. MUST answer `files.list`, `files.metadata` and `files.delete`, and SHOULD answer within 10 s, after which the Slicer gives up ([File browser](#file-browser-the-files-namespace)).
10. SHOULD serve thumbnails over HTTP on port 8280 ([Thumbnails over HTTP](#thumbnails-over-http-lan)).
11. MUST, for Cloud printing, download, store and start the file of a `print.project_file` and reply once ([`print.project_file`](#printproject_file-cloud--printer)).
12. MAY answer `files.thumbnails` ([`files.thumbnails`](#filesthumbnails-cloud)), and MAY implement `files.move`, `files.mkdir`, `files.rmdir`, `files.upload` and timelapse ([`files.upload`](#downloading-a-printer-file-through-the-cloud-filesupload-optional), [Timelapse](#timelapse)).

## Endpoints and ports

Native uploads use the same host, port and transport security as the LAN session, normally port 8280. Existing clients use the legacy endpoints on port 80 (443 with TLS); Printers retain those endpoints for compatibility.

| Endpoint | Port | Used for | Required |
|---|---|---|---|
| `GET /files/space` | LAN session port | Native free-space check | MUST |
| `POST /files/upload` | LAN session port | Native G-code upload | MUST |
| `GET /server/files/directory?path=gcodes` | 80 (443 with TLS) | Legacy free-space check | MUST for compatibility |
| `POST /server/files/upload` | 80 (443 with TLS) | Legacy G-code upload | MUST for compatibility |
| `GET /files/thumbnail?root=gcodes&path=…` | 8280 (the MQTT session port) | File browser thumbnails | SHOULD |
| MQTT `print.*`, `files.*` | 8280 (the MQTT session) | Print start, job control, file browser | MUST |

A Printer whose own web server listens elsewhere MUST make the two legacy paths reachable on port 80 (or 443) itself or through a reverse proxy; it MAY serve them on the session port as well. The legacy routes remain available for older clients and other integrations. If deprecated, they remain accepted for at least two minor protocol versions after their replacement is published ([Deprecation](12-versioning.md#deprecation)).

Older Slicers address the legacy upload endpoints to the Printer's host on the default port of the scheme (`http://192.0.2.10/…`), not the LAN session port. New clients use the native endpoints instead.

## A LAN print job

The Slicer prints or sends over the LAN only while the Printer reports usable storage ([Storage state](#storage-state-in-printpush_status)). A LAN print then runs:

1. **Connectivity check.** An upload of `verify_job.gcode`: the same two HTTP requests as steps 2 and 3 ([Connectivity check upload](#connectivity-check-upload)).
2. **Free-space check.** `GET /files/space` on the LAN session port ([Native LAN upload](#native-lan-upload)).
3. **Upload.** `POST /files/upload` on the same port ([Native LAN upload](#native-lan-upload)).
4. **Start.** MQTT `print.gcode_file` naming the uploaded file ([Starting a print](#starting-a-print-printgcode_file)).
5. **Report.** `print.push_status` shows the job until it ends ([Job status](#job-status-in-printpush_status)).

Sending a job to storage without printing it is the same sequence without `print.gcode_file`: the connectivity check, the free-space check and the upload. Printing a stored file is the `print.gcode_file` half alone, with `param` set to the path from `files.list`.

### LAN print sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Note over Slicer,Printer: Connectivity check
    Slicer->>Printer: GET /files/space (session port, access code)
    Printer-->>Slicer: 200 {"free_bytes":…}
    Slicer->>Printer: POST /files/upload (verify_job.gcode, access code)
    Printer-->>Slicer: 201 Created
    Note over Slicer,Printer: Job upload
    Slicer->>Printer: GET /files/space (access code)
    Printer-->>Slicer: 200 free_bytes ≥ file size
    Slicer->>Printer: POST /files/upload file=Cube.gcode (access code)
    Printer-->>Slicer: 201 Created
    Slicer->>Printer: MQTT device/{device_id}/request print.gcode_file param=Cube.gcode
    Printer->>Printer: resolve, refuse if busy, extract .gcode.3mf, apply mapping
    Printer->>Firmware: start file
    Firmware-->>Printer: accepted
    Printer-->>Slicer: MQTT report {"print":{"command":"gcode_file","result":"success"}}
    Printer-->>Slicer: print.push_status gcode_state=RUNNING, subtask_name, mc_percent…
    Printer-->>Slicer: print.push_status gcode_state=FINISH
```

### Upload name

A Printer stores whatever name arrives. The Slicer's upload names are bare names ending in `.gcode`, with no whitespace, `;`, `#`, `*`, `/` or `\`, and `print.gcode_file` then names exactly that file.

### Connectivity check upload

Before a LAN print or store-only send, and when a Printer is added by address, the Slicer verifies the LAN path by uploading a 16-byte text file named `verify_job.gcode`, with the same requests and headers as a real upload. A Printer MUST accept the upload, and MAY hide or remove `verify_job.gcode`; the Slicer leaves it in storage.

## Printer storage

### The `gcodes` root

The Printer exposes one print storage area, the `gcodes` root. Every path in this chapter is relative to it: the upload field `root`, the `param` of `print.gcode_file`, and the `root`/`path` fields of `files.*` commands. A leading `/` is ignored. The Slicer only ever uses `root: "gcodes"`.

A Printer MUST confine every client path to the root:

- never resolve a path outside the root: a path whose `..` segments would leave the root, or that is still absolute after the leading `/` is removed, is rejected or clamped inside the root, and symbolic links that point outside the root are not followed;
- reject an empty path, `.` or a path that contains NUL, CR or LF;
- reject a file whose base name starts with `.` when starting a print (dotfiles are the Printer's own temporary and staging files);
- keep in-flight upload temporaries out of listings.

Names reach the firmware's start command, so the Printer MUST also refuse names that its G-code parser cannot quote safely.

### File types

| Type | Stored | Printable from the Slicer |
|---|---|---|
| `.gcode` | yes | yes |
| `.gcode.3mf` (sliced project) | yes | yes |
| `.3mf` (unsliced project) | yes | no |
| anything else | yes (the upload API stores what it is given) | no |

When asked to print a `.gcode.3mf`, the Printer MUST open the archive and print the sliced G-code inside it, `Metadata/plate_<N>.gcode`. `print.gcode_file` carries no plate number, so the Printer MUST print `Metadata/plate_1.gcode`. What it does when that entry is missing (refuse with `errno -19`, or fall back to another plate) is its own choice.

The Slicer uploads plain G-code under a `.gcode` name. A `.gcode.3mf` reaches the Printer only from other tools, but a Slicer can start one that is stored.

### Storage state in `print.push_status`

The Slicer refuses to print or send over the LAN unless the Printer reports usable storage. Two `push_status` fields gate it. **Required** uses the values of the [field registry](04-status-reporting.md#field-registry): *print* means the Slicer needs the field before it lets the user print or send.

| Field | Type | Required | Description |
|---|---|---|---|
| `sdcard` | boolean | print | `true` when the `gcodes` root can accept a job. A Slicer reads a full snapshot (`msg: 0`, or no `msg`) **without** this field as "no storage", so it MUST be present in every full snapshot. A diff carries it when it changes. |
| `support_send_to_sd` | boolean | print | `true` when the Printer accepts files sent to its storage. It is also read from the `flags` of the `info.get_capabilities` reply; the last value seen wins. |
| `home_flag` | integer | no | A bit field. If present, bits 8–9 override `sdcard`: `0` no storage, `1` normal, `2` abnormal, `3` read-only. A Printer that does not implement this bit field SHOULD omit it. |

There is no MQTT command for disk usage. Free space is read over HTTP, as part of the upload ([Free-space check](#free-space-check)).

## Native LAN upload

The native file endpoints are independent of any Moonraker-compatible API. They use the same host and port as the intended Printer's LAN session: `http` for `ws`, `https` for `wss`. Before a session exists, the Slicer uses the address being verified, not another Printer's active connection.

Both requests MUST carry `X-Api-Key` containing the Printer's nonempty LAN access code. The Printer MUST reject a missing, empty or incorrect code, including from trusted networks. The Printer MUST NOT redirect either request; the client MUST NOT follow redirects with the credential. HTTP without TLS exposes the access code and file to the network; use TLS or a trusted network. Native request failures MUST NOT trigger a fallback to a legacy endpoint. A Printer without native endpoints must be upgraded for a native-only client.

`GET /files/space` returns `200` and JSON `{"free_bytes": <integer>}` with the nonnegative number of bytes available to the service in the `gcodes` root, representable as an unsigned 64-bit integer. The value is advisory and MUST NOT be truncated to 32 bits. The Printer MUST fail the request if it cannot determine available space. The Slicer MUST fail closed if the request fails, the response is malformed, or the available space is smaller than the file.

`POST /files/upload` carries a `multipart/form-data` body containing exactly one file part named `file`. Its filename MUST be a safe bare filename: not empty, `.` or `..`, and without a directory separator or control character. The destination is the `gcodes` root. The Printer MUST accept files up to and including 1 GiB and reject larger files with `413`. It MUST write a temporary file and atomically replace the destination only after the complete upload is accepted, then return `201`. An invalid or interrupted upload that fails before commit MUST leave any existing destination intact. An upload does not start a print; the Slicer starts it separately with `print.gcode_file` only after success.

A connection loss after commit leaves the outcome unknown. The Slicer MUST NOT automatically replay an upload or start a print after an ambiguous failure.

The Printer answers `401` for an incorrect or missing access code, `403` for a disallowed host or origin, `400` for malformed multipart data or an invalid filename, and `413` when a request exceeds the upload limit. It MAY answer `429` when limiting failed authentication attempts. It MUST NOT answer `201` before the file has been committed. The body of a `201` response is not required.

## LAN upload over HTTP

Older Slicers upload with two HTTP requests to port 80 ([Endpoints and ports](#endpoints-and-ports)): a free-space check, then the upload itself. This section describes that legacy interface for compatibility.

### Free-space check

Before every upload the Slicer asks for the `gcodes` directory and reads `result.disk_usage.free`.

```http
GET /server/files/directory?path=gcodes HTTP/1.1
Host: 192.0.2.10
User-Agent: OrcaSlicer/<version>
Accept: */*
```

```http
HTTP/1.1 200 OK
Content-Type: application/json

{"result":{"dirs":[],"files":[{"filename":"Cube.gcode","modified":1763012345,"size":1834512,"permissions":"rw"}],"disk_usage":{"total":15728640000,"used":9437184000,"free":1048576000},"root_info":{"name":"gcodes","permissions":"rw"}}}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `result` | object | yes | Moonraker-style result wrapper. |
| `result.disk_usage.free` | integer | yes | Free bytes in the `gcodes` root. If it is missing, or smaller than the file, the Slicer does not upload. |
| `result.disk_usage.total`, `result.disk_usage.used` | integer | no | Bytes. Not read by the Slicer. |
| `result.dirs`, `result.files`, `result.root_info` | array, array, object | no | Moonraker `get_directory` shape. Not read by the Slicer. |

A `2xx` response MUST carry a JSON body; an empty or non-JSON body fails the job. Any status of 400 or above fails it too. The request carries no credentials.

**Cap the reported value.** A Printer SHOULD report `min(free, 2147483647)`: older Slicers hold `free` in a signed 32-bit integer, where a larger value can wrap, and never upload more than 1 GiB, so the cap loses nothing. A Printer that also serves other Moonraker clients MAY apply the cap only to requests whose `User-Agent` starts with `OrcaSlicer`, in any case, so that their storage gauges show the true value.

### Upload

The Printer MUST write the uploaded file atomically, through a temporary file and a rename, MUST replace an existing file of the same name, and answers `200` or `201`.

```http
POST /server/files/upload HTTP/1.1
Host: 192.0.2.10
User-Agent: OrcaSlicer/<version>
X-Api-Key: <access-code>
Content-Type: multipart/form-data; boundary=------------------------7d1c0f3a9b2e4c55

--------------------------7d1c0f3a9b2e4c55
Content-Disposition: form-data; name="root"

gcodes
--------------------------7d1c0f3a9b2e4c55
Content-Disposition: form-data; name="print"

false
--------------------------7d1c0f3a9b2e4c55
Content-Disposition: form-data; name="file"; filename="Cube.gcode"
Content-Type: application/octet-stream

; generated by OrcaSlicer
G28
…
--------------------------7d1c0f3a9b2e4c55--
```

| Form field | Type | Required | Description |
|---|---|---|---|
| `root` | string | yes | Always `gcodes`. |
| `print` | string | yes | Always `"false"`: the Slicer starts the print separately with `print.gcode_file`. A Printer MAY honour `"true"` for other Moonraker clients. |
| `file` | file part | yes | The G-code. The part's `filename` is the name to store, a bare name with no directory. Content type `application/octet-stream`. |
| `path` | string | no | Moonraker subdirectory field. Never sent by the Slicer. |

The Slicer sends the fields in the order `root`, `print`, `file`. A Printer SHOULD still accept fields after the file part, because other Moonraker clients send them that way.

| Header | Required | Description |
|---|---|---|
| `X-Api-Key` | no | The Slicer sends the printer's LAN access code here when it has one. A Printer MAY require this key to equal its access code on the upload. The free-space check and the thumbnail requests carry no key at all, so a Printer MUST serve those to its local network without a key. |

```http
HTTP/1.1 201 Created
Content-Type: application/json
Location: /server/files/gcodes/Cube.gcode

{"item":{"path":"Cube.gcode","root":"gcodes","size":1834512,"modified":1763012345,"permissions":"rw"},"print_started":false,"print_queued":false,"action":"create_file"}
```

The Slicer only checks the status: `200` or `201` is success, and anything else, including a failed connection, fails the job with an upload error. The response body is the Moonraker shape and SHOULD be sent for other clients.

| Limit | Value | Notes |
|---|---|---|
| File size | 1 GiB | The Slicer refuses larger files before connecting. A Printer accepts at least 1 GiB. |
| Progress | client-side only | The Printer reports nothing during an upload. |
| Cancel | connection close | The Printer MUST discard a partial upload. |

## Starting a print: `print.gcode_file`

`print.gcode_file` starts a file that is already in the `gcodes` root. The Slicer sends it after a LAN upload, and to start a file already stored.

### What the Printer does

1. Resolve `param` inside `gcodes` under the [confinement rules](#the-gcodes-root). If the file does not exist, answer an error. The Printer MUST NOT fall back to whatever file the firmware might find under that name.
2. Refuse the start while a job is loaded: `gcode_state` `PREPARE`, `RUNNING`, `PAUSE` or `SLICING`. The Slicer itself counts these states as printing and sends no print in them, but other clients may.
3. If the file is a `.gcode.3mf`, extract plate 1's G-code ([File types](#file-types)).
4. Apply `filament_mapping`, if present, before the start ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)).
5. Start the print, then answer.

### Request

```json
{
  "print": {
    "command": "gcode_file",
    "sequence_id": "1763012345678901234",
    "param": "Cube.gcode",
    "filament_mapping": [
      { "filament_index": 0, "ams_id": 0, "slot_id": 2 },
      { "filament_index": 2, "ams_id": 255, "slot_id": 0 }
    ]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `"gcode_file"` |
| `sequence_id` | string | yes | Decimal digits. |
| `param` | string | yes | Path of the file relative to `gcodes`; subdirectories are allowed. The Slicer strips a leading `/`. |
| `filament_mapping` | array of objects | no | Per-print filament-to-slot assignment ([Per-print filament mapping](06-filament.md#per-print-filament-mapping)). Omitted when nothing is mapped. |
| `filament_mapping[].filament_index` | integer | yes | Position of the filament in the job's filament list (the `T<n>` number). Unused filaments are left out, never re-numbered. |
| `filament_mapping[].ams_id` | integer | yes | 0–255. `255` with `slot_id` `0` is the external spool. |
| `filament_mapping[].slot_id` | integer | yes | 0–255 |

`print.gcode_file` carries only these fields: version 1.1 defines no job options (bed levelling, flow calibration, timelapse recording, plate choice). A Printer that needs such behaviour takes it from the G-code.

### Reply

The success reply means the firmware accepted the start:

```json
{"print":{"command":"gcode_file","sequence_id":"1763012345678901234","result":"success","errno":0}}
```

```json
{"print":{"command":"gcode_file","sequence_id":"1763012345678901234","result":"fail","errno":-19,"reason":"cannot start a print while the printer is printing"}}
```

| Condition | `errno` | Retry |
|---|---|---|
| `param` missing or empty | -19 | no |
| Name escapes the root, is a dotfile, or contains control or reserved characters | -19 | no |
| File not in the `gcodes` root, or staging/extraction failed | -19 | no |
| A job is preparing, running or paused | -19 | no |
| Mapping invalid, or not supported by the Printer | -19 | no |
| Print state unknown, firmware refusal or error, or start outcome ambiguous | -4 | yes |
| Command not supported | -19 (`reason: "unsupported command"`) | no |

The Slicer does not wait for this reply. Progress after the start is visible only through `print.push_status` ([Job status](#job-status-in-printpush_status)), so a Printer MUST reflect a started print in its status promptly.

## Job status in `print.push_status`

The status chapter owns the full [field registry](04-status-reporting.md#field-registry). These fields are the ones that show a job's life:

| Field | Type | Description |
|---|---|---|
| `gcode_state` | string | `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` |
| `mc_percent` | integer | 0–100 |
| `mc_remaining_time` | integer | Minutes |
| `subtask_name` | string | Name of the printing file, shown verbatim as the task name |
| `gcode_file` | string | Path of the printing file |
| `layer_num`, `total_layer_num` | integer | Current and total layer |
| `print_error` | integer | Non-zero on a print fault |
| `gcode_file_prepare_percent` | string | Optional download/prepare progress. The Slicer reads it only as a string (`"42"`); a JSON number makes it throw while parsing the report, so it MUST NOT be sent as a number. Read while `gcode_state` is `PREPARE`. |

`gcode_file` SHOULD be the path, relative to the `gcodes` root, of the file the job was started from, not a private staging copy, and MUST resolve in [`files.thumbnails`](#filesthumbnails-cloud) and [`files.metadata`](#filesmetadata) while the job is loaded: a client fetches the job's thumbnail by it. `subtask_name` SHOULD be that file's name.

| Event | `gcode_state` sequence |
|---|---|
| Print accepted | `IDLE`, `FINISH` or `FAILED` → (`PREPARE`) → `RUNNING` |
| Completed | `RUNNING` → `FINISH` |
| Paused / resumed | `RUNNING` → `PAUSE` → `RUNNING` |
| Stopped or failed | `RUNNING`/`PAUSE` → `FAILED` |

## Job control: pause, resume, stop

`print.pause`, `print.resume` and `print.stop` act on the current job:

| Command | Printer action | Reply | Status effect |
|---|---|---|---|
| `pause` | Pause the running job | `success` once the firmware paused | `gcode_state` → `PAUSE` |
| `resume` | Resume a paused job | `success` once resumed | `gcode_state` → `RUNNING` |
| `stop` | Cancel the running or paused job | `success` once cancelled | `gcode_state` → `FAILED` |

Which command acts in which `gcode_state`, and what the Printer replies:

| `gcode_state` | `pause` | `resume` | `stop` |
|---|---|---|---|
| `RUNNING` | Pauses: `success`, then `PAUSE` | Nothing to act on | Cancels: `success`, then `FAILED` |
| `PAUSE` | Nothing to act on | Resumes: `success`, then `RUNNING` | Cancels: `success`, then `FAILED` |
| `IDLE`, `FINISH`, `FAILED` | Nothing to act on | Nothing to act on | Nothing to act on |

The reply comes before the status change: send the reply, then the status report with the new `gcode_state`. When the firmware has not finished the action within the reply time, the reply is an ack with `"running": true`, and the status change follows when the firmware finishes ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)). Where the command acts and the firmware refuses it, the reply is `result: "fail"`, `errno: -4` and the firmware's reason. These are action commands: the Printer MUST NOT repeat them on its own, and the Slicer does not retry them. The rule for repeated requests is in [Retries, duplicates and idempotency](03-message-envelope.md#retries-duplicates-and-idempotency).

*Nothing to act on* (pause outside `RUNNING`, resume outside `PAUSE`, stop with no job running or paused): the command MUST leave the job and the state unchanged, and MUST NOT change what a later command does. It SHOULD be answered `fail` with `errno -19` and a `reason`, since nothing ran ([Input validation](11-security.md#input-validation-and-path-confinement)). The Slicer never reads the reply, so a Printer that answers `success` still interoperates.

```json
{"print":{"command":"pause","param":"","sequence_id":"20017"}}
```

```json
{"print":{"command":"resume","param":"","sequence_id":"20018"}}
```

```json
{"print":{"command":"stop","param":"","sequence_id":"20019"}}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `command` | string | yes | `pause`, `resume` or `stop` |
| `param` | string | no | Always `""`; ignore it. |
| `sequence_id` | string | yes | Decimal digits |
| `job_id` | string | no | Sent with `resume` and `stop` after a device error, as status `job_id` or `""` ([Error dialog](05-commands.md#error-dialog)); ignore it. |

```json
{"print":{"command":"pause","sequence_id":"20017","result":"success","errno":0}}
```

Clients send these commands on the LAN session and through the Cloud alike, and can send them in any state.

```mermaid
sequenceDiagram
    participant Slicer
    participant Printer
    participant Firmware
    Slicer->>Printer: print.pause {param:"", sequence_id:"20017"}
    Printer->>Firmware: pause
    Printer-->>Slicer: pause success
    Printer-->>Slicer: push_status gcode_state=PAUSE
    Slicer->>Printer: print.resume {sequence_id:"20018"}
    Printer->>Firmware: resume
    Printer-->>Slicer: resume success
    Printer-->>Slicer: push_status gcode_state=RUNNING
    Slicer->>Printer: print.stop {sequence_id:"20019"}
    Printer->>Firmware: cancel
    Printer-->>Slicer: stop success
    Printer-->>Slicer: push_status gcode_state=FAILED
```

## File browser: the `files` namespace

The `files` namespace lists, describes and manages the files in the Printer's storage, on the LAN session or through the Cloud. Thumbnails go over HTTP on the LAN and through `files.thumbnails` via the Cloud. The Slicer uses it to browse the Printer's storage.

Rules shared by every `files.*` command:

- The request is `{"files":{"command":"<name>","sequence_id":"…",…}}`, and the reply is published on the report topic with the same `command` and `sequence_id` as a **string**. The Slicer matches replies by `sequence_id` only, and drops a reply whose `sequence_id` is missing or not a string.
- `result: "success"` is success. Anything else is a failure.
- The Slicer waits 10 s for a reply, then fails the request.
- Every reply MUST fit in one MQTT packet of at most 64 KiB, because the Cloud closes a Printer connection that sends a larger packet. Each command below has its own budget.
- Errors: `errno -19` for validation errors (`reason` such as `path is required`, `to is required`, `only the gcodes root is writable`, `invalid_root`, `invalid_request`, `unsupported command`), `errno -4` for storage errors. Like every `reason`, these MUST NOT contain absolute host paths ([Reply fields](03-message-envelope.md#reply-fields)).
- Through the Cloud, the user needs viewer access for `list`, `metadata` and `thumbnails`, and operator access for writes. The Cloud forwards `list` and `metadata` only for the `gcodes` and `timelapse` roots, and writes only for `gcodes`.

### `files.list`

```json
{"files":{"command":"list","sequence_id":"1763012345678901301","root":"gcodes","path":""}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | Default `gcodes` |
| `path` | string | no | Directory relative to the root. Default: the root itself. |

```json
{
  "files": {
    "command": "list",
    "sequence_id": "1763012345678901301",
    "result": "success",
    "errno": 0,
    "root": "gcodes",
    "path": "",
    "entries": [
      { "name": "archive", "path": "archive", "is_dir": true, "size": 4096, "modified": 1762900000 },
      { "name": "Cube.gcode", "path": "Cube.gcode", "is_dir": false, "size": 1834512, "modified": 1763012345 },
      { "name": "Vase.gcode.3mf", "path": "Vase.gcode.3mf", "is_dir": false, "size": 2241907, "modified": 1762998000 }
    ],
    "truncated": false
  }
}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `root`, `path` | string | yes | Echo of the listed directory |
| `entries` | array | yes | One directory level, never recursive. Directories first, then files, each sorted by name. |
| `entries[].name` | string | yes | Base name |
| `entries[].path` | string | yes | Path relative to the root, used in later commands |
| `entries[].is_dir` | boolean | yes | `true` for a directory |
| `entries[].size` | integer | yes | Bytes |
| `entries[].modified` | number | yes | Unix seconds; a fraction is allowed |
| `truncated` | boolean | yes | `true` when entries were left out to fit the reply. |

The serialized `entries` array MUST stay under 56 KiB. A Printer drops entries from the end until it fits, and sets `truncated: true`. Version 1.1 defines no paging.

### `files.metadata`

```json
{"files":{"command":"metadata","sequence_id":"1763012345678901302","root":"gcodes","path":"Cube.gcode"}}
```

```json
{"files":{"command":"metadata","sequence_id":"1763012345678901302","result":"success","errno":0,"path":"Cube.gcode","size":1834512,"modified":1763012345,"estimated_time":3725,"filament_total":10500.5,"filament_weight_total":31.6,"bed_temp":60,"nozzle_temp":220}}
```

| Reply field | Type | Required | Description |
|---|---|---|---|
| `path`, `size`, `modified` | string, integer, number | yes | As in `files.list` |
| `estimated_time` | integer | no | Seconds |
| `filament_total` | number | no | Millimetres of filament |
| `filament_weight_total` | number | no | Grams |
| `bed_temp`, `nozzle_temp` | integer | no | First-layer temperatures, °C |

The Printer derives these values from the file. Missing or non-numeric values count as 0. The Slicer writes them into the G-code as comments: the estimated printing time, `filament used [mm]`, `filament used [g]` and the first-layer temperatures.

### `files.delete`, `files.move`, `files.mkdir`, `files.rmdir`

```json
{"files":{"command":"delete","sequence_id":"1763012345678901303","root":"gcodes","path":"Cube.gcode"}}
```

```json
{"files":{"command":"delete","sequence_id":"1763012345678901303","result":"success","errno":0,"path":"Cube.gcode"}}
```

| Command | Extra fields | Required | Description |
|---|---|---|---|
| `delete` | `path` | MUST | Delete one regular file. A directory fails. |
| `move` | `path`, `to` | MAY | Rename or move inside the root. The destination MUST NOT already exist, and its parent directory must. |
| `mkdir` | `path` | MAY | Create a directory, with any missing parents. An existing directory is a success. |
| `rmdir` | `path` | MAY | Remove one empty directory. A regular file, a directory that is not empty, and the root itself fail. |

Writes are allowed in `gcodes` only. Any other `root` answers `errno -19`, `reason: "only the gcodes root is writable"`. The success reply echoes the request's `path` (for `move`, the source). A Printer that does not implement `rmdir` answers it as an unknown command.

### Thumbnails over HTTP (LAN)

The Printer returns the widest thumbnail embedded in the file. For G-code these are the comment blocks that open with `; thumbnail begin WxH len` (PNG), `; thumbnail_JPG begin WxH len` (JPEG) or `; thumbnail_QOI begin WxH len` (QOI) and close with the matching `; thumbnail end`, `; thumbnail_JPG end` or `; thumbnail_QOI end`, with the base64 image on the comment lines between. PNG and JPEG are served as they are. The Slicer cannot decode QOI, so a QOI thumbnail MUST be converted to PNG. For a `.3mf` they are the archive's plate images, or the inline blocks of its plate G-code. The Slicer sends no credentials.

```http
GET /files/thumbnail?root=gcodes&path=Cube.gcode HTTP/1.1
Host: 192.0.2.10:8280
User-Agent: OrcaSlicer/<version>
```

The host and port are those of the MQTT session. `path` is URL-encoded.

| Response | Meaning |
|---|---|
| `200` with the image bytes (`Content-Type: image/png` or `image/jpeg`) | The thumbnail |
| `204 No Content`, or any other `2xx` | The file has no thumbnail |
| `404` | No such file, invalid path or unknown root |
| anything else (`400` for a missing `path`, for example) | An error |

### `files.thumbnails` (Cloud)

Over the Cloud there is no inbound HTTP path to the Printer, so thumbnails ride MQTT, base64-encoded.

```json
{"files":{"command":"thumbnails","sequence_id":"1763012345678901304","root":"gcodes","paths":["Cube.gcode"],"max_width":64,"max_bytes":40960}}
```

| Request field | Type | Required | Description |
|---|---|---|---|
| `root` | string | no | `gcodes` (default). Anything else answers `errno -19`, `reason: "invalid_root"`. |
| `paths` | array of strings | yes | 1–40 non-empty paths of at most 512 characters each. Duplicates are ignored. Otherwise the reply is `errno -19`, `reason: "invalid_request"`. |
| `max_width` | integer | no | Default 64, clamped to 16–512 |
| `max_bytes` | integer | no | Total budget for the base64 `data` strings. Default and maximum 40960. |

```json
{
  "files": {
    "command": "thumbnails",
    "sequence_id": "1763012345678901304",
    "result": "success",
    "errno": 0,
    "root": "gcodes",
    "items": [
      { "path": "Cube.gcode", "size": 1834512, "modified": 1763012345, "width": 48, "height": 48, "content_type": "image/png", "data": "iVBORw0KGgo=" }
    ]
  }
}
```

(The `data` value is shortened.)

| Reply field | Type | Required | Description |
|---|---|---|---|
| `root` | string | yes | `gcodes` |
| `items` | array of object | yes | One item per answered path, in request order (fields below); `[]` when nothing was answered |
| `busy` | boolean | no | `true` when the Printer could not start the request in time; the client asks again shortly |

| Item field | Type | Required | Description |
|---|---|---|---|
| `path` | string | yes | As requested. The Slicer matches the item by `path`. |
| `width`, `height`, `content_type`, `data` | integer, integer, string, string | with an image | `image/png` or `image/jpeg`. `data` is standard base64 (RFC 4648, `+/`, padded). |
| `state` | string | without an image | `none`, `too_large`, `not_found`, `invalid_path` or `error` |
| `size`, `modified` | integer, number | no | Present unless `state` is `not_found` or `invalid_path` |

A Printer picks the largest thumbnail no wider than `max_width`, downscaling to PNG when every thumbnail is wider. An image is also at most twice `max_width` high, and a Printer answers `state` `too_large` for a thumbnail that no downscaling brings within these two bounds. An image whose base64 `data` alone exceeds `max_bytes`, after any re-encoding the Printer does, is also answered with `state` `too_large`. The Cloud relays the reply to an MQTT client unchanged. A Printer MAY leave out paths it cannot answer within its work budget, and the client asks again. Of the images it has, it leaves out only one that fits `max_bytes` but not the room left in this reply, for the client to ask again. A Printer that cannot start the request within about 2 s SHOULD answer `success` with no items and `"busy": true`. The whole serialized reply MUST stay under 56 KiB.

The Cloud forwards at most about 2 thumbnail requests per second per printer from one client relay session (burst of 4) and silently drops the rest, so the client's request times out. It also drops, as a policy violation, a request whose `root` is not `gcodes`, whose `paths` break the limits above or exceed 16 KiB in total, whose `max_width` is outside 16–512 or whose `max_bytes` is outside 1–40960.

### File browser sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Cloud
    participant Printer
    alt LAN session
        Slicer->>Printer: files.list {root:"gcodes", path:""}
        Printer-->>Slicer: files.list success {entries, truncated}
        par per file
            Slicer->>Printer: files.metadata {path}
            Printer-->>Slicer: metadata {estimated_time, filament_weight_total}
        and
            Slicer->>Printer: HTTP GET /files/thumbnail?root=gcodes&path=…
            Printer-->>Slicer: 200 image/png | 204 | 404
        end
        Slicer->>Printer: files.delete {path}
        Printer-->>Slicer: delete success
    else Cloud session
        Slicer->>Cloud: files.list (device/{printer_id}/request)
        Cloud->>Printer: files.list
        Printer-->>Cloud: files.list success
        Cloud-->>Slicer: files.list success
        Slicer->>Cloud: files.thumbnails {paths:[path], max_width:64, max_bytes:40960}
        Cloud->>Printer: files.thumbnails
        Printer-->>Cloud: thumbnails {items:[{path, content_type, data}]}
        Cloud-->>Slicer: thumbnails reply
    end
```

## Cloud print jobs

Through the Cloud, a client uploads the G-code to the Cloud over HTTPS, and the Cloud tells the Printer where to download it with `print.project_file`. The Printer needs nothing but its Cloud MQTT session and outbound HTTPS. The client's side, three REST calls (get an upload URL, upload, start) or one single-request upload, is specified in [Printing through the Cloud](10-cloud-client.md#printing-through-the-cloud).

### `print.project_file` (Cloud → Printer)

The Printer downloads the file from the URL in the command, stores it in `gcodes`, starts it unless `start` is `false`, and replies once.

```json
{
  "print": {
    "command": "project_file",
    "sequence_id": "2004211337",
    "param": "Cube.gcode",
    "subtask_name": "Cube",
    "url": "https://api.example.com/api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download?token=<download-token>",
    "size": 1834512,
    "start": true,
    "expires_at": 1763013245,
    "filament_mapping": [{ "filament_index": 0, "ams_id": 0, "slot_id": 2 }]
  }
}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `sequence_id` | string | yes | Minted by the Cloud. |
| `param` | string | yes | On-printer file name, already sanitized and ending in `.gcode`. The Printer uses only the base name and MUST refuse an empty name, `.`, `..` or a dotfile. |
| `subtask_name` | string | yes | `param` without its extension: the display name. |
| `url` | string | yes | HTTPS download URL: `{cloud}/api/v1/printers/{printer_id}/print-jobs/{job_id}/download?token=<download-token>`. |
| `size` | integer | yes | Byte size of the stored G-code. Used to recognize a file that is already downloaded. |
| `start` | boolean | no | Default `true`. `false` means download and store only. |
| `expires_at` | integer | yes | Unix seconds when the download token expires. |
| `filament_mapping` | array | no | As in `print.gcode_file`. On a command with `start: false` the map has no effect: it belongs to the start. A Printer that honours it here advertises `project_file_mapping`, and a mapping MUST NOT be sent to one that does not ([Capability advertisement](06-filament.md#capability-advertisement)). |
| `additional_param` | object | no | Opaque per-print data from the Cloud API caller. |
| `report_progress` | boolean | no | `true` asks for progress frames before the reply (below). |

On-printer names come from the `filename` of the client's [`/start`](10-cloud-client.md#starting-the-job) call: strip a trailing `.gcode`, `.gco` or `.g`, replace each run of characters outside `A–Z a–z 0–9 . _ -` with `_`, trim leading and trailing `.`, `_` and `-`, cut to 80 characters, then append `.gcode`. An empty result becomes `orca-cloud-<first 8 characters of job_id>.gcode`.

The Printer handles the command in the background, because a download can take minutes. It MUST keep its MQTT session serviced meanwhile:

1. **Download.** Strip `token` from the URL and send it as a bearer header:

   ```http
   GET /api/v1/printers/11111111-1111-4111-8111-111111111111/print-jobs/5d0c7e2a-0000-4000-8000-000000000001/download HTTP/1.1
   Host: api.example.com
   Authorization: Bearer <download-token>
   ```

   ```http
   HTTP/1.1 200 OK
   Content-Type: text/x.gcode
   Content-Length: 1834512
   Cache-Control: no-store
   ```

   The Cloud also accepts the token as the `?token=` query parameter. A Printer MAY retry once with the URL exactly as received, but only when the header attempt answers `401` with a body containing `missing print job token`. Any other `401` (`{"error":{"code":"UNAUTHORIZED","message":"Invalid or expired print job token."}}`) or a `404` (`NOT_FOUND`, `Print job not found.`) is final. Anything but `200` fails the job.
2. **Store** the body under `param`'s base name in `gcodes`, atomically, replacing a file of the same name. The Printer MUST refuse an empty body and SHOULD cap the size; 512 MiB (above the Cloud's 200 MiB job limit) and a 10-minute download timeout are suitable.
3. **Start** it when `start` is true, exactly as `print.gcode_file` would.
4. **Reply once**, after the download and the start (or after the store when `start` is false):

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"success","errno":0,"filename":"Cube.gcode","size":1834512}}
```

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"fail","errno":-1,"reason":"download gcode: unexpected status 401"}}
```

A failure answers `errno` `-1`. The exception is a start that the Printer refuses in step 3: it answers with the `errno` that `print.gcode_file` gives for the same refusal, for example `-19` for a job already running or `-4` for an unknown print state ([Reply](#reply)).

A start the firmware has not answered yet MAY be acknowledged as running once the Printer sees it started ([Ordering and timeouts](03-message-envelope.md#ordering-and-timeouts)); the success reply then carries `"running": true` and a `reason`:

```json
{"print":{"command":"project_file","sequence_id":"2004211337","result":"success","errno":0,"filename":"Cube.gcode","size":1834512,"running":true,"reason":"accepted; the printer is still starting the print"}}
```

**Progress**. When the command carries `"report_progress": true`, the Printer SHOULD publish progress frames on the report topic before the reply, and MUST NOT publish them otherwise:

```json
{"print":{"command":"project_file","sequence_id":"2004211337","stage":"downloading","percent":42}}
```

A frame carries `command`, `sequence_id`, `stage` and, on `downloading` only, `percent` (an integer 0–100, when the size is known). It never carries `result` or `errno`, so a reader waiting for the reply cannot mistake it for one. Stages come in this order, and one may be skipped: `downloading`, `storing` (handing the file to the printer's file store, which may scan it), `starting` (the start was issued; the firmware may heat before it answers). A Printer SHOULD pace repeated `downloading` frames.

The Cloud records the outcome from this reply whenever it arrives: it sets no deadline for it, records a late reply like an early one, and marks the command failed only on a `fail` reply. The job's further progress is visible through `print.push_status`. A Printer MAY report `gcode_state: "PREPARE"` and `gcode_file_prepare_percent` while it downloads; clients show both.

**Idempotency.** `print.project_file` is not idempotent. The Cloud does not resend a command it has delivered, but an automatic-staging command can arrive again with a new `sequence_id` and token, and a `/start` for the same job carries the same download path. A Printer SHOULD treat the `job_id` in the URL path (`/print-jobs/{job_id}/download`) as the key for one upload: it serializes commands for the same `job_id`, and when `orca-cloud-<job_id[0:8]>.gcode` already exists with exactly `size` bytes, it skips the download and starts that file if `start` is true. In that case the reply's `filename` names the staged file, not `param`.

**LAN.** `print.project_file` is a Cloud-to-Printer command. The Slicer never sends it on the LAN.

### Automatic staging

When an upload to a Cloud upload URL completes ([Upload URL and upload](10-cloud-client.md#upload-url-and-upload)), the Cloud MAY send `print.project_file` with `start: false` at once, before any `/start`, so the Printer can download the file early. Because the upload carries no file name, this command names the file `orca-cloud-<first 8 characters of job_id>.gcode`. A later `/start` for the same job carries the same download path with a new token, and the Printer recognizes the job by the `job_id` inside it (**Idempotency** in [`print.project_file`](#printproject_file-cloud--printer)).

### Cloud print sequence

```mermaid
sequenceDiagram
    participant Slicer
    participant Cloud
    participant Printer
    participant Firmware
    Slicer->>Cloud: POST /api/v1/printers/{printer_id}/print-jobs/uploads {}
    Cloud-->>Slicer: 200 {job_id, upload_url, expires_at, max_bytes}
    Slicer->>Cloud: PUT upload_url (text/x.gcode body)
    Cloud-->>Slicer: 200
    opt Automatic staging
        Cloud->>Printer: MQTT print.project_file start=false param=orca-cloud-JOB8.gcode
        Printer->>Cloud: GET …/print-jobs/{job_id}/download (Bearer token)
        Cloud-->>Printer: 200 G-code
        Printer-->>Cloud: project_file success {filename, size}
    end
    Slicer->>Cloud: POST …/print-jobs/{job_id}/start {filename, start:true}
    Cloud->>Cloud: busy check, size check, pre-flight audit
    Cloud->>Printer: MQTT device/{printer_id}/request print.project_file {param, url, size, start:true}
    Cloud-->>Slicer: 200 {accepted, job_id, sequence_id, audit}
    alt file already staged for this job_id with matching size
        Printer->>Printer: skip download
    else
        Printer->>Cloud: GET …/download (Authorization: Bearer download-token)
        Cloud-->>Printer: 200 text/x.gcode
        Printer->>Printer: store in gcodes, atomically
    end
    Printer->>Firmware: start file
    Printer-->>Cloud: MQTT report project_file success {filename, size}
    Printer-->>Cloud: print.push_status gcode_state=RUNNING
    Cloud-->>Slicer: push_status relayed on the Slicer's Cloud MQTT session
```

## Downloading a printer file through the Cloud: `files.upload` (optional)

A Cloud client can download a file from the `gcodes` root: the Printer pushes it to a Cloud-issued URL, and the client downloads it from the Cloud. On the LAN the command is unsupported (`errno -19`). A Printer advertises it with the connector capability `file_download` ([Capabilities](09-cloud-printer.md#capabilities)). Because the Cloud decides by that capability, the two commands need not appear in `supported_commands`.

```json
{"files":{"command":"upload","sequence_id":"2004211400","export_id":"0f3c2a1b4d5e6f708192a3b4c5d6e7f8","attempt_id":"6a1e9c40-0000-4000-8000-000000000001","ticket":"<opaque>","root":"gcodes","path":"Cube.gcode","size":1834512,"modified":1763012345,"budget_s":600,"allow_while_printing":true}}
```

| Field | Type | Required | Description |
|---|---|---|---|
| `export_id` | string | yes | 32 lowercase hex characters |
| `attempt_id` | string | yes | Identifies this attempt |
| `ticket` | string | yes | Opaque. Exchanged for upload URLs; never logged or echoed. |
| `root`, `path` | string | yes | `root` MUST be `gcodes` |
| `size`, `modified` | integer, number | yes | The file MUST still match both exactly, otherwise `changed` |
| `budget_s` | number | no | Total time for the whole transfer. Default 3600, clamped to 60–3600 s. |
| `allow_while_printing` | boolean | no | Default `false`: refuses, or aborts, while a job runs |

The Printer answers within the Cloud's 8 s request timeout:

```json
{"files":{"command":"upload","sequence_id":"2004211400","result":"success","errno":0,"state":"started","export_id":"0f3c2a1b4d5e6f708192a3b4c5d6e7f8","attempt_id":"6a1e9c40-0000-4000-8000-000000000001","remaining_s":600}}
```

`state` is `started`, or `in_progress` when the same export is already running, in which case `attempt_id` names the running attempt. The reply never carries a URL: the Printer asks the Cloud for its upload URLs itself, as the transfer below describes. A refusal is `errno -1` with `reason` `busy` (plus `path` of the running upload), `not_found`, `invalid_path`, `invalid_root`, `changed`, `too_large` (over 512 MiB), `printing` or `read_error`; a malformed `export_id`, a missing `attempt_id` or `ticket`, or a non-integer `size` also answers `invalid_path`. One export runs at a time. `{"files":{"command":"upload_cancel","sequence_id":"…","export_id":"…","attempt_id":"…"}}` frees the slot and answers `success` with `cancelled: true|false`.

The transfer:

1. `POST /api/v1/printer-connectors/{connector_id}/file-exports/{export_id}/upload-urls` with `Authorization: Bearer <connector-token>` and `{"ticket":"<opaque>"}`. The answer is `{"data_url","status_url","expires_at"}`. `410` means cancelled. `401`, `403` and `404` here end only this export and never affect the pairing.
2. `PUT data_url` with the file and its exact `Content-Length`. Network errors, `5xx`, `408` and `429` are retried; another `4xx` is final.
3. Every 30 s, `PUT status_url` with exactly 256 bytes: compact JSON padded with spaces, for example `{"v":1,"state":"uploading","bytes":4194304,"size":12345678,"throttled":false,"reason":""}`. On a final failure the Printer writes `state: "failed"` with `reason` `timeout`, `restart`, `printing`, `changed`, `read_error`, `upload_rejected` or `upload_unreachable`. If that write fails as well, it repeats step 1 with `{"ticket":"…","report":{"reason":"…"}}`.

The Printer SHOULD request its upload URLs and write its first status within 150 s of the command: the Cloud reports an export whose file has not arrived and that has written no status by then as failed (`not_started`), and one whose status has not been rewritten for 120 s as stalled.

## Timelapse

Timelapse is a Printer-side feature. `print.gcode_file` carries no timelapse flag.

| Interaction | Wire | Notes |
|---|---|---|
| Enable or disable recording | `{"camera":{"command":"ipcam_timelapse","sequence_id":"20021","control":"enable"}}` | `control` is `enable` or `disable`. The Printer replies `success` and reports the setting as `ipcam.timelapse` (`"enable"`/`"disable"`) in `push_status`. The reply MAY echo `control` ([Reply fields](03-message-envelope.md#reply-fields)). |
| List videos (Cloud) | `files.list` with `root: "timelapse"` | Videos are files in a `timelapse` root. Cloud clients read this root through `files.list`. A video there SHOULD be an MP4 file with H.264 video: Cloud clients play a fetched video as `video/mp4`. |
| Fetch a video (Cloud) | `{"timelapse":{"command":"wake","sequence_id":"90000"}}`, then WebRTC | Advertised by the connector capability `timelapse` |

`timelapse.wake` asks the Printer to open its Cloud timelapse signaling socket for a browser that is waiting. The Printer replies `success`. A Printer that does not implement the command answers `-19` `"unsupported command"`; one that implements it but cannot serve a transfer answers `-1` ([Error model](03-message-envelope.md#error-model)). Signaling runs on the Printer's `/timelapse` socket ([The timelapse socket](08-camera.md#the-timelapse-socket)). The file then travels over a reliable, ordered data channel labelled `timelapse`:

1. The browser sends a text message `{"file":"<name in the timelapse root>"}`.
2. The Printer sends a text message `{"type":"header","name":"…","size":<bytes>}`, then binary chunks of at most 16 KiB (smaller if the peer's maximum message size is smaller), honouring channel backpressure, then the text message `{"type":"eof"}`.
3. A failure is answered with `{"type":"error","reason":"bad_request"|"not_found"|"read_error"}`.

## Implementation checklist

- [ ] Serve authenticated `GET /files/space` and `POST /files/upload` on the LAN session port. Retain the legacy port-80 endpoints for older clients; require no key on their directory request.
- [ ] Report `sdcard: true` in every full `print.push_status` snapshot (and in a diff when it changes) while storage is usable, and `support_send_to_sd: true` in `push_status` or the capability flags; omit `home_flag` unless its bits 8–9 are correct.
- [ ] Return `free_bytes` as a nonnegative integer from the native space endpoint. For legacy clients, return `result.disk_usage.free` capped at 2147483647 from the directory endpoint.
- [ ] Accept a multipart upload with `root=gcodes`, `print=false` and a `file` part. Store it atomically under the part's file name, replacing an existing file, accept at least 1 GiB, and answer `201` (or `200`).
- [ ] Accept and keep or quietly clean up `verify_job.gcode`.
- [ ] Implement `print.gcode_file`: confine `param` to `gcodes` (no escape, no dotfile, no control or reserved characters), answer `errno -19` for a missing file, refuse while printing or paused, print plate 1 of a `.gcode.3mf`, apply an optional `filament_mapping`, start, then reply.
- [ ] Reflect the started job in `push_status` (`gcode_state`, `subtask_name`, `mc_percent`, `mc_remaining_time`, layers) and move to `FINISH`/`FAILED` at the end. Report as `gcode_file` the path, relative to the `gcodes` root, of the file the job started from, and as `subtask_name` that file's name.
- [ ] Implement `print.pause`, `print.resume` and `print.stop` with `PAUSE`, `RUNNING` and `FAILED` status effects; answer a command that has nothing to act on `errno -19` and let it affect nothing, and never replay cached replies across sessions.
- [ ] Implement `files.list` (one level, string `sequence_id`, `entries` under 56 KiB, `truncated`), `files.metadata` and `files.delete` on the `gcodes` root, with path-free error reasons.
- [ ] Serve `GET /files/thumbnail?root=gcodes&path=…` on the MQTT session's host and port: `200` image, `204` none, `404` missing.
- [ ] For Cloud printers, implement `files.thumbnails` within the 40-path, 40960-byte and 56 KiB limits, answering `too_large` for an image whose data alone exceeds `max_bytes`, and `busy` instead of queueing.
- [ ] For Cloud printers, implement `print.project_file`: download with `Authorization: Bearer` (the `?token=` form only on the documented `401`), store under the base name of `param`, honour `start`, recognize repeats by the `job_id` in the URL and `size`, and reply once with `filename` and `size` or a failure with `reason`.
- [ ] Keep every reply under 64 KiB, and keep the MQTT session serviced during long downloads and uploads.
- [ ] Optional: `files.move`, `files.mkdir`, `files.rmdir`, `files.upload`/`files.upload_cancel`, `camera.ipcam_timelapse`, `timelapse.wake` with the `timelapse` data channel, and `gcode_file_prepare_percent` with `PREPARE` while downloading.
